[English](mcp-integration.md) · **简体中文**

# MCP 接入指南

MCP 可以理解为“让 AI 助手调用外部工具”的统一插头。WaxGraph 自带一个小型 MCP 服务（命令 `waxgraph serve --db <数据库路径>`），只用 Python 标准库，不需要额外安装依赖包。

## 1. 先建好可以搜索的知识库

```bash
waxgraph build /path/to/your/vault
# 生成 /path/to/your/vault/.waxgraph/waxgraph.db + honeycomb_map.html + diagnosis.md
```

`--foundation-categories <分类,...>` 是可选项：把某些文件夹/分类当“基础理论资料”。搜索时先给正在用的实战笔记，最多再补 3 条理论。不传时就只给一份排序，任何 Markdown 笔记库不用做任何设置都能直接用。

## 2. 把服务加到支持 MCP 的 AI 助手里

按 [JetBrains 2026 开发者生态调查](https://blog.jetbrains.com/research/2026/08/ai-coding-agent-adoption-2026/)，专业开发者工作中使用率靠前的 AI 编程工具包括 Claude Code（39%）、GitHub Copilot（21%）、OpenAI Codex（16%）、Cursor（12%）与 OpenCode（7%）。下面给出它们的配置示例；请把 `/path/to/your/vault` 换成你的笔记库路径，先执行上一节的 `build`。

### Claude Code（`.mcp.json`）与 Cursor（`.cursor/mcp.json`）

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

### GitHub Copilot（VS Code 的 `.vscode/mcp.json`）

```json
{
  "servers": {
    "waxgraph": {
      "type": "stdio",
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

### Codex（`~/.codex/config.toml`）

```toml
[mcp_servers.waxgraph]
command = "waxgraph"
args = [
  "serve",
  "--db", "/path/to/your/vault/.waxgraph/waxgraph.db",
  "--vault", "/path/to/your/vault"
]
```

### OpenCode（`opencode.json`）

```json
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "servers": {
      "waxgraph": {
        "type": "local",
        "command": ["waxgraph", "serve", "--db", "/path/to/your/vault/.waxgraph/waxgraph.db", "--vault", "/path/to/your/vault"]
      }
    }
  }
}
```

> OpenCode 的配置层级在不同大版本中有变化；如果使用的是旧版本，请按对应版本的 MCP 文档调整这一节。

### 其他客户端

**Windsurf** 在 `~/.codeium/windsurf/mcp_config.json` 中使用与 Claude Code / Cursor 相同的 `mcpServers` 结构。**DeepSeek Harness** 在 `cordis.patch.yml` 中配置：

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

## 3. 给 AI 助手的 5 个工具

`waxgraph serve` **默认只读**：只开放“搜索”“看相邻笔记”“看整体状态”三个工具，不会改动任何数据。在上面配置的 `args` 里加 `--allow-write`，才会开放两个写工具。请先取得真人同意再调用写工具；服务端没法确认“真人是否同意过”，`actor` 只是调用者自报的名字，不是登录认证。**通过 MCP 记录的反馈一律是 Agent 信号**：只会轻微加减权重，不会把 `hypothesis` 晋升为 `verified`，也不会撤回已验证关联；人的裁决在本地 workbench（`waxgraph init`）里完成，规则详见 [`data-model.md`](data-model.md)。

| 工具 | 读 / 写 | 通俗说明 |
|---|---|---|
| `wax_search` | 读（并记一条搜索日志） | 按关键词和内容找相关笔记，再顺着链接往外找。默认一份排序；指定基础理论分类后，先给实战笔记，最多再补 3 条理论 |
| `wax_neighbors` | 读 | 看某篇笔记或某个概念周围的关联、强弱，以及“活跃 / 常用 / 沉淀”等状态 |
| `wax_status` | 读 | 看知识库整体状态：笔记和关联的数量、四类圈层的分布、最活跃的笔记、还有哪些关联待确认 |
| `wax_feedback` | 写（需加 `--allow-write`） | 对一条关联投“有用”或“不对”。同一个人反复投“有用”只算一次；请提供谁（`actor`）、依据（`evidence`）和可选的防重复编号（`idem_key`）。MCP 端只算 Agent 票：加权/降权、不晋升、不撤回；人类裁决在 workbench |
| `wax_sleep` | 写（需加 `--allow-write`）/ 可预览 | 做一次自动整理：先备份，再让不常用的关联变弱、清理过期猜想、把相关内容重新接起来。默认 `dry_run: true` 只预览、不改数据 |

## 4. 相关文档

- [WaxGraph 是怎么设计的](architecture.zh-CN.md) —— 常见名词的人话解释，以及它们对应哪段代码
- [《背后的理论》长文](theory.zh-CN.md) —— 每个设计抉择背后的理由（开头有通俗速览）
- [参与贡献](../CONTRIBUTING.zh-CN.md) —— 想改代码或接入新的文本表示方式
