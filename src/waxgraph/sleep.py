"""Living-Hive Metabolism for WaxGraph (pure stdlib).

Implements:
  1. Validation-Gated Hebbian Feedback (`record_feedback`) + persistent `rejected_edges` memory
  2. geDIG Incremental Ingest Hook (`ingest_hook`) for newly added Markdown notes
  3. NREM Consolidation (`nrem`): rolling online SQLite backup -> retrieval_log harvest ->
     exponential energy decay -> Camazine three-ring hysteresis migration -> hypothesis promotion/expiry
  4. Trustee Pre-Review (`trustee_review`): read-only candidate list for evidence-backed foundation
     bridges; it never votes or promotes by itself
  5. Hive Pulse Status (`status_md`)
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import sqlite3
import time
from collections import Counter
from typing import Any

from . import graph
from .scanner import norm_name, scan_vault, strip_parens, tokenize

DEFAULT_CONFIG: dict[str, Any] = {
    "enabled": True,
    "energy_decay": 0.96,
    "energy_floor": 0.05,
    "energy_brood_floor": 0.50,
    "energy_hit_boost": 0.08,
    "energy_accept_boost": 0.20,
    "ring_promote_energy": 0.55,
    "ring_promote_hits": 2,
    "ring_demote_energy": 0.25,
    "log_brood_days": 7,
    "hypothesis_promote_verified": 2,
    "hypothesis_expire_days": 60,
    "hypothesis_weight_decay": 0.985,
    "hypothesis_min_weight": 0.20,
    "gedig_min_info_gain": 0.12,
    "backup_keep_days": 7,
}

TEMPORAL_TENSION_KW = ("correction", "superseded", "deprecated", "expired", "更正", "到期终止", "误判")


def load_config(cfg_path: str | None) -> dict[str, Any]:
    cfg = dict(DEFAULT_CONFIG)
    if cfg_path and os.path.exists(cfg_path):
        try:
            with open(cfg_path, encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                cfg.update(data)
        except Exception:
            pass
    return cfg


def ensure_config(cfg_path: str) -> str:
    if not os.path.exists(cfg_path):
        os.makedirs(os.path.dirname(os.path.abspath(cfg_path)), exist_ok=True)
        with open(cfg_path, "w", encoding="utf-8") as f:
            json.dump(DEFAULT_CONFIG, f, indent=2)
    return cfg_path


def _days_between(d1: str | None, d2: str) -> int:
    try:
        return (dt.date.fromisoformat(d2[:10]) - dt.date.fromisoformat(str(d1)[:10])).days
    except Exception:
        return 0


def rolling_backup(db_path: str, backup_dir: str, keep_days: int = 7) -> tuple[str, list[str]]:
    os.makedirs(backup_dir, exist_ok=True)
    dst = os.path.join(backup_dir, f"waxgraph.db.bak-{time.strftime('%Y%m%d')}")
    src_c = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=10)
    dst_c = sqlite3.connect(dst, timeout=10)
    with dst_c:
        src_c.backup(dst_c)
    dst_c.close()
    src_c.close()
    baks = sorted((f for f in os.listdir(backup_dir) if f.startswith("waxgraph.db.bak-")), reverse=True)
    pruned: list[str] = []
    cutoff = time.time() - keep_days * 86400
    for f in baks[3:]:
        fp = os.path.join(backup_dir, f)
        if os.path.getmtime(fp) < cutoff:
            try:
                os.remove(fp)
                pruned.append(f)
            except OSError:
                pass
    return dst, pruned


def record_feedback(
    db_path: str,
    verdict: str = "accepted",
    edge_id: int | None = None,
    src: str | None = None,
    dst: str | None = None,
    note: str = "",
    cfg_path: str | None = None,
    actor: str = "",
    evidence: str = "",
    idem_key: str | None = None,
) -> dict[str, Any]:
    """Validation-gated Hebbian learning on an edge (with persistent rejection memory).

    ``actor`` is a caller-supplied label, not authenticated identity.  One
    accepted vote per actor per edge is counted, so a single caller cannot
    promote a hypothesis alone.  ``idem_key`` makes retries idempotent.
    Rejecting a verified edge retracts it instead of only halving its weight.
    """
    verdict = (verdict or "").strip().lower()
    if verdict not in ("accepted", "rejected"):
        return {"ok": False, "error": "verdict must be 'accepted' or 'rejected'"}
    actor = (actor or "").strip() or "unknown"
    evidence = evidence or ""
    idem_key = (idem_key or "").strip() or None
    cfg = load_config(cfg_path)
    conn = graph.connect(db_path, readonly=False)
    try:
        # Older databases may predate the feedback ledger; create it lazily.
        conn.execute(
            "CREATE TABLE IF NOT EXISTS feedback_events ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, edge_id INTEGER NOT NULL, verdict TEXT NOT NULL, "
            "actor TEXT NOT NULL, evidence TEXT DEFAULT '', note TEXT DEFAULT '', idem_key TEXT UNIQUE, "
            "created_at TEXT NOT NULL)"
        )
        if idem_key:
            prev = conn.execute(
                "SELECT edge_id, verdict, actor, created_at FROM feedback_events WHERE idem_key=?",
                (idem_key,),
            ).fetchone()
            if prev is not None:
                return {
                    "ok": True, "idempotent": True, "action": "duplicate_ignored",
                    "edge_id": prev["edge_id"], "verdict": prev["verdict"], "actor": prev["actor"],
                    "created_at": prev["created_at"],
                }
        v0 = graph.get_graph_version(conn)
        edge = None
        if edge_id is not None:
            edge = conn.execute("SELECT * FROM edges WHERE id=?", (int(edge_id),)).fetchone()
        elif src and dst:
            nodes = graph._load_nodes(conn)
            s_id = src if src in nodes else (("doc:" + src) if ("doc:" + src) in nodes else (graph._name_seeds(nodes, src, 1) or [(0, None)])[0][1])
            d_id = dst if dst in nodes else (("doc:" + dst) if ("doc:" + dst) in nodes else (graph._name_seeds(nodes, dst, 1) or [(0, None)])[0][1])
            if s_id and d_id:
                edge = conn.execute(
                    "SELECT * FROM edges WHERE (src=? AND dst=?) OR (src=? AND dst=?) ORDER BY id DESC LIMIT 1",
                    (s_id, d_id, d_id, s_id),
                ).fetchone()
        if edge is None:
            return {"ok": False, "error": f"edge not found (edge_id={edge_id}, src={src}, dst={dst})"}

        now, today = graph._now_iso(), graph._today()
        eid, old_st, old_w = edge["id"], edge["status"], float(edge["weight"])
        vc, ac = int(edge["verified_count"] or 0), int(edge["activation_count"] or 0)
        already = conn.execute(
            "SELECT 1 FROM feedback_events WHERE edge_id=? AND verdict=? AND actor=?",
            (eid, verdict, actor),
        ).fetchone()
        if already is not None:
            return {
                "ok": True, "edge_id": eid, "verdict": verdict, "actor": actor,
                "action": "already_recorded", "status": f"{old_st} -> {old_st}",
                "verified_count": vc, "graph_version": v0,
                "message": "same actor already recorded this verdict; nothing changed",
            }
        new_st, new_w, inv_at = old_st, old_w, edge["invalidated_at"]
        rejected_pair_key = "||".join(sorted((edge["src"], edge["dst"])))

        if verdict == "accepted":
            vc += 1
            ac += 1
            new_w = round(min(2.0, old_w + 0.15), 4)
            action = "reinforced"
            if old_st == "hypothesis" and vc >= int(cfg["hypothesis_promote_verified"]):
                new_st = "verified"
                new_w = max(new_w, 0.90)
                action = "promoted_to_verified"
            boost = float(cfg["energy_accept_boost"])
            for nid in (edge["src"], edge["dst"]):
                conn.execute(
                    "UPDATE nodes SET energy=MIN(1.0, energy + ?), activation_count=COALESCE(activation_count,0)+1, "
                    "last_activated_at=?, updated_at=? WHERE id=?",
                    (boost, now, today, nid),
                )
        else:
            ac += 1
            new_w = round(max(0.05, old_w * 0.5), 4)
            if old_st == "hypothesis":
                new_st = "expired"
                inv_at = now
                action = "expired_hypothesis"
                conn.execute(
                    "INSERT OR REPLACE INTO rejected_edges (pair_key, rel, rejected_at, note) VALUES (?,?,?,?)",
                    (rejected_pair_key, edge["rel"], now, note),
                )
            elif old_st == "verified":
                # A rejected "verified" edge is retracted, not merely downweighted.
                new_st = "retracted"
                inv_at = now
                action = "retracted"
                conn.execute(
                    "INSERT OR REPLACE INTO rejected_edges (pair_key, rel, rejected_at, note) VALUES (?,?,?,?)",
                    (rejected_pair_key, edge["rel"], now, note),
                )
            else:
                action = "downweighted"

        conn.execute(
            "UPDATE edges SET status=?, weight=?, verified_count=?, activation_count=?, last_activated_at=?, invalidated_at=? WHERE id=?",
            (new_st, new_w, vc, ac, now, inv_at, eid),
        )
        conn.execute(
            "INSERT INTO feedback_events (edge_id, verdict, actor, evidence, note, idem_key, created_at) "
            "VALUES (?,?,?,?,?,?,?)",
            (eid, verdict, actor, evidence, note, idem_key, now),
        )
        conn.execute(
            "INSERT INTO retrieval_log (ts,tool,query,seed_nodes_json,returned_nodes_json,feedback) VALUES (?,?,?,?,?,?)",
            (now, "wax_feedback", f"edge:{eid} {note}".strip(), json.dumps([edge["src"], edge["dst"]]), json.dumps([f"edge:{eid}"]), verdict),
        )
        v1 = graph.bump_graph_version_cas(conn, v0)
        conn.commit()
        return {
            "ok": True, "edge_id": eid, "verdict": verdict, "action": action,
            "status": f"{old_st} -> {new_st}", "weight": f"{old_w:.3f} -> {new_w:.3f}",
            "verified_count": vc, "graph_version": v1, "actor": actor,
        }
    finally:
        conn.close()


def ingest_hook(db_path: str, vault_dir: str, cfg_path: str | None = None, dry_run: bool = False) -> dict[str, Any]:
    """geDIG incremental ingest: wire newly added Markdown notes in `vault_dir` into `waxgraph.db`."""
    cfg = load_config(cfg_path)
    docs = scan_vault(vault_dir)
    conn = graph.connect(db_path, readonly=False)
    try:
        v0 = graph.get_graph_version(conn)
        existing = {r[0] for r in conn.execute("SELECT doc_path FROM nodes WHERE kind='doc' AND doc_path IS NOT NULL")}
        nodes = graph._load_nodes(conn)
        entities = [n for n in nodes.values() if n["kind"] == "entity"]
        name_to_id = {}
        cat_vocab: dict[str, set[str]] = {}
        for nid, n in nodes.items():
            if n["kind"] == "doc":
                cat_vocab.setdefault(n["category"], set()).update(tokenize(n["label"]))
                for ln in [n["_norm"]] + n["_alias_norms"]:
                    if ln and ln not in name_to_id:
                        name_to_id[ln] = nid

        today = graph._today()
        new_docs, new_edges = [], []
        for d in docs:
            if d.path in existing:
                continue
            toks = set(tokenize(d.text[:5000]))
            cv = cat_vocab.get(d.category, set())
            ig = round(len(toks - cv) / float(max(len(toks), 1)), 4) if cv else 0.75
            ring = d.ring_hint if d.ring_hint in ("brood", "pollen", "honey", "honey_distill") else "honey"
            energy = 0.90 if ring == "brood" else 0.22
            # Only check correction/contradiction tension on temporal/project notes (avoids technical-term false positives)
            ten = 0.0
            if ring == "brood" and any(kw in d.text.lower() for kw in TEMPORAL_TENSION_KW):
                ten = 0.35

            nid = "doc:" + d.path
            new_docs.append({"path": d.path, "ring": ring, "info_gain": ig, "tension": ten})
            cands = []
            if ig >= float(cfg["gedig_min_info_gain"]) or ring == "brood":
                for lk in d.links:
                    tgt = ("doc:" + lk["target"]) if ("doc:" + lk["target"]) in nodes else name_to_id.get(norm_name(lk["target"]))
                    if tgt and tgt != nid:
                        cands.append((nid, tgt, "related_to", lk.get("desc", ""), 1.0, "explicit", "verified"))
                tn = norm_name(d.title + " " + d.text[:2500])
                for ent in entities:
                    if any(len(ln) >= 3 and ln in tn for ln in [ent["_norm"]] + ent["_alias_norms"]):
                        cands.append((nid, ent["id"], "mentions", f"geDIG hook (ig={ig})", 1.1, "gedig_hook", "verified" if ring == "brood" else "hypothesis"))

            new_edges.extend(cands)
            if not dry_run:
                conn.execute(
                    "INSERT OR REPLACE INTO nodes (id,kind,label,aliases_json,category,doc_path,ring,energy,"
                    "info_gain,tension,doc_sha256,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    (nid, "doc", d.title, json.dumps(d.aliases, ensure_ascii=False), d.category, d.path, ring, energy, ig, ten, d.sha256, today),
                )
                fts_body = " ".join(tokenize(f"{d.title} {' '.join(d.aliases)} {d.text[:10000]}"))
                conn.execute("INSERT INTO docs_fts (node_id, title, body) VALUES (?,?,?)", (nid, d.title, fts_body))
                for s, dst_id, rel, ft, w, sk, st in cands:
                    conn.execute(
                        "INSERT INTO edges (src,dst,rel,fact_text,weight,source_kind,status,recorded_at,provenance_path) "
                        "VALUES (?,?,?,?,?,?,?,?,?)",
                        (s, dst_id, rel, ft, w, sk, st, today, d.path),
                    )
        if not dry_run and new_docs:
            graph.bump_graph_version_cas(conn, v0)
            conn.commit()
        return {"dry_run": dry_run, "new_docs": len(new_docs), "new_edges": len(new_edges), "samples": new_docs[:6]}
    finally:
        conn.close()


def nrem(
    db_path: str,
    vault_dir: str | None = None,
    cfg_path: str | None = None,
    backup_dir: str | None = None,
    sleep_log: str | None = None,
    dry_run: bool = False,
    force: bool = False,
) -> dict[str, Any]:
    """Run one NREM metabolic consolidation cycle (derived layer only, zero original file mutation)."""
    t0 = time.time()
    cfg = load_config(cfg_path)
    if not cfg.get("enabled", True) and not force:
        return {"status": "paused", "reason": "waxgraph config enabled=false"}

    state_dir = os.path.dirname(os.path.abspath(db_path))
    backup_dir = backup_dir or os.path.join(state_dir, "backups")
    sleep_log = sleep_log or os.path.join(state_dir, "sleep.jsonl")
    bak_path, pruned = (None, []) if dry_run else rolling_backup(db_path, backup_dir, int(cfg["backup_keep_days"]))

    conn = graph.connect(db_path, readonly=False)
    now, today = graph._now_iso(), graph._today()
    try:
        v0 = graph.get_graph_version(conn)
        last_ts = (conn.execute("SELECT value FROM meta WHERE key='last_nrem_at'").fetchone() or ["1970-01-01T00:00:00"])[0]
        logs = conn.execute("SELECT tool, seed_nodes_json, returned_nodes_json FROM retrieval_log WHERE ts > ?", (last_ts,)).fetchall()
        hits: Counter[str] = Counter()
        for lg in logs:
            if lg["tool"] == "wax_feedback":
                continue
            for col in ("seed_nodes_json", "returned_nodes_json"):
                for nid in json.loads(lg[col] or "[]"):
                    if isinstance(nid, str) and not nid.startswith("edge:"):
                        hits[nid] += 1

        decay, floor, brood_floor = float(cfg["energy_decay"]), float(cfg["energy_floor"]), float(cfg["energy_brood_floor"])
        all_nodes = conn.execute("SELECT id, kind, category, doc_path, ring, energy, COALESCE(activation_count,0) as act FROM nodes").fetchall()
        boosted = decayed = 0
        new_energy: dict[str, float] = {}
        for n in all_nodes:
            nid, en = n["id"], float(n["energy"])
            if nid in hits:
                en2 = round(min(1.0, en + min(0.25, hits[nid] * float(cfg["energy_hit_boost"]))), 4)
                boosted += 1
                if not dry_run:
                    conn.execute(
                        "UPDATE nodes SET energy=?, activation_count=COALESCE(activation_count,0)+?, last_activated_at=?, updated_at=? WHERE id=?",
                        (en2, hits[nid], now, today, nid),
                    )
                new_energy[nid] = en2
            else:
                fl = brood_floor if (n["kind"] == "entity" or n["ring"] == "brood") else floor
                en2 = round(max(fl, en * decay), 4)
                new_energy[nid] = en2
                if abs(en2 - en) >= 1e-4:
                    decayed += 1
                    if not dry_run:
                        conn.execute("UPDATE nodes SET energy=?, updated_at=? WHERE id=?", (en2, today, nid))

        # Three-ring hysteresis migration
        moves = {"honey->pollen": 0, "pollen->honey": 0}
        for n in all_nodes:
            nid, ring = n["id"], n["ring"]
            en = new_energy[nid]
            act = int(n["act"]) + hits.get(nid, 0)
            if ring == "honey" and en >= float(cfg["ring_promote_energy"]) and act >= int(cfg["ring_promote_hits"]):
                moves["honey->pollen"] += 1
                if not dry_run:
                    conn.execute("UPDATE nodes SET ring='pollen', updated_at=? WHERE id=?", (today, nid))
            elif ring == "pollen" and en < float(cfg["ring_demote_energy"]) and act == 0:
                moves["pollen->honey"] += 1
                if not dry_run:
                    conn.execute("UPDATE nodes SET ring='honey', updated_at=? WHERE id=?", (today, nid))

        # Validation-gated hypothesis decay & expiry
        hyps = conn.execute("SELECT id, weight, recorded_at, COALESCE(verified_count,0) as vc FROM edges WHERE status='hypothesis'").fetchall()
        promoted = expired = h_decayed = 0
        for e in hyps:
            eid, w, rec, vc = e["id"], float(e["weight"]), e["recorded_at"], int(e["vc"])
            if vc >= int(cfg["hypothesis_promote_verified"]):
                promoted += 1
                if not dry_run:
                    conn.execute("UPDATE edges SET status='verified', weight=MAX(weight,0.90) WHERE id=?", (eid,))
            elif vc == 0:
                w2 = round(max(0.05, w * float(cfg["hypothesis_weight_decay"])), 4)
                if _days_between(rec, today) >= int(cfg["hypothesis_expire_days"]) and w2 < float(cfg["hypothesis_min_weight"]):
                    expired += 1
                    if not dry_run:
                        conn.execute("UPDATE edges SET status='expired', weight=?, invalidated_at=? WHERE id=?", (w2, now, eid))
                elif abs(w2 - w) >= 1e-4:
                    h_decayed += 1
                    if not dry_run:
                        conn.execute("UPDATE edges SET weight=? WHERE id=?", (w2, eid))

        if not dry_run:
            conn.execute("INSERT OR REPLACE INTO meta VALUES ('last_nrem_at', ?)", (now,))
            graph.bump_graph_version_cas(conn, v0)
            conn.commit()
    finally:
        conn.close()

    hook_res = ingest_hook(db_path, vault_dir, cfg_path=cfg_path, dry_run=dry_run) if vault_dir else {"skipped": True}
    report = {
        "status": "ok", "ts": now, "mode": "dry_run" if dry_run else "apply",
        "elapsed_ms": round((time.time() - t0) * 1000, 1),
        "backup": bak_path, "pruned_backups": pruned,
        "logs_harvested": len(logs), "nodes_boosted": boosted, "nodes_decayed": decayed,
        "ring_migrations": moves, "edges_promoted": promoted, "edges_expired": expired,
        "hypothesis_decayed": h_decayed, "ingest_hook": hook_res,
    }
    if not dry_run:
        os.makedirs(os.path.dirname(os.path.abspath(sleep_log)), exist_ok=True)
        with open(sleep_log, "a", encoding="utf-8") as f:
            f.write(json.dumps(report, ensure_ascii=False) + "\n")
    return report


def trustee_review(db_path: str, vault_dir: str, dry_run: bool = False) -> dict[str, Any]:
    """Read-only Trustee Pre-Review: lists evidence-backed foundation bridge candidates.

    Earlier versions automatically cast two accepted votes for matching titles or
    cross-references.  That bypassed the "distinct reviewers" rule, so this
    function now only proposes candidates; a human records feedback explicitly.
    """
    docs = {d.path: d for d in scan_vault(vault_dir)}
    conn = graph.connect(db_path, readonly=True)
    try:
        nodes = graph._load_nodes(conn)
        hyps = [dict(r) for r in conn.execute("SELECT * FROM edges WHERE status='hypothesis' AND rel='bridge'")]
    finally:
        conn.close()

    candidates: list[dict[str, Any]] = []
    deferred = 0
    for e in hyps:
        na, nb = nodes.get(e["src"]), nodes.get(e["dst"])
        if not na or not nb or na["ring"] == "brood" or nb["ring"] == "brood":
            deferred += 1
            continue
        da, db_doc = docs.get(na["doc_path"] or ""), docs.get(nb["doc_path"] or "")
        if not da or not db_doc:
            deferred += 1
            continue
        ta, tb = norm_name(strip_parens(da.title)), norm_name(strip_parens(db_doc.title))
        same = (len(ta) >= 2 and (ta in tb or tb in ta))
        xref = (len(ta) >= 2 and ta in norm_name(db_doc.text)) or (len(tb) >= 2 and tb in norm_name(da.text))
        if same or xref:
            candidates.append({
                "edge_id": e["id"], "src": na["label"], "dst": nb["label"],
                "reason": "same_title" if same else "cross_reference",
            })
        else:
            deferred += 1
    return {
        "read_only": True, "evaluated": len(hyps),
        "candidates": len(candidates), "deferred": deferred,
        "items": candidates[:20],
    }


def status_md(db_path: str, cfg_path: str | None = None, sleep_log: str | None = None) -> str:
    cfg = load_config(cfg_path)
    st = graph.stats(db_path)
    conn = graph.connect(db_path, readonly=True)
    try:
        hot = conn.execute("SELECT label, category, ring, energy, COALESCE(activation_count,0) FROM nodes ORDER BY energy DESC, label ASC LIMIT 8").fetchall()
        hyps = conn.execute(
            "SELECT e.id, n1.label, n2.label, e.weight, e.fact_text FROM edges e "
            "JOIN nodes n1 ON e.src=n1.id JOIN nodes n2 ON e.dst=n2.id "
            "WHERE e.status='hypothesis' ORDER BY e.weight DESC, e.id ASC LIMIT 6"
        ).fetchall()
        last_nrem = (conn.execute("SELECT value FROM meta WHERE key='last_nrem_at'").fetchone() or ["never"])[0]
    finally:
        conn.close()

    L = [
        "# WaxGraph Hive Pulse",
        "",
        f"- Metabolism: `{'enabled' if cfg.get('enabled', True) else 'PAUSED'}` | Last NREM: `{last_nrem}` | Graph Version: `{st['graph_version']}`",
        f"- Scale: **{st['nodes']} nodes / {st['edges']} edges** (verified={st['by_status'].get('verified', 0)}, "
        f"hypothesis={st['by_status'].get('hypothesis', 0)}, expired={st['by_status'].get('expired', 0)})",
        f"- Three Rings: brood={st['by_ring'].get('brood', 0)} | pollen={st['by_ring'].get('pollen', 0)} | "
        f"honey={st['by_ring'].get('honey', 0)} | distill={st['by_ring'].get('honey_distill', 0)}",
        f"- Logged retrievals: {st['retrievals_logged']} | Rejected-edge memory: {st['rejected_memory']}",
        "",
        "## Hottest Nodes (Top Energy)",
    ]
    for r in hot:
        L.append(f"- `{r[3]:.3f}` {r[0]} ({r[1]} · {r[2]} · hits={r[4]})")
    if hyps:
        L += ["", "## Pending Hypothesis Bridges (Use `wax_feedback` to validate or reject)"]
        for r in hyps:
            L.append(f"- `#{r[0]}` {r[1]} ⇄ {r[2]} (w={r[3]:.2f}) | {r[4]}")
    return "\n".join(L) + "\n"
