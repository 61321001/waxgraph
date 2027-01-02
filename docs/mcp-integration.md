**English** · [简体中文](mcp-integration.zh-CN.md)

# MCP Integration Guide

Think of MCP as a standard plug that lets an AI assistant call outside tools. WaxGraph includes a small MCP service (`waxgraph serve --db <database path>`) that uses only Python's standard library, so no extra packages are required.

## 1. Build a searchable knowledge base first

```bash
waxgraph build /path/to/your/vault
# Creates /path/to/your/vault/.waxgraph/waxgraph.db + honeycomb_map.html + diagnosis.md
```

`--foundation-categories <cat,...>` is optional: it treats notes in those folders/categories as “foundational reference material”. Search then returns working notes first and adds at most 3 reference notes. Without it, you get a single ranked list — any Markdown folder works with no setup.

## 2. Add the service to an AI assistant that supports MCP

According to the [JetBrains 2026 Developer Ecosystem Survey](https://blog.jetbrains.com/research/2026/08/ai-coding-agent-adoption-2026/), the most widely used AI coding tools at work include Claude Code (39%), GitHub Copilot (21%), OpenAI Codex (16%), Cursor (12%) and OpenCode (7%). Configuration examples for each are below. Replace `/path/to/your/vault` with your notes folder and run `build` from the previous section first.

### Claude Code (`.mcp.json`) and Cursor (`.cursor/mcp.json`)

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

### GitHub Copilot (VS Code `.vscode/mcp.json`)

```json
{
  "servers": {
    "waxgraph": {
      "type": "stdio",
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

### Codex (`~/.codex/config.toml`)

```toml
[mcp_servers.waxgraph]
command = "waxgraph"
args = [
  "serve",
  "--db", "/path/to/your/vault/.waxgraph/waxgraph.db",
  "--vault", "/path/to/your/vault"
]
```

### OpenCode (`opencode.json`)

```json
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "servers": {
      "waxgraph": {
        "type": "local",
        "command": ["waxgraph", "serve", "--db", "/path/to/your/vault/.waxgraph/waxgraph.db", "--vault", "/path/to/your/vault"]
      }
    }
  }
}
```

> OpenCode's configuration hierarchy changed across major versions; if you use an older release, adjust this section according to its MCP documentation.

### Other clients

**Windsurf** uses the same `mcpServers` structure as Claude Code / Cursor in `~/.codeium/windsurf/mcp_config.json`. **DeepSeek Harness** is configured in `cordis.patch.yml`:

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

## 3. The 5 tools available to the AI assistant

`waxgraph serve` is **read-only by default**: it only exposes “search”, “inspect neighbours” and “look at overall state”; it does not change any data. Add `--allow-write` to the arguments above to expose the two write tools. Get explicit human confirmation before calling a write tool; the server cannot check whether a human agreed, and `actor` is a self-reported name, not a login. **Feedback recorded over MCP is an agent signal**: it only adjusts weight, can never promote a `hypothesis` to `verified`, and cannot retract a verified link. Human verdicts happen in the local workbench (`waxgraph init`); see [`data-model.md`](data-model.md).

| Tool | Read / Write | Plain-language purpose |
|---|---|---|
| `wax_search` | Read (+ one log entry) | Finds notes by keyword and content, then follows links outward. One ranked list by default; with foundation categories set, returns working notes first and up to 3 reference notes |
| `wax_neighbors` | Read | Shows the links around a note or concept, how strong they are, and whether the note is active, central, foundational or an automatic log |
| `wax_status` | Read | Shows the overall state: note and link counts, the four note rings, the most active notes, and links still waiting for confirmation |
| `wax_feedback` | Write (needs `--allow-write`) | Rates a link as useful or wrong. Repeated “useful” votes from the same person count once. Supply who (`actor`), the reason (`evidence`) and an optional retry key (`idem_key`). Over MCP it is an agent signal only: adjust weight, never promote or retract. Human verdicts happen in the workbench |
| `wax_sleep` | Write (needs `--allow-write`) / preview | Runs one tidy-up: backs up first, lets unused links fade, expires stale guessed links and reconnects related notes. Defaults to `dry_run: true` (preview only) |

## 4. Related Documents

- [How WaxGraph is designed](architecture.md) — plain-language glossary and which code does what
- [The theory article](theory.md) — why these design choices were made (starts with a plain-language overview)
- [Contributing guide](../CONTRIBUTING.md) — how to change code or add a new text representation
