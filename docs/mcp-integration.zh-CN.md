[English](mcp-integration.md) · **简体中文**

# MCP 接入指南

WaxGraph 自带一个**纯标准库 MCP 服务**（`waxgraph serve --db <路径>`），通过 `stdio` 讲 JSON-RPC 2.0——不需要任何额外依赖包。

## 1. 先构建你的知识库图谱

```bash
waxgraph build /path/to/your/vault
# 生成 /path/to/your/vault/.waxgraph/waxgraph.db + honeycomb_map.html + diagnosis.md
```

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

## 3. 对外暴露的 7 个 MCP 工具

| 工具 | 读/写 | 作用 |
|---|---|---|
| `wax_search` | 读（并记日志） | FTS5 BM25 + 名称 RRF 混合种子 → 分区个性化 PageRank（主区 + 最多 3 条理论辅区） |
| `wax_timeline` | 读（并记日志） | 双时态事实回放，明确标出 `VERIFIED`、`SUPERSEDED（superseded_by #id）`、`RETRACTED` |
| `wax_facts` | 读 | 事实层查询：带出处的活跃事实、`as_of` 历史回放、取代状态、完整性问题与同主题冲突（需启动时带 `--vault`） |
| `wax_neighbors` | 读 | 检视任意笔记/实体的五维信息素（`ring/energy/info_gain/tension/curvature`）及其邻居 |
| `wax_status` | 读 | 实时蜂巢脉搏：节点/边数量、三环分布、能量最高的节点、待验证猜想边 |
| `wax_feedback` | 写 | 验证门控赫布反馈（`accepted` 达阈值即晋升；`rejected` 立即过期并永久记住） |
| `wax_sleep` | 写 / 干跑 | 触发 NREM 巩固（默认 `dry_run: true`，安全预览） |

## 4. 用纯 Markdown 的 frontmatter 声明双时态事实

任意 Markdown 文件都可以在 YAML frontmatter 里直接声明双时态事实与替代链：

```yaml
---
title: 限流策略更新（2026-04）
category: projects
ring: brood
created: 2026-04-01
facts:
  - key: rate-limit-2026-04
    topic: 免费额度限流
    text: 自 2026-04-01 起，免费额度由每分钟 100 次调整为每分钟 60 次。
    valid_from: 2026-04-01
    status: verified
    supersedes: rate-limit-2026-01
---
```

`waxgraph build` 运行时，旧的 `rate-limit-2026-01` 事实会被自动标为 `superseded`，`superseded_by` 指向新的那条边，从 `wax_search` 的结果中被过滤掉，并在 `wax_timeline` 中按时间顺序展示。

## 5. 相关文档

- [架构与理论基础](architecture.zh-CN.md) —— 数学支柱与代码的对应关系
- [《背后的理论》长文](theory.zh-CN.md) —— 为什么分区检索、为什么必须双时态
- [贡献指南](../CONTRIBUTING.zh-CN.md) —— 想加一个新的向量后端怎么改
