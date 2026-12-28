"""MCP tool surface tests: annotations coverage, write-tool guards, seed dampening.

Addresses M8ven Trust Index findings (Grade C → B path):
  - 6/6→5/5 tools missing the four MCP hint annotations
  - no tests referencing MCP tool handlers by name
  - Chinese multi-token queries: name-seeds crowd out BM25 content matches
"""
from waxgraph.mcp_server import TOOLS, WRITE_TOOL_NAMES
from waxgraph.graph import SHORT_ALIAS_MIN_LEN, _name_seed_share, _name_seeds
from waxgraph.scanner import norm_name

EXPECTED_HINTS = {"readOnlyHint", "destructiveHint", "idempotentHint", "openWorldHint"}
EXPECTED_NAMES = {"wax_search", "wax_neighbors", "wax_status", "wax_feedback", "wax_sleep"}


def test_tool_surface_is_stable():
    names = {t["name"] for t in TOOLS}
    assert names == EXPECTED_NAMES


def test_every_tool_has_all_four_annotations():
    for tool in TOOLS:
        ann = tool.get("annotations")
        assert isinstance(ann, dict), f"{tool['name']} missing annotations dict"
        missing = EXPECTED_HINTS - set(ann)
        assert not missing, f"{tool['name']} missing hints: {sorted(missing)}"
        for key, value in ann.items():
            assert isinstance(value, bool), f"{tool['name']}.{key} must be bool, got {value!r}"


def test_read_tools_are_marked_readonly_and_non_destructive():
    for tool in TOOLS:
        if tool["name"] in WRITE_TOOL_NAMES:
            continue
        assert tool["annotations"]["readOnlyHint"] is True, tool["name"]
        assert tool["annotations"]["destructiveHint"] is False, tool["name"]


def test_write_tools_are_marked_destructive():
    for tool in TOOLS:
        if tool["name"] in WRITE_TOOL_NAMES:
            assert tool["annotations"]["readOnlyHint"] is False, tool["name"]
            assert tool["annotations"]["destructiveHint"] is True, tool["name"]


def test_wax_search_is_not_idempotent_it_logs_retrievals():
    tool = next(t for t in TOOLS if t["name"] == "wax_search")
    assert tool["annotations"]["idempotentHint"] is False


def test_name_seed_share_keeps_single_token_weight():
    assert _name_seed_share(1) == 1.0


def test_name_seed_share_dampens_multitoken_queries():
    # 5-token query: a name containing one query token gets 1/5 of the legacy boost
    assert abs(_name_seed_share(5) - 0.2) < 1e-9
    assert _name_seed_share(0) == 1.0  # defensive: degenerate query -> full weight


def _node(label: str, aliases=()) -> dict:
    return {"label": label, "kind": "doc", "_norm": norm_name(label), "_alias_norms": [norm_name(a) for a in aliases]}


def test_short_alias_threshold_is_three():
    assert SHORT_ALIAS_MIN_LEN == 3


def test_short_alias_does_not_seed_by_containment():
    # "GR" is the alias of a note whose title is unrelated to grok; "gr" ⊂ "grok"
    # must not make it a seed for a grok query (it used to score 2.x and outrank token matches).
    nodes = {
        "doc:grok-team": _node("Grok 团队管理"),
        "doc:gr": _node("xAI 公司", ["GR"]),
        "doc:ai": _node("人工智能", ["AI"]),
    }
    hits = {nid: sc for sc, nid in _name_seeds(nodes, "grok 团队管理 maintain")}
    assert "doc:grok-team" in hits and hits["doc:grok-team"] >= 2.0  # real result keeps containment score
    assert "doc:gr" not in hits  # short alias "gr" no longer matches by containment
    assert "doc:ai" not in hits  # "ai" ⊂ "maintain" no longer matches either


def test_short_alias_still_matches_whole_query_exactly():
    nodes = {"doc:gr": _node("xAI 公司", ["GR"]), "doc:other": _node("Grok 使用指南")}
    hits = {nid: sc for sc, nid in _name_seeds(nodes, "GR")}
    assert hits.get("doc:gr", 0) >= 2.0  # alias "gr" == query -> exact whole-query match keeps containment score
    # abbreviation -> full name (query "gr" ⊂ alias "grok") still works: the long side is unrestricted
    assert "doc:other" in hits


def test_long_alias_containment_behaviour_unchanged():
    nodes = {
        "doc:team": _node("团队管理", ["Grok Team Management", "团队管理手册"]),
        "doc:unrelated": _node("膳食指南"),
    }
    hits = {nid: sc for sc, nid in _name_seeds(nodes, "grok team management 入门")}
    assert hits.get("doc:team", 0) >= 2.0  # long alias contained in query -> containment score as before
    assert "doc:unrelated" not in hits
    # a long alias containing the whole query still matches (reverse containment)
    hits2 = {nid: sc for sc, nid in _name_seeds(nodes, "团队管理手册")}
    assert hits2.get("doc:team", 0) >= 2.0
