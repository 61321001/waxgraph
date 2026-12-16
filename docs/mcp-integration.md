**English** · [简体中文](mcp-integration.zh-CN.md)

# MCP Integration Guide

WaxGraph ships with a **pure-stdlib MCP server** (`waxgraph serve --db <path>`) speaking JSON-RPC 2.0 over `stdio` — zero extra packages required.

## 1. Build Your Vault Graph First

```bash
waxgraph build /path/to/your/vault
# Creates /path/to/your/vault/.waxgraph/waxgraph.db + honeycomb_map.html + diagnosis.md
```

`--foundation-categories <cat,...>` is optional: it marks notes of those categories as foundation notes for the Bridge Zone. Without it, `wax_search` returns a single ranked list — any Markdown vault works with no metadata at all.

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

## 3. Exposed MCP Tools (5)

`waxgraph serve` is **read-only by default**: it exposes only `wax_search`, `wax_neighbors` and `wax_status`. Add `--allow-write` to the arguments above to expose the two write tools. Call them only after explicit human confirmation; the server cannot verify that a human approved a write, and `actor` is a self-reported label, not authentication.

| Tool | Read / Write | Purpose |
|---|---|---|
| `wax_search` | Read (+ log) | Hybrid FTS5 BM25 + Name RRF → Personalized PageRank (single ranked list, or opt-in Main Zone + max 3 Foundation Bridges) |
| `wax_neighbors` | Read | Inspect any note/entity's 5D pheromones (`ring/energy/info_gain/tension/curvature`) and neighbors |
| `wax_status` | Read | Live hive pulse: node/edge counts, three-ring distribution, top-energy nodes, pending hypotheses |
| `wax_feedback` | Write (opt-in) | One accepted vote per actor per edge (`actor`, `evidence`, optional `idem_key`); a hypothesis is promoted only after distinct actors meet the threshold; `rejected` expires, retracts or downweights |
| `wax_sleep` | Write (opt-in) / Dry-run | Trigger NREM consolidation (`dry_run: true` by default for safe preview) |

## 4. Related Documents

- [Architecture and theoretical foundations](architecture.md) — how each mathematical pillar maps to code
- [The theory article](theory.md) — why partitioned retrieval works the way it does
- [Contributing guide](../CONTRIBUTING.md) — how to add a new embedding backend
