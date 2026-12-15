"""Acceptance check: did the notes written since a baseline actually help?

``waxgraph analyse <vault> --save`` records a baseline snapshot (metrics,
dangling holes, cross-domain topics, hidden bridges, baseline prescriptions and
per-document hashes).  After writing an answer, ``waxgraph check <vault>``
compares the current vault against that baseline and answers a single
question: **accepted or rejected?**

Gate (any one is enough, and at least one new/changed note must exist):

  l_down         the map-equation codelength (folder or Infomap macro) dropped
  hole_closed    a dangling concept from the baseline now has a note
  rank_up        the recent authored batch's effective-rank ratio rose
  bridge_formed  a baseline p90-p95 topic pair is now linked from a new/changed
                 note, or a new cross-folder hidden bridge appeared

Everything is zero-LLM and deterministic.  Only the baseline file is written,
and only by ``analyse --save``; ``check`` itself is read-only.
"""
from __future__ import annotations

import datetime as dt
import json
import os
from typing import Any

from .scanner import norm_name

BASELINE_VERSION = 1
DEFAULT_BASELINE_NAME = "analyse-baseline.json"


def default_baseline_path(vault: str) -> str:
    return os.path.join(os.path.abspath(vault), ".waxgraph", DEFAULT_BASELINE_NAME)


def _now_iso() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def load_baseline(path: str) -> dict[str, Any]:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save_baseline(path: str, baseline: dict[str, Any]) -> str:
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(baseline, f, ensure_ascii=False, indent=2)
    return path


def _doc_keys(doc) -> set[str]:
    keys = {norm_name(doc.title), norm_name(doc.stem), norm_name(doc.path)}
    keys.update(norm_name(a) for a in doc.aliases)
    keys.discard("")
    return keys


def _metrics_of(analysis: dict[str, Any]) -> dict[str, Any]:
    it = analysis["information_theory"]
    gr = analysis["graph"]
    gm = analysis["geometry"]
    return {
        "L_flat": it["L1_flat_bits"],
        "L_folder": it["L_folder_bits"],
        "L_macro": it["L_macro_bits"],
        "L_folder_savings_pct": it["L_folder_savings_pct"],
        "L_macro_savings_pct": it["L_macro_savings_pct"],
        "H2_folder": it["H2_folder_bits"],
        "H2_macro": it["H2_macro_bits"],
        "explicit_edges": gr["explicit_edges"],
        "semantic_edges": gr["semantic_edges"],
        "hybrid_edges": gr["hybrid_edges"],
        "negative_bridges": gm["negative_bridges"],
    }


def _batch(s1: dict[str, Any] | None) -> dict[str, Any] | None:
    if not isinstance(s1, dict) or not s1.get("available"):
        return None
    return s1.get("authored") or s1.get("all")


def build_baseline(docs, V, emeta, analysis: dict[str, Any], rep: dict[str, Any],
                   prescriptions: list[dict[str, Any]], days: int, vault: str,
                   embedder_args: dict[str, Any] | None = None) -> dict[str, Any]:
    holes = [{"concept": h.get("concept"), "refs": int(h.get("refs", 0))}
             for h in (analysis.get("dangling_holes") or []) if h.get("concept")]
    topics = [{
        "a_title": t.get("a_title"), "b_title": t.get("b_title"),
        "a_path": t.get("a_path"), "b_path": t.get("b_path"), "sim": t.get("sim"),
    } for t in ((rep.get("s3") or {}).get("topics") or [])]
    hidden = [{
        "a": b.get("u_title"), "b": b.get("v_title"), "sim": b.get("sim"), "kappa": b.get("kappa"),
    } for b in (analysis.get("hidden_bridges") or [])]
    return {
        "version": BASELINE_VERSION,
        "saved_at": _now_iso(),
        "vault": os.path.abspath(vault),
        "n_docs": len(docs),
        "days": int(days),
        "embedder_args": dict(embedder_args or {}),
        "summary": rep.get("s1"),
        "metrics": _metrics_of(analysis),
        "holes": holes,
        "topics": topics,
        "hidden_bridges": hidden,
        "prescriptions": prescriptions,
        "docs": {d.path: d.sha256 for d in docs},
    }


def compare(baseline: dict[str, Any], docs, analysis: dict[str, Any], rep: dict[str, Any],
            vault: str | None = None) -> dict[str, Any]:
    """Compare the current vault against ``baseline`` and render the gate result as data."""
    b_docs = baseline.get("docs") or {}
    cur = {d.path: d.sha256 for d in docs}
    new_paths = sorted(set(cur) - set(b_docs))
    changed_paths = sorted(p for p in (set(cur) & set(b_docs)) if cur[p] != b_docs[p])
    removed_paths = sorted(set(b_docs) - set(cur))
    by_path = {d.path: d for d in docs}
    changed_docs = [by_path[p] for p in new_paths + changed_paths]

    all_keys: set[str] = set()
    for d in docs:
        all_keys |= _doc_keys(d)

    # --- holes -------------------------------------------------------------
    base_holes = [h.get("concept") for h in (baseline.get("holes") or []) if h.get("concept")]
    cur_holes = [h.get("concept") for h in (analysis.get("dangling_holes") or []) if h.get("concept")]
    closed = [c for c in base_holes if norm_name(c) in all_keys]
    still_open = [c for c in base_holes if c not in set(closed)]
    opened = [c for c in cur_holes if c not in set(base_holes)]

    # --- effective rank (recent authored batch) ----------------------------
    b_batch = _batch(baseline.get("summary"))
    c_batch = _batch((rep or {}).get("s1"))
    rank_up: bool | None = None
    if b_batch and c_batch:
        rank_up = bool(c_batch["_er_ratio"] > b_batch["_er_ratio"] + 1e-4)

    def _rank_view(b: dict[str, Any] | None) -> dict[str, Any] | None:
        if not b:
            return None
        return {"n": b.get("n"), "lex_eff_rank": b.get("lex_eff_rank"), "ratio": b.get("_er_ratio"),
                "new_token_rate_pct": b.get("new_token_rate_pct")}

    # --- bridges -----------------------------------------------------------
    def find_doc(title: str | None):
        if not title:
            return None
        nk = norm_name(title)
        for d in docs:
            if nk in _doc_keys(d):
                return d
        return None

    bridged: list[dict[str, str]] = []
    for t in (baseline.get("topics") or []):
        a_title, b_title = t.get("a_title"), t.get("b_title")
        da, db = find_doc(a_title), find_doc(b_title)
        if not da or not db:
            continue
        ka, kb = _doc_keys(da), _doc_keys(db)
        for d in changed_docs:
            tn = {norm_name(lk.get("target", "")) for lk in d.links}
            if (tn & ka) and (tn & kb):
                bridged.append({"a": a_title, "b": b_title})
                break

    def hb_key(a: str | None, b: str | None) -> tuple[str, str]:
        return tuple(sorted((norm_name(a or ""), norm_name(b or ""))))

    base_hb = {hb_key(x.get("a"), x.get("b")) for x in (baseline.get("hidden_bridges") or [])}
    new_hidden = []
    for h in (analysis.get("hidden_bridges") or []):
        if hb_key(h.get("u_title"), h.get("v_title")) not in base_hb:
            new_hidden.append({"a": h.get("u_title"), "b": h.get("v_title"),
                               "sim": h.get("sim"), "kappa": h.get("kappa")})

    # --- baseline prescriptions addressed ---------------------------------
    addressed: list[str] = []
    still_open_px: list[str] = []
    bridged_pairs = {(x["a"], x["b"]) for x in bridged}
    for p in (baseline.get("prescriptions") or []):
        pid, act = p.get("id"), p.get("action")
        tg = p.get("targets") or []
        done = False
        if act == "fill_hole" and tg:
            done = norm_name(tg[0]) in all_keys
        elif act == "explore" and len(tg) >= 2:
            done = (tg[0], tg[1]) in bridged_pairs
        elif act == "merge" and len(tg) >= 2:
            ev = p.get("evidence") or {}
            a_p, b_p = ev.get("a_path"), ev.get("b_path")
            done = bool((a_p and a_p not in cur) or (b_p and b_p not in cur))
        elif act == "stop_writing":
            done = bool(c_batch and c_batch.get("verdict_code") not in ("duplicate", "same_band", "worst"))
        (addressed if done else still_open_px).append(pid)

    # --- metrics -----------------------------------------------------------
    bm = baseline.get("metrics") or {}
    cm = _metrics_of(analysis)
    keys = ("L_flat", "L_folder", "L_macro", "L_folder_savings_pct", "L_macro_savings_pct",
            "H2_folder", "H2_macro", "explicit_edges", "semantic_edges", "hybrid_edges", "negative_bridges")
    delta: dict[str, Any] = {}
    for k in keys:
        if isinstance(bm.get(k), (int, float)) and isinstance(cm.get(k), (int, float)):
            delta[k] = round(float(cm[k]) - float(bm[k]), 4)
    l_down = bool(
        (delta.get("L_folder", 0.0) <= -1e-4) or (delta.get("L_macro", 0.0) <= -1e-4)
    )
    hole_closed = bool(closed)
    bridge_formed = bool(bridged or new_hidden)
    changes = bool(new_paths or changed_paths)
    accepted = changes and bool(l_down or hole_closed or (rank_up is True) or bridge_formed)

    vault_path = vault or baseline.get("vault") or ""
    return {
        "vault": os.path.abspath(vault_path) if vault_path else "",
        "vault_name": os.path.basename(os.path.abspath(vault_path).rstrip("\\/")) if vault_path else "",
        "accepted": accepted,
        "gates": {
            "changes": changes,
            "l_down": l_down,
            "hole_closed": hole_closed,
            "rank_up": rank_up,
            "bridge_formed": bridge_formed,
        },
        "baseline": {
            "saved_at": baseline.get("saved_at"),
            "n_docs": baseline.get("n_docs"),
            "days": baseline.get("days"),
        },
        "current": {
            "n_docs": len(docs),
            "elapsed": analysis.get("meta", {}).get("elapsed_sec"),
        },
        "changes": {"new": new_paths, "changed": changed_paths, "removed": removed_paths},
        "metrics": {"baseline": bm, "current": cm, "delta": delta},
        "rank": {"baseline": _rank_view(b_batch), "current": _rank_view(c_batch), "up": rank_up},
        "holes": {
            "baseline_n": len(base_holes),
            "current_n": len(cur_holes),
            "closed": closed,
            "open": still_open,
            "new": opened,
        },
        "bridges": {
            "topics_addressed": bridged,
            "new_hidden": new_hidden,
            "baseline_topics": len(baseline.get("topics") or []),
        },
        "prescriptions": {"addressed": addressed, "open": still_open_px},
    }


def render(res: dict[str, Any], lang: str = "en") -> str:
    zh = lang == "zh"
    b, c = res["baseline"], res["current"]
    ch = res["changes"]
    g = res["gates"]
    m = res["metrics"]
    bm, cm, d = m["baseline"], m["current"], m["delta"]

    def tick(ok: bool | None) -> str:
        return "—" if ok is None else ("✓" if ok else "✗")

    L = ["", "━" * 70,
         "  WaxGraph 验收" if zh else "  WaxGraph check",
         f"  {res['vault_name']} · {b.get('n_docs')} → {c.get('n_docs')} "
         + ("篇" if zh else "notes")
         + (" · 基线 " if zh else " · baseline ") + f"{b.get('saved_at')}"
         + (f" · {b.get('days')} 天窗口" if zh else f" · {b.get('days')}-day window"),
         "━" * 70, ""]

    L.append(("自基线以来的变化：" if zh else "Changes since baseline: ")
             + f"+{len(ch['new'])} {'新增' if zh else 'new'}, "
             + f"{len(ch['changed'])} {'修改' if zh else 'changed'}, "
             + f"{len(ch['removed'])} {'删除' if zh else 'removed'}")
    for p in ch["new"][:5]:
        L.append(f"   + `{p}`")
    for p in ch["changed"][:5]:
        L.append(f"   ~ `{p}`")
    for p in ch["removed"][:5]:
        L.append(f"   - `{p}`")
    L.append("")

    verdict = ("通过" if zh else "ACCEPTED") if res["accepted"] else ("未通过" if zh else "REJECTED")
    L.append(("门控：" if zh else "Gate: ") + verdict)
    L.append("  " + tick(g["changes"]) + (" 有新增/修改的笔记" if zh else "  new/changed notes exist"))
    L.append("  " + tick(g["l_down"]) + " L (map equation) " + ("下降" if g["l_down"] else "没下降")
             if zh else "  " + tick(g["l_down"]) + " L (map equation) " + ("dropped" if g["l_down"] else "did not drop"))
    L.append("  " + tick(g["hole_closed"]) + " " + ("悬空洞被关闭" if zh else "a dangling hole was closed"))
    if g["rank_up"] is None:
        L.append("  — " + ("有效秩（窗口不可用）" if zh else "effective rank (window unavailable)"))
    else:
        L.append("  " + tick(g["rank_up"]) + " " + ("有效秩上升" if zh else "effective-rank ratio rose"))
    L.append("  " + tick(g["bridge_formed"]) + " " + ("形成新桥" if zh else "a new bridge formed"))
    L.append("")

    L.append(("对比：" if zh else "Metrics:"))
    fmt = lambda v: f"{v:.4f}" if isinstance(v, (int, float)) else str(v)
    L.append(f"   · L flat/folder/macro: {fmt(bm.get('L_flat'))} / {fmt(bm.get('L_folder'))} / {fmt(bm.get('L_macro'))}"
             f" → {fmt(cm.get('L_flat'))} / {fmt(cm.get('L_folder'))} / {fmt(cm.get('L_macro'))}")
    L.append(f"   · L folder/macro savings: {fmt(bm.get('L_folder_savings_pct'))}% / {fmt(bm.get('L_macro_savings_pct'))}%"
             f" → {fmt(cm.get('L_folder_savings_pct'))}% / {fmt(cm.get('L_macro_savings_pct'))}%")
    L.append(f"   · H2 folder/macro: {fmt(bm.get('H2_folder'))} / {fmt(bm.get('H2_macro'))}"
             f" → {fmt(cm.get('H2_folder'))} / {fmt(cm.get('H2_macro'))}")
    L.append(f"   · edges explicit/semantic/hybrid: {bm.get('explicit_edges')} / {bm.get('semantic_edges')} / {bm.get('hybrid_edges')}"
             f" → {cm.get('explicit_edges')} / {cm.get('semantic_edges')} / {cm.get('hybrid_edges')}")

    h = res["holes"]
    closed_txt = "、".join(h["closed"][:5]) if zh else ", ".join(h["closed"][:5])
    L.append(("   · 洞：" if zh else "   · holes: ")
             + (f"基线 {h['baseline_n']}，关闭 {len(h['closed'])}" + (f"（{closed_txt}）" if h['closed'] else "")
                if zh else f"baseline {h['baseline_n']}, closed {len(h['closed'])}"
                + (f" ({closed_txt})" if h['closed'] else ""))
             + (f"，仍开 {len(h['open'])}，新增 {len(h['new'])}" if zh else f", open {len(h['open'])}, new {len(h['new'])}"))
    r = res["rank"]
    if r["baseline"] and r["current"]:
        b_r, c_r = r["baseline"], r["current"]
        L.append(("   · 有效秩（最近一批）：" if zh else "   · effective rank (recent batch): ")
                 + f"{b_r['lex_eff_rank']}/{b_r['n']} ({b_r['ratio']}) → {c_r['lex_eff_rank']}/{c_r['n']} ({c_r['ratio']})"
                 + f"; new-token {b_r['new_token_rate_pct']}% → {c_r['new_token_rate_pct']}%")
    else:
        L.append("   · " + ("有效秩：窗口不可用（没有可用日期）" if zh else "effective rank: unavailable (no usable dates in the window)"))

    br = res["bridges"]
    if br["topics_addressed"]:
        pairs = "、".join(f"{x['a']} ⇄ {x['b']}" for x in br["topics_addressed"]) if zh else \
            "; ".join(f"{x['a']} ⇄ {x['b']}" for x in br["topics_addressed"])
        L.append(("   · 新桥（选题被接上）：" if zh else "   · bridges formed (topic pairs): ") + pairs)
    if br["new_hidden"]:
        pairs = "、".join(f"{x['a']} ⇄ {x['b']} (κ={x.get('kappa')})" for x in br["new_hidden"][:5]) if zh else \
            "; ".join(f"{x['a']} ⇄ {x['b']} (κ={x.get('kappa')})" for x in br["new_hidden"][:5])
        L.append(("   · 新跨目录隐桥：" if zh else "   · new cross-folder hidden bridges: ") + pairs)

    px = res["prescriptions"]
    if px["addressed"]:
        L.append(("   · 已处理的处方：" if zh else "   · prescriptions addressed: ") + ", ".join(px["addressed"]))
    if px["open"]:
        L.append(("   · 仍未处理的处方：" if zh else "   · prescriptions still open: ") + ", ".join(px["open"]))

    L.append("━" * 70)
    return "\n".join(L)
