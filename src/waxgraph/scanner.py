"""Local-first Markdown / Obsidian vault scanner (strictly read-only).

Supports any plain Markdown vault; all metadata is optional:
  - YAML frontmatter (title, aliases, tags, category, ring, date/created)
  - Encyclopedia-style leading blockquote metadata (`> 类型：… ｜ 学科：… ｜ 领域：…`)
  - Obsidian [[wikilinks]] and [[target|alias]]
  - Relative Markdown links [label](path.md)
  - Bullet lists under `## Related` / `## See Also` / `## 关联知识` / `## 相关概念`
  - Bilingual English + CJK tokenization for lexical & FTS5 indexing
"""
from __future__ import annotations

import hashlib
import os
import posixpath
import re
from dataclasses import dataclass, field
from typing import Any

DEFAULT_IGNORE_DIRS = {
    ".git", ".obsidian", ".trash", ".waxgraph", "_maps", ".venv", "venv",
    "node_modules", "__pycache__", ".idea", ".vscode", "dist", "build",
}

FM_RE = re.compile(r"\A---\r?\n(.*?)\r?\n---\r?\n?", re.S)
H1_RE = re.compile(r"^#\s+(.+?)\s*$", re.M)
H2_RE = re.compile(r"^##\s+(.+?)\s*$", re.M)
WIKI_RE = re.compile(r"\[\[([^\]|#]+)(?:#[^\]|]*)?(?:\|([^\]]*))?\]\]")
MD_LINK_RE = re.compile(r"(?<!!)\[([^\]]+)\]\(<?([^)>#\s]+\.(?:md|markdown))>?(?:#[^)]*)?\)")
RELATED_SEC_RE = re.compile(
    r"^##\s*(?:Related(?:\s+Notes|\s+Concepts)?|See\s+Also|Links|关联知识|相关概念|相关知识|延伸阅读)\s*\n(.*?)(?=\n##\s|\Z)",
    re.M | re.S | re.I,
)
BULLET_RE = re.compile(r"^\s*[-*]\s+(.+?)\s*$")
DESC_SPLIT_RE = re.compile(r"\s+(?:—|–|-|:|：)\s+|\s*[—：]\s*")
DATE_RE = re.compile(r"(20\d{2}-\d{2}-\d{2})")


def norm_name(s: str) -> str:
    """Canonical key for case/punctuation-insensitive title & alias matching."""
    return re.sub(r"[\s_\-—–·•()（）\[\]【】《》\"'‘’“”？！?!，,。.:：/\\]", "", (s or "").strip().lower())


def strip_parens(s: str) -> str:
    return re.sub(r"[（(].*?[）)]", "", s or "").strip()


_OPEN_PARENS = "(（"
_CLOSE_PARENS = ")）"
_ALIAS_SEP_RE = re.compile(r"[，,、/]")


def _split_top_level(text: str) -> list[str]:
    """Split on commas / 、 / slashes that are not nested inside parentheses."""
    parts: list[str] = []
    buf: list[str] = []
    depth = 0
    for ch in text:
        if ch in _OPEN_PARENS:
            depth += 1
        elif ch in _CLOSE_PARENS:
            depth = max(0, depth - 1)
        if depth == 0 and _ALIAS_SEP_RE.fullmatch(ch):
            parts.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
    parts.append("".join(buf))
    return [p.strip() for p in parts if p.strip()]


def split_title_aliases(raw_title: str) -> tuple[str, list[str]]:
    """Split a trailing parenthesised alias list off a heading / frontmatter title.

    Parentheses nested inside aliases are supported, e.g.
    ``机制设计（Mechanism Design，逆博弈论，机制设计（概念））`` →
    title ``机制设计`` + aliases ``["Mechanism Design", "逆博弈论", "机制设计（概念）"]``.
    A title without a trailing parenthetical group is returned unchanged.
    """
    t = (raw_title or "").strip()
    if not t or t[-1] not in _CLOSE_PARENS:
        return t, []
    depth = 0
    open_idx = -1
    for i in range(len(t) - 1, -1, -1):
        ch = t[i]
        if ch in _CLOSE_PARENS:
            depth += 1
        elif ch in _OPEN_PARENS:
            depth -= 1
            if depth == 0:
                open_idx = i
                break
    if open_idx <= 0:
        return t, []
    title = t[:open_idx].strip()
    inner = t[open_idx + 1 : -1].strip()
    if not title or not inner:
        return t, []
    return title, _split_top_level(inner)


def tokenize(text: str) -> list[str]:
    """Lightweight bilingual tokenizer: ASCII words (>=2 chars) + CJK bigrams."""
    out: list[str] = []
    for tok in re.findall(r"[A-Za-z0-9_]{2,}|[\u4e00-\u9fff]+", (text or "").lower()):
        if re.match(r"[\u4e00-\u9fff]", tok):
            if len(tok) == 1:
                out.append(tok)
            else:
                out.extend(tok[i : i + 2] for i in range(len(tok) - 1))
        else:
            out.append(tok)
    return out


def parse_yaml_lite(raw: str) -> dict[str, Any]:
    """Dependency-free YAML frontmatter subset parser supporting scalars, string lists, and object lists."""
    fm: dict[str, Any] = {}
    lines = raw.splitlines()
    i = 0
    while i < len(lines):
        ln = lines[i]
        if not ln.strip() or ln.lstrip().startswith("#"):
            i += 1
            continue
        m = re.match(r"^([A-Za-z_][\w-]*)\s*:\s*(.*)$", ln)
        if not m:
            i += 1
            continue
        key, val = m.group(1), m.group(2).strip()
        if val.startswith("[") and val.endswith("]"):
            fm[key] = [x.strip().strip("'\"") for x in val[1:-1].split(",") if x.strip()]
            i += 1
            continue
        if val:
            fm[key] = val.strip("'\"")
            i += 1
            continue
        # Block list beneath key
        items: list[Any] = []
        i += 1
        while i < len(lines):
            sub = lines[i]
            if sub.strip() and not sub.startswith((" ", "\t", "-")):
                break
            if not sub.strip() or sub.lstrip().startswith("#"):
                i += 1
                continue
            bm = re.match(r"^\s*-\s+(.*)$", sub)
            if bm:
                rest = bm.group(1).strip()
                kvm = re.match(r"^([A-Za-z_][\w-]*)\s*:\s*(.*)$", rest)
                if kvm:
                    obj: dict[str, str] = {kvm.group(1): kvm.group(2).strip().strip("'\"")}
                    i += 1
                    while i < len(lines):
                        prop = lines[i]
                        if not prop.strip():
                            i += 1
                            continue
                        if re.match(r"^\s*-\s+", prop) or not prop.startswith((" ", "\t")):
                            break
                        pm = re.match(r"^\s+([A-Za-z_][\w-]*)\s*:\s*(.*)$", prop)
                        if pm:
                            obj[pm.group(1)] = pm.group(2).strip().strip("'\"")
                        i += 1
                    items.append(obj)
                    continue
                else:
                    items.append(rest.strip("'\""))
            i += 1
        fm[key] = items
    return fm


_HDR_META_RE = re.compile(r"^([^：:|｜]+?)\s*[：:]\s*(.+)$")
_HDR_SEP_RE = re.compile(r"\s*[｜|]\s*")
_HEADER_KEYS = ("类型", "学科", "领域")


def parse_header_meta(body: str) -> dict[str, str]:
    """Parse the leading ``>`` metadata block (类型 / 学科 / 领域).

    Supports the encyclopedia-style header used by Chinese Markdown vaults::

        # 社会流动（Social Mobility）

        > 类型：概念 ｜ 学科：社会学/社会分层与流动 ｜ 领域：社会分层与流动

        ## 定义

    A header block is the run of ``>`` lines that immediately follows the
    leading H1 title (and blank lines). A blockquote that starts after ordinary
    body text is never treated as metadata. Unknown fields are dropped.
    """
    lines = body.splitlines()
    i = 0
    while i < len(lines) and not lines[i].strip():
        i += 1
    if i < len(lines) and lines[i].lstrip().startswith("# "):
        i += 1
        while i < len(lines) and not lines[i].strip():
            i += 1
    if i >= len(lines) or not lines[i].lstrip().startswith(">"):
        return {}
    meta: dict[str, str] = {}
    for ln in lines[i:]:
        if not ln.lstrip().startswith(">"):
            break
        inner = ln.lstrip()[1:].strip()
        for part in _HDR_SEP_RE.split(inner):
            m = _HDR_META_RE.match(part.strip())
            if not m:
                continue
            key, val = m.group(1).strip(), m.group(2).strip()
            if key in _HEADER_KEYS and val:
                meta.setdefault(key, val)
    return meta


@dataclass
class DocRecord:
    path: str
    stem: str
    title: str
    aliases: list[str]
    category: str
    folder: str
    ring_hint: str
    doc_type: str
    created: str
    tags: list[str]
    summary: str
    text: str
    chars: int
    bytes_len: int
    mtime: float
    sha256: str
    discipline: str = ""
    domain: str = ""
    links: list[dict[str, str]] = field(default_factory=list)
    chunks: list[dict[str, Any]] = field(default_factory=list)


def chunk_text(text: str, chunk_size: int = 500, overlap: int = 100) -> list[dict[str, Any]]:
    """Sliding window chunker recording exact character offsets for provenance."""
    t = text.strip()
    if not t:
        return []
    if len(t) <= chunk_size:
        return [{"idx": 0, "start": 0, "end": len(t), "text": t}]
    out: list[dict[str, Any]] = []
    step = max(1, chunk_size - overlap)
    pos, idx = 0, 0
    while pos < len(t):
        end = min(len(t), pos + chunk_size)
        out.append({"idx": idx, "start": pos, "end": end, "text": t[pos:end]})
        if end >= len(t):
            break
        pos += step
        idx += 1
    return out


def scan_vault(
    vault_dir: str,
    ignore_dirs: set[str] | None = None,
    chunk_size: int = 500,
    chunk_overlap: int = 100,
) -> list[DocRecord]:
    """Recursively scan all .md / .txt files in `vault_dir` without modifying anything on disk."""
    root = os.path.abspath(vault_dir)
    if not os.path.isdir(root):
        raise FileNotFoundError(f"Vault directory not found: {root}")
    ignored = set(DEFAULT_IGNORE_DIRS) | set(ignore_dirs or ())

    records: list[DocRecord] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in ignored and not d.startswith("."))
        for fname in sorted(filenames):
            if not fname.lower().endswith((".md", ".markdown", ".txt")):
                continue
            abs_p = os.path.join(dirpath, fname)
            rel_p = os.path.relpath(abs_p, root).replace("\\", "/")
            try:
                with open(abs_p, "rb") as fh:
                    raw_bytes = fh.read()
                text = raw_bytes.decode("utf-8", errors="replace").replace("\r\n", "\n")
                if text.startswith("\ufeff"):
                    text = text[1:]
                st = os.stat(abs_p)
            except OSError:
                continue

            fm: dict[str, Any] = {}
            body = text
            m_fm = FM_RE.match(text)
            if m_fm:
                fm = parse_yaml_lite(m_fm.group(1))
                body = text[m_fm.end() :]

            stem = os.path.splitext(fname)[0]
            h1_m = H1_RE.search(body)
            raw_title = str(fm.get("title") or (h1_m.group(1).strip() if h1_m else stem))
            title = raw_title
            aliases: list[str] = []
            if isinstance(fm.get("aliases"), list):
                aliases.extend(str(a) for a in fm["aliases"] if a)
            elif isinstance(fm.get("aliases"), str) and fm["aliases"]:
                aliases.append(fm["aliases"])
            title, heading_aliases = split_title_aliases(raw_title)
            aliases.extend(heading_aliases)

            meta = parse_header_meta(body)
            parts = rel_p.split("/")
            category = str(fm.get("category") or meta.get("学科") or (parts[0] if len(parts) > 1 else "root"))
            folder = "/".join(parts[:-1]) if len(parts) > 1 else "root"
            ring_hint = str(fm.get("ring") or "").strip().lower()
            doc_type = str(fm.get("type") or meta.get("类型") or "")
            discipline = meta.get("学科", "")
            domain = meta.get("领域", "")
            tags = fm.get("tags") if isinstance(fm.get("tags"), list) else ([fm["tags"]] if fm.get("tags") else [])
            created = str(fm.get("created") or fm.get("date") or "")
            if not created:
                dm = DATE_RE.search(rel_p) or DATE_RE.search(body[:300])
                created = dm.group(1) if dm else ""

            # Extract explicit links from wikilinks, relative markdown links, and Related sections
            links: list[dict[str, str]] = []
            seen_targets: set[str] = set()

            def _add_link(target: str, desc: str = "", kind: str = "explicit") -> None:
                t = target.strip().strip("`*_ ")
                if t and len(t) <= 100 and t not in seen_targets:
                    seen_targets.add(t)
                    links.append({"target": t, "desc": desc[:100], "kind": kind})

            for wm in WIKI_RE.finditer(body):
                _add_link(wm.group(1), wm.group(2) or "", "wikilink")

            cur_dir = posixpath.dirname(rel_p)
            for lm in MD_LINK_RE.finditer(body):
                href = lm.group(2)
                if href.startswith(("http://", "https://")):
                    continue
                resolved = posixpath.normpath(posixpath.join(cur_dir, href))
                _add_link(resolved, lm.group(1), "mdlink")

            for sec in RELATED_SEC_RE.finditer(body):
                for ln in sec.group(1).splitlines():
                    bm = BULLET_RE.match(ln)
                    if not bm:
                        continue
                    raw_item = bm.group(1).strip()
                    # Strip embedded wikilinks/mdlinks already parsed cleanly
                    if "[[" in raw_item or "](" in raw_item:
                        continue
                    sp = DESC_SPLIT_RE.split(raw_item, maxsplit=1)
                    head = sp[0].strip().strip("`*_ ")
                    desc = sp[1].strip() if len(sp) > 1 else ""
                    if head:
                        _add_link(head, desc, "related")

            # Clean first-paragraph summary
            body_lines = [
                ln.strip()
                for ln in body.splitlines()
                if ln.strip() and not ln.strip().startswith(("#", ">", "|", "---", "```", "-", "*"))
            ]
            summary = re.sub(r"\[\[([^\]|]+)(?:\|([^\]]+))?\]\]", lambda x: x.group(2) or x.group(1),
                             body_lines[0] if body_lines else "")[:240]

            sha = hashlib.sha256(raw_bytes).hexdigest()
            records.append(
                DocRecord(
                    path=rel_p,
                    stem=stem,
                    title=title,
                    aliases=list(dict.fromkeys(aliases)),
                    category=category,
                    folder=folder,
                    ring_hint=ring_hint,
                    doc_type=doc_type,
                    created=created,
                    tags=[str(t) for t in tags],
                    summary=summary,
                    text=body,
                    chars=len(body),
                    bytes_len=len(raw_bytes),
                    mtime=st.st_mtime,
                    sha256=sha,
                    discipline=discipline,
                    domain=domain,
                    links=links,
                    chunks=chunk_text(body, chunk_size=chunk_size, overlap=chunk_overlap),
                )
            )
    return records
