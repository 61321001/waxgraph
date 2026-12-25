"""MCP tool surface tests: annotations coverage, write-tool guards, seed dampening.

Addresses M8ven Trust Index findings (Grade C → B path):
  - 6/6→5/5 tools missing the four MCP hint annotations
  - no tests referencing MCP tool handlers by name
  - Chinese multi-token queries: name-seeds crowd out BM25 content matches
"""
from waxgraph.mcp_server import TOOLS, WRITE_TOOL_NAMES
from waxgraph.graph import _name_seed_share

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
