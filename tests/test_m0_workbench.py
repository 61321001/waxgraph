"""M0 acceptance tests: shared core, actor auth, hidden-hypothesis search, SQLite concurrency,
local workbench security, and the `waxgraph init` smoke."""
from __future__ import annotations

import concurrent.futures
import http.client
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
import urllib.error
import urllib.parse
import urllib.request
from unittest import mock

from waxgraph import cartography, core, embeddings, graph, mcp_server, scanner, sleep, topology, web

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


def _make_db(td: str, actors: tuple[str, ...] = ("alice", "bob")) -> tuple[str, str]:
    db = os.path.join(td, "waxgraph.db")
    cfg = os.path.join(td, "waxgraph.json")
    sleep.ensure_config(cfg)
    with open(cfg, encoding="utf-8") as f:
        raw = json.load(f)
    raw["human_actors"] = list(actors)
    with open(cfg, "w", encoding="utf-8") as f:
        json.dump(raw, f, ensure_ascii=False, indent=2)
    docs, ana = _demo_analysis()
    graph.build_graph_db(docs, ana, db)
    return db, cfg


def _hyp_ids(db: str, limit: int = 4) -> list[int]:
    conn = graph.connect(db, readonly=True)
    try:
        return [r[0] for r in conn.execute(
            "SELECT id FROM edges WHERE status='hypothesis' ORDER BY id LIMIT ?", (limit,))]
    finally:
        conn.close()


class TestActorAuth(unittest.TestCase):
    def setUp(self) -> None:
        self.td = tempfile.mkdtemp(prefix="waxgraph_m0_auth_")
        self.db, self.cfg = _make_db(self.td)
        self.eid = _hyp_ids(self.db)[0]
        self.assertIsInstance(self.eid, int)

    def tearDown(self) -> None:
        shutil.rmtree(self.td, ignore_errors=True)

    def test_web_vote_requires_human_actor(self) -> None:
        bad = sleep.record_feedback(self.db, "accepted", edge_id=self.eid, actor="mallory",
                                    cfg_path=self.cfg, via="web")
        self.assertFalse(bad["ok"])
        self.assertIn("human_actors", bad["error"])
        good = sleep.record_feedback(self.db, "accepted", edge_id=self.eid, actor="alice",
                                     cfg_path=self.cfg, via="web")
        self.assertTrue(good["ok"])
        self.assertEqual(good["vote"], "human")
        self.assertEqual(good["verified_count"], 1)
        self.assertEqual(good["status"], "hypothesis -> hypothesis")

    def test_agent_votes_never_promote_expire_or_retract(self) -> None:
        # Spoofing human names over MCP must still count only as an agent signal.
        for actor in ("alice", "bob", "carol"):
            r = sleep.record_feedback(self.db, "accepted", edge_id=self.eid, actor=actor,
                                      cfg_path=self.cfg, via="mcp")
            self.assertTrue(r["ok"])
            self.assertEqual(r["vote"], "agent")
            self.assertEqual(r["verified_count"], 0)
            self.assertEqual(r["status"], "hypothesis -> hypothesis")
        stats = graph.stats(self.db)
        self.assertEqual(stats["by_status"].get("hypothesis"), 4)

        # Agent rejection only downweights a hypothesis, without adding persistent veto memory.
        rej = sleep.record_feedback(self.db, "rejected", edge_id=self.eid, actor="dave",
                                    cfg_path=self.cfg, via="mcp")
        self.assertTrue(rej["ok"])
        self.assertTrue(rej["status"].endswith("hypothesis"))
        self.assertEqual(graph.stats(self.db)["rejected_memory"], 0)

        # Two distinct human votes promote; one spoofed MCP vote must not.
        first = sleep.record_feedback(self.db, "accepted", edge_id=self.eid, actor="alice",
                                      cfg_path=self.cfg, via="web")
        self.assertEqual(first["verified_count"], 1)
        spoof = sleep.record_feedback(self.db, "accepted", edge_id=self.eid, actor="bob",
                                      cfg_path=self.cfg, via="mcp")
        self.assertEqual(spoof["verified_count"], 1)
        second = sleep.record_feedback(self.db, "accepted", edge_id=self.eid, actor="bob",
                                       cfg_path=self.cfg, via="web")
        self.assertEqual(second["action"], "promoted_to_verified")
        self.assertEqual(second["status"], "hypothesis -> verified")

        # An agent must not retract a verified edge either.
        not_retracted = sleep.record_feedback(self.db, "rejected", edge_id=self.eid, actor="bob",
                                              cfg_path=self.cfg, via="mcp")
        self.assertEqual(not_retracted["status"], "verified -> verified")
        human_retract = sleep.record_feedback(self.db, "rejected", edge_id=self.eid, actor="bob",
                                              cfg_path=self.cfg, via="web")
        self.assertEqual(human_retract["action"], "retracted")
        self.assertEqual(human_retract["status"], "verified -> retracted")

    def test_human_reject_expires_hypothesis_and_remembers(self) -> None:
        ids = _hyp_ids(self.db, 2)
        r = sleep.record_feedback(self.db, "rejected", edge_id=ids[1], actor="alice",
                                  cfg_path=self.cfg, via="web")
        self.assertEqual(r["action"], "expired_hypothesis")
        self.assertEqual(graph.stats(self.db)["rejected_memory"], 1)

    def test_feedback_events_via_column_migration(self) -> None:
        conn = sqlite3.connect(self.db)
        conn.execute("DROP TABLE IF EXISTS feedback_events")
        conn.execute(
            "CREATE TABLE feedback_events ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, edge_id INTEGER NOT NULL, verdict TEXT NOT NULL, "
            "actor TEXT NOT NULL, evidence TEXT DEFAULT '', note TEXT DEFAULT '', idem_key TEXT UNIQUE, "
            "created_at TEXT NOT NULL)"
        )
        conn.commit()
        conn.close()
        r = sleep.record_feedback(self.db, "accepted", edge_id=self.eid, actor="alice",
                                  cfg_path=self.cfg, via="web")
        self.assertTrue(r["ok"])
        conn = sqlite3.connect(self.db)
        cols = {row[1] for row in conn.execute("PRAGMA table_info(feedback_events)").fetchall()}
        row = conn.execute("SELECT via, actor FROM feedback_events ORDER BY id DESC LIMIT 1").fetchone()
        conn.close()
        self.assertIn("via", cols)
        self.assertEqual(tuple(row), ("web", "alice"))

    def test_mcp_tool_feedback_is_agent_vote_even_with_human_name(self) -> None:
        resp = mcp_server.handle_request(
            {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
             "params": {"name": "wax_feedback",
                        "arguments": {"verdict": "accepted", "edge_id": self.eid, "actor": "alice"}}},
            self.db, cfg_path=self.cfg, read_only=False,
        )
        self.assertFalse(resp["result"]["isError"])
        data = json.loads(resp["result"]["content"][0]["text"])
        self.assertEqual(data["vote"], "agent")
        self.assertEqual(data["verified_count"], 0)
        self.assertEqual(data["status"], "hypothesis -> hypothesis")
        # read-only server refuses the write tool outright
        denied = mcp_server.handle_request(
            {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
             "params": {"name": "wax_feedback", "arguments": {"verdict": "accepted", "edge_id": self.eid}}},
            self.db, cfg_path=self.cfg, read_only=True,
        )
        self.assertTrue(denied["result"]["isError"])


class TestSearchCore(unittest.TestCase):
    def setUp(self) -> None:
        self.td = tempfile.mkdtemp(prefix="waxgraph_m0_search_")
        self.db, self.cfg = _make_db(self.td)

    def tearDown(self) -> None:
        shutil.rmtree(self.td, ignore_errors=True)

    def test_structured_search_exposes_retrieval_id_hypotheses_snippets(self) -> None:
        res = graph.search_graph(self.db, "睡眠 记忆", log=True, vault_dir=DEMO)
        self.assertTrue(res["found"])
        self.assertIsInstance(res["retrieval_id"], int)
        self.assertTrue(res["results"])
        self.assertTrue(res["results"][0]["snippet"])
        self.assertTrue(res["pending_relations"])
        for rel in res["pending_relations"]:
            self.assertEqual(rel["status"], "hypothesis")
            self.assertIn("edge_id", rel)
        self.assertTrue(any(r["pending_count"] for r in res["results"]))
        text = graph.format_search_md(res)
        self.assertIn(f"retrieval_id: {res['retrieval_id']}", text)
        self.assertIn("Pending hypothesis links", text)
        self.assertIn("hypothesis", text)

        before = graph.stats(self.db)["retrievals_logged"]
        res2 = graph.search_graph(self.db, "睡眠 记忆", log=False, vault_dir=DEMO)
        self.assertIsNone(res2["retrieval_id"])
        self.assertEqual(graph.stats(self.db)["retrievals_logged"], before)

    def test_mcp_and_shared_core_return_identical_text(self) -> None:
        self.assertIs(mcp_server.handle_request, core.handle_request)
        with mock.patch("waxgraph.graph._log_retrieval", return_value=4242):
            direct = core.search_text(self.db, "睡眠 记忆", vault_dir=DEMO)
            resp = mcp_server.handle_request(
                {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                 "params": {"name": "wax_search", "arguments": {"query": "睡眠 记忆"}}},
                self.db, vault_dir=DEMO,
            )
        norm = lambda s: re.sub(r"\| \d+ ms\n", "| X ms\n", s)
        self.assertEqual(norm(resp["result"]["content"][0]["text"]), norm(direct))
        self.assertIn("retrieval_id: 4242", direct)

    def test_no_match_is_still_friendly(self) -> None:
        res = graph.search_graph(self.db, "zzzxqwertyuiopasdfgh", log=False)
        self.assertFalse(res["found"])
        self.assertIn("No matching seed nodes found", graph.format_search_md(res))


class TestSQLiteConcurrency(unittest.TestCase):
    def setUp(self) -> None:
        self.td = tempfile.mkdtemp(prefix="waxgraph_m0_sqlite_")
        self.db, self.cfg = _make_db(self.td)
        self.ids = _hyp_ids(self.db, 2)

    def tearDown(self) -> None:
        shutil.rmtree(self.td, ignore_errors=True)

    def test_busy_timeout_is_explicit(self) -> None:
        for readonly, expected in ((True, 5000), (False, 30000)):
            conn = graph.connect(self.db, readonly=readonly)
            try:
                self.assertEqual(conn.execute("PRAGMA busy_timeout").fetchone()[0], expected)
            finally:
                conn.close()

    def test_optimistic_lock_conflict_is_retried_once(self) -> None:
        original = graph.bump_graph_version_cas
        calls = {"n": 0}

        def flaky(conn, expected_version):
            calls["n"] += 1
            if calls["n"] == 1:
                raise RuntimeError("Optimistic lock conflict: expected graph_version=1, actual=2")
            return original(conn, expected_version)

        with mock.patch("waxgraph.graph.bump_graph_version_cas", side_effect=flaky):
            res = sleep.record_feedback(self.db, "accepted", edge_id=self.ids[0], actor="alice",
                                        cfg_path=self.cfg, via="web")
        self.assertTrue(res["ok"])
        self.assertEqual(calls["n"], 2)
        self.assertEqual(res["verified_count"], 1)  # the failed attempt was rolled back, not double-counted

    def test_concurrent_human_votes_do_not_raise(self) -> None:
        ids = _hyp_ids(self.db, 2)
        barrier = __import__("threading").Barrier(len(ids))

        def vote(eid: int, actor: str):
            barrier.wait(timeout=10)
            return sleep.record_feedback(self.db, "accepted", edge_id=eid, actor=actor,
                                         cfg_path=self.cfg, via="web")

        with concurrent.futures.ThreadPoolExecutor(max_workers=len(ids)) as ex:
            futures = [ex.submit(vote, eid, "alice") for eid in ids]
            results = [f.result(timeout=20) for f in futures]
        self.assertTrue(all(r["ok"] for r in results), results)
        self.assertEqual([r["verified_count"] for r in results], [1, 1])


class TestWebWorkbench(unittest.TestCase):
    def setUp(self) -> None:
        self.td = tempfile.mkdtemp(prefix="waxgraph_m0_web_")
        self.db, self.cfg = _make_db(self.td)
        docs, ana = _demo_analysis()
        cartography.write_honeycomb_html(ana, os.path.join(self.td, "honeycomb_map.html"))
        self.server, self.thread = web.start_workbench(self.db, vault_dir=DEMO, cfg_path=self.cfg,
                                                       port=0, allow_write=True)
        self.port = self.server.server_address[1]
        self.token = self.server.ctx.token
        self.base = f"http://127.0.0.1:{self.port}"

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        shutil.rmtree(self.td, ignore_errors=True)

    def _request(self, method: str, path: str, body: dict | None = None,
                 headers: dict | None = None, token: bool = True) -> tuple[int, bytes]:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        h = {"Content-Type": "application/json"} if body is not None else {}
        if token:
            h["X-Wax-Token"] = self.token
        if headers:
            h.update(headers)
        req = urllib.request.Request(self.base + path, data=data, headers=h, method=method)
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                return resp.status, resp.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def test_page_state_search_review_map_note(self) -> None:
        status, raw = self._request("GET", "/", token=False)
        self.assertEqual(status, 200)
        html = raw.decode("utf-8")
        self.assertIn("问你的知识库", html)
        self.assertIn("/api/search", html)

        status, _ = self._request("GET", "/api/state", token=False)
        self.assertEqual(status, 403)
        status, raw = self._request("GET", "/api/state")
        self.assertEqual(status, 200)
        st = json.loads(raw)
        self.assertTrue(st["ok"])
        self.assertTrue(st["write_enabled"])
        self.assertEqual(st["human_actors"], ["alice", "bob"])
        self.assertGreaterEqual(st["pending_hypotheses"], 1)

        status, raw = self._request("GET", "/api/search?q=" + urllib.parse.quote("睡眠 记忆"))
        self.assertEqual(status, 200)
        search = json.loads(raw)["search"]
        self.assertTrue(search["results"])
        self.assertTrue(search["results"][0]["snippet"])
        self.assertIsInstance(search["retrieval_id"], int)
        self.assertTrue(search["pending_relations"])

        status, raw = self._request("GET", "/api/review")
        self.assertEqual(status, 200)
        items = json.loads(raw)["items"]
        self.assertGreaterEqual(len(items), 1)
        self.assertEqual(items[0]["status"], "hypothesis")

        status, raw = self._request("GET", "/map?token=" + self.token, token=False)
        self.assertEqual(status, 200)
        self.assertIn(b"<html", raw.lower())

        path = items[0]["src_path"]
        status, raw = self._request("GET", "/api/note?path=" + urllib.parse.quote(path))
        self.assertEqual(status, 200)
        note = json.loads(raw)
        self.assertTrue(note["ok"])
        self.assertTrue(note["text"])

        status, _ = self._request("GET", "/api/note?path=" + urllib.parse.quote("../../README.md"))
        self.assertEqual(status, 404)

    def test_feedback_security_and_write_path(self) -> None:
        status, raw = self._request("GET", "/api/review")
        items = json.loads(raw)["items"]
        eid = items[0]["id"]

        status, _ = self._request("POST", "/api/feedback",
                                  {"edge_id": eid, "verdict": "accepted", "actor": "alice"}, token=False)
        self.assertEqual(status, 403)
        status, _ = self._request("POST", "/api/feedback",
                                  {"edge_id": eid, "verdict": "accepted", "actor": "alice"},
                                  headers={"Origin": "http://evil.example"})
        self.assertEqual(status, 403)
        status, _ = self._request("POST", "/api/feedback",
                                  {"edge_id": eid, "verdict": "accepted", "actor": "mallory"})
        self.assertEqual(status, 403)

        status, raw = self._request("POST", "/api/feedback",
                                    {"edge_id": eid, "verdict": "accepted", "actor": "alice"})
        self.assertEqual(status, 200)
        res = json.loads(raw)
        self.assertTrue(res["ok"])
        self.assertEqual(res["vote"], "human")
        self.assertEqual(res["verified_count"], 1)

        # Bad Host header (DNS-rebinding guard) — use http.client so it is not overridden.
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.request("GET", "/api/state", headers={"Host": "evil.example", "X-Wax-Token": self.token})
        resp = conn.getresponse()
        resp.read()
        conn.close()
        self.assertEqual(resp.status, 403)

    def test_readonly_mode_rejects_feedback(self) -> None:
        ro, _ = web.start_workbench(self.db, vault_dir=DEMO, cfg_path=self.cfg, port=0, allow_write=False)
        try:
            status, raw = self._request("GET", "/api/review")
            eid = json.loads(raw)["items"][0]["id"]
            ro_port = ro.server_address[1]
            req = urllib.request.Request(
                f"http://127.0.0.1:{ro_port}/api/feedback",
                data=json.dumps({"edge_id": eid, "verdict": "accepted", "actor": "alice"}).encode(),
                headers={"X-Wax-Token": ro.ctx.token, "Content-Type": "application/json"},
                method="POST",
            )
            with self.assertRaises(urllib.error.HTTPError) as cm:
                urllib.request.urlopen(req, timeout=10)
            self.assertEqual(cm.exception.code, 403)
        finally:
            ro.shutdown()
            ro.server_close()

    def test_search_requires_token(self) -> None:
        status, _ = self._request("GET", "/api/search?q=" + urllib.parse.quote("睡眠"), token=False)
        self.assertEqual(status, 403)


class TestInitCli(unittest.TestCase):
    def test_init_non_interactive_idempotent_and_gbk_safe(self) -> None:
        td = tempfile.mkdtemp(prefix="waxgraph_m0_init_")
        vault = os.path.join(td, "vault")
        shutil.copytree(DEMO, vault)
        env = dict(os.environ)
        env["PYTHONIOENCODING"] = "utf-8"
        cmd = [sys.executable, "-m", "waxgraph.cli", "init", "--vault", vault,
               "--non-interactive", "--human-actor", "alice", "--port", "8799"]
        try:
            proc = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, timeout=240)
            self.assertEqual(proc.returncode, 0, proc.stderr.decode("utf-8", "replace"))
            out = proc.stdout.decode("utf-8", "replace")
            self.assertIn("本地工作台", out)
            self.assertIn("token=", out)
            self.assertNotIn("按 Ctrl+C", out)
            state = os.path.join(vault, ".waxgraph")
            db = os.path.join(state, "waxgraph.db")
            cfg = os.path.join(state, "waxgraph.json")
            self.assertTrue(os.path.exists(db))
            self.assertTrue(os.path.exists(os.path.join(state, "honeycomb_map.html")))
            self.assertTrue(os.path.exists(os.path.join(state, "analysis.json")))
            with open(cfg, encoding="utf-8") as f:
                raw = json.load(f)
            self.assertIn("alice", raw["human_actors"])
            self.assertEqual(len(raw["web_token_hex"]), 64)
            self.assertIn("distill_backend", raw)
            self.assertIn("llm_base_url", raw)
            self.assertGreaterEqual(graph.stats(db)["by_status"].get("hypothesis", 0), 3)

            eid = _hyp_ids(db)[0]
            voted = sleep.record_feedback(db, "accepted", edge_id=eid, actor="alice", cfg_path=cfg, via="web")
            self.assertEqual(voted["verified_count"], 1)

            # Second init must not rebuild (feedback survives) and must keep the token.
            proc2 = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, timeout=240)
            self.assertEqual(proc2.returncode, 0, proc2.stderr.decode("utf-8", "replace"))
            self.assertIn("跳过重新 build", proc2.stdout.decode("utf-8", "replace"))
            self.assertIn("人工票", proc2.stdout.decode("utf-8", "replace"))
            with open(cfg, encoding="utf-8") as f:
                raw2 = json.load(f)
            self.assertEqual(raw2["web_token_hex"], raw["web_token_hex"])
            conn = graph.connect(db, readonly=True)
            row = conn.execute("SELECT verified_count, status FROM edges WHERE id=?", (eid,)).fetchone()
            conn.close()
            self.assertEqual(row[0], 1)
            self.assertEqual(row[1], "hypothesis")

            # GBK console must not crash (UnicodeEncodeError guarded by errors=replace).
            env_gbk = dict(env)
            env_gbk["PYTHONIOENCODING"] = "gbk"
            proc3 = subprocess.run(cmd, cwd=ROOT, env=env_gbk, capture_output=True, timeout=240)
            self.assertEqual(proc3.returncode, 0, proc3.stderr.decode("utf-8", "replace"))
            self.assertIn("本地工作台", proc3.stdout.decode("gbk", "replace"))
        finally:
            shutil.rmtree(td, ignore_errors=True)


class TestM0RetrievalBaseline(unittest.TestCase):
    def test_public_fixture_top3_hits_and_chinese_coverage(self) -> None:
        qpath = os.path.join(ROOT, "benchmarks", "m0_retrieval_questions.json")
        with open(qpath, encoding="utf-8") as f:
            spec = json.load(f)
        td = tempfile.mkdtemp(prefix="waxgraph_m0_retrieval_")
        try:
            db, _ = _make_db(td)
            hits = 0
            chinese = 0
            details = []
            for q in spec["questions"]:
                if q["lang"] == "zh":
                    chinese += 1
                res = graph.search_graph(db, q["query"], log=False, vault_dir=DEMO)
                top3 = [r["path"] for r in res["results"][:3]]
                ok = q["expected_path"] in top3
                hits += int(ok)
                details.append((q["id"], ok, q["query"], top3))
            self.assertGreaterEqual(chinese, spec["threshold"]["chinese_questions_min"])
            self.assertGreaterEqual(hits, spec["threshold"]["top3_hits_min"], details)
            self.assertEqual(len(spec["questions"]), 10)
        finally:
            shutil.rmtree(td, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
