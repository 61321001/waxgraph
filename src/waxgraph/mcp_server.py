"""Pure-stdlib MCP Server (JSON-RPC 2.0 over stdio) for WaxGraph.

Zero external dependencies — drop directly into Claude Code, Cursor, Windsurf, DeepSeek Harness, or Codex.
Strictly writes protocol messages to stdout and diagnostics to stderr.

The request handler, tool schemas and shared operations now live in
``waxgraph.core`` (CLI / MCP / workbench all call the same functions).  This
module keeps the historical import surface (``TOOLS``, ``WRITE_TOOL_NAMES``,
``handle_request``) and the stdio loop.
"""
from __future__ import annotations

import json
import sys

from . import core

TOOLS = core.TOOLS
WRITE_TOOL_NAMES = core.WRITE_TOOL_NAMES
handle_request = core.handle_request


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
