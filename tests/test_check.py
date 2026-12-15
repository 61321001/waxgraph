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
                    "因果推断是研究干预效果的框架。\n")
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
                    "# 贝叶斯更新与互信息\n\n[[贝叶斯更新]] 与 [[互信息]] 共享信息论底座。\n")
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
            f.write("---\ntitle: 一条普通笔记\ncreated: 2026-12-15\n---\n\n# 一条普通笔记\n\n记录一个新想到的问题。\n")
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
        self.assertIn("Gate: REJECTED", en)
        self.assertIn("门控：未通过", zh)
        self.assertIn("Metrics:", en)
        self.assertIn("对比：", zh)


if __name__ == "__main__":
    unittest.main()
