**English** · [简体中文](CONTRIBUTING.zh-CN.md)

# Contributing to WaxGraph

Thanks for your interest in improving WaxGraph! Contributions of all kinds are welcome — bug reports, documentation, new embedding backends, mathematical topology improvements, and MCP client examples.

## Getting Started

```bash
git clone https://github.com/61321001/waxgraph.git
cd waxgraph
pip install -e .
python -m unittest discover -s tests -v
```

## Ground Rules (Non-Negotiable)

1. **Zero mutation of source notes**: never write to the user's vault; everything derived goes into `.waxgraph/` or an explicit `--out/--db` path.
2. **Privacy & security**: never commit private data, internal hostnames, tokens, or personal knowledge-base content. `tools/privacy_scan.py` runs in CI and must report zero findings.
3. **Zero-dependency core**: `graph.py`, `sleep.py`, and `mcp_server.py` must remain pure Python stdlib; `topology.py` and `embeddings.py` may only use NumPy; anything heavier belongs in an optional extra.
4. **Deterministic and offline**: default results must be reproducible without network access; neural embedding backends are opt-in.

## Code of Conduct and Security

By participating you agree to the [Code of Conduct](CODE_OF_CONDUCT.md). Please be especially careful with other people's data: bug reports and screenshots must use `examples/demo-vault` or a synthetic reproduction.

Do **not** open a public issue for a vulnerability — follow [SECURITY.md](SECURITY.md) and use the private reporting form.

## How to Add an Embedding Backend

1. Implement `embed_<backend>(docs, ...) -> (np.ndarray, dict)` in `src/waxgraph/embeddings.py` returning L2-normalized float32 vectors.
2. Register it in `compute_embeddings` and in the `cli.py` argument choices.
3. Add a synthetic-vault unit test in `tests/test_end_to_end.py` proving it falls back gracefully when the backend is unavailable.

## Reporting Issues

Please include: OS, Python version, `waxgraph --version`, the command you ran, and the `diagnosis.md` header line (Generated/Notes/Embedder). Never paste your real vault contents — use `examples/demo-vault` to reproduce.

## License

By contributing, you agree that your contributions will be licensed under the MIT License.
