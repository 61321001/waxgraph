**English** · [简体中文](CHANGELOG.zh-CN.md)

# Changelog

All notable changes to WaxGraph are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.2.7] - 2026-12-16

### Fixed

- **Removed the blurry “veil” over the map.** The map canvas no longer uses `will-change: transform`, and pan offsets are snapped to whole device pixels. Previously Chromium composited the whole SVG layer at a fractional offset, making every cell and label look slightly fuzzy/ghosted (most noticeable on the 1,480-note live map). Zoomed views are also rasterized sharply now.
- **Removed the tinted background wash.** The map area now uses a flat `#fbfaf7` background instead of the radial yellow-cream gradient, so it no longer looks like a translucent layer over the map.
- **Reduced label clutter on large maps.** When cells are small (`S < 30`, e.g. the 1,480-note map at 1600×960), the map no longer paints large realm-name overlays on top of every cell label; the colour legend still lists all 66 realms and hovering/clicking a cell shows its realm. Smaller maps keep the overlays, now with a lighter white outline.
- **Clearer legend filter state.** When a realm/ring legend item is highlighted, the legend shows a “正在突出 / Highlighting” notice with the active name and how to clear it, so the faded cells are not mistaken for an overlay.

## [0.2.6] - 2026-12-16

### Changed

- **Map clicking now behaves as expected.** Pointer capture is requested only after the pointer actually moves past the drag threshold. Previously a simple click could be captured by the map stage, so releasing a click on a hexagon did not reach the cell click handler; dragging still pans and suppresses the accidental click.
- **Clearer selection flow.** Clicking a cell shows its notes and highlights it; clicking the selected cell again, clicking the close button, clicking empty map space, or pressing `Esc` clears the selection. Searching then clicking a cell now replaces the search list with the cell's notes (previously the search list stayed in front).
- **Search results jump to the map.** Clicking a result (or pressing `Enter` in the search box) clears the search, selects its cell, opens that note's summary in the cell list and smoothly pans to the cell when zoomed in. Search results show a `查看格子 ↗` hint.
- **Interactive legend.** Clicking a realm or note-ring legend item highlights only matching cells (press again to clear); `Esc` and switching layers also clear the highlight.
- **Keyboard support.** Populated hexagons are focusable with labels and `aria-pressed`; `Enter`/`Space` selects, arrow keys move to the nearest cell, `/` focuses search, and `Esc` clears selection/search/filter. Cell and note buttons show keyboard focus styles.

## [0.2.5] - 2026-12-16

### Changed

- **The built-in demo vault grew from 72 to 120 notes.** The expanded `examples/demo-vault` adds 30 reference entries across the five subjects, 4 project notes, 4 earlier weekly logs (`2026-W40`–`2026-W43`) and 10 idea notes. All 120 notes now carry plain-language `类型 / 学科 / 领域` metadata, so the generated Chinese map labels its realms by subject (for example `生物学 · 复杂系统`, `认知科学`, `信息论`, `实践复盘 · 知识管理工程`).
- **README screenshot is in Chinese.** `assets/demo_honeycomb_map.png` is regenerated as a 1600×960 Chinese-UI screenshot of the 120-note demo (note-rings view) with a `English` switch visible in the top right.
- **MCP quick-start names today's most-used coding assistants.** The README and MCP guide now lead with the top professional-developer tools in the JetBrains 2026 Developer Ecosystem Survey: Claude Code, GitHub Copilot, Codex, Cursor and OpenCode. Configuration examples cover `.mcp.json` / `.cursor/mcp.json`, VS Code `.vscode/mcp.json`, Codex `config.toml` and OpenCode `opencode.json`; Windsurf and DeepSeek Harness remain in the guide under other clients.
- **Demo measurements refreshed.** README and theory now quote 120 notes / 231 chunks, grouping `6.6732 → 6.1392 → 5.7472`, `H² 5.0081 → 4.7934`, 32% journal boilerplate with effective rank `11.9 / 12`, and the new hidden-link examples. The archived `check` audit is labelled as the pre-registered 72-note snapshot.

## [0.2.4] - 2026-12-16

### Changed

- **Plain-language UI and documentation.** The interactive map, README (Chinese and English), architecture notes, MCP guide, contributing guide and the opening of the theory article now explain ideas in everyday words first. Map UI text now says “主题领域”, “笔记圈层”, “信息量”, “知识缺口”, “连接松紧”, “内容分界线” and “怎么算的”, with hover hints; the help panel explains the map without assuming maths. Technical names remain in parentheses or the linked long-form theory so accuracy is not lost.
- **A plain-language glossary.** README tables, the architecture page and the start of both theory articles now translate terms such as map equation/Infomap, curvature, effective rank, SOM and PageRank into everyday language.

## [0.2.3] - 2026-12-16

### Changed

- **The interactive map is Chinese by default, with English one click away.** `honeycomb_map.html` now opens with Chinese UI (`<html lang="zh-CN">`, Chinese title, buttons, checkboxes, placeholder, tabs, `_maps` content), and the `English` button in the header switches every layer, legend, tooltip, side panel and method note to English (and back via `中文`). The choice is remembered in `localStorage`. Both languages are embedded in the single file; no network is needed.

## [0.2.2] - 2026-12-16

### Changed

- **Infomap realm labels now follow 学科 / 领域 instead of document-type folders.** The partition is unchanged (Infomap still self-organizes the graph). Labels are taken from each realm's dominant `domain` (领域), falling back to `discipline` (学科), with the old folder-leaf label only when metadata covers less than 65% of a realm. A mix of fields uses the top two (for example `系统科学 · 复杂性科学`). Duplicate labels are disambiguated with the realm hub / discipline root / realm id. `macro_realms` now also carries `label_source`, `top_disciplines` and `top_domains` as evidence for each label.

## [0.2.1] - 2026-12-16

### Changed

- **中文为主，英文为辅。** `waxgraph analyse` / `check` / `questions` now default to Chinese output (`--lang en` switches to English), and the render defaults follow suit. The main README is now Chinese; English moved to `README.en.md` (the old `README.zh-CN.md` is a small redirect). PyPI's README is generated from the Chinese main README.
- **Linkification is not a substantive prose change.** `check` now keeps wiki/markdown-link display labels when it strips syntax for the body hash. Wrapping existing words in `[[...]]` therefore no longer flips the body hash or lets a link-only edit count as a substantive note. (Link hygiene remains a graph-level improvement reported by `explicit_edges` / dangling-link counts, not by this prose gate.)

## [0.2.0] - 2026-12-16 (beta)

### Added

- **Encyclopedia-style `>` header metadata.** The scanner now reads the leading blockquote header (`> 类型：概念 ｜ 学科：社会学/社会分层与流动 ｜ 领域：社会分层与流动`) into `doc_type` (类型), and exposes `学科` / `领域` as the new `DocRecord.discipline` / `DocRecord.domain` fields; `学科` also fills `category` when no frontmatter category is set. Only the block directly after the H1 title counts — blockquotes in the body are ignored — and YAML frontmatter still wins when both exist.
- **`waxgraph analyse`** — the three-sentence checkup (recent batch vs old corpus, emptiest holes, cross-domain topics) plus up to five evidence-backed prescriptions (fill a hole / write the missing bridge / merge / pause writing). Zero LLM; `--lang en|zh`, `--json`, `--out`. Replaces the `tools/p0_probe.py` dev script; its degenerate-vault metric validation now lives in the test suite.
- **`waxgraph check`** — the acceptance loop. `analyse --save` records a baseline (metrics, dangling holes, p90–p95 topics, hidden bridges, prescriptions and per-document hashes) in `.waxgraph/analyse-baseline.json`; after writing, `check` compares the vault against it and accepts only when a new/changed note lowers L, closes a dangling hole, raises the recent batch's effective-rank ratio, or forms a bridge. Exit code 2 when rejected; `--json`, `--lang en|zh`, `--out`. Zero LLM; the baseline records its embedder settings so `check` reuses them by default.
- **`waxgraph questions`** — the question generator. Expands every dangling hole and each p90–p95 cross-domain topic into a deterministic one/two/three question skeleton (core question → two contexts/sides → three sub-questions), with note paths, citation counts and similarity bands as evidence; matches current prescriptions by id. Zero LLM; `--top` (default 20), `--lang en|zh`, `--json`, `--out`.
- **Zoomable / pannable map** — the Hex-SOM grid is no longer capped at `14×16`; above 900 notes it grows with the corpus (target ~6 notes per cell, no fixed maximum), and the HTML map now supports wheel / button zoom, drag panning and fit-to-view so large grids remain readable.
- **Pre-registered paired `check` audit** — `benchmarks/check_audit.py` runs 10 paired edits (mix of holes and p90–p95 topics) on the public demo vault: one substantive note and one cheap fake per target. Before hardening the gate: **10/10 fake edits were falsely accepted**; after it: **0/10 false accepts, 10/10 substantive notes accepted**. Results and the manifest hash are in `benchmarks/check_audit_before.json` and `benchmarks/check_audit_after.json`.

### Changed

- **`waxgraph check` is explicitly a structural signal, not proof of usefulness.** The baseline now stores prose-body hashes and per-document links; a new/changed note must be substantive (≥120 prose characters, ≥35 distinct tokens, ≥2 sentences, not a near-duplicate) before any structural signal counts. Placeholders, link-only stubs, keyword lists, repetitive filler, whitespace-only edits and copies are listed but ignored. Changed notes also need a real body-text change and new link evidence for bridge credit. Old baselines without the new fields still load (changed-note credits are simply not available).
- **MCP is read-only by default.** `waxgraph serve` exposes only `wax_search`, `wax_neighbors` and `wax_status`; add `--allow-write` to expose `wax_feedback` and `wax_sleep` after explicit human confirmation. A read-only server rejects write-tool calls with an error.
- **Feedback hardening.** `record_feedback`/`wax_feedback` now accept `actor`, `evidence` and an optional `idem_key`; one accepted vote per actor per edge is counted, so repeated calls cannot promote a hypothesis by themselves. `trustee_review` is read-only (it returns candidates instead of casting two automatic votes), and rejecting a formerly verified edge retracts it (`status -> retracted`) rather than only halving its weight. A `feedback_events` ledger records votes, rationales and idempotency keys.
- **Any Markdown vault works out of the box; role conventions are opt-in.** Built-in folder/category vocabularies are gone: folder names no longer imply rings (`projects`/`journal`…), and category names no longer imply a Bridge Zone (`reference`/`wiki`…). Rings come from optional frontmatter `ring` or from topology (pollen/honey); the Bridge Zone is enabled explicitly with `waxgraph build --foundation-categories <cat,...>` (default: a single ranked list). The ingest hook defaults new notes to `honey`. `.markdown` files are scanned, and a UTF-8 BOM no longer hides frontmatter.
- The demo vault now declares `ring: honey_distill` in journal frontmatter and opts into the Bridge Zone with `--foundation-categories reference`.

### Fixed

- **Heading alias parsing with nested parentheses** — H1 titles such as `机制设计（Mechanism Design，逆博弈论，机制设计（概念））` now split into title + aliases correctly (previously the whole string stayed as the title and the aliases were lost).

### Removed

- **The bi-temporal facts layer.** The pre-existing YAML frontmatter `facts:` blocks, `supersedes` chains, tombstone retraction (`retract_fact`), `waxgraph timeline`, the `wax_timeline` MCP tool, and `--as-of` / `--include-superseded` on `wax_search` are gone. The scanner no longer parses `facts:` — existing notes keep their YAML but the keys are ignored. The MCP server now exposes 5 tools.
- **Temporal columns in the graph schema** — `valid_from`, `valid_until`, `superseded_by`, and `edge_key` are no longer created. Rebuild the SQLite graph after upgrading.

### Dedupe notes (0.2.0 pre-release, 2026-12-14)

### Added

- **`waxgraph dedupe`** — read-only duplicate and merge-candidate detection. It never writes to the vault; the output is evidence plus the least destructive suggested action.
- **Corpus-relative thresholds.** Cosine runs on wildly different scales — TF-IDF p99 is 0.29 on the demo vault, bge-small-zh p99 is 0.80 on a 1,612-note vault — so a fixed number either floods or starves. The threshold is `max(p<percentile>, backend floor)`.
- **Two-signal confidence.** A pair is *high confidence* only when the titles agree (identical, or a prefix plus a type suffix such as `X` / `X理论` / `X术`) **and** the vectors clear the threshold. On the real corpus the cosine signal alone returned 5,823 candidates of which 97% were only *related* — one paired a concept with a car manufacturer. Requiring name agreement cuts it to 146, and every one of those is actionable.
- **Hub and ingest exclusion.** Category index pages (a file named after its parent folder) and machine-ingested streams (cron / daily / weekly / 日报 / 周报) are skipped, because both correlate with everything by construction. On the real corpus that removed 1,831 + 763 pairs before scoring.
- **Ingest gate.** `--fail-on-high N` exits with code 2 when more than N high-confidence pairs remain, so the check can live in a pipeline instead of a one-off report. Cleaning duplicates once does not stop the next generation pass from adding more — the real corpus accumulated its 146 pairs precisely because several passes wrote to different paths with no title-uniqueness check.
- `--json`, `--out`, `--percentile`, `--min-sim`, `--top`.

## [0.1.1] - 2026-12-14

### Fixed

- **The PyPI project page carried a stale install note.** The 0.1.0 metadata was built before the README was updated, so the published description still said "Not on PyPI yet". Metadata is immutable per uploaded file, so this ships as a new version.
- **Relative links and the hero screenshot would have been broken on PyPI**, which cannot resolve relative paths. `README.pypi.md` is now generated from `README.md` by `tools/make_pypi_readme.py`, which rewrites every relative destination to an absolute GitHub URL (images to `raw`, documents to `blob`). The `package` CI job runs it with `--check` so the two cannot drift.

## [0.1.0] - 2026-12-14

First public release, published to PyPI as [`waxgraph`](https://pypi.org/project/waxgraph/0.1.0/).
Everything below works with zero API keys and zero network access.

### Added

- **`pip install waxgraph`** — the package is on PyPI, so the manual install dance is gone. `tools/make_pypi_readme.py` generates `README.pypi.md` with absolute links, because PyPI cannot resolve relative paths and the hero screenshot would otherwise be broken on the project page.
- **Read-only vault scanner** — YAML frontmatter (title, aliases, tags, category, ring, and a `facts:` list), Obsidian `[[wikilinks]]`, relative Markdown links, `## 关联知识` style related sections, and bilingual English/CJK tokenization. Source files are never written to.
- **Pluggable embeddings** — pure-NumPy TF-IDF plus truncated SVD by default; optional local Ollama, any OpenAI-compatible endpoint, or precomputed `.npz` vectors.
- **Topology engine** — dual-channel hybrid graph (explicit links plus cosine kNN), exact two-level Map Equation (Infomap) optimizer, 2D Structural Entropy, Ollivier-Ricci curvature via log-domain Sinkhorn optimal transport, Burt structural holes, effective-rank boilerplate diagnosis, exact hexagonal Kohonen SOM with U-Matrix, and Camazine three-ring assignment with 5D stigmergic pheromones.
- **Cartography** — single-file offline interactive `honeycomb_map.html` (five layers, U-Matrix ridges, bridge overlay, search), a `diagnosis.md` report, and an Obsidian-compatible `_maps/` navigation layer.
- **Bi-temporal SQLite graph** — FTS5 BM25 plus name/entity RRF seed fusion feeding partitioned Personalized PageRank (main zone plus at most three foundation bridges), `superseded_by` chains derived from frontmatter, tombstone retraction, and optimistic CAS versioning.
- **Living metabolism** — NREM consolidation (rolling online backup, retrieval-log harvest, exponential energy decay, three-ring hysteresis migration, hypothesis promotion and expiry), validation-gated Hebbian feedback with persistent rejection memory, a geDIG incremental ingest hook, and trustee pre-review.
- **MCP server** — pure-stdlib stdio JSON-RPC server exposing `wax_search`, `wax_timeline`, `wax_neighbors`, `wax_status`, `wax_feedback`, and `wax_sleep`.
- **CLI** — `scan`, `build`, `search`, `timeline`, `neighbors`, `feedback`, `sleep`, `status`, `serve`.
- **Public demo vault** — 72 notes across five disciplines, six project notes carrying correction chains, eight weekly logs with boilerplate lines, and three drafts with deliberate dangling links.
- **CI and guardrails** — GitHub Actions across Python 3.10 to 3.13 including a privacy scanner that must report zero findings, plus end-to-end tests that exercise the full pipeline offline.
- **Community files** — MIT license, contributing guide, Contributor Covenant code of conduct, security policy, and issue and pull request templates.
- **Full English / Chinese parity for every document.** README, architecture notes, MCP guide, theory article, contributing guide, security policy, code of conduct, and changelog now exist in both languages, each with an `English · 简体中文` switcher at the top, and every cross-link points to the same-language version. Issue forms and the pull request template carry bilingual labels inline.

[0.1.0]: https://github.com/61321001/waxgraph/releases/tag/v0.1.0
[0.1.1]: https://github.com/61321001/waxgraph/releases/tag/v0.1.1
[0.2.0]: https://github.com/61321001/waxgraph/releases/tag/v0.2.0
