"""Tests for the leading `>` metadata header (类型 / 学科 / 领域) in scanner."""
from __future__ import annotations

import os
import shutil
import tempfile
import unittest

from waxgraph import scanner


class TestHeaderMeta(unittest.TestCase):
    def _scan(self, files):
        tmp = tempfile.mkdtemp(prefix="wg-meta-")
        self.addCleanup(lambda: shutil.rmtree(tmp, ignore_errors=True))
        for rel, text in files.items():
            p = os.path.join(tmp, *rel.split("/"))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w", encoding="utf-8") as f:
                f.write(text.strip() + "\n")
        return scanner.scan_vault(tmp)

    def test_encyclopedia_header(self):
        docs = self._scan({"百科/社会学/概念/社会流动.md": """# 社会流动（Social Mobility，流动）

> 类型：概念 ｜ 学科：社会学/社会分层与流动 ｜ 领域：社会分层与流动

## 定义

**社会流动** 指个人或群体在社会分层体系中位置的变化。"""})
        d = docs[0]
        self.assertEqual(d.title, "社会流动")
        self.assertIn("Social Mobility", d.aliases)
        self.assertEqual(d.doc_type, "概念")
        self.assertEqual(d.discipline, "社会学/社会分层与流动")
        self.assertEqual(d.domain, "社会分层与流动")
        self.assertEqual(d.category, "社会学/社会分层与流动")

    def test_frontmatter_wins(self):
        docs = self._scan({"n.md": """---
type: custom
category: mine
---
# 标题

> 类型：概念 ｜ 学科：社会学 ｜ 领域：社会分层与流动

正文"""})
        d = docs[0]
        self.assertEqual(d.doc_type, "custom")
        self.assertEqual(d.category, "mine")
        self.assertEqual(d.discipline, "社会学")
        self.assertEqual(d.domain, "社会分层与流动")

    def test_body_blockquote_is_not_meta(self):
        docs = self._scan({"n.md": """# 标题

正文段落。

> 类型：概念 ｜ 学科：社会学 ｜ 领域：社会分层与流动"""})
        d = docs[0]
        self.assertEqual(d.doc_type, "")
        self.assertEqual(d.discipline, "")
        self.assertEqual(d.domain, "")

    def test_ascii_pipe_and_ignored_fields(self):
        self.assertEqual(
            scanner.parse_header_meta("# T\n\n> 类型：概念 | 学科：社会学 | 收录：2026-01-01 | 领域：X\n"),
            {"类型": "概念", "学科": "社会学", "领域": "X"},
        )


if __name__ == "__main__":
    unittest.main()
