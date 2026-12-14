#!/usr/bin/env python3
"""Generate ``README.pypi.md`` from ``README.md``.

PyPI renders the ``long_description`` in an isolated context: relative image
paths and relative document links do not resolve, so the hero screenshot and
the docs navigation would be dead on the project page.

Rather than keep two hand-maintained READMEs (which drift), we keep
``README.md`` idiomatic for GitHub and generate the PyPI copy deterministically
by rewriting every relative markdown destination to an absolute GitHub URL.

Usage:
    python tools/make_pypi_readme.py           # write README.pypi.md
    python tools/make_pypi_readme.py --check   # exit 1 if the copy is stale
"""
from __future__ import annotations

import os
import re
import sys

REPO = "https://github.com/61321001/waxgraph"
BRANCH = "main"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "README.md")
DST = os.path.join(ROOT, "README.pypi.md")

# Images first, then bare destinations. Two passes are required because the
# badges are nested: ``[![alt](img)](relative.md)``. A single "match a whole
# [text](dest) pair" regex swallows the inner image and leaves the outer
# relative link untouched, because ``[^\]]*`` cannot span the inner ``]``.
# Rewriting only the destination makes bracket nesting irrelevant.
IMG_RE = re.compile(r'!\[([^\]]*)\]\(\s*([^)\s]+)((?:\s+"[^"]*")?)\s*\)')
DST_RE = re.compile(r'\]\(\s*([^)\s]+)((?:\s+"[^"]*")?)\s*\)')
SKIP_PREFIXES = ("http://", "https://", "#", "mailto:", "/")


def _absolutize(target: str, is_image: bool) -> str:
    if target.startswith(SKIP_PREFIXES):
        return target
    if is_image:
        return f"{REPO}/raw/{BRANCH}/{target}"
    return f"{REPO}/blob/{BRANCH}/{target}"


def transform(text: str) -> str:
    out: list[str] = []
    fence: str | None = None
    for line in text.splitlines(keepends=True):
        stripped = line.lstrip()
        if fence is None:
            for marker in ("```", "~~~"):
                if stripped.startswith(marker):
                    fence = marker
                    break
            else:
                # Only rewrite outside fenced code blocks, so shell snippets
                # containing brackets are left untouched.
                line = IMG_RE.sub(
                    lambda m: f"![{m.group(1)}]({_absolutize(m.group(2), True)}{m.group(3)})",
                    line,
                )
                line = DST_RE.sub(
                    lambda m: f"]({_absolutize(m.group(1), False)}{m.group(2)})",
                    line,
                )
        else:
            if stripped.startswith(fence):
                fence = None
        out.append(line)
    return "".join(out)


def main(argv: list[str]) -> int:
    with open(SRC, encoding="utf-8") as f:
        source = f.read()
    rendered = transform(source)
    check = "--check" in argv[1:]

    if check:
        if not os.path.exists(DST):
            print(f"FAIL: {os.path.basename(DST)} is missing; run tools/make_pypi_readme.py")
            return 1
        with open(DST, encoding="utf-8") as f:
            current = f.read()
        if current != rendered:
            print(f"FAIL: {os.path.basename(DST)} is stale; run tools/make_pypi_readme.py")
            return 1
        print(f"OK: {os.path.basename(DST)} is up to date with README.md")
        return 0

    previous = ""
    if os.path.exists(DST):
        with open(DST, encoding="utf-8") as f:
            previous = f.read()
    with open(DST, "w", encoding="utf-8", newline="\n") as f:
        f.write(rendered)
    state = "unchanged" if previous == rendered else "updated"
    print(f"wrote {os.path.basename(DST)} ({len(rendered)} bytes, {state})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
