"""Tests for ``waxgraph analyse`` — three-sentence diagnosis + prescriptions."""
from __future__ import annotations

import io
import json
import os
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

from waxgraph import cli, prescribe, probe, topology

HERE = os.path.dirname(os.path.abspath(__file__))
DEMO = os.path.join(HERE, "..", "examples", "demo-vault")


class TestProbeAndPrescriptionsOnDemo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.docs, cls.V, cls.emeta = probe.load(DEMO)
        cls.analysis = topology.analyze_vault(cls.docs, cls.V, cls.emeta)
        cls.rep = probe.report_from(cls.docs, cls.V, cls.emeta, cls.analysis, 30, DEMO)
        cls.pres = prescribe.build_prescriptions(cls.docs, cls.V, cls.emeta, cls.analysis, cls.rep)

    def test_report_shape(self):
        rep = self.rep
        self.assertEqual(rep["n_docs"], 120)
        self.assertTrue(rep["s1"]["available"])
        self.assertIn("verdict_code", rep["s1"])
        self.assertIsInstance(rep["s2"], list)
        self.assertIn("bands", rep["s3"])

    def test_render_three_questions_in_both_languages(self):
        en = probe.render(self.rep, "en")
        zh = probe.render(self.rep, "zh")
        self.assertIn("Your knowledge base in three sentences", en)
        self.assertIn("三句话", zh)
        for mark in ("①", "②", "③"):
            self.assertIn(mark, en)
            self.assertIn(mark, zh)

    def test_prescriptions_are_evidence_backed(self):
        pres = self.pres
        self.assertTrue(pres)
        self.assertLessEqual(len(pres), prescribe.MAX_TOTAL)
        for p in pres:
            for k in ("id", "action", "confidence", "targets", "evidence", "message"):
                self.assertIn(k, p)
            self.assertIn(p["confidence"], ("high", "medium", "low"))
            self.assertIn(p["action"], prescribe.ACTION_ORDER)
            self.assertIn("en", p["message"])
            self.assertIn("zh", p["message"])
            self.assertTrue(p["evidence"])
            self.assertTrue(p["targets"])
        # demo: 3 dangling holes and 3 cross-realm topics; no duplicate pairs
        self.assertEqual(len(pres), 4)
        self.assertEqual([p["action"] for p in pres], ["fill_hole", "fill_hole", "explore", "explore"])
        for p in pres[:2]:
            self.assertEqual(p["confidence"], "high")
            self.assertTrue(p["evidence"]["referrers"])
            for path in p["evidence"]["referrers"]:
                self.assertTrue(os.path.exists(os.path.join(DEMO, path)))
        for p in pres[2:]:
            for key in ("a_path", "b_path"):
                self.assertTrue(os.path.exists(os.path.join(DEMO, p["evidence"][key])))

    def test_build_prescriptions_is_deterministic(self):
        again = prescribe.build_prescriptions(self.docs, self.V, self.emeta, self.analysis, self.rep)
        self.assertEqual([p["id"] for p in self.pres], [p["id"] for p in again])

    def test_render_prescriptions_in_both_languages(self):
        en = prescribe.render_markdown(self.pres, "en")
        zh = prescribe.render_markdown(self.pres, "zh")
        self.assertIn("Prescriptions", en)
        self.assertIn("处方", zh)
        self.assertIn("[high]", en)
        self.assertIn("[高]", zh)

    def test_cap_and_order(self):
        many = prescribe.build_prescriptions(self.docs, self.V, self.emeta, self.analysis, self.rep, top=99)
        self.assertLessEqual(len(many), prescribe.MAX_TOTAL)
        keys = [(prescribe.CONF_ORDER[p["confidence"]], prescribe.ACTION_ORDER[p["action"]]) for p in many]
        self.assertEqual(keys, sorted(keys))

    def test_merge_prescription(self):
        # dedupe is patched so this asserts merge evidence/rendering without a huge fixture
        fake = {"threshold": {"used": 0.9}, "candidates": [{
            "a": {"title": "图论", "path": "数学/图论.md", "folder": "数学", "chars": 1000},
            "b": {"title": "图", "path": "计算机/图.md", "folder": "计算机", "chars": 900},
            "sim": 0.95, "title_relation": "prefix", "already_linked": False,
            "action": "merge", "reason": "x", "confidence": "high",
        }]}
        with mock.patch("waxgraph.prescribe.dedupe.find_duplicates", return_value=fake):
            out = prescribe._merges([], None, {"backend": "tfidf-svd"})
        self.assertEqual(len(out), 1)
        p = out[0]
        self.assertEqual(p["action"], "merge")
        self.assertEqual(p["confidence"], "high")
        self.assertEqual(p["evidence"]["title_relation"], "prefix")
        self.assertEqual(p["evidence"]["suggested_action"], "merge")

    def test_stop_writing_prescription(self):
        rep = {"s1": {"available": True, "window": ["2026-11-14", "2026-12-14"], "window_days": 30,
                      "authored": {"n": 6, "dup": True, "homo": False, "verdict_code": "duplicate",
                                   "twins": 4, "maxsim_median": 0.55, "new_token_rate_pct": 40.0,
                                   "lex_eff_rank": 5.0},
                      "all": None, "small_sample": False}}
        out = prescribe._stop_writing(rep)
        self.assertEqual(len(out), 1)
        p = out[0]
        self.assertEqual(p["action"], "stop_writing")
        self.assertEqual(p["confidence"], "high")
        self.assertEqual(p["evidence"]["twins"], 4)
        healthy = {"s1": {"available": True, "window_days": 30, "window": ["a", "b"],
                          "authored": {"n": 6, "dup": False, "homo": False, "verdict_code": "new_dimensions"},
                          "all": None}}
        self.assertEqual(prescribe._stop_writing(healthy), [])

    def test_cli_analyse_json_output(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli.main(["analyse", DEMO, "--json"])
        self.assertEqual(rc, 0)
        payload = json.loads(buf.getvalue())
        self.assertEqual(payload["n_docs"], 120)
        self.assertIn("prescriptions", payload)
        self.assertTrue(payload["s1"]["available"])
        self.assertLessEqual(len(payload["prescriptions"]), 5)


class TestMetricDiscrimination(unittest.TestCase):
    """The old ``--control`` validation, kept as a test: same old corpus, same
    new-batch size, only the new batch's origin changes."""

    def test_degenerate_vaults_are_told_apart(self):
        docs, V, emeta = probe.load(DEMO)
        win = probe.window_indices(docs, 30)
        self.assertIsNotNone(win)
        new_idx, old_idx = win[0], win[1]
        healthy = probe.build_report(DEMO, 30)
        hb = healthy["s1"]["authored"] or healthy["s1"]["all"]
        self.assertEqual(hb["verdict_code"], "new_dimensions")

        tmp_root = tempfile.mkdtemp(prefix="wg-ctl-")
        try:
            for pool, expected in ((0, "duplicate"), (3, "worst")):
                dst = os.path.join(tmp_root, f"v{pool}")
                probe.build_degenerate(DEMO, dst, docs, new_idx, old_idx, donor_pool=pool)
                rep = probe.build_report(dst, 30)
                b = rep["s1"]["authored"] or rep["s1"]["all"]
                self.assertEqual(b["verdict_code"], expected)
        finally:
            shutil.rmtree(tmp_root, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
