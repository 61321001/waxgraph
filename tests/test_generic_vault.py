"""Any plain Markdown vault must work without frontmatter, categories, or special folder names."""
from __future__ import annotations

import os
import shutil
import tempfile
import unittest

from waxgraph import embeddings, graph, scanner, topology


def _write(path: str, content: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(content)


class TestSplitTitleAliases(unittest.TestCase):
    def test_nested_parentheses_in_aliases(self) -> None:
        t, a = scanner.split_title_aliases("机制设计（Mechanism Design，逆博弈论，机制设计（概念））")
        self.assertEqual(t, "机制设计")
        self.assertEqual(a, ["Mechanism Design", "逆博弈论", "机制设计（概念）"])

    def test_mixed_width_parentheses_in_alias(self) -> None:
        t, a = scanner.split_title_aliases("Margaret Mead（玛格丽特·米德，Mead (Margaret)）")
        self.assertEqual(t, "Margaret Mead")
        self.assertEqual(a, ["玛格丽特·米德", "Mead (Margaret)"])

    def test_two_parenthetical_groups(self) -> None:
        t, a = scanner.split_title_aliases("思考，快与慢（2011）（思考快与慢，Thinking Fast and Slow）")
        self.assertEqual(t, "思考，快与慢（2011）")
        self.assertEqual(a, ["思考快与慢", "Thinking Fast and Slow"])

    def test_no_trailing_parenthetical_kept(self) -> None:
        t, a = scanner.split_title_aliases("How-Agentic 上篇精要（第 1–4 章）：Agent Loop")
        self.assertEqual(t, "How-Agentic 上篇精要（第 1–4 章）：Agent Loop")
        self.assertEqual(a, [])

    def test_unbalanced_kept(self) -> None:
        t, a = scanner.split_title_aliases("Weird title (unclosed")
        self.assertEqual(t, "Weird title (unclosed")
        self.assertEqual(a, [])


class TestPlainMarkdownVault(unittest.TestCase):
    def setUp(self) -> None:
        self.td = tempfile.mkdtemp(prefix="waxgraph_generic_")
        root = self.root = os.path.join(self.td, "notes")
        _write(os.path.join(root, "alpha.md"), "# Alpha\n\nAlpha is about gardening and seeds. See [Beta](beta.md).\n")
        _write(os.path.join(root, "beta.md"), "# Beta\n\nBeta covers compost and soil health. Links back to [Alpha](alpha.md).\n")
        _write(os.path.join(root, "sub", "gamma.markdown"), "# Gamma\n\nGamma is a small note about pruning roses.\n")
        # BOM + CRLF must not break frontmatter or title parsing
        with open(os.path.join(root, "delta.md"), "wb") as f:
            f.write("\ufeff---\r\ntitle: Delta\r\n---\r\n\r\n# Delta\r\n\r\nDelta discusses watering schedules.\r\n".encode("utf-8"))
        # A note with explicit ring metadata (only opt-in way to get brood / honey_distill)
        _write(os.path.join(root, "todo.md"), "---\ntitle: Todo\nring: brood\n---\n\n# Todo\n\nActive task list with links to [Alpha](alpha.md).\n")

    def tearDown(self) -> None:
        shutil.rmtree(self.td, ignore_errors=True)

    def test_scan_build_search_without_any_conventions(self) -> None:
        docs = scanner.scan_vault(self.root)
        self.assertEqual(len(docs), 5)
        by_title = {d.title: d for d in docs}
        self.assertIn("Alpha", by_title)
        self.assertIn("Delta", by_title)
        self.assertIn("Todo", by_title)
        self.assertEqual(by_title["Todo"].ring_hint, "brood")
        self.assertEqual(by_title["Delta"].category, "root")
        self.assertTrue(by_title["Delta"].text.lstrip().startswith("# Delta"))
        self.assertTrue(any(lk["target"].endswith("beta.md") for lk in by_title["Alpha"].links))

        V, emeta = embeddings.compute_embeddings(docs, backend="tfidf")
        ana = topology.analyze_vault(docs, V, emeta)
        rings = {n["path"]: n["ring"] for n in ana["nodes"]}
        self.assertEqual(rings["todo.md"], "brood")
        # No folder-name convention: docs without ring hints only get topology-derived rings.
        for p, r in rings.items():
            if p != "todo.md":
                self.assertIn(r, ("pollen", "honey"))

        db_p = os.path.join(self.td, "waxgraph.db")
        st = graph.build_graph_db(docs, ana, db_p)
        self.assertEqual(st["nodes"], 5)
        sr = graph.search_md(db_p, "gardening seeds", log=False)
        self.assertIn("Partition: off", sr)
        self.assertIn("Ranked Notes", sr)
        self.assertNotIn("Bridge Zone", sr)
        self.assertIn("Alpha", sr)

    def test_foundation_categories_opt_in_partitions_results(self) -> None:
        docs = scanner.scan_vault(self.root)
        for d in docs:
            if d.title == "Beta":
                d.category = "reference"
        V, emeta = embeddings.compute_embeddings(docs, backend="tfidf")
        ana = topology.analyze_vault(docs, V, emeta)
        db_p = os.path.join(self.td, "waxgraph.db")
        graph.build_graph_db(docs, ana, db_p, foundation_categories={"reference"})
        sr = graph.search_md(db_p, "compost soil", log=False)
        self.assertIn("Main Zone", sr)
        self.assertIn("Bridge Zone", sr)


if __name__ == "__main__":
    unittest.main()
