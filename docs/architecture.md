**English** · [简体中文](architecture.zh-CN.md)

# WaxGraph Architecture & Theoretical Foundations

WaxGraph turns any plain Markdown / Obsidian folder into a **self-organizing knowledge system** without ever mutating your original notes and without requiring expensive LLM-per-chunk extraction.

## 1. Core Architectural Philosophy

1. **Math First, LLM Last**: Before spending a single LLM token, extract the exact topological skeleton of a vault using explicit links + embeddings + Information Theory + Graph Geometry.
2. **Immutable Source, Rebuildable Wax Layer**: Your Markdown files remain the untouched source of truth. All derived structures — `waxgraph.db` (SQLite), `honeycomb_map.html`, `_maps/`, and 5D pheromone states — live inside `.waxgraph/` and can be deleted and rebuilt at any time.
3. **Graph for Machines, Map for Humans**: Machines traverse a bi-temporal SQLite graph via Personalized PageRank; humans navigate a topology-preserving 2D Hexagonal Honeycomb Map (`Hex-SOM`) and navigable Markdown Maps of Content (`_maps/`).
4. **Metabolism Beats Accumulation**: Without decay and validation gating, continuously growing knowledge graphs suffer from *Edge Bloat* and *Hallucination Echo Chambers*. WaxGraph pairs positive reinforcement with exponential decay, tombstone retraction, and validation-gated Hebbian promotion.

## 2. Scientific Pillars Mapped to Code

| Theoretical Pillar | Reference Tradition | Implementation in WaxGraph |
|---|---|---|
| **Map Equation (Infomap)** | Rosvall & Bergstrom (MDL for random walks) | `topology.optimize_infomap` — finds multi-level realms minimizing bits/step vs. your existing folder tree |
| **2D Structural Entropy $H^2$** | Li & Pan (IEEE TIT 2016; IJCAI 2025 Survey) | `topology.structural_entropy_2d` — quantifies hierarchical structural uncertainty |
| **Ollivier-Ricci Curvature ($\kappa$)** | Discrete Ricci curvature on graphs | `topology.compute_ollivier_ricci` — log-domain Sinkhorn optimal transport separating redundant clusters ($\kappa>0$) from cross-domain bridges ($\kappa<0$) |
| **Structural Holes** | Ronald Burt (1992) | `topology.compute_burt_holes` — Effective Size & Constraint identify cross-disciplinary hub notes |
| **Effective Rank (Boilerplate Audit)** | Roy & Vetterli (2007) | `topology.diagnose_stream_redundancy` — anisotropy-aware centered cosine + boilerplate-stripped lexical effective rank |
| **Hexagonal Self-Organizing Map** | Kohonen SOM + U-Matrix | `topology.train_hex_som` + `cartography.write_honeycomb_html` — 2D honeycomb lattice with semantic watershed ridges |
| **Stigmergy & Concentric Zoning** | Grassé (1959); Camazine (1991) | `sleep.py` — 5D local pheromones (`ring`, `energy`, `info_gain`, `tension`, `curvature`) driving Brood / Pollen / Honey migration |
| **Hippocampal Associative Retrieval** | HippoRAG 2 (ICML 2025) | `graph.search_md` — FTS5 BM25 + Name/Entity RRF seeds → Partitioned Personalized PageRank (Main Zone vs. Bridge Zone) |
| **Bi-Temporal Supersession & Tombstones** | Graphiti / Zep | `graph.py` — `valid_from/valid_until/superseded_by` + `retract_fact` tombstones + `graph_version` CAS optimistic lock |
| **Computational Sleep & Validation Gate** | Letta sleep-time compute | `sleep.nrem` + `sleep.record_feedback` — rolling backups, decay, hypothesis promotion threshold, `rejected_edges` memory |

> One honest note on curvature: textbook Ollivier-Ricci curvature uses hop distance on the graph, whereas WaxGraph uses semantic distance $d(u,v)=1-\cos(\mathbf{v}_u,\mathbf{v}_v)$. The resulting $\kappa$ should therefore be read as a **relative ranking signal for semantic detour cost**, not compared numerically against published values. See chapter 3 of [the theory article](theory.md) for the reasoning.

## 3. Data Flow

```text
  Markdown / Obsidian Vault (Read-Only)
          │
          ▼  scanner.py + embeddings.py (tfidf-svd / ollama / openai / npz)
  Dual-Channel Hybrid Graph (Explicit Wikilinks + Cosine kNN)
          │
     ┌────┴───────────────────────────────┐
     ▼                                    ▼
  topology.py + cartography.py         graph.py (SQLite + FTS5)
  ├─ honeycomb_map.html (Hex-SOM)      ├─ Partitioned PPR (wax_search)
  ├─ diagnosis.md (Infomap/ORC/H²)     ├─ Bi-temporal replay (wax_timeline)
  └─ _maps/ (Obsidian MOC layer)       └─ 5D state inspector (wax_neighbors)
                                          │
                                          ▼  sleep.py + mcp_server.py
                                       NREM Consolidation / Validation Gate / MCP stdio
```

## 4. Related Documents

- [The theory article](theory.md) — the reasoning behind every decision, derivations, and known limitations
- [MCP integration guide](mcp-integration.md) — wiring WaxGraph into Claude Code / Cursor / DeepSeek Harness
- [Contributing guide](../CONTRIBUTING.md) — the four non-negotiable ground rules

