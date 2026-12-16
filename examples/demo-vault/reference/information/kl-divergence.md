---
title: KL 散度
aliases: [KL Divergence, 相对熵]
category: reference
tags: [information, concept]
created: 2026-11-12
---

# KL 散度（Kullback–Leibler Divergence）

> 类型：概念 ｜ 学科：信息科学 ｜ 领域：信息论

KL 散度（Kullback–Leibler Divergence，又称相对熵，Relative Entropy）由所罗门·库尔贝克（Solomon Kullback）与理查德·莱布勒（Richard Leibler）于 1951 年提出，用于衡量同一概率空间上近似分布 $Q$ 偏离真实参考分布 $P$ 的信息差异：

$$D_{\mathrm{KL}}(P \| Q) = \sum_{x} P(x) \log_2 \frac{P(x)}{Q(x)}$$

从信源编码的视角理解 KL 散度最为直白：若某离散信源的真实概率分布为 $P$，最优编码平均长度是 $H(P)$；如果工程师误以为分布是 $Q$ 并据此设计最优前缀码，实际编码该信源时每个符号平均多浪费的比特数恰好就是 $D_{\mathrm{KL}}(P \| Q)$。依据吉布斯不等式，KL 散度恒大于等于 0，当且仅当两分布几乎处处相等时取零。

需要注意的是，KL 散度并不满足对称性（一般 $D_{\mathrm{KL}}(P\|Q) \neq D_{\mathrm{KL}}(Q\|P)$）也不满足三角不等式，因此它不是严格意义上的数学距离度量。这一不对称性在变分推断与生成模型训练中产生截然不同的行为：最小化前向散度 $D_{\mathrm{KL}}(P\|Q)$ 倾向于覆盖真实分布的全部峰值（质量覆盖，Mass-Covering），而最小化反向散度 $D_{\mathrm{KL}}(Q\|P)$ 则倾向于紧贴单一主峰（模式搜寻，Mode-Seeking）。

## 关联知识

- [[信息熵]] — 交叉熵等于真实分布的信息熵加上它与近似分布之间的 KL 散度
- [[信源编码定理]] — 赋予 KL 散度清晰的物理意义：模型错配导致的期望额外编码比特数
- [[互信息]] — 互信息可精确定义为联合分布相对于边缘乘积分布的 KL 散度
- [[最小描述长度]] — 模型参数逼近真实生成分布时的冗余编码损耗由相对熵刻画
- [[奥利维尔-里奇曲率]] — 与基于概率支撑集几何代价的 Wasserstein 最优传输距离形成对比
