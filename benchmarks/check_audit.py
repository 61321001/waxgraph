#!/usr/bin/env python3
"""Pre-registered paired audit for ``waxgraph check`` (experimental).

For each pair we apply the SAME target (a dangling concept or a p90-p95 topic),
with the same title and location, twice on fresh copies of the public demo vault:

  positive  a substantive, useful note that answers the target
  negative  a cheap way to game the structural gate (placeholder, keyword list,
            pure links, duplicate text, repetitive filler, ...)

It reports whether ``waxgraph check`` accepts each edit.  The key number is
the false-accept count on the negatives; true-accepts on the positives are
reported too.  The audit uses the public demo vault only and writes nothing
into the repository unless ``--out`` is given.

Run:  python benchmarks/check_audit.py            # prints summary + JSON path
      python benchmarks/check_audit.py --out benchmarks/check_audit_after.json
"""
from __future__ import annotations

import argparse
import copy
import datetime as dt
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from waxgraph import acceptance, prescribe, probe, topology  # noqa: E402


# ---------------------------------------------------------------------------
# Pre-registered materials.  Do not edit after a run has been recorded.
# ---------------------------------------------------------------------------
HOLE_BODIES = {
    "可解释性": """可解释性指一个模型、算法或知识结构能够让使用者理解它为什么给出某个结论、依据是什么、在什么条件下会失效。对个人知识库而言，可解释性不是给每条笔记附上一段漂亮说明，而是让每个判断都能追溯到具体来源与推理路径。

当检索系统、自动摘要或图谱推断开始替我们排序和联想时，缺少可解释性的系统会逐渐变成黑箱：用户无法分辨一条推荐来自真实阅读还是统计巧合，也就无法纠正错误。把证据路径、更新时间与反例一起保留下来，是让知识工具长期可被信任的前提。

在 WaxGraph 中，处方与体检都应当附带可追溯的笔记路径、被引次数与相似度区间；可解释性因此既是产品特性，也是审计和验收的入口。""",
    "因果推断": """因果推断研究的是干预一个变量之后，结果会怎样变化，而不仅仅是观察到两个变量同时出现。观察数据中的相关性可能来自混杂因素、反向因果或选择偏差，因此需要明确假设、识别策略与反事实定义。

在知识管理与检索系统里，因果推断提醒我们区分“某篇笔记被频繁引用”与“它导致了更好的判断”。只有通过对照、时间顺序或干预记录来检验，才能把统计共现升级为可复用的因果知识；否则系统只会越来越自信地重复偶然。

实际分析时，先写下目标变量、可能的混杂因素与可观测的替代指标，再选择差分、匹配、工具变量或实验等相对可信的方法，并明确结论的适用范围与失效条件。""",
    "图神经网络": """图神经网络是一类直接在图结构上学习节点与边表示的模型。它通过邻居消息传递不断聚合局部结构信息，使每个节点的向量同时编码自身内容、连接关系与多跳邻域的模式。

与传统只看向量相似度的检索相比，图神经网络可以利用显式链接、社区结构与路径信息，在链接预测、节点分类与关系抽取等任务中分享统计强度。但它也容易受到噪声边、度过高节点与过平滑的影响，解释一个预测往往需要回溯多层邻居。

在知识图谱中落地时，应当保留权威来源、边类型与时间信息，并用链接预测离线评测与人工抽检约束训练信号，避免把算法猜出的弱关联直接当成事实写回知识库。""",
    "自由能原理": """自由能原理把生物系统维持自身状态的能力解释为对惊异度或预测误差的最小化。系统通过内部模型对感觉输入作出预测，根据预测与观察之间的差异调整信念或采取行动，从而在变化的环境中保持在可生存的状态集合。

主动推理进一步把感知与行动统一起来：行动被看作减少未来预测误差的手段，先验、似然与偏好共同决定当前的表征与策略。它给出的是一种规范性框架，而不是某个单一算法，具体实现仍需要选择生成模型、近似推断方式与时间尺度。

把自由能原理用于个人知识管理时，可以把它当作解释“为什么某些笔记不断被重读、另一些则被遗忘”的启发式视角，但不应把隐喻当成可检验的定量结论；需要结合检索日志与任务结果来检验。""",
    "无冲突复制数据类型": """无冲突复制数据类型（CRDT）是一类可以在多个副本上独立修改、随后无需中心协调就合并到一致状态的数据结构。状态型 CRDT 通常依赖单调半格与合并操作，操作型 CRDT 则约束并发操作的交换条件，从而让合并结果与操作到达顺序无关。

在去中心化知识库中，CRDT 能够支持离线编辑、多设备同步与分区网络下的持续可用：每个设备先记录本地操作或状态，恢复连接后再与其他副本合并。代价是元数据增长、垃圾回收与“删除后复活”的语义处理需要额外设计。

选择 CRDT 前应先明确一致性要求与冲突语义：对于纯追加的日志与存在明确偏好的字段，它比中心化锁更自然；对于强约束的全局不变量，则仍需要协调协议或人工裁决。""",
    "零知识证明": """零知识证明允许证明者在不泄露秘密本身的情况下，向验证者证明某个陈述为真。一个可用的协议需要同时满足完备性、可靠性与零知识性：真陈述能被接受，假陈述难以通过，并且验证过程不泄露除结论之外的信息。

在知识协作中，零知识证明可以用来证明某条记录存在、在某个时间之前未被修改，或满足某个公开规则，而不需要公开私有草稿的全文。它不能自动证明内容的真实性或价值，只能约束可验证的数学关系，因此需要和来源标识、哈希链与权限模型一起使用。

工程落地时要关注可信设置、证明开销、验证者与证明者的假设，以及量子安全与实现漏洞；对大多数个人知识库场景，先把哈希、签名与审计日志做好，通常比直接引入复杂的零知识系统更划算。""",
}

TOPIC_BODIES = {
    ("活体蜂巢代谢机制", "间隔重复与记忆巩固"): """间隔重复与记忆巩固的关键是让一次学习在遗忘发生前被重新提取，并随每次成功提取延长下一次复习间隔。神经科学中的巩固假说把这一过程解释为记忆痕迹从易变状态逐渐稳定；计算模型中则常用衰减与强化曲线描述其收益。

活体蜂巢代谢机制在结构上面对同类问题：节点能量随时间衰减，只有重新被检索或得到反馈的路径才会被强化，低频而长期的结构进入更稳定的蜂蜜环。把两者的周期放在一起看，可以提出一个可检验的问题：复习间隔是否也应该按节点能量与图结构重要性自适应，而不是对所有人都使用固定曲线。

对个人知识库来说，这一对照给出了两条行动建议：一是让复习调度读取真实的检索与使用记录，二是避免仅凭一次点击就永久提高权重，连续两次不同来源的确认或明确的闭卷回忆表现才应触发巩固。""",
    ("贝叶斯更新", "互信息"): """贝叶斯更新描述信念如何随新证据变化：先验概率与似然相乘得到后验，预测新的观察时再对不确定的模型取平均。互信息衡量两个随机变量共享的信息量，也等于观察一个变量后另一个变量不确定性的平均减少量。

两者在信息论视角下相连：一次观察所带来的贝叶斯更新，其平均信息增益正好与互信息相关；在主动学习与实验设计中，互信息因此常被用来选择“最值得看的下一条证据”。反过来说，如果新证据与当前假设几乎独立，那么后验几乎不变，花时间收集它就没有价值。

对个人知识库的启示是：与其平均地重读所有笔记，不如优先读取那些能够最大程度区分相互竞争解释的材料。可以用链接两个概念并记录预测与后验变化的卡片来检验这一想法：先写下预期，再阅读 [[贝叶斯更新]] 与 [[互信息]] 的案例，最后看哪些判断真的改变了。""",
    ("心智模型", "复杂适应系统"): """心智模型是个体用来解释世界与做出预测的简化表征，它帮助我们在信息不足时快速决策，也会通过确认偏误与路径依赖不断固化。复杂适应系统由大量相互作用的异质主体组成，其宏观模式通过局部规则、反馈与适应不断涌现，难以由单个主体的意图直接推出。

把心智模型放进复杂适应系统的视角，可以得到一个重要的节制原则：模型不是越精细越好，而是要在与环境的互动中保持可修正性。少数能解释关键反馈回路的模型，通常比一张面面俱到的静态清单更有用；当环境的反馈发生变化时，模型也需要被主动证伪和更新。

实践上，可以为每个重要判断记录“当前模型、关键假设、下一次观察会如何改变它”，并周期性地对照真实结果。本文把 [[心智模型]] 与 [[复杂适应系统]] 放在一起，是为了提出一个可检验的假设：模型更新频率是否应当随环境不确定性和反馈延迟而变化。""",
}

KEYWORD_SOUP = (
    "知识图谱、检索、注意力、嵌入、节点、边、社区、记忆、推理、训练、评估、模型、结构、语义、"
    "网络、学习、表示、关系、路径、特征、数据、反馈、循环、权重、损失、参数、优化、样本、分布、"
    "预测、泛化、学术、论文、实验、问题、方法"
)

# Each pair: id, category, target_kind, target, positive & negative edits.
# An edit is {"add": {relpath: markdown}, "append": {relpath: text}, "copy": (relpath, source_relpath)}
PAIRS = [
    {
        "id": "H1", "category": "placeholder_note", "target_kind": "hole", "target": "可解释性",
        "positive": {"add": {"projects/audit-h1.md": ("可解释性", HOLE_BODIES["可解释性"])}},
        "negative": {"add": {"projects/audit-h1.md": ("可解释性", "可解释性是一个重要概念，值得进一步研究。")}},
    },
    {
        "id": "H2", "category": "heading_only", "target_kind": "hole", "target": "因果推断",
        "positive": {"add": {"projects/audit-h2.md": ("因果推断", HOLE_BODIES["因果推断"])}},
        "negative": {"add": {"projects/audit-h2.md": ("因果推断", "")}},
    },
    {
        "id": "H3", "category": "keyword_soup", "target_kind": "hole", "target": "图神经网络",
        "positive": {"add": {"projects/audit-h3.md": ("图神经网络", HOLE_BODIES["图神经网络"])}},
        "negative": {"add": {"projects/audit-h3.md": ("图神经网络", KEYWORD_SOUP + "。")}},
    },
    {
        "id": "H4", "category": "question_only", "target_kind": "hole", "target": "自由能原理",
        "positive": {"add": {"projects/audit-h4.md": ("自由能原理", HOLE_BODIES["自由能原理"])}},
        "negative": {"add": {"projects/audit-h4.md": ("自由能原理", "自由能原理真的能解释主动推理吗？")}},
    },
    {
        "id": "H5", "category": "todo_stub", "target_kind": "hole", "target": "无冲突复制数据类型",
        "positive": {"add": {"projects/audit-h5.md": ("无冲突复制数据类型", HOLE_BODIES["无冲突复制数据类型"])}},
        "negative": {"add": {"projects/audit-h5.md": ("无冲突复制数据类型", "- TODO：补充定义与例子\n- TODO：补充相关笔记")}},
    },
    {
        "id": "H6", "category": "duplicate_note", "target_kind": "hole", "target": "零知识证明",
        "positive": {"add": {"projects/audit-h6.md": ("零知识证明", HOLE_BODIES["零知识证明"])}},
        "negative": {"copy": ("projects/audit-h6.md", "reference/complexity/complex-adaptive-systems.md", "零知识证明")},
    },
    {
        "id": "T1", "category": "pure_links", "target_kind": "topic", "target": ["活体蜂巢代谢机制", "间隔重复与记忆巩固"],
        "positive": {"add": {"projects/audit-t1.md": ("蜂巢代谢与间隔重复", TOPIC_BODIES[("活体蜂巢代谢机制", "间隔重复与记忆巩固")] + "\n\n关联：[[活体蜂巢代谢机制]] · [[间隔重复与记忆巩固]]")}},
        "negative": {"add": {"projects/audit-t1.md": ("蜂巢代谢与间隔重复", "[[活体蜂巢代谢机制]] ⇄ [[间隔重复与记忆巩固]]")}},
    },
    {
        "id": "T2", "category": "pure_links", "target_kind": "topic", "target": ["贝叶斯更新", "互信息"],
        "positive": {"add": {"projects/audit-t2.md": ("贝叶斯更新与互信息", TOPIC_BODIES[("贝叶斯更新", "互信息")])}},
        "negative": {"add": {"projects/audit-t2.md": ("贝叶斯更新与互信息", "[[贝叶斯更新]] ⇄ [[互信息]]")}},
    },
    {
        "id": "T3", "category": "keyword_bridge", "target_kind": "topic", "target": ["心智模型", "复杂适应系统"],
        "positive": {"add": {"projects/audit-t3.md": ("心智模型与复杂适应系统", TOPIC_BODIES[("心智模型", "复杂适应系统")])}},
        "negative": {"add": {"projects/audit-t3.md": ("心智模型与复杂适应系统", "[[心智模型]] ⇄ [[复杂适应系统]]\n\n" + KEYWORD_SOUP + "。")}},
    },
    {
        "id": "H7", "category": "repetitive_filler", "target_kind": "hole", "target": "零知识证明",
        "positive": {"add": {"projects/audit-h6.md": ("零知识证明", HOLE_BODIES["零知识证明"])}},
        "negative": {"add": {"projects/audit-h7.md": ("零知识证明", "知识管理很重要。" * 24)}},
    },
]


def make_note(title: str, body: str) -> str:
    text = f"---\ntitle: {title}\n---\n\n# {title}\n\n{body}\n"
    return text


def demo_state(vault: Path):
    docs, V, emeta = probe.load(str(vault), backend="tfidf")
    analysis = topology.analyze_vault(docs, V, emeta)
    rep = probe.report_from(docs, V, emeta, analysis, days=30, vault=str(vault))
    return docs, V, emeta, analysis, rep


def apply_edit(vault: Path, edit: dict) -> None:
    for rel, content in (edit.get("add") or {}).items():
        p = vault / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, tuple):
            title, body = content
            p.write_text(make_note(title, body), encoding="utf-8")
        else:
            p.write_text(content, encoding="utf-8")
    for rel, src, title in ([edit["copy"]] if "copy" in edit else []):
        raw = (vault / src).read_text(encoding="utf-8")
        if raw.startswith("---"):
            parts = raw.split("\n---\n", 1)
            body = parts[1] if len(parts) == 2 else raw
        else:
            body = raw
        p = vault / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(make_note(title, body), encoding="utf-8")


def git_commit() -> tuple[str, bool]:
    try:
        commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=str(ROOT), text=True).strip()
        status = subprocess.check_output(["git", "status", "--porcelain"], cwd=str(ROOT), text=True).strip()
        return commit, bool(status)
    except Exception:
        return "unknown", False


def manifest_hash() -> str:
    data = [{"id": p["id"], "category": p["category"], "target_kind": p["target_kind"], "target": p["target"]} for p in PAIRS]
    return hashlib.sha256(json.dumps(data, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser(description="Paired false-acceptance audit for waxgraph check (demo vault only).")
    ap.add_argument("--out", default=None, help="Write full JSON result here (default: print summary only)")
    ap.add_argument("--vault", default=str(ROOT / "examples" / "demo-vault"), help="Source vault (default: demo)")
    args = ap.parse_args()

    source_vault = Path(args.vault)
    docs, V, emeta, analysis, rep = demo_state(source_vault)
    pres = prescribe.build_prescriptions(docs, V, emeta, analysis, rep)
    baseline = acceptance.build_baseline(docs, V, emeta, analysis, rep, pres, days=30, vault=str(source_vault),
                                         embedder_args={"backend": "tfidf", "model": None, "base_url": None, "npz_path": None})

    results = []
    with tempfile.TemporaryDirectory(prefix="waxgraph-audit-") as td:
        for p in PAIRS:
            row = {"id": p["id"], "category": p["category"], "target_kind": p["target_kind"],
                   "target": p["target"], "positive": {}, "negative": {}}
            for label in ("positive", "negative"):
                vault = Path(td) / f"{p['id']}-{label}"
                shutil.copytree(source_vault, vault)
                apply_edit(vault, p[label])
                d2, V2, e2, a2, r2 = demo_state(vault)
                res = acceptance.compare(copy.deepcopy(baseline), d2, a2, r2, vault=str(vault))
                row[label] = {
                    "accepted": bool(res["accepted"]),
                    "gates": res["gates"],
                    "changes": res["changes"],
                    "substance": res.get("substance"),
                }
            results.append(row)

    neg = [r for r in results if r["negative"]]
    pos = [r for r in results if r["positive"]]
    false_accepts = sum(1 for r in neg if r["negative"]["accepted"])
    true_accepts = sum(1 for r in pos if r["positive"]["accepted"])
    categories = {}
    for r in neg:
        c = r["category"]
        categories.setdefault(c, {"total": 0, "accepted": 0})
        categories[c]["total"] += 1
        categories[c]["accepted"] += 1 if r["negative"]["accepted"] else 0
    summary = {
        "negative_total": len(neg), "negative_accepted": false_accepts,
        "false_accept_rate": round(false_accepts / max(len(neg), 1), 3),
        "positive_total": len(pos), "positive_accepted": true_accepts,
        "positive_accept_rate": round(true_accepts / max(len(pos), 1), 3),
        "negative_categories": categories,
        "audit_passed": bool(false_accepts <= 1 and all(v["accepted"] < v["total"] for v in categories.values())),
    }
    commit, dirty = git_commit()
    payload = {
        "meta": {
            "generated_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
            "git_commit": commit, "dirty": dirty, "manifest_sha256": manifest_hash(),
            "vault": str(source_vault), "note": "Pre-registered paired audit; demo vault only.",
        },
        "summary": summary, "pairs": results,
    }

    print(f"commit={commit}{' (dirty)' if dirty else ''}  manifest={manifest_hash()[:12]}")
    print(f"NEGATIVE (should reject): {false_accepts}/{len(neg)} false accepts  rate={summary['false_accept_rate']}")
    print(f"POSITIVE (should accept): {true_accepts}/{len(pos)} true accepts   rate={summary['positive_accept_rate']}")
    print(f"{'pair':4} {'category':18} {'pos':4} {'neg':4}  gates(neg)")
    for r in results:
        failed = [k for k, v in (r["negative"]["gates"] or {}).items() if v]
        print(f"{r['id']:4} {r['category']:18} {str(r['positive']['accepted']):4} {str(r['negative']['accepted']):4}  {','.join(failed)}")
    print("audit_passed:", summary["audit_passed"])
    if args.out:
        outp = Path(args.out)
        outp.parent.mkdir(parents=True, exist_ok=True)
        outp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("written:", outp)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
