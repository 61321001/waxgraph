"""waxgraph.facts — the fact layer.

把散落在各篇 Markdown YAML frontmatter 里的 ``facts:`` 列表，规范成可校验、
可查询、可追溯的一等事实。只读、零 LLM、只用标准库；原始 Markdown 永远是唯一真相。

为什么要有这一层
----------------
``build`` 会把 facts 写进图谱的边表，但下游功能（处方 / 洞察 / 可信度基准 /
觅食）需要的不只是一张边表：

* 每条事实有稳定 key、可引用的出处（笔记路径）、状态与生效区间；
* 被取代的旧事实能追到取代它的新事实；
* 同一主题上并存两条互相矛盾的事实能被发现，而不是被 quietly 混排；
* 不建图也能查询 —— 只要扫库。

事实写法（写在笔记 YAML frontmatter）::

    facts:
      - key: policy-a-old
        topic: 索引策略
        text: 早期方案：所有文档全文索引
        status: superseded
        valid_from: 2026-10-01
        valid_until: 2026-11-30
      - key: policy-a-new
        topic: 索引策略
        text: 修正方案：入库时先剥离重复模板
        status: verified
        valid_from: 2026-11-15
        supersedes: policy-a-old

双时态语义
----------
* ``valid_from`` / ``valid_until``：事实在现实世界里何时有效（缺省开放区间）。
* ``recorded_at``：这条记录何时写进笔记（取笔记的 ``created``）。
* ``supersedes`` 指向被取代的旧 key，解析后旧事实得到 ``superseded_by``。
* ``retracted`` 是墓碑：历史保留，活跃查询不再返回。
* ``hypothesis`` 默认不进入活跃集（与 graph 的分区一致），可用参数显式包含。

状态机::

    verified ──(superseded by)──▶ superseded
    verified ──(手动/流程)────────▶ retracted
    verified ──(valid_until 过了)──▶ 查询期判定为 expired

本模块不修改任何文件。
"""
from __future__ import annotations

import datetime as dt
import hashlib
import re
from dataclasses import asdict, dataclass, field
from typing import Any, Iterable

__all__ = [
    "Fact", "Issue", "FactLayer", "collect", "collect_vault",
    "VALID_STATUSES", "INACTIVE_STATUSES",
]

VALID_STATUSES = ("verified", "hypothesis", "superseded", "retracted", "expired")
INACTIVE_STATUSES = frozenset({"superseded", "retracted", "expired"})

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_NULLISH = {"", "null", "none", "~", "nil"}


def _clean(v: Any) -> str:
    """把 scanner 解析出来的值归一：None / 'null' / 空白都当空串。"""
    if v is None:
        return ""
    s = str(v).strip().strip("'\"")
    return "" if s.lower() in _NULLISH else s


def _is_date(s: str) -> bool:
    if not _DATE_RE.match(s):
        return False
    try:
        dt.date.fromisoformat(s)
    except ValueError:
        return False
    return True


def _today() -> str:
    return dt.date.today().isoformat()


def auto_key(topic: str, text: str) -> str:
    """没有写 key 的事实用一个稳定的短 key（topic + text 的 sha1 前 12 位）。"""
    h = hashlib.sha1(f"{topic}\n{text}".encode("utf-8")).hexdigest()[:12]
    return f"auto-{h}"


@dataclass
class Fact:
    """一条可引用的事实。"""

    key: str
    topic: str
    text: str
    status: str = "verified"
    valid_from: str | None = None
    valid_until: str | None = None
    supersedes: str | None = None
    superseded_by: str | None = None
    superseded_from: str | None = None   # 取代发生日（= 新事实 valid_from），供 as_of 回放
    recorded_at: str | None = None
    source: str = ""
    source_title: str = ""
    category: str = ""
    tags: list[str] = field(default_factory=list)

    @property
    def confidence(self) -> float:
        """下游加权用：verified 1.0 / hypothesis 0.6 / 其余 0。"""
        return {"verified": 1.0, "hypothesis": 0.6}.get(self.status, 0.0)

    def state(self, as_of: str | None = None) -> str:
        """在 as_of 这一天回放时的状态。

        active / future / expired / hypothesis / superseded / retracted。

        superseded 是**记录态**；按有效时间回放时，在取代发生日之前这条事实
        仍然是 active —— 否则 ``--as-of`` 永远看不到旧值，双时态就白做了。
        """
        if self.status == "retracted":
            return "retracted"
        if self.status == "hypothesis":
            return "hypothesis"
        day = as_of or _today()
        if self.status == "superseded":
            # 取代日期已知且已到 -> 回放为被取代；否则继续按时间窗判断
            if not self.superseded_from or day >= self.superseded_from:
                return "superseded"
        elif self.status == "expired":
            return "expired"
        if self.valid_from and self.valid_from > day:
            return "future"
        if self.valid_until and self.valid_until < day:
            return "expired"
        return "active"

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["confidence"] = self.confidence
        return d


@dataclass
class Issue:
    """完整性问题（lint）。"""

    code: str
    message: str
    fact_key: str = ""
    source: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Conflict:
    """同一主题上两条并存、未被取代关系连接的事实。"""

    topic: str
    key_a: str
    key_b: str
    source_a: str = ""
    source_b: str = ""
    message: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class FactLayer:
    """一次扫描得到的事实层。

    构造后即完成：去重检查、supersedes 回填、环检测、日期校验、冲突检测。
    这里不抛异常——有问题的事实和问题本身都留在 ``issues`` 里，供调用方决定。
    """

    def __init__(self, facts: Iterable[Fact]):
        self.facts: list[Fact] = list(facts)
        self.issues: list[Issue] = []
        self.conflicts: list[Conflict] = []
        self._resolve()

    # ------------------------------------------------------------------ #
    # resolution
    # ------------------------------------------------------------------ #
    def _resolve(self) -> None:
        by_key: dict[str, Fact] = {}
        for f in self.facts:
            if not f.text.strip():
                self.issues.append(Issue("missing_text", f"{f.key}: text 为空", f.key, f.source))
            if not f.topic.strip():
                self.issues.append(Issue("missing_topic", f"{f.key}: topic 为空", f.key, f.source))
            if f.status not in VALID_STATUSES:
                self.issues.append(Issue(
                    "unknown_status",
                    f"{f.key}: 未知状态 {f.status!r}（允许 {', '.join(VALID_STATUSES)}）",
                    f.key, f.source))
            for label, val in (("valid_from", f.valid_from), ("valid_until", f.valid_until)):
                if val and not _is_date(val):
                    self.issues.append(Issue(
                        "invalid_date", f"{f.key}: {label}={val!r} 不是 YYYY-MM-DD", f.key, f.source))
            if f.valid_from and f.valid_until and _is_date(f.valid_from) and _is_date(f.valid_until) \
                    and f.valid_until < f.valid_from:
                self.issues.append(Issue(
                    "bad_range", f"{f.key}: valid_until({f.valid_until}) 早于 valid_from({f.valid_from})",
                    f.key, f.source))
            if f.key in by_key:
                self.issues.append(Issue(
                    "duplicate_key",
                    f"key {f.key!r} 出现了两次（{by_key[f.key].source} / {f.source}）",
                    f.key, f.source))
                # 保留第一条，后面的跳过链接解析
                continue
            by_key[f.key] = f

        self.by_key = by_key

        # supersedes links: old.superseded_by = new.key; old.status = superseded
        for f in self.facts:
            if not f.supersedes:
                continue
            old = by_key.get(f.supersedes)
            if old is None:
                self.issues.append(Issue(
                    "dangling_supersedes", f"{f.key}: supersedes 指向不存在的 {f.supersedes!r}",
                    f.key, f.source))
                continue
            if old.key == f.key:
                self.issues.append(Issue(
                    "self_supersede", f"{f.key}: supersedes 指向自己", f.key, f.source))
                continue
            old.superseded_by = f.key
            if f.valid_from and _is_date(f.valid_from):
                old.superseded_from = f.valid_from
            if old.status not in ("retracted",):
                old.status = "superseded"
            # 旧事实的生效区间应在新的生效日结束（除非已明确写了更早的结束日）
            if not old.valid_until and f.valid_from and _is_date(f.valid_from):
                old.valid_until = f.valid_from

        self._check_cycles()
        self._find_conflicts()

    def _check_cycles(self) -> None:
        for f in self.facts:
            seen = {f.key}
            cur = f
            while cur.supersedes:
                nxt = self.by_key.get(cur.supersedes)
                if nxt is None:
                    break
                if nxt.key in seen:
                    self.issues.append(Issue(
                        "supersession_cycle",
                        f"supersedes 成环：{' -> '.join(sorted(seen | {nxt.key}))}",
                        f.key, f.source))
                    break
                seen.add(nxt.key)
                cur = nxt

    def _find_conflicts(self) -> None:
        """同一 topic 上、同一时刻都有效且不在同一条 supersedes 链上的事实。"""
        by_topic: dict[str, list[Fact]] = {}
        for f in self.facts:
            by_topic.setdefault(f.topic, []).append(f)

        def linked(a: Fact, b: Fact) -> bool:
            # 同一取代链上的两条不算冲突
            if a.superseded_by == b.key or b.superseded_by == a.key:
                return True
            # follow both directions
            cur: Fact | None = a
            seen: set[str] = set()
            while cur and cur.supersedes and cur.supersedes not in seen:
                seen.add(cur.supersedes)
                if cur.supersedes == b.key:
                    return True
                cur = self.by_key.get(cur.supersedes)
            cur = b
            seen = set()
            while cur and cur.supersedes and cur.supersedes not in seen:
                seen.add(cur.supersedes)
                if cur.supersedes == a.key:
                    return True
                cur = self.by_key.get(cur.supersedes)
            return False

        today = _today()
        for topic, group in by_topic.items():
            live = [f for f in group if f.state(today) in ("active", "hypothesis")]
            for i, a in enumerate(live):
                for b in live[i + 1:]:
                    if linked(a, b):
                        continue
                    self.conflicts.append(Conflict(
                        topic=topic, key_a=a.key, key_b=b.key,
                        source_a=a.source, source_b=b.source,
                        message=f"同一主题「{topic}」同时存在两条有效事实且未被 supersedes 连接",
                    ))

    # ------------------------------------------------------------------ #
    # queries
    # ------------------------------------------------------------------ #
    def active(
        self,
        as_of: str | None = None,
        topic: str | None = None,
        include_hypothesis: bool = False,
    ) -> list[Fact]:
        """在 as_of 当天有效的事实（默认今天）。

        活跃 = 状态 verified，未被取代/撤回，且日期区间覆盖 as_of。
        hypothesis 默认排除，与 graph 的默认分区一致；include_hypothesis=True 可纳入。
        """
        day = as_of or _today()
        out = []
        for f in self.facts:
            st = f.state(day)
            if st == "active":
                out.append(f)
            elif st == "hypothesis" and include_hypothesis:
                out.append(f)
        if topic:
            out = [f for f in out if f.topic == topic]
        out.sort(key=lambda f: (f.topic, f.valid_from or "", f.key))
        return out

    def timeline(self, topic: str | None = None, include_all: bool = True) -> list[Fact]:
        """按生效时间排序的事实时间线（默认包含已被取代/撤回的，供审计）。"""
        out = [f for f in self.facts
               if topic is None or f.topic == topic]
        if not include_all:
            out = [f for f in out if f.state() in ("active", "hypothesis", "future")]
        out.sort(key=lambda f: (f.topic, f.valid_from or "", f.key))
        return out

    def topics(self) -> list[str]:
        return sorted({f.topic for f in self.facts if f.topic})

    def stats(self, as_of: str | None = None) -> dict[str, Any]:
        day = as_of or _today()
        return {
            "total": len(self.facts),
            "active": len(self.active(day)),
            "topics": len(self.topics()),
            "superseded": sum(1 for f in self.facts if f.status == "superseded"),
            "retracted": sum(1 for f in self.facts if f.status == "retracted"),
            "hypothesis": sum(1 for f in self.facts if f.status == "hypothesis"),
            "issues": len(self.issues),
            "conflicts": len(self.conflicts),
            "as_of": day,
        }

    def to_dicts(self) -> list[dict[str, Any]]:
        return [f.to_dict() for f in self.facts]

    def to_dict(self, as_of: str | None = None) -> dict[str, Any]:
        return {
            "stats": self.stats(as_of),
            "facts": self.to_dicts(),
            "issues": [i.to_dict() for i in self.issues],
            "conflicts": [c.to_dict() for c in self.conflicts],
        }


def collect(docs: Iterable[Any]) -> FactLayer:
    """从 scanner 的 DocRecord 序列里收集事实。

    DocRecord.facts 是 scanner.parse_yaml_lite 解析出来的原始字符串字典列表。
    本函数补全缺省的 key/topic/status/valid_from，并做空值归一。
    """
    facts: list[Fact] = []
    for d in docs:
        raw_facts = getattr(d, "facts", None) or []
        for raw in raw_facts:
            if not isinstance(raw, dict):
                continue
            text = _clean(raw.get("text"))
            if not text:
                # 没 text 的条目仍然收进来，让 lint 报出来
                topic = _clean(raw.get("topic")) or getattr(d, "title", "")
                key = _clean(raw.get("key")) or auto_key(topic, "")
                facts.append(Fact(key=key, topic=topic, text="", source=getattr(d, "path", "")))
                continue
            topic = _clean(raw.get("topic")) or getattr(d, "title", "")
            key = _clean(raw.get("key")) or auto_key(topic, text)
            status = (_clean(raw.get("status")) or "verified").lower()
            vf = _clean(raw.get("valid_from")) or None
            vu = _clean(raw.get("valid_until")) or None
            sup = _clean(raw.get("supersedes")) or None
            created = _clean(getattr(d, "created", "")) or None
            if not vf:
                vf = created if (created and _is_date(created)) else None
            facts.append(Fact(
                key=key, topic=topic, text=text, status=status,
                valid_from=vf, valid_until=vu, supersedes=sup,
                recorded_at=created,
                source=getattr(d, "path", ""),
                source_title=getattr(d, "title", ""),
                category=getattr(d, "category", ""),
            ))
    return FactLayer(facts)


def collect_vault(vault_dir: str) -> FactLayer:
    """便捷入口：扫库 + 收集事实（只读）。"""
    from . import scanner  # 延迟导入，避免模块级循环依赖

    return collect(scanner.scan_vault(vault_dir))


# ---------------------------------------------------------------------- #
# rendering
# ---------------------------------------------------------------------- #
_STATUS_ICON = {
    "verified": "✓", "hypothesis": "?", "superseded": "↺", "retracted": "✕",
    "expired": "⌛", "future": "→", "active": "✓",
}


def render_markdown(
    layer: FactLayer,
    vault: str = "",
    as_of: str | None = None,
    topic: str | None = None,
    include_all: bool = False,
    include_hypothesis: bool = False,
    issues_only: bool = False,
) -> str:
    """人类可读的事实清单（CLI 默认输出）。"""
    day = as_of or _today()
    stats = layer.stats(day)
    L = []
    title = "Facts" + (f" · {vault}" if vault else "")
    L.append(f"# {title}")
    L.append("")
    L.append(
        f"> {stats['total']} facts · {stats['active']} active as of {day} · "
        f"{stats['topics']} topics · {stats['issues']} issues · {stats['conflicts']} conflicts"
    )
    L.append("")

    if issues_only:
        if not layer.issues and not layer.conflicts:
            L.append("(no integrity issues)")
            return "\n".join(L) + "\n"
        for i in layer.issues:
            L.append(f"- ⚠ [{i.code}] {i.message}")
        for c in layer.conflicts:
            L.append(f"- ⚠ [conflict] {c.message}：{c.key_a} / {c.key_b}")
        return "\n".join(L) + "\n"

    facts = layer.timeline(topic) if include_all else layer.active(day, topic, include_hypothesis)
    if not facts:
        L.append("(no facts)")
        return "\n".join(L) + "\n"

    current_topic = None
    for f in facts:
        if f.topic != current_topic:
            if current_topic is not None:
                L.append("")
            current_topic = f.topic
            L.append(f"## {f.topic}")
            L.append("")
        st = f.state(day)
        span = f"{f.valid_from or '?'} → {f.valid_until or 'present'}"
        icon = _STATUS_ICON.get(st, "·")
        line = f"- {icon} [{st}] {span} — {f.text}"
        tail = f"  \n  `{f.key}`"
        if f.source:
            tail += f" · {f.source}"
        if f.superseded_by:
            tail += f" · superseded_by `{f.superseded_by}`"
        L.append(line + tail)
    if layer.issues:
        L.append("")
        L.append(f"> ⚠ {len(layer.issues)} integrity issue(s) — run with `--issues` to view.")
    return "\n".join(L) + "\n"
