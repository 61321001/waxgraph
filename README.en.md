<div align="center">

# 🐝 WaxGraph

**Turn a folder of Markdown / Obsidian notes into a knowledge map you can read, search, and that tidies itself.**  
*Structure first · Your original notes stay untouched · Works offline*

[![License: MIT](https://img.shields.io/badge/License-MIT-amber.svg)](LICENSE)
[![CI](https://github.com/61321001/waxgraph/actions/workflows/ci.yml/badge.svg)](https://github.com/61321001/waxgraph/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/waxgraph.svg)](https://pypi.org/project/waxgraph/)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](pyproject.toml)
[![Dependencies: NumPy only](https://img.shields.io/badge/Deps-NumPy%20only-green.svg)](pyproject.toml)
[![MCP Ready](https://img.shields.io/badge/MCP-stdio%20built--in-purple.svg)](docs/mcp-integration.md)

**English (secondary)** · [中文（主）](README.md)

> **0.4.0 (beta) · Chinese-first, English-secondary.** 0.3 added a local workbench entry (`waxgraph init`: ask / review / view); 0.4 adds weekly distill cards, human "reviewed" marks, the four weekly numbers, optional BYOK cited answers, a two-step Sleep now flow and on-demand map rendering. `analyse` / `check` / `questions` default to Chinese output (add `--lang en` for English); the main README is Chinese, with English at [`README.en.md`](README.en.md). The knowledge map opens in Chinese with an `English` button at the top right; automatically found groups are named after their dominant subject or field. `check` only says whether the structure moved in a good direction — **it does not prove a note is useful**. In the paired test pre-registered on the 72-note snapshot, the hardened check rejected all 10 fake edits and accepted all 10 real notes (see [`benchmarks/check_audit.py`](benchmarks/check_audit.py)). A public benchmark, random-seed tests and a real-writer trial are still pending.

[How it is designed](docs/architecture.md) · [MCP setup](docs/mcp-integration.md) · [Roadmap](docs/ROADMAP.md) · [Data model](docs/data-model.md) · [The theory (long read)](docs/theory.md) · [Contributing](CONTRIBUTING.md) · [Changelog](CHANGELOG.md)

</div>

---

## Local workbench (0.4 · M0/M1): ask, review, distill, view

> **AI can suggest, but it cannot change facts.** Your original notes stay read-only; agents only propose, and you confirm locally.

```bash
pip install waxgraph
waxgraph init --vault ./my-notes --allow-write
# open the printed http://127.0.0.1:8765/?token=... (the token is local-only)
```

- **Ask**: zero-LLM graph search; answer cards show source snippets and pending `hypothesis` links. No API key needed.
- **Review**: accept or reject pending links. **Only human votes in this workbench** can change `verified` status; votes arriving over MCP are agent signals — they add weight, never promote or retract.
- **Distill**: weekly theme cards are extracted (zero-LLM by default) from notes retrieved in the last 7 days, grouped by category with at least two sources per card. Clicking "reviewed by human" writes a `retrieval_log` event. `waxgraph sleep` / the web "Sleep now" flow runs NREM + distill; materialising cards to `<vault>/.waxgraph/distill/` is off by default (`distill_materialize`).
- **View**: hive pulse, the **four weekly numbers** (searches / human feedback / whether NREM ran / distill output) and an on-demand rendered hexagonal map.
- **Optional BYOK answers**: set `llm_base_url` and `llm_model` in `waxgraph.json` (the key is read only from the environment variable named by `llm_api_key_env`). Answers carry `[n]` citations that are validated server-side and link back to sources; without LLM configuration the zero-LLM path is unchanged. See [`docs/data-model.md`](docs/data-model.md) for the five backend examples.
- Writes are off by default; `--allow-write` enables local human review. The server listens on `127.0.0.1` only, checks token and Host/Origin, and collects no telemetry.

**Three entry points, don't mix them**: `waxgraph init` is the local workbench (ask / review / distill / view); `waxgraph serve` is the MCP stdio server for AI assistants (read-only by default); `waxgraph serve --ui` serves both in one process (HTTP in a background thread, stdout stays MCP-only). The MCP snippets printed by `init` always point to `serve`.

> *15-second GIF placeholder (`init` → ask → review one hypothesis → map); recording pending.*

![WaxGraph's Chinese hexagonal knowledge map on the 120-note public demo vault (note-rings view)](assets/demo_honeycomb_map.png)

## Why WaxGraph?

Most “AI knowledge bases” run into one of two problems:

1. **The AI rewrites your notes.** Every import means another rewrite. Over time the new notes sound like the old ones, and mistakes are hard to trace.
2. **The tool is heavy.** It needs a graph database, Docker, and many LLM calls — and you may still have to invent tags or folders first. Even then, encyclopedia entries can drown out your working notes, and links pile up until they become noise.

WaxGraph works more like bees building a hive: nobody draws the whole plan. Each bee adds wax based on what is nearby, using the least wax for the most space and leaving traces that others can read. Over time a centre of active work and a stable outer layer emerge.

**It works with any folder of Markdown notes.** You do not need to design tags, categories, or folder rules up front. Titles, aliases and Obsidian links are optional; structure comes from the text, the links and how similar the content is.

| What you care about | Tools that let AI rewrite notes | Heavy graph search tools | **WaxGraph** |
|---|---|---|---|
| **Will my original notes be changed?** | Rewritten | Read-only | **Read-only; originals stay untouched.** Extra data can be deleted and rebuilt |
| **How long does the first look take?** | Needs an API key | Needs API keys and a database | **No LLM needed; a map in seconds** (built-in NumPy text representation) |
| **Is there a map I can just look at?** | Folder list only | No overall map | **A zoomable, draggable hexagonal map + readable navigation pages** |
| **Will reference entries drown search results?** | Everything mixed together | Mixed by community | **Optional separated search**: one ranked list by default; reference notes go to a side zone of up to 3 items |
| **What should I write next?** | Vague suggestions | No suggestions | **`waxgraph analyse`**: a three-line check-up + up to 5 suggestions with evidence |
| **Did writing that note change anything?** | Unknown | Unknown | **`waxgraph check`**: compares with a saved baseline and gives a “structure signal” (not proof of usefulness) |
| **I want ideas to write about** | Vague hints | None | **`waxgraph questions`**: turns gaps and cross-topic pairs into a question list |
| **Will it get messy over time?** | Wiki drifts | Links pile up | **Regular automatic tidying**: weak links fade, rejected links are remembered |
| **Is it hard to install?** | Framework + LLM | Database + Docker | **Just Python and NumPy** |

---

## Install

```bash
pip install waxgraph
```

You need Python 3.10+ and NumPy; nothing else. Tested on Python 3.10–3.13.

Prefer not to touch your global environment? `pipx install waxgraph` works too. To change the code:

```bash
git clone https://github.com/61321001/waxgraph.git
cd waxgraph && pip install -e .
```

## Quick start

```bash
# 0. One command opens the local workbench: ask / review / view (M0; --allow-write enables review; blocks until Ctrl+C)
waxgraph init --vault examples/demo-vault --allow-write

# 1. Scan the demo notes: build an interactive map, a health report and readable pages (no LLM needed)
waxgraph scan examples/demo-vault --out .demo-out
# → open .demo-out/honeycomb_map.html in a browser
# → read .demo-out/diagnosis.md and .demo-out/_maps/_Index.md

# 2. Build a searchable knowledge graph (still no API key)
waxgraph build examples/demo-vault --db .demo-out/waxgraph.db --foundation-categories reference

# 3. A three-line check-up, up to 5 suggestions with evidence, and a saved baseline
waxgraph analyse examples/demo-vault --save

# 4. After writing a note: check whether the structure moved in a good direction
#    exit code 0 = good structural signal, 2 = no; this does not mean the note is useful
waxgraph check examples/demo-vault

# 5. Turn missing concepts or cross-topic pairs into a question list
waxgraph questions examples/demo-vault --out .demo-out/questions.md

# 6. Try a separated search: working notes first, foundational theory as a supplement
waxgraph search "索引策略 剥离模板" --db .demo-out/waxgraph.db

# 7. Preview an automatic overnight tidy-up, then look at the current state
waxgraph sleep --db .demo-out/waxgraph.db --vault examples/demo-vault --dry-run
waxgraph status --db .demo-out/waxgraph.db
```

The default text representation needs no extra files and is a quick way to start. For search that understands paraphrases better, you can use a local Ollama model, any OpenAI-compatible service, or your own precomputed `.npz` numbers:

```bash
waxgraph scan ./my-vault --embedder ollama --model nomic-embed-text
waxgraph scan ./my-vault --embedder openai --model text-embedding-3-small
waxgraph scan ./my-vault --embedder npz --npz ./vectors.npz
```

---

## Results on the built-in demo (120 notes, zero LLM calls)

Measured on `examples/demo-vault` (10 project notes + 85 foundation entries across five subjects + 12 weekly logs + 13 idea notes):

- **Scan time:** `0.66 s` (default text representation; 120 notes / 231 chunks; **0 LLM calls**)
- **Grouping** (shorter is better — it means fewer words are needed to describe a walk through the notes): no grouping `6.6732` → existing 8 folders `6.1392 (-8.0%)` → **9 automatically found topics `5.7472 (-13.9%)`**. Layered clarity `H²` went from `5.0081` to `4.7934` bits
- **Hexagonal map:** `5×7` cells; probability of putting similar notes far apart: `0.000` (lower is better)
- **Repeated-content check:** `32%` of lines in `journal/` are fixed template text. After stripping the template, the 12 weekly notes still have `11.9 / 12` independent information — the template repeats, not the content.
- **Hidden links found automatically** (they start as “needs confirmation”, not as facts):
  - `睡眠与记忆巩固` (biology) ⇄ `间隔重复与记忆巩固` (cognitive science), link tightness `-0.159`
  - `2026-W48 周报` (weekly logs) ⇄ `活体蜂巢代谢机制` (projects), link tightness `-0.157`
- **Separated search** (built with `--foundation-categories reference`):
  - Search “索引策略 剥离模板” returns active project notes first, plus at most 3 foundational theory notes.

---

## Connect Claude Code / GitHub Copilot / Codex / Cursor / OpenCode (MCP)

According to the [JetBrains 2026 Developer Ecosystem Survey](https://blog.jetbrains.com/research/2026/08/ai-coding-agent-adoption-2026/) (May–July 2026, 15,000+ professional developers), the most widely used AI coding tools at work include Claude Code (39%), GitHub Copilot (21%), OpenAI Codex (16%), Cursor (12%) and OpenCode (7%). WaxGraph includes a small local MCP service that lets these assistants use your knowledge base. There are 5 tools. **`serve` is read-only by default**: it exposes only “search”, “look at neighbours” and “look at current state”. Add `--allow-write` to expose the two write tools (“record a rating” and “tidy up”). Ask a human to confirm before calling a write tool.

A rating counts only once per person per link. Supply `actor` (who), `evidence` (why) and an optional `idem_key` (to avoid counting a retry twice). **Ratings recorded over MCP are agent signals only**: they add or reduce weight, can never promote a `hypothesis` to `verified`, and cannot retract a verified link. Human verdicts happen in the local workbench (see [`docs/data-model.md`](docs/data-model.md)). “Tidy up” supports `dry_run` for a preview.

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

The `mcpServers` block above works directly for Claude Code (`.mcp.json`) and Cursor (`.cursor/mcp.json` or user settings). For GitHub Copilot, Codex, OpenCode, DeepSeek Harness and Windsurf, see the [MCP setup guide](docs/mcp-integration.md). For why it works this way, see [How it is designed](docs/architecture.md) and [The theory](docs/theory.md).

---

## Community

| | |
|---|---|
| **Contributing** | [CONTRIBUTING.md](CONTRIBUTING.md) — four rules, how to add a new text representation, how to report a problem |
| **Code of conduct** | [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) — based on Contributor Covenant 2.1, plus “never publish another person's knowledge base” |
| **Security** | [SECURITY.md](SECURITY.md) — how to report privately and what is out of scope |
| **Changelog** | [CHANGELOG.md](CHANGELOG.md) — what changed in each release |
| **Questions** | [GitHub Discussions](https://github.com/61321001/waxgraph/discussions) |

Report security problems through [private reporting](https://github.com/61321001/waxgraph/security/advisories/new), not a public issue.

---

## License

MIT License © 2026 WaxGraph contributors. See [LICENSE](LICENSE).
