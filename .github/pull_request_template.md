## What does this PR do?

<!-- One or two sentences. Link the issue it closes, e.g. "Closes #12". -->

## Type of change

- [ ] Bug fix
- [ ] New feature (embedding backend, CLI command, MCP tool, topology metric)
- [ ] Documentation
- [ ] Refactor / performance (no behavior change)
- [ ] CI / tooling

## Non-negotiable ground rules

- [ ] **No source mutation.** This change never writes to a user's vault; all derived state goes to `.waxgraph/` or an explicit `--out` / `--db` path.
- [ ] **No private data.** No personal notes, tokens, internal hostnames, or real vault contents in code, tests, docs, or fixtures.
- [ ] **Dependency discipline.** `graph.py`, `sleep.py`, and `mcp_server.py` stay pure stdlib; `topology.py` and `embeddings.py` may use NumPy only.
- [ ] **Deterministic offline default.** The `tfidf` path still works with no network and no API key.

## How was this verified?

<!-- Paste the commands you ran and their key output. -->

```bash
python tools/privacy_scan.py
python -m unittest discover -s tests -v
waxgraph scan examples/demo-vault --out .tmp-out
```

## Checklist

- [ ] Added or updated a test that fails without this change
- [ ] Updated `README.md` and `README.zh-CN.md` if user-facing behavior changed
- [ ] Updated `docs/architecture.md` if a mathematical method or data flow changed
- [ ] No new `ResourceWarning`s under `python -W error::ResourceWarning -m unittest`
