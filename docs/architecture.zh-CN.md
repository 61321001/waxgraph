[English](architecture.md) · **简体中文**

# WaxGraph 是怎么设计的

WaxGraph 把普通的 Markdown / Obsidian 文件夹变成一份会自己整理的知识地图：**不改原始笔记**，也不需要把每段话都交给大模型。

## 1. 四条设计原则

1. **能先算清楚的，先别麻烦大模型**：先把笔记之间写明的链接、内容相近程度算出来，再看结构——不用一上来就调用 AI。
2. **原笔记只读，派生数据随时能重建**：Markdown 文件是唯一的事实来源。数据库（`waxgraph.db`）、交互地图（`honeycomb_map.html`）、可读导航（`_maps/`）和“能量”状态，全都放在 `.waxgraph/` 里，删掉后可以重新生成。
3. **机器用图谱查，人看地图逛**：搜索时由程序顺着链接找相关笔记；你自己浏览时，看一张“相似笔记放得近”的六边形地图或普通 Markdown 导航页就够了。
4. **会整理，比一味堆积更重要**：只加不删的关联会越来越吵。WaxGraph 让“被认可的关联”变强、让“没人用的关联”慢慢变弱，像休息时整理记忆一样。

## 2. 常见名词：说人话版

| 你会看到的词 | 它其实在做什么 | 代码在哪 |
|---|---|---|
| **地图方程（Infomap）** | 试着把笔记分成若干组，看哪种分组能用更短的话说清楚“我是怎么在这堆笔记里找东西的”；也会拿来做自动分组 | `topology.optimize_infomap` |
| **分层清晰度 H²** | 给“分组是否层次清楚”打分，辅助比较不同分法 | `topology.structural_entropy_2d` |
| **连接松紧（Ollivier-Ricci 曲率）** | 看两个主题之间是“跨区搭了座桥”（负值），还是“内容重复、挤成一团”（正值） | `topology.compute_ollivier_ricci` |
| **连接不同圈子的关键笔记（结构洞）** | 同时连接几个平时很少往来的主题的笔记 | `topology.compute_burt_holes` |
| **独立信息量（有效秩）** | 一个文件夹里到底有多少真正不同的内容；反复出现的模板文字不算 | `topology.diagnose_stream_redundancy` |
| **六边形主题地图（六边形 SOM）** | 把内容相近的笔记放到相邻格子；两边差别大的地方画一条粗线 | `topology.train_hex_som` + `cartography.write_honeycomb_html` |
| **笔记圈层与自动整理** | 把笔记分成“正在写 / 常用 / 长期沉淀 / 自动记录”四类，并借“能量”决定哪些关联该保留、哪些该慢慢淡掉 | `sleep.py` |
| **顺着链接找资料** | 先靠关键词或名称找到入口，再顺着相关笔记一路找；可以选把实战笔记和基础理论分开排 | `graph.search_md` |
| **先确认再加强（反馈门控）** | 自动发现的关联先算“待确认”；不同的人各确认一次，才会变成正式关联。被否决的会记住并撤回 | `sleep.nrem` + `sleep.record_feedback` |

> 关于“连接松紧”的一句说明：这里计算的是**内容相似程度造成的远近**，不是传统图论里按“跳几次链接”算的距离；所以数值适合互相比较排序，不要直接和论文里的绝对值对比。详见 [《背后的理论》](theory.zh-CN.md)第 3 章。

## 3. 数据怎么流

```text
  Markdown / Obsidian 笔记（只读，绝不改动）
          │
          ▼  scanner.py + embeddings.py（默认 tfidf-svd，也可接 ollama / openai / npz）
  连成一张网：写明了的链接 + 内容相近的邻居
          │
     ┌────┴───────────────────────────────┐
     ▼                                    ▼
  topology.py + cartography.py         graph.py（SQLite + 全文检索）
  ├─ honeycomb_map.html（可交互地图）     ├─ 搜索（wax_search，可分区）
  ├─ diagnosis.md（体检报告）             └─ 看相邻笔记（wax_neighbors）
  └─ _maps/（普通 Markdown 导航页）
                                          │
                                          ▼  sleep.py + mcp_server.py
                                       自动整理 / 反馈确认 / 给 AI 助手用的 MCP 接口
```

## 4. 想继续了解

- [《背后的理论》长文](theory.zh-CN.md) —— 每个设计决策的理由、公式推导与已知局限（开头有不懂数学也能读的速览）
- [MCP 接入指南](mcp-integration.zh-CN.md) —— 把 WaxGraph 接到 Claude Code / Cursor / DeepSeek Harness
- [参与贡献](../CONTRIBUTING.zh-CN.md) —— 四条底线与开发说明
