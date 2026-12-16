"""Comprehensive unit & end-to-end test suite for WaxGraph (zero external API keys)."""
from __future__ import annotations

import json
import os
import shutil
import tempfile
import unittest

from waxgraph import cartography, embeddings, graph, mcp_server, scanner, sleep, topology


def _write(path: str, text: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text.strip() + "\n")


def _make_synthetic_vault(root: str) -> None:
    """Create a minimal 18-note multi-domain vault with wikilinks and dangling holes."""
    # Foundation (reference) notes across 3 disciplines
    _write(os.path.join(root, "reference/info/entropy.md"), """
---
title: Shannon Entropy
aliases: [信息熵]
category: reference
tags: [information-theory]
created: 2026-01-10
---
# Shannon Entropy
Shannon entropy quantifies the average uncertainty in a probability distribution and sets the lossless compression bound.
See [[Map Equation]] and [[Information Bottleneck]] for graph and lossy extensions.
## Related
- [[Minimum Description Length]] — compression view of model selection
- [[Thermodynamic Entropy]] — statistical physics analogue
""")
    _write(os.path.join(root, "reference/info/map_equation.md"), """
---
title: Map Equation
aliases: [Infomap]
category: reference
tags: [information-theory, graph-theory]
created: 2026-01-12
---
# Map Equation
The Map Equation minimizes the expected description length L(M) of a random walk on a network using two-level Huffman codebooks.
Builds directly on [[Shannon Entropy]] and [[Minimum Description Length]].
""")
    _write(os.path.join(root, "reference/info/mdl.md"), """
---
title: Minimum Description Length
aliases: [MDL]
category: reference
tags: [information-theory]
created: 2026-01-14
---
# Minimum Description Length
MDL formalizes Occam's razor: the best hypothesis minimizes model description length plus residual data encoding length.
Closely linked to [[Shannon Entropy]] and [[Map Equation]].
""")
    _write(os.path.join(root, "reference/info/bottleneck.md"), """
---
title: Information Bottleneck
category: reference
tags: [information-theory]
created: 2026-01-15
---
# Information Bottleneck
Compresses an input variable X into representation T while preserving maximal mutual information with target variable Y.
Related to [[Shannon Entropy]] and [[Rate Distortion Theory]].
""")
    _write(os.path.join(root, "reference/graph/ricci.md"), """
---
title: Ollivier-Ricci Curvature
aliases: [ORC]
category: reference
tags: [graph-theory, geometry]
created: 2026-01-20
---
# Ollivier-Ricci Curvature
Uses Wasserstein optimal transport distance between lazy random-walk neighborhoods to separate positive-curvature clusters from negative-curvature bridges.
Connects to [[Structural Holes]] and [[Personalized PageRank]].
""")
    _write(os.path.join(root, "reference/graph/structural_holes.md"), """
---
title: Structural Holes
category: reference
tags: [graph-theory, networks]
created: 2026-01-21
---
# Structural Holes
Burt's structural hole theory measures network constraint and effective size to locate brokers bridging disjoint communities.
Complements [[Ollivier-Ricci Curvature]] and [[Map Equation]].
""")
    _write(os.path.join(root, "reference/graph/ppr.md"), """
---
title: Personalized PageRank
aliases: [PPR]
category: reference
tags: [graph-theory, retrieval]
created: 2026-01-22
---
# Personalized PageRank
Random walk with restart from query seed nodes; enables fast multi-hop associative graph retrieval without query-time LLM calls.
Related to [[Ollivier-Ricci Curvature]] and [[Map Equation]].
""")
    _write(os.path.join(root, "reference/bio/stigmergy.md"), """
---
title: Stigmergy
aliases: [踪迹协调]
category: reference
tags: [biology, self-organization]
created: 2026-01-25
---
# Stigmergy
Indirect coordination between autonomous agents through persistent traces left in a shared medium, as seen in honeybee comb construction.
Connects to [[Honeycomb Zoning]] and [[Emergence]].
""")
    _write(os.path.join(root, "reference/bio/honeycomb.md"), """
---
title: Honeycomb Zoning
category: reference
tags: [biology, self-organization]
created: 2026-01-26
---
# Honeycomb Zoning
Camazine showed concentric brood, pollen, and honey rings self-emerge on combs from simple local deposition and consumption rules.
Relies on [[Stigmergy]] and [[Minimum Description Length]].
""")
    _write(os.path.join(root, "reference/bio/emergence.md"), """
---
title: Emergence
aliases: [涌现]
category: reference
tags: [complexity, biology]
created: 2026-01-27
---
# Emergence
Macro-level patterns arising from local interactions that cannot be trivially reduced to isolated components.
See [[Stigmergy]] and [[Honeycomb Zoning]].
""")
    # Unlinked semantic twin in a different folder (to generate a real cross-folder hypothesis bridge!)
    _write(os.path.join(root, "reference/graph/emergence_networks.md"), """
---
title: Emergence in Complex Networks
category: reference
tags: [graph-theory, complexity]
created: 2026-01-28
---
# Emergence in Complex Networks
Emergence in large networks manifests as macro-level patterns arising from local interactions, community phase transitions, and structural bridges.
""")

    # Active project notes
    _write(os.path.join(root, "projects/api_policy_v1.md"), """
---
title: API Rate Limit Policy v1
category: projects
ring: brood
created: 2026-02-01
---
# API Rate Limit Policy v1
Initial policy setting free tier throughput at 100 req/min. Connects to [[Personalized PageRank]] service budget.
""")
    _write(os.path.join(root, "projects/api_policy_v2.md"), """
---
title: API Rate Limit Policy v2
category: projects
ring: brood
created: 2026-04-01
---
# API Rate Limit Policy v2
Updated policy superseding v1. References [[API Rate Limit Policy v1]] and [[Information Bottleneck]].
""")

    # Synthetic weekly logs with shared boilerplate lines (for stream diagnosis)
    for w in range(1, 6):
        _write(os.path.join(root, f"logs/2026-W0{w}.md"), f"""
---
title: Weekly Ops Log 2026-W0{w}
category: logs
created: 2026-03-0{w}
---
# Weekly Ops Log 2026-W0{w}
Standard Header: Automated weekly digest generated by local pipeline.
Disclaimer: Metrics reflect staging measurements only and exclude test traffic.
Queue Status: All workers healthy, zero unrecovered crashes.
Week {w} Highlight: Observed latency drop of {w * 4}% after indexing tweak #{w}.
""")


class TestWaxGraphEndToEnd(unittest.TestCase):
    def setUp(self) -> None:
        self.td = tempfile.mkdtemp(prefix="waxgraph_test_")
        self.vault = os.path.join(self.td, "vault")
        self.out = os.path.join(self.td, "out")
        _make_synthetic_vault(self.vault)

    def tearDown(self) -> None:
        shutil.rmtree(self.td, ignore_errors=True)

    def test_full_pipeline_scan_build_sleep_mcp(self) -> None:
        # 1. Scan & Embed (zero API keys)
        docs = scanner.scan_vault(self.vault)
        self.assertEqual(len(docs), 18)
        V, emeta = embeddings.compute_embeddings(docs, backend="tfidf")
        self.assertEqual(V.shape[0], 18)
        self.assertEqual(emeta["backend"], "tfidf-svd")

        # 2. Mathematical Topology
        ana = topology.analyze_vault(docs, V, emeta)
        it = ana["information_theory"]
        self.assertGreater(it["L1_flat_bits"], 0)
        self.assertLessEqual(it["L_macro_bits"], it["L1_flat_bits"] + 1e-6)
        self.assertGreater(ana["graph"]["explicit_edges"], 10)
        # Dangling holes must include Thermodynamic Entropy / Rate Distortion Theory
        hole_names = {h["concept"] for h in ana["dangling_holes"]}
        self.assertIn("Thermodynamic Entropy", hole_names)
        # Boilerplate detection on logs/
        log_diag = next(s for s in ana["stream_diagnosis"] if s["folder"] == "logs")
        self.assertGreater(log_diag["boilerplate_line_ratio"], 0.30)

        # 3. Cartography (HTML + diagnosis + _maps/)
        html_p = cartography.write_honeycomb_html(ana, os.path.join(self.out, "honeycomb_map.html"))
        diag_p = cartography.write_diagnosis_md(ana, os.path.join(self.out, "diagnosis.md"))
        map_files = cartography.write_derived_maps(ana, os.path.join(self.out, "_maps"))
        self.assertTrue(os.path.exists(html_p) and os.path.getsize(html_p) > 8000)
        self.assertTrue(os.path.exists(diag_p))
        self.assertGreaterEqual(len(map_files), 3)

        # 4. SQLite Graph Build + Search
        db_p = os.path.join(self.out, "waxgraph.db")
        st = graph.build_graph_db(docs, ana, db_p, foundation_categories={"reference"})
        self.assertGreater(st["edges"], 0)

        sr = graph.search_md(db_p, "API Rate Limit Policy", log=True)
        self.assertIn("Main Zone", sr)
        self.assertIn("Bridge Zone", sr)

        # 5. Optimistic Lock CAS
        conn = graph.connect(db_p, readonly=False)
        v_cur = graph.get_graph_version(conn)
        with self.assertRaises(RuntimeError):
            graph.bump_graph_version_cas(conn, v_cur + 99)
        conn.close()

        # 6. Validation-Gated Hebbian Feedback + Rejected-Edge Memory
        conn = graph.connect(db_p, readonly=True)
        hyps = [r[0] for r in conn.execute("SELECT id FROM edges WHERE status='hypothesis' LIMIT 2")]
        conn.close()
        if len(hyps) >= 1:
            fb1 = sleep.record_feedback(db_p, verdict="accepted", edge_id=hyps[0],
                                        actor="agent:test", evidence="unit test", idem_key="test-fb-1")
            self.assertEqual(fb1["action"], "reinforced")
            retry = sleep.record_feedback(db_p, verdict="accepted", edge_id=hyps[0],
                                          actor="agent:test", evidence="unit test", idem_key="test-fb-1")
            self.assertEqual(retry["action"], "duplicate_ignored")
            same_actor = sleep.record_feedback(db_p, verdict="accepted", edge_id=hyps[0], actor="agent:test")
            self.assertEqual(same_actor["action"], "already_recorded")
            fb2 = sleep.record_feedback(db_p, verdict="accepted", edge_id=hyps[0],
                                        actor="human:test", evidence="second, independent reviewer")
            self.assertEqual(fb2["action"], "promoted_to_verified")
            retracted = sleep.record_feedback(db_p, verdict="rejected", edge_id=hyps[0],
                                              actor="human:test", evidence="retraction unit test")
            self.assertEqual(retracted["action"], "retracted")
        if len(hyps) >= 2:
            fbr = sleep.record_feedback(db_p, verdict="rejected", edge_id=hyps[1], note="false bridge",
                                        actor="agent:test", evidence="counterexample in unit test")
            self.assertEqual(fbr["action"], "expired_hypothesis")
            self.assertGreaterEqual(graph.stats(db_p)["rejected_memory"], 1)

        # 7. geDIG Incremental Ingest Hook + NREM Sleep (dry_run & apply)
        _write(os.path.join(self.vault, "projects/new_note.md"), """
---
title: New Architecture Note
category: projects
ring: brood
---
# New Architecture Note
Explores [[Stigmergy]] and [[Map Equation]] for distributed indexing.
""")
        dr = sleep.nrem(db_p, vault_dir=self.vault, dry_run=True)
        self.assertEqual(dr["status"], "ok")
        self.assertIsNone(dr["backup"])
        self.assertEqual(dr["ingest_hook"]["new_docs"], 1)

        ap = sleep.nrem(db_p, vault_dir=self.vault, dry_run=False)
        self.assertEqual(ap["status"], "ok")
        self.assertTrue(os.path.exists(ap["backup"]))
        self.assertEqual(ap["ingest_hook"]["new_docs"], 1)

        # 8. Pure-stdlib MCP Server Protocol Handling
        r_init = mcp_server.handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}, db_p)
        self.assertEqual(r_init["result"]["serverInfo"]["name"], "waxgraph")
        r_list = mcp_server.handle_request({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}, db_p)
        self.assertEqual(len(r_list["result"]["tools"]), 3)   # read-only by default
        r_list_all = mcp_server.handle_request({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
                                               db_p, read_only=False)
        self.assertEqual(len(r_list_all["result"]["tools"]), 5)
        r_denied = mcp_server.handle_request(
            {"jsonrpc": "2.0", "id": 4, "method": "tools/call",
             "params": {"name": "wax_feedback", "arguments": {"verdict": "accepted", "actor": "agent:test"}}},
            db_p,
        )
        self.assertTrue(r_denied["result"]["isError"])
        r_st = mcp_server.handle_request(
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "wax_status", "arguments": {}}},
            db_p,
        )
        self.assertFalse(r_st["result"]["isError"])
        self.assertIn("WaxGraph Hive Pulse", r_st["result"]["content"][0]["text"])


if __name__ == "__main__":
    unittest.main()
