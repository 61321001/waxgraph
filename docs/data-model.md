# WaxGraph 数据模型与投票规则（一页）

> M0 版本。只讲四个概念、两个入口、一条边界。

## 1. 四个概念

```
Markdown 文件（唯一事实来源，永远只读）
        │  scan / build
        ▼
  nodes ──edges──▶ nodes          （派生层：可重建的 SQLite 图谱）
        │
   retrieval_log / feedback_events（观测与反馈账本）
```

| 概念 | 含义 | 备注 |
|---|---|---|
| **nodes** | 笔记或概念/实体节点。doc 节点带 `doc_path`（相对 vault 路径） | 由扫描/构建生成；workbench 不改原文件 |
| **edges** | 两类关联：显式链接 / 语义隐桥 / 实体提及等；带 `source_kind`、`weight`、`status`、`provenance_path` | 检索的 PPR 只用已验证边 |
| **status** | `verified`（已验证）/ `hypothesis`（待确认）/ `expired`（过期）/ `retracted`（被撤回） | 只有**人类 Web 票**能晋升为 verified，或使已验证边撤回；MCP Agent 票不能 |
| **ring** | `brood` / `pollen` / `honey` / `honey_distill` 同心三环（活跃 → 常用 → 沉淀 → 蒸馏） | 能量衰减与迁移由 NREM 代谢（M0 前已存在） |

检索记录的 `retrieval_id` 指 `retrieval_log.id`；workbench「问」的每条答案带出处片段（原文件截取）与 `retrieval_id`，待确认关联单独列出并带 `status=hypothesis`，**不参与当前排序**。

## 2. 两个入口，一套核心操作

| 入口 | 谁在用 | 身份与权限 |
|---|---|---|
| **本地 workbench**（`waxgraph init` 启动，仅 127.0.0.1） | 人类审阅者 | 需要 `X-Wax-Token`（或 `?token=`）；写操作还需 `--allow-write` 与 Host/Origin 校验；`via="web"` |
| **MCP stdio**（`waxgraph serve`，默认只读） | Agent（Claude/Cursor/DSH 等） | 写工具需 `--allow-write` 且先取得真人确认；`via="mcp"` |

CLI / MCP / workbench 全部调用 `waxgraph.core` 的同一组操作（`op_search` / `op_neighbors` / `op_status` / `op_feedback` / `op_sleep`），不允许第二条写路径。

## 3. 人类票 vs Agent 票（安全边界）

`waxgraph.json`：

```json
{
  "human_actors": ["你的名字"],
  "web_token_hex": "<ensure_config 首次生成 32 bytes hex>",
  "...": "其余代谢配置"
}
```

`feedback_events` 新增 `via` 列（旧库首次写入时 `ALTER TABLE` 幂等迁移）：

| 入口 | `via` | 计票规则 |
|---|---|---|
| workbench（`POST /api/feedback`） | `web` | `actor` 必须在 `human_actors` 才允许；`accepted` → `verified_count += 1`（仅 hypothesis 达到阈值 2 时晋升 verified），`rejected` → 待审置 `expired` / 已验证置 `retracted` 并写入 `rejected_edges` 记忆 |
| MCP `wax_feedback`（以及默认 API 调用） | `mcp` | **任何 actor 名都只算 Agent 票**（即使名字在 `human_actors` 里）：`accepted` → 权重 +0.05、`activation_count += 1`，**不碰 `verified_count`、不晋升**；`rejected` → 仅权重减半、状态不变、不写 `rejected_edges` |
| CLI `waxgraph feedback` | 默认 `mcp`；显式 `--via web --actor <已登记名字>` 才是人票 | 同上 |

补充规则：

- 同一 `(edge_id, verdict, actor, via)` 只计一次；`idem_key` 幂等；重复返回 `already_recorded` / `duplicate_ignored`。
- 证据 `evidence` 可选但强烈建议填写；记录在 `feedback_events` 中供审计。
- `record_feedback` 遇到 SQLite 忙 / 乐观锁冲突时**最多重试一次**（失败不重复计票）。
- **发布/信任线**：在没有人类审批时，Agent 无法让任何一条边 `hypothesis → verified`，也无法代为撤回已验证边。

## 4. 本地 workbench 安全约定（M0）

- 仅绑定 `127.0.0.1`；校验 `Host` 为 `127.0.0.1:<port>` / `localhost:<port>`（防 DNS rebinding）。
- `POST /api/feedback` 另校验 `Origin`（若存在）与 `X-Wax-Token`；不满足一律 403；无 `--allow-write` 时写接口不可用。
- 不提供修改/删除原笔记的接口；`/api/note` 只读且限制在 vault 目录内（路径穿越返回 404）。
- workbench 不对外联网、不收集遥测。
