[English](mcp-integration.md) · **简体中文**

# MCP 接入指南

WaxGraph 自带一个**纯标准库 MCP 服务**（`waxgraph serve --db <路径>`），通过 `stdio` 讲 JSON-RPC 2.0——不需要任何额外依赖包。

## 1. 先构建你的知识库图谱

```bash
waxgraph build /path/to/your/vault
# 生成 /path/to/your/vault/.waxgraph/waxgraph.db + honeycomb_map.html + diagnosis.md
```

`--foundation-categories <分类,...>` 是可选项：把这些分类的笔记标为基础理论条目，用于辅区。不传时 `wax_search` 就是单一排序列表——任何 Markdown 库无需任何元数据都能直接用。

## 2. 接入任意兼容 MCP 的智能体

### Claude Code / Cursor / Windsurf（`mcp.json`）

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

### DeepSeek Harness（`cordis.patch.yml`）

```yaml
- id: mcp-manager
  config:
    servers:
      waxgraph:
        transport: stdio
        command: waxgraph
        args:
          - serve
          - --db
          - /path/to/your/vault/.waxgraph/waxgraph.db
          - --vault
          - /path/to/your/vault
```

## 3. 对外暴露的 5 个 MCP 工具

`waxgraph serve` **默认只读**：只暴露 `wax_search`、`wax_neighbors`、`wax_status`。在上面配置的 `args` 里加 `--allow-write` 才会暴露两个写工具。调用写工具前必须先取得真人确认；服务端无法核验“是否已有真人同意”，`actor` 只是调用者自报的标签，不是认证。

| 工具 | 读/写 | 作用 |
|---|---|---|
| `wax_search` | 读（并记日志） | FTS5 BM25 + 名称 RRF 混合种子 → 个性化 PageRank（默认单列，可开启主区 + 最多 3 条基础理论辅区） |
| `wax_neighbors` | 读 | 检视任意笔记/实体的五维信息素（`ring/energy/info_gain/tension/curvature`）及其邻居 |
| `wax_status` | 读 | 实时蜂巢脉搏：节点/边数量、三环分布、能量最高的节点、待验证猜想边 |
| `wax_feedback` | 写（显式开启） | 每位 actor 对每条边只计一次 `accepted`（带 `actor`、`evidence`、可选 `idem_key`）；达到不同 actor 的阈值后才晋升；`rejected` 会过期、撤回或降权 |
| `wax_sleep` | 写（显式开启） / 干跑 | 触发 NREM 巩固（默认 `dry_run: true`，安全预览） |

## 4. 相关文档

- [架构与理论基础](architecture.zh-CN.md) —— 数学支柱与代码的对应关系
- [《背后的理论》长文](theory.zh-CN.md) —— 分区检索为什么这样设计
- [贡献指南](../CONTRIBUTING.zh-CN.md) —— 想加一个新的向量后端怎么改
