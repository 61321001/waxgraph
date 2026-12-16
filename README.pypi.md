<div align="center">

# 🐝 WaxGraph

**面向 Markdown / Obsidian 知识库的蜂巢自组织制图与图谱 MCP 引擎**  
*数学先行 · 原文件零改动 · 计算睡眠自代谢*

[![License: MIT](https://img.shields.io/badge/License-MIT-amber.svg)](https://github.com/61321001/waxgraph/blob/main/LICENSE)
[![CI](https://github.com/61321001/waxgraph/actions/workflows/ci.yml/badge.svg)](https://github.com/61321001/waxgraph/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/waxgraph.svg)](https://pypi.org/project/waxgraph/)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://github.com/61321001/waxgraph/blob/main/pyproject.toml)
[![仅依赖 NumPy](https://img.shields.io/badge/Deps-NumPy%20only-green.svg)](https://github.com/61321001/waxgraph/blob/main/pyproject.toml)
[![内置标准 MCP](https://img.shields.io/badge/MCP-stdio%20built--in-purple.svg)](https://github.com/61321001/waxgraph/blob/main/docs/mcp-integration.zh-CN.md)

**简体中文（主）** · [English](https://github.com/61321001/waxgraph/blob/main/README.en.md)

> **0.2.3（beta）· 中文为主，英文为辅。** `analyse` / `check` / `questions` 默认输出中文（加 `--lang en` 切换英文）；主 README 为中文，英文版在 [`README.en.md`](https://github.com/61321001/waxgraph/blob/main/README.en.md)。**Infomap 自组织领域现在按「学科 / 领域」命名**（不再用「概念、理论、学者、方法、论文」这类文档类型）；分区本身仍由 Infomap 从图谱结构产生。**交互地图 `honeycomb_map.html` 默认中文界面，右上角按钮可切换 English**（所有图层、图例、提示、侧栏与方法说明均双语）。`waxgraph check` 报告的是**结构信号**，不证明一篇笔记有用。在预登记的配对审计中，加固后的门在演示库上拒绝了 10/10 个假改，接受了 10/10 篇实质笔记（见 [`benchmarks/check_audit.py`](https://github.com/61321001/waxgraph/blob/main/benchmarks/check_audit.py)）。公开真值基准、seed 方差实验与真实写作者 pilot 仍待完成；理论文档里来自私有语料的旧数字已标为不可复现。

[架构与理论基础](https://github.com/61321001/waxgraph/blob/main/docs/architecture.zh-CN.md) · [MCP 接入指南](https://github.com/61321001/waxgraph/blob/main/docs/mcp-integration.zh-CN.md) · [《背后的理论》长文](https://github.com/61321001/waxgraph/blob/main/docs/theory.zh-CN.md) · [贡献指南](https://github.com/61321001/waxgraph/blob/main/CONTRIBUTING.zh-CN.md) · [更新日志](https://github.com/61321001/waxgraph/blob/main/CHANGELOG.zh-CN.md)

</div>

---

![WaxGraph 在 72 篇公开示例库上生成的六边形蜂巢知识地图](https://github.com/61321001/waxgraph/raw/main/assets/demo_honeycomb_map.png)

## 为什么做 WaxGraph？

当前 AI 知识库工具普遍存在两类痛点：
1. **LLM-Wiki 改写派**：每次入库都让大模型重写你的 Markdown，长期运行容易幻觉自强化，而且很多用户不放心让 AI 直接修改自己的原始笔记。
2. **重型 GraphRAG 派**：动辄依赖 Neo4j / Docker 和海量 LLM 抽三元组调用，却依然解决不了“百科噪音淹没实战笔记”和“图谱越长越噪（边膨胀）”的问题。

**WaxGraph 借鉴蜜蜂造巢的科学机制**：蜂群没有全局图纸，而是把局部信号刻在共享的**蜂蜡（Wax）**基质上实现踪迹协调（Stigmergy），以最少蜂蜡围出最大容积（最小描述长度 MDL），自发涌现出**内环育儿区 / 中环花粉带 / 外环储蜜区**三环结构（Camazine 1991），并靠正负反馈持续代谢。

**适用于任意 Markdown 笔记文件夹。** 不要求任何 frontmatter、标签、分类或目录约定——frontmatter（`title`、`aliases`、`ring` 等）与 Obsidian 双链都是可选的。结构完全来自文本、链接与嵌入本身。

| 维度 | 常见 LLM Wiki | 重型 GraphRAG | **WaxGraph** |
|---|---|---|---|
| **原始 Markdown 文件** | 被 LLM 直接改写 | 静态只读 | **严格只读零改动**（全部状态落在可重建 `.waxgraph/`） |
| **首次全景体检与制图** | 需 API Key | 需 API Key + 图数据库 | **零 LLM 调用、秒级出图**（内置纯 NumPy TF-IDF-SVD） |
| **人类宏观导航** | 文件夹 / 毛线球力导向图 | 缺宏观地图 | **离线交互式六边形蜂巢地图 HTML（可缩放、拖动）+ `_maps/` 导航页** |
| **检索防污染** | 扁平混排 | 社区混排 | **分区个性化 PageRank**（可选）：默认单一排序列表；`--foundation-categories` 可切出最多 3 条基础理论辅区 |
| **下一步做什么** | 泛泛建议 | 没有指引 | **`waxgraph analyse`**：三句话体检 + 最多 5 条带证据的处方（支持 `--lang en/zh`） |
| **写了有没有用？** | 不知道 | 不知道 | **`waxgraph check`**：拿保存的基线比对并报告结构信号（只计实质性的笔记；不证明有用） |
| **写什么？** | 泛泛提示 | 没有 | **`waxgraph questions`**：把悬空洞和跨界选题展开成「一 / 二 / 三」问题骨架（零 LLM） |
| **长期防腐烂** | 失管维基漂移 | 边膨胀 | **NREM 睡眠巩固 + 验证门控赫布学习 + 持久拒绝记忆** |
| **安装依赖** | 重框架 + LLM | Neo4j / Docker | **仅依赖 `numpy`**（图谱、睡眠与 MCP 服务全部纯标准库） |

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
# 1. 零 LLM 数学透视：对内置 72 篇公开示例库做 CT 扫描（<1 秒）
waxgraph scan examples/demo-vault --out .demo-out
# → 浏览器直接打开 .demo-out/honeycomb_map.html 查看交互式蜂巢地图
# → 查看 .demo-out/diagnosis.md（熵诊报告）与 .demo-out/_maps/_Index.md（可读导航层）

# 2. 构建单文件 SQLite 图谱（依然零 API Key）
waxgraph build examples/demo-vault --db .demo-out/waxgraph.db --foundation-categories reference

# 3. 三句话体检 + 最多 5 条带证据的处方（零 LLM）
waxgraph analyse examples/demo-vault --save   # --save 记录一个基线

# 4. 写完一篇笔记后：结构检查（退出码 0 = 结构信号通过，2 = 未通过；不证明有用）
waxgraph check examples/demo-vault

# 5. 把一个洞或跨界选题展开成「一 / 二 / 三」问题骨架
waxgraph questions examples/demo-vault --out .demo-out/questions.md

# 6. 体验分区个性化 PageRank 检索
waxgraph search "索引策略 剥离模板" --db .demo-out/waxgraph.db

# 7. 干跑一次 NREM 睡眠巩固 & 查看蜂巢脉搏
waxgraph sleep --db .demo-out/waxgraph.db --vault examples/demo-vault --dry-run
waxgraph status --db .demo-out/waxgraph.db
```

需要更强的语义向量时，可无缝切换本地 Ollama、任意 OpenAI 兼容接口或预计算 `.npz` 向量：

```bash
waxgraph scan ./my-vault --embedder ollama --model nomic-embed-text
waxgraph scan ./my-vault --embedder openai --model text-embedding-3-small
waxgraph scan ./my-vault --embedder npz --npz ./vectors.npz
```

---

## 内置示例库实测结果（72 篇笔记，零 LLM 调用）

在仓库自带的 `examples/demo-vault`（6 篇项目笔记 + 55 篇五学科基础条目 + 8 篇周报 + 3 篇含悬空引用的草稿）上实测（`scan` + `build --foundation-categories reference`）：

- **扫描速度**：`0.42 秒`（默认 `tfidf-svd`，72 篇 / 166 块，**0 次 LLM 调用**）
- **信息论压缩（地图方程 Infomap）**：无结构 `6.0984` → 现有 8 个目录 `5.6068（-8.1%）` → **Infomap 自组织 7 个领域 `5.2975（-13.1%）`**；二维结构熵 $H^2$：`4.4588 → 4.2690` 比特
- **六边形蜂巢地图（Hex-SOM）**：`5×7` 六边形格网，**拓扑误差 `0.000`**
- **模板与冗余诊断**：自动检出 `journal/` 含 `29%` 固定模板行，同时测出剥离模板后的词频有效秩为 `7.9 / 8`（证明周报内容本身不重复）
- **自动发现跨学科隐性桥梁**（自动进入 `hypothesis` 待验证池，绝不盲目信任）：
  - `睡眠与记忆巩固`（生物学）⇄ `间隔重复与记忆巩固`（认知科学），$\kappa = -0.108$
  - `亲缘选择与利他行为`（生物学）⇄ `演化博弈论`（经济学），$\kappa = -0.039$
- **分区检索**（构建时加 `--foundation-categories reference`）：
  - `waxgraph search "索引策略 剥离模板"` 在主区返回活跃项目笔记，辅区最多召回 3 条理论骨架

---

## 一键接入 Claude Code / Cursor / Windsurf / DeepSeek Harness（MCP）

WaxGraph 内置**纯标准库 MCP Server**（`stdio` JSON-RPC 2.0），共 5 个工具。**`serve` 默认只读**：只暴露 `wax_search`、`wax_neighbors`、`wax_status`；加 `--allow-write` 才会暴露 `wax_feedback` 与 `wax_sleep`，调用前请先取得真人的确认。`wax_feedback` 对同一条边只计每位 actor 的一票——请提供 `actor`、`evidence` 和可选的 `idem_key`——被否决的已验证边会被撤回。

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

完整配置见 [MCP 接入指南](https://github.com/61321001/waxgraph/blob/main/docs/mcp-integration.zh-CN.md)，底层数学与控制论原理见[架构与理论基础](https://github.com/61321001/waxgraph/blob/main/docs/architecture.zh-CN.md)。

---

## 社区与治理

| | |
|---|---|
| **参与贡献** | [CONTRIBUTING.zh-CN.md](https://github.com/61321001/waxgraph/blob/main/CONTRIBUTING.zh-CN.md) — 四条不可妥协的底线、如何新增向量后端、如何报问题 |
| **行为准则** | [CODE_OF_CONDUCT.zh-CN.md](https://github.com/61321001/waxgraph/blob/main/CODE_OF_CONDUCT.zh-CN.md) — 基于 Contributor Covenant 2.1，并额外约定“绝不公开他人知识库内容” |
| **安全策略** | [SECURITY.zh-CN.md](https://github.com/61321001/waxgraph/blob/main/SECURITY.zh-CN.md) — 私密上报渠道、威胁模型与明确不在范围内的情形 |
| **更新日志** | [CHANGELOG.zh-CN.md](https://github.com/61321001/waxgraph/blob/main/CHANGELOG.zh-CN.md) — Keep a Changelog 格式 |
| **使用提问** | [GitHub Discussions](https://github.com/61321001/waxgraph/discussions) |

安全漏洞请走[私密上报](https://github.com/61321001/waxgraph/security/advisories/new)，不要开公开 issue。

---

## 开源协议

MIT License © 2026 WaxGraph contributors，详见 [LICENSE](https://github.com/61321001/waxgraph/blob/main/LICENSE)。
