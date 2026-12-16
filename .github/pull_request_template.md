## What does this PR do? / 这个 PR 做了什么？

<!-- One or two sentences. Link the issue it closes, e.g. "Closes #12". -->
<!-- 一两句话说明，并关联它关闭的 issue，例如 "Closes #12"。 -->

## Type of change / 变更类型

- [ ] Bug fix / 缺陷修复
- [ ] New feature / 新功能（向量后端、命令、MCP 工具、拓扑指标）
- [ ] Documentation / 文档
- [ ] Refactor or performance / 重构或性能（无行为变化）
- [ ] CI or tooling / CI 与工具链

## Non-negotiable ground rules / 不可妥协的底线

- [ ] **No source mutation. / 不改动源文件。** This change never writes to a user's vault; all derived state goes to `.waxgraph/` or an explicit `--out` / `--db` path.
- [ ] **No private data. / 无隐私数据。** No personal notes, tokens, internal hostnames, or real vault contents in code, tests, docs, or fixtures.
- [ ] **Dependency discipline. / 依赖纪律。** `graph.py`, `sleep.py`, and `mcp_server.py` stay pure stdlib; `topology.py` and `embeddings.py` may use NumPy only.
- [ ] **Deterministic offline default. / 默认离线确定性。** The `tfidf` path still works with no network and no API key.
- [ ] **Bilingual docs. / 文档双语。** If user-facing text changed, both the English and the `*.zh-CN` version were updated, and cross-links point to the same language.

## How was this verified? / 如何验证？

<!-- Paste the commands you ran and their key output. / 贴出你执行的命令与关键输出。 -->

```bash
python tools/privacy_scan.py
python -m unittest discover -s tests -v
waxgraph scan examples/demo-vault --out .tmp-out
```

## Checklist / 检查清单

- [ ] Added or updated a test that fails without this change / 新增或更新了在缺少本变更时会失败的测试
- [ ] Updated both `README.md` (Chinese, primary) and `README.en.md` (English, secondary) if user-facing behavior changed / 若影响用户可见行为，中文主 README 与英文 README 均已更新
- [ ] Updated both `docs/architecture.md` and `docs/architecture.zh-CN.md` if a method or data flow changed / 若涉及方法或数据流，两份架构文档均已更新
- [ ] No new `ResourceWarning`s under `python -W error::ResourceWarning -m unittest` / 无新增 ResourceWarning
