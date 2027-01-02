[English](CHANGELOG.md) · **简体中文**

# 更新日志

本文件记录 WaxGraph 所有值得注意的变更。格式遵循
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/)，版本号遵循
[语义化版本](https://semver.org/spec/v2.0.0.html)。

## [0.4.0] - 2027-01-02（M1：代谢可见）

### 新增

- **周蒸馏卡 `distill_step`**（`sleep.nrem` 的组成步骤；apply 写入、dry-run 只预览）：从最近 7 天 `wax_search` 命中笔记中按 `category` 分组，每组 ≥2 个源笔记生成一张卡。卡 = `nodes`（`id=distill:<ISO周>:<category-hash>`、`ring='honey_distill'`、`doc_path=NULL`）+ `edges`（`rel='related_to'`、`source_kind='distill'`、`status='verified'`、`fact_text` 存该源抽取块）+ `docs_fts` 行；不新增独立卡表、不改 `nodes/edges` 结构。
- **workbench「酿」页**：按周展示蒸馏卡与各源抽取块；「已人工看过」写入 `retrieval_log` 事件行（`tool='distill_review'`、`feedback='reviewed'`、自增 id 即 `retrieval_id`），仅 Web `human_actors` 可写且幂等；MCP 无此能力。
- **周报 4 数字**：`searches_7d` / `human_feedback_7d` / `nrem_last_at`+`nrem_ran_7d` / `distill_cards_total`+`distill_reviewed_by_human`（滚动 7 天；M3 前不伪造「命中率」）。展示于 `core.state().weekly`、`/api/state.weekly`、`sleep.status_md`「本周脉搏」段与 workbench「看」页。
- **可选 BYOK 带引用合成答**：新增 `llm.py`（纯 stdlib `urllib` 的单一 OpenAI-compatible 适配器）与 `synthesis.py`；`GET /api/search` 在结果上增加 `synthesis`（仅发送本次检索 top N 结果；`[n]` 必须可解析、在 source 范围内、至少 1 条；否则不展示合成段）。无配置/无 key 时零外呼、M0 结果不变；key 不写日志/异常/响应。
- **Web「Sleep now」两步确认**：`POST /api/sleep` 默认 `dry_run=true` 预览；`{dry_run:false, confirm:true}` 才 apply（缺 confirm 400、无写权限 403）；响应含 NREM report（含 `distill` 字段）+ backup 路径。
- **蒸馏卡物化到 vault（默认关）**：`distill_materialize=true` 时写 `<vault>/.waxgraph/distill/<YYYY-Www>.md`（每周 1 个 md，含当周全部卡；冻结输入下重跑字节一致；`.waxgraph` 在 scanner 忽略目录内）。
- **地图按需渲染**：`init`/`build` 在 state 目录持久化 `analysis.json`；`GET /map` 由当前 `analysis.json` 渲染（mtime/size 缓存），缺失时回退静态 `honeycomb_map.html`；feedback 不触发 SOM/Infomap 重算。
- **配置键**：`distill_backend`、`distill_top_k`、`distill_materialize`、`llm_base_url`、`llm_model`、`llm_api_key_env`、`llm_timeout_sec`（`ensure_config` 幂等补齐，不改已有值）。
- 新增 `tools/check_imports.py`（AST import 白名单：stdlib + numpy + `waxgraph.*`）并接入 CI；新增 M1 测试与 `docs/data-model.md` M1 章节。

### 变更

- 版本 0.4.0；`waxgraph sleep` CLI 默认语义不变（无旗标 = apply，`--dry-run` 显式预览）；M1 起 apply 报告新增 `distill` 字段，非抽取后端失败时 report `status=error`、CLI 退出码 1。
- `GET /api/distill`（别名 `/api/weekly`）与 `POST /api/distill/review` 新路由；全部新 POST 复用 M0 的 token + Host/Origin + `--allow-write` 校验；MCP 不新增写工具。

### 边界

- 不做 `wax_propose`/capture（M2）、`wax_mark`/claim/复习（M3）；不重算 curvature/SOM（4D 已定案）。
- 蒸馏卡正文由源边 `fact_text` 拼装；`distill_cards_total` 仅计生成的 `distill:` 卡（手工 `ring: honey_distill` 的普通笔记不计入）。

## [0.3.0] - 2026-12-30（M0：入口与地基 + 问）

### 新增

- **本地 workbench**（`waxgraph init --vault <文件夹>`）：stdlib `http.server` + 单文件 HTML，仅 127.0.0.1，带本地 token；首版「问 / 审 / 看」——零 LLM 检索 + 带原文出处的答案卡 + hypothesis 队列 + 内嵌六边形地图。
- **一条命令 `waxgraph init`**：扫描/build（已存在图谱则复用并保留反馈/信息素状态；`--rebuild` 才重建）、本地工作台 URL、审阅名（`human_actors`）、三份 MCP 配置片段；支持 `--non-interactive` 供 CI 冒烟。
- **`serve --ui`**：MCP stdio 与 HTTP workbench 同进程（HTTP 在后台线程，stdout 仍只走 MCP 协议）。
- **search 暴露 `retrieval_id` 与待确认 hypothesis 关联**：结构化 `graph.search_graph()` 返回原文片段、hypothesis 关联（`status=hypothesis`，不参与排序）；文本输出保留旧格式并在 footer 给出 `retrieval_id`。
- **actor 认证（安全件）**：`waxgraph.json` 新增 `human_actors` 与 `web_token_hex`（`ensure_config` 生成）；`record_feedback(via="mcp"|"web")` 与 `feedback_events.via`（幂等迁移）。
  - Web 人票必须属于 `human_actors`，可计入 `verified_count` 并晋升/过期/撤回。
  - **MCP 任何 actor 一律视为 Agent 票**：accepted 只 +0.05 权重，rejected 只降权，永不晋升/撤回。
- **`docs/ROADMAP.md` v1.1**、**`docs/data-model.md`**、**`benchmarks/m0_retrieval_questions.json`**（10 题公开检索回归基线：6 中文 4 英文，top-3 ≥7）。

### 变更

- 抽出 `waxgraph.core` 共享操作层：CLI / MCP / workbench 共用同一组操作，写入只有一条路径；`mcp_server.handle_request` 保留 re-export 兼容。
- SQLite 显式 `busy_timeout`（读 5s / 写 30s）；`record_feedback` 遇乐观锁或锁冲突单次重试；并发冒烟测试。
- `waxgraph search` 新增可选 `--vault`（附带原文片段）；`waxgraph feedback` 新增 `--via` / `--config`；`status` 用 `<->` 避免 GBK 控制台编码失败。
- CLI 启动时为 stdout/stderr 设置 `errors="replace"`，防范 Windows GBK 控制台崩溃。
- `README`：本地工作台入口、截图/GIF 占位、AI 提建议不改事实定位；MCP 反馈说明同步更新（中/英）。
- CI：新增 pytest 全量步骤与 `waxgraph init --non-interactive` 冒烟。

### 边界

- M0 不含：捕获 inbox / `wax_propose`（M2）、蒸馏周卡 / BYOK 合成答（M1）、复习/变更日志（M3）。
- 原始笔记永远只读；workbench 仅能记人工反馈，不提供改笔记接口。

## [0.2.7] - 2026-12-16

### 修复

- **去掉地图上的“蒙层 / 模糊”。** 地图画布不再使用 `will-change: transform`，平移偏移量按设备像素取整。之前浏览器会把整个 SVG 图层按小数像素位移做合成，导致所有格子和文字都像蒙了一层、轻微发虚（1480 篇的主库地图最明显）；放大后的视图现在也更清晰。
- **去掉底色晕染。** 地图区域改为纯色 `#fbfaf7`，不再使用从黄白色到米色的径向渐变，看起来不再像在图上铺了一层半透明底色。
- **减少大图上的文字重叠。** 当格子尺寸较小（`S < 30`，例如 1480 篇主库在 1600×960 窗口）时，不再把大号主题名称叠在格子文字上；66 个主题仍完整显示在图例里，鼠标悬停或点击格子也会显示所属主题。较小的地图（如 120 篇示例库）仍保留主题名覆盖，但白色描边调细、调淡。
- **图例筛选状态更明确。** 点击图例突出某类格子时，图例会出现“正在突出：xxx · 再点一次图例或按 Esc 取消”的提示，避免把变淡的格子误认为又出现了一层蒙层。

## [0.2.6] - 2026-12-16

### 变更

- **修正地图点击：普通点击不会再被拖动静默吞掉。** 指针捕获改为拖动超过阈值后才启用；拖动仍然可以平移地图并抑制误触，而轻点格子一定能选中。
- **选择与取消更顺手。** 点击格子显示其中的笔记并高亮该格；再次点击已选格子、点“取消选择”、点地图空白处或按 `Esc` 都会退出选择。先搜索再点格子时，右侧会正确切换为格子里的笔记（之前会继续停留在搜索结果）。
- **搜索结果可以跳到地图。** 点击搜索结果（或在搜索框按 `Enter`）会清空搜索、选中对应格子、自动展开那篇笔记的摘要；放大地图时会平滑平移到该格。搜索结果带有“查看格子 ↗”提示。
- **图例可点击。** 在主题领域或笔记圈层视图下，点击图例项只突出显示对应格子，再点一次取消；按 `Esc` 或切换图层也会清除高亮。
- **键盘可用。** 有笔记的格子可聚焦并带读屏标签与 `aria-pressed`；`Enter` / 空格选中，方向键跳到最近的相邻格子，`/` 聚焦搜索框，`Esc` 清除选择、搜索与图例高亮；格子和笔记按钮都有清晰的焦点样式。

## [0.2.5] - 2026-12-16

### 变更

- **内置示例库从 72 篇增加到 120 篇。** 扩充后的 `examples/demo-vault` 新增五大学科基础条目 30 篇、项目笔记 4 篇、更早的周报 4 篇（`2026-W40`–`2026-W43`）和灵感想法 10 篇。全部 120 篇都带有通俗的 `类型 / 学科 / 领域` 元数据，因此生成的中文地图会按学科命名主题（例如 `生物学 · 复杂系统`、`认知科学`、`信息论`、`实践复盘 · 知识管理工程`）。
- **README 截图改成中文。** `assets/demo_honeycomb_map.png` 已重新拍摄为 120 篇示例库的中文界面截图（1600×960，笔记圈层视图），右上角可见 `English` 切换按钮。
- **MCP 快速入口换成目前使用人数前列的编程助手。** README 与 MCP 接入指南现在优先列出 JetBrains 2026 开发者生态调查中专业开发者使用率靠前的工具：Claude Code、GitHub Copilot、Codex、Cursor 与 OpenCode；并补充了 `.mcp.json` / `.cursor/mcp.json`、VS Code `.vscode/mcp.json`、Codex `config.toml` 和 OpenCode `opencode.json` 的配置示例。Windsurf 与 DeepSeek Harness 仍保留在指南的“其他客户端”中。
- **示例库实测数据全部刷新。** README 与理论长文中的数字更新为 120 篇 / 231 个分段，分组 `6.6732 → 6.1392 → 5.7472`，`H² 5.0081 → 4.7934`，周报模板占比 32%、有效秩 `11.9 / 12`，以及新的隐藏关联示例；归档的 `check` 审计明确标注为 72 篇版本上的预登记结果。

## [0.2.4] - 2026-12-16

### 变更

- **界面和文档改成先说人话。** 交互地图、中文与英文 README、架构说明、MCP 指南、贡献指南以及理论文章开头，都先用日常语言解释“这是在做什么”。地图界面改成“主题领域”“笔记圈层”“信息量”“知识缺口”“连接松紧”“内容分界线”“怎么算的”等说法，并加上鼠标悬停提示；“怎么算的”面板用不涉及数学的方式说明地图如何生成。准确性需要保留的专业名词放在括号里，或留在长文和代码里。
- **新增通俗术语表。** README、架构页面和两篇理论文章的开头，都把“地图方程 / Infomap、曲率、有效秩、SOM、PageRank”等词翻译成了大白话。

## [0.2.3] - 2026-12-16

### 变更

- **交互地图默认中文，一键切换英文。** `honeycomb_map.html` 默认中文界面（`<html lang="zh-CN">`、中文标题、按钮、复选框、搜索框、标签页）；右上角 `English` 按钮会把所有图层、图例、悬浮提示、侧栏与方法说明切换为英文，再点 `中文` 切回。选择会记在 `localStorage`。两种语言都内嵌在同一个 HTML 中，无需联网。

## [0.2.2] - 2026-12-16

### 变更

- **Infomap 自组织领域的名称改为按学科 / 领域，不再用文档类型目录。** 分区本身不变（仍由 Infomap 从图谱自组织）；标签取该领域内占主导的 `domain`（领域），缺失时回退 `discipline`（学科）；只有元数据覆盖率不足 65% 时才沿用旧的目录叶子名。多个领域并列时取前两个（例如 `系统科学 · 复杂性科学`）。重名用 hub / 学科根 / realm id 消歧。`macro_realms` 额外输出 `label_source`、`top_disciplines`、`top_domains` 作为标签依据。

## [0.2.1] - 2026-12-16

### 变更

- **中文为主，英文为辅。** `waxgraph analyse` / `check` / `questions` 现在默认输出中文（`--lang en` 切到英文），渲染函数的默认语言同步调整。主 README 改为中文；英文移到 `README.en.md`（旧的 `README.zh-CN.md` 留一个小重定向）。PyPI 的 README 从中文主 README 生成。
- **把纯文本改成链接不算实质正文改动。** `check` 计算正文哈希时现在保留 wiki / Markdown 链接的显示文字，因此在既有词外面加 `[[...]]` 不再改变正文哈希，也不会让纯链接整理被当成实质性笔记。链接卫生仍是图层面的改进，由 `explicit_edges` 与悬空链接数等指标报告，不由这个正文门判定。

## [0.2.0] - 2026-12-16（beta）

### 新增

- **百科式的 `>` 头部元信息。** 扫描器现在会读紧接在 H1 标题后的 `>` 元信息行（`> 类型：概念 ｜ 学科：社会学/社会分层与流动 ｜ 领域：社会分层与流动`）：`类型` → `doc_type`，`学科` / `领域` 写入新的 `DocRecord.discipline` / `DocRecord.domain`；没有 frontmatter `category` 时 `学科` 也作为 `category` 的兜底。只认 H1 之后紧邻的块，正文里的引用不算；两处都有时 YAML frontmatter 优先。
- **`waxgraph analyse`** —— 「三句话」体检（新增批次 vs 旧库、最空的洞、跨界选题）+ 最多 5 条带证据的处方（补写／写下去／合并／别写了）。零 LLM；支持 `--lang en|zh`、`--json`、`--out`。取代 `tools/p0_probe.py` 开发脚本；它的退化对照指标验证已并入测试套件。
- **`waxgraph check`** —— 验收闭环。`analyse --save` 在 `.waxgraph/analyse-baseline.json` 记录基线（指标、悬空洞、p90–p95 选题、隐桥、处方与逐文档哈希）；写完笔记后 `check` 与基线对比，只有新增/修改的笔记让 L 下降、关闭悬空洞、有效秩比例上升或成桥时才通过。未通过时退出码 2；支持 `--json`、`--lang en|zh`、`--out`。零 LLM；基线记录 embedding 设置，`check` 默认复用。
- **`waxgraph questions`** —— 出题器。把每个悬空洞与每条 p90–p95 跨界选题展开成确定性「一 / 二 / 三」问题骨架（核心问题 → 两种语境/两侧 → 三个必须回答的子问题），并带笔记路径、引用次数、相似度带作为证据；命中当前处方的会标注 `prescription_id`。零 LLM；支持 `--top`（默认 20）、`--lang en|zh`、`--json`、`--out`。
- **地图可缩放/拖动** —— Hex-SOM 格网不再固定卡在 `14×16`；超过 900 篇后随语料继续增长（目标约 6 篇/格，没有固定上限），HTML 地图新增滚轮/按钮缩放、拖动平移与「适应窗口」，大格网也能看清。
- **预登记配对 `check` 审计** —— `benchmarks/check_audit.py` 在公开演示库上跑 10 组配对改动（悬空洞与 p90–p95 选题混合）：每个目标一篇实质笔记、一篇廉价假改。加固门控前 **10/10 假改被误收**；加固后 **0/10 误收、10/10 实质笔记通过**。结果与 manifest 哈希见 `benchmarks/check_audit_before.json` 与 `benchmarks/check_audit_after.json`。

### 变更

- **`waxgraph check` 明确只是结构信号，不证明有用。** 基线现在保存正文哈希与逐文档链接；新增/修改的笔记必须先达到实质门槛（正文 ≥120 字符、≥35 个不同 token、≥2 个句子、不是近似复制）才会计入结构信号。占位、纯链接、关键词列表、重复灌水、仅空白变动与复制都不计。修改笔记还需要真实正文变化与新链接证据才能算成桥。没有新字段的旧基线仍可读取（只是修改笔记的计入不可用）。
- **MCP 默认只读。** `waxgraph serve` 仅暴露 `wax_search`、`wax_neighbors`、`wax_status`；加 `--allow-write` 才暴露 `wax_feedback` 与 `wax_sleep`，调用前需取得真人确认。只读服务会拒绝写工具调用并返回错误。
- **反馈机制加固。** `record_feedback`/`wax_feedback` 新增 `actor`、`evidence` 与可选的 `idem_key`；同一条边每位 actor 的 accepted 只计一次，重复调用不能独自提升 hypothesis。`trustee_review` 改为只读（只返回候选，不再自动投两票）；被否决的已验证边会被撤回（`status -> retracted`），而不只是权重减半。新增 `feedback_events` 表记录投票、理由与幂等键。
- **任意 Markdown 库开箱可用；角色约定改为可选。** 内置的目录名/分类名词表已移除：目录名不再暗含环归属（`projects`/`journal`…），分类名也不再暗含辅区（`reference`/`wiki`…）。环来自可选的 frontmatter `ring` 或拓扑信号（pollen/honey）；辅区通过 `waxgraph build --foundation-categories <分类,...>` 显式开启（默认输出单一排序列表）。增量入库钩子默认把新笔记放入 `honey`。扫描器支持 `.markdown` 文件，且 UTF-8 BOM 不再遮挡 frontmatter。
- 示例库在周报 frontmatter 里显式声明 `ring: honey_distill`，并用 `--foundation-categories reference` 开启辅区。

### 修复

- **含嵌套括号的标题与别名解析** —— 类似 `机制设计（Mechanism Design，逆博弈论，机制设计（概念））` 的 H1 现在能正确拆成标题 + 别名（此前整串会被当成标题、别名丢失）。

### 移除

- **双时态 facts 层。** 原有的 YAML frontmatter `facts:` 块、`supersedes` 替代链、墓碑撤回（`retract_fact`）、`waxgraph timeline`、MCP 的 `wax_timeline` 工具，以及 `wax_search` 上的 `--as-of` / `--include-superseded` 已全部移除。扫描器不再解析 `facts:`——旧笔记里的 YAML 还在，但键会被忽略。MCP 服务现在只暴露 5 个工具。
- **图谱 schema 里的时间列** —— 不再创建 `valid_from`、`valid_until`、`superseded_by`、`edge_key`。升级后请重建 SQLite 图谱。

### 去重功能记录（0.2.0 预发布，2026-12-14）

### 新增

- **`waxgraph dedupe`** —— 只读的重复与合并候选检测。它永不写入知识库；输出的是证据加上破坏性最小的建议动作。
- **阈值随语料而定。** 余弦在不同 embedding 上尺度完全不同——demo 库的 TF-IDF p99 是 0.29，1612 篇真实库的 bge-small-zh p99 是 0.80——所以写死一个数不是淹掉就是颗粒无收。阈值取 `max(p<分位数>, 后端绝对下限)`。
- **双信号置信度。** 只有标题也同意（完全相同，或前缀 + 类型后缀，如 `X` / `X理论` / `X术`）**并且** 向量过阈值，才算高置信。真实语料上单看向量给出 5,823 对，其中 97% 只是「相关」——有一对是一个概念和一家汽车公司。要求标题也同意之后收到 146 对，每一对都可动手。
- **排除枢纽页与机器摄入。** 分类索引页（文件名与父文件夹同名）和机器流水（cron / daily / weekly / 日报 / 周报）天然与一切相关，两者都跳过。真实语料上这一步在评分前就排除了 1,831 + 763 对。
- **入库闸门。** `--fail-on-high N` 在超过 N 对高置信重复时以退出码 2 结束，让这道检查能进流水线而不是只做一次性报告。清理一次并不能阻止下一批生成再长出新的——真实语料里那 146 对，正是因为多批生成写到了不同路径且没有标题唯一性检查。
- `--json`、`--out`、`--percentile`、`--min-sim`、`--top`。

## [0.1.1] - 2026-12-14

### 修复

- **PyPI 项目页带着一条过期的安装说明。** 0.1.0 的元数据在 README 更新之前就已构建，所以已发布的描述里仍写着「尚未发布到 PyPI」。元数据对每个已上传文件是不可变的，因此这次以新版本发出。
- **相对链接与主图在 PyPI 上会是坏的**，因为 PyPI 无法解析相对路径。现在 `README.pypi.md` 由 `tools/make_pypi_readme.py` 从 `README.md` 生成，把所有相对目标改写成 GitHub 绝对地址（图片走 `raw`，文档走 `blob`）。`package` CI 任务会以 `--check` 运行它，防止两份漂移。

## [0.1.0] - 2026-12-14

首个公开发布版本，已发布到 PyPI：[`waxgraph`](https://pypi.org/project/waxgraph/0.1.0/)。
以下全部能力在**零 API Key、零网络访问**的前提下即可使用。

### 新增

- **`pip install waxgraph`** —— 包已上 PyPI，那套手动安装流程不再需要。`tools/make_pypi_readme.py` 生成带绝对链接的 `README.pypi.md`，因为 PyPI 无法解析相对路径，否则项目页上的主图会是坏的。
- **只读知识库扫描器** —— 解析 YAML frontmatter（title、aliases、tags、category、ring，以及 `facts:` 列表）、Obsidian `[[wikilinks]]`、相对 Markdown 链接、`## 关联知识` 类小节，并支持中英双语分词。源文件永不写入。
- **可插拔向量后端** —— 默认纯 NumPy 的 TF-IDF + 截断 SVD；可选本地 Ollama、任意 OpenAI 兼容端点，或预计算的 `.npz` 向量。
- **拓扑引擎** —— 双通道混合图（显式链接 + 余弦 kNN）、精确两级地图方程（Infomap）优化器、二维结构熵、对数域 Sinkhorn 最优传输的 Ollivier-Ricci 曲率、Burt 结构洞、有效秩样板行诊断、带 U-Matrix 的精确六边形 Kohonen SOM，以及 Camazine 三环分配与五维信息素。
- **制图** —— 单文件离线交互式 `honeycomb_map.html`（五层图层、U-Matrix 脊线、桥梁叠加、搜索）、`diagnosis.md` 报告，以及兼容 Obsidian 的 `_maps/` 导航层。
- **双时态 SQLite 图谱** —— FTS5 BM25 与名称/实体 RRF 种子融合，驱动分区个性化 PageRank（主区 + 最多 3 条理论辅区）；从 frontmatter 派生 `superseded_by` 替代链；墓碑撤回；乐观 CAS 版本控制。
- **活体代谢** —— NREM 巩固（滚动在线备份、检索日志收割、指数能量衰减、三环滞回迁徙、猜想晋升与过期）、带持久拒绝记忆的验证门控赫布反馈、geDIG 增量入图钩子，以及托管预审。
- **MCP 服务** —— 纯标准库 stdio JSON-RPC 服务，暴露 `wax_search`、`wax_timeline`、`wax_neighbors`、`wax_status`、`wax_feedback`、`wax_sleep` 六个工具。
- **命令行** —— `scan`、`build`、`search`、`timeline`、`neighbors`、`feedback`、`sleep`、`status`、`serve`。
- **公开示例库** —— 72 篇笔记，覆盖五个学科、六篇带更正链的项目笔记、八篇含样板行的周报，以及三篇故意埋入悬空链接的草稿。
- **CI 与护栏** —— GitHub Actions 覆盖 Python 3.10 至 3.13，包含一个必须报告 0 命中的隐私扫描器，以及一套离线跑通全流程的端到端测试。
- **社区文件** —— MIT 许可证、贡献指南、Contributor Covenant 行为准则、安全策略，以及 issue 与 PR 模板。
- **所有文档实现中英文完全对等。** README、架构说明、MCP 接入指南、《背后的理论》长文、贡献指南、安全策略、行为准则、更新日志现在都有中英两份，每份顶部带 `English · 简体中文` 切换，且所有交叉链接都指向同一语言的版本。issue 表单与 PR 模板采用中英双语内联标签。

[0.1.0]: https://github.com/61321001/waxgraph/releases/tag/v0.1.0
[0.1.1]: https://github.com/61321001/waxgraph/releases/tag/v0.1.1
[0.2.0]: https://github.com/61321001/waxgraph/releases/tag/v0.2.0
