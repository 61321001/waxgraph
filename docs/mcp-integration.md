**English** · [简体中文](mcp-integration.zh-CN.md)

# MCP Integration Guide

WaxGraph ships with a **pure-stdlib MCP server** (`waxgraph serve --db <path>`) speaking JSON-RPC 2.0 over `stdio` — zero extra packages required.

## 1. Build Your Vault Graph First

```bash
waxgraph build /path/to/your/vault
# Creates /path/to/your/vault/.waxgraph/waxgraph.db + honeycomb_map.html + diagnosis.md
```

## 2. Connect Any MCP-Compatible Agent

### Claude Code / Cursor / Windsurf (`mcp.json`)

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

### DeepSeek Harness (`cordis.patch.yml`)

```yaml
- id: mcp-manager
  config:
    servers:
      waxgraph:
        transport: stdio
        command: waxgraph
        args:
          - serve
          - --db
          - /path/to/your/vault/.waxgraph/waxgraph.db
          - --vault
          - /path/to/your/vault
```

## 3. Exposed MCP Tools (7)

| Tool | Read / Write | Purpose |
|---|---|---|
| `wax_search` | Read (+ log) | Hybrid FTS5 BM25 + Name RRF → Partitioned Personalized PageRank (Main Zone + max 3 Foundation Bridges) |
| `wax_timeline` | Read (+ log) | Bi-temporal fact replay showing `VERIFIED`, `SUPERSEDED (superseded_by #id)`, and `RETRACTED` |
| `wax_facts` | Read | Fact layer query: active facts with provenance, historical `as_of` replay, supersession state, integrity issues and same-topic conflicts (requires `--vault`) |
| `wax_neighbors` | Read | Inspect any note/entity's 5D pheromones (`ring/energy/info_gain/tension/curvature`) and neighbors |
| `wax_status` | Read | Live hive pulse: node/edge counts, three-ring distribution, top-energy nodes, pending hypotheses |
| `wax_feedback` | Write | Validation-gated Hebbian feedback (`accepted` promotes at threshold; `rejected` expires & remembers forever) |
| `wax_sleep` | Write / Dry-run | Trigger NREM consolidation (`dry_run: true` by default for safe preview) |

## 4. Bi-Temporal Facts in Plain Markdown Frontmatter

Any Markdown file can declare bi-temporal facts and supersession chains directly in YAML frontmatter:

```yaml
---
title: Rate Limit Update (2026-04)
category: projects
ring: brood
created: 2026-04-01
facts:
  - key: rate-limit-2026-04
    topic: Free Tier Rate Limit
    text: Free tier adjusted from 100 req/min to 60 req/min effective 2026-04-01.
    valid_from: 2026-04-01
    status: verified
    supersedes: rate-limit-2026-01
---
```

When `waxgraph build` runs, the older `rate-limit-2026-01` fact is automatically marked `superseded` with `superseded_by` pointing to the new edge, filtered out of `wax_search`, and displayed chronologically in `wax_timeline`.

## 5. Related Documents

- [Architecture and theoretical foundations](architecture.md) — how each mathematical pillar maps to code
- [The theory article](theory.md) — why partitioned retrieval, why bi-temporality is mandatory
- [Contributing guide](../CONTRIBUTING.md) — how to add a new embedding backend
