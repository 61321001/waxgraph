**English** · [简体中文](SECURITY.zh-CN.md)

# Security Policy

## Supported Versions

WaxGraph is pre-1.0; security fixes land on the latest `0.1.x` release.

| Version | Supported |
|---------|-----------|
| 0.1.x   | yes |
| < 0.1   | no  |

## Reporting a Vulnerability

**Please do not open a public issue for a security problem.**

Use GitHub's private reporting form:

1. Go to <https://github.com/61321001/waxgraph/security/advisories/new>
2. Describe the issue, its impact, and a minimal reproduction. Use `examples/demo-vault` or a synthetic vault — never a real personal vault.
3. Include the output of `waxgraph --version` plus your Python and OS versions if you can.

If the form is unavailable (for example on a fork, or before the setting is enabled), open a public issue containing **only** the sentence "Security issue — please contact me privately" and no technical detail, and a maintainer will reach out.

### What to expect

- **Acknowledgement** within about 3 business days
- **Triage and severity assessment** within about 7 days
- A fix, a mitigation, or a documented "won't fix" with reasoning
- Credit in the release notes, unless you prefer to stay anonymous

This is a volunteer-maintained project, so these are best-effort targets rather than contractual SLAs.

## Threat Model and Scope

WaxGraph runs **locally** against a vault the user owns. It has no server component, opens no network listeners, and makes no outbound calls unless you explicitly opt into a remote embedding backend (`--embedder ollama` or `--embedder openai`).

### In scope

| Area | Example concern |
|---|---|
| **Vault scanning** | A crafted vault escaping its root: path traversal via `../` in Markdown links, symlink or junction escape, reading files outside the scan root |
| **HTML output** | Script injection into the generated `honeycomb_map.html` or `_maps/` pages through note titles, aliases, tags, or folder names. The map is meant to be opened locally, but people do share it |
| **SQLite layer** | SQL injection through node labels, paths, or query strings reaching `graph.py` and `sleep.py` |
| **MCP server** | Crafted JSON-RPC input causing code execution, unbounded resource use, or escaping the configured `--db` / `--vault` paths |
| **YAML frontmatter** | Malicious frontmatter triggering unsafe deserialization or arbitrary file access during `build` |
| **Backup and sleep** | A crafted state directory causing writes outside `.waxgraph/`, or a backup routine overwriting unrelated files |

### Out of scope

- **The content of your own notes.** WaxGraph treats note text as data. If a note contains instructions aimed at an LLM agent that reads it later, that is prompt injection inside *your* corpus — see the note below.
- **Third-party providers.** Ollama, OpenAI-compatible endpoints, and any model you point at are outside our control.
- **Running against a vault you do not trust.** Scanning an untrusted vault is equivalent to opening untrusted documents; sandbox it yourself.
- **Local privilege boundaries you have already crossed.** `--db` and `--vault` are user-supplied paths by design; being able to write to a path you named is not a vulnerability.
- **Denial of service against yourself**, such as scanning a multi-gigabyte vault on a small machine.

### A note on prompt injection

WaxGraph deliberately does **not** execute, evaluate, or follow instructions found inside notes. It tokenizes them, indexes them, and hands excerpts back to whatever agent you connected over MCP. If you connect an agent that acts on note content, that trust decision is yours: keep write-capable tools away from corpora you did not author, and prefer `wax_sleep` with `dry_run: true` until you trust the pipeline.

## Safe Harbor

We will not pursue or support legal action against researchers who:

- Make a good-faith effort to avoid privacy violations, data destruction, and service interruption
- Only interact with accounts and vaults they own, or have explicit permission to test
- Report findings privately and give us reasonable time to fix before public disclosure

## Disclosure Policy

We follow coordinated disclosure: we agree on a disclosure date with you, publish a GitHub Security Advisory, and credit you in the release notes. If a fix is not feasible, we publish the advisory with mitigation guidance instead of staying silent.
