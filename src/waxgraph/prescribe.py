"""Actionable prescriptions derived from the diagnosis (zero LLM).

Turns the three-sentence report plus the topology analysis and the duplicate
detector into at most five concrete next actions.  Every item carries its
evidence (note paths, counts, measured similarities, corpus quantiles) so
nothing is a bare suggestion.

Four action types, all deterministic:

  fill_hole     a concept is cited but has no note of its own
  explore       cross-realm, cross-folder pair in the p90-p95 band with nothing in between
  merge         two notes the duplicate detector considers the same concept
  stop_writing  the recent human-written batch is repeating content / opening no new topics

This module only *suggests*. It never edits a note and never merges anything.
"""
from __future__ import annotations

from typing import Any

from . import dedupe, probe
from .scanner import norm_name

ACTION_ORDER = {"stop_writing": 0, "merge": 1, "fill_hole": 2, "explore": 3}
CONF_ORDER = {"high": 0, "medium": 1, "low": 2}
PER_TYPE_CAP = {"fill_hole": 2, "explore": 2, "merge": 2, "stop_writing": 1}
MAX_TOTAL = 5

ACTION_LABEL = {
    "fill_hole": {"en": "Fill a hole", "zh": "补写"},
    "explore": {"en": "Write the missing bridge", "zh": "写下去"},
    "merge": {"en": "Merge / cross-link", "zh": "合并"},
    "stop_writing": {"en": "Pause writing", "zh": "别写了"},
}
CONF_LABEL = {
    "high": {"en": "high", "zh": "高"},
    "medium": {"en": "medium", "zh": "中"},
    "low": {"en": "low", "zh": "低"},
}


def _msg(en: str, zh: str) -> dict[str, str]:
    return {"en": en, "zh": zh}


def referrers(docs, concept: str) -> list[str]:
    """Paths of notes that link to a (dangling) concept name."""
    key = norm_name(concept)
    out: list[str] = []
    for d in docs:
        for lk in d.links:
            if norm_name(lk.get("target", "")) == key:
                out.append(d.path)
                break
    return out


def _fill_holes(docs, analysis: dict[str, Any]) -> list[dict[str, Any]]:
    holes = sorted(
        (h for h in (analysis.get("dangling_holes") or []) if h.get("concept")),
        key=lambda h: -int(h.get("refs", 0)),
    )
    out: list[dict[str, Any]] = []
    for h in holes[: PER_TYPE_CAP["fill_hole"]]:
        concept = str(h["concept"])
        refs = int(h.get("refs", 0))
        paths = referrers(docs, concept)
        out.append({
            "id": f"fill_hole:{concept}",
            "action": "fill_hole",
            "confidence": "high" if refs >= 2 else "medium",
            "targets": [concept],
            "evidence": {"refs": refs, "referrers": paths[:3], "referrer_count": len(paths)},
            "message": _msg(
                f'Write the missing note "{concept}": it is cited {refs} time(s) but no note exists.',
                f'补写《{concept}》：它被引用 {refs} 次，却还没有一篇笔记。',
            ),
        })
    return out


def _explore(rep: dict[str, Any]) -> list[dict[str, Any]]:
    s3 = rep.get("s3") or {}
    bands = s3.get("bands") or {}
    out: list[dict[str, Any]] = []
    for t in (s3.get("topics") or [])[: PER_TYPE_CAP["explore"]]:
        a, b = t["a_title"], t["b_title"]
        out.append({
            "id": f"explore:{a}::{b}",
            "action": "explore",
            "confidence": "medium",
            "targets": [a, b],
            "evidence": {
                "a_path": t.get("a_path"),
                "b_path": t.get("b_path"),
                "a_folder": t.get("a_folder"),
                "b_folder": t.get("b_folder"),
                "a_realm": t.get("a_realm"),
                "b_realm": t.get("b_realm"),
                "similarity": t.get("sim"),
                "band": {"p90": bands.get("p90"), "p95": bands.get("p95")},
                "band_position": "p90-p95",
            },
            "message": _msg(
                f'"{a}" ⇄ "{b}": cross-realm, similarity {t.get("sim")} in the p90-p95 band, '
                f'and no note sits in between.',
                f'"{a}" ⇄ "{b}"：跨领域、相似度 {t.get("sim")}（p90–p95 之间），'
                f'中间没有任何一篇笔记。',
            ),
        })
    return out


def _merges(docs, V, emeta: dict[str, Any]) -> list[dict[str, Any]]:
    backend = str((emeta or {}).get("backend") or "")
    res = dedupe.find_duplicates(docs, V, backend=backend)
    thr = (res.get("threshold") or {}).get("used")
    out: list[dict[str, Any]] = []
    for c in (res.get("candidates") or [])[: PER_TYPE_CAP["merge"]]:
        a, b = c["a"], c["b"]
        rel = c.get("title_relation")
        act = c.get("action")
        out.append({
            "id": f"merge:{a['title']}::{b['title']}",
            "action": "merge",
            "confidence": "high",
            "targets": [a["title"], b["title"]],
            "evidence": {
                "a_path": a["path"],
                "b_path": b["path"],
                "similarity": c.get("sim"),
                "threshold": thr,
                "title_relation": rel,
                "already_linked": c.get("already_linked"),
                "suggested_action": act,
            },
            "message": _msg(
                f'Merge or cross-link "{a["title"]}" and "{b["title"]}": title relation "{rel}" and '
                f'cosine {c.get("sim")} over the threshold {thr} (suggested: {act}).',
                f'合并/互链《{a["title"]}》与《{b["title"]}》：标题关系「{rel}」、余弦 {c.get("sim")} '
                f'超过阈值 {thr}（建议：{act}）。',
            ),
        })
    return out


def _stop_writing(rep: dict[str, Any]) -> list[dict[str, Any]]:
    s1 = rep.get("s1") or {}
    if not s1.get("available"):
        return []
    hb = s1.get("authored") or s1.get("all")
    if not hb or not (hb.get("dup") or hb.get("homo")):
        return []
    code = hb.get("verdict_code", "")
    text = probe.VERDICT_TEXT.get(code, {})
    n = int(hb.get("n", 0))
    return [{
        "id": "stop_writing:recent",
        "action": "stop_writing",
        "confidence": "high" if n >= 5 else "medium",
        "targets": [s1.get("window") or []],
        "evidence": {
            "window": s1.get("window"),
            "source": "authored" if s1.get("authored") else "all",
            "n": n,
            "twins": hb.get("twins"),
            "maxsim_median": hb.get("maxsim_median"),
            "new_token_rate_pct": hb.get("new_token_rate_pct"),
            "lex_eff_rank": hb.get("lex_eff_rank"),
            "verdict_code": code,
        },
        "message": _msg(
            f'Pause writing for now: {n} note(s) you wrote in the last {s1.get("window_days")} days show '
            f'the "{code}" pattern — {text.get("en", "")}',
            f'别写了：最近 {s1.get("window_days")} 天你写的 {n} 篇出现了「{text.get("zh", code)}」的信号。',
        ),
    }]


def build_prescriptions(docs, V, emeta: dict[str, Any], analysis: dict[str, Any], rep: dict[str, Any],
                        top: int = MAX_TOTAL) -> list[dict[str, Any]]:
    """Return at most ``top`` (<= 5) deterministic, evidence-backed prescriptions."""
    top = max(1, min(int(top), MAX_TOTAL))
    cands: list[dict[str, Any]] = []
    cands += _stop_writing(rep)
    cands += _merges(docs, V, emeta)
    cands += _fill_holes(docs, analysis)
    cands += _explore(rep)
    cands.sort(key=lambda p: (CONF_ORDER.get(p["confidence"], 9), ACTION_ORDER.get(p["action"], 9), p["id"]))
    return cands[:top]


def _evidence_lines(p: dict[str, Any], lang: str) -> list[str]:
    zh = lang == "zh"
    ev = p.get("evidence") or {}
    action = p.get("action")
    if action == "fill_hole":
        lines = [f"被引用 {ev.get('refs')} 次" if zh else f"cited {ev.get('refs')} time(s)"]
        refs = [x for x in (ev.get("referrers") or []) if x]
        if refs:
            lines.append(("引用它：" if zh else "referenced by: ") + " · ".join(f"`{x}`" for x in refs))
        return lines
    if action == "explore":
        band = ev.get("band") or {}
        lines = []
        if ev.get("a_path"):
            lines.append(f"a: `{ev['a_path']}`" + (f" ({ev['a_folder']})" if ev.get("a_folder") else ""))
        if ev.get("b_path"):
            lines.append(f"b: `{ev['b_path']}`" + (f" ({ev['b_folder']})" if ev.get("b_folder") else ""))
        extra = f"similarity {ev.get('similarity')} (band p90={band.get('p90')}, p95={band.get('p95')})"
        if ev.get("a_realm") or ev.get("b_realm"):
            extra += f"; realms: {ev.get('a_realm')} / {ev.get('b_realm')}"
        lines.append(extra)
        return lines
    if action == "merge":
        lines = []
        if ev.get("a_path"):
            lines.append(f"a: `{ev['a_path']}`")
        if ev.get("b_path"):
            lines.append(f"b: `{ev['b_path']}`")
        lines.append(
            f"similarity {ev.get('similarity')} ≥ threshold {ev.get('threshold')} "
            f"(title relation: {ev.get('title_relation')}); already linked: {ev.get('already_linked')}"
        )
        lines.append(("suggested: " if not zh else "建议：") + str(ev.get("suggested_action")))
        return lines
    if action == "stop_writing":
        w = ev.get("window") or []
        rng = f"{w[0]} → {w[1]}" if len(w) == 2 else ""
        return [
            f"window {rng}: n={ev.get('n')}, twins={ev.get('twins')}, "
            f"median similarity={ev.get('maxsim_median')}, "
            f"new-token rate={ev.get('new_token_rate_pct')}%, effective rank={ev.get('lex_eff_rank')}",
            ("来源：" if zh else "source: ") + str(ev.get("source")),
        ]
    return []


def render_markdown(pres: list[dict[str, Any]], lang: str = "en") -> str:
    zh = lang == "zh"
    L = ["", "━" * 70,
         "  处方（最多 5 条，全部带证据）" if zh else "  Prescriptions (at most 5, each with evidence)",
         "━" * 70, ""]
    if not pres:
        L.append("   （没有触发任何处方）" if zh else "   (no prescriptions triggered)")
        L.append("━" * 70)
        return "\n".join(L)
    for i, p in enumerate(pres, 1):
        conf = CONF_LABEL[p["confidence"]][lang]
        act = ACTION_LABEL[p["action"]][lang]
        L.append(f"  {i}. [{conf}] {act} — {p['message'][lang]}")
        for line in _evidence_lines(p, lang):
            L.append(f"       · {line}")
        L.append("")
    L.append("━" * 70)
    return "\n".join(L)
