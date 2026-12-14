[English](architecture.md) · **简体中文**

# WaxGraph 架构与理论基础

WaxGraph 把任意一个普通的 Markdown / Obsidian 文件夹变成一个**自组织的知识系统**——既不修改你的原始笔记，也不需要为每个片段调用昂贵的 LLM 抽取。

## 1. 核心架构哲学

1. **数学先行，LLM 最后**：在花掉第一个 LLM token 之前，先用显式链接 + 嵌入 + 信息论 + 图几何，把知识库的拓扑骨架精确地算出来。
2. **源不可变，蜡层可重建**：Markdown 文件是唯一且不被触碰的真相来源。所有派生结构——`waxgraph.db`（SQLite）、`honeycomb_map.html`、`_maps/`、以及五维信息素状态——全部落在 `.waxgraph/` 里，随时可以删掉重建。
3. **图给机器，地图给人**：机器通过个性化 PageRank 在双时态 SQLite 图上行走；人通过一张拓扑保持的二维六边形蜂巢地图（`Hex-SOM`）和可导航的 Markdown 内容地图（`_maps/`）浏览。
4. **代谢优于堆积**：没有衰减和验证门控，持续增长的知识图谱必然染上**边膨胀**和**幻觉回音室**。WaxGraph 把正向强化与指数衰减、墓碑撤回、验证门控赫布晋升配对使用。

## 2. 理论支柱与代码的对应关系

| 理论支柱 | 文献来源 | WaxGraph 中的实现 |
|---|---|---|
| **地图方程（Infomap）** | Rosvall & Bergstrom（随机游走的 MDL） | `topology.optimize_infomap` —— 找到使每步比特数最小的多级领域，并与你现有的文件夹树对比 |
| **二维结构熵 $H^2$** | Li & Pan（IEEE TIT 2016） | `topology.structural_entropy_2d` —— 量化层级结构的不确定性 |
| **Ollivier-Ricci 曲率（$\kappa$）** | 图上的离散 Ricci 曲率 | `topology.compute_ollivier_ricci` —— 对数域 Sinkhorn 最优传输，区分冗余簇（$\kappa>0$）与跨界桥（$\kappa<0$） |
| **结构洞** | Ronald Burt (1992) | `topology.compute_burt_holes` —— 有效规模与约束系数识别跨学科枢纽笔记 |
| **有效秩（样板行审计）** | Roy & Vetterli (2007) | `topology.diagnose_stream_redundancy` —— 感知各向异性的去均值余弦 + 剥离样板行后的词频有效秩 |
| **六边形自组织映射** | Kohonen SOM + U-Matrix | `topology.train_hex_som` + `cartography.write_honeycomb_html` —— 带语义分水岭脊线的二维蜂巢格网 |
| **踪迹协调与同心分区** | Grassé (1959)；Camazine (1991) | `sleep.py` —— 五维局部信息素（`ring`、`energy`、`info_gain`、`tension`、`curvature`）驱动育儿区 / 花粉带 / 储蜜区的迁徙 |
| **海马体式联想检索** | HippoRAG 2（ICML 2025） | `graph.search_md` —— FTS5 BM25 + 名称/实体 RRF 种子 → 分区个性化 PageRank（主区 vs. 辅区） |
| **双时态替代与墓碑** | Graphiti / Zep | `graph.py` —— `valid_from/valid_until/superseded_by` + `retract_fact` 墓碑 + `graph_version` CAS 乐观锁 |
| **计算睡眠与验证门控** | Letta sleep-time compute | `sleep.nrem` + `sleep.record_feedback` —— 滚动备份、能量衰减、猜想晋升阈值、`rejected_edges` 拒绝记忆 |

> 关于曲率的一句诚实说明：教科书上的 Ollivier-Ricci 曲率使用图上的跳数距离，WaxGraph 使用语义距离 $d(u,v)=1-\cos(\mathbf{v}_u,\mathbf{v}_v)$。因此这里的 $\kappa$ 应读作**语义绕路成本的相对排序信号**，不能与文献中的绝对数值直接比较。详细理由见[《背后的理论》](theory.zh-CN.md)第 3 章。

## 3. 数据流

```text
  Markdown / Obsidian 知识库（只读）
          │
          ▼  scanner.py + embeddings.py（tfidf-svd / ollama / openai / npz）
  双通道混合图（显式 wikilink + 余弦 kNN）
          │
     ┌────┴───────────────────────────────┐
     ▼                                    ▼
  topology.py + cartography.py         graph.py（SQLite + FTS5）
  ├─ honeycomb_map.html（Hex-SOM）      ├─ 分区 PPR（wax_search）
  ├─ diagnosis.md（Infomap/曲率/H²）    ├─ 双时态回放（wax_timeline）
  └─ _maps/（Obsidian 内容地图层）      └─ 五维状态检视（wax_neighbors）
                                          │
                                          ▼  sleep.py + mcp_server.py
                                       NREM 巩固 / 验证门控 / MCP stdio
```

## 4. 相关文档

- [《背后的理论》长文](theory.zh-CN.md) —— 每个设计决策的理由、公式推导与已知局限
- [MCP 接入指南](mcp-integration.zh-CN.md) —— 把 WaxGraph 接到 Claude Code / Cursor / DeepSeek Harness
- [贡献指南](../CONTRIBUTING.zh-CN.md) —— 四条不可妥协的底线
