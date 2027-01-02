"""Cartography outputs for WaxGraph:
  1. Single-file offline interactive Hexagonal Honeycomb Map (`honeycomb_map.html`)
  2. Information-theoretic & graph-theoretic diagnosis report (`diagnosis.md`)
  3. Obsidian-compatible human-readable derived map layer (`_maps/_Index.md`, `_Health.md`, `realms/*.md`)
"""
from __future__ import annotations

import json
import os
import posixpath
import re
from collections import Counter, defaultdict
from typing import Any


def _safe_inline_json(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")


def render_honeycomb_html(analysis: dict[str, Any]) -> str:
    """Render the single-file map HTML from an analysis payload (no filesystem write)."""
    tpl_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "templates", "honeycomb_map.html")
    with open(tpl_path, encoding="utf-8") as f:
        tpl = f.read()
    # Strip raw edge pair array from HTML payload to keep single-file HTML fast & compact
    slim = {k: v for k, v in analysis.items() if k != "explicit_edge_pairs"}
    return tpl.replace("__ANALYSIS__", _safe_inline_json(slim))


def write_honeycomb_html(analysis: dict[str, Any], out_path: str) -> str:
    html = render_honeycomb_html(analysis)
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(html)
    return out_path


def write_diagnosis_md(analysis: dict[str, Any], out_path: str) -> str:
    m = analysis["meta"]
    it = analysis["information_theory"]
    gm = analysis["geometry"]
    gr = analysis["graph"]
    L = [
        "# WaxGraph Knowledge Topology & Entropy Diagnosis",
        "",
        f"> Generated: {m['generated_at']} | Notes: **{m['total_docs']}** ({m['total_chunks']} chunks) | "
        f"Embedder: `{m['embedder'].get('backend')}` (dim={m['embedder'].get('dim')}) | Elapsed: {m['elapsed_sec']}s | LLM calls: **0**",
        "",
        "## 1. Executive Summary",
        "",
        f"- **Folder Tree vs. Information Flow**: Your current **{it['folder_count']}** folders compress random-walk navigation "
        f"codelength by **{it['L_folder_savings_pct']:.1f}%** ({it['L1_flat_bits']} → {it['L_folder_bits']} bits/step). "
        f"Self-organized Infomap realms (**{it['infomap_macro_count']}** realms) compress it further to **{it['L_macro_savings_pct']:.1f}%** "
        f"({it['L_macro_bits']} bits/step; 2D Structural Entropy $H^2$: {it['H2_folder_bits']} → {it['H2_macro_bits']} bits).",
        f"- **Graph Connectivity**: {gr['explicit_edges']} explicit links ({gr['resolution_rate'] * 100:.1f}% resolved) + "
        f"{gr['semantic_edges']} semantic kNN edges → **{gr['hybrid_edges']}** hybrid edges ({gr['overlap_both']} confirmed by both).",
        f"- **Curvature & Honeycomb Map**: {gm['negative_bridges']} negative-curvature cross-domain bridges ($\\kappa < -0.10$), "
        f"{gm['positive_redundant']} positive-curvature redundant edges ($\\kappa > 0.35$); Hex-SOM `{gm['som_grid']}` "
        f"({gm['som_active_cells']} active cells, topographic error **{gm['som_topographic_error']}**).",
        "",
        "## 2. Information-Theoretic Compression",
        "",
        "| Partition | Groups | Codelength L (bits/step) | Savings vs Flat | Structural Entropy H² |",
        "|---|---:|---:|---:|---:|",
        f"| Flat (no structure) | 1 | {it['L1_flat_bits']} | — | {it['H1_bits']} (H¹) |",
        f"| Existing Folder Tree | {it['folder_count']} | {it['L_folder_bits']} | {it['L_folder_savings_pct']:.1f}% | {it['H2_folder_bits']} |",
        f"| Infomap Fine Communities | {it['infomap_fine_count']} | {it['L_fine_bits']} | {it['L_fine_savings_pct']:.1f}% | {it['H2_fine_bits']} |",
        f"| **Infomap Macro Realms** | **{it['infomap_macro_count']}** | **{it['L_macro_bits']}** | **{it['L_macro_savings_pct']:.1f}%** | **{it['H2_macro_bits']}** |",
        "",
        "## 3. Camazine Three-Ring Baseline",
        "",
        "| Ring | Count | Role |",
        "|---|---:|---|",
        f"| Brood (Inner) | {m['rings'].get('brood', 0)} | Active notes (frontmatter `ring: brood`) |",
        f"| Pollen (Middle) | {m['rings'].get('pollen', 0)} | Cross-domain hubs and structural-hole brokers |",
        f"| Honey (Outer) | {m['rings'].get('honey', 0)} | Stable reference corpus |",
        f"| Distill Queue | {m['rings'].get('honey_distill', 0)} | Periodic logs (frontmatter `ring: honey_distill`) |",
        "",
    ]

    if analysis["stream_diagnosis"]:
        L += [
            "## 4. Stream Boilerplate & Effective Rank Diagnosis",
            "",
            "| Folder | Docs | Boilerplate Lines | Vec Mean Sim (Raw / Centered) | Lexical EffRank | Content Redundancy | New-Token Rate |",
            "|---|---:|---:|---|---:|---:|---:|",
        ]
        for s in analysis["stream_diagnosis"]:
            L.append(
                f"| `{s['folder']}` | {s['doc_count']} | {s['boilerplate_line_ratio']*100:.0f}% | "
                f"{s['vector_mean_sim']:.3f} / {s['vector_centered_sim']:.3f} | "
                f"{s['lexical_effective_rank']:.1f}/{s['doc_count']} | {s['content_redundancy']*100:.0f}% | "
                f"{s['marginal_new_token_rate']*100:.0f}% |"
            )
        L.append("")

    if analysis["hidden_bridges"]:
        L += [
            "## 5. Top Hidden Cross-Folder Bridges (Semantic Near, Unlinked)",
            "",
            "| Note A | Note B | Sim | Curvature κ |",
            "|---|---|---:|---:|",
        ]
        for b in analysis["hidden_bridges"][:12]:
            L.append(f"| {b['u_title']} (`{b['u_folder']}`) | {b['v_title']} (`{b['v_folder']}`) | {b['sim']} | {b['kappa']} |")
        L.append("")

    if analysis["brokers"]:
        L += [
            "## 6. Burt Structural Hole Brokers",
            "",
            "| Hub Note | Folder | Effective Size | Constraint | Explicit Degree |",
            "|---|---|---:|---:|---:|",
        ]
        for b in analysis["brokers"][:10]:
            L.append(f"| {b['title']} | `{b['folder']}` | {b['eff_size']} | {b['constraint']} | {b['exp_deg']} |")
        L.append("")

    if analysis["dangling_holes"]:
        L += [
            "## 7. Dangling Concepts (Knowledge Holes)",
            "",
            "| Missing Concept | Incoming Citations |",
            "|---|---:|",
        ]
        for x in analysis["dangling_holes"][:15]:
            L.append(f"| **{x['concept']}** | {x['refs']} |")
        L.append("")

    if analysis["misplaced"]:
        L += [
            "## 8. Folder vs. Information-Flow Mismatches",
            "",
            "| Note | Current Folder | Flow Community | Purity |",
            "|---|---|---|---:|",
        ]
        for x in analysis["misplaced"][:12]:
            L.append(f"| {x['title']} | `{x['current_folder']}` | `{x['flow_folder']}` | {x['purity']} |")
        L.append("")

    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    return out_path


def write_derived_maps(analysis: dict[str, Any], maps_dir: str) -> list[str]:
    """Compile human/Obsidian-readable navigation pages under `maps_dir` (outside raw notes)."""
    os.makedirs(os.path.join(maps_dir, "realms"), exist_ok=True)
    nodes = analysis["nodes"]
    by_realm: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for n in nodes:
        by_realm[n["macro_comm"]].append(n)

    realms = sorted(analysis["macro_realms"], key=lambda m: -m["size"])
    used: set[str] = set()
    slugs: dict[int, str] = {}
    for m in realms:
        s = re.sub(r'[\\/:*?"<>|\r\n\t]+', "-", m["label"]).strip(" .") or f"realm-{m['macro_id']}"
        if s in used:
            s = f"{s}-{m['macro_id']}"
        used.add(s)
        slugs[m["macro_id"]] = s

    written: list[str] = []
    # Index MOC
    idx_lines = [
        "# Knowledge Map Index (WaxGraph MOC)",
        "",
        f"> Snapshot: {analysis['meta']['generated_at']} | {analysis['meta']['total_docs']} notes | "
        f"{len(realms)} self-organized Infomap realms",
        "",
        "This derived navigation layer never mutates your original Markdown notes.",
        "",
        "| Realm | Notes | Sub-Communities | Hub Note |",
        "|---|---:|---:|---|",
    ]
    for m in realms:
        idx_lines.append(f"| [{m['label']}](<realms/{slugs[m['macro_id']]}.md>) | {m['size']} | {m['sub_comms']} | {m['hub_title']} |")
    idx_lines += ["", "- [Health & Gaps Report](<_Health.md>)", ""]
    p_idx = os.path.join(maps_dir, "_Index.md")
    with open(p_idx, "w", encoding="utf-8") as f:
        f.write("\n".join(idx_lines))
    written.append(p_idx)

    # Health page
    p_hlth = os.path.join(maps_dir, "_Health.md")
    write_diagnosis_md(analysis, p_hlth)
    written.append(p_hlth)

    # Per-realm pages
    for m in realms:
        mid = m["macro_id"]
        members = sorted(by_realm[mid], key=lambda x: -x["pagerank"])
        rl = [
            f"# Realm: {m['label']}",
            "",
            f"> Infomap Realm #{mid} | {m['size']} notes | Hub: {m['hub_title']} | [Back to Index](<../_Index.md>)",
            "",
            "## Member Notes",
            "",
        ]
        for n in members:
            rl.append(f"- **{n['title']}** (`{n['path']}`) — ring: `{n['ring']}`, κ={n['curvature']}")
        rl.append("")
        fp = os.path.join(maps_dir, "realms", f"{slugs[mid]}.md")
        with open(fp, "w", encoding="utf-8") as f:
            f.write("\n".join(rl))
        written.append(fp)
    return written
