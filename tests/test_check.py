"""Tests for the acceptance loop: ``analyse --save`` and ``waxgraph check``."""
from __future__ import annotations

import io
import json
import os
import shutil
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

from waxgraph import acceptance, cli

HERE = os.path.dirname(os.path.abspath(__file__))
DEMO = os.path.join(HERE, "..", "examples", "demo-vault")


def _run(args):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        rc = cli.main(args)
    return rc, out.getvalue(), err.getvalue()


class TestAcceptanceLoop(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="waxgraph_check_")
        self.vault = os.path.join(self.td, "vault")
        shutil.copytree(DEMO, self.vault)

    def tearDown(self):
        shutil.rmtree(self.td, ignore_errors=True)

    def _save(self):
        rc, out, _ = _run(["analyse", self.vault, "--save", "--json"])
        self.assertEqual(rc, 0)
        payload = json.loads(out)
        self.assertIn("baseline_saved", payload)
        return payload["baseline_saved"]

    def _check_json(self):
        rc, out, _ = _run(["check", self.vault, "--json"])
        return rc, json.loads(out)

    def test_save_creates_baseline_with_evidence(self):
        path = self._save()
        self.assertTrue(os.path.isfile(path))
        with open(path, encoding="utf-8") as f:
            b = json.load(f)
        self.assertEqual(b["version"], 1)
        self.assertEqual(b["n_docs"], 72)
        self.assertIn("docs", b)
        self.assertEqual(len(b["docs"]), 72)
        self.assertIn("doc_hashes", b)
        self.assertIn("doc_links", b)
        self.assertIn("L_folder", b["metrics"])
        self.assertTrue(b["holes"])
        self.assertTrue(b["prescriptions"])
        self.assertIn("message", b["prescriptions"][0])

    def test_check_without_changes_is_rejected(self):
        self._save()
        rc, res = self._check_json()
        self.assertEqual(rc, 2)
        self.assertFalse(res["accepted"])
        self.assertFalse(res["gates"]["changes"])
        self.assertEqual(res["changes"], {"new": [], "changed": [], "removed": []})

    def test_check_missing_baseline(self):
        rc, out, err = _run(["check", self.vault])
        self.assertEqual(rc, 2)
        self.assertIn("baseline not found", (out + err).lower())

    def test_closing_a_hole_accepts(self):
        self._save()
        with open(os.path.join(self.vault, "projects", "因果推断.md"), "w", encoding="utf-8") as f:
            f.write("---\ntitle: 因果推断\ncreated: 2026-12-15\n---\n\n# 因果推断\n\n"
                    "因果推断研究干预一个变量之后结果会怎样变化，而不只是观察到两个变量同时出现。观察数据中的相关性可能来自混杂因素、反向因果或选择偏差，因此需要明确假设、识别策略与反事实定义。\n\n"
                    "实际分析时，先写下目标变量、可能的混杂因素与可观测的替代指标，再选择相对可信的方法并说明结论的适用范围与失效条件。\n")
        rc, res = self._check_json()
        self.assertEqual(rc, 0)
        self.assertTrue(res["accepted"])
        self.assertTrue(res["gates"]["hole_closed"])
        self.assertIn("因果推断", res["holes"]["closed"])
        self.assertIn("fill_hole:因果推断", res["prescriptions"]["addressed"])

    def test_bridging_a_topic_pair_accepts(self):
        self._save()
        with open(os.path.join(self.vault, "projects", "bayes-mutual-info.md"), "w", encoding="utf-8") as f:
            f.write("---\ntitle: 贝叶斯更新与互信息\ncreated: 2026-12-15\n---\n\n"
                    "# 贝叶斯更新与互信息\n\n"
                    "贝叶斯更新描述信念如何随新证据变化：先验概率与似然相乘得到后验。互信息衡量两个随机变量共享的信息量，也等于观察一个变量后另一个变量不确定性的平均减少量。\n\n"
                    "两者在信息论视角下相连：一次观察的贝叶斯更新所带来的平均信息增益与互信息相关，因此可以用预期信息增益判断下一条证据是否值得收集。这里把它连接到 [[贝叶斯更新]] 与 [[互信息]]。\n")
        rc, res = self._check_json()
        self.assertEqual(rc, 0)
        self.assertTrue(res["accepted"])
        self.assertTrue(res["gates"]["bridge_formed"])
        self.assertIn({"a": "贝叶斯更新", "b": "互信息"}, res["bridges"]["topics_addressed"])
        self.assertIn("explore:贝叶斯更新::互信息", res["prescriptions"]["addressed"])

    def test_l_drop_and_rank_up_gates(self):
        path = self._save()
        with open(path, encoding="utf-8") as f:
            b = json.load(f)
        # Force the two metric gates that are hard to trigger with a tiny note.
        b["metrics"]["L_macro"] = b["metrics"]["L_macro"] + 0.5
        if b.get("summary", {}).get("authored"):
            b["summary"]["authored"]["_er_ratio"] = 0.001
        acceptance.save_baseline(path, b)
        with open(os.path.join(self.vault, "projects", "note.md"), "w", encoding="utf-8") as f:
            f.write("---\ntitle: 一条普通笔记\ncreated: 2026-12-15\n---\n\n# 一条普通笔记\n\n"
                    "这是一条用于验证结构性验收门的普通笔记，它记录了一个新想到的问题，并描述了观察到的现象、可能的解释与下一步的检验方式。\n\n"
                    "研究笔记应当保留判断的依据与反例，同时说明在什么条件下原有假设会被推翻，这样后续检索和复盘才能区分猜想与已验证的结论，避免把统计巧合误认为稳定规律。\n")
        rc, res = self._check_json()
        self.assertEqual(rc, 0)
        self.assertTrue(res["gates"]["l_down"])
        self.assertTrue(res["gates"]["rank_up"])
        self.assertTrue(res["accepted"])

    def test_render_is_bilingual(self):
        self._save()
        res = json.loads(_run(["check", self.vault, "--json"])[1])
        en = acceptance.render(res, "en")
        zh = acceptance.render(res, "zh")
        self.assertIn("Structural gate (signal only — not proof of usefulness): REJECTED", en)
        self.assertIn("结构门控（仅结构信号，不证明知识变好）：未通过", zh)
        self.assertIn("Metrics:", en)
        self.assertIn("对比：", zh)

    def test_placeholder_hole_is_rejected(self):
        self._save()
        with open(os.path.join(self.vault, "projects", "因果推断.md"), "w", encoding="utf-8") as f:
            f.write("---\ntitle: 因果推断\ncreated: 2026-12-15\n---\n\n# 因果推断\n\n因果推断是研究干预效果的框架。\n")
        rc, res = self._check_json()
        self.assertEqual(rc, 2)
        self.assertFalse(res["accepted"])
        self.assertFalse(res["gates"]["substantive"])
        self.assertFalse(res["gates"]["hole_closed"])
        self.assertFalse(res["substance"][0]["substantive"])

    def test_pure_links_are_rejected(self):
        self._save()
        with open(os.path.join(self.vault, "projects", "bridge.md"), "w", encoding="utf-8") as f:
            f.write("---\ntitle: 贝叶斯更新与互信息\ncreated: 2026-12-15\n---\n\n"
                    "# 贝叶斯更新与互信息\n\n[[贝叶斯更新]] ⇄ [[互信息]]\n")
        rc, res = self._check_json()
        self.assertEqual(rc, 2)
        self.assertFalse(res["accepted"])
        self.assertFalse(res["gates"]["bridge_formed"])

    def test_duplicate_note_is_rejected(self):
        self._save()
        src = os.path.join(self.vault, "reference", "complexity", "complex-adaptive-systems.md")
        with open(src, encoding="utf-8") as f:
            raw = f.read()
        body = raw.split("\n---\n", 1)[1] if raw.startswith("---") and "\n---\n" in raw else raw
        with open(os.path.join(self.vault, "projects", "零知识证明.md"), "w", encoding="utf-8") as f:
            f.write("---\ntitle: 零知识证明\n---\n\n" + body)
        rc, res = self._check_json()
        self.assertEqual(rc, 2)
        self.assertFalse(res["accepted"])
        self.assertIsNotNone(res["substance"][0]["duplicate_of"])

    def test_whitespace_only_change_is_rejected(self):
        self._save()
        p = os.path.join(self.vault, "projects", "living-hive-metabolism.md")
        with open(p, "a", encoding="utf-8") as f:
            f.write("\n\n")
        rc, res = self._check_json()
        self.assertEqual(rc, 2)
        self.assertFalse(res["accepted"])
        self.assertFalse(res["gates"]["substantive"])

    def test_linkification_only_is_not_a_substantive_change(self):
        self._save()
        p = os.path.join(self.vault, "projects", "living-hive-metabolism.md")
        with open(p, encoding="utf-8") as f:
            old = f.read()
        self.assertIn("神经科学", old)
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write(old.replace("神经科学", "[[神经科学]]", 1))
        rc, res = self._check_json()
        self.assertEqual(rc, 2)
        self.assertFalse(res["accepted"])
        self.assertFalse(res["gates"]["substantive"])
        self.assertFalse(res["substance"][0]["body_changed"])

    def test_cli_default_language_is_chinese(self):
        self._save()
        rc, out, _ = _run(["check", self.vault])
        self.assertEqual(rc, 2)
        self.assertIn("结构门控（仅结构信号，不证明知识变好）：未通过", out)
        self.assertNotIn("Structural gate", out)


if __name__ == "__main__":
    unittest.main()
