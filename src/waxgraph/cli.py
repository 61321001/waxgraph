"""Command-line interface for WaxGraph."""
from __future__ import annotations

import argparse
import json
import os
import sys

from . import (__version__, acceptance, cartography, dedupe, embeddings, graph, mcp_server, prescribe, probe,
               questions, scanner, sleep, topology)


def _default_state(vault: str) -> str:
    return os.path.join(os.path.abspath(vault), ".waxgraph")


def cmd_scan(a: argparse.Namespace) -> int:
    docs = scanner.scan_vault(a.vault)
    V, emeta = embeddings.compute_embeddings(docs, backend=a.embedder, model=a.model, base_url=a.base_url, npz_path=a.npz)
    analysis = topology.analyze_vault(docs, V, emeta, knn_k=a.knn_k, sim_threshold=a.sim_threshold)
    out_dir = os.path.abspath(a.out or _default_state(a.vault))
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "analysis.json"), "w", encoding="utf-8") as f:
        json.dump(analysis, f, ensure_ascii=False, indent=2)
    html_p = cartography.write_honeycomb_html(analysis, os.path.join(out_dir, "honeycomb_map.html"))
    diag_p = cartography.write_diagnosis_md(analysis, os.path.join(out_dir, "diagnosis.md"))
    maps = cartography.write_derived_maps(analysis, os.path.join(out_dir, "_maps")) if a.write_maps else []

    it, gm = analysis["information_theory"], analysis["geometry"]
    print(f"WaxGraph v{__version__} scan complete ({analysis['meta']['elapsed_sec']}s, 0 LLM calls)")
    print(f"  Notes: {analysis['meta']['total_docs']} | Chunks: {analysis['meta']['total_chunks']} | Embedder: {emeta['backend']}")
    print(f"  Map Equation L: flat={it['L1_flat_bits']} -> folders={it['L_folder_bits']} (-{it['L_folder_savings_pct']:.1f}%) "
          f"-> Infomap({it['infomap_macro_count']} realms)={it['L_macro_bits']} (-{it['L_macro_savings_pct']:.1f}%)")
    print(f"  Curvature: {gm['negative_bridges']} cross-domain bridges | Hex-SOM {gm['som_grid']} topo_err={gm['som_topographic_error']}")
    print(f"  Outputs:\n    Map:       {html_p}\n    Diagnosis: {diag_p}")
    if maps:
        print(f"    Maps dir:  {os.path.join(out_dir, '_maps')} ({len(maps)} pages)")
    return 0


def cmd_build(a: argparse.Namespace) -> int:
    docs = scanner.scan_vault(a.vault)
    V, emeta = embeddings.compute_embeddings(docs, backend=a.embedder, model=a.model, base_url=a.base_url, npz_path=a.npz)
    analysis = topology.analyze_vault(docs, V, emeta)
    state_dir = os.path.dirname(os.path.abspath(a.db)) if a.db else _default_state(a.vault)
    db_path = a.db or os.path.join(state_dir, "waxgraph.db")
    os.makedirs(state_dir, exist_ok=True)
    cfg_path = sleep.ensure_config(os.path.join(state_dir, "waxgraph.json"))
    found_cats = {x.strip() for x in (a.foundation_categories or "").split(",") if x.strip()}
    st = graph.build_graph_db(docs, analysis, db_path, foundation_categories=found_cats or None)
    cartography.write_honeycomb_html(analysis, os.path.join(state_dir, "honeycomb_map.html"))
    cartography.write_diagnosis_md(analysis, os.path.join(state_dir, "diagnosis.md"))
    print(json.dumps({"db": db_path, "config": cfg_path, "stats": st}, ensure_ascii=False, indent=2))
    return 0


def cmd_analyse(a: argparse.Namespace) -> int:
    docs, V, emeta = probe.load(a.vault, backend=a.embedder, model=a.model, base_url=a.base_url, npz_path=a.npz)
    analysis = topology.analyze_vault(docs, V, emeta)
    rep = probe.report_from(docs, V, emeta, analysis, days=a.days, vault=a.vault)
    pres = prescribe.build_prescriptions(docs, V, emeta, analysis, rep, top=a.top)
    baseline_path = None
    if a.save:
        baseline_path = a.baseline or acceptance.default_baseline_path(a.vault)
        baseline = acceptance.build_baseline(
            docs, V, emeta, analysis, rep, pres, days=a.days, vault=a.vault,
            embedder_args={"backend": a.embedder, "model": a.model, "base_url": a.base_url, "npz_path": a.npz},
        )
        acceptance.save_baseline(baseline_path, baseline)
    if a.json:
        payload = dict(rep)
        payload["prescriptions"] = pres
        if baseline_path:
            payload["baseline_saved"] = os.path.abspath(baseline_path)
        text = json.dumps(payload, ensure_ascii=False, indent=2)
    else:
        text = probe.render(rep, a.lang) + "\n" + prescribe.render_markdown(pres, a.lang) + "\n"
    if a.out:
        out_path = a.out
        if os.path.isdir(out_path) or out_path.endswith(("/", "\\")):
            out_path = os.path.join(out_path, "analyse.json" if a.json else "analyse.md")
        os.makedirs(os.path.dirname(os.path.abspath(out_path)) or ".", exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(text)
        print(f"written: {os.path.abspath(out_path)}")
    else:
        print(text)
    if baseline_path and not a.json:
        print(f"baseline saved: {os.path.abspath(baseline_path)}")
    return 0


def cmd_check(a: argparse.Namespace) -> int:
    path = a.baseline or acceptance.default_baseline_path(a.vault)
    if not os.path.exists(path):
        print(f"baseline not found: {path}\nRun `waxgraph analyse {a.vault} --save` first.", file=sys.stderr)
        return 2
    baseline = acceptance.load_baseline(path)
    emb = baseline.get("embedder_args") or {}
    backend = a.embedder or emb.get("backend") or "tfidf"
    model = a.model if a.model is not None else emb.get("model")
    base_url = a.base_url if a.base_url is not None else emb.get("base_url")
    npz = a.npz if a.npz is not None else emb.get("npz_path")
    docs, V, emeta = probe.load(a.vault, backend=backend, model=model, base_url=base_url, npz_path=npz)
    analysis = topology.analyze_vault(docs, V, emeta)
    rep = probe.report_from(docs, V, emeta, analysis, days=int(baseline.get("days", 30)), vault=a.vault)
    res = acceptance.compare(baseline, docs, analysis, rep, vault=a.vault)
    if a.json:
        text = json.dumps(res, ensure_ascii=False, indent=2)
    else:
        text = acceptance.render(res, a.lang) + "\n"
    if a.out:
        out_path = a.out
        if os.path.isdir(out_path) or out_path.endswith(("/", "\\")):
            out_path = os.path.join(out_path, "check.json" if a.json else "check.md")
        os.makedirs(os.path.dirname(os.path.abspath(out_path)) or ".", exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(text)
        print(f"written: {os.path.abspath(out_path)}")
    else:
        print(text)
    return 0 if res["accepted"] else 2


def cmd_questions(a: argparse.Namespace) -> int:
    docs, V, emeta = probe.load(a.vault, backend=a.embedder, model=a.model, base_url=a.base_url, npz_path=a.npz)
    analysis = topology.analyze_vault(docs, V, emeta)
    rep = probe.report_from(docs, V, emeta, analysis, days=a.days, vault=a.vault)
    pres = prescribe.build_prescriptions(docs, V, emeta, analysis, rep, top=5)
    qs = questions.build_questions(docs, analysis, rep, pres, top=a.top)
    if a.json:
        payload = {
            "vault": rep["vault"], "vault_name": rep["vault_name"], "n_docs": rep["n_docs"],
            "elapsed": rep["elapsed"], "embedder": rep["embedder"], "questions": qs,
        }
        text = json.dumps(payload, ensure_ascii=False, indent=2)
    else:
        text = questions.render_markdown(
            qs, a.lang, vault_name=rep["vault_name"], n_docs=rep["n_docs"], elapsed=rep["elapsed"]
        ) + "\n"
    if a.out:
        out_path = a.out
        if os.path.isdir(out_path) or out_path.endswith(("/", "\\")):
            out_path = os.path.join(out_path, "questions.json" if a.json else "questions.md")
        os.makedirs(os.path.dirname(os.path.abspath(out_path)) or ".", exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(text)
        print(f"written: {os.path.abspath(out_path)}")
    else:
        print(text)
    return 0


def cmd_dedupe(a: argparse.Namespace) -> int:
    docs = scanner.scan_vault(a.vault)
    V, emeta = embeddings.compute_embeddings(
        docs, backend=a.embedder, model=a.model, base_url=a.base_url, npz_path=a.npz
    )
    res = dedupe.find_duplicates(
        docs, V, backend=str(emeta.get("backend", "")),
        percentile=a.percentile, min_sim=a.min_sim, top=a.top,
    )
    print("waxgraph dedupe — read-only. Nothing in your vault was modified.")
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print(dedupe.render_markdown(res))
    if a.out:
        os.makedirs(os.path.dirname(os.path.abspath(a.out)) or ".", exist_ok=True)
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(json.dumps(res, ensure_ascii=False, indent=2) if a.json
                    else dedupe.render_markdown(res))
        print(f"written: {os.path.abspath(a.out)}")
    ok, msg = dedupe.gate(res, a.fail_on_high)
    if not ok:
        print(msg, file=sys.stderr)
        return 2
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="waxgraph", description="Self-organizing knowledge cartography & graph MCP")
    ap.add_argument("--version", action="version", version=f"waxgraph {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_scan = sub.add_parser("scan", help="Zero-LLM mathematical CT scan -> honeycomb_map.html + diagnosis.md + _maps/")
    p_scan.add_argument("vault", help="Path to Markdown / Obsidian vault directory")
    p_scan.add_argument("--out", default=None, help="Output directory (default: <vault>/.waxgraph)")
    p_scan.add_argument("--embedder", default="tfidf", choices=["tfidf", "ollama", "openai", "npz"])
    p_scan.add_argument("--model", default=None)
    p_scan.add_argument("--base-url", default=None)
    p_scan.add_argument("--npz", default=None)
    p_scan.add_argument("--knn-k", type=int, default=8)
    p_scan.add_argument("--sim-threshold", type=float, default=0.55)
    p_scan.add_argument("--write-maps", action="store_true", default=True)
    p_scan.set_defaults(func=cmd_scan)

    p_build = sub.add_parser("build", help="Scan vault and build SQLite waxgraph.db")
    p_build.add_argument("vault")
    p_build.add_argument("--db", default=None)
    p_build.add_argument("--embedder", default="tfidf", choices=["tfidf", "ollama", "openai", "npz"])
    p_build.add_argument("--model", default=None)
    p_build.add_argument("--base-url", default=None)
    p_build.add_argument("--npz", default=None)
    p_build.add_argument("--foundation-categories", default="",
                         help="Comma-separated category values to show in the Bridge Zone "
                              "(default: none, single ranked result list)")
    p_build.set_defaults(func=cmd_build)

    p_an = sub.add_parser("analyse", help="Three-sentence diagnosis + up to 5 prescriptions (0 LLM)")
    p_an.add_argument("vault", help="Path to Markdown / Obsidian vault directory")
    p_an.add_argument("--days", type=int, default=30, help="Recent-learning window in days")
    p_an.add_argument("--top", type=int, default=5, help="Max prescriptions (1-5, default 5)")
    p_an.add_argument("--lang", choices=["en", "zh"], default="zh", help="Output language (default: zh)")
    p_an.add_argument("--json", action="store_true", help="Machine-readable JSON output")
    p_an.add_argument("--out", default=None, help="Write to FILE (or DIRECTORY); stdout otherwise")
    p_an.add_argument("--embedder", default="tfidf", choices=["tfidf", "ollama", "openai", "npz"])
    p_an.add_argument("--model", default=None)
    p_an.add_argument("--base-url", default=None)
    p_an.add_argument("--npz", default=None)
    p_an.add_argument("--save", action="store_true",
                      help="Save a baseline (default .waxgraph/analyse-baseline.json) for later `waxgraph check`")
    p_an.add_argument("--baseline", default=None, help="Baseline file path for --save")
    p_an.set_defaults(func=cmd_analyse)

    p_ck = sub.add_parser("check", help="Compare a vault with a saved baseline; exit 2 when rejected")
    p_ck.add_argument("vault", help="Path to Markdown / Obsidian vault directory")
    p_ck.add_argument("--baseline", default=None,
                      help="Baseline file (default <vault>/.waxgraph/analyse-baseline.json)")
    p_ck.add_argument("--lang", choices=["en", "zh"], default="zh", help="Output language (default: zh)")
    p_ck.add_argument("--json", action="store_true", help="Machine-readable JSON output")
    p_ck.add_argument("--out", default=None, help="Write to FILE (or DIRECTORY); stdout otherwise")
    p_ck.add_argument("--embedder", default=None, choices=["tfidf", "ollama", "openai", "npz"],
                      help="Default: reuse the baseline's embedder")
    p_ck.add_argument("--model", default=None)
    p_ck.add_argument("--base-url", default=None)
    p_ck.add_argument("--npz", default=None)
    p_ck.set_defaults(func=cmd_check)

    p_q = sub.add_parser("questions", help="Expand holes and cross-domain topics into one/two/three question skeletons (0 LLM)")
    p_q.add_argument("vault", help="Path to Markdown / Obsidian vault directory")
    p_q.add_argument("--days", type=int, default=30, help="Recent-learning window in days (for sentence 1)")
    p_q.add_argument("--top", type=int, default=20, help="Max question skeletons (default 20)")
    p_q.add_argument("--lang", choices=["en", "zh"], default="zh", help="Output language (default: zh)")
    p_q.add_argument("--json", action="store_true", help="Machine-readable JSON output")
    p_q.add_argument("--out", default=None, help="Write to FILE (or DIRECTORY); stdout otherwise")
    p_q.add_argument("--embedder", default="tfidf", choices=["tfidf", "ollama", "openai", "npz"])
    p_q.add_argument("--model", default=None)
    p_q.add_argument("--base-url", default=None)
    p_q.add_argument("--npz", default=None)
    p_q.set_defaults(func=cmd_questions)

    p_dd = sub.add_parser("dedupe", help="Find duplicate / merge candidates (read-only)")
    p_dd.add_argument("vault")
    p_dd.add_argument("--embedder", default="tfidf", choices=["tfidf", "ollama", "openai", "npz"])
    p_dd.add_argument("--model", default=None)
    p_dd.add_argument("--base-url", default=None)
    p_dd.add_argument("--npz", default=None)
    p_dd.add_argument("--percentile", type=float, default=99.0,
                      help="Corpus percentile used as a floor (default 99)")
    p_dd.add_argument("--min-sim", type=float, default=None,
                      help="Override the absolute cosine floor")
    p_dd.add_argument("--top", type=int, default=20)
    p_dd.add_argument("--json", action="store_true")
    p_dd.add_argument("--out", default=None)
    p_dd.add_argument("--fail-on-high", type=int, default=-1, metavar="N",
                      help="Exit 2 when more than N high-confidence duplicate pairs exist "
                           "(default -1 = disabled; 0 = fail on any). Use as an ingest gate.")
    p_dd.set_defaults(func=cmd_dedupe)

    p_s = sub.add_parser("search", help="Partitioned PPR graph search")
    p_s.add_argument("query")
    p_s.add_argument("--db", required=True)
    p_s.add_argument("--k", type=int, default=8)
    p_s.add_argument("--hops", type=int, default=2)
    p_s.set_defaults(func=lambda a: (print(graph.search_md(a.db, a.query, k=a.k, hops=a.hops)), 0)[1])

    p_n = sub.add_parser("neighbors", help="Inspect node 5D pheromones and neighbors")
    p_n.add_argument("target")
    p_n.add_argument("--db", required=True)
    p_n.add_argument("--depth", type=int, default=1)
    p_n.set_defaults(func=lambda a: (print(graph.neighbors_md(a.db, a.target, depth=a.depth)), 0)[1])

    p_fb = sub.add_parser("feedback", help="Validation-gated Hebbian edge feedback (one vote per actor per edge)")
    p_fb.add_argument("--db", required=True)
    p_fb.add_argument("--verdict", required=True, choices=["accepted", "rejected"])
    p_fb.add_argument("--edge-id", type=int, default=None)
    p_fb.add_argument("--src", default=None)
    p_fb.add_argument("--dst", default=None)
    p_fb.add_argument("--note", default="")
    p_fb.add_argument("--actor", default="", help="Who is voting (one accepted vote per actor per edge)")
    p_fb.add_argument("--evidence", default="", help="Why: quote, path or reason")
    p_fb.add_argument("--idem-key", default=None, help="Optional idempotency key; repeated retries are ignored")
    p_fb.set_defaults(func=lambda a: (print(json.dumps(sleep.record_feedback(
        a.db, a.verdict, a.edge_id, a.src, a.dst, a.note,
        actor=a.actor, evidence=a.evidence, idem_key=a.idem_key), ensure_ascii=False, indent=2)), 0)[1])

    p_sl = sub.add_parser("sleep", help="Run NREM consolidation (and optional trustee pre-review)")
    p_sl.add_argument("--db", required=True)
    p_sl.add_argument("--vault", default=None)
    p_sl.add_argument("--config", default=None)
    p_sl.add_argument("--dry-run", action="store_true")
    p_sl.add_argument("--trustee", action="store_true")
    def _do_sleep(a: argparse.Namespace) -> int:
        res = {"nrem": sleep.nrem(a.db, vault_dir=a.vault, cfg_path=a.config, dry_run=a.dry_run)}
        if a.trustee and a.vault:
            res["trustee"] = sleep.trustee_review(a.db, a.vault, dry_run=a.dry_run)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0
    p_sl.set_defaults(func=_do_sleep)

    p_st = sub.add_parser("status", help="Show hive pulse status")
    p_st.add_argument("--db", required=True)
    p_st.add_argument("--config", default=None)
    p_st.set_defaults(func=lambda a: (print(sleep.status_md(a.db, cfg_path=a.config)), 0)[1])

    p_sv = sub.add_parser("serve", help="Run pure-stdlib MCP server over stdio")
    p_sv.add_argument("--db", required=True)
    p_sv.add_argument("--vault", default=None)
    p_sv.add_argument("--config", default=None)
    p_sv.add_argument("--allow-write", action="store_true",
                      help="Expose write tools wax_feedback/wax_sleep (default: read-only search/neighbors/status)")
    p_sv.set_defaults(func=lambda a: (mcp_server.serve_stdio(
        a.db, vault_dir=a.vault, cfg_path=a.config, read_only=not a.allow_write), 0)[1])

    args = ap.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
