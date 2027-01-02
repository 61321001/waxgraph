"""M1 acceptance tests: weekly distill, reviewed marks, weekly 4 numbers, BYOK synthesis,
dynamic map rendering, and the two-step Sleep API."""
from __future__ import annotations

import datetime as dt
import http.server
import json
import os
import re
import shutil
import sqlite3
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
from unittest import mock

from waxgraph import (
    cartography, core, distill, embeddings, graph, llm, scanner, sleep, synthesis, topology, web,
)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEMO = os.path.join(ROOT, "examples", "demo-vault")
_CACHE: dict = {}


def _demo_analysis():
    if "value" not in _CACHE:
        docs = scanner.scan_vault(DEMO)
        V, emeta = embeddings.compute_embeddings(docs, backend="tfidf")
        ana = topology.analyze_vault(docs, V, emeta)
        _CACHE["value"] = (docs, ana)
    return _CACHE["value"]


def _make_db(td: str, actors=("alice", "bob"), extra: dict | None = None):
    db = os.path.join(td, "waxgraph.db")
    cfg = os.path.join(td, "waxgraph.json")
    sleep.ensure_config(cfg)
    with open(cfg, encoding="utf-8") as f:
        raw = json.load(f)
    raw["human_actors"] = list(actors)
    if extra:
        raw.update(extra)
    with open(cfg, "w", encoding="utf-8") as f:
        json.dump(raw, f, ensure_ascii=False, indent=2)
    docs, ana = _demo_analysis()
    graph.build_graph_db(docs, ana, db)
    return db, cfg, ana


def _set_cfg(cfg: str, **updates) -> None:
    with open(cfg, encoding="utf-8") as f:
        raw = json.load(f)
    raw.update(updates)
    with open(cfg, "w", encoding="utf-8") as f:
        json.dump(raw, f, ensure_ascii=False, indent=2)


def _pick_group(db: str):
    """Return (category, two doc ids) for a category with >=2 real doc nodes."""
    conn = graph.connect(db, readonly=True)
    try:
        row = conn.execute(
            "SELECT category, COUNT(*) c FROM nodes WHERE kind='doc' AND ring!='honey_distill' "
            "AND doc_path IS NOT NULL GROUP BY category HAVING c>=2 ORDER BY c DESC, category LIMIT 1"
        ).fetchone()
        category = row[0]
        ids = [r[0] for r in conn.execute(
            "SELECT id FROM nodes WHERE kind='doc' AND category=? AND ring!='honey_distill' "
            "ORDER BY id LIMIT 2", (category,),
        ).fetchall()]
        other = conn.execute(
            "SELECT id FROM nodes WHERE kind='doc' AND category!=? AND ring!='honey_distill' "
            "AND doc_path IS NOT NULL ORDER BY id LIMIT 1", (category,),
        ).fetchone()
        return category, ids, (other[0] if other else None)
    finally:
        conn.close()


def _insert_search(db: str, node_ids: list[str], ts: str | None = None, tool: str = "wax_search") -> int:
    if ts is None:
        ts = time.strftime("%Y-%m-%dT%H:%M:%S")
    conn = sqlite3.connect(db)
    cur = conn.execute(
        "INSERT INTO retrieval_log (ts,tool,query,seed_nodes_json,returned_nodes_json) VALUES (?,?,?,?,?)",
        (ts, tool, "test-log", "[]", json.dumps(node_ids)),
    )
    conn.commit()
    rid = int(cur.lastrowid)
    conn.close()
    return rid


class _StubHandler(http.server.BaseHTTPRequestHandler):
    def do_POST(self):  # noqa: N802
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length).decode("utf-8") if length else ""
        try:
            self.server.captured.append(json.loads(body))
        except Exception:
            self.server.captured.append(body)
        status = getattr(self.server, "reply_status", 200)
        content = getattr(self.server, "reply_text", "answer [1]")
        data = json.dumps({"choices": [{"message": {"content": content}}]}).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


def _start_stub(reply_text: str = "answer [1]"):
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _StubHandler)
    srv.captured = []
    srv.reply_text = reply_text
    srv.reply_status = 200
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}/v1"


class TestDistill(unittest.TestCase):
    def setUp(self) -> None:
        self.td = tempfile.mkdtemp(prefix="waxgraph_m1_distill_")
        self.db, self.cfg, _ = _make_db(self.td)
        self.group, self.ids, self.other = _pick_group(self.db)
        self.week = distill.iso_week()

    def tearDown(self) -> None:
        shutil.rmtree(self.td, ignore_errors=True)

    def _card_rows(self):
        conn = graph.connect(self.db, readonly=True)
        try:
            return conn.execute(
                "SELECT n.*, (SELECT COUNT(*) FROM edges e WHERE e.src=n.id AND e.source_kind='distill') AS nsrc "
                "FROM nodes n WHERE n.kind='doc' AND n.ring='honey_distill' AND n.id LIKE 'distill:%'"
            ).fetchall()
        finally:
            conn.close()

    def test_extractive_card_shape_review_and_weekly_numbers(self) -> None:
        _insert_search(self.db, self.ids + ([self.other] if self.other else []))
        before_nodes = graph.stats(self.db)["nodes"]
        dry = sleep.distill_step(self.db, vault_dir=DEMO, cfg_path=self.cfg, dry_run=True)
        self.assertEqual(dry["status"], "ok")
        self.assertEqual(dry["cards"], 1)
        self.assertEqual(dry["sources"], 2)
        self.assertEqual(len(self._card_rows()), 0)  # dry-run writes nothing
        self.assertEqual(graph.stats(self.db)["nodes"], before_nodes)

        applied = sleep.distill_step(self.db, vault_dir=DEMO, cfg_path=self.cfg, dry_run=False)
        self.assertEqual(applied["status"], "ok")
        self.assertEqual(applied["cards"], 1)
        rows = self._card_rows()
        self.assertEqual(len(rows), 1)
        card = rows[0]
        expected_id = distill._card_id(self.week, self.group)
        self.assertEqual(card["id"], expected_id)
        self.assertEqual(card["kind"], "doc")
        self.assertEqual(card["ring"], "honey_distill")
        self.assertIsNone(card["doc_path"])
        self.assertEqual(card["category"], self.group)
        self.assertIn(self.week, card["label"])
        self.assertEqual(card["nsrc"], 2)
        conn = graph.connect(self.db, readonly=True)
        try:
            edges = conn.execute(
                "SELECT * FROM edges WHERE src=? AND source_kind='distill' ORDER BY id", (expected_id,)
            ).fetchall()
            fts = conn.execute("SELECT COUNT(*) FROM docs_fts WHERE node_id=?", (expected_id,)).fetchone()[0]
            nodes_map = graph._load_nodes(conn)
        finally:
            conn.close()
        self.assertEqual({e["dst"] for e in edges}, set(self.ids))
        for e in edges:
            self.assertEqual(e["rel"], "related_to")
            self.assertEqual(e["status"], "verified")
            self.assertTrue(e["fact_text"])
            self.assertEqual(e["provenance_path"], nodes_map[e["dst"]]["doc_path"])
        self.assertEqual(fts, 1)

        # same input rerun: same id / same source-edge set / no duplicates
        again = sleep.distill_step(self.db, vault_dir=DEMO, cfg_path=self.cfg, dry_run=False)
        self.assertEqual(again["cards"], 1)
        rows2 = self._card_rows()
        self.assertEqual(len(rows2), 1)
        self.assertEqual(rows2[0]["id"], expected_id)
        self.assertEqual(rows2[0]["nsrc"], 2)
        conn = graph.connect(self.db, readonly=True)
        try:
            n_edges = conn.execute("SELECT COUNT(*) FROM edges WHERE src=? AND source_kind='distill'", (expected_id,)).fetchone()[0]
            n_fb = conn.execute("SELECT COUNT(*) FROM feedback_events").fetchone()[0]
        finally:
            conn.close()
        self.assertEqual(n_edges, 2)
        self.assertEqual(n_fb, 0)  # distill never writes votes

        # reviewed mark: Web human only, idempotent retrieval_log row
        self.assertFalse(sleep.mark_distill_reviewed(self.db, expected_id, actor="alice", cfg_path=self.cfg, via="mcp")["ok"])
        self.assertFalse(sleep.mark_distill_reviewed(self.db, expected_id, actor="mallory", cfg_path=self.cfg, via="web")["ok"])
        rv = sleep.mark_distill_reviewed(self.db, expected_id, actor="alice", cfg_path=self.cfg, via="web")
        self.assertTrue(rv["ok"])
        self.assertFalse(rv["idempotent"])
        rv2 = sleep.mark_distill_reviewed(self.db, expected_id, actor="alice", cfg_path=self.cfg, via="web")
        self.assertTrue(rv2["ok"])
        self.assertTrue(rv2["idempotent"])
        self.assertEqual(rv["retrieval_id"], rv2["retrieval_id"])
        conn = graph.connect(self.db, readonly=True)
        try:
            row = conn.execute(
                "SELECT tool, query, seed_nodes_json, returned_nodes_json, feedback FROM retrieval_log WHERE id=?",
                (rv["retrieval_id"],),
            ).fetchone()
        finally:
            conn.close()
        self.assertEqual(row["tool"], "distill_review")
        self.assertEqual(row["feedback"], "reviewed")
        self.assertEqual(row["query"], expected_id)
        self.assertEqual(row["seed_nodes_json"], "[]")
        self.assertEqual(json.loads(row["returned_nodes_json"]), [expected_id])

        wk = sleep.weekly_numbers(self.db)
        self.assertEqual(wk["distill_cards_total"], 1)
        self.assertEqual(wk["distill_reviewed_by_human"], 1)
        self.assertNotIn("hit_rate", wk)
        md = sleep.status_md(self.db, cfg_path=self.cfg)
        self.assertIn("本周脉搏", md)
        self.assertIn("distill 产出: 1 cards / 1 reviewed_by_human", md)
        self.assertNotIn("命中率", md)

    def test_nrem_integration_and_vault_missing(self) -> None:
        _insert_search(self.db, self.ids)
        rep = sleep.nrem(self.db, vault_dir=DEMO, cfg_path=self.cfg, dry_run=True)
        self.assertIn("distill", rep)
        self.assertEqual(rep["distill"]["status"], "ok")
        self.assertTrue(rep["distill"]["dry_run"])
        self.assertEqual(rep["distill"]["cards"], 1)
        self.assertEqual(len(self._card_rows()), 0)
        rep2 = sleep.nrem(self.db, vault_dir=DEMO, cfg_path=self.cfg, dry_run=False)
        self.assertEqual(rep2["status"], "ok")
        self.assertEqual(rep2["distill"]["cards"], 1)
        self.assertEqual(len(self._card_rows()), 1)
        rep3 = sleep.nrem(self.db, vault_dir=None, cfg_path=self.cfg, dry_run=True)
        self.assertEqual(rep3["distill"]["status"], "skipped_no_vault")

    def test_only_singleton_category_produces_no_card(self) -> None:
        if not self.other:
            self.skipTest("no other doc")
        _insert_search(self.db, [self.other])
        rep = sleep.distill_step(self.db, vault_dir=DEMO, cfg_path=self.cfg, dry_run=False)
        self.assertEqual(rep["status"], "ok")
        self.assertEqual(rep["cards"], 0)
        self.assertEqual(len(self._card_rows()), 0)

    def test_failed_write_leaves_no_partial_card(self) -> None:
        _insert_search(self.db, self.ids)
        with mock.patch("waxgraph.graph.bump_graph_version_cas", side_effect=RuntimeError("boom")):
            with self.assertRaises(RuntimeError):
                sleep.distill_step(self.db, vault_dir=DEMO, cfg_path=self.cfg, dry_run=False)
        self.assertEqual(len(self._card_rows()), 0)
        conn = graph.connect(self.db, readonly=True)
        try:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM edges WHERE source_kind='distill'").fetchone()[0], 0)
        finally:
            conn.close()

    def test_materialize_default_off_and_enabled_deterministic(self) -> None:
        vault = os.path.join(self.td, "vault")
        shutil.copytree(DEMO, vault)
        _insert_search(self.db, self.ids)
        # default off -> no files
        rep = sleep.distill_step(self.db, vault_dir=vault, cfg_path=self.cfg, dry_run=False)
        self.assertEqual(rep["status"], "ok")
        out_dir = os.path.join(vault, ".waxgraph", "distill")
        self.assertFalse(os.path.exists(out_dir))
        _set_cfg(self.cfg, distill_materialize=True)
        rep2 = sleep.distill_step(self.db, vault_dir=vault, cfg_path=self.cfg, dry_run=False)
        self.assertEqual(rep2["status"], "ok")
        path = os.path.join(out_dir, f"{self.week}.md")
        self.assertTrue(os.path.exists(path))
        with open(path, encoding="utf-8") as fh:
            first = fh.read()
        self.assertIn(f"week: \"{self.week}\"", first)
        self.assertIn("card_id:", first)
        self.assertIn("category:", first)
        rep3 = sleep.distill_step(self.db, vault_dir=vault, cfg_path=self.cfg, dry_run=False)
        with open(path, encoding="utf-8") as fh:
            second = fh.read()
        self.assertEqual(first, second)
        self.assertEqual(len([f for f in os.listdir(out_dir)]), 1)
        # .waxgraph is ignored by the scanner (no derived cards become real doc nodes)
        scanned = {d.path for d in scanner.scan_vault(vault)}
        self.assertFalse(any(p.startswith(".waxgraph/") for p in scanned))


class TestDistillBackends(unittest.TestCase):
    def setUp(self) -> None:
        self.td = tempfile.mkdtemp(prefix="waxgraph_m1_backend_")
        self.db, self.cfg, _ = _make_db(self.td)
        self.group, self.ids, self.other = _pick_group(self.db)
        _insert_search(self.db, self.ids)
        self.week = distill.iso_week()

    def tearDown(self) -> None:
        shutil.rmtree(self.td, ignore_errors=True)

    def test_non_extractive_backend_uses_llm_but_keeps_structure(self) -> None:
        srv, base = _start_stub("STUB-LLM-SUMMARY")
        try:
            _set_cfg(self.cfg, distill_backend="openai", llm_base_url=base, llm_model="stub",
                     llm_api_key_env="", llm_timeout_sec=5)
            rep = sleep.distill_step(self.db, vault_dir=DEMO, cfg_path=self.cfg, dry_run=False)
            self.assertEqual(rep["status"], "ok")
            self.assertEqual(rep["cards"], 1)
            self.assertEqual(len(srv.captured), 2)  # one LLM call per source
            conn = graph.connect(self.db, readonly=True)
            try:
                cid = distill._card_id(self.week, self.group)
                facts = [r[0] for r in conn.execute(
                    "SELECT fact_text FROM edges WHERE src=? AND source_kind='distill' ORDER BY id", (cid,)
                ).fetchall()]
                dsts = [r[0] for r in conn.execute(
                    "SELECT dst FROM edges WHERE src=? AND source_kind='distill' ORDER BY id", (cid,)
                ).fetchall()]
            finally:
                conn.close()
            self.assertEqual(set(dsts), set(self.ids))
            self.assertTrue(all("STUB-LLM-SUMMARY" in f for f in facts))
        finally:
            srv.shutdown()
            srv.server_close()

    def test_unreachable_backend_reports_error_and_writes_nothing(self) -> None:
        _set_cfg(self.cfg, distill_backend="openai", llm_base_url="http://127.0.0.1:1/v1",
                 llm_model="stub", llm_api_key_env="", llm_timeout_sec=2)
        before = graph.stats(self.db)["nodes"]
        rep = sleep.distill_step(self.db, vault_dir=DEMO, cfg_path=self.cfg, dry_run=False)
        self.assertEqual(rep["status"], "error")
        self.assertTrue(rep.get("error"))
        self.assertEqual(graph.stats(self.db)["nodes"], before)
        conn = graph.connect(self.db, readonly=True)
        try:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM nodes WHERE id LIKE 'distill:%'").fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM edges WHERE source_kind='distill'").fetchone()[0], 0)
        finally:
            conn.close()

    def test_invalid_backend_reports_error(self) -> None:
        _set_cfg(self.cfg, distill_backend="unknown")
        rep = sleep.distill_step(self.db, vault_dir=DEMO, cfg_path=self.cfg, dry_run=False)
        self.assertEqual(rep["status"], "error")


class TestWeeklyNumbers(unittest.TestCase):
    def setUp(self) -> None:
        self.td = tempfile.mkdtemp(prefix="waxgraph_m1_weekly_")
        self.db, self.cfg, _ = _make_db(self.td)

    def tearDown(self) -> None:
        shutil.rmtree(self.td, ignore_errors=True)

    def test_four_numbers_exact_and_no_fake_hit_rate(self) -> None:
        now = dt.datetime.now()
        now_s = now.strftime("%Y-%m-%dT%H:%M:%S")
        old_s = (now - dt.timedelta(days=8)).strftime("%Y-%m-%dT%H:%M:%S")
        yesterday = (now - dt.timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%S")
        # retrieval rows: 2 inside window + 1 old + 1 non-search tool inside
        _insert_search(self.db, [], ts=now_s)
        _insert_search(self.db, [], ts=(now - dt.timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%S"))
        _insert_search(self.db, [], ts=old_s)
        _insert_search(self.db, [], ts=now_s, tool="wax_feedback")
        conn = sqlite3.connect(self.db)
        # feedback rows: 2 human(web) inside + 1 agent(mcp) inside + 1 old web
        for via, created in (("web", now_s), ("web", yesterday), ("mcp", now_s), ("web", old_s)):
            conn.execute(
                "INSERT INTO feedback_events (edge_id, verdict, actor, evidence, note, idem_key, via, created_at) "
                "VALUES (?,?,?,?,?,?,?,?)", (1, "accepted", "alice", "", "", None, via, created),
            )
        conn.execute("INSERT OR REPLACE INTO meta VALUES ('last_nrem_at', ?)", (yesterday,))
        # nodes: 2 generated cards + 1 manual honey_distill doc (must NOT be counted)
        for cid, cat in (("distill:2027-W01:aaaaaaaa", "A"), ("distill:2027-W01:bbbbbbbb", "B")):
            conn.execute(
                "INSERT INTO nodes (id,kind,label,aliases_json,category,doc_path,ring,updated_at) VALUES (?,?,?,?,?,?,?,?)",
                (cid, "doc", cid, "[]", cat, None, "honey_distill", now_s),
            )
        conn.execute(
            "INSERT INTO nodes (id,kind,label,aliases_json,category,doc_path,ring,updated_at) VALUES (?,?,?,?,?,?,?,?)",
            ("doc:manual-journal.md", "doc", "manual", "[]", "journal", "manual-journal.md", "honey_distill", now_s),
        )
        conn.execute(
            "INSERT INTO retrieval_log (ts,tool,query,seed_nodes_json,returned_nodes_json,feedback) VALUES (?,?,?,?,?,?)",
            (now_s, "distill_review", "distill:2027-W01:aaaaaaaa", "[]", '["distill:2027-W01:aaaaaaaa"]', "reviewed"),
        )
        conn.commit()
        conn.close()
        wk = sleep.weekly_numbers(self.db)
        self.assertEqual(wk["searches_7d"], 2)
        self.assertEqual(wk["human_feedback_7d"], 2)
        self.assertTrue(wk["nrem_ran_7d"])
        self.assertEqual(wk["nrem_last_at"], yesterday)
        self.assertEqual(wk["distill_cards_total"], 2)
        self.assertEqual(wk["distill_reviewed_by_human"], 1)
        st = core.state(self.db, cfg_path=self.cfg)
        self.assertEqual(st["weekly"], wk)
        self.assertNotIn("hit_rate", json.dumps(wk))
        md = sleep.status_md(self.db, cfg_path=self.cfg)
        self.assertIn("本周脉搏", md)
        self.assertIn("检索次数: 2", md)
        self.assertIn("人工反馈: 2", md)
        self.assertNotIn("命中率", md)


class TestSynthesis(unittest.TestCase):
    def setUp(self) -> None:
        self.td = tempfile.mkdtemp(prefix="waxgraph_m1_synth_")
        self.srv, self.base = _start_stub("合成答案 [1]，并补充 [2]。")
        self.db, self.cfg, _ = _make_db(
            self.td, extra={"llm_base_url": self.base, "llm_model": "stub", "llm_api_key_env": ""},
        )

    def tearDown(self) -> None:
        self.srv.shutdown()
        self.srv.server_close()
        shutil.rmtree(self.td, ignore_errors=True)

    def test_valid_synthesis_and_citations(self) -> None:
        res = core.op_search_with_synthesis(self.db, "睡眠 记忆", vault_dir=DEMO, cfg_path=self.cfg)
        syn = res["synthesis"]
        self.assertIsNotNone(syn)
        self.assertIsNone(res["synthesis_error"])
        self.assertEqual(syn["mode"], "byok")
        self.assertTrue(syn["sources"])
        nums = [int(x) for x in re.findall(r"\[(\d+)\]", syn["text"])]
        self.assertTrue(nums)
        self.assertTrue(all(1 <= n <= len(syn["sources"]) for n in nums))
        result_paths = [r["path"] for r in res["results"][:len(syn["sources"])]]
        self.assertEqual([s["path"] for s in syn["sources"]], result_paths)
        self.assertEqual(len(self.srv.captured), 1)
        body = json.dumps(self.srv.captured[0], ensure_ascii=False)
        for s in syn["sources"]:
            self.assertIn(s["title"], body)
        self.assertNotIn("2026-W40 周报", body)

    def test_invalid_citations_hide_synthesis(self) -> None:
        for text, needle in (("no citation here", "no citations"), ("bad [99]", "out-of-range")):
            self.srv.reply_text = text
            res = core.op_search_with_synthesis(self.db, "睡眠 记忆", vault_dir=DEMO, cfg_path=self.cfg)
            self.assertIsNone(res["synthesis"])
            self.assertIn(needle, res["synthesis_error"])
            self.assertTrue(res["results"])

    def test_llm_off_is_zero_external_calls_and_same_results(self) -> None:
        _set_cfg(self.cfg, llm_base_url="", llm_model="")
        before = len(self.srv.captured)
        res = core.op_search_with_synthesis(self.db, "睡眠 记忆", vault_dir=DEMO, cfg_path=self.cfg)
        self.assertIsNone(res["synthesis"])
        self.assertIsNone(res["synthesis_error"])
        self.assertEqual(len(self.srv.captured), before)
        plain = core.op_search(self.db, "睡眠 记忆", vault_dir=DEMO)
        self.assertEqual([r["path"] for r in res["results"]], [r["path"] for r in plain["results"]])

    def test_web_search_exposes_synthesis(self) -> None:
        ws, _ = web.start_workbench(self.db, vault_dir=DEMO, cfg_path=self.cfg, port=0, allow_write=False)
        try:
            port = ws.server_address[1]
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/search?q=" + urllib.parse.quote("睡眠 记忆"),
                headers={"X-Wax-Token": ws.ctx.token},
            )
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            self.assertIsNotNone(data["search"]["synthesis"])
            self.assertEqual(data["search"]["synthesis"]["mode"], "byok")
        finally:
            ws.shutdown()
            ws.server_close()

    def test_llm_error_is_sanitized(self) -> None:
        secret = "sk-" + "test" + "secret" + "1234567890"
        os.environ["WAX_TEST_SECRET"] = secret
        try:
            cfg = {"llm_base_url": "http://127.0.0.1:1/v1", "llm_model": "x",
                   "llm_api_key_env": "WAX_TEST_SECRET", "llm_timeout_sec": 1}
            with self.assertRaises(llm.LLMError) as cm:
                llm.chat_completion(cfg, [{"role": "user", "content": "hi"}], temperature=0.1)
            self.assertNotIn("testsecret", str(cm.exception))
        finally:
            os.environ.pop("WAX_TEST_SECRET", None)


class TestWebM1(unittest.TestCase):
    def setUp(self) -> None:
        self.td = tempfile.mkdtemp(prefix="waxgraph_m1_web_")
        self.db, self.cfg, self.ana = _make_db(self.td)
        self.group, self.ids, self.other = _pick_group(self.db)
        _insert_search(self.db, self.ids)
        self.static_map = os.path.join(self.td, "honeycomb_map.html")
        with open(self.static_map, "w", encoding="utf-8") as f:
            f.write("<html>STATIC-MAP</html>")
        self.analysis_path = os.path.join(self.td, "analysis.json")
        with open(self.analysis_path, "w", encoding="utf-8") as f:
            json.dump(self.ana, f, ensure_ascii=False)
        self.server, _ = web.start_workbench(self.db, vault_dir=DEMO, cfg_path=self.cfg, port=0, allow_write=True)
        self.port = self.server.server_address[1]
        self.token = self.server.ctx.token
        self.base = f"http://127.0.0.1:{self.port}"

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        shutil.rmtree(self.td, ignore_errors=True)

    def _req(self, method: str, path: str, body: dict | None = None, headers: dict | None = None,
             token: bool = True):
        h = {"Content-Type": "application/json"} if body is not None else {}
        if token:
            h["X-Wax-Token"] = self.token
        if headers:
            h.update(headers)
        req = urllib.request.Request(
            self.base + path,
            data=json.dumps(body).encode("utf-8") if body is not None else None,
            headers=h, method=method,
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return resp.status, resp.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def test_sleep_two_step_distill_and_review_flow(self) -> None:
        status, raw = self._req("GET", "/api/distill")
        self.assertEqual(status, 200)
        self.assertEqual(len(json.loads(raw)["cards"]), 0)
        gv = graph.stats(self.db)["graph_version"]
        status, raw = self._req("POST", "/api/sleep", {"dry_run": True})
        self.assertEqual(status, 200)
        d = json.loads(raw)
        self.assertTrue(d["ok"])
        self.assertEqual(d["report"]["mode"], "dry_run")
        self.assertIsNone(d["backup"])
        self.assertEqual(d["report"]["distill"]["cards"], 1)
        self.assertEqual(graph.stats(self.db)["graph_version"], gv)
        status, _ = self._req("POST", "/api/sleep", {"dry_run": False})
        self.assertEqual(status, 400)
        status, raw = self._req("POST", "/api/sleep", {"dry_run": False, "confirm": True})
        self.assertEqual(status, 200)
        d = json.loads(raw)
        self.assertEqual(d["report"]["status"], "ok")
        self.assertTrue(os.path.exists(d["backup"]))
        self.assertEqual(d["report"]["distill"]["cards"], 1)
        status, raw = self._req("GET", "/api/distill")
        data = json.loads(raw)
        self.assertEqual(len(data["cards"]), 1)
        card = data["cards"][0]
        self.assertEqual(len(card["sources"]), 2)
        self.assertFalse(card["reviewed"])
        cid = card["card_id"]
        status, raw = self._req("POST", "/api/distill/review", {"card_id": cid, "actor": "alice"})
        self.assertEqual(status, 200)
        r1 = json.loads(raw)
        self.assertTrue(r1["ok"])
        status, raw = self._req("POST", "/api/distill/review", {"card_id": cid, "actor": "alice"})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(raw)["retrieval_id"], r1["retrieval_id"])
        status, _ = self._req("POST", "/api/distill/review", {"card_id": cid, "actor": "mallory"})
        self.assertEqual(status, 403)
        status, _ = self._req("POST", "/api/distill/review", {"card_id": cid, "actor": "alice"}, token=False)
        self.assertEqual(status, 403)
        status, _ = self._req("POST", "/api/distill/review", {"card_id": cid, "actor": "alice"},
                              headers={"Origin": "http://evil.example"})
        self.assertEqual(status, 403)
        status, raw = self._req("GET", "/api/distill")
        card = json.loads(raw)["cards"][0]
        self.assertTrue(card["reviewed"])
        self.assertEqual(card["reviewed_retrieval_id"], r1["retrieval_id"])
        status, raw = self._req("GET", "/api/state")
        st = json.loads(raw)
        self.assertEqual(st["weekly"]["distill_cards_total"], 1)
        self.assertEqual(st["weekly"]["distill_reviewed_by_human"], 1)
        status, raw = self._req("GET", "/api/weekly")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(raw)["week"], card["week"])
        status, raw = self._req("GET", "/")
        html = raw.decode("utf-8")
        for label in ("酿", "本周脉搏", "检索次数", "人工反馈", "NREM 是否跑", "distill 产出"):
            self.assertIn(label, html)

    def test_readonly_rejects_new_posts(self) -> None:
        ro, _ = web.start_workbench(self.db, vault_dir=DEMO, cfg_path=self.cfg, port=0, allow_write=False)
        try:
            port = ro.server_address[1]
            for path, body in (("/api/sleep", {"dry_run": True}), ("/api/distill/review", {"card_id": "x", "actor": "alice"})):
                req = urllib.request.Request(
                    f"http://127.0.0.1:{port}{path}", data=json.dumps(body).encode("utf-8"),
                    headers={"X-Wax-Token": ro.ctx.token, "Content-Type": "application/json"}, method="POST",
                )
                with self.assertRaises(urllib.error.HTTPError) as cm:
                    urllib.request.urlopen(req, timeout=10)
                self.assertEqual(cm.exception.code, 403)
        finally:
            ro.shutdown()
            ro.server_close()

    def test_map_dynamic_and_fallback(self) -> None:
        status, raw = self._req("GET", "/map?token=" + self.token, token=False)
        self.assertEqual(status, 200)
        self.assertIn(str(self.ana["meta"]["generated_at"]).encode("utf-8"), raw)
        # change analysis marker -> next request reflects it (no static HTML rewrite)
        self.ana["meta"]["generated_at"] = "M1-DYNAMIC-MARKER"
        with open(self.analysis_path, "w", encoding="utf-8") as f:
            json.dump(self.ana, f, ensure_ascii=False)
        os.utime(self.analysis_path, (time.time() + 2, time.time() + 2))
        status, raw = self._req("GET", "/map?token=" + self.token, token=False)
        self.assertEqual(status, 200)
        self.assertIn(b"M1-DYNAMIC-MARKER", raw)
        # remove analysis.json -> fallback static map remains 200
        os.unlink(self.analysis_path)
        status, raw = self._req("GET", "/map?token=" + self.token, token=False)
        self.assertEqual(status, 200)
        self.assertIn(b"STATIC-MAP", raw)


if __name__ == "__main__":
    unittest.main()
