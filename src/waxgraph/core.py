"""Shared operation layer for WaxGraph surfaces (CLI, MCP stdio, local workbench).

Every surface calls the same functions below.  The MCP JSON-RPC handler lives
here too; ``mcp_server`` re-exports it for backwards compatibility.
"""
from __future__ import annotations

import json
from typing import Any

from . import __version__, distill as distill_mod, graph, llm, sleep, synthesis

TOOLS = [
    {
        "name": "wax_search",
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": False, "openWorldHint": True},
        "description": "Knowledge graph search (FTS5 BM25 + Name RRF seeds -> Personalized PageRank). Returns a single ranked list, or — when the graph was built with foundation categories — a Main Zone plus up to 3 Foundation notes in the Bridge Zone. The text footer carries this retrieval's retrieval_id and — when present — a list of unverified hypothesis links touching the results, each with its edge_id and status=hypothesis. Hypothesis links are NOT used for ranking.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Natural language query"},
                "k": {"type": "integer", "default": 8, "description": "Max main-zone results"},
                "hops": {"type": "integer", "default": 2, "description": "Graph expansion hops"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "wax_neighbors",
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
        "description": "Inspect a note or entity's 5D stigmergic pheromone state (ring/energy/info_gain/tension/curvature) and incident graph edges.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "target": {"type": "string", "description": "Relative note path, node ID, or entity name"},
                "depth": {"type": "integer", "default": 1},
                "min_weight": {"type": "number", "default": 0.1},
                "include_hypothesis": {"type": "boolean", "default": True},
            },
            "required": ["target"],
        },
    },
    {
        "name": "wax_status",
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
        "description": "Read-only hive health pulse: graph scale, Camazine three-ring distribution, hottest nodes, pending hypothesis bridges, and last NREM sleep timestamp.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "wax_feedback",
        "annotations": {"readOnlyHint": False, "destructiveHint": True, "idempotentHint": True, "openWorldHint": False},
        "description": "Write tool (needs `serve --allow-write` and prior human confirmation). Validation-gated Hebbian feedback on a graph edge. Important: votes over MCP are AGENT signals only — accepted adds a small weight (+0.05) and a rejected link is downweighted without expiring or retracting it; agent votes never increment the verified count and can never promote a hypothesis to verified. Only a human review in the local workbench (the human_actors allow-list) can promote or retract an edge. One accepted vote per actor per edge; supply actor, evidence and an optional idempotency key.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "verdict": {"type": "string", "enum": ["accepted", "rejected"]},
                "edge_id": {"type": "integer"},
                "src": {"type": "string"},
                "dst": {"type": "string"},
                "note": {"type": "string", "default": ""},
                "actor": {"type": "string", "default": "", "description": "Caller-supplied identity label; over MCP every vote is treated as an agent signal regardless of the name"},
                "evidence": {"type": "string", "default": "", "description": "Why this verdict is justified (quote/path/reason)"},
                "idem_key": {"type": "string", "description": "Optional idempotency key; a repeated request with the same key is ignored"},
            },
            "required": ["verdict"],
        },
    },
    {
        "name": "wax_sleep",
        "annotations": {"readOnlyHint": False, "destructiveHint": True, "idempotentHint": False, "openWorldHint": False},
        "description": "Write tool (needs `serve --allow-write` and prior human confirmation). Run one NREM metabolic consolidation cycle (rolling backup, energy decay, three-ring hysteresis migration, hypothesis expiry, optional incremental ingest). Supports dry_run=true (the default).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "dry_run": {"type": "boolean", "default": True},
            },
        },
    },
]

WRITE_TOOL_NAMES = {"wax_feedback", "wax_sleep"}


def op_search(db_path: str, query: str, k: int = 8, hops: int = 2, log: bool = True,
              vault_dir: str | None = None) -> dict[str, Any]:
    return graph.search_graph(db_path, query, k=k, hops=hops, log=log, vault_dir=vault_dir)


def op_search_with_synthesis(db_path: str, query: str, k: int = 8, hops: int = 2, log: bool = True,
                             vault_dir: str | None = None, cfg_path: str | None = None) -> dict[str, Any]:
    """Web search: M0 structured results plus optional BYOK synthesis (citation-validated)."""
    res = op_search(db_path, query, k=k, hops=hops, log=log, vault_dir=vault_dir)
    cfg = sleep.load_config(cfg_path)
    res["synthesis"] = None
    res["synthesis_error"] = None
    if llm.llm_configured(cfg) and res.get("found") and res.get("results"):
        try:
            res["synthesis"] = synthesis.synthesize(cfg, query, res["results"])
        except Exception as e:
            res["synthesis"] = None
            res["synthesis_error"] = str(e)[:300]
    return res


def search_text(db_path: str, query: str, k: int = 8, hops: int = 2, log: bool = True,
                vault_dir: str | None = None) -> str:
    return graph.format_search_md(op_search(db_path, query, k=k, hops=hops, log=log, vault_dir=vault_dir))


def op_neighbors(db_path: str, target: str, depth: int = 1, min_weight: float = 0.1,
                 include_hypothesis: bool = True) -> str:
    return graph.neighbors_md(db_path, target, depth=depth, min_weight=min_weight,
                              include_hypothesis=include_hypothesis)


def op_status(db_path: str, cfg_path: str | None = None) -> str:
    return sleep.status_md(db_path, cfg_path=cfg_path)


def op_feedback(db_path: str, verdict: str = "accepted", edge_id: int | None = None,
                src: str | None = None, dst: str | None = None, note: str = "",
                cfg_path: str | None = None, actor: str = "", evidence: str = "",
                idem_key: str | None = None, via: str = "mcp") -> dict[str, Any]:
    return sleep.record_feedback(db_path, verdict=verdict, edge_id=edge_id, src=src, dst=dst,
                                 note=note, cfg_path=cfg_path, actor=actor, evidence=evidence,
                                 idem_key=idem_key, via=via)


def op_sleep(db_path: str, vault_dir: str | None = None, cfg_path: str | None = None,
             dry_run: bool = True) -> dict[str, Any]:
    return sleep.nrem(db_path, vault_dir=vault_dir, cfg_path=cfg_path, dry_run=dry_run)


def mark_distill_reviewed(db_path: str, card_id: str, actor: str = "",
                          cfg_path: str | None = None, via: str = "mcp") -> dict[str, Any]:
    return sleep.mark_distill_reviewed(db_path, card_id, actor=actor, cfg_path=cfg_path, via=via)


def distill_cards(db_path: str, week: str | None = None, limit: int = 50) -> dict[str, Any]:
    """Workbench weekly cards view (nodes+edges; no separate card table)."""
    conn = graph.connect(db_path, readonly=True)
    try:
        id_rows = conn.execute(
            "SELECT id FROM nodes WHERE kind='doc' AND ring='honey_distill' AND id LIKE 'distill:%'"
        ).fetchall()
        weeks = sorted({r[0].split(":")[1] for r in id_rows if len(r[0].split(":")) >= 3}, reverse=True)
        target = week or distill_mod.iso_week()
        if not week and target not in weeks and weeks:
            target = weeks[0]
        rows = conn.execute(
            "SELECT id, label, category, updated_at FROM nodes WHERE kind='doc' AND ring='honey_distill' "
            "AND id LIKE ? ORDER BY id LIMIT ?", (f"distill:{target}:%", int(limit)),
        ).fetchall()
        cards = []
        for r in rows:
            edges = conn.execute(
                "SELECT e.dst, e.fact_text, n.label, n.doc_path FROM edges e LEFT JOIN nodes n ON n.id=e.dst "
                "WHERE e.src=? AND e.source_kind='distill' ORDER BY e.id", (r["id"],),
            ).fetchall()
            reviewed = conn.execute(
                "SELECT id FROM retrieval_log WHERE tool='distill_review' AND feedback='reviewed' "
                "AND query=? ORDER BY id LIMIT 1", (r["id"],),
            ).fetchone()
            cards.append({
                "card_id": r["id"], "title": r["label"], "category": r["category"],
                "week": target, "updated_at": r["updated_at"],
                "reviewed": reviewed is not None,
                "reviewed_retrieval_id": int(reviewed[0]) if reviewed is not None else None,
                "sources": [{"node_id": e["dst"], "title": e["label"] or e["dst"],
                             "path": e["doc_path"] or "", "fact_text": e["fact_text"] or ""}
                            for e in edges],
            })
        return {"week": target, "cards": cards, "weeks": weeks}
    finally:
        conn.close()


def review_queue(db_path: str, limit: int = 200) -> list[dict[str, Any]]:
    """Pending hypothesis edges joined with node labels/paths, for the human review queue."""
    conn = graph.connect(db_path, readonly=True)
    try:
        rows = conn.execute(
            "SELECT e.id, e.src, e.dst, e.rel, e.fact_text, e.weight, e.source_kind, e.status, "
            "       e.recorded_at, e.provenance_path, COALESCE(e.verified_count,0) AS verified_count, "
            "       COALESCE(e.activation_count,0) AS activation_count, "
            "       n1.label AS src_label, n1.doc_path AS src_path, "
            "       n2.label AS dst_label, n2.doc_path AS dst_path "
            "FROM edges e LEFT JOIN nodes n1 ON n1.id=e.src LEFT JOIN nodes n2 ON n2.id=e.dst "
            "WHERE e.status='hypothesis' ORDER BY e.weight DESC, e.id ASC LIMIT ?",
            (int(limit),),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def state(db_path: str, cfg_path: str | None = None) -> dict[str, Any]:
    """Structured hive state for the workbench header (stats + pending + last NREM)."""
    st = graph.stats(db_path)
    cfg = sleep.load_config(cfg_path)
    conn = graph.connect(db_path, readonly=True)
    try:
        row = conn.execute("SELECT value FROM meta WHERE key='last_nrem_at'").fetchone()
        last_nrem = row[0] if row else None
        pending = conn.execute("SELECT COUNT(*) FROM edges WHERE status='hypothesis'").fetchone()[0]
    finally:
        conn.close()
    return {
        "stats": st,
        "pending_hypotheses": int(pending),
        "last_nrem_at": last_nrem,
        "metabolism_enabled": bool(cfg.get("enabled", True)),
        "weekly": sleep.weekly_numbers(db_path),
        "distill_week": distill_mod.iso_week(),
    }


def handle_request(req: dict[str, Any], db_path: str, vault_dir: str | None = None,
                   cfg_path: str | None = None, read_only: bool = True) -> dict[str, Any] | None:
    """MCP JSON-RPC 2.0 handler (pure dict -> dict), shared by the stdio server."""
    method = req.get("method", "")
    rid = req.get("id")
    params = req.get("params") or {}

    if method == "notifications/initialized":
        return None
    if method == "initialize":
        return {
            "jsonrpc": "2.0", "id": rid,
            "result": {
                "protocolVersion": params.get("protocolVersion", "2024-11-05"),
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "waxgraph", "version": __version__},
            },
        }
    if method == "ping":
        return {"jsonrpc": "2.0", "id": rid, "result": {}}
    if method == "tools/list":
        tools = [t for t in TOOLS if not (read_only and t["name"] in WRITE_TOOL_NAMES)]
        return {"jsonrpc": "2.0", "id": rid, "result": {"tools": tools}}
    if method == "tools/call":
        name = params.get("name", "")
        args = params.get("arguments") or {}
        if read_only and name in WRITE_TOOL_NAMES:
            return {
                "jsonrpc": "2.0", "id": rid,
                "result": {"content": [{"type": "text", "text": (
                    f"Write tool '{name}' is disabled (read-only server). Start with `waxgraph serve --allow-write` "
                    "and get explicit human confirmation before recording or applying changes."
                )}], "isError": True},
            }
        try:
            if name == "wax_search":
                text = search_text(db_path, args["query"], k=int(args.get("k", 8)),
                                   hops=int(args.get("hops", 2)), vault_dir=vault_dir)
            elif name == "wax_neighbors":
                text = op_neighbors(db_path, args["target"], depth=int(args.get("depth", 1)),
                                    min_weight=float(args.get("min_weight", 0.1)),
                                    include_hypothesis=bool(args.get("include_hypothesis", True)))
            elif name == "wax_status":
                text = op_status(db_path, cfg_path=cfg_path)
            elif name == "wax_feedback":
                res = op_feedback(db_path, verdict=args["verdict"], edge_id=args.get("edge_id"),
                                  src=args.get("src"), dst=args.get("dst"), note=args.get("note", ""),
                                  cfg_path=cfg_path, actor=args.get("actor", ""),
                                  evidence=args.get("evidence", ""), idem_key=args.get("idem_key"),
                                  via="mcp")
                text = json.dumps(res, ensure_ascii=False, indent=2)
            elif name == "wax_sleep":
                res = sleep.nrem(db_path, vault_dir=vault_dir, cfg_path=cfg_path,
                                 dry_run=bool(args.get("dry_run", True)))
                text = json.dumps(res, ensure_ascii=False, indent=2)
            else:
                return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": f"Unknown tool: {name}"}}
            return {"jsonrpc": "2.0", "id": rid, "result": {"content": [{"type": "text", "text": text}], "isError": False}}
        except Exception as e:
            return {"jsonrpc": "2.0", "id": rid, "result": {"content": [{"type": "text", "text": f"Error: {e}"}], "isError": True}}
    return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": f"Unknown method: {method}"}}
