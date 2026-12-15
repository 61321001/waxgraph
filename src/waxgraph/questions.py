"""Turn the diagnosis into one/two/three question skeletons (zero LLM).

The generator does not answer anything.  It expands the two writing-oriented
finding types into a *question skeleton* a human can answer:

  dangling concept -> what is it; two contexts it is cited from; three sub-questions
  cross-domain pair -> the missing bridge; the two sides' own framing (summaries);
                       three sub-questions

Each skeleton is deterministic, template-based, and carries its evidence (note
paths, citation counts, similarity bands).  The output is a question list, not
draft notes: writing the answer is the learning.

Question sources are the same as the prescriptions (all dangling concepts +
the p90-p95 cross-domain topics), not limited to the top-5 prescriptions, so a
vault can yield ~20 candidates to choose from.  When a question matches a
current prescription, its ``prescription_id`` says which one it expands.
"""
from __future__ import annotations

import re
from typing import Any

from . import prescribe
from .scanner import norm_name

SECTION_TWO = {
    "fill_hole": {
        "en": "Two · The contexts (tension)",
        "zh": "二 · 两种语境（张力所在）",
    },
    "explore": {
        "en": "Two · The two sides (tension)",
        "zh": "二 · 两条对立力量",
    },
}
SECTION_ONE = {"en": "One · Core question", "zh": "一 · 核心问题"}
SECTION_THREE = {"en": "Three · Three sub-questions to answer", "zh": "三 · 三个必须回答的子问题"}


def _t(en: str, zh: str) -> dict[str, str]:
    return {"en": en, "zh": zh}


def _clip(line: str, term: str, limit: int) -> str:
    if len(line) <= limit:
        return line
    p = line.lower().find(term.lower())
    if p < 0:
        p = 0
    start = max(0, p - limit // 3)
    end = min(len(line), start + limit)
    return ("…" if start > 0 else "") + line[start:end] + ("…" if end < len(line) else "")


def _context_snippet(doc, term: str, limit: int = 220) -> str:
    """A short quote from the line where ``term`` is cited (or the note's summary).

    Prefers a line that contains a wikilink to ``term`` and never quotes the
    heading the note is titled after (that just repeats the term).
    """
    text = doc.text or ""
    key = norm_name(term)
    spans = [(m.start(), m.end()) for m in re.finditer(r"\[\[([^\]|#]+)", text)
             if norm_name(m.group(1)) == key]
    if not spans:
        spans = [(m.start(), m.end()) for m in re.finditer(re.escape(term), text, re.I)]
    for s, e in spans:
        ls = text.rfind("\n", 0, s) + 1
        le = text.find("\n", e)
        if le < 0:
            le = len(text)
        raw = text[ls:le]
        if raw.lstrip().startswith("#"):
            continue
        line = re.sub(r"^(?:[-*+]|\d+[.)]|>)\s+", "", raw.strip())
        return _clip(line, term, limit)
    return (doc.summary or "").strip()[:limit]

def _side_text(doc, limit: int = 220) -> str:
    s = (doc.summary or "").strip()
    if not s:
        s = " ".join((doc.text or "").split())
    return s[:limit]


def _hole_question(docs, by_path, h: dict[str, Any], pres_ids: set[str]) -> dict[str, Any]:
    concept = str(h["concept"])
    refs = int(h.get("refs", 0))
    referrers = prescribe.referrers(docs, concept)
    contexts: list[dict[str, str]] = []
    for path in referrers[:2]:
        d = by_path.get(path)
        if d is not None:
            contexts.append({"title": d.title, "path": path, "snippet": _context_snippet(d, concept)})
    two = [{
        "label": _t(f'From "{c["title"]}"', f"来自《{c['title']}》"),
        "text": _t(c["snippet"], c["snippet"]),
        "path": c["path"],
    } for c in contexts]
    if not two:
        two = [{
            "label": _t("Citations", "引用"),
            "text": _t(f"{refs} link(s) point here but no context could be extracted",
                        f"{refs} 处链接指向这里，但没能抽出上下文"),
        }]
    return {
        "id": f"question:fill_hole:{concept}",
        "prescription_id": f"fill_hole:{concept}" if f"fill_hole:{concept}" in pres_ids else None,
        "kind": "fill_hole",
        "confidence": "high" if refs >= 2 else "medium",
        "title": _t(f"Fill the hole: {concept}", f"补写：《{concept}》"),
        "skeleton": {
            "one": _t(
                f'What is "{concept}" — and why do {refs} citations point at it while no note explains it?',
                f"《{concept}》到底是什么——为什么有 {refs} 处引用指向它，却没有一篇笔记解释它？",
            ),
            "two": two,
            "three": [
                _t(f'What is the definition and boundary of "{concept}" (what it covers, what it excludes)?',
                   f"《{concept}》的定义与边界是什么（它覆盖什么、不覆盖什么）？"),
                _t(f'Do the notes that cite it use "{concept}" in the same sense?',
                   f"引用它的笔记是在同一个意义上使用《{concept}》吗？"),
                _t(f'Once written, which existing notes should "{concept}" link back to?',
                   f"补写之后，它应该连回哪些已有笔记？"),
            ],
        },
        "evidence": {
            "refs": refs,
            "referrers": referrers[:5],
            "referrer_count": len(referrers),
            "contexts": contexts,
        },
    }


def _topic_question(t: dict[str, Any], by_path, band: dict[str, Any],
                    pres_ids: set[str]) -> dict[str, Any]:
    a, b = t.get("a_title"), t.get("b_title")
    a_path, b_path = t.get("a_path"), t.get("b_path")
    da, db = by_path.get(a_path), by_path.get(b_path)
    a_text = _side_text(da) if da is not None else ""
    b_text = _side_text(db) if db is not None else ""
    two = [
        {"label": _t(f"Side A — {a}", f"A 侧 —— {a}"), "text": _t(a_text, a_text), "path": a_path},
        {"label": _t(f"Side B — {b}", f"B 侧 —— {b}"), "text": _t(b_text, b_text), "path": b_path},
    ]
    pid = f"explore:{a}::{b}"
    return {
        "id": f"question:explore:{a}::{b}",
        "prescription_id": pid if pid in pres_ids else None,
        "kind": "explore",
        "confidence": "medium",
        "title": _t(f"Bridge: {a} ⇄ {b}", f"写下去：{a} ⇄ {b}"),
        "skeleton": {
            "one": _t(
                f'What is the missing piece that connects "{a}" and "{b}"?',
                f'"{a}" 与 "{b}" 之间缺的那一块是什么？',
            ),
            "two": two,
            "three": [
                _t(f'Which premise of "{a}" stops holding inside "{b}"?',
                   f'"{a}" 的哪个前提，在 "{b}" 的语境里会失效？'),
                _t(f'Which concept from "{b}" explains which anomaly in "{a}"?',
                   f'"{b}" 的哪个概念，能解释 "{a}" 里的哪个异常？'),
                _t("If you fuse both into one model, what does it predict and how would you test it?",
                   "如果把两者合成一个新模型，它要预测什么、用什么证据检验？"),
            ],
        },
        "evidence": {
            "a_title": a, "b_title": b,
            "a_path": a_path, "b_path": b_path,
            "similarity": t.get("sim"),
            "p90": band.get("p90"), "p95": band.get("p95"),
            "a_realm": t.get("a_realm"), "b_realm": t.get("b_realm"),
        },
    }


def build_questions(docs, analysis: dict[str, Any], rep: dict[str, Any],
                    prescriptions: list[dict[str, Any]] | None = None, top: int = 20) -> list[dict[str, Any]]:
    """Expand dangling holes and cross-domain topics into question skeletons."""
    top = max(1, int(top))
    pres_ids = {p.get("id") for p in (prescriptions or []) if p.get("id")}
    by_path = {d.path: d for d in docs}

    qs: list[dict[str, Any]] = []
    holes = sorted((h for h in (analysis.get("dangling_holes") or []) if h.get("concept")),
                   key=lambda h: -int(h.get("refs", 0)))
    for h in holes:
        qs.append(_hole_question(docs, by_path, h, pres_ids))

    s3 = (rep or {}).get("s3") or {}
    band = s3.get("bands") or {}
    for t in (s3.get("topics") or []):
        qs.append(_topic_question(t, by_path, band, pres_ids))
    return qs[:top]


def _evidence_line(q: dict[str, Any], lang: str) -> str:
    zh = lang == "zh"
    ev = q.get("evidence") or {}
    parts: list[str] = []
    if q["kind"] == "fill_hole":
        parts.append(f"被引用 {ev.get('refs')} 次" if zh else f"cited {ev.get('refs')} time(s)")
        refs = [p for p in (ev.get("referrers") or []) if p]
        if refs:
            parts.append(("引用者：" if zh else "referrers: ") + " · ".join(f"`{p}`" for p in refs))
    else:
        parts.append(f"相似度 {ev.get('similarity')}（p90={ev.get('p90')}, p95={ev.get('p95')}）"
                     if zh else f"similarity {ev.get('similarity')} (p90={ev.get('p90')}, p95={ev.get('p95')})")
        if ev.get("a_path"):
            parts.append(f"a: `{ev['a_path']}`")
        if ev.get("b_path"):
            parts.append(f"b: `{ev['b_path']}`")
    if q.get("prescription_id"):
        parts.append(("对应处方：" if zh else "prescription: ") + str(q["prescription_id"]))
    return ("；" if zh else "; ").join(parts)


def render_markdown(qs: list[dict[str, Any]], lang: str = "en", vault_name: str = "",
                    n_docs: int | None = None, elapsed: str | float | None = None) -> str:
    zh = lang == "zh"
    L = ["", "━" * 70,
         ("  WaxGraph 出题 · " if zh else "  WaxGraph question skeletons · ")
         + (f"{len(qs)} 个问题骨架 · 0 LLM" if zh else f"{len(qs)} question(s) · 0 LLM")]
    if vault_name:
        meta = vault_name
        if n_docs is not None:
            meta += f" · {n_docs} {'篇' if zh else 'notes'}"
        if elapsed is not None:
            meta += f" · {elapsed}s"
        L.append("  " + meta)
    L += ["━" * 70, ""]
    if not qs:
        L.append("   （没有可展开的洞或跨界选题）" if zh else "   (no dangling holes or cross-domain topics to expand)")
        L.append("━" * 70)
        return "\n".join(L)

    for i, q in enumerate(qs, 1):
        sk = q["skeleton"]
        L.append(f"  Q{i} · {q['title'][lang]}   [{q['confidence']}]")
        L.append(f"  {SECTION_ONE[lang]}")
        L.append(f"     {sk['one'][lang]}")
        L.append(f"  {SECTION_TWO[q['kind']][lang]}")
        for item in sk["two"]:
            line = f"     · {item['label'][lang]}: {item['text'][lang]}"
            if item.get("path"):
                line += f"  — `{item['path']}`"
            L.append(line)
        L.append(f"  {SECTION_THREE[lang]}")
        for j, s in enumerate(sk["three"], 1):
            L.append(f"     {j}. {s[lang]}")
        L.append(("  证据：" if zh else "  Evidence: ") + _evidence_line(q, lang))
        L.append("")
    L.append("━" * 70)
    return "\n".join(L)
