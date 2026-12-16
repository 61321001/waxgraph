**English (secondary)** · [中文（主）](architecture.zh-CN.md)

# How WaxGraph is designed

WaxGraph turns a plain Markdown / Obsidian folder into a knowledge map that tidies itself. It never changes your original notes, and it does not need to send every paragraph to an LLM.

## 1. Four principles

1. **Work it out with code before calling an LLM.** Start with the links you wrote and how similar the notes are; compute the structure first.
2. **Original notes are read-only; derived files can be rebuilt.** Markdown files are the only source of truth. The database (`waxgraph.db`), interactive map (`honeycomb_map.html`), readable navigation (`_maps/`) and “energy” state all live in `.waxgraph/`. Delete them and rebuild at any time.
3. **Machines use the graph; people use the map.** Search walks from note to note through links. For browsing, look at a hexagonal map where similar notes sit near each other, or at plain Markdown navigation pages.
4. **Tidying matters as much as collecting.** Links that only pile up become noise. WaxGraph strengthens links people confirm and lets unused ones fade, like sorting memories during sleep.

## 2. Plain-language glossary

| What you see | What it actually does | Where it lives |
|---|---|---|
| **Map equation (Infomap)** | Tries different groupings of notes and asks which one lets you describe a walk through them with fewer words; also used to find topics automatically | `topology.optimize_infomap` |
| **Layered clarity H²** | Scores how clear a layered grouping is; helps compare groupings | `topology.structural_entropy_2d` |
| **Link tightness (Ollivier-Ricci curvature)** | Tells whether two areas are connected by a bridge across topics (negative) or packed with repeating content (positive) | `topology.compute_ollivier_ricci` |
| **Notes that connect different circles (structural holes)** | Notes that link several groups which otherwise rarely meet | `topology.compute_burt_holes` |
| **Independent information (effective rank)** | How much genuinely different content a folder holds; repeated template text does not count | `topology.diagnose_stream_redundancy` |
| **Hexagonal topic map (hex SOM)** | Places similar notes in neighbouring cells; thick lines mark places where two sides differ a lot | `topology.train_hex_som` + `cartography.write_honeycomb_html` |
| **Note rings and automatic tidying** | Groups notes as “being written / often used / long-term / automatic logs”, and uses an “energy” value to decide which links stay and which fade | `sleep.py` |
| **Following links to find things** | Finds a starting point by keyword or name, then walks through related notes; optionally separates working notes from foundational theory | `graph.search_md` |
| **Confirm before strengthening (feedback gate)** | Automatically found links start as “needs confirmation”. Different people each confirm once before a link becomes official; rejected links are remembered and withdrawn | `sleep.nrem` + `sleep.record_feedback` |

> A note on “link tightness”: WaxGraph measures distance from how similar the content is, not from the number of links you have to click. Treat the number as a relative ranking signal, not as the absolute value in the literature. Details are in [The theory](theory.md), section 3.

## 3. How the data flows

```text
  Markdown / Obsidian notes (read-only, never edited)
          │
          ▼  scanner.py + embeddings.py (default tfidf-svd; also ollama / openai / npz)
  Build a network: links written in notes + notes with similar content
          │
     ┌────┴───────────────────────────────┐
     ▼                                    ▼
  topology.py + cartography.py         graph.py (SQLite + full-text search)
  ├─ honeycomb_map.html (interactive)    ├─ search (wax_search, optionally separated)
  ├─ diagnosis.md (health report)        └─ inspect neighbours (wax_neighbors)
  └─ _maps/ (plain Markdown pages)
                                          │
                                          ▼  sleep.py + mcp_server.py
                                       automatic tidying / rating confirmation / MCP for AI assistants
```

## 4. Learn more

- [The theory (long read)](theory.md) — why each choice was made, with formulas and known limits (starts with a plain-language overview)
- [MCP setup](mcp-integration.md) — connect WaxGraph to Claude Code / Cursor / DeepSeek Harness
- [Contributing](../CONTRIBUTING.md) — ground rules and development notes
