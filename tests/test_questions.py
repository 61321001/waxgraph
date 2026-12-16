"""Tests for ``waxgraph questions`` — one/two/three question skeletons."""
from __future__ import annotations

import io
import json
import os
import unittest
from contextlib import redirect_stdout

from waxgraph import cli, prescribe, probe, questions, topology

HERE = os.path.dirname(os.path.abspath(__file__))
DEMO = os.path.join(HERE, "..", "examples", "demo-vault")


def _run(args):
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = cli.main(args)
    return rc, buf.getvalue()


class TestQuestionsOnDemo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.docs, cls.V, cls.emeta = probe.load(DEMO)
        cls.analysis = topology.analyze_vault(cls.docs, cls.V, cls.emeta)
        cls.rep = probe.report_from(cls.docs, cls.V, cls.emeta, cls.analysis, 30, DEMO)
        cls.pres = prescribe.build_prescriptions(cls.docs, cls.V, cls.emeta, cls.analysis, cls.rep)
        cls.qs = questions.build_questions(cls.docs, cls.analysis, cls.rep, cls.pres, top=20)

    def test_counts_and_kinds(self):
        kinds = [q["kind"] for q in self.qs]
        self.assertEqual(kinds.count("fill_hole"), 6)   # all dangling holes, not only the top-5 prescriptions
        self.assertEqual(kinds.count("explore"), 3)     # the three p90-p95 cross-domain topics
        self.assertEqual(len(self.qs), 9)

    def test_skeleton_shape(self):
        for q in self.qs:
            for k in ("id", "kind", "confidence", "title", "skeleton", "evidence"):
                self.assertIn(k, q)
            self.assertIn("en", q["title"])
            self.assertIn("zh", q["title"])
            sk = q["skeleton"]
            self.assertIn("one", sk)
            self.assertTrue(1 <= len(sk["two"]) <= 2)
            self.assertEqual(len(sk["three"]), 3)
            for item in sk["two"]:
                self.assertIn("label", item)
                self.assertIn("text", item)
                self.assertIn("en", item["label"])
                self.assertIn("zh", item["label"])
                self.assertIn("en", item["text"])
                self.assertIn("zh", item["text"])
            for s in sk["three"]:
                self.assertTrue(s["en"])
                self.assertTrue(s["zh"])
            self.assertTrue(sk["one"]["en"])
            self.assertTrue(sk["one"]["zh"])

    def test_evidence_paths_exist(self):
        for q in self.qs:
            ev = q["evidence"]
            if q["kind"] == "fill_hole":
                self.assertTrue(ev["referrers"])
                for p in ev["referrers"]:
                    self.assertTrue(os.path.exists(os.path.join(DEMO, p)))
                for c in ev.get("contexts", []):
                    self.assertTrue(os.path.exists(os.path.join(DEMO, c["path"])))
            else:
                for key in ("a_path", "b_path"):
                    self.assertTrue(os.path.exists(os.path.join(DEMO, ev[key])))
                self.assertIn("similarity", ev)

    def test_context_prefers_the_link_line(self):
        q = next(x for x in self.qs if x["kind"] == "fill_hole" and x["evidence"]["refs"] >= 2)
        snippets = [c["snippet"] for c in q["evidence"]["contexts"]]
        self.assertTrue(snippets)
        self.assertTrue(any(snippet.startswith("[[") for snippet in snippets))

    def test_prescription_link(self):
        pres_ids = {p["id"] for p in self.pres}
        linked = [q["prescription_id"] for q in self.qs if q.get("prescription_id")]
        self.assertEqual(len(linked), 4)   # 2 fill_hole + 2 explore in the top-5 prescriptions
        self.assertTrue(set(linked) <= pres_ids)

    def test_top_limit(self):
        self.assertEqual(len(questions.build_questions(self.docs, self.analysis, self.rep, self.pres, top=3)), 3)
        self.assertEqual(len(questions.build_questions(self.docs, self.analysis, self.rep, self.pres, top=1)), 1)

    def test_render_both_languages(self):
        en = questions.render_markdown(self.qs, "en", vault_name="demo-vault", n_docs=120, elapsed=0.4)
        zh = questions.render_markdown(self.qs, "zh", vault_name="demo-vault", n_docs=120, elapsed=0.4)
        self.assertIn("One · Core question", en)
        self.assertIn("Three · Three sub-questions to answer", en)
        self.assertIn("Evidence:", en)
        self.assertIn("一 · 核心问题", zh)
        self.assertIn("三 · 三个必须回答的子问题", zh)
        self.assertIn("证据：", zh)
        self.assertIn("Q1", en)
        self.assertIn("Q1", zh)

    def test_empty_is_handled(self):
        qs = questions.build_questions([], {"dangling_holes": []}, {"s3": {"topics": [], "bands": {}}}, [], top=5)
        self.assertEqual(qs, [])
        self.assertIn("no dangling holes", questions.render_markdown(qs, "en"))
        self.assertIn("没有可展开", questions.render_markdown(qs, "zh"))

    def test_cli_json(self):
        rc, out = _run(["questions", DEMO, "--json"])
        self.assertEqual(rc, 0)
        payload = json.loads(out)
        self.assertEqual(payload["n_docs"], 120)
        self.assertEqual(len(payload["questions"]), 9)
        self.assertIn("skeleton", payload["questions"][0])


if __name__ == "__main__":
    unittest.main()
