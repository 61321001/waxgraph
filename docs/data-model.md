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

## 5. M1 周蒸馏卡（distill）

`sleep.distill_step` 是 `nrem` 的组成步骤：**apply 写入、dry-run 只预览**；不新增独立 CLI 命令；`vault_dir` 缺失时返回 `skipped_no_vault` 且不影响 NREM 其余步骤。

**候选与分组**

- 窗口：运行时刻前 7 天（`ts >= now-7d`，含下界）`retrieval_log` 中 `tool='wax_search'` 的命中（解析 `returned_nodes_json`；事件行 `tool='distill_review'` 由该过滤天然排除）。
- 源节点资格：`kind='doc'`、`doc_path IS NOT NULL`、`ring != 'honey_distill'`、源文件可读。
- 按源节点 `category` 分组（空值归 `"未分类"`）；**每组 ≥2 个不同可读源**才产卡，不足则跳过（不产空卡、不报错）。

**卡节点（nodes）**

| 字段 | 值 |
|---|---|
| `id` | `distill:<ISO周 YYYY-Www>:<sha1(group_key UTF-8)[:8]>` |
| `kind` | `doc` |
| `label` | `本周主题卡 · <category> · <YYYY-Www>` |
| `category` | 分组名（空 → `未分类`） |
| `doc_path` | `NULL` |
| `ring` | `honey_distill` |
| `energy` / `info_gain` / `tension` | `0.14` / `0.5` / `0.0` |
| `updated_at` | 当天日期 |

**源边（edges）**

| 字段 | 值 |
|---|---|
| `src` / `dst` | 卡节点 id / 源 doc 节点 id |
| `rel` | `related_to` |
| `source_kind` | `distill` |
| `status` | `verified`（仅表示确定性抽取来源，**不是** Agent 票晋升；不写 `feedback_events`、不改 `verified_count`） |
| `weight` | `1.0` |
| `fact_text` | 该源抽取块（≤2000 字）：首段（去 frontmatter/H1，≤160 字）+ Top-K（`distill_top_k` 默认 5）关键句；非抽取后端为 LLM 要点 |
| `provenance_path` | 源 `doc_path` |

`docs_fts` 为卡节点写入/替换一行：`node_id=card_id`，`title=label`，`body=tokenize(label + 全部 fact_text)`。卡正文由源边 `fact_text` 拼装（不新增独立卡表 / 不改 `nodes`/`edges` 结构）。

**幂等**：同一输入重跑 → 卡 id 集合与源边集合一致、0 新增 0 重复；卡已存在则更新节点/源边并重建 FTS 行。同周内若有新检索命中导致源变化，同周卡更新属预期行为；hash 一致以冻结输入为前提。ISO 周界由运行日期的 `YYYY-Www` 决定，旧周卡保留。

**人工看过（reviewed）**：在 `retrieval_log` 追加事件行 `tool='distill_review'`、`feedback='reviewed'`、`query=<card_id>`、`seed_nodes_json='[]'`、`returned_nodes_json=[card_id]`；行自增 id 即 `retrieval_id`。同卡重复点击幂等（返回既有 retrieval_id）。**仅 Web `human_actors` 通道可写**；MCP 不提供此能力，任何非 Web 路径拒绝。

**物化（默认关）**：`distill_materialize=false` 时不得写 vault；`true` 时写 `<vault>/.waxgraph/distill/<YYYY-Www>.md`（每周 1 个 md，含当周全部卡；front-matter 含 `week` 与每卡 `card_id`/`category`；正文按卡拼装，无运行时间戳；冻结输入下重跑字节一致）。`.waxgraph` 在 scanner 忽略目录内，避免下次 build 重复入图。

**后端**：`distill_backend = extractive | ollama | openai`（默认 `extractive`，离线永远可用）。非抽取后端复用 `llm.py` 对每个源的抽取块做 LLM 压缩；源集合/节点 id/边结构/顺序保持确定性一致。服务不可达、无 key 或返回错误时返回 `status='error'`，不静默降级、不写半成品。

**M1 新增配置键（`waxgraph.json`，`ensure_config` 幂等补齐）**

| key | 默认 | 说明 |
|---|---|---|
| `distill_backend` | `"extractive"` | 见上 |
| `distill_top_k` | `5` | 每源关键句数 |
| `distill_materialize` | `false` | 是否物化到 vault |
| `llm_base_url` | `""` | OpenAI-compatible base URL（含 `/v1`）；空 = LLM 关闭 |
| `llm_model` | `""` | 模型名；空 = LLM 关闭 |
| `llm_api_key_env` | `"OPENAI_API_KEY"` | key 所在环境变量名；空字符串表示本地无 key 服务 |
| `llm_timeout_sec` | `30` | 请求超时 |

## 6. 周报 4 数字（滚动 7 天）

窗口 = `[now-7d, now]`（`ts >= cutoff` 含下界），规则与 `sleep.weekly_numbers` 一致。M1 尚无检索级反馈（`wax_mark` 在 M3），**不提供/不伪造“命中率”**。

| 字段 | 定义 |
|---|---|
| `searches_7d` | `retrieval_log` 中 `tool='wax_search'` 且 ts 在窗口内的行数（所有入口共用） |
| `human_feedback_7d` | `feedback_events` 中 `via='web'` 且 created_at 在窗口内的行数 |
| `nrem_last_at` / `nrem_ran_7d` | `meta.last_nrem_at` + 是否在窗口内跑过（布尔） |
| `distill_cards_total` | `nodes` 中 `kind='doc' AND ring='honey_distill' AND id LIKE 'distill:%'` 的**生成卡**数（手工标 `ring: honey_distill` 的普通笔记不计入） |
| `distill_reviewed_by_human` | 有 `tool='distill_review' AND feedback='reviewed'` 行的生成卡数 |

展示位置：`core.state().weekly`、`GET /api/state.weekly`、`sleep.status_md` 的「本周脉搏」段、workbench「看」页。

## 7. BYOK 带引用合成答（可选）

- 启用条件：`llm_base_url` 与 `llm_model` 均非空；否则 `synthesis=null`、零外呼、M0 检索结果不变。key 只从 `llm_api_key_env` 指定的环境变量读取，不写入 config、不写日志/异常/响应。
- `GET /api/search?q=...` 在 M0 结构化检索结果上增加 `synthesis`（及失败时的 `synthesis_error`）：只把问题 + 本次检索前 N（默认 8）条结果的 title/path/snippet 发送到 `POST {llm_base_url}/chat/completions`；**不发送未检索文档**。
- 服务端引用校验：解析 `[n]`，必须 `n ∈ [1, len(sources)]`、至少 1 条合法引用、0 越界；不满足则 `synthesis=null` + `synthesis_error`（结果卡照常返回）。成功时 `synthesis = {"text", "sources":[{"n","node_id","title","path"}], "model", "mode":"byok"}`。
- workbench 将 `[n]` 渲染为到 `#source-n` 的可点击回链；「查看原文」走 `/api/note`。`llm.py` 仅用 stdlib `urllib`；错误信息脱敏（不含 key/响应体）。
- 五后端 base_url 样例：OpenAI `https://api.openai.com/v1`、DeepSeek `https://api.deepseek.com/v1`、Ollama `http://127.0.0.1:11434/v1`、LM Studio `http://127.0.0.1:1234/v1`、vLLM `http://127.0.0.1:8000/v1`（CI 只用本地桩）。

## 8. NREM 显式触发（Web）与新路由

- `POST /api/sleep`：需 token + Host/Origin + `--allow-write`。默认 `{"dry_run": true}` 仅预览（展示将发生计数与备份说明）；apply 必须 `{"dry_run": false, "confirm": true}`；缺 `confirm` → 400；无写权限 → 403。响应 `{ok, report, backup}`，`report.distill` 为蒸馏步骤结果。执行中 UI 禁用按钮。CLI `waxgraph sleep` 默认仍为 apply（`--dry-run` 显式预览），M1 不改。
- `GET /api/distill`（别名 `GET /api/weekly`）：返回当前/最近周蒸馏卡 `{week, cards:[{card_id,title,category,week,reviewed,reviewed_retrieval_id,sources:[{node_id,title,path,fact_text}]}], weeks, weekly}`。
- `POST /api/distill/review`：body `{card_id, actor}`；仅 Web `human_actors` + `--allow-write`；返回 `{ok, card_id, retrieval_id, reviewed, idempotent}`。
- 所有新 POST 复用 M0 安全矩阵（token、Host/Origin、`--allow-write`、仅 127.0.0.1）；MCP 工具列表不新增写工具。

## 9. 地图按需渲染

- `waxgraph init` / `waxgraph build` 在 state 目录持久化 `analysis.json`；`GET /map` 每次请求优先读取当前 `analysis.json`，用 `cartography.render_honeycomb_html` 渲染（按 mtime/size 缓存）；`analysis.json` 缺失时回退到静态 `honeycomb_map.html`（M0 兼容）。
- `feedback` 不触发 Infomap/SOM 重算（分析期产物）；`analysis` 更新后下一次请求反映。仍为单文件 HTML 模板，无构建链；`/map` 需 token。
