<div align="center">

# 🐝 WaxGraph

**Self-organizing knowledge cartography & graph MCP for Markdown / Obsidian.**  
*Math first. Zero source mutation. Sleep-consolidated.*

[![License: MIT](https://img.shields.io/badge/License-MIT-amber.svg)](https://github.com/61321001/waxgraph/blob/main/LICENSE)
[![CI](https://github.com/61321001/waxgraph/actions/workflows/ci.yml/badge.svg)](https://github.com/61321001/waxgraph/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/waxgraph.svg)](https://pypi.org/project/waxgraph/)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://github.com/61321001/waxgraph/blob/main/pyproject.toml)
[![Dependencies: NumPy only](https://img.shields.io/badge/Deps-NumPy%20only-green.svg)](https://github.com/61321001/waxgraph/blob/main/pyproject.toml)
[![MCP Ready](https://img.shields.io/badge/MCP-stdio%20built--in-purple.svg)](https://github.com/61321001/waxgraph/blob/main/docs/mcp-integration.md)

**English** · [简体中文](https://github.com/61321001/waxgraph/blob/main/README.zh-CN.md)

> **0.2.0 beta.** `waxgraph check` reports a **structural signal**, not proof that a note is useful. In the pre-registered paired audit, the hardened gate accepted 0 of 10 fake edits and 10 of 10 substantive notes on the demo vault (see [`benchmarks/check_audit.py`](https://github.com/61321001/waxgraph/blob/main/benchmarks/check_audit.py)). A public ground-truth benchmark, seed-variance runs and a real-writer pilot are still pending; older numbers from a private corpus are marked as not reproducible in the theory docs.

[Architecture](https://github.com/61321001/waxgraph/blob/main/docs/architecture.md) · [MCP Setup](https://github.com/61321001/waxgraph/blob/main/docs/mcp-integration.md) · [Theory (long-form)](https://github.com/61321001/waxgraph/blob/main/docs/theory.md) · [Contributing](https://github.com/61321001/waxgraph/blob/main/CONTRIBUTING.md) · [Changelog](https://github.com/61321001/waxgraph/blob/main/CHANGELOG.md)

</div>

---

![WaxGraph Hexagonal Honeycomb Map on the 72-note Demo Vault](https://github.com/61321001/waxgraph/raw/main/assets/demo_honeycomb_map.png)

## Why WaxGraph?

Most AI knowledge tools fall into two traps:
1. **LLM-Wiki rewriters** burn tokens rewriting your Markdown on every ingest, silently drift over months, and risk corrupting notes you actually care about.
2. **Heavy GraphRAG stacks** require Neo4j/Docker and thousands of LLM extraction calls, yet still drown active project notes in reference noise and suffer from **edge bloat** over time.

**WaxGraph takes inspiration from how honeybees build combs** — no global blueprint, no central architect: bees read local geometric cues in shared **wax** (*stigmergy*), minimize wax per unit storage (*Minimum Description Length*), self-segregate into concentric **brood / pollen / honey** zones (*Camazine 1991*), and prune weak traces over time.

**Works on any folder of Markdown notes.** No frontmatter, tags, categories, or folder conventions are required — frontmatter (`title`, `aliases`, `ring`, …) and Obsidian wikilinks are optional extras. Structure comes from the text, links, and embeddings themselves.

| Dimension | Typical LLM Wiki | Heavy GraphRAG | **WaxGraph** |
|---|---|---|---|
| **Original Markdown files** | Rewritten by LLM | Static | **Strictly read-only** (all state in rebuildable `.waxgraph/`) |
| **First map & health scan** | Needs API keys | Needs API keys + DB | **0 LLM calls, <1s** (pure NumPy TF-IDF-SVD default) |
| **Human panorama** | Folder tree / hairball | None | **Offline Hexagonal Honeycomb Map HTML (zoom & pan) + `_maps/` MOC** |
| **Retrieval separation** | Flat ranking | Mixed communities | **Partitioned PPR** (opt-in): one ranked list by default; `--foundation-categories` splits off max 3 Foundation Bridges |
| **What to do next** | Generic tips | No guidance | **`waxgraph analyse`**: three-sentence checkup + up to 5 evidence-backed prescriptions (`--lang en/zh`) |
| **Did it help?** | No idea | No idea | **`waxgraph check`**: compares with a saved baseline and reports a structural signal (only substantive notes count; not proof of usefulness) |
| **What to write** | Generic prompts | None | **`waxgraph questions`**: dangling holes and cross-domain topics expanded into one/two/three question skeletons (0 LLM) |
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

# 2. Build the single-file SQLite graph (still zero API keys)
waxgraph build examples/demo-vault --db .demo-out/waxgraph.db --foundation-categories reference

# 3. Three-sentence checkup + up to 5 evidence-backed prescriptions (0 LLM)
waxgraph analyse examples/demo-vault --save   # --save records a baseline

# 4. After writing a note: structural check (exit 0 = structural signal accepted, 2 = not accepted; not proof of usefulness)
waxgraph check examples/demo-vault

# 5. Turn a hole or a cross-domain topic into a one/two/three question skeleton
waxgraph questions examples/demo-vault --out .demo-out/questions.md

# 6. Query with partitioned Personalized PageRank
waxgraph search "索引策略 剥离模板" --db .demo-out/waxgraph.db

# 7. Run a dry-run NREM sleep consolidation & view the hive pulse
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

Every number below is reproduced directly from `waxgraph scan` + `waxgraph build --foundation-categories reference` on the included public demo vault:

- **Scan time**: `0.42s` (`tfidf-svd`, 72 notes / 166 chunks, **0 API calls**)
- **Map Equation (Infomap)**: Flat `6.0984` → Folder tree (8 folders) `5.6068 (-8.1%)` → **Self-organized Infomap (7 realms) `5.2975 (-13.1%)`**; 2D Structural Entropy $H^2$: `4.4588 → 4.2690` bits
- **Hexagonal SOM**: `5×7` lattice, **topographic error = `0.000`**
- **Boilerplate vs. Content Audit**: Detects `29%` recurring template lines in `journal/` while proving content Effective Rank is `7.9 / 8` (distinct weekly content, not duplicate)
- **Auto-discovered Hidden Cross-Domain Bridges** (stored as `hypothesis`, never silently trusted):
  - `睡眠与记忆巩固` (`biology`) ⇄ `间隔重复与记忆巩固` (`cognition`), $\kappa = -0.108$
  - `亲缘选择与利他行为` (`biology`) ⇄ `演化博弈论` (`economics`), $\kappa = -0.039$
- **Partitioned retrieval** (with `--foundation-categories reference` at build time):
  - `waxgraph search "索引策略 剥离模板"` returns active project notes in `Main Zone` and recalls at most 3 theory skeletons in `Bridge Zone`

---

## Connect to Claude Code, Cursor, Windsurf, or DeepSeek Harness (MCP)

WaxGraph includes a **pure-stdlib MCP server** (`stdio` JSON-RPC 2.0) exposing 5 tools. **`serve` is read-only by default**: it exposes only `wax_search`, `wax_neighbors` and `wax_status`. Add `--allow-write` to expose `wax_feedback` and `wax_sleep`; ask a human to confirm before calling them. `wax_feedback` counts one accepted vote per actor per edge — supply `actor`, `evidence` and an optional `idem_key` — and a rejected verified edge is retracted.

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

See [the MCP integration guide](https://github.com/61321001/waxgraph/blob/main/docs/mcp-integration.md) for full client configs.

---

## Scientific Foundations

WaxGraph integrates ten research traditions into a minimal, readable Python codebase (see [the architecture notes](https://github.com/61321001/waxgraph/blob/main/docs/architecture.md)):

- **Map Equation (Infomap)** & **2D Structural Entropy ($H^2$)** — optimal hierarchical navigation compression
- **Ollivier-Ricci Curvature ($\kappa$)** via log-domain Sinkhorn OT — separates redundant clusters from cross-domain bridges
- **Burt's Structural Holes** & **Roy–Vetterli Effective Rank** — detects cross-disciplinary hubs and stream boilerplate
- **Hexagonal Kohonen SOM + U-Matrix** — topology-preserving 2D honeycomb knowledge map
- **Stigmergy & Camazine Three-Ring Self-Organization** — local 5D pheromone metabolism (`ring`, `energy`, `info_gain`, `tension`, `curvature`)
- **HippoRAG 2 Partitioned PPR** — associative retrieval that can keep foundation hubs out of the main ranking
- **Computational Sleep (NREM)**, **Validation-Gated Hebbian Learning**, and **Optimistic CAS Locking**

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
