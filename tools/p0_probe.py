#!/usr/bin/env python3
"""P0 probe — the three sentences (corrected metric set).

Answers, for a Markdown vault, the only three things a lifelong learner or a
content creator wants to know on opening day:

  1. 我最近学的东西，让我长了新维度，还是在重复自己？（去均值余弦 + 词汇有效秩 + 新增词率）
  2. 我的知识里最空的三个洞是什么？（悬空概念）
  3. 有哪三个我还没写、但结构在叫我去写的跨界选题？（负曲率桥 + 无人区）

Corrections over the first probe:
  - Document-level `effective_rank` approaches N for any real corpus (near
    orthogonal vectors), so it says nothing about redundancy. This is the trap
    theory.md section 5 warns about. We use the three anisotropy-aware measures
    that `diagnose_stream_redundancy` already defines instead.
  - A fixed 0.70 cosine threshold is calibrated for dense embeddings. TF-IDF
    CJK cosines sit around 0.2, so the duplicate count was structurally zero.
    We report the distribution and use an explicit centered-cosine cut.
  - Topic candidates now exclude log streams (they correlate with everything),
    and require negative curvature (a bridge, not a redundant cluster).

`--control` builds deliberately degenerate copies of the vault (every note in
the new window is replaced by a paraphrase of an old note, reusing its
vocabulary) and prints the reports side by side. If the three sentences cannot
tell those apart from a healthy vault, they are decoration.

Usage:
    python tools/p0_probe.py examples/demo-vault --days 30 --out .p0-out
    python tools/p0_probe.py examples/demo-vault --control
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shutil
import sys
import tempfile

import numpy as np

from waxgraph import embeddings, scanner, topology

LOG_FOLDERS = {"journal", "daily", "logs", "log", "cron", "weekly", "周报", "日报"}
TWIN_CUT = 0.50          # centered cosine; above this the two notes are the same idea
INGEST_RE = re.compile(r"cron|daily|journal|logs?|weekly|日报|早报|周报|readwise|inbox-ingest", re.I)
BOILER_LINES = [
    "## 本篇要点",
    "（以下为本期复习整理，内容与以往多次笔记重复。）",
    "- 关键词：同前",
]


# --------------------------------------------------------------------------- #
# data
# --------------------------------------------------------------------------- #
def load(vault: str):
    docs = scanner.scan_vault(vault)
    V, emeta = embeddings.compute_embeddings(docs, backend="tfidf")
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
    """机器摄入的流水（cron / 日报 / 周报 / 剪藏），不是人自己写的东西。

    这一步至关重要：不分开的话，任何有定时抓取的用户都会被告知"你在重复自己"，
    而实际上重复的是他的机器人。真实语料上 74 篇新增里 63 篇是 cron 早报。
    """
    return bool(INGEST_RE.search(f"{doc.folder} {doc.category} {doc.path}"))


# --------------------------------------------------------------------------- #
# sentence 1
# --------------------------------------------------------------------------- #
def window_indices(docs, days: int):
    """Split the corpus into (new, old, cutoff, newest) by frontmatter `created`."""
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
    if win is None:
        return {"available": False, "reason": "no usable frontmatter `created` dates"}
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
        # 两种病必须分开判：相似度类抓「逐篇复制」，词频类抓「主题同质」。
        # 实测没有任何单一指标能同时覆盖两者，所以判成一个 2x2。
        dup = (b["maxsim_median"] or 0) >= 0.45 or b["twins"] >= 0.3 * b["n"]
        homo = b["new_token_rate_pct"] < 25.0 or b["_er_ratio"] < 0.35
        b["dup"], b["homo"] = dup, homo
        b["verdict"] = (
            "既在重复已有内容，又没打开新主题 —— 最糟的一种" if dup and homo else
            "在重复已有的东西：能找到高度相似的旧笔记，换个说法又记了一遍" if dup else
            "读得多，但都在同一主题带 —— 单篇都不像，词汇却不增长" if homo else
            "你在长新维度"
        )
        return b

    auth_b, ing_b, all_b = batch(auth), batch(ing), batch(new)
    headline = auth_b if auth_b else all_b
    return {
        "available": True,
        "window_days": days,
        "window": [cutoff.isoformat(), newest.isoformat()],
        "n_new": len(new),
        "n_old": len(old),
        "n_all": len(docs),
        "n_ingest": len(ing),
        "n_authored": len(auth),
        "authored": auth_b,
        "ingest": ing_b,
        "all": all_b,
        "headline_is_authored": bool(auth_b),
        "verdict": headline["verdict"] if headline else "新笔记太少，不下结论",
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
    """把「跨界选题」和「该合并的重复」分开。

    阈值必须按 backend 定：TF-IDF 的余弦和 bge 的余弦不在一个尺度上。
    bge 上 p50≈0.59、p90≈0.70，0.88 已经是"同一个东西"而不是"相关但不同"。
    所以这里一律用当前语料的分位数，不写死绝对值。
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

    # 候选：每篇的 top-k 近邻（而不是依赖 analyze 已经滤过的 hidden_bridges，
    # 那份是"相似度越高越好"排序的，排在前面的全是近义词）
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
        if nodes[u]["folder"] == nodes[v]["folder"]:   # 同一个文件夹里，不算跨界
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
                "a_title": docs[u].title, "a_folder": nodes[u]["folder"],
                "b_title": docs[v].title, "b_folder": nodes[v]["folder"],
                "sim": round(sim, 4),
            })
            continue

        if not (p90 <= sim < p95) or rkey in used_realms:
            continue
        # 无人区：不能有第三篇同时贴近两端
        if bool(np.any((S[:, u] > 0.80) & (S[:, v] > 0.80))):
            continue
        used_realms.add(rkey)
        topics.append({
            "a_title": docs[u].title, "a_folder": nodes[u]["folder"],
            "b_title": docs[v].title, "b_folder": nodes[v]["folder"],
            "sim": round(sim, 4), "realm_a": ru, "realm_b": rv,
            "a_realm": analysis["macro_realms"][ru]["label"] if ru < len(analysis["macro_realms"]) else "",
            "b_realm": analysis["macro_realms"][rv]["label"] if rv < len(analysis["macro_realms"]) else "",
        })

    band = {"p70": round(p70, 4), "p90": round(p90, 4), "p95": round(p95, 4), "p99": round(p99, 4)}
    return {"topics": topics[:limit], "merges": merges[:limit], "bands": band,
            "hub_cut_deg": round(hub_cut, 1) if hub_cut != float("inf") else None}

# --------------------------------------------------------------------------- #
# control corpus
# --------------------------------------------------------------------------- #
def build_degenerate(src: str, dst: str, docs, new_idx, old_idx,
                     keep: float = 0.8, donor_pool: int = 0) -> int:
    """Matched control: same vault, same window size; every note in the new batch
    is a paraphrase of a note that is already in the old corpus.

    `donor_pool` controls which failure mode we simulate:
      0  → round-robin across the whole old corpus  (病 A: 逐篇复制，词汇广度不减)
      n  → only the first n old notes as donors     (病 B: 反复读同一批东西)

    Two arms are needed because the two diseases need different detectors:
    per-document similarity catches A, vocabulary growth catches B.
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

        # 用 donor 的句子重组成一篇"新"笔记：保留词汇，只换顺序与删减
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
def build_report(vault: str, days: int) -> dict:
    docs, V, emeta = load(vault)
    analysis = topology.analyze_vault(docs, V, emeta)
    return {
        "vault": os.path.abspath(vault),
        "vault_name": os.path.basename(os.path.abspath(vault).rstrip("\\/")),
        "n_docs": len(docs),
        "elapsed": analysis["meta"]["elapsed_sec"],
        "embedder": emeta,
        "s1": sentence_one(docs, V, days),
        "s2": sentence_two(analysis),
        "s3": sentence_three(analysis, V, docs),
    }


def render(rep: dict) -> str:
    s1, s2, s3 = rep["s1"], rep["s2"], rep["s3"]
    L = ["", "━" * 70,
         "  你的知识库，三句话",
         f"  {rep['vault_name']} · {rep['n_docs']} 篇 · {rep['elapsed']}s · 0 LLM 调用",
         "━" * 70, ""]

    L.append("① 你最近学的东西，让你长了新维度，还是在重复自己？")
    L.append("")
    if not s1.get("available"):
        L.append(f"   （无法计算：{s1.get('reason')}）")
    else:
        L.append(f"   最近 {s1['window_days']} 天（{s1['window'][0]} → {s1['window'][1]}）"
                 f"新增 {s1['n_new']} 篇 = 机器摄入 {s1['n_ingest']} + 人手写 {s1['n_authored']}；"
                 f"旧库 {s1['n_old']} 篇。")
        hb = s1["authored"] or s1["all"]
        label = "你自己写的" if s1["authored"] else "全部新增"
        if hb:
            L.append("")
            L.append(f"   【{label} {hb['n']} 篇】")
            L.append(f"   · 词汇有效秩 {hb['lex_eff_rank']}/{hb['n']}"
                     f"（内容冗余 {hb['content_redundancy_pct']}%），新增词率 {hb['new_token_rate_pct']}%。")
            L.append(f"   · {hb['twins']} 篇能找到「孪生」（去均值余弦 ≥ {TWIN_CUT}）；"
                     f"与旧库最像一篇的中位相似度 {hb['maxsim_median']}（p90 {hb['maxsim_p90']}）。")
            L.append(f"   · 样板行占 {hb['boilerplate_pct']}%。")
            L.append("")
            L.append(f"   → 结论：{hb['verdict']}")
            if s1["small_sample"]:
                L.append(f"     （样本只有 {hb['n']} 篇，仅供参考）")
        ib = s1["ingest"]
        if ib:
            L.append("")
            L.append(f"   【机器摄入 {ib['n']} 篇】新增词率 {ib['new_token_rate_pct']}%、"
                     f"孪生 {ib['twins']} 篇 —— 这是抓取任务在重复，不是你在重复。")

    L += ["", "② 你知识里最空的三个洞（被反复提到，但从来没有一篇笔记）", ""]
    if not s2:
        L.append("   （没有检测到悬空引用）")
    for n, h in enumerate(s2, 1):
        L.append(f"   {n}. {h['concept']}  ── 被引用 {h['refs']} 次，0 篇笔记")

    L += ["", "③ 你还没写、但结构在叫你去写的跨界选题", ""]
    b = s3["bands"]
    L.append(f"   本语料分位数：p90={b['p90']}　p95={b['p95']}　p99={b['p99']}")
    L.append(f"   选题取 p90–p95（相关但不是同一件事）；p99 以上归为「该合并的重复」。")
    L.append("")
    if not s3["topics"]:
        L.append("   （这个语料里没有落在 p90–p95 区间的跨界对）")
    for n, t in enumerate(s3["topics"], 1):
        L.append(f"   {n}. {t['a_title']}  [{t['a_folder']}]")
        L.append(f"      ⇄  {t['b_title']}  [{t['b_folder']}]")
        L.append(f"      相似度 {t['sim']}（在 p90–p95 之间）· 跨 realm · 中间没有任何一篇笔记")
        L.append("")
    if s3["merges"]:
        L += ["   顺带发现：以下两两相似度超过本语料 p99，且分散在不同文件夹 —— "
              "优先互链，或考虑合并", ""]
        for n, m in enumerate(s3["merges"], 1):
            L.append(f"   {n}. {m['a_title']} [{m['a_folder']}]  ≈  {m['b_title']} [{m['b_folder']}]"
                     f"  （相似度 {m['sim']}）")
        L.append("")

    L.append("━" * 70)
    return "\n".join(L)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="p0_probe")
    ap.add_argument("vault")
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--out", default=None)
    ap.add_argument("--control", action="store_true",
                    help="also run on degenerate copies (new notes paraphrased from old ones) to prove the metrics discriminate")
    a = ap.parse_args(argv)

    rep = build_report(a.vault, a.days)
    text = render(rep)
    print(text)

    payload = {"healthy": rep}

    if a.control:
        hdocs, _, _ = load(a.vault)
        win = window_indices(hdocs, a.days)
        if win is None:
            print("\ncontrol skipped: corpus has no usable date window")
        else:
            new_idx, old_idx = win[0], win[1]
            arms = [("病 A 逐篇复制", 0), ("病 B 只读同一批", 3)]
            rows = []
            for i, (label, pool) in enumerate(arms):
                tmp = os.path.join(tempfile.mkdtemp(prefix="p0-ctl-"), "vault")
                build_degenerate(a.vault, tmp, hdocs, new_idx, old_idx, donor_pool=pool)
                crep = build_report(tmp, a.days)
                payload[f"control_{i}"] = {**crep, "label": label}
                rows.append(crep["s1"])
                shutil.rmtree(os.path.dirname(tmp), ignore_errors=True)

            h = rep["s1"]
            ha = h.get("all") or {}
            print("\n" + "═" * 74)
            print(f"  指标验证矩阵：同 {h.get('n_old')} 篇旧库、同 {h.get('n_new')} 篇新批次，只换新批次的成因")
            print("═" * 74)
            print(f"{'指标':<24}{'健康':>10}{'病A 复制':>10}{'病B 同质':>10}  期望")
            print("-" * 74)
            spec = [
                ("有孪生的篇数", "twins", None, "高", "high"),
                ("最像一篇中位相似度", "maxsim_median", None, "高", "high"),
                ("样板行 %", "boilerplate_pct", None, "高", "high"),
                ("内容冗余 %", "content_redundancy_pct", None, "高", "high"),
                ("新增词率 %", "new_token_rate_pct", None, "低", "low"),
                ("词汇有效秩/篇", "_er_ratio", None, "低", "low"),
            ]
            for label, key, _, direction, better in spec:
                hv = ha.get(key)
                av = (rows[0].get("all") or {}).get(key)
                bv = (rows[1].get("all") or {}).get(key)
                mk = lambda v: "✅" if isinstance(v, (int, float)) and isinstance(hv, (int, float)) and (
                    (v > hv) if better == "high" else (v < hv)) else "❌"
                print(f"{label:<24}{str(hv):>10}{str(av):>10}{str(bv):>10}  {direction}  {mk(av)} {mk(bv)}")
            print("-" * 74)
            print("  读法：相似度类指标抓病 A，词频类指标抓病 B；没有单一指标能同时覆盖两者，")
            print("        所以结论必须两族同时看，判成一个 2x2。")
            print("-" * 74)
            print(f"{'判定':<24}{'健康':>10}{'病A 复制':>10}{'病B 同质':>10}")
            for arm, s in (("· 重复?", "dup"), ("· 同质?", "homo")):
                print(f"{arm:<24}{str(ha.get(s)):>10}{str((rows[0].get('all') or {}).get(s)):>10}"
                      f"{str((rows[1].get('all') or {}).get(s)):>10}")
            print(f"{'· 结论':<23}")
            for nm, s in (("健康", h), ("病A", rows[0]), ("病B", rows[1])):
                print(f"    {nm}: {s.get('verdict')}")
            print("═" * 74)

    if a.out:
        os.makedirs(a.out, exist_ok=True)
        with open(os.path.join(a.out, "p0.json"), "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        with open(os.path.join(a.out, "p0.txt"), "w", encoding="utf-8") as f:
            f.write(text + "\n")
        print(f"\nwritten: {a.out}/p0.json · p0.txt")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
