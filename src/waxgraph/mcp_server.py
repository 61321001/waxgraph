"""Pure-stdlib MCP Server (JSON-RPC 2.0 over stdio) for WaxGraph.

Zero external dependencies — drop directly into Claude Code, Cursor, Windsurf, DeepSeek Harness, or Codex.
Strictly writes protocol messages to stdout and diagnostics to stderr.
"""
from __future__ import annotations

import json
import sys
from typing import Any

from . import __version__, facts, graph, scanner, sleep

TOOLS = [
    {
        "name": "wax_search",
        "description": "Bi-temporal knowledge graph search (FTS5 BM25 + Name RRF seeds -> Partitioned Personalized PageRank). Main zone returns active/project notes & current facts; Bridge zone returns up to 3 foundation theory skeletons without crowding out main results.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Natural language query"},
                "k": {"type": "integer", "default": 8, "description": "Max main-zone results"},
                "hops": {"type": "integer", "default": 2, "description": "Graph expansion hops"},
                "as_of": {"type": "string", "description": "Optional YYYY-MM-DD historical replay date"},
                "include_superseded": {"type": "boolean", "default": False},
            },
            "required": ["query"],
        },
    },
    {
        "name": "wax_timeline",
        "description": "Chronological bi-temporal fact timeline for a topic, explicitly marking ACTIVE, SUPERSEDED (with replacement edge ID), and RETRACTED facts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "topic": {"type": "string", "description": "Topic, policy, entity, or keyword"},
                "include_superseded": {"type": "boolean", "default": True},
                "limit": {"type": "integer", "default": 20},
            },
            "required": ["topic"],
        },
    },
    {
        "name": "wax_neighbors",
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
        "name": "wax_facts",
        "description": "Query the vault's fact layer (frontmatter `facts:`): active facts with provenance, historical as-of replay, supersession state, and integrity issues. Requires the server to be started with --vault.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "topic": {"type": "string", "description": "Only facts about this topic"},
                "as_of": {"type": "string", "description": "Optional YYYY-MM-DD historical replay date"},
                "include_history": {"type": "boolean", "default": False, "description": "Include superseded / retracted facts"},
                "include_hypothesis": {"type": "boolean", "default": False},
                "issues_only": {"type": "boolean", "default": False, "description": "Only show integrity issues and conflicts"},
            },
        },
    },
    {
        "name": "wax_status",
        "description": "Read-only hive health pulse: graph scale, Camazine three-ring distribution, hottest nodes, pending hypothesis bridges, and last NREM sleep timestamp.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "wax_feedback",
        "description": "Validation-gated Hebbian feedback on a graph edge: 'accepted' reinforces endpoints and promotes hypothesis -> verified at threshold; 'rejected' expires a hypothesis edge and remembers it so it never resurfaces.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "verdict": {"type": "string", "enum": ["accepted", "rejected"]},
                "edge_id": {"type": "integer"},
                "src": {"type": "string"},
                "dst": {"type": "string"},
                "note": {"type": "string", "default": ""},
            },
            "required": ["verdict"],
        },
    },
    {
        "name": "wax_sleep",
        "description": "Run one NREM metabolic consolidation cycle (rolling backup, energy decay, three-ring hysteresis migration, hypothesis expiry, optional incremental ingest). Supports dry_run=true.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "dry_run": {"type": "boolean", "default": True},
            },
        },
    },
]


def handle_request(req: dict[str, Any], db_path: str, vault_dir: str | None = None, cfg_path: str | None = None) -> dict[str, Any] | None:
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
        return {"jsonrpc": "2.0", "id": rid, "result": {"tools": TOOLS}}
    if method == "tools/call":
        name = params.get("name", "")
        args = params.get("arguments") or {}
        try:
            if name == "wax_search":
                text = graph.search_md(db_path, args["query"], k=int(args.get("k", 8)), hops=int(args.get("hops", 2)),
                                       as_of=args.get("as_of"), include_superseded=bool(args.get("include_superseded", False)))
            elif name == "wax_timeline":
                text = graph.timeline_md(db_path, args["topic"], include_superseded=bool(args.get("include_superseded", True)),
                                         limit=int(args.get("limit", 20)))
            elif name == "wax_neighbors":
                text = graph.neighbors_md(db_path, args["target"], depth=int(args.get("depth", 1)),
                                          min_weight=float(args.get("min_weight", 0.1)),
                                          include_hypothesis=bool(args.get("include_hypothesis", True)))
            elif name == "wax_facts":
                if not vault_dir:
                    raise ValueError("wax_facts requires the server to be started with --vault")
                layer = facts.collect(scanner.scan_vault(vault_dir))
                text = facts.render_markdown(
                    layer, vault=vault_dir, as_of=args.get("as_of"), topic=args.get("topic"),
                    include_all=bool(args.get("include_history", False)),
                    include_hypothesis=bool(args.get("include_hypothesis", False)),
                    issues_only=bool(args.get("issues_only", False)),
                )
            elif name == "wax_status":
                text = sleep.status_md(db_path, cfg_path=cfg_path)
            elif name == "wax_feedback":
                res = sleep.record_feedback(db_path, verdict=args["verdict"], edge_id=args.get("edge_id"),
                                            src=args.get("src"), dst=args.get("dst"), note=args.get("note", ""), cfg_path=cfg_path)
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


def serve_stdio(db_path: str, vault_dir: str | None = None, cfg_path: str | None = None) -> None:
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
        resp = handle_request(req, db_path=db_path, vault_dir=vault_dir, cfg_path=cfg_path)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()
