"""Duplicate / merge-candidate detection.

Why this exists
---------------
On the real 1,612-note corpus, raw embedding similarity produced two very
different outcomes depending on where you looked:

* The **extreme tail** was reliable. Pairs above the corpus p99 (0.805) were
  genuinely the same concept written twice in different disciplines —
  ``图论``/``图``, ``N体问题理论``/``三体问题``, ``系统建模方法``/``数学建模理论``.
* The **middle band** was pure noise. p90-p95 spanned only 0.033 of cosine, and
  the top three pairs in it were arbitrary (one paired a concept note with a
  car manufacturer).

So this module deliberately does one thing: surface the extreme tail and refuse
to guess in the middle. It never merges anything — the vault stays read-only.
Its output is evidence plus the *least destructive* suggested action.

Thresholds are corpus-relative on purpose. Cosine runs on wildly different
scales: TF-IDF p99 on the demo vault is 0.29, bge-small-zh p99 on the real
vault is 0.80. A fixed number would either flood or starve.
"""
from __future__ import annotations

import re
from typing import Any

import numpy as np

from .scanner import DocRecord, norm_name

# Machine-ingested streams correlate with themselves by construction. Leaving
# them in means every daily report is reported as a duplicate of yesterday's.
INGEST_RE = re.compile(
    r"cron|daily|journal|logs?|weekly|日报|早报|周报|newsletter|readwise", re.I
)


def is_ingest(doc: DocRecord) -> bool:
    return bool(INGEST_RE.search(f"{doc.folder} {doc.category} {doc.path}"))


def _abs_floor(backend: str) -> float:
    """Absolute cosine floor by embedding family.

    Below this, "similar" does not mean "the same thing" no matter where the
    pair sits in the corpus distribution. Sparse lexical vectors rarely exceed
    0.65 even for near-synonyms, so the floor protects TF-IDF from emitting
    false merges; dense models sit higher and can tolerate 0.80.
    """
    return 0.65 if "tfidf" in backend.lower() else 0.80


def _explicit_pairs(docs: list[DocRecord]) -> tuple[set[tuple[int, int]], np.ndarray]:
    """Resolve wikilinks / related-section targets into an undirected pair set."""
    name_to_idx: dict[str, int] = {}
    path_to_idx = {d.path: i for i, d in enumerate(docs)}
    for i, d in enumerate(docs):
        for cand in [d.title, d.stem] + list(d.aliases):
            k = norm_name(cand)
            if k and k not in name_to_idx:
                name_to_idx[k] = i

    pairs: set[tuple[int, int]] = set()
    deg = np.zeros(len(docs), dtype=np.int32)
    for i, d in enumerate(docs):
        for lk in d.links:
            tgt = lk.get("target", "")
            j = path_to_idx.get(tgt)
            if j is None:
                j = name_to_idx.get(norm_name(tgt))
            if j is None or j == i:
                continue
            pairs.add((min(i, j), max(i, j)))
            deg[i] += 1
            deg[j] += 1
    return pairs, deg


def _is_hub(i: int, docs: list[DocRecord], deg: np.ndarray, hub_cut: float) -> bool:
    """Category index pages and high-degree hubs match everything by design."""
    path = docs[i].path
    stem = path.rsplit("/", 1)[-1].rsplit(".", 1)[0]
    parent = path.rsplit("/", 1)[0].rsplit("/", 1)[-1] if "/" in path else ""
    if stem and stem == parent:
        return True
    return bool(deg[i] >= hub_cut) if hub_cut > 0 else False


# A page with one or two links is not a hub, however the percentile falls.
# Without this floor a three-note corpus flags every linked note as a hub.
MIN_HUB_DEG = 10


def _char_overlap(a: str, b: str) -> float:
    """Character-set containment on titles, tuned for CJK.

    ``图论``/``图`` → 1.0 (one contains the other).  ``系统建模方法``/``数学建模理论``
    → 0.33 (share 建模 only).  This separates "same name" from "related".
    """
    sa, sb = set(a or ""), set(b or "")
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / max(1, min(len(sa), len(sb)))


# 「X / X理论」式双写：同一个概念被写成两层粒度。这是生成式百科最常见的重复形态。
TYPE_SUFFIX = ("理论", "方法", "研究", "案例", "概念", "模型", "假说", "学说", "定律", "效应",
               "体系", "术")


def _is_prefix_of(short: str, long_: str) -> bool:
    short, long_ = (short or "").strip(), (long_ or "").strip()
    if len(short) < 2 or len(short) >= len(long_):
        return False
    return long_.startswith(short)


def _classify(a_title: str, b_title: str, char_ratio: float) -> tuple[str, str, str]:
    """Return (action, reason, title_relation).

    The earliest version used set-containedment and produced ``积分 ≈ 微积分基本定理``
    — a two-character title is contained in almost anything. Prefix matching plus
    a type-suffix check separates "same concept at two granularities" from
    "one name happens to be a substring of another".
    """
    if (a_title or "").strip() == (b_title or "").strip():
        return "merge", "完全同名 —— 同一概念在不同目录各留了一份", "exact"
    shorter, longer = sorted([a_title or "", b_title or ""], key=len)
    if _is_prefix_of(shorter, longer):
        if any(longer.endswith(s) for s in TYPE_SUFFIX):
            return "merge", "同一概念的两个粒度（X / X+理论式）", "prefix"
        return "cross-link", "后者是前者的延伸，但名字不同", "prefix"
    if char_ratio >= 3.0:
        return "fold-stub", f"篇幅相差 {char_ratio:.1f} 倍", "other"
    return "cross-link", "名字不同，但指向同一概念", "other"


def find_duplicates(
    docs: list[DocRecord],
    V: np.ndarray,
    backend: str = "",
    percentile: float = 99.0,
    min_sim: float | None = None,
    top: int = 20,
    knn: int = 12,
    exclude_ingest: bool = True,
) -> dict[str, Any]:
    """Return ranked duplicate candidates plus the evidence behind each one."""
    n = len(docs)
    if n < 2:
        return {"candidates": [], "reason": "corpus too small", "threshold": None}

    S = (V @ V.T).astype(np.float64)
    np.fill_diagonal(S, -1.0)

    tri = S[np.triu_indices(n, k=1)]
    p = float(np.percentile(tri, percentile))
    floor = _abs_floor(backend)
    thr = max(p, floor) if min_sim is None else float(min_sim)

    explicit, deg = _explicit_pairs(docs)
    pos = deg[deg > 0]
    hub_cut = max(float(np.percentile(pos, 99)), float(MIN_HUB_DEG)) if len(pos) else 0.0

    k = max(1, min(knn, n - 1))
    seen: set[tuple[int, int]] = set()
    cands: list[dict[str, Any]] = []
    skipped = {"hub": 0, "ingest": 0, "below_threshold": 0}

    for i in range(n):
        for j in np.argpartition(-S[i], k)[:k]:
            j = int(j)
            if j == i:
                continue
            key = (min(i, j), max(i, j))
            if key in seen:
                continue
            seen.add(key)

            sim = float(S[i, j])
            if sim < thr:
                skipped["below_threshold"] += 1
                continue
            if _is_hub(i, docs, deg, hub_cut) or _is_hub(j, docs, deg, hub_cut):
                skipped["hub"] += 1
                continue
            if exclude_ingest and (is_ingest(docs[i]) or is_ingest(docs[j])):
                skipped["ingest"] += 1
                continue

            a, b = docs[i], docs[j]
            ov = _char_overlap(a.title, b.title)
            ratio = max(a.chars, b.chars) / max(1, min(a.chars, b.chars))
            linked = key in explicit
            action, why, rel = _classify(a.title, b.title, ratio)

            cands.append({
                "a": {"title": a.title, "path": a.path, "folder": a.folder, "chars": a.chars},
                "b": {"title": b.title, "path": b.path, "folder": b.folder, "chars": b.chars},
                "sim": round(sim, 4),
                "char_overlap": round(ov, 3),
                "char_ratio": round(ratio, 2),
                "same_folder": a.folder == b.folder,
                "already_linked": linked,
                "action": action,
                "reason": why,
                "title_relation": rel,
                # 名字与向量必须同时同意才算高置信。实测在真实语料上，
                # 单看向量（p99=0.805）会给出 5,823 对，其中 97% 只是"相关"。
                "confidence": "high" if rel in ("exact", "prefix") else "low",
            })

    # 完全同名 > 前缀双写 > 其他；同类里按相似度
    rank = {"exact": 0, "prefix": 1, "other": 2}
    cands.sort(key=lambda c: (rank.get(c["title_relation"], 9), -c["sim"]))
    high = [c for c in cands if c["confidence"] == "high"]
    low = [c for c in cands if c["confidence"] == "low"]
    return {
        "threshold": {
            "used": round(thr, 4),
            f"p{percentile:g}": round(p, 4),
            "abs_floor": floor,
            "backend": backend,
        },
        "pairs_examined": len(seen),
        "skipped": skipped,
        "n_docs": n,
        "candidates": high[:top],
        "low_confidence": low[:max(3, min(10, top))],
        "total_candidates": len(cands),
        "counts": {"high": len(high), "low": len(low)},
    }


def gate(res: dict[str, Any], max_high: int) -> tuple[bool, str]:
    """Pre-ingest gate: fail when the corpus already carries duplicates.

    The real vault grew its 146 duplicates because several generation passes
    wrote to different paths without a title-uniqueness check. Cleaning them up
    once does not stop the next pass from adding more, so the check belongs in
    the pipeline as a gate rather than in a one-off report.

    Returns (ok, message). ``max_high < 0`` disables the gate; ``max_high = 0``
    fails on any duplicate. Anything above the limit fails.
    """
    if max_high < 0:
        return True, "gate disabled"
    n = int((res.get("counts") or {}).get("high", 0))
    if n <= max_high:
        return True, f"ok: {n} high-confidence pair(s), allowed {max_high}"
    return False, (f"FAIL: {n} high-confidence duplicate pair(s), limit {max_high}. "
                   f"Merge or cross-link them before ingesting more.")


def render_markdown(res: dict[str, Any]) -> str:
    t = res.get("threshold") or {}
    L = [
        "# Duplicate / merge candidates",
        "",
        f"> Docs: **{res.get('n_docs')}** · backend: `{t.get('backend') or 'n/a'}` · "
        f"pairs examined: {res.get('pairs_examined')}",
        f"> Threshold: **{t.get('used')}** "
        f"= max(p{str(t.get('p99') or t.get('p95') or '')}, floor {t.get('abs_floor')})",
        f"> Skipped: {res.get('skipped', {}).get('hub', 0)} hub/index pages, "
        f"{res.get('skipped', {}).get('ingest', 0)} machine-ingested, "
        f"{res.get('skipped', {}).get('below_threshold', 0)} below threshold",
        "",
        "Nothing here was modified. `merge` means the two titles are nearly the "
        "same string; `fold-stub` means one is a stub of the other; `cross-link` "
        "means same concept, different names — safest action is a link, not a merge.",
        "",
    ]
    cs = res.get("candidates") or []
    low = res.get("low_confidence") or []
    counts = res.get("counts") or {}
    if not cs and not low:
        L.append("No pairs cleared the threshold. On a clean, one-concept-per-note "
                 "vault that is the correct answer, not a failure.")
        return "\n".join(L) + "\n"

    n_exact = sum(1 for c in cs if c.get("title_relation") == "exact")
    n_prefix = sum(1 for c in cs if c.get("title_relation") == "prefix")
    n_low = counts.get("low", len(low))

    L.append("## High confidence — the name and the vectors both agree")
    L.append("")
    if counts:
        L.append(f"**{counts.get('high', len(cs))} pairs** out of {res.get('total_candidates')} "
                 f"cosine candidates. These are the ones worth acting on.")
        L.append("")
    if n_exact:
        L.append(f"- **{n_exact} pairs have exactly the same title.** The same entry survived in "
                 f"both a parent and a sub-discipline folder — whatever split the sub-discipline "
                 f"out copied instead of moved.")
    if n_prefix:
        L.append(f"- **{n_prefix} pairs are one term at two granularities** (`X` and `X理论` / "
                 f"`X方法` / `X术`). One concept, written twice as a concept note and a theory note.")
    L.append("")
    L += [
        "| # | A | B | sim | 已互链 | 建议 |",
        "|---:|---|---|---:|:---:|---|",
    ]
    for i, c in enumerate(cs, 1):
        L.append(
            f"| {i} | {c['a']['title']}<br>`{c['a']['path']}` "
            f"| {c['b']['title']}<br>`{c['b']['path']}` "
            f"| {c['sim']} | {'✓' if c['already_linked'] else '—'} "
            f"| **{c['action']}** — {c['reason']} |"
        )

    if low:
        L += [
            "",
            "## Low confidence — cosine only, names unrelated",
            "",
            f"**{n_low} pairs** sit above the cosine threshold with no name agreement. On the "
            f"real corpus this bucket was **97% unrelated** — the same similarity band that "
            f"produced a concept paired with a car manufacturer. Treat these as *possibly "
            f"related*, never as duplicates. Showing the top few:",
            "",
            "| A | B | sim |",
            "|---|---|---:|",
        ]
        for c in low:
            L.append(f"| {c['a']['title']} | {c['b']['title']} | {c['sim']} |")
        L += ["", "Raise the bar with `--min-sim` if this bucket is what you keep seeing."]
    return "\n".join(L) + "\n"
