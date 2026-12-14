[English](CONTRIBUTING.md) · **简体中文**

# 参与贡献 WaxGraph

感谢你愿意改进 WaxGraph！任何形式的贡献都欢迎——缺陷报告、文档、新的向量后端、拓扑算法改进，以及 MCP 客户端配置示例。

## 快速开始

```bash
git clone https://github.com/61321001/waxgraph.git
cd waxgraph
pip install -e .
python -m unittest discover -s tests -v
```

## 四条不可妥协的底线

1. **绝不改动用户的源笔记**：任何时候都不要写入用户的 vault；所有派生内容只能落在 `.waxgraph/` 或你显式指定的 `--out` / `--db` 路径。
2. **隐私与安全**：绝不提交个人数据、内网主机名、令牌或个人知识库内容。`tools/privacy_scan.py` 在 CI 中运行，必须报告 0 命中。
3. **核心零依赖**：`graph.py`、`sleep.py`、`mcp_server.py` 必须保持纯 Python 标准库；`topology.py` 与 `embeddings.py` 只允许用 NumPy；更重的东西一律放进可选的 extras。
4. **确定性且离线**：默认结果必须在无网络环境下可复现；神经向量后端一律是可选增强。

## 行为准则与安全

参与本项目即表示你同意遵守[行为准则](CODE_OF_CONDUCT.zh-CN.md)。请特别注意他人的数据：缺陷报告与截图必须使用 `examples/demo-vault` 或合成复现。

**不要**为安全漏洞开公开 issue——请按[安全策略](SECURITY.zh-CN.md)走私密上报渠道。

## 如何新增一个向量后端

1. 在 `src/waxgraph/embeddings.py` 中实现 `embed_<backend>(docs, ...) -> (np.ndarray, dict)`，返回 L2 归一化的 float32 向量。
2. 在 `compute_embeddings` 中注册它，并在 `cli.py` 的参数候选中加上它。
3. 在 `tests/test_end_to_end.py` 里加一个合成知识库测试，证明该后端不可用时会优雅降级。

## 提交 issue

请附上：操作系统、Python 版本、`waxgraph --version`、你执行的命令，以及 `diagnosis.md` 的首行（含生成时间、笔记数、向量后端）。**绝不要粘贴真实 vault 内容**——用 `examples/demo-vault` 复现即可。

## 许可证

提交贡献即表示你同意以 MIT 许可证授权你的贡献。
