"""Command-line interface for WaxGraph."""
from __future__ import annotations

import argparse
import json
import os
import sys
import threading

from . import (__version__, acceptance, cartography, core, dedupe, embeddings, graph, mcp_server, prescribe,
               probe, questions, scanner, sleep, topology, web)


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
    with open(os.path.join(state_dir, "analysis.json"), "w", encoding="utf-8") as f:
        json.dump(analysis, f, ensure_ascii=False)
    cfg_path = sleep.ensure_config(os.path.join(state_dir, "waxgraph.json"))
    found_cats = {x.strip() for x in (a.foundation_categories or "").split(",") if x.strip()}
    st = graph.build_graph_db(docs, analysis, db_path, foundation_categories=found_cats or None)
    cartography.write_honeycomb_html(analysis, os.path.join(state_dir, "honeycomb_map.html"))
    cartography.write_diagnosis_md(analysis, os.path.join(state_dir, "diagnosis.md"))
    print(json.dumps({"db": db_path, "config": cfg_path, "stats": st}, ensure_ascii=False, indent=2))
    return 0


def _detect_embedder(a: argparse.Namespace) -> str:
    if getattr(a, "embedder", None):
        return a.embedder
    if os.environ.get("OLLAMA_HOST") or os.environ.get("OLLAMA_MODEL"):
        return "ollama"
    if os.environ.get("OPENAI_API_KEY"):
        return "openai"
    return "tfidf"


def _mcp_snippets(db_path: str, vault: str, cfg_path: str, allow_write: bool) -> str:
    args = ["serve", "--db", db_path, "--vault", vault, "--config", cfg_path]
    if allow_write:
        args.append("--allow-write")
    json_cfg = {
        "mcpServers": {
            "waxgraph": {"command": "waxgraph", "args": args},
        }
    }
    return (
        "Claude Desktop / Claude Code / Cursor (JSON) 与 DeepSeek Harness (cordis.patch.yml 中的 args):\n"
        + json.dumps(json_cfg, ensure_ascii=False, indent=2)
        + "\n其他支持 YAML 的 MCP 客户端（通用）:\n"
        + "mcp_servers:\n  waxgraph:\n    command: waxgraph\n    args: ["
        + ", ".join(json.dumps(x, ensure_ascii=False) for x in args) + "]"
        + "\nHermes / OpenClaw（任一 MCP stdio 客户端，直接使用同一命令）:\n  "
        + "waxgraph " + " ".join(args)
    )


def cmd_init(a: argparse.Namespace) -> int:
    """One-command entry: scan → build (or reuse) → workbench URL + MCP snippets."""
    vault_arg = a.vault_opt or a.vault
    if not vault_arg:
        print("用法：waxgraph init --vault <Markdown 文件夹> [--allow-write] [--port 8765]", file=sys.stderr)
        return 2
    vault = os.path.abspath(vault_arg)
    if not os.path.isdir(vault):
        print(f"Vault 不存在：{vault}", file=sys.stderr)
        return 2
    state_dir = os.path.dirname(os.path.abspath(a.db)) if a.db else _default_state(vault)
    db_path = os.path.abspath(a.db) if a.db else os.path.join(state_dir, "waxgraph.db")
    state_dir = os.path.dirname(db_path)
    cfg_path = a.config or os.path.join(state_dir, "waxgraph.json")
    os.makedirs(state_dir, exist_ok=True)
    cfg_path = sleep.ensure_config(cfg_path)

    interactive = (not a.non_interactive) and sys.stdin.isatty()
    # Human actor allow-list — needed for web "human votes".  Interactive init asks once.
    actor = (a.human_actor or "").strip()
    if interactive and not actor:
        default_actor = os.environ.get("USERNAME") or os.environ.get("USER") or "owner"
        try:
            ans = input(f"你的审阅名字（写入 human_actors，回车用 {default_actor}）：").strip()
        except (EOFError, KeyboardInterrupt):
            ans = ""
        actor = ans or default_actor
    if actor:
        with open(cfg_path, encoding="utf-8") as f:
            raw = json.load(f)
        humans = raw.get("human_actors") or []
        if not isinstance(humans, list):
            humans = []
        if actor not in humans:
            humans.append(actor)
        raw["human_actors"] = humans
        with open(cfg_path, "w", encoding="utf-8") as f:
            json.dump(raw, f, ensure_ascii=False, indent=2)

    allow_write = bool(a.allow_write)
    if interactive and not allow_write:
        try:
            ans = input("是否启用本地工作台审核写入（仅 127.0.0.1 + token；输入 y 启用）？[y/N] ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            ans = ""
        allow_write = ans in ("y", "yes")

    embedder = _detect_embedder(a)
    need_build = bool(a.rebuild) or not (os.path.exists(db_path) and os.path.getsize(db_path) > 0)
    if need_build:
        docs = scanner.scan_vault(vault)
        V, emeta = embeddings.compute_embeddings(docs, backend=embedder, model=a.model,
                                                 base_url=a.base_url, npz_path=a.npz)
        analysis = topology.analyze_vault(docs, V, emeta)
        found_cats = {x.strip() for x in (a.foundation_categories or "").split(",") if x.strip()}
        graph.build_graph_db(docs, analysis, db_path, foundation_categories=found_cats or None)
        with open(os.path.join(state_dir, "analysis.json"), "w", encoding="utf-8") as f:
            json.dump(analysis, f, ensure_ascii=False)
        cartography.write_honeycomb_html(analysis, os.path.join(state_dir, "honeycomb_map.html"))
        cartography.write_diagnosis_md(analysis, os.path.join(state_dir, "diagnosis.md"))
        embedder_label = str(emeta.get("backend", embedder))
    else:
        embedder_label = embedder
        if (not os.path.exists(os.path.join(state_dir, "honeycomb_map.html"))
                or not os.path.exists(os.path.join(state_dir, "analysis.json"))):
            docs = scanner.scan_vault(vault)
            V, emeta = embeddings.compute_embeddings(docs, backend=embedder, model=a.model,
                                                     base_url=a.base_url, npz_path=a.npz)
            analysis = topology.analyze_vault(docs, V, emeta)
            with open(os.path.join(state_dir, "analysis.json"), "w", encoding="utf-8") as f:
                json.dump(analysis, f, ensure_ascii=False)
            cartography.write_honeycomb_html(analysis, os.path.join(state_dir, "honeycomb_map.html"))
            cartography.write_diagnosis_md(analysis, os.path.join(state_dir, "diagnosis.md"))
            embedder_label = str(emeta.get("backend", embedder))

    st = graph.stats(db_path)
    cfg = sleep.load_config(cfg_path)
    token = cfg.get("web_token_hex") or ""
    url = web.workbench_url(a.port, token)
    print(f"WaxGraph {__version__} 已就绪 · {st['nodes']} 节点 / {st['edges']} 关联 / "
          f"{st['by_status'].get('hypothesis', 0)} 条待审 hypothesis")
    if need_build:
        print(f"  Vault: {vault}\n  DB:    {db_path}\n  Config:{cfg_path}")
        print(f"  Embedder: {embedder_label}", end="")
        if embedder_label.startswith("tfidf"):
            print("（离线基线；中文语义/潜在关联质量有限，可用 --embedder ollama|openai 提升）")
        else:
            print("")
    else:
        try:
            conn = graph.connect(db_path, readonly=True)
            try:
                human_votes = conn.execute(
                    "SELECT COUNT(*) FROM feedback_events WHERE via='web'"
                ).fetchone()[0]
            finally:
                conn.close()
        except Exception:
            human_votes = 0
        print(f"  已存在图谱，跳过重新 build（保留 {human_votes} 条人工票 + 反馈/信息素状态；"
              f"需要重建加 --rebuild）：{db_path}")
    print(f"  本地工作台：{url}")
    print(f"  模式：{'可审核（--allow-write）' if allow_write else '只读'}；仅监听 127.0.0.1，不收集遥测。")
    if a.human_actor or interactive:
        print(f"  审阅身份（human_actors）：{cfg.get('human_actors', [])}")
    if not allow_write:
        print("  提示：要审核/反馈，可加 --allow-write 启动（或交互式 init 时输入 y）。")
    print("\nMCP 配置（stdio，默认只读；写工具需加 --allow-write 并取得真人确认）：")
    print(_mcp_snippets(db_path, vault, cfg_path, False))
    if a.non_interactive:
        return 0
    print("\n按 Ctrl+C 停止工作台。")
    try:
        server = web.create_server(db_path, vault_dir=vault, cfg_path=cfg_path,
                                   port=a.port, allow_write=allow_write)
    except OSError as e:
        print(f"无法监听 127.0.0.1:{a.port}：{e}\n请用 --port 换一个端口。", file=sys.stderr)
        return 2
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.shutdown()
        server.server_close()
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
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except Exception:
            pass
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
    p_s.add_argument("--vault", default=None, help="Vault path (optional: attach source snippets)")
    p_s.set_defaults(func=lambda a: (print(core.search_text(a.db, a.query, k=a.k, hops=a.hops,
                                                             vault_dir=a.vault)), 0)[1])

    p_n = sub.add_parser("neighbors", help="Inspect node 5D pheromones and neighbors")
    p_n.add_argument("target")
    p_n.add_argument("--db", required=True)
    p_n.add_argument("--depth", type=int, default=1)
    p_n.set_defaults(func=lambda a: (print(core.op_neighbors(a.db, a.target, depth=a.depth)), 0)[1])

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
    p_fb.add_argument("--via", default="mcp", choices=["mcp", "web"],
                      help="mcp = agent signal (default); web = human vote (actor must be in human_actors)")
    p_fb.add_argument("--config", default=None, help="Path to waxgraph.json (needed for --via web)")
    def _do_feedback(a: argparse.Namespace) -> int:
        res = core.op_feedback(a.db, verdict=a.verdict, edge_id=a.edge_id, src=a.src, dst=a.dst,
                               note=a.note, cfg_path=a.config, actor=a.actor, evidence=a.evidence,
                               idem_key=a.idem_key, via=a.via)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0
    p_fb.set_defaults(func=_do_feedback)

    p_sl = sub.add_parser("sleep", help="Run NREM consolidation (and optional trustee pre-review)")
    p_sl.add_argument("--db", required=True)
    p_sl.add_argument("--vault", default=None)
    p_sl.add_argument("--config", default=None)
    p_sl.add_argument("--dry-run", action="store_true")
    p_sl.add_argument("--trustee", action="store_true")
    def _do_sleep(a: argparse.Namespace) -> int:
        nrem_res = sleep.nrem(a.db, vault_dir=a.vault, cfg_path=a.config, dry_run=a.dry_run)
        res = {"nrem": nrem_res}
        if a.trustee and a.vault:
            res["trustee"] = sleep.trustee_review(a.db, a.vault, dry_run=a.dry_run)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if nrem_res.get("status") == "ok" else 1
    p_sl.set_defaults(func=_do_sleep)

    p_st = sub.add_parser("status", help="Show hive pulse status")
    p_st.add_argument("--db", required=True)
    p_st.add_argument("--config", default=None)
    p_st.set_defaults(func=lambda a: (print(core.op_status(a.db, cfg_path=a.config)), 0)[1])

    p_sv = sub.add_parser("serve", help="Run pure-stdlib MCP server over stdio")
    p_sv.add_argument("--db", required=True)
    p_sv.add_argument("--vault", default=None)
    p_sv.add_argument("--config", default=None)
    p_sv.add_argument("--ui", action="store_true", help="Also serve the local workbench in this process (HTTP on 127.0.0.1)")
    p_sv.add_argument("--port", type=int, default=8765, help="Workbench HTTP port when --ui is used")
    p_sv.add_argument("--allow-write", action="store_true",
                      help="Expose write tools wax_feedback/wax_sleep (default: read-only search/neighbors/status)")
    def _do_serve(a: argparse.Namespace) -> int:
        if not a.ui:
            mcp_server.serve_stdio(a.db, vault_dir=a.vault, cfg_path=a.config, read_only=not a.allow_write)
            return 0
        server = web.create_server(a.db, vault_dir=a.vault, cfg_path=a.config, port=a.port,
                                   allow_write=a.allow_write)
        url = web.workbench_url(server.server_address[1], server.ctx.token)
        print(f"WaxGraph workbench: {url}", file=sys.stderr)
        print("MCP stdio + local workbench running in one process (Ctrl+C to stop).", file=sys.stderr)
        t = threading.Thread(target=server.serve_forever, name="waxgraph-workbench", daemon=True)
        t.start()
        try:
            mcp_server.serve_stdio(a.db, vault_dir=a.vault, cfg_path=a.config, read_only=not a.allow_write)
        except KeyboardInterrupt:
            pass
        finally:
            server.shutdown()
            server.server_close()
        return 0
    p_sv.set_defaults(func=_do_serve)

    p_init = sub.add_parser("init", help="One command: scan/build + local workbench URL + MCP config")
    p_init.add_argument("vault", nargs="?", default=None, help="Markdown / Obsidian vault directory")
    p_init.add_argument("--vault", dest="vault_opt", default=None, help="Same as positional vault")
    p_init.add_argument("--db", default=None)
    p_init.add_argument("--config", default=None)
    p_init.add_argument("--port", type=int, default=8765)
    p_init.add_argument("--embedder", default=None, choices=["tfidf", "ollama", "openai", "npz"])
    p_init.add_argument("--model", default=None)
    p_init.add_argument("--base-url", default=None)
    p_init.add_argument("--npz", default=None)
    p_init.add_argument("--foundation-categories", default="")
    p_init.add_argument("--human-actor", default=None, help="Name added to human_actors in waxgraph.json")
    p_init.add_argument("--allow-write", action="store_true",
                        help="Allow human review votes in the local workbench (default: read-only)")
    p_init.add_argument("--rebuild", action="store_true",
                        help="Rebuild the graph even if a DB exists (WARNING: this resets feedback/pheromone state)")
    p_init.add_argument("--non-interactive", action="store_true",
                        help="Set up and print the workbench URL/config, then exit (CI smoke)")
    p_init.set_defaults(func=cmd_init)

    args = ap.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
