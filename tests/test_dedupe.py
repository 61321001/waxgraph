"""Unit tests for waxgraph.dedupe — synthetic vectors, no network, no vault."""
from __future__ import annotations

import unittest

import numpy as np

from waxgraph import dedupe
from waxgraph.scanner import DocRecord


def _doc(path, title, chars=500, folder=None, category="", links=None):
    parts = path.split("/")
    return DocRecord(
        path=path,
        stem=parts[-1].rsplit(".", 1)[0],
        title=title,
        aliases=[],
        category=category,
        folder=folder if folder is not None else ("/".join(parts[:-1]) or "root"),
        ring_hint="",
        doc_type="",
        created="2026-12-01",
        tags=[],
        summary="",
        text=(title + " ") * (chars // max(len(title), 1) + 1),
        chars=chars,
        bytes_len=chars * 3,
        mtime=0.0,
        sha256="",
        links=links or [],
        facts=[],
        chunks=[],
    )


def _unit(*xs):
    v = np.array(xs, dtype=np.float32)
    return v / np.linalg.norm(v)


class TestDedupe(unittest.TestCase):
    def test_same_title_same_vector_is_merge(self):
        docs = [
            _doc("百科/医学/概念/藏象.md", "藏象"),
            _doc("百科/医学/理论/藏象理论.md", "藏象理论"),
            _doc("笔记/别的.md", "别的"),
        ]
        V = np.vstack([_unit(1, 0, 0), _unit(1, 0, 0), _unit(0, 1, 0)])
        res = dedupe.find_duplicates(docs, V, backend="npz:test", min_sim=0.9)
        self.assertEqual(res["total_candidates"], 1)
        c = res["candidates"][0]
        self.assertEqual(c["sim"], 1.0)
        self.assertEqual(c["action"], "merge")
        self.assertEqual(c["title_relation"], "prefix")
        self.assertFalse(c["same_folder"])

    def test_prefix_without_type_suffix_stays_cross_link(self):
        """``博弈论`` is a field, ``博弈`` is the activity. A prefix alone is not a merge."""
        docs = [
            _doc("百科/数学/博弈论.md", "博弈论"),
            _doc("百科/经济/博弈.md", "博弈"),
            _doc("笔记/别的.md", "别的"),
        ]
        V = np.vstack([_unit(1, 0, 0), _unit(1, 0, 0), _unit(0, 1, 0)])
        c = dedupe.find_duplicates(docs, V, backend="npz:test", min_sim=0.9)["candidates"][0]
        self.assertEqual(c["action"], "cross-link")
        self.assertEqual(c["title_relation"], "prefix")

    def test_single_char_title_is_not_a_prefix(self):
        """A one-character title would prefix-match half the encyclopedia."""
        docs = [
            _doc("百科/数学/图论.md", "图论"),
            _doc("百科/计算机/图.md", "图"),
            _doc("笔记/别的.md", "别的"),
        ]
        V = np.vstack([_unit(1, 0, 0), _unit(1, 0, 0), _unit(0, 1, 0)])
        res = dedupe.find_duplicates(docs, V, backend="npz:test", min_sim=0.9)
        self.assertEqual(res["candidates"], [])
        self.assertEqual(res["low_confidence"][0]["title_relation"], "other")

    def test_substring_is_not_prefix(self):
        """积分 vs 微积分基本定理 was the original false positive."""
        docs = [
            _doc("百科/数学/积分.md", "积分"),
            _doc("百科/数学/微积分基本定理.md", "微积分基本定理"),
            _doc("笔记/别的.md", "别的"),
        ]
        V = np.vstack([_unit(1, 0, 0), _unit(1, 0, 0), _unit(0, 1, 0)])
        res = dedupe.find_duplicates(docs, V, backend="npz:test", min_sim=0.9)
        c = res["low_confidence"][0]
        self.assertEqual(c["action"], "cross-link")
        self.assertEqual(c["title_relation"], "other")

    def test_orthogonal_corpus_yields_nothing(self):
        docs = [_doc(f"d/{i}.md", f"n{i}") for i in range(4)]
        V = np.eye(4, dtype=np.float32)
        res = dedupe.find_duplicates(docs, V, backend="npz:test")
        self.assertEqual(res["candidates"], [])
        self.assertEqual(res["total_candidates"], 0)

    def test_tfidf_floor_blocks_false_positives(self):
        """Sparse lexical vectors top out near 0.5; without the floor every
        unrelated pair in a small corpus would look like a merge."""
        docs = [_doc("a/x.md", "甲"), _doc("b/y.md", "乙"), _doc("c/z.md", "丙")]
        V = np.vstack([_unit(1, 0.5, 0), _unit(1, 0.6, 0), _unit(0, 0, 1)])
        res = dedupe.find_duplicates(docs, V, backend="tfidf-svd", percentile=10)
        self.assertEqual(res["threshold"]["abs_floor"], 0.65)
        # cosine ~0.999 here, so it does fire; the floor only matters below it
        V2 = np.vstack([_unit(1, 0, 0), _unit(0.5, 0.9, 0), _unit(0, 0, 1)])
        res2 = dedupe.find_duplicates(docs, V2, backend="tfidf-svd", percentile=10)
        self.assertEqual(res2["total_candidates"], 0)
        self.assertGreater(res2["skipped"]["below_threshold"], 0)

    def test_hub_index_page_is_excluded(self):
        docs = [
            _doc("百科/数学/数学.md", "数学"),
            _doc("百科/数学/数学.md".replace("数学.md", "数学2.md"), "数学2"),
            _doc("百科/物理/力学.md", "力学"),
        ]
        V = np.vstack([_unit(1, 0, 0), _unit(1, 0, 0), _unit(0, 1, 0)])
        res = dedupe.find_duplicates(docs, V, backend="npz:test", min_sim=0.9)
        self.assertEqual(res["total_candidates"], 0)
        self.assertGreaterEqual(res["skipped"]["hub"], 1)

    def test_ingest_stream_is_excluded(self):
        docs = [
            _doc(".hermes/cron/output/a.md", "早报 A", category="早报日报任务"),
            _doc(".hermes/cron/output/b.md", "早报 B", category="早报日报任务"),
            _doc("笔记/真笔记.md", "真笔记"),
        ]
        V = np.vstack([_unit(1, 0, 0), _unit(1, 0, 0), _unit(0, 1, 0)])
        res = dedupe.find_duplicates(docs, V, backend="npz:test", min_sim=0.9)
        self.assertEqual(res["total_candidates"], 0)
        self.assertGreaterEqual(res["skipped"]["ingest"], 1)

    def test_stub_is_folded_not_merged(self):
        docs = [
            _doc("a/长文.md", "长文"),   # 加长标题以让 char_overlap 落在中间
            _doc("b/短记.md", "短记", chars=100),
            _doc("c/other.md", "other"),
        ]
        V = np.vstack([_unit(1, 0, 0), _unit(1, 0, 0), _unit(0, 1, 0)])
        res = dedupe.find_duplicates(docs, V, backend="npz:test", min_sim=0.9)
        c = res["low_confidence"][0]
        self.assertEqual(c["action"], "fold-stub")
        self.assertGreaterEqual(c["char_ratio"], 3.0)

    def test_already_linked_is_reported(self):
        docs = [
            _doc("a/博弈论.md", "博弈论"),
            _doc("b/博弈.md", "博弈", links=[{"target": "博弈论", "desc": ""}]),
            _doc("c/x.md", "x"),
        ]
        V = np.vstack([_unit(1, 0, 0), _unit(1, 0, 0), _unit(0, 1, 0)])
        res = dedupe.find_duplicates(docs, V, backend="npz:test", min_sim=0.9)
        self.assertTrue(res["candidates"][0]["already_linked"])

    def test_render_handles_empty(self):
        md = dedupe.render_markdown({"candidates": [], "total_candidates": 0,
                                     "threshold": {"used": 0.8, "p99": 0.8, "abs_floor": 0.8},
                                     "n_docs": 3, "pairs_examined": 3, "skipped": {}})
        self.assertIn("No pairs cleared the threshold", md)

    def test_gate_passes_when_under_limit(self):
        ok, msg = dedupe.gate({"counts": {"high": 5, "low": 9}}, 5)
        self.assertTrue(ok)
        self.assertIn("ok", msg)

    def test_gate_fails_when_over_limit(self):
        ok, msg = dedupe.gate({"counts": {"high": 146, "low": 0}}, 0)
        self.assertFalse(ok)
        self.assertIn("146", msg)

    def test_gate_disabled_by_negative(self):
        ok, msg = dedupe.gate({"counts": {"high": 999}}, -1)
        self.assertTrue(ok)
        self.assertIn("disabled", msg)


if __name__ == "__main__":
    unittest.main()
