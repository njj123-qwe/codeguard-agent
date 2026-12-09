"""Graph builder for CodeGuard-Agent (Phase 2: Parallel Fan-out / Fan-in)."""

from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from app.graph.nodes import (
    aggregate_report_node,
    export_report_node,
    logic_reviewer_node,
    parse_diff_node,
    performance_reviewer_node,
    security_reviewer_node,
)
from app.graph.state import ReviewState


def build_review_graph():
    """Construct and compile the Phase 2 parallel multi-reviewer StateGraph."""
    builder = StateGraph(ReviewState)

    builder.add_node("parse_diff", parse_diff_node)
    builder.add_node("security_reviewer", security_reviewer_node)
    builder.add_node("performance_reviewer", performance_reviewer_node)
    builder.add_node("logic_reviewer", logic_reviewer_node)
    builder.add_node("aggregate_report", aggregate_report_node)
    builder.add_node("export_report", export_report_node)

    builder.add_edge(START, "parse_diff")

    # Fan-out: execute 3 specialized reviewers in parallel
    builder.add_edge("parse_diff", "security_reviewer")
    builder.add_edge("parse_diff", "performance_reviewer")
    builder.add_edge("parse_diff", "logic_reviewer")

    # Fan-in: aggregate all parallel findings via State Reducer
    builder.add_edge("security_reviewer", "aggregate_report")
    builder.add_edge("performance_reviewer", "aggregate_report")
    builder.add_edge("logic_reviewer", "aggregate_report")

    builder.add_edge("aggregate_report", "export_report")
    builder.add_edge("export_report", END)

    return builder.compile()
