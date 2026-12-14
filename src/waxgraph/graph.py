"""Pure-stdlib SQLite Bi-Temporal Knowledge Graph Engine for WaxGraph.

Design highlights:
  - Single-file SQLite WAL database (zero Neo4j, zero Docker, zero external DB drivers)
  - FTS5 BM25 + Name/Entity RRF seed retrieval (works cleanly for both English & CJK)
  - Partitioned Personalized PageRank (Main Zone: active/project notes & current facts;
    Bridge Zone: foundation/reference theory skeletons, max 3, never crowding out active notes)
  - Bi-temporal edges (`valid_from`, `valid_until`, `recorded_at`, `invalidated_at`, `superseded_by`)
  - Tombstone retraction (`retract_fact` marks retracted rather than deleting rows so old facts never resurrect)
  - Optimistic concurrency versioning (`meta.graph_version` CAS counter)
"""
from __future__ import annotations

import json
import os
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
  rel                 TEXT NOT NULL,        -- 'related_to' | 'mentions' | 'bridge' | 'fact' | 'supersedes'
  fact_text           TEXT DEFAULT '',
  weight              REAL DEFAULT 1.0,
  source_kind         TEXT NOT NULL,        -- 'explicit' | 'semantic_bridge' | 'frontmatter_fact' | 'gedig_hook' | 'manual'
  status              TEXT DEFAULT 'verified', -- 'verified' | 'hypothesis' | 'superseded' | 'retracted' | 'expired'
  valid_from          TEXT,
  valid_until         TEXT,
  recorded_at         TEXT NOT NULL,
  invalidated_at      TEXT,
  superseded_by       INTEGER,
  provenance_path     TEXT DEFAULT '',
  edge_key            TEXT,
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
    else:
        os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
        conn = sqlite3.connect(db_path, timeout=30)
        conn.execute("PRAGMA journal_mode=WAL")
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
    n_docs = n_ents = 0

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

    # 3. Bi-temporal facts declared in Markdown YAML frontmatter (`facts:` list)
    ent_seen: set[str] = set()
    sup_pairs: list[tuple[str, str]] = []
    for d in docs:
        doc_nid = "doc:" + d.path
        for f in d.facts:
            topic = (f.get("topic") or d.title).strip()
            ent_id = "ent:" + norm_name(topic)
            if ent_id not in ent_seen:
                ent_seen.add(ent_id)
                n_ents += 1
                conn.execute(
                    "INSERT OR REPLACE INTO nodes (id,kind,label,aliases_json,category,ring,energy,info_gain,updated_at) "
                    "VALUES (?,?,?,?,?,?,?,?,?)",
                    (ent_id, "entity", topic, json.dumps([topic], ensure_ascii=False), d.category, "brood", 0.90, 0.80, today),
                )
            conn.execute(
                "INSERT INTO edges (src,dst,rel,fact_text,weight,source_kind,status,recorded_at,provenance_path) "
                "VALUES (?,?,?,?,?,?,?,?,?)",
                (doc_nid, ent_id, "mentions", "", 1.4, "frontmatter_fact", "verified", today, d.path),
            )
            ekey = f.get("key") or None
            skey = f.get("supersedes") or None
            status = f.get("status") or "verified"
            conn.execute(
                "INSERT INTO edges (src,dst,rel,fact_text,weight,source_kind,status,valid_from,valid_until,"
                "recorded_at,provenance_path,edge_key) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    ent_id, doc_nid, "fact", f["text"], 1.35 if status == "verified" else 0.5,
                    "frontmatter_fact", status, f.get("valid_from") or d.created or None,
                    f.get("valid_until") or None, d.created or today, d.path, ekey,
                ),
            )
            if skey and ekey:
                # `ekey` supersedes older `skey` -> mark older `skey` superseded_by new `ekey`
                sup_pairs.append((skey, ekey))

    # Wire supersession pointers (old_key -> new_key)
    sup_linked = 0
    for old_key, new_key in sup_pairs:
        new_row = conn.execute("SELECT id, valid_from FROM edges WHERE edge_key=? ORDER BY id DESC LIMIT 1", (new_key,)).fetchone()
        if new_row:
            cur = conn.execute(
                "UPDATE edges SET status='superseded', superseded_by=?, valid_until=COALESCE(valid_until, ?), "
                "invalidated_at=? WHERE edge_key=?",
                (new_row["id"], new_row["valid_from"] or today, _now_iso(), old_key),
            )
            sup_linked += cur.rowcount

    found_cats = sorted(foundation_categories or {"foundation", "reference", "wiki", "encyclopedia", "学科百科"})
    conn.execute("INSERT OR REPLACE INTO meta VALUES ('built_at', ?)", (_now_iso(),))
    conn.execute("INSERT OR REPLACE INTO meta VALUES ('graph_version', '1')")
    conn.execute("INSERT OR REPLACE INTO meta VALUES ('foundation_categories', ?)", (json.dumps(found_cats, ensure_ascii=False),))
    conn.commit()
    res = stats(db_path)
    res["superseded_wired"] = sup_linked
    conn.close()
    return res


def retract_fact(db_path: str, edge_id: int, reason: str = "") -> dict[str, Any]:
    """Tombstone retraction: marks a fact edge `retracted` instead of deleting so historical facts never resurrect."""
    conn = connect(db_path, readonly=False)
    try:
        v0 = get_graph_version(conn)
        row = conn.execute("SELECT id, src, status, fact_text FROM edges WHERE id=?", (int(edge_id),)).fetchone()
        if not row:
            return {"ok": False, "error": f"edge {edge_id} not found"}
        now = _now_iso()
        conn.execute(
            "UPDATE edges SET status='retracted', invalidated_at=?, fact_text=? WHERE id=?",
            (now, (row["fact_text"] + f" [RETRACTED: {reason}]").strip() if reason else row["fact_text"], int(edge_id)),
        )
        v1 = bump_graph_version_cas(conn, v0)
        conn.commit()
        return {"ok": True, "edge_id": int(edge_id), "status": f"{row['status']} -> retracted", "graph_version": v1}
    finally:
        conn.close()


def _load_nodes(conn: sqlite3.Connection) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for r in conn.execute("SELECT * FROM nodes"):
        d = dict(r)
        d["_norm"] = norm_name(d["label"])
        d["_alias_norms"] = [norm_name(a) for a in json.loads(d["aliases_json"] or "[]")]
        out[d["id"]] = d
    return out


def _active_edges(
    conn: sqlite3.Connection,
    as_of: str | None = None,
    include_hypothesis: bool = False,
    include_superseded: bool = False,
    all_time: bool = False,
) -> list[dict[str, Any]]:
    as_of = as_of or _today()
    out: list[dict[str, Any]] = []
    for r in conn.execute("SELECT * FROM edges"):
        st = r["status"]
        if st == "retracted" and not all_time:
            continue
        if st == "expired" and not all_time:
            continue
        if st == "superseded" and not include_superseded:
            continue
        if st == "hypothesis" and not include_hypothesis:
            continue
        if not all_time:
            if r["valid_from"] and r["valid_from"] > as_of:
                continue
            if r["valid_until"] and r["valid_until"] < as_of:
                continue
        out.append(dict(r))
    return out


def _name_seeds(nodes: dict[str, dict[str, Any]], query: str, limit: int = 10) -> list[tuple[float, str]]:
    qn, qt = norm_name(query), set(tokenize(query))
    scored: list[tuple[float, str]] = []
    for nid, n in nodes.items():
        best = 0.0
        for ln in [n["_norm"]] + n["_alias_norms"]:
            if len(ln) < 2:
                continue
            if ln in qn or (len(qn) >= 2 and qn in ln):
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


def _log_retrieval(db_path: str, tool: str, query: str, seeds: list[str], returned: list[str]) -> None:
    try:
        w = connect(db_path, readonly=False)
        w.execute(
            "INSERT INTO retrieval_log (ts,tool,query,seed_nodes_json,returned_nodes_json) VALUES (?,?,?,?,?)",
            (_now_iso(), tool, query, json.dumps(seeds, ensure_ascii=False), json.dumps(returned, ensure_ascii=False)),
        )
        w.commit()
        w.close()
    except sqlite3.OperationalError:
        pass


def search_md(
    db_path: str,
    query: str,
    k: int = 8,
    hops: int = 2,
    as_of: str | None = None,
    include_superseded: bool = False,
    log: bool = True,
) -> str:
    """Hybrid FTS5 BM25 + Name/Entity RRF seed selection -> Partitioned Personalized PageRank."""
    t0 = time.time()
    conn = connect(db_path, readonly=True)
    try:
        nodes = _load_nodes(conn)
        edges = _active_edges(conn, as_of=as_of, include_hypothesis=False, include_superseded=include_superseded)
        fc_row = conn.execute("SELECT value FROM meta WHERE key='foundation_categories'").fetchone()
        foundation_cats = set(json.loads(fc_row[0])) if fc_row else {"foundation", "reference", "wiki", "学科百科"}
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
    for rank, (sc, nid) in enumerate(ns, 1):
        boost = 2.2 if nodes[nid]["kind"] != "doc" else (1.4 if sc >= 2.0 else 0.7)
        rrf[nid] += boost / (20.0 + rank)
        if len(seed_note) < 4:
            seed_note.append(f"{'entity' if nodes[nid]['kind'] != 'doc' else 'name'}:{nodes[nid]['label']}")
    for rank, nid in enumerate(fts_hits, 1):
        if nid in nodes:
            rrf[nid] += 1.2 / (20.0 + rank)
            if len(seed_note) < 5:
                seed_note.append(f"bm25:{nodes[nid]['label']}")

    if not rrf:
        return f"Query: {query} | No matching seed nodes found.\n"
    top_seeds = dict(sorted(rrf.items(), key=lambda x: -x[1])[:10])
    scores = _ppr(adj, top_seeds, max_hops=hops)
    ranked = sorted(((s, nid) for nid, s in scores.items() if nid in nodes), key=lambda x: (-x[0], x[1]))

    # Active bi-temporal facts directly attached to 1-hop neighborhood of seeds
    one_hop = set(top_seeds)
    for s in top_seeds:
        one_hop |= set(adj.get(s, {}))
    facts_out, seen_f = [], set()
    for _, nid in ranked[:30]:
        if nid not in one_hop:
            continue
        for e in edges:
            if e["rel"] == "fact" and (e["src"] == nid or e["dst"] == nid) and e["id"] not in seen_f:
                seen_f.add(e["id"])
                facts_out.append((nodes.get(e["src"], {}).get("label", e["src"]), e))

    main_docs, bridge_docs = [], []
    seed_set = set(top_seeds)
    for s, nid in ranked:
        n = nodes[nid]
        if n["kind"] != "doc" or s < 1e-4:
            continue
        is_found = n["category"].lower() in {c.lower() for c in foundation_cats}
        if is_found:
            if len(bridge_docs) < 3:
                bridge_docs.append((s, n, nid in seed_set))
        elif len(main_docs) < k:
            main_docs.append((s, n, nid in seed_set))

    L = [
        f"Query: {query} | seeds={len(top_seeds)} ({'; '.join(seed_note[:4])}) | "
        f"{len(nodes)} nodes / {len(edges)} active edges | {(time.time() - t0) * 1000:.0f} ms",
        "Partition: Main Zone = active/project notes & current facts | Bridge Zone = foundation theory skeletons (max 3).",
        "",
    ]
    if facts_out:
        L.append("===== Active Bi-Temporal Facts =====")
        for lab, e in facts_out[:5]:
            span = f"{e['valid_from'] or '…'}→{e['valid_until'] or 'present'}"
            L.append(f"- #{e['id']} [{span}] {lab}: {e['fact_text']} | source: {e['provenance_path']}")
        L.append("")
    L.append("===== Main Zone (Active & Project Notes) =====")
    for i, (s, n, is_s) in enumerate(main_docs, 1):
        L.append(f"[{i}] score={s:.4f} | {n['label']} | [{n['category']}] | ring={n['ring']}{' | seed' if is_s else ''}")
        L.append(f"    {n['doc_path']}")
    if not main_docs:
        L.append("(none)")
    L += ["", "===== Bridge Zone (Theory Skeletons / Foundation) ====="]
    for i, (s, n, is_s) in enumerate(bridge_docs, 1):
        L.append(f"[{i}] score={s:.4f} | {n['label']} | [{n['category']}] | ring={n['ring']}")
        L.append(f"    {n['doc_path']}")
    if not bridge_docs:
        L.append("(none)")

    if log:
        _log_retrieval(db_path, "wax_search", query, list(top_seeds), [n["id"] for _, n, _ in main_docs + bridge_docs])
    return "\n".join(L) + "\n"


def timeline_md(db_path: str, topic: str, include_superseded: bool = True, limit: int = 20, log: bool = True) -> str:
    """Chronological bi-temporal fact replay showing active, superseded (with replacement ID), and retracted entries."""
    t0 = time.time()
    conn = connect(db_path, readonly=True)
    try:
        nodes = _load_nodes(conn)
        edges = _active_edges(conn, include_superseded=include_superseded, all_time=include_superseded)
    finally:
        conn.close()

    ns = _name_seeds(nodes, topic, limit=10)
    strong = any(s >= 2.0 for s, _ in ns)
    seeds = {nid for s, nid in ns if s >= 2.0 or (not strong and nodes[nid]["kind"] != "doc")}
    qt, qn = set(tokenize(topic)), norm_name(topic)
    rows = []
    for e in edges:
        if e["rel"] != "fact":
            continue
        ft = e["fact_text"] or ""
        overlap = len(set(tokenize(ft)) & qt)
        if e["src"] in seeds or e["dst"] in seeds or (len(qn) >= 2 and qn in norm_name(ft)) or (overlap >= 2 and overlap >= 0.5 * len(qt)):
            rows.append(e)
    rows.sort(key=lambda e: (e["valid_from"] or e["recorded_at"] or "", e["id"]))
    rows = rows[:limit]

    L = [f"Timeline: {topic} | {len(rows)} entries ({'including history' if include_superseded else 'active only'}) | {(time.time() - t0) * 1000:.0f} ms", ""]
    for e in rows:
        span = f"{e['valid_from'] or '?'} → {e['valid_until'] or 'present'}"
        tail = f" | recorded {e['recorded_at']} | source {e['provenance_path']}"
        if e["status"] == "superseded" and e["superseded_by"]:
            tail += f" | superseded_by #{e['superseded_by']}"
        src_lab = nodes.get(e["src"], {}).get("label", e["src"])
        L.append(f"- #{e['id']} [{e['status'].upper()}] {span} | {src_lab}: {e['fact_text']}{tail}")
    if not rows:
        L.append("(no matching bi-temporal facts)")
    if log:
        _log_retrieval(db_path, "wax_timeline", topic, list(seeds), [])
    return "\n".join(L) + "\n"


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
            "superseded_links": q("SELECT COUNT(*) FROM edges WHERE superseded_by IS NOT NULL"),
            "rejected_memory": q("SELECT COUNT(*) FROM rejected_edges"),
            "retrievals_logged": q("SELECT COUNT(*) FROM retrieval_log"),
            "graph_version": get_graph_version(conn),
            "built_at": (conn.execute("SELECT value FROM meta WHERE key='built_at'").fetchone() or [""])[0],
        }
    finally:
        conn.close()
