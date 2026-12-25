"""Pure-stdlib MCP Server (JSON-RPC 2.0 over stdio) for WaxGraph.

Zero external dependencies — drop directly into Claude Code, Cursor, Windsurf, DeepSeek Harness, or Codex.
Strictly writes protocol messages to stdout and diagnostics to stderr.
"""
from __future__ import annotations

import json
import sys
from typing import Any

from . import __version__, graph, sleep

TOOLS = [
    {
        "name": "wax_search",
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": False, "openWorldHint": True},
        "description": "Knowledge graph search (FTS5 BM25 + Name RRF seeds -> Personalized PageRank). Returns a single ranked list, or — when the graph was built with foundation categories — a Main Zone plus up to 3 Foundation notes in the Bridge Zone.",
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
        "description": "Write tool (needs `serve --allow-write` and prior human confirmation). Validation-gated Hebbian feedback on a graph edge: one 'accepted' vote per actor per edge; a hypothesis is promoted to verified/endorsed only after distinct actors meet the threshold. 'rejected' expires, retracts or downweights. Supply actor, evidence and an optional idempotency key.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "verdict": {"type": "string", "enum": ["accepted", "rejected"]},
                "edge_id": {"type": "integer"},
                "src": {"type": "string"},
                "dst": {"type": "string"},
                "note": {"type": "string", "default": ""},
                "actor": {"type": "string", "default": "", "description": "Caller-supplied identity label; one vote per actor per edge (not authenticated)"},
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


def handle_request(req: dict[str, Any], db_path: str, vault_dir: str | None = None, cfg_path: str | None = None,
                   read_only: bool = True) -> dict[str, Any] | None:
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
                text = graph.search_md(db_path, args["query"], k=int(args.get("k", 8)), hops=int(args.get("hops", 2)))
            elif name == "wax_neighbors":
                text = graph.neighbors_md(db_path, args["target"], depth=int(args.get("depth", 1)),
                                          min_weight=float(args.get("min_weight", 0.1)),
                                          include_hypothesis=bool(args.get("include_hypothesis", True)))
            elif name == "wax_status":
                text = sleep.status_md(db_path, cfg_path=cfg_path)
            elif name == "wax_feedback":
                res = sleep.record_feedback(db_path, verdict=args["verdict"], edge_id=args.get("edge_id"),
                                            src=args.get("src"), dst=args.get("dst"), note=args.get("note", ""),
                                            cfg_path=cfg_path, actor=args.get("actor", ""),
                                            evidence=args.get("evidence", ""), idem_key=args.get("idem_key"))
                text = json.dumps(res, ensure_ascii=False, indent=2)
            elif name == "wax_sleep":
                res = sleep.nrem(db_path, vault_dir=vault_dir, cfg_path=cfg_path, dry_run=bool(args.get("dry_run", True)))
                text = json.dumps(res, ensure_ascii=False, indent=2)
            else:
                return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": f"Unknown tool: {name}"}}
            return {"jsonrpc": "2.0", "id": rid, "result": {"content": [{"type": "text", "text": text}], "isError": False}}
        except Exception as e:
            return {"jsonrpc": "2.0", "id": rid, "result": {"content": [{"type": "text", "text": f"Error: {e}"}], "isError": True}}
    return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": f"Unknown method: {method}"}}


def serve_stdio(db_path: str, vault_dir: str | None = None, cfg_path: str | None = None,
                read_only: bool = True) -> None:
    """Line-delimited JSON-RPC 2.0 MCP stdio loop."""
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError as e:
            sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": str(e)}}) + "\n")
            sys.stdout.flush()
            continue
        resp = handle_request(req, db_path=db_path, vault_dir=vault_dir, cfg_path=cfg_path, read_only=read_only)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()
