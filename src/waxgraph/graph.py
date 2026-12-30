"""Pure-stdlib SQLite Knowledge Graph Engine for WaxGraph.

Design highlights:
  - Single-file SQLite WAL database (zero Neo4j, zero Docker, zero external DB drivers)
  - FTS5 BM25 + Name/Entity RRF seed retrieval (works cleanly for both English & CJK)
  - Optional partitioned Personalized PageRank (Main Zone: ranked notes;
    Bridge Zone: configured foundation categories, max 3)
  - Optimistic concurrency versioning (`meta.graph_version` CAS counter)
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import time
from collections import defaultdict, deque
from typing import Any

from .scanner import DocRecord, norm_name, tokenize

SCHEMA = """
CREATE TABLE IF NOT EXISTS nodes (
  id                TEXT PRIMARY KEY,
  kind              TEXT NOT NULL,          -- 'doc' | 'entity' | 'concept'
  label             TEXT NOT NULL,
  aliases_json      TEXT DEFAULT '[]',
  category          TEXT DEFAULT '',
  doc_path          TEXT,
  realm_id          INTEGER DEFAULT -1,
  ring              TEXT DEFAULT 'honey',   -- 'brood' | 'pollen' | 'honey' | 'honey_distill'
  energy            REAL DEFAULT 0.2,
  info_gain         REAL DEFAULT 0.5,
  tension           REAL DEFAULT 0.0,
  curvature         REAL DEFAULT 0.0,
  activation_count  INTEGER DEFAULT 0,
  last_activated_at TEXT,
  doc_sha256        TEXT DEFAULT '',
  updated_at        TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS edges (
  id                  INTEGER PRIMARY KEY AUTOINCREMENT,
  src                 TEXT NOT NULL,
  dst                 TEXT NOT NULL,
  rel                 TEXT NOT NULL,        -- 'related_to' | 'mentions' | 'bridge'
  fact_text           TEXT DEFAULT '',      -- edge note / description
  weight              REAL DEFAULT 1.0,
  source_kind         TEXT NOT NULL,        -- 'explicit' | 'semantic_bridge' | 'gedig_hook' | 'manual'
  status              TEXT DEFAULT 'verified', -- 'verified' | 'hypothesis' | 'expired'
  recorded_at         TEXT NOT NULL,
  invalidated_at      TEXT,
  provenance_path     TEXT DEFAULT '',
  last_activated_at   TEXT,
  activation_count    INTEGER DEFAULT 0,
  verified_count      INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS rejected_edges (
  pair_key    TEXT PRIMARY KEY,             -- canonical sorted "src||dst"
  rel         TEXT NOT NULL,
  rejected_at TEXT NOT NULL,
  note        TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS retrieval_log (
  id                  INTEGER PRIMARY KEY AUTOINCREMENT,
  ts                  TEXT NOT NULL,
  tool                TEXT NOT NULL,
  query               TEXT NOT NULL,
  seed_nodes_json     TEXT DEFAULT '[]',
  returned_nodes_json TEXT DEFAULT '[]',
  feedback            TEXT
);

CREATE TABLE IF NOT EXISTS feedback_events (
  id         INTEGER PRIMARY KEY AUTOINCREMENT,
  edge_id    INTEGER NOT NULL,
  verdict    TEXT NOT NULL,                 -- 'accepted' | 'rejected'
  actor      TEXT NOT NULL,                 -- caller-supplied identity (not authenticated)
  evidence   TEXT DEFAULT '',
  note       TEXT DEFAULT '',
  idem_key   TEXT UNIQUE,
  via        TEXT DEFAULT 'mcp',          -- 'mcp' (agent signal) | 'web' (human review)
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS meta (
  key   TEXT PRIMARY KEY,
  value TEXT NOT NULL
);

CREATE VIRTUAL TABLE IF NOT EXISTS docs_fts USING fts5(
  node_id UNINDEXED,
  title,
  body,
  tokenize='unicode61'
);

CREATE INDEX IF NOT EXISTS idx_edges_src ON edges(src);
CREATE INDEX IF NOT EXISTS idx_edges_dst ON edges(dst);
CREATE INDEX IF NOT EXISTS idx_edges_status ON edges(status);
CREATE INDEX IF NOT EXISTS idx_nodes_kind_label ON nodes(kind, label);
"""


def _today() -> str:
    return time.strftime("%Y-%m-%d")


def _now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def connect(db_path: str, readonly: bool = True) -> sqlite3.Connection:
    if readonly:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=5)
        conn.execute("PRAGMA busy_timeout=5000")
    else:
        os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
        conn = sqlite3.connect(db_path, timeout=30)
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=30000")
    conn.row_factory = sqlite3.Row
    return conn


def get_graph_version(conn: sqlite3.Connection) -> int:
    row = conn.execute("SELECT value FROM meta WHERE key='graph_version'").fetchone()
    return int(row[0]) if row else 0


def bump_graph_version_cas(conn: sqlite3.Connection, expected_version: int) -> int:
    """Optimistic concurrency check (CAS): raises RuntimeError if another writer committed first."""
    cur = get_graph_version(conn)
    if cur != expected_version:
        raise RuntimeError(f"Optimistic lock conflict: expected graph_version={expected_version}, actual={cur}")
    nxt = cur + 1
    conn.execute("INSERT OR REPLACE INTO meta VALUES ('graph_version', ?)", (str(nxt),))
    return nxt


def _fts_query(text: str) -> str:
    toks = [t for t in dict.fromkeys(tokenize(text)) if len(t) >= 2][:12]
    if not toks:
        return ""
    return " OR ".join(f'"{t}"' for t in toks)


def build_graph_db(
    docs: list[DocRecord],
    analysis: dict[str, Any],
    db_path: str,
    foundation_categories: set[str] | None = None,
) -> dict[str, Any]:
    """Build or rebuild a fresh WaxGraph SQLite database from scanned docs + topology analysis."""
    conn = connect(db_path, readonly=False)
    conn.executescript(SCHEMA)
    conn.execute("DELETE FROM nodes")
    conn.execute("DELETE FROM edges")
    conn.execute("DELETE FROM docs_fts")

    today = _today()
    doc_by_path = {d.path: d for d in docs}
    n_docs = 0

    for n in analysis["nodes"]:
        d = doc_by_path[n["path"]]
        nid = "doc:" + n["path"]
        conn.execute(
            "INSERT INTO nodes (id,kind,label,aliases_json,category,doc_path,realm_id,ring,energy,"
            "info_gain,tension,curvature,doc_sha256,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                nid, "doc", n["title"], json.dumps(n["aliases"], ensure_ascii=False), n["category"],
                n["path"], n["macro_comm"], n["ring"], n["energy"], n["info_gain"], n["tension"],
                n["curvature"], d.sha256, today,
            ),
        )
        # Index tokenized text (including CJK bigrams) into FTS5 for bilingual BM25 search
        fts_body = " ".join(tokenize(f"{d.title} {' '.join(d.aliases)} {' '.join(d.tags)} {d.text[:10000]}"))
        conn.execute("INSERT INTO docs_fts (node_id, title, body) VALUES (?,?,?)", (nid, d.title, fts_body))
        n_docs += 1

    # 1. Explicit verified edges
    for e in analysis.get("explicit_edge_pairs", []):
        conn.execute(
            "INSERT INTO edges (src,dst,rel,fact_text,weight,source_kind,status,recorded_at,provenance_path) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            ("doc:" + e["u_path"], "doc:" + e["v_path"], "related_to", e.get("desc", ""), 1.0,
             "explicit", "verified", today, e["u_path"]),
        )

    # 2. Cross-folder semantic hidden bridges -> `hypothesis` (validation-gated)
    rejected = {r[0] for r in conn.execute("SELECT pair_key FROM rejected_edges")}
    for b in analysis.get("hidden_bridges", []):
        src, dst = "doc:" + b["u_path"], "doc:" + b["v_path"]
        pk = "||".join(sorted((src, dst)))
        if pk in rejected:
            continue
        conn.execute(
            "INSERT INTO edges (src,dst,rel,fact_text,weight,source_kind,status,recorded_at,provenance_path) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            (src, dst, "bridge", f"cross-folder bridge (sim={b['sim']}, κ={b['kappa']})", 0.65,
             "semantic_bridge", "hypothesis", today, b["u_path"]),
        )

    found_cats = sorted(foundation_categories or set())
    conn.execute("INSERT OR REPLACE INTO meta VALUES ('built_at', ?)", (_now_iso(),))
    conn.execute("INSERT OR REPLACE INTO meta VALUES ('graph_version', '1')")
    conn.execute("INSERT OR REPLACE INTO meta VALUES ('foundation_categories', ?)", (json.dumps(found_cats, ensure_ascii=False),))
    conn.commit()
    res = stats(db_path)
    conn.close()
    return res


def _load_nodes(conn: sqlite3.Connection) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for r in conn.execute("SELECT * FROM nodes"):
        d = dict(r)
        d["_norm"] = norm_name(d["label"])
        d["_alias_norms"] = [norm_name(a) for a in json.loads(d["aliases_json"] or "[]")]
        out[d["id"]] = d
    return out


def _active_edges(conn: sqlite3.Connection, include_hypothesis: bool = False) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for r in conn.execute("SELECT * FROM edges"):
        st = r["status"]
        if st in ("expired", "retracted", "superseded"):
            continue
        if st == "hypothesis" and not include_hypothesis:
            continue
        out.append(dict(r))
    return out


def _name_seed_share(n_query_tokens: int) -> float:
    """Dampen name-seed boost for multi-token queries.

    A node whose *name* merely contains one token of a 5-token query must not
    outscore notes matching the full content (BM25). Single-token queries keep
    the historical weight (share == 1.0)."""
    return 1.0 / max(1, int(n_query_tokens))


SHORT_ALIAS_MIN_LEN = 3
"""Names/aliases shorter than this only seed on an exact whole-query match.

Substring containment is too loose for 2-char aliases: "gr" ⊂ "grok", "ai" ⊂
"maintain", so a short alias would pull every note sharing that fragment in as
a name seed and crowd out the real results. The same >= 3 guard already governs
entity mentions in ``sleep.ingest_hook``."""


def _name_seeds(nodes: dict[str, dict[str, Any]], query: str, limit: int = 10) -> list[tuple[float, str]]:
    qn, qt = norm_name(query), set(tokenize(query))
    scored: list[tuple[float, str]] = []
    for nid, n in nodes.items():
        best = 0.0
        for ln in [n["_norm"]] + n["_alias_norms"]:
            if len(ln) < 2:
                continue
            if len(ln) < SHORT_ALIAS_MIN_LEN:
                # short-alias threshold: exact whole-query match only, no containment
                contains = ln == qn
            else:
                contains = ln in qn or (len(qn) >= 2 and qn in ln)
            if contains:
                s = 2.0 + min(len(ln), len(qn)) / float(max(len(ln), len(qn)))
            else:
                lt = set(tokenize(ln))
                inter = len(lt & qt)
                if not inter:
                    continue
                s = inter / float(max(len(lt), 1))
            best = max(best, s)
        if best > 0:
            scored.append((best, nid))
    scored.sort(key=lambda x: (-x[0], x[1]))
    return scored[:limit]


def _fts_seeds(conn: sqlite3.Connection, query: str, limit: int = 10) -> list[str]:
    fq = _fts_query(query)
    if not fq:
        return []
    try:
        rows = conn.execute(
            "SELECT node_id FROM docs_fts WHERE docs_fts MATCH ? ORDER BY bm25(docs_fts) LIMIT ?",
            (fq, limit),
        ).fetchall()
        return [r[0] for r in rows]
    except sqlite3.OperationalError:
        return []


def _ppr(adj: dict[str, dict[str, float]], seeds: dict[str, float], damping: float = 0.85, iters: int = 14, max_hops: int = 2) -> dict[str, float]:
    seed_list = list(seeds)
    tot_w = float(sum(seeds.values())) or 1.0
    dist = {s: 0 for s in seed_list}
    dq = deque(seed_list)
    while dq:
        u = dq.popleft()
        if dist[u] >= max_hops:
            continue
        for v in adj.get(u, {}):
            if v not in dist:
                dist[v] = dist[u] + 1
                dq.append(v)
    keep = list(dist)
    idx = {u: i for i, u in enumerate(keep)}
    n = len(keep)
    rows = []
    for u in keep:
        outs = [(idx[v], w) for v, w in adj.get(u, {}).items() if v in idx]
        rows.append(([o[0] for o in outs], [o[1] for o in outs], sum(o[1] for o in outs)))
    restart = [0.0] * n
    for s in seed_list:
        restart[idx[s]] = seeds[s] / tot_w
    r = [restart[i] or 1.0 / n for i in range(n)]
    dang_idx = [i for i in range(n) if not rows[i][2]]
    for _ in range(iters):
        nxt = [(1.0 - damping) * restart[i] for i in range(n)]
        for i in range(n):
            ru = r[i]
            if ru <= 1e-15:
                continue
            oi, ow, tot = rows[i]
            if not tot:
                continue
            share = damping * ru / tot
            for j, w in zip(oi, ow):
                nxt[j] += share * w
        dang = sum(r[i] for i in dang_idx)
        if dang:
            add = damping * dang / n
            nxt = [x + add for x in nxt]
        if sum(abs(nxt[i] - r[i]) for i in range(n)) < 1e-9:
            r = nxt
            break
        r = nxt
    return {u: r[idx[u]] for u in keep}


def _log_retrieval(db_path: str, tool: str, query: str, seeds: list[str], returned: list[str]) -> int | None:
    """Append a retrieval_log row and return its id (used by the workbench to link feedback)."""
    try:
        w = connect(db_path, readonly=False)
        try:
            cur = w.execute(
                "INSERT INTO retrieval_log (ts,tool,query,seed_nodes_json,returned_nodes_json) VALUES (?,?,?,?,?)",
                (_now_iso(), tool, query, json.dumps(seeds, ensure_ascii=False), json.dumps(returned, ensure_ascii=False)),
            )
            w.commit()
            return int(cur.lastrowid) if cur.lastrowid is not None else None
        finally:
            w.close()
    except sqlite3.OperationalError:
        return None


_FRONTMATTER_RE = re.compile(r"\A---\r?\n.*?\r?\n---\r?\n?", re.S)


def _read_note_text(vault_dir: str | None, doc_path: str | None) -> str:
    if not vault_dir or not doc_path:
        return ""
    try:
        root = os.path.realpath(vault_dir)
        path = os.path.realpath(os.path.join(root, doc_path))
        if os.path.commonpath([root, path]) != root:
            return ""
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except (OSError, ValueError):
        return ""


def note_snippet(vault_dir: str | None, doc_path: str | None, query: str, max_len: int = 240) -> str:
    """A short, readable, query-centred excerpt from the ORIGINAL note (never from FTS tokens)."""
    text = _read_note_text(vault_dir, doc_path)
    if not text:
        return ""
    text = _FRONTMATTER_RE.sub("", text)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
    text = text.replace("[[", "").replace("]]", "")
    text = re.sub(r"^\s{0,3}#{1,6}\s*", "", text, flags=re.M)
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return ""
    low = text.lower()
    idx = -1
    for tok in sorted(set(tokenize(query)), key=len, reverse=True):
        if len(tok) < 2:
            continue
        i = low.find(tok.lower())
        if i >= 0:
            idx = i
            break
    if idx < 0:
        return text[:max_len] + ("…" if len(text) > max_len else "")
    start = max(0, idx - 70)
    end = min(len(text), start + max_len)
    return ("…" if start > 0 else "") + text[start:end] + ("…" if end < len(text) else "")


def _relation_view(e: dict[str, Any], nodes: dict[str, dict[str, Any]]) -> dict[str, Any]:
    s, d = nodes.get(e["src"]), nodes.get(e["dst"])
    return {
        "edge_id": e["id"],
        "src_id": e["src"], "src_title": s["label"] if s else e["src"],
        "dst_id": e["dst"], "dst_title": d["label"] if d else e["dst"],
        "rel": e["rel"], "status": e["status"], "weight": float(e["weight"]),
        "fact_text": e.get("fact_text", ""), "provenance_path": e.get("provenance_path", ""),
        "source_kind": e.get("source_kind", ""), "recorded_at": e.get("recorded_at", ""),
    }


def search_graph(
    db_path: str,
    query: str,
    k: int = 8,
    hops: int = 2,
    log: bool = True,
    vault_dir: str | None = None,
) -> dict[str, Any]:
    """Structured hybrid search: FTS5 BM25 + name RRF seeds -> PPR, with provenance.

    The PPR walk still uses verified edges only.  Hypothesis edges touching the
    returned notes are surfaced separately with their ``status`` so a human or
    agent can review them without confusing them with established links.
    """
    t0 = time.time()
    conn = connect(db_path, readonly=True)
    try:
        nodes = _load_nodes(conn)
        all_active = _active_edges(conn, include_hypothesis=True)
        edges = [e for e in all_active if e["status"] != "hypothesis"]
        fc_row = conn.execute("SELECT value FROM meta WHERE key='foundation_categories'").fetchone()
        foundation_cats = set(json.loads(fc_row[0])) if fc_row else set()
        fts_hits = _fts_seeds(conn, query, limit=10)
    finally:
        conn.close()

    adj: dict[str, dict[str, float]] = defaultdict(dict)
    for e in edges:
        adj[e["src"]][e["dst"]] = adj[e["src"]].get(e["dst"], 0.0) + float(e["weight"])
        adj[e["dst"]][e["src"]] = adj[e["dst"]].get(e["src"], 0.0) + float(e["weight"])

    # RRF fusion of FTS5 BM25 + Name/Entity matches
    rrf: dict[str, float] = defaultdict(float)
    seed_note: list[str] = []
    ns = _name_seeds(nodes, query, limit=10)
    # name-seed budget spreads across query tokens: a node whose name merely
    # contains one token of a multi-word query cannot outrank full-content matches.
    share = _name_seed_share(len(set(tokenize(query))))
    for rank, (sc, nid) in enumerate(ns, 1):
        if nodes[nid]["kind"] != "doc":
            boost = 2.2 * share if sc >= 2.0 else 0.7 * share
        else:
            boost = (1.4 if sc >= 2.0 else 0.7) * share
        rrf[nid] += boost / (20.0 + rank)
        if len(seed_note) < 4:
            seed_note.append(f"{'entity' if nodes[nid]['kind'] != 'doc' else 'name'}:{nodes[nid]['label']}")
    for rank, nid in enumerate(fts_hits, 1):
        if nid in nodes:
            rrf[nid] += 1.8 / (20.0 + rank)
            if len(seed_note) < 5:
                seed_note.append(f"bm25:{nodes[nid]['label']}")

    base = {
        "query": query, "nodes": len(nodes), "active_edges": len(edges),
        "seeds": [], "seed_note": seed_note, "main": [], "bridge": [],
        "results": [], "pending_relations": [], "retrieval_id": None,
        "partitioned": bool(foundation_cats),
    }
    if not rrf:
        base["found"] = False
        base["elapsed_ms"] = round((time.time() - t0) * 1000, 1)
        return base

    top_seeds = dict(sorted(rrf.items(), key=lambda x: -x[1])[:10])
    scores = _ppr(adj, top_seeds, max_hops=hops)
    ranked = sorted(((s, nid) for nid, s in scores.items() if nid in nodes), key=lambda x: (-x[0], x[1]))

    main_docs, bridge_docs = [], []
    seed_set = set(top_seeds)
    found_lc = {c.lower() for c in foundation_cats}
    for s, nid in ranked:
        n = nodes[nid]
        if n["kind"] != "doc" or s < 1e-4:
            continue
        is_found = n["category"].lower() in found_lc
        if is_found:
            if len(bridge_docs) < 3:
                bridge_docs.append((s, n, nid in seed_set))
        elif len(main_docs) < k:
            main_docs.append((s, n, nid in seed_set))

    result_ids = {n["id"] for _, n, _ in main_docs + bridge_docs}
    pending = []
    for e in all_active:
        if e["status"] == "hypothesis" and (e["src"] in result_ids or e["dst"] in result_ids):
            pending.append(_relation_view(e, nodes))
    pending.sort(key=lambda r: (-r["weight"], r["edge_id"]))
    by_node: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for rel in pending:
        if rel["src_id"] in result_ids:
            by_node[rel["src_id"]].append(rel)
        if rel["dst_id"] in result_ids:
            by_node[rel["dst_id"]].append(rel)

    def _rows(docs: list[tuple[float, dict[str, Any], bool]], zone: str) -> list[dict[str, Any]]:
        out = []
        for rank, (s, n, is_seed) in enumerate(docs, 1):
            rels = by_node.get(n["id"], [])
            out.append({
                "rank": rank, "zone": zone, "node_id": n["id"], "title": n["label"],
                "category": n["category"], "ring": n["ring"], "path": n["doc_path"] or "",
                "score": round(float(s), 6), "is_seed": is_seed,
                "snippet": note_snippet(vault_dir, n["doc_path"], query),
                "pending_count": len(rels), "pending": rels[:8],
            })
        return out

    main_rows, bridge_rows = _rows(main_docs, "main"), _rows(bridge_docs, "bridge")
    retrieval_id = None
    if log:
        retrieval_id = _log_retrieval(
            db_path, "wax_search", query, list(top_seeds),
            [n["id"] for _, n, _ in main_docs + bridge_docs],
        )
    base.update({
        "found": True,
        "elapsed_ms": round((time.time() - t0) * 1000, 1),
        "seeds": [{"id": nid, "label": nodes[nid]["label"], "kind": nodes[nid]["kind"],
                   "score": round(float(sc), 6)} for nid, sc in top_seeds.items()],
        "main": main_rows, "bridge": bridge_rows, "results": main_rows + bridge_rows,
        "pending_relations": pending[:200],
        "retrieval_id": retrieval_id,
    })
    return base


def format_search_md(res: dict[str, Any]) -> str:
    """Human/MCP-readable rendering of ``search_graph()`` (kept backwards compatible)."""
    query = res.get("query", "")
    if not res.get("found"):
        return f"Query: {query} | No matching seed nodes found.\n"
    seed_note = res.get("seed_note", [])
    partitioned = bool(res.get("partitioned"))
    L = [
        f"Query: {query} | seeds={len(res.get('seeds', []))} ({'; '.join(seed_note[:4])}) | "
        f"{res.get('nodes', 0)} nodes / {res.get('active_edges', 0)} active edges | {res.get('elapsed_ms', 0):.0f} ms",
        ("Partition: Main Zone = ranked notes | Bridge Zone = foundation notes (max 3)." if partitioned
         else "Partition: off (no foundation categories configured) — single ranked list."),
        "",
    ]
    L.append("===== Main Zone (Ranked Notes) =====" if partitioned else "===== Ranked Notes =====")
    main_rows = res.get("main") or res.get("results") or []
    for i, r in enumerate(main_rows, 1):
        pend = f" | pending={r['pending_count']}" if r.get("pending_count") else ""
        L.append(f"[{i}] score={r['score']:.4f} | {r['title']} | [{r['category']}] | ring={r['ring']}"
                 f"{' | seed' if r.get('is_seed') else ''}{pend}")
        L.append(f"    {r['path']}")
    if not main_rows:
        L.append("(none)")
    if partitioned:
        L += ["", "===== Bridge Zone (Foundation Notes) ====="]
        for i, r in enumerate(res.get("bridge", []), 1):
            pend = f" | pending={r['pending_count']}" if r.get("pending_count") else ""
            L.append(f"[{i}] score={r['score']:.4f} | {r['title']} | [{r['category']}] | ring={r['ring']}{pend}")
            L.append(f"    {r['path']}")
        if not res.get("bridge"):
            L.append("(none)")

    pending = res.get("pending_relations") or []
    if pending:
        L += ["", "===== Pending hypothesis links (unverified; use wax_feedback with edge_id) ====="]
        for rel in pending[:20]:
            ft = f" | {rel['fact_text'][:70]}" if rel.get("fact_text") else ""
            L.append(f"- #{rel['edge_id']} [hypothesis] {rel['src_title']} <-> {rel['dst_title']} | "
                     f"{rel['rel']} | w={rel['weight']:.2f}{ft}")
    rid = res.get("retrieval_id")
    L += ["", f"retrieval_id: {rid if rid is not None else '-'}"]
    return "\n".join(L) + "\n"


def search_md(
    db_path: str,
    query: str,
    k: int = 8,
    hops: int = 2,
    log: bool = True,
    vault_dir: str | None = None,
) -> str:
    """Hybrid FTS5 BM25 + Name/Entity RRF seed selection -> Partitioned Personalized PageRank."""
    return format_search_md(search_graph(db_path, query, k=k, hops=hops, log=log, vault_dir=vault_dir))


def neighbors_md(db_path: str, target: str, depth: int = 1, min_weight: float = 0.1, include_hypothesis: bool = True) -> str:
    """Inspect a node's 5D stigmergic pheromone state and incident graph edges."""
    conn = connect(db_path, readonly=True)
    try:
        nodes = _load_nodes(conn)
        all_e = _active_edges(conn, include_hypothesis=include_hypothesis)
    finally:
        conn.close()

    tid = target if target in nodes else (("doc:" + target) if ("doc:" + target) in nodes else None)
    if not tid:
        ns = _name_seeds(nodes, target, limit=1)
        tid = ns[0][1] if ns else None
    if not tid:
        return f"Target: {target} | Node not found.\n"

    frontier, seen = {tid}, {tid}
    for _ in range(depth):
        nxt = set()
        for e in all_e:
            if e["weight"] < min_weight:
                continue
            if e["src"] in frontier and e["dst"] not in seen:
                nxt.add(e["dst"])
            if e["dst"] in frontier and e["src"] not in seen:
                nxt.add(e["src"])
        seen |= nxt
        frontier = nxt

    n0 = nodes[tid]
    L = [
        f"Node: {n0['label']} | kind={n0['kind']} | category={n0['category']} | ring={n0['ring']} | realm=#{n0['realm_id']}",
        f"5D Pheromones: energy={n0['energy']:.3f} | info_gain={n0['info_gain']:.3f} | tension={n0['tension']:.3f} | curvature={n0['curvature']:.3f}",
        f"Neighbors within depth={depth}: {len(seen) - 1}",
        "",
    ]
    inc = []
    for e in all_e:
        if e["weight"] < min_weight:
            continue
        if e["src"] == tid and e["dst"] in seen:
            inc.append((e["weight"], "→", e, nodes.get(e["dst"])))
        elif e["dst"] == tid and e["src"] in seen:
            inc.append((e["weight"], "←", e, nodes.get(e["src"])))
    inc.sort(key=lambda x: -x[0])
    for w, arrow, e, nbr in inc[:60]:
        lab = nbr["label"] if nbr else e["dst"]
        st = "" if e["status"] == "verified" else f" ({e['status']})"
        ft = f" | {e['fact_text'][:70]}" if e["fact_text"] else ""
        L.append(f"- #{e['id']} {w:.2f} {arrow} [{e['rel']}]{st} {lab}{ft}")
    return "\n".join(L) + "\n"


def stats(db_path: str) -> dict[str, Any]:
    conn = connect(db_path, readonly=True)
    try:
        q = lambda s: conn.execute(s).fetchone()[0]
        return {
            "nodes": q("SELECT COUNT(*) FROM nodes"),
            "edges": q("SELECT COUNT(*) FROM edges"),
            "by_kind": dict(conn.execute("SELECT kind, COUNT(*) FROM nodes GROUP BY kind").fetchall()),
            "by_ring": dict(conn.execute("SELECT ring, COUNT(*) FROM nodes GROUP BY ring").fetchall()),
            "by_status": dict(conn.execute("SELECT status, COUNT(*) FROM edges GROUP BY status").fetchall()),
            "rejected_memory": q("SELECT COUNT(*) FROM rejected_edges"),
            "retrievals_logged": q("SELECT COUNT(*) FROM retrieval_log"),
            "graph_version": get_graph_version(conn),
            "built_at": (conn.execute("SELECT value FROM meta WHERE key='built_at'").fetchone() or [""])[0],
        }
    finally:
        conn.close()
