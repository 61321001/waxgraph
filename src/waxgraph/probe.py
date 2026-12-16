"""The "three sentences" diagnosis for a Markdown vault (zero LLM).

Answers, for a Markdown vault, the three things a lifelong learner or a
content creator wants to know first:

  1. Are the things I learned recently adding new dimensions, or repeating
     what I already have?  (centered cosine + lexical effective rank +
     new-token rate)
  2. What are the three emptiest holes in my knowledge?  (dangling concepts)
  3. Which cross-domain topics is the structure asking me to write next?
     (cross-realm pairs in the corpus p90-p95 band, nothing in between)

Corrections that shaped the metric set:
  - Document-level ``effective_rank`` approaches N for any real corpus (near
    orthogonal vectors), so it says nothing about redundancy.  We use the
    anisotropy-aware measures from ``diagnose_stream_redundancy`` instead.
  - A fixed 0.70 cosine threshold is calibrated for dense embeddings; TF-IDF
    CJK cosines sit around 0.2.  We use the corpus distribution plus an
    explicit centered-cosine cut.
  - Topic candidates exclude log streams and hubs, must be cross-folder and
    cross-realm, and have no third note bridging their ends.
  - Similarity signals catch "per-note copying"; vocabulary signals catch
    "same topical band".  The verdict is a 2x2 over both families.

``build_degenerate`` builds deliberately degenerate control vaults
(the whole new window paraphrased from old notes) so tests can prove the
metrics discriminate.  ``waxgraph analyse`` renders this diagnosis plus up to
five actionable prescriptions.
"""
from __future__ import annotations

import datetime as dt
import os
import re
import shutil

import numpy as np

from . import embeddings, scanner, topology

TWIN_CUT = 0.50          # centered cosine; above this the two notes are the same idea
INGEST_RE = re.compile(r"cron|daily|journal|logs?|weekly|日报|早报|周报|readwise|inbox-ingest", re.I)
BOILER_LINES = [
    "## 本篇要点",
    "（以下为本期复习整理，内容与以往多次笔记重复。）",
    "- 关键词：同前",
]

VERDICT_TEXT = {
    "new_dimensions": {"en": "You are growing new dimensions", "zh": "你在长新维度"},
    "duplicate": {
        "en": "You are repeating what you already have — near-duplicate notes keep showing up",
        "zh": "在重复已有的东西：能找到高度相似的旧笔记，换个说法又记了一遍",
    },
    "same_band": {
        "en": "Reading a lot, but it all sits in the same topical band — no single note looks "
              "duplicated, yet the vocabulary does not grow",
        "zh": "读得多，但都在同一主题带 —— 单篇都不像，词汇却不增长",
    },
    "worst": {
        "en": "Both repeating content and failing to open new topics — the worst case",
        "zh": "既在重复已有内容，又没打开新主题 —— 最糟的一种",
    },
    "too_few": {"en": "Too few new notes to judge", "zh": "新笔记太少，不下结论"},
}

REASON_TEXT = {
    "no_dates": {
        "en": "no usable `created` dates (frontmatter, path or body)",
        "zh": "没有可用的日期（frontmatter、路径或正文）",
    },
    "no_window": {
        "en": "no notes on both sides of the window",
        "zh": "窗口两侧没有足够的笔记",
    },
}


# --------------------------------------------------------------------------- #
# data
# --------------------------------------------------------------------------- #
def load(vault: str, backend: str = "tfidf", model: str | None = None,
         base_url: str | None = None, npz_path: str | None = None):
    docs = scanner.scan_vault(vault)
    V, emeta = embeddings.compute_embeddings(docs, backend=backend, model=model, base_url=base_url, npz_path=npz_path)
    return docs, V, emeta


def centered(V: np.ndarray) -> np.ndarray:
    mu = V.mean(axis=0)
    Vc = V - mu
    return Vc / np.maximum(np.linalg.norm(Vc, axis=1, keepdims=True), 1e-12)


def _parse_date(s: str) -> dt.date | None:
    try:
        return dt.date.fromisoformat((s or "").strip()[:10])
    except ValueError:
        return None


def is_ingest(doc) -> bool:
    """Machine-ingested streams (cron / daily / weekly / clippings), not written by the user."""
    return bool(INGEST_RE.search(f"{doc.folder} {doc.category} {doc.path}"))


# --------------------------------------------------------------------------- #
# sentence 1
# --------------------------------------------------------------------------- #
def window_indices(docs, days: int):
    """Split the corpus into (new, old, cutoff, newest) by parsed dates."""
    dated = [(i, _parse_date(d.created)) for i, d in enumerate(docs)]
    dated = [(i, d) for i, d in dated if d is not None]
    if not dated:
        return None
    newest = max(d for _, d in dated)
    cutoff = newest - dt.timedelta(days=days)
    new = [i for i, d in dated if d >= cutoff]
    old = [i for i, d in dated if d < cutoff]
    if not new or not old:
        return None
    return new, old, cutoff, newest


def sentence_one(docs, V, days: int) -> dict:
    win = window_indices(docs, days)
    n_dated = sum(1 for d in docs if _parse_date(d.created) is not None)
    if win is None:
        dated = any(_parse_date(d.created) for d in docs)
        return {"available": False, "reason": "no_window" if dated else "no_dates",
                "n_dated": n_dated, "n_undated": len(docs) - n_dated}
    new, old, cutoff, newest = win

    ing = [i for i in new if is_ingest(docs[i])]
    auth = [i for i in new if not is_ingest(docs[i])]

    Vc = centered(V)
    Sc = Vc @ Vc.T
    np.fill_diagonal(Sc, -1.0)

    def batch(idxs: list[int]) -> dict | None:
        if len(idxs) < 2:
            return None
        maxsim = np.array([float(Sc[i, old].max()) for i in idxs if old])
        st = topology.diagnose_stream_redundancy(docs, V, idxs)
        b = {
            "n": len(idxs),
            "maxsim_median": round(float(np.median(maxsim)), 3) if len(maxsim) else None,
            "maxsim_p90": round(float(np.percentile(maxsim, 90)), 3) if len(maxsim) else None,
            "twins": int((maxsim >= TWIN_CUT).sum()),
            "lex_eff_rank": round(st["lexical_effective_rank"], 2),
            "_er_ratio": round(st["lexical_effective_rank"] / max(len(idxs), 1), 3),
            "content_redundancy_pct": round(st["content_redundancy"] * 100, 1),
            "new_token_rate_pct": round(st["marginal_new_token_rate"] * 100, 1),
            "boilerplate_pct": round(st["boilerplate_line_ratio"] * 100, 1),
        }
        # Two diseases, two detectors: similarity catches per-note copying,
        # vocabulary growth catches a narrow topical band.  Verdict is a 2x2.
        dup = (b["maxsim_median"] or 0) >= 0.45 or b["twins"] >= 0.3 * b["n"]
        homo = b["new_token_rate_pct"] < 25.0 or b["_er_ratio"] < 0.35
        b["dup"], b["homo"] = dup, homo
        code = "worst" if dup and homo else "duplicate" if dup else "same_band" if homo else "new_dimensions"
        b["verdict_code"] = code
        b["verdict"] = VERDICT_TEXT[code]["zh"]
        return b

    auth_b, ing_b, all_b = batch(auth), batch(ing), batch(new)
    headline = auth_b if auth_b else all_b
    code = headline["verdict_code"] if headline else "too_few"
    return {
        "available": True,
        "window_days": days,
        "window": [cutoff.isoformat(), newest.isoformat()],
        "n_new": len(new),
        "n_old": len(old),
        "n_all": len(docs),
        "n_dated": n_dated,
        "n_undated": len(docs) - n_dated,
        "n_ingest": len(ing),
        "n_authored": len(auth),
        "authored": auth_b,
        "ingest": ing_b,
        "all": all_b,
        "headline_is_authored": bool(auth_b),
        "verdict": VERDICT_TEXT[code]["zh"],
        "verdict_code": code,
        "small_sample": bool(auth_b) and auth_b["n"] < 5,
    }


# --------------------------------------------------------------------------- #
# sentence 2
# --------------------------------------------------------------------------- #
def sentence_two(analysis: dict, limit: int = 3) -> list[dict]:
    return (analysis.get("dangling_holes") or [])[:limit]


# --------------------------------------------------------------------------- #
# sentence 3
# --------------------------------------------------------------------------- #
def sentence_three(analysis: dict, V, docs, limit: int = 3) -> dict:
    """Separate "cross-domain topics to write" from "duplicates to merge".

    Thresholds are corpus-relative (TF-IDF and bge cosines live on different
    scales).  Topics sit in the p90-p95 band with no third note touching both
    ends; pairs above p99 are reported separately as merge candidates.
    """
    nodes = analysis["nodes"]
    n = len(nodes)
    S = (V @ V.T).astype(np.float64)
    tri = S[np.triu_indices(n, k=1)]
    p70, p90, p95, p99 = (float(np.percentile(tri, q)) for q in (70, 90, 95, 99))

    deg = np.array([nd["exp_deg"] for nd in nodes], dtype=float)
    pos = deg[deg > 0]
    hub_cut = float(np.percentile(pos, 95)) if len(pos) else float("inf")
    parent = [(d.path.rsplit("/", 1)[0].rsplit("/", 1)[-1] if "/" in d.path else "") for d in docs]
    stem = [d.path.rsplit("/", 1)[-1].rsplit(".", 1)[0] for d in docs]
    is_hub = [(deg[i] >= hub_cut or stem[i] == parent[i]) for i in range(n)]

    k = min(15, n - 1)
    cands: set[tuple[int, int]] = set()
    for i in range(n):
        for j in np.argpartition(-S[i], k)[:k]:
            j = int(j)
            if j != i:
                cands.add((min(i, j), max(i, j)))

    topics: list[dict] = []
    merges: list[dict] = []
    used_realms: set[tuple[int, int]] = set()
    used_merge: set[tuple[str, str]] = set()

    for u, v in sorted(cands, key=lambda p: -S[p[0], p[1]]):
        if nodes[u]["macro_comm"] == nodes[v]["macro_comm"]:
            continue
        if nodes[u]["folder"] == nodes[v]["folder"]:   # same folder does not count as cross-domain
            continue
        if is_ingest(docs[u]) or is_ingest(docs[v]) or is_hub[u] or is_hub[v]:
            continue
        sim = float(S[u, v])
        ru, rv = nodes[u]["macro_comm"], nodes[v]["macro_comm"]
        rkey = (min(ru, rv), max(ru, rv))

        if sim >= p99:
            t = tuple(sorted((docs[u].title, docs[v].title)))
            if t in used_merge:
                continue
            used_merge.add(t)
            merges.append({
                "a_title": docs[u].title, "a_path": docs[u].path, "a_folder": nodes[u]["folder"],
                "b_title": docs[v].title, "b_path": docs[v].path, "b_folder": nodes[v]["folder"],
                "sim": round(sim, 4),
            })
            continue

        if not (p90 <= sim < p95) or rkey in used_realms:
            continue
        if bool(np.any((S[:, u] > 0.80) & (S[:, v] > 0.80))):
            continue
        used_realms.add(rkey)
        topics.append({
            "a_title": docs[u].title, "a_path": docs[u].path, "a_folder": nodes[u]["folder"],
            "b_title": docs[v].title, "b_path": docs[v].path, "b_folder": nodes[v]["folder"],
            "sim": round(sim, 4), "realm_a": ru, "realm_b": rv,
            "a_realm": analysis["macro_realms"][ru]["label"] if ru < len(analysis["macro_realms"]) else "",
            "b_realm": analysis["macro_realms"][rv]["label"] if rv < len(analysis["macro_realms"]) else "",
        })

    band = {"p70": round(p70, 4), "p90": round(p90, 4), "p95": round(p95, 4), "p99": round(p99, 4)}
    return {"topics": topics[:limit], "merges": merges[:limit], "bands": band,
            "hub_cut_deg": round(hub_cut, 1) if hub_cut != float("inf") else None}


# --------------------------------------------------------------------------- #
# report assembly
# --------------------------------------------------------------------------- #
def report_from(docs, V, emeta, analysis, days: int = 30, vault: str = "") -> dict:
    """Assemble the three-sentence report from an already-scanned vault."""
    absp = os.path.abspath(vault) if vault else ""
    return {
        "vault": absp,
        "vault_name": os.path.basename(absp.rstrip("\\/")) if absp else "",
        "n_docs": len(docs),
        "elapsed": analysis["meta"]["elapsed_sec"],
        "embedder": emeta,
        "s1": sentence_one(docs, V, days),
        "s2": sentence_two(analysis),
        "s3": sentence_three(analysis, V, docs),
    }


def build_report(vault: str, days: int = 30, backend: str = "tfidf", model: str | None = None,
                 base_url: str | None = None, npz_path: str | None = None) -> dict:
    """Scan a vault, run the topology analysis, and return the three-sentence report."""
    docs, V, emeta = load(vault, backend=backend, model=model, base_url=base_url, npz_path=npz_path)
    analysis = topology.analyze_vault(docs, V, emeta)
    return report_from(docs, V, emeta, analysis, days=days, vault=vault)


# --------------------------------------------------------------------------- #
# degenerate control vaults (used by tests to prove the metrics discriminate)
# --------------------------------------------------------------------------- #
def build_degenerate(src: str, dst: str, docs, new_idx, old_idx,
                     keep: float = 0.8, donor_pool: int = 0) -> int:
    """Matched control: same vault, same window size; every note in the new batch
    is a paraphrase of a note already in the old corpus.

    ``donor_pool`` controls which failure mode is simulated:
      0  -> round-robin across the whole old corpus  (disease A: per-note copying)
      n  -> only the first n old notes as donors     (disease B: narrow topical band)
    """

    shutil.copytree(src, dst)
    pool = old_idx[:donor_pool] if donor_pool else old_idx
    made = 0
    for k, i in enumerate(new_idx):
        donor = docs[pool[k % len(pool)]]
        tgt = os.path.join(dst, *docs[i].path.split("/"))
        if not os.path.exists(tgt):
            continue
        with open(tgt, encoding="utf-8") as f:
            orig = f.read()
        fm = re.match(r"^---\n.*?\n---\n", orig, flags=re.S)
        frontmatter = fm.group(0) if fm else ""

        sents = [s.strip() for s in re.split(r"(?<=[。！？.!?])\s*", donor.text) if len(s.strip()) > 8]
        if not sents:
            continue
        kept = sents[: max(1, int(len(sents) * keep))]
        body = "\n".join(BOILER_LINES) + "\n\n" + "\n".join(reversed(kept)) + "\n"
        with open(tgt, "w", encoding="utf-8") as f:
            f.write(frontmatter + "\n" + body)
        made += 1
    return made


# --------------------------------------------------------------------------- #
# render
# --------------------------------------------------------------------------- #
def render(rep: dict, lang: str = "zh") -> str:
    zh = lang == "zh"
    s1, s2, s3 = rep["s1"], rep["s2"], rep["s3"]
    L = ["", "━" * 70,
         "  你的知识库，三句话" if zh else "  Your knowledge base in three sentences",
         f"  {rep['vault_name']} · {rep['n_docs']} {'篇' if zh else 'notes'} · {rep['elapsed']}s · "
         + ("0 LLM 调用" if zh else "0 LLM calls"),
         "━" * 70, ""]

    L.append("① 你最近学的东西，让你长了新维度，还是在重复自己？" if zh
             else "① Are you growing new dimensions, or repeating yourself?")
    L.append("")
    if not s1.get("available"):
        reason = s1.get("reason")
        rtext = REASON_TEXT.get(reason, {}).get(lang, str(reason))
        L.append(f"   （无法计算：{rtext}）" if zh else f"   (unavailable: {rtext})")
    else:
        if zh:
            L.append(f"   最近 {s1['window_days']} 天（{s1['window'][0]} → {s1['window'][1]}）"
                     f"新增 {s1['n_new']} 篇 = 机器摄入 {s1['n_ingest']} + 人手写 {s1['n_authored']}；"
                     f"旧库 {s1['n_old']} 篇（有日期 {s1.get('n_dated', s1['n_all'])}/{s1['n_all']} 篇）。")
            label = "你自己写的" if s1["authored"] else "全部新增"
        else:
            L.append(f"   Last {s1['window_days']} days ({s1['window'][0]} → {s1['window'][1]}): "
                     f"{s1['n_new']} new = {s1['n_ingest']} machine-ingested + {s1['n_authored']} written by you; "
                     f"old corpus {s1['n_old']} notes (dated {s1.get('n_dated', s1['n_all'])}/{s1['n_all']}).")
            label = "Written by you" if s1["authored"] else "All new notes"
        hb = s1["authored"] or s1["all"]
        if hb:
            L.append("")
            L.append(f"   【{label} {hb['n']} 篇】" if zh else f"   [{label} — {hb['n']} notes]")
            if zh:
                L.append(f"   · 词汇有效秩 {hb['lex_eff_rank']}/{hb['n']}"
                         f"（内容冗余 {hb['content_redundancy_pct']}%），新增词率 {hb['new_token_rate_pct']}%。")
                L.append(f"   · {hb['twins']} 篇能找到「孪生」（去均值余弦 ≥ {TWIN_CUT}）；"
                         f"与旧库最像一篇的中位相似度 {hb['maxsim_median']}（p90 {hb['maxsim_p90']}）。")
                L.append(f"   · 样板行占 {hb['boilerplate_pct']}%。")
            else:
                L.append(f"   · Lexical effective rank {hb['lex_eff_rank']}/{hb['n']} "
                         f"(content redundancy {hb['content_redundancy_pct']}%), new-token rate {hb['new_token_rate_pct']}%.")
                L.append(f"   · {hb['twins']} note(s) have a twin (centered cosine ≥ {TWIN_CUT}); "
                         f"median similarity to the closest old note {hb['maxsim_median']} (p90 {hb['maxsim_p90']}).")
                L.append(f"   · Boilerplate lines {hb['boilerplate_pct']}%.")
            L.append("")
            verdict = VERDICT_TEXT.get(hb.get("verdict_code", ""), {}).get(lang) or hb.get("verdict", "")
            L.append(f"   → 结论：{verdict}" if zh else f"   → Verdict: {verdict}")
            if s1["small_sample"]:
                L.append(f"     （样本只有 {hb['n']} 篇，仅供参考）" if zh else f"     (small sample: {hb['n']} notes)")
        ib = s1["ingest"]
        if ib:
            L.append("")
            if zh:
                L.append(f"   【机器摄入 {ib['n']} 篇】新增词率 {ib['new_token_rate_pct']}%、"
                         f"孪生 {ib['twins']} 篇 —— 这是抓取任务在重复，不是你在重复。")
            else:
                L.append(f"   [Machine-ingested — {ib['n']} notes] new-token rate {ib['new_token_rate_pct']}%, "
                         f"twins {ib['twins']} — that is the crawler repeating, not you.")

    L += ["", "② 你知识里最空的三个洞（被反复提到，但从来没有一篇笔记）" if zh
          else "② The three emptiest holes (mentioned repeatedly, never written)", ""]
    if not s2:
        L.append("   （没有检测到悬空引用）" if zh else "   (no dangling references detected)")
    for n, h in enumerate(s2, 1):
        L.append(f"   {n}. {h['concept']}  ── 被引用 {h['refs']} 次，0 篇笔记" if zh
                 else f"   {n}. {h['concept']}  — cited {h['refs']} time(s), 0 notes")

    L += ["", "③ 你还没写、但结构在叫你去写的跨界选题" if zh
          else "③ Cross-domain topics the structure is asking you to write", ""]
    b = s3["bands"]
    if zh:
        L.append(f"   本语料分位数：p90={b['p90']}　p95={b['p95']}　p99={b['p99']}")
        L.append("   选题取 p90–p95（相关但不是同一件事）；p99 以上归为「该合并的重复」。")
    else:
        L.append(f"   Corpus quantiles: p90={b['p90']}  p95={b['p95']}  p99={b['p99']}")
        L.append('   Topics come from the p90–p95 band (related, not the same thing); p99+ counts as "should merge".')
    L.append("")
    if not s3["topics"]:
        L.append("   （这个语料里没有落在 p90–p95 区间的跨界对）" if zh
                 else "   (no cross-realm pair in the p90–p95 band)")
    for n, t in enumerate(s3["topics"], 1):
        L.append(f"   {n}. {t['a_title']}  [{t['a_folder']}]")
        L.append(f"      ⇄  {t['b_title']}  [{t['b_folder']}]")
        if zh:
            L.append(f"      相似度 {t['sim']}（在 p90–p95 之间）· 跨 realm · 中间没有任何一篇笔记")
        else:
            L.append(f"      similarity {t['sim']} (p90–p95 band) · cross-realm · nothing in between")
        L.append("")
    if s3["merges"]:
        if zh:
            L += ["   顺带发现：以下两两相似度超过本语料 p99，且分散在不同文件夹 —— "
                  "优先互链，或考虑合并", ""]
        else:
            L += ["   Bonus: these pairs are above the corpus p99 and live in different folders — "
                  "cross-link first, or consider merging", ""]
        for n, m in enumerate(s3["merges"], 1):
            L.append(f"   {n}. {m['a_title']} [{m['a_folder']}]  ≈  {m['b_title']} [{m['b_folder']}]"
                     f"  （相似度 {m['sim']}）" if zh else
                     f"   {n}. {m['a_title']} [{m['a_folder']}]  ≈  {m['b_title']} [{m['b_folder']}]"
                     f"  (similarity {m['sim']})")
        L.append("")

    L.append("━" * 70)
    return "\n".join(L)
