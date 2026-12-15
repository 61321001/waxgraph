<div align="center">

# 🐝 WaxGraph

**Self-organizing knowledge cartography & bi-temporal graph MCP for Markdown / Obsidian.**  
*Math first. Zero source mutation. Sleep-consolidated.*

[![License: MIT](https://img.shields.io/badge/License-MIT-amber.svg)](https://github.com/61321001/waxgraph/blob/main/LICENSE)
[![CI](https://github.com/61321001/waxgraph/actions/workflows/ci.yml/badge.svg)](https://github.com/61321001/waxgraph/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/waxgraph.svg)](https://pypi.org/project/waxgraph/)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://github.com/61321001/waxgraph/blob/main/pyproject.toml)
[![Dependencies: NumPy only](https://img.shields.io/badge/Deps-NumPy%20only-green.svg)](https://github.com/61321001/waxgraph/blob/main/pyproject.toml)
[![MCP Ready](https://img.shields.io/badge/MCP-stdio%20built--in-purple.svg)](https://github.com/61321001/waxgraph/blob/main/docs/mcp-integration.md)

**English** · [简体中文](https://github.com/61321001/waxgraph/blob/main/README.zh-CN.md)

[Architecture](https://github.com/61321001/waxgraph/blob/main/docs/architecture.md) · [MCP Setup](https://github.com/61321001/waxgraph/blob/main/docs/mcp-integration.md) · [Theory (long-form)](https://github.com/61321001/waxgraph/blob/main/docs/theory.md) · [Contributing](https://github.com/61321001/waxgraph/blob/main/CONTRIBUTING.md) · [Changelog](https://github.com/61321001/waxgraph/blob/main/CHANGELOG.md)

</div>

---

![WaxGraph Hexagonal Honeycomb Map on the 72-note Demo Vault](https://github.com/61321001/waxgraph/raw/main/assets/demo_honeycomb_map.png)

## Why WaxGraph?

Most AI knowledge tools fall into two traps:
1. **LLM-Wiki rewriters** burn tokens rewriting your Markdown on every ingest, silently drift over months, and risk corrupting notes you actually care about.
2. **Heavy GraphRAG stacks** require Neo4j/Docker and thousands of LLM extraction calls, yet still drown active project notes in reference noise, return superseded outdated claims, and suffer from **edge bloat** over time.

**WaxGraph takes inspiration from how honeybees build combs** — no global blueprint, no central architect: bees read local geometric cues in shared **wax** (*stigmergy*), minimize wax per unit storage (*Minimum Description Length*), self-segregate into concentric **brood / pollen / honey** zones (*Camazine 1991*), and prune weak traces over time.

| Dimension | Typical LLM Wiki | Heavy GraphRAG | **WaxGraph** |
|---|---|---|---|
| **Original Markdown files** | Rewritten by LLM | Static | **Strictly read-only** (all state in rebuildable `.waxgraph/`) |
| **First map & health scan** | Needs API keys | Needs API keys + DB | **0 LLM calls, <1s** (pure NumPy TF-IDF-SVD default) |
| **Human panorama** | Folder tree / hairball | None | **Offline Hexagonal Honeycomb Map HTML + `_maps/` MOC** |
| **Outdated / corrected facts** | Often outrank newer ones | Overwritten or mixed | **Bi-temporal `superseded_by` chains + tombstones** |
| **Retrieval separation** | Flat ranking | Mixed communities | **Partitioned PPR**: Main Zone (active) + max 3 Theory Bridges |
| **Long-term entropy control** | Ungardened drift | Edge bloat | **NREM Sleep + Validation-Gated Hebbian decay + rejection memory** |
| **Dependencies** | Frameworks + LLM | Neo4j / Docker / LLM | **Only `numpy`** (graph, sleep & MCP server are pure Python stdlib) |

---

## Install

```bash
pip install waxgraph
```

Requires Python 3.10+ and NumPy; nothing else. Tested on 3.10 through 3.13.

Want it off your shell path? `pipx install waxgraph` works too. Working on the code itself:

```bash
git clone https://github.com/61321001/waxgraph.git
cd waxgraph && pip install -e .
```

## 60-Second Quickstart

```bash
# 1. Zero-LLM mathematical CT scan on the included 72-note Demo Vault (<1 second)
waxgraph scan examples/demo-vault --out .demo-out
# -> Open .demo-out/honeycomb_map.html in your browser!
# -> Inspect .demo-out/diagnosis.md and .demo-out/_maps/_Index.md

# 2. Build the single-file bi-temporal SQLite graph (still zero API keys)
waxgraph build examples/demo-vault --db .demo-out/waxgraph.db

# 3. Query with partitioned PPR & bi-temporal supersession filtering
waxgraph timeline "索引策略" --db .demo-out/waxgraph.db
waxgraph search "索引策略 剥离模板" --db .demo-out/waxgraph.db

# 4. Run a dry-run NREM sleep consolidation & view the hive pulse
waxgraph sleep --db .demo-out/waxgraph.db --vault examples/demo-vault --dry-run
waxgraph status --db .demo-out/waxgraph.db
```

Want neural embeddings instead of the zero-dependency `tfidf` default? Plug in local Ollama, any OpenAI-compatible endpoint, or precomputed `.npz` vectors:

```bash
waxgraph scan ./my-vault --embedder ollama --model nomic-embed-text
waxgraph scan ./my-vault --embedder openai --model text-embedding-3-small
waxgraph scan ./my-vault --embedder npz --npz ./vectors.npz
```

---

## Live Benchmark on `examples/demo-vault` (72 Notes, 0 LLM Calls)

Every number below is reproduced directly from `waxgraph scan` + `waxgraph build` on the included public demo vault:

- **Scan time**: `0.41s` (`tfidf-svd`, 72 notes / 166 chunks, **0 API calls**)
- **Map Equation (Infomap)**: Flat `6.0966` → Folder tree (8 folders) `5.6083 (-8.0%)` → **Self-organized Infomap (7 realms) `5.2994 (-13.1%)`**; 2D Structural Entropy $H^2$: `4.4588 → 4.2697` bits
- **Hexagonal SOM**: `5×7` lattice, **topographic error = `0.000`**
- **Boilerplate vs. Content Audit**: Detects `29%` recurring template lines in `journal/` while proving content Effective Rank is `7.9 / 8` (distinct weekly content, not duplicate)
- **Auto-discovered Hidden Cross-Domain Bridges** (stored as `hypothesis`, never silently trusted):
  - `睡眠与记忆巩固` (`biology`) ⇄ `间隔重复与记忆巩固` (`cognition`), $\kappa = -0.110$
  - `亲缘选择与利他行为` (`biology`) ⇄ `演化博弈论` (`economics`), $\kappa = -0.039$
- **Bi-Temporal Supersession Chains (6 wired automatically from YAML frontmatter)**:
  - `waxgraph timeline "索引策略"` returns `#254 [SUPERSEDED → #256]` alongside `#256 [VERIFIED]`
  - `waxgraph search "索引策略 剥离模板"` surfaces only the active policy in `Main Zone` and automatically recalls `地图方程`, `有效秩`, and `信息熵` in `Bridge Zone` (`17 ms`)

---

## Connect to Claude Code, Cursor, Windsurf, or DeepSeek Harness (MCP)

WaxGraph includes a **pure-stdlib MCP server** (`stdio` JSON-RPC 2.0) exposing 7 tools: `wax_search`, `wax_timeline`, `wax_facts`, `wax_neighbors`, `wax_status`, `wax_feedback`, and `wax_sleep`.

```json
{
  "mcpServers": {
    "waxgraph": {
      "command": "waxgraph",
      "args": [
        "serve",
        "--db", "/path/to/your/vault/.waxgraph/waxgraph.db",
        "--vault", "/path/to/your/vault"
      ]
    }
  }
}
```

See [the MCP integration guide](https://github.com/61321001/waxgraph/blob/main/docs/mcp-integration.md) for full client configs and bi-temporal YAML frontmatter syntax.

---

## Scientific Foundations

WaxGraph integrates ten research traditions into a minimal, readable Python codebase (see [the architecture notes](https://github.com/61321001/waxgraph/blob/main/docs/architecture.md)):

- **Map Equation (Infomap)** & **2D Structural Entropy ($H^2$)** — optimal hierarchical navigation compression
- **Ollivier-Ricci Curvature ($\kappa$)** via log-domain Sinkhorn OT — separates redundant clusters from cross-domain bridges
- **Burt's Structural Holes** & **Roy–Vetterli Effective Rank** — detects cross-disciplinary hubs and stream boilerplate
- **Hexagonal Kohonen SOM + U-Matrix** — topology-preserving 2D honeycomb knowledge map
- **Stigmergy & Camazine Three-Ring Self-Organization** — local 5D pheromone metabolism (`ring`, `energy`, `info_gain`, `tension`, `curvature`)
- **HippoRAG 2 Partitioned PPR** & **Graphiti Bi-Temporal Graphs** — associative retrieval without old-fact contamination
- **Computational Sleep (NREM)**, **Validation-Gated Hebbian Learning**, **Tombstone Retraction**, and **Optimistic CAS Locking**

---

## Community

| | |
|---|---|
| **Contributing** | [CONTRIBUTING.md](https://github.com/61321001/waxgraph/blob/main/CONTRIBUTING.md) — ground rules, how to add an embedding backend, how to report issues |
| **Code of Conduct** | [CODE_OF_CONDUCT.md](https://github.com/61321001/waxgraph/blob/main/CODE_OF_CONDUCT.md) — Contributor Covenant 2.1, with extra rules about never posting someone else's vault |
| **Security** | [SECURITY.md](https://github.com/61321001/waxgraph/blob/main/SECURITY.md) — private reporting, threat model, and what is explicitly out of scope |
| **Changelog** | [CHANGELOG.md](https://github.com/61321001/waxgraph/blob/main/CHANGELOG.md) — Keep a Changelog format |
| **Questions** | [GitHub Discussions](https://github.com/61321001/waxgraph/discussions) |

Security reports go through [private advisories](https://github.com/61321001/waxgraph/security/advisories/new), never a public issue.

---

## License

MIT © 2026 WaxGraph contributors. See [LICENSE](https://github.com/61321001/waxgraph/blob/main/LICENSE).
