**English** · [简体中文](CONTRIBUTING.zh-CN.md)

# Contributing to WaxGraph

Thanks for your interest in improving WaxGraph! Contributions of all kinds are welcome — bug reports, documentation, new ways to turn text into numbers (embedding backends), improvements to the grouping algorithms, and MCP client examples.

## Getting Started

```bash
git clone https://github.com/61321001/waxgraph.git
cd waxgraph
pip install -e .
python -m unittest discover -s tests -v
```

## Ground Rules (Non-Negotiable)

1. **Never change source notes**: never write to the user's note folder; everything else goes into `.waxgraph/` or an explicit `--out/--db` path.
2. **Privacy & security**: never commit private data, internal hostnames, tokens, or personal knowledge-base content. `tools/privacy_scan.py` runs in CI and must report zero findings.
3. **Zero-dependency core**: `graph.py`, `sleep.py`, and `mcp_server.py` must remain pure Python stdlib; `topology.py` and `embeddings.py` may only use NumPy; anything heavier belongs in an optional extra.
4. **Repeatable and offline**: defaults must give the same result without network access; anything that needs a network or a downloaded model is opt-in.

## Code of Conduct and Security

By participating you agree to the [Code of Conduct](CODE_OF_CONDUCT.md). Please be especially careful with other people's data: bug reports and screenshots must use `examples/demo-vault` or a synthetic reproduction.

Do **not** open a public issue for a vulnerability — follow [SECURITY.md](SECURITY.md) and use the private reporting form.

## How to add a way to turn text into numbers (embedding backend)

1. Implement `embed_<backend>(docs, ...) -> (np.ndarray, dict)` in `src/waxgraph/embeddings.py`: return one number list per note, all the same length (L2-normalized), as float32.
2. Register it in `compute_embeddings` and add its name to the `cli.py` argument choices.
3. Add a test with synthetic notes in `tests/test_end_to_end.py`: when the backend is unavailable, the program should fail clearly or fall back, not silently return wrong results.

## Reporting Issues

Please include: OS, Python version, `waxgraph --version`, the command you ran, and the first line of `diagnosis.md` (generated time, note count, text representation). Never paste your real notes — use `examples/demo-vault` to reproduce.

## License

By contributing, you agree that your contributions will be licensed under the MIT License.
