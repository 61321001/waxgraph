"""Infomap realm labels should name a field, not a doc-type folder."""
from __future__ import annotations

import unittest
from types import SimpleNamespace

from waxgraph.topology import realm_label_info


def _doc(discipline="", domain=""):
    return SimpleNamespace(discipline=discipline, domain=domain)


class TestRealmLabels(unittest.TestCase):
    def test_uses_domain_not_leaf_folder(self):
        # encyclopedia folders end in 概念/理论/学者/方法; those must not become labels
        docs = ([_doc("医学/黄帝内经", "黄帝内经")] * 8
                + [_doc("医学/黄帝外经", "黄帝外经")] * 2)
        folders = (["知识库/百科/医学/黄帝内经/概念"] * 4
                   + ["知识库/百科/医学/黄帝内经/学者"] * 4
                   + ["知识库/百科/医学/黄帝外经/理论"] * 2)
        info = realm_label_info(docs, folders, list(range(len(docs))))
        self.assertEqual(info["label"], "黄帝内经")
        self.assertEqual(info["label_source"], "domain")
        for leaf in ("概念", "理论", "学者", "方法", "论文"):
            self.assertNotIn(leaf, info["label"])

    def test_mixed_domains_use_top_two(self):
        docs = ([_doc("交叉学科/系统科学", "系统科学")] * 4
                + [_doc("交叉学科/复杂性科学", "复杂性科学")] * 4
                + [_doc("交叉学科/生物学", "生物学")] * 2)
        folders = ["知识库/百科/交叉学科/概念"] * 10
        info = realm_label_info(docs, folders, list(range(len(docs))))
        self.assertEqual(info["label"], "系统科学 · 复杂性科学")

    def test_discipline_fallback_when_domain_missing(self):
        docs = [_doc("哲学/认识论", "")] * 5
        folders = ["知识库/百科/哲学/认识论/概念"] * 5
        info = realm_label_info(docs, folders, list(range(len(docs))))
        self.assertEqual(info["label"], "认识论")
        self.assertEqual(info["label_source"], "discipline")

    def test_folder_fallback_when_metadata_missing(self):
        docs = [_doc("", "")] * 5
        folders = ["知识库/学习/概念"] * 4 + ["知识库/学习/方法"]
        info = realm_label_info(docs, folders, list(range(len(docs))))
        self.assertEqual(info["label"], "概念")
        self.assertEqual(info["label_source"], "folder")


if __name__ == "__main__":
    unittest.main()
