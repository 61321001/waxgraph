"""Unit tests for waxgraph.facts — the bi-temporal fact layer (no network, no LLM)."""
from __future__ import annotations

import json
import os
import unittest
from contextlib import redirect_stdout
from io import StringIO

from waxgraph import cli, facts, mcp_server
from waxgraph.scanner import DocRecord


def _doc(path="notes/a.md", title="笔记", created="2026-12-01", facts_list=None):
    parts = path.split("/")
    return DocRecord(
        path=path,
        stem=parts[-1].rsplit(".", 1)[0],
        title=title,
        aliases=[],
        category="",
        folder="/".join(parts[:-1]) or "root",
        ring_hint="",
        doc_type="",
        created=created,
        tags=[],
        summary="",
        text="body",
        chars=4,
        bytes_len=6,
        mtime=0.0,
        sha256="",
        links=[],
        facts=facts_list or [],
        chunks=[],
    )


def _raw(text, topic="主题", **kw):
    """scanner 解析出来的原始 dict：所有值都是字符串。"""
    d = {"text": text, "topic": topic}
    d.update({k: str(v) for k, v in kw.items()})
    return d


DEMO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples", "demo-vault")


class TestCollect(unittest.TestCase):
    def test_collect_defaults_and_nullish(self):
        layer = facts.collect([_doc(created="", facts_list=[
            {"key": "k1", "topic": "T", "text": "甲", "status": "verified",
             "supersedes": "null", "valid_from": "", "valid_until": "None"},
        ])])
        f = layer.facts[0]
        self.assertEqual(f.key, "k1")
        self.assertIsNone(f.supersedes)
        self.assertIsNone(f.valid_until)
        self.assertIsNone(f.valid_from)          # 空串且文档 created 缺省时
        self.assertEqual(f.status, "verified")
        self.assertEqual(f.confidence, 1.0)
        self.assertEqual(f.source, "notes/a.md")

    def test_missing_key_gets_stable_auto_key(self):
        layer = facts.collect([_doc(facts_list=[_raw("没有 key 的事实")])])
        f = layer.facts[0]
        self.assertTrue(f.key.startswith("auto-"))
        self.assertEqual(f.key, facts.auto_key("主题", "没有 key 的事实"))

    def test_valid_from_falls_back_to_doc_created(self):
        layer = facts.collect([_doc(created="2026-12-01", facts_list=[_raw("x")])])
        self.assertEqual(layer.facts[0].valid_from, "2026-12-01")
        self.assertEqual(layer.facts[0].recorded_at, "2026-12-01")

    def test_non_dict_and_empty_text_survive_for_lint(self):
        layer = facts.collect([_doc(facts_list=["garbage", {"key": "empty"}])])
        self.assertEqual(len(layer.facts), 1)      # garbage 被跳过
        self.assertEqual(layer.facts[0].text, "")
        self.assertIn("missing_text", {i.code for i in layer.issues})


class TestSupersession(unittest.TestCase):
    def _layer(self):
        return facts.collect([_doc(facts_list=[
            _raw("旧方案", key="old", status="verified", valid_from="2026-01-01"),
            _raw("新方案", key="new", status="verified", valid_from="2026-06-01", supersedes="old"),
        ])])

    def test_old_marked_superseded_and_linked(self):
        layer = self._layer()
        old, new = layer.by_key["old"], layer.by_key["new"]
        self.assertEqual(old.status, "superseded")
        self.assertEqual(old.superseded_by, "new")
        self.assertEqual(new.status, "verified")
        self.assertIsNone(new.superseded_by)
        self.assertEqual(old.valid_until, "2026-06-01")   # 自动闭合
        self.assertEqual(layer.issues, [])

    def test_active_window(self):
        layer = self._layer()
        self.assertEqual([f.key for f in layer.active("2025-12-31")], [])
        self.assertEqual([f.key for f in layer.active("2026-03-01")], ["old"])
        self.assertEqual([f.key for f in layer.active("2026-07-01")], ["new"])

    def test_dangling_and_self(self):
        layer = facts.collect([_doc(facts_list=[
            _raw("a", key="a", supersedes="missing"),
            _raw("b", key="b", supersedes="b"),
        ])])
        codes = {i.code for i in layer.issues}
        self.assertIn("dangling_supersedes", codes)
        self.assertIn("self_supersede", codes)

    def test_cycle_detected(self):
        layer = facts.collect([_doc(facts_list=[
            _raw("a", key="a", supersedes="b"),
            _raw("b", key="b", supersedes="a"),
        ])])
        self.assertIn("supersession_cycle", {i.code for i in layer.issues})

    def test_chain_supersedes_both_ways(self):
        layer = facts.collect([_doc(facts_list=[
            _raw("v1", key="v1", valid_from="2026-01-01"),
            _raw("v2", key="v2", valid_from="2026-02-01", supersedes="v1"),
            _raw("v3", key="v3", valid_from="2026-03-01", supersedes="v2"),
        ])])
        b = layer.by_key
        self.assertEqual((b["v1"].status, b["v1"].superseded_by), ("superseded", "v2"))
        self.assertEqual((b["v2"].status, b["v2"].superseded_by), ("superseded", "v3"))
        self.assertEqual((b["v3"].status, b["v3"].superseded_by), ("verified", None))
        self.assertEqual([f.key for f in layer.active("2026-03-15")], ["v3"])


class TestStates(unittest.TestCase):
    def test_expired_by_valid_until(self):
        layer = facts.collect([_doc(facts_list=[
            _raw("x", key="x", valid_from="2026-01-01", valid_until="2026-02-01"),
        ])])
        f = layer.facts[0]
        self.assertEqual(f.state("2026-01-15"), "active")
        self.assertEqual(f.state("2026-03-01"), "expired")
        self.assertEqual(layer.active("2026-03-01"), [])

    def test_retracted_is_tombstone(self):
        layer = facts.collect([_doc(facts_list=[
            _raw("x", key="x", status="retracted", valid_from="2020-01-01"),
        ])])
        self.assertEqual(layer.facts[0].state("2026-12-15"), "retracted")
        self.assertEqual(layer.active("2026-12-15"), [])
        self.assertEqual(layer.timeline(), layer.facts)   # 仍保留在历史里

    def test_hypothesis_excluded_by_default(self):
        layer = facts.collect([_doc(facts_list=[
            _raw("猜", key="h", status="hypothesis", valid_from="2020-01-01"),
        ])])
        self.assertEqual(layer.active("2026-12-15"), [])
        got = layer.active("2026-12-15", include_hypothesis=True)
        self.assertEqual([f.key for f in got], ["h"])

    def test_future_fact_not_active_yet(self):
        layer = facts.collect([_doc(facts_list=[
            _raw("未来", key="f", valid_from="2030-01-01"),
        ])])
        self.assertEqual(layer.facts[0].state("2026-12-15"), "future")
        self.assertEqual(layer.active("2026-12-15"), [])


class TestLintAndConflicts(unittest.TestCase):
    def test_date_and_status_issues(self):
        layer = facts.collect([_doc(facts_list=[
            _raw("a", key="a", valid_from="2026/01/01"),
            _raw("b", key="b", valid_from="2026-02-01", valid_until="2026-01-01"),
            _raw("c", key="c", status="maybe"),
        ])])
        codes = {i.code for i in layer.issues}
        self.assertTrue({"invalid_date", "bad_range", "unknown_status"} <= codes)

    def test_duplicate_key(self):
        layer = facts.collect([
            _doc("a.md", facts_list=[_raw("x", key="k")]),
            _doc("b.md", facts_list=[_raw("y", key="k")]),
        ])
        self.assertIn("duplicate_key", {i.code for i in layer.issues})

    def test_active_conflict_detected(self):
        layer = facts.collect([_doc(facts_list=[
            _raw("A 说 1", key="a", valid_from="2026-01-01"),
            _raw("B 说 2", topic="主题", key="b", valid_from="2026-01-01"),
        ])])
        self.assertEqual(len(layer.conflicts), 1)
        self.assertEqual(layer.conflicts[0].key_a, "a")

    def test_superseded_pair_is_not_conflict(self):
        layer = facts.collect([_doc(facts_list=[
            _raw("旧", key="a", valid_from="2026-01-01"),
            _raw("新", key="b", valid_from="2026-06-01", supersedes="a"),
        ])])
        self.assertEqual(layer.conflicts, [])

    def test_different_topics_do_not_conflict(self):
        layer = facts.collect([_doc(facts_list=[
            _raw("甲", topic="T1", key="a"),
            _raw("乙", topic="T2", key="b"),
        ])])
        self.assertEqual(layer.conflicts, [])


class TestDemoVault(unittest.TestCase):
    def test_demo_facts_counts(self):
        layer = facts.collect_vault(DEMO)
        st = layer.stats(as_of="2026-12-15")
        self.assertEqual(st["total"], 14)
        self.assertEqual(st["active"], 8)
        self.assertEqual(st["superseded"], 6)
        self.assertEqual(st["issues"], 0)
        self.assertEqual(st["conflicts"], 0)

    def test_demo_supersession_chain(self):
        layer = facts.collect_vault(DEMO)
        old = layer.by_key["policy-a-old"]
        self.assertEqual(old.status, "superseded")
        self.assertEqual(old.superseded_by, "policy-a-new")
        self.assertEqual(
            [f.key for f in layer.active("2026-11-20", topic="索引策略")],
            ["policy-a-new"],
        )
        self.assertEqual(
            [f.key for f in layer.active("2026-10-15", topic="索引策略")],
            ["policy-a-old"],
        )

    def test_render_markdown(self):
        layer = facts.collect_vault(DEMO)
        md = facts.render_markdown(layer, vault="demo", as_of="2026-12-15")
        self.assertIn("索引策略", md)
        self.assertIn("14 facts", md)

    def test_cli_facts_json(self):
        buf = StringIO()
        with redirect_stdout(buf):
            rc = cli.main(["facts", DEMO, "--json", "--as-of", "2026-12-15"])
        self.assertEqual(rc, 0)
        data = json.loads(buf.getvalue())
        self.assertEqual(data["stats"]["total"], 14)
        self.assertEqual(len(data["facts"]), 14)
        self.assertEqual(len(data["conflicts"]), 0)

    def test_cli_issues_clean(self):
        buf = StringIO()
        with redirect_stdout(buf):
            rc = cli.main(["facts", DEMO, "--issues", "--as-of", "2026-12-15"])
        self.assertEqual(rc, 0)
        self.assertIn("no integrity issues", buf.getvalue())


class TestMCPFacts(unittest.TestCase):
    def test_tool_registered(self):
        names = {t["name"] for t in mcp_server.TOOLS}
        self.assertIn("wax_facts", names)

    def _call(self, **args):
        return mcp_server.handle_request({
            "jsonrpc": "2.0", "id": 1, "method": "tools/call",
            "params": {"name": "wax_facts", "arguments": args},
        }, db_path="", vault_dir=DEMO)

    def test_active_only_and_history(self):
        text = self._call(as_of="2026-12-15", topic="索引策略")["result"]["content"][0]["text"]
        self.assertIn("policy-a-new", text)
        self.assertNotIn("policy-a-old", text)
        text = self._call(as_of="2026-12-15", topic="索引策略", include_history=True)["result"]["content"][0]["text"]
        self.assertIn("policy-a-old", text)

    def test_requires_vault(self):
        resp = mcp_server.handle_request({
            "jsonrpc": "2.0", "id": 1, "method": "tools/call",
            "params": {"name": "wax_facts", "arguments": {}},
        }, db_path="", vault_dir=None)
        self.assertTrue(resp["result"]["isError"])
        self.assertIn("--vault", resp["result"]["content"][0]["text"])


if __name__ == "__main__":
    unittest.main()
