---
title: 混合检索与双时态图谱
aliases: [Hybrid Retrieval, 双时态图谱, hybrid-retrieval-bitemporal]
category: projects
ring: brood
tags: [project, retrieval, bitemporal, pagerank]
created: 2026-10-18
facts:
  - key: retrieval-v1
    topic: 图谱检索策略
    text: 初版检索：全局统一 PageRank 排序，基础百科与实战项目混排输出
    status: superseded
    valid_from: 2026-10-18
    valid_until: 2026-11-20
    supersedes: null
  - key: retrieval-v2
    topic: 图谱检索策略
    text: 升级检索：采用分区个性化 PageRank，辅区基础理论上限 3 条且不挤占主区名额
    status: verified
    valid_from: 2026-11-20
    supersedes: retrieval-v1
---

# 混合检索与双时态图谱（Hybrid Retrieval & Bi-Temporal Graph）

在规模逐渐增长的个人与团队知识库中，单一的关键词搜索或纯语义相似度排序常常难以同时兼顾查全率与时效性。本模块基于轻量级单文件 SQLite 数据库，将全文倒排索引（FTS5 BM25）、名称与别名精确匹配以及图上随机游走结合起来，形成面向知识工作流的多通道混合检索引擎（Hybrid Retrieval Engine）。

检索流程采用倒数排名融合（Reciprocal Rank Fusion, RRF）汇总多路种子节点，随后在图谱局部子图上执行分区个性化 PageRank（Partitioned Personalized PageRank）。早期版本使用全局统一排序，结果高频被引用的基础百科条目频繁占据前列，挤占了真正需要参考的项目设计文档。升级后的分区排序将结果明确划分为主区与辅区：主区专注返回项目实战与当前生效的事实，辅区则按需提供最多 3 条跨学科理论骨架作为思维脚手架。

针对知识结论随时间演进的真实场景，系统引入了双时态图谱（Bi-Temporal Graph）数据模型。每条结构化事实边同时记录有效时间区间（Valid Time，即现实中结论生效的起止日期）与事务记录时间（Transaction Time，即写入或作废该记录的时刻）。当新结论取代旧方案时，系统不会物理删除旧边，而是将其状态置为已替代并指向新边编号；当某条事实被证实有误时，则采用墓碑撤回（Tombstone Retraction）永久标记，防止历史误判在后续重建中死灰复燃。

借助这一双时态设计，使用者既可以在日常查询中默认过滤已失效结论，避免过时规则干扰判断，也可以通过指定历史时间点（As-Of Query）精准回放某个过去日期的知识切片，为项目复盘与因果审计提供可信依据。

## 关联知识

- [[知识蜂巢架构设计]] — 定义了本检索引擎所服务的整体三环架构与只读分层边界
- [[活体蜂巢代谢机制]] — 读取本模块记录的检索日志以驱动节点能量增强与衰减
- [[认知决策审计工作流]] — 利用本模块的历史时间切片回放功能进行重大决策复盘
- [[复杂网络]] — 为个性化 PageRank 游走与局部子图扩散提供网络动力学基础
- [[信息熵]] — 衡量检索结果分布的不确定性与不同通道种子融合的信息收益
- [[贝叶斯更新]] — 与双时态事实迭代机制同构，均强调依据新证据修正既有信念
