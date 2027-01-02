# WaxGraph 路线图与里程碑

版本：v1.2（2027-01-02；基于 v1.1 的维护修订）  
制定：WaxGraph 维护者与评审对账合稿（三轮讨论收敛）  
当前进度：M0 已合并 main（v0.3.0，PR #1，CI 全绿）；M1 实现完成待验收（v0.4.0，分支 m1-metabolism，115 passed）；发布由维护者确认

## 定位（北极星）

开源 WaxGraph = **「AI 可以提建议但不能改事实」的本地图谱**。

用户、Agent、WaxGraph 三方交互：Agent 经 MCP / 内置 BYOK 提建议，用户经本地 workbench 审阅确认，两条边共享同一张图和同一套 core 操作。

**v1.0 双验收线**

1. **有用线**：安装 → 问（带出处）→ propose → 审 → 蒸馏 → 人工确认沉淀，全程无需读源码。
2. **可信线**：Agent 在没有人类审批的情况下，无法让任何一条边从 `hypothesis` 变成 `verified`（也不能代为撤回）。

## 设计原则

1. 里程碑以「用户可感知的价值交付」为单位，不以模块为单位。
2. **不绑日历日期**，只标工作量（人日，乐观/现实两档）与依赖，适配业余维护节奏；若需要日历承诺，按现实档换算。
3. 零 LLM 必须是**完整可用层**，不是残缺模式；BYOK 合成答放 M1。
4. 依赖保持 NumPy only；无 web 框架、无 Node/SPA 构建链（stdlib `http.server` + 单文件 HTML）；`nodes` / `edges` 核心 schema 零变更。
5. 公开 fixture 语料验收，不以维护者的私有知识库为基准；维护者的真实库只是 dogfood 实例，特化配置只进 config。
6. 写默认只读、显式开启；原始笔记只读；AI 只提案，人确认；MCP Agent 票只加权、永不晋升。
7. 所有 commit 留本地分支，**push 前须维护者确认**。

## 三方入口映射（新增 / 流转 / 沉淀）

| 环节 | 入口 / 机制 | 版本 |
|---|---|---|
| **读与流转** | 「问」：只读检索 + 带出处答案卡 + hypothesis/verified 标记 + 有用/没用；BYOK 合成答（引用可回链） | M0（零 LLM）/ M1（BYOK） |
| **审核判决** | 「审」：hypothesis 队列（Web）；人票计入 verified，MCP Agent 票只加权、永不晋升 | M0 |
| **新增** | `wax init` 建库 / 打印 MCP 配置；`wax_propose`（Agent 提交主张+证据，强制 hypothesis）+ capture inbox | M0 / M2 |
| **沉淀** | 每周蒸馏卡 → 人工确认 claim + 变更日志 + 每周复盘 + 缺口问题 | M1 → M3 |
| **入口形态** | 本地单栏 workbench（`wax init` 启动）：问、审、看；外部 Agent 经 MCP 接入 | M0 起 |

## 里程碑总览

| 里程碑 | 版本 | 主题 | 人日（乐观–现实） |
|---|---|---|---|
| M0 | v0.3 | 入口与地基 + 问 | 8.5–16 |
| M1 | v0.4 | 代谢可见 | 4.5–9 |
| M2 | v0.5 | 捕获闭环 | 2.5–6 |
| M3 | v0.6 | 沉淀闭环 | 3.5–7 |
| M4 | v1.0 | 公开发布 | 4–9 |
| 合计 | | | **23–47** |

每周 1–2 人日：乐观约 4 个月，现实约 9–11 个月。

---

## M0 · v0.3 · 入口与地基 + 问（8.5–16 人日）

**主题**：让陌生人 5 分钟内问得到、审得了、连得上 Agent。

**范围**

- core 层抽取：CLI / MCP / workbench 共用同一套操作；`mcp_server.handle_request` 保留 re-export 向后兼容。
- `waxgraph init`：扫描 → build（已存在则复用并保留反馈状态）→ 本地 workbench URL + MCP 配置片段；embedder 探测（ollama/openai 环境变量，否则 tfidf 并明确提示）。
- workbench 首版（stdlib `http.server` + 单文件 HTML，仅 127.0.0.1）：
  - **问**：只读检索 + 带出处答案卡（原文片段）、hypothesis 标记、检索 footer 的 `retrieval_id`；
  - **审**：待审 hypothesis 队列（接受/拒绝）；仅 `human_actors` 中的 Web 人票计入 verified；
  - **看**：现有六边形地图静态页 + 脉搏/统计。
- actor 认证：`waxgraph.json` 增加 `human_actors`、`web_token_hex`（`ensure_config` 生成）；`record_feedback(via="mcp"|"web")`；`feedback_events.via` 幂等迁移；MCP 任何 actor 均视为 Agent 票（+0.05 权重、不碰 verified_count，拒绝只降权不撤回）。
- search 暴露 hypothesis 关联与 `retrieval_id`；答案卡「有用/没用」走同一条人票通道。
- SQLite：显式 `busy_timeout`、CAS 冲突单次重试、并发冒烟测试。
- 文档门面：本路线图、`docs/data-model.md`、README workbench 入口与截图位、demo-vault 保证 ≥3 条待审关联、CI 增加 `init --non-interactive` 冒烟。
- dogfood 切换：M0 结束前冻结旧实验图谱引擎的分叉，NREM 切到上游 sleep（既有向量索引保留为种子）。

**硬门槛**

1. 公开 fixture **10 题固定问题集 top-3 命中 ≥7，其中中文题 ≥5**（见 `benchmarks/m0_retrieval_questions.json`）。
2. 新用户 5 分钟主路径：安装 → init → 问（≥1 条带出处）→ 审一条 → 看到地图。
3. **换 3 个 MCP actor 名刷票，verified_count 恒不涨**；Web 端非 `human_actors` 一律拒绝；Agent 拒绝不能 expire/retract。
4. 参考机（4 核/16GB）**1,000 文件 build <60s、零 LLM 首答 <2s**。
5. 81+ 既有测试全绿 + 新增迁移/并发/安全/检索回归测试 + CI 冒烟绿。
6. 本地 token + Host/Origin 校验；写默认只读，显式 `--allow-write`；无 Node/SPA 构建链。

---

## M1 · v0.4 · 代谢可见（4.5–9 人日）

**主题**：用户第一次看见库「活着」——蒸馏环产出；内置 BYOK 带引用作答。

- `distill_step` 周蒸馏卡（0-LLM 抽取式：title + 首段 + Top-K BM25 命中句按 category 聚类）；`source_kind='distill'`；`distill_backend` 三档（extractive / ollama / openai）。
- workbench：地图按需渲染 + 周蒸馏卡（含「已人工看过」标记 → `distill_reviewed_by_human`，挂 `retrieval_id`）。
- NREM 显式触发：`wax sleep` + Web「Sleep now」；蒸馏卡物化到 vault（默认关，需显式开启）。
- BYOK 合成答：单一 OpenAI-compatible 适配（OpenAI/DeepSeek/Ollama/LM Studio/vLLM）；每条引用可点击回链；无 key 时零 LLM 路径不降级。
- **curvature 已定案：诚实降级为 4D**（2027-01-02；`ring` / `energy` / `info_gain` / `tension` 为默认信号；`curvature` 不再作为默认信号，未来重算仅作独立分支实验，不进 v1.0 承诺）。

**硬门槛**：每张蒸馏卡 `related_to` 指回 ≥2 个源节点；周报 4 数字可读；BYOK 引用可回链且零 LLM 路径不降级。

---

## M2 · v0.5 · 捕获闭环（2.5–6 人日）

**主题**：聊天里的洞见不丢；Agent 写入经过人确认。

- `wax_propose`（自由文本，客户端 Agent 结构化，evidence 必填，强制 hypothesis）；capture inbox（Agent 投递流水 = 待审列表）。
- vault schema 迁移/备份（beta 用户升级不坏库）。
- Web 与 MCP 走同一条「提案 → 确认 → diff → 撤销」写路径（actor 认证已在 M0 就位）。

**硬门槛**：主张 → 待审 → 人批准 → verified 全链路；备份恢复演练成功；Linux/macOS/Windows 三 OS CI 矩阵（中文文件名/路径 + GBK 控制台）自此常绿。

---

## M3 · v0.6 · 沉淀闭环（3.5–7 人日）

**主题**：从「存」到「学」；只记人确认的认知变化。

- ingest 增量化（mtime/sha256 对比，不再每次全库扫描）。
- NREM 自动触发（默认关；分批 + 备份节流）。
- `wax_mark`：有用/没用带符号收割（useless 命中不 boost 甚至衰减）。
- **人工确认的 claim–证据–置信度–变更日志；每周复盘 + 缺口问题**；`review_due` 弱信号复习调度移出 1.0（进 1.x 备选池）。

**硬门槛**：每条 claim 变更日志含证据链接；每周复盘产出缺口清单进 backlog；打 useless 的检索结果 NREM 后能量下降；大 vault 增量 ingest 不再全库扫描。

---

## M4 · v1.0 · 公开发布（4–9 人日）

**主题**：面向公众的 1.0。

- 文档完备（quickstart、data-model、架构、教程、隐私）；4D 信号文档化（curvature 已于 v1.2 定案降级）；PyPI 稳定版；CHANGELOG/版本策略。
- 外部 beta cohort 自 M1 起招募，M4 只验收存量 cohort。

**硬门槛**：**5 名外部用户完成首启、≥2 人一周内回访、首启成功率 ≥80%**；公开 fixture 全绿；双验收线（有用线已改写为「安装 → 问 → propose → 审 → 蒸馏 → 人工确认沉淀」；可信线：无人类审批的 Agent 无法让任何边 hypothesis→verified，也不能代为撤回）。

---

## 关键依赖与风险

1. **检索质量是全局单点**：tfidf 中文弱 + 新文档无边 PPR 排不上；BM25 混合 + 可插拔向量后端必须进 M0/M1，不能推到 1.0 后。
2. **单一写者契约**：workbench 常驻与 CLI 并发写同一 SQLite；WAL + busy_timeout + CAS 重试 + 并发冒烟测试。
3. **schema 版本 + 迁移 + 旧库自动备份**：beta 用户升级不坏库。
4. **dogfood 切换点**：M0 末冻结旧实验图谱引擎的分叉，NREM 切上游 sleep，既有向量索引保留为种子；否则 M2 的「双 dogfood」验收的是两套东西。
5. **Windows 编码**：不只路径；GBK 控制台与中文文件名需冒烟测试。
6. **公开 fixture 供给**：1,093 条历史检索 + 615 条反馈脱敏后作 fixture 问题集/反馈语料（由评审侧交付）。

## 流程与验收纪律

- 维护者 A：代码、测试、文档、发布；维护者 B：产品评审、dogfood、验收核验（不直改代码）；开源用户：issue/PR。
- 每个里程碑以公开 fixture 逐条核对硬门槛；未过门槛不带病进入下一阶段。
- 代码全部留本地分支，push 前须维护者确认；完成后产出验收报告。

## 变更记录

- **v1.2（2027-01-02）**：M0 经评审通过（98 passed；检索基线 9/10；1,000 文件 init 10.73s / 首答 0.069s；隐私扫描 0）；curvature 二选一定案为诚实降级 4D；M4「curvature 落地」改为「4D 信号文档化」。
- **v1.1（2026-12-30）**：对账定稿（已批准）。以五阶段人日版为底；「问」并入 M0；actor 认证提前到 M0；`review_due` 移出 1.0；合并检索回归/性能/安全/外部用户门槛；1.0 有用线改写为 问→propose→审→蒸馏→人工确认沉淀。
- **v1.0（2026-12-30）**：评审侧五阶段人日初稿（M0–M4，20/41 人日）。
