#!/usr/bin/env python3
"""Dependency red line: production code under src/waxgraph may only import
stdlib + numpy + waxgraph.* (AST-based; no third-party web/LLM SDKs)."""
from __future__ import annotations

import ast
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src", "waxgraph")
ALLOWED = set(getattr(sys, "stdlib_module_names", set())) | {"numpy", "waxgraph"}


def main() -> int:
    bad: list[tuple[str, int, str]] = []
    for dirpath, dirnames, filenames in os.walk(SRC):
        dirnames[:] = [d for d in dirnames if d != "__pycache__"]
        for fn in filenames:
            if not fn.endswith(".py"):
                continue
            path = os.path.join(dirpath, fn)
            with open(path, encoding="utf-8") as f:
                tree = ast.parse(f.read(), filename=path)
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for a in node.names:
                        top = a.name.split(".")[0]
                        if top not in ALLOWED:
                            bad.append((os.path.relpath(path, ROOT), node.lineno, a.name))
                elif isinstance(node, ast.ImportFrom):
                    if node.level:
                        continue
                    top = (node.module or "").split(".")[0]
                    if top and top not in ALLOWED:
                        bad.append((os.path.relpath(path, ROOT), node.lineno, node.module or ""))
    for path, line, name in bad:
        print(f"  FORBIDDEN IMPORT {path}:{line} -> {name}")
    if bad:
        print(f"FAILED: {len(bad)} disallowed import(s); allowed = stdlib + numpy + waxgraph.*")
        return 1
    print("OK: src/waxgraph imports are stdlib + numpy + waxgraph.* only")
    return 0


if __name__ == "__main__":
    sys.exit(main())
