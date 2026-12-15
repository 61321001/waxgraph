"""Smoke tests for tools/p0_probe.py — the "three sentences" probe."""
from __future__ import annotations

import importlib.util
import os
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
DEMO = os.path.join(HERE, "..", "examples", "demo-vault")


def _load_probe():
    path = os.path.join(HERE, "..", "tools", "p0_probe.py")
    spec = importlib.util.spec_from_file_location("p0_probe", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TestP0Probe(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.probe = _load_probe()
        cls.rep = cls.probe.build_report(DEMO, 30)

    def test_report_shape(self):
        rep = self.rep
        self.assertEqual(rep["n_docs"], 72)
        self.assertTrue(rep["s1"]["available"])
        self.assertIn("verdict", rep["s1"])
        self.assertIsInstance(rep["s2"], list)
        self.assertIn("bands", rep["s3"])

    def test_render_three_questions(self):
        text = self.probe.render(self.rep)
        self.assertIn("三句话", text)
        for mark in ("①", "②", "③"):
            self.assertIn(mark, text)

    def test_sentence_two_is_dangling_holes(self):
        self.assertTrue(len(self.rep["s2"]) > 0)
        for hole in self.rep["s2"]:
            self.assertIn("concept", hole)
            self.assertGreaterEqual(hole["refs"], 1)

    def test_control_matrix_header_is_not_hardcoded(self):
        # The matrix header must follow the corpus, not carry demo-vault numbers.
        source = open(os.path.join(HERE, "..", "tools", "p0_probe.py"), encoding="utf-8").read()
        self.assertNotIn("同 38 篇旧库", source)
        self.assertNotIn("同 34 篇新批次", source)


if __name__ == "__main__":
    unittest.main()
