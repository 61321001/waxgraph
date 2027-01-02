<div align="center">

# 🐝 WaxGraph

**把一堆 Markdown / Obsidian 笔记，自动变成看得懂、查得到、会自己整理的知识地图。**  
*先算清楚结构 · 不改原笔记 · 离线也能用*

[![License: MIT](https://img.shields.io/badge/License-MIT-amber.svg)](https://github.com/61321001/waxgraph/blob/main/LICENSE)
[![CI](https://github.com/61321001/waxgraph/actions/workflows/ci.yml/badge.svg)](https://github.com/61321001/waxgraph/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/waxgraph.svg)](https://pypi.org/project/waxgraph/)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://github.com/61321001/waxgraph/blob/main/pyproject.toml)
[![仅依赖 NumPy](https://img.shields.io/badge/Deps-NumPy%20only-green.svg)](https://github.com/61321001/waxgraph/blob/main/pyproject.toml)
[![内置标准 MCP](https://img.shields.io/badge/MCP-stdio%20built--in-purple.svg)](https://github.com/61321001/waxgraph/blob/main/docs/mcp-integration.zh-CN.md)

**简体中文（主）** · [English](https://github.com/61321001/waxgraph/blob/main/README.en.md)

> **0.4.0（beta）· 中文为主，英文为辅。** 0.3 起带本地工作台入口（`waxgraph init`：问 / 审 / 酿 / 看）；0.4 加入周蒸馏卡、人工「已人工看过」标记、周报 4 数字、可选 BYOK 带引用合成答、两步确认的 Sleep now 与按需渲染地图。常用命令 `analyse` / `check` / `questions` 默认输出中文（加 `--lang en` 切换英文）；主 README 为中文，英文版在 [`README.en.md`](https://github.com/61321001/waxgraph/blob/main/README.en.md)。知识地图默认中文界面，右上角 `English` 按钮可切换；自动分组会按成员最多的**学科 / 领域**起名。`check` 只回答“结构有没有向好的方向变化”，**不代表笔记一定有用**。在 72 篇版本上预登记的配对测试里，加固后的检查没有接受 10 个“假改动”中的任何一个，10 篇真实笔记全部被接受（见 [`benchmarks/check_audit.py`](https://github.com/61321001/waxgraph/blob/main/benchmarks/check_audit.py)）。公开基准、随机种子测试和真实写作者的一周试用仍待完成。

[它是怎么设计的](https://github.com/61321001/waxgraph/blob/main/docs/architecture.zh-CN.md) · [MCP 接入指南](https://github.com/61321001/waxgraph/blob/main/docs/mcp-integration.zh-CN.md) · [路线图](https://github.com/61321001/waxgraph/blob/main/docs/ROADMAP.md) · [数据模型](https://github.com/61321001/waxgraph/blob/main/docs/data-model.md) · [《背后的理论》长文](https://github.com/61321001/waxgraph/blob/main/docs/theory.zh-CN.md) · [参与贡献](https://github.com/61321001/waxgraph/blob/main/CONTRIBUTING.zh-CN.md) · [更新日志](https://github.com/61321001/waxgraph/blob/main/CHANGELOG.zh-CN.md)

</div>

---

## 本地工作台（0.4 · M0/M1）：问、审、酿、看

> **AI 可以提建议，但不能改事实。** 原始笔记永远只读；Agent 只提案，由你在本地确认。

```bash
pip install waxgraph
waxgraph init --vault ./my-notes --allow-write
# 打开终端打印的 http://127.0.0.1:8765/?token=... （token 仅在本机有效）
```

- **问**：零 LLM 的图谱检索，答案卡带原文出处与「待确认 hypothesis」标记——不需要 API Key。
- **审**：接受/拒绝待确认关联。**只有 workbench 里的人票**能改变 verified 状态；通过 MCP 来的 Agent 投票只轻微加权，不能晋升或撤回。
- **酿**：从最近 7 天被检索过的笔记里按分类抽取周蒸馏卡（每张卡至少 2 个源笔记）；点「已人工看过」才留下人审标记（`retrieval_log` 事件）。`waxgraph sleep` / Web「Sleep now」触发 NREM 与蒸馏；物化到 `<vault>/.waxgraph/distill/` 默认关闭（`distill_materialize`）。
- **看**：笔记规模、脉搏、**本周 4 个数字**（检索次数 / 人工反馈 / NREM 是否跑 / distill 产出）与按需渲染的六边形地图。
- **可选 BYOK 合成答**：在 `waxgraph.json` 配 `llm_base_url` 与 `llm_model` 即启用（key 只从 `llm_api_key_env` 指定的环境变量读取）。合成答带 `[n]` 引用并由服务端强制校验可回链；不配置时零 LLM 路径不降级。五后端样例见 [`docs/data-model.md`](https://github.com/61321001/waxgraph/blob/main/docs/data-model.md)。
- 写入默认只读；`--allow-write` 显式打开本机审核写入。只监听 `127.0.0.1`，校验 token 与 Host/Origin，不收集遥测。

**三个入口别混**：`waxgraph init` 是本地工作台（问/审/酿/看）；`waxgraph serve` 是给 AI 助手的 MCP stdio（默认只读）；`waxgraph serve --ui` 在同一进程里同时提供两者（HTTP 在后台线程，stdout 只走 MCP 协议）。`init` 打印的 MCP 配置片段始终指向 `serve`。

> *15 秒 GIF 占位（`init` → 提问 → 审一条假说 → 图谱）；正式录屏待补。*

![WaxGraph 在 120 篇公开示例库上生成的中文六边形蜂巢知识地图（笔记圈层视图）](https://github.com/61321001/waxgraph/raw/main/assets/demo_honeycomb_map.png)

## 为什么做 WaxGraph？

很多“AI 知识库”有两个问题：

1. **让 AI 直接改你的笔记**：每次整理都重写原文，用久了容易越改越像自己，错了也不好查。
2. **工具太重**：要装数据库、跑 Docker、反复调用大模型，还得先建一套标签或分类；即使这样，百科条目仍然会淹没你自己的实战记录，关系也会越连越多、越连越乱。

WaxGraph 的做法更像蜜蜂筑巢：不等谁画完整图纸，每只蜜蜂只根据身边的情况放蜡；用最少的蜡围出最大的空间；靠留下和读取痕迹来配合，慢慢形成“中间活跃、外层稳定”的结构。

**它可以直接用于任何 Markdown 笔记文件夹**：不需要预先设计标签、分类或目录。标题、别名、Obsidian 双链都是可选项；结构只从文字、链接和内容相似程度长出来。

| 你关心的问题 | 让 AI 直接改写笔记的工具 | 重型图谱检索工具 | **WaxGraph** |
|---|---|---|---|
| **会不会改坏原笔记？** | 会重写 | 只读 | **只读，原文件不动**；附加数据都能删掉重建 |
| **第一次整理要花多久？** | 要 API Key | 要 API Key 和数据库 | **不需要大模型，几秒出图**（内置纯 NumPy 的文本表示） |
| **有没有一张能直接看懂的全图？** | 没有，只有文件夹列表 | 缺全图 | **可缩放、可拖动的六边形知识地图 + 可读导航页** |
| **搜索会不会被百科条目淹没？** | 全部混在一起 | 按社区混在一起 | **可选的分区搜索**：默认一份排序；可把基础理论单独放进“参考区”，最多补 3 条 |
| **下一步该写什么？** | 泛泛建议 | 没有建议 | **`waxgraph analyse`**：三句话体检 + 最多 5 条带证据的建议 |
| **写完有没有变化？** | 不知道 | 不知道 | **`waxgraph check`**：和保存的基线对比，给出“结构信号”（不证明有用） |
| **想不起该写什么？** | 泛泛提示 | 没有 | **`waxgraph questions`**：把缺口和跨主题选题变成“问题清单” |
| **用久了会不会越来越乱？** | 容易跑偏 | 关系越连越多 | **定期自动整理**：不受支持的关联会逐渐变弱并被清理；被否决的关联会记住 |
| **安装麻烦吗？** | 框架 + 大模型 | 数据库 + Docker | **只要 Python 和 NumPy** |

---

## 安装

```bash
pip install waxgraph
```

只要求 Python 3.10+ 和 NumPy，没有别的依赖。已在 3.10–3.13 上验证。

不想装进全局环境？`pipx install waxgraph` 也可以。要改代码的话：

```bash
git clone https://github.com/61321001/waxgraph.git
cd waxgraph && pip install -e .
```

## 60 秒上手

```bash
# 0. 一条命令打开本地工作台：问 / 审 / 看（M0 起；--allow-write 可审核；常驻，Ctrl+C 停止）
waxgraph init --vault examples/demo-vault --allow-write

# 1. 扫描示例库：生成可交互的知识地图、体检报告和可读导航页（不需要大模型）
waxgraph scan examples/demo-vault --out .demo-out
# → 用浏览器打开 .demo-out/honeycomb_map.html，看六边形知识地图
# → 看 .demo-out/diagnosis.md（体检报告）和 .demo-out/_maps/_Index.md（可读导航）

# 2. 建立可以搜索的知识图谱（仍然不需要 API Key）
waxgraph build examples/demo-vault --db .demo-out/waxgraph.db --foundation-categories reference

# 3. 做一次“三句话体检”，得到最多 5 条带依据的改进建议，并保存基线
waxgraph analyse examples/demo-vault --save

# 4. 写完一篇笔记后：检查结构有没有变化（0 = 有好的变化，2 = 没有；不等于内容有用）
waxgraph check examples/demo-vault

# 5. 把缺笔记的概念或跨主题选题变成问题清单
waxgraph questions examples/demo-vault --out .demo-out/questions.md

# 6. 试一次分区搜索：实战笔记优先，基础理论作为补充
waxgraph search "索引策略 剥离模板" --db .demo-out/waxgraph.db

# 7. 预览一次深夜自动整理，并查看当前状态（不会真的改动）
waxgraph sleep --db .demo-out/waxgraph.db --vault examples/demo-vault --dry-run
waxgraph status --db .demo-out/waxgraph.db
```

默认的文本表示方式不需要额外文件，适合先试试。想要更懂同义表达的搜索，可以让 WaxGraph 改用本地 Ollama、任何兼容 OpenAI 的服务，或你提前算好的 `.npz` 向量文件：

```bash
waxgraph scan ./my-vault --embedder ollama --model nomic-embed-text
waxgraph scan ./my-vault --embedder openai --model text-embedding-3-small
waxgraph scan ./my-vault --embedder npz --npz ./vectors.npz
```

---

## 内置示例库实测（120 篇笔记，不调用大模型）

在仓库自带的 `examples/demo-vault`（10 篇项目笔记 + 85 篇五学科基础条目 + 12 篇周报 + 13 篇灵感想法）上实测：

- **扫描用时**：`0.66 秒`（默认文本表示，120 篇 / 231 个分段，**0 次大模型调用**）
- **分组效果**（数值越小，表示能用越短的话把内容串起来）：不分组 `6.6732` → 按现有 8 个文件夹分组 `6.1392（-8.0%）` → **按内容自动分成 9 个主题 `5.7472（-13.9%）`**；分层清晰度 `H²` 从 `5.0081` 降到 `4.7934` 比特
- **六边形地图**：`5×7` 个格子，相似笔记被放错的概率为 `0.000`（越低越好）
- **重复内容检查**：发现 `journal/` 中 `32%` 是固定模板；去掉模板后，12 篇周报依然有 `11.9 / 12` 的独立信息量——说明重复的是模板，不是内容。
- **自动发现的隐藏关联**（先放进“待确认区”，不会直接当成事实）：
  - `睡眠与记忆巩固`（生物学）⇄ `间隔重复与记忆巩固`（认知科学），连接松紧值 `-0.159`
  - `2026-W48 周报`（周报）⇄ `活体蜂巢代谢机制`（项目），连接松紧值 `-0.157`
- **分区搜索**（构建时加 `--foundation-categories reference`）：
  - 搜索“索引策略 剥离模板”时，优先返回正在写的项目笔记，最多再补 3 条基础理论。

---

## 接到 Claude Code / GitHub Copilot / Codex / Cursor / OpenCode（MCP）

根据 [JetBrains 2026 开发者生态调查](https://blog.jetbrains.com/research/2026/08/ai-coding-agent-adoption-2026/)（2026 年 5–7 月、15,000+ 名专业开发者），工作中使用率靠前的 AI 编程工具依次包括 Claude Code（39%）、GitHub Copilot（21%）、OpenAI Codex（16%）、Cursor（12%）和 OpenCode（7%）。WaxGraph 自带一个小型本地 MCP 服务，这些助手都能调用你的知识库，共 5 个工具。**`serve` 默认只读**：只开放“搜索”“看相邻笔记”“看当前状态”三个读工具；启动时加 `--allow-write` 才会开放“打分反馈”和“自动整理”两个写工具。调用写工具前，请先让真人确认。

“打分反馈”对同一篇笔记之间的每条关联，同一个人反复确认只算一次；需要提供 `actor`（谁）、`evidence`（依据）和可选的 `idem_key`（防止重复提交）。**通过 MCP 记录的反馈一律视为 Agent 信号**：只轻微加权/降权，不能把 `hypothesis` 晋升为 `verified`，也不能撤回已验证关联；“自动整理”支持 `dry_run` 预览。人的裁决在本地 workbench 里完成（见 [`docs/data-model.md`](https://github.com/61321001/waxgraph/blob/main/docs/data-model.md)）。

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

上面的 `mcpServers` 写法直接适用于 Claude Code（`.mcp.json`）和 Cursor（`.cursor/mcp.json` 或用户配置）；GitHub Copilot、Codex、OpenCode、DeepSeek Harness 与 Windsurf 各自的配置格式，见 [MCP 接入指南](https://github.com/61321001/waxgraph/blob/main/docs/mcp-integration.zh-CN.md)。它为什么这样设计，见[它是怎么设计的](https://github.com/61321001/waxgraph/blob/main/docs/architecture.zh-CN.md)和[《背后的理论》长文](https://github.com/61321001/waxgraph/blob/main/docs/theory.zh-CN.md)。

---

## 社区与治理

| | |
|---|---|
| **参与贡献** | [CONTRIBUTING.zh-CN.md](https://github.com/61321001/waxgraph/blob/main/CONTRIBUTING.zh-CN.md) — 四条底线、如何接入新的文本表示方式、如何报问题 |
| **行为准则** | [CODE_OF_CONDUCT.zh-CN.md](https://github.com/61321001/waxgraph/blob/main/CODE_OF_CONDUCT.zh-CN.md) — 基于 Contributor Covenant 2.1，并约定“绝不公开他人知识库内容” |
| **安全策略** | [SECURITY.zh-CN.md](https://github.com/61321001/waxgraph/blob/main/SECURITY.zh-CN.md) — 如何私下报告问题，以及哪些情况不算安全问题 |
| **更新日志** | [CHANGELOG.zh-CN.md](https://github.com/61321001/waxgraph/blob/main/CHANGELOG.zh-CN.md) — 每次改了什么 |
| **使用提问** | [GitHub Discussions](https://github.com/61321001/waxgraph/discussions) |

安全漏洞请走[私下报告](https://github.com/61321001/waxgraph/security/advisories/new)，不要发公开 issue。

---

## 开源协议

MIT License © 2026 WaxGraph contributors，详见 [LICENSE](https://github.com/61321001/waxgraph/blob/main/LICENSE)。
