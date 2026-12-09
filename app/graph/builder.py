"""Graph builder for CodeGuard-Agent (Phase 3: Static Check + Self-Correction Loop)."""

from __future__ import annotations

from typing import Literal

from langgraph.graph import END, START, StateGraph

from app.graph.nodes import (
    aggregate_report_node,
    export_report_node,
    generate_fix_node,
    logic_reviewer_node,
    parse_diff_node,
    performance_reviewer_node,
    security_reviewer_node,
    static_check_node,
    verify_fix_node,
)
from app.graph.state import ReviewState


def route_after_aggregate(state: ReviewState) -> Literal["generate_fix", "export_report"]:
    """Conditional Edge: trigger auto-fix only if P0/P1 critical issues exist."""
    if state.get("has_critical_issues", False):
        return "generate_fix"
    return "export_report"


def route_after_verify(state: ReviewState) -> Literal["generate_fix", "export_report"]:
    """Conditional Edge: retry fix generation if verification failed and retries remain."""
    if not state.get("fix_verified", False) and state.get("fix_retries", 0) < state.get("max_retries", 2):
        return "generate_fix"
    return "export_report"


def build_review_graph():
    """Construct and compile the Phase 3 StateGraph with self-correction loop."""
    builder = StateGraph(ReviewState)

    builder.add_node("parse_diff", parse_diff_node)
    builder.add_node("static_check", static_check_node)
    builder.add_node("security_reviewer", security_reviewer_node)
    builder.add_node("performance_reviewer", performance_reviewer_node)
    builder.add_node("logic_reviewer", logic_reviewer_node)
    builder.add_node("aggregate_report", aggregate_report_node)
    builder.add_node("generate_fix", generate_fix_node)
    builder.add_node("verify_fix", verify_fix_node)
    builder.add_node("export_report", export_report_node)

    builder.add_edge(START, "parse_diff")
    builder.add_edge("parse_diff", "static_check")

    # Fan-out: parallel specialist reviewers
    builder.add_edge("static_check", "security_reviewer")
    builder.add_edge("static_check", "performance_reviewer")
    builder.add_edge("static_check", "logic_reviewer")

    # Fan-in
    builder.add_edge("security_reviewer", "aggregate_report")
    builder.add_edge("performance_reviewer", "aggregate_report")
    builder.add_edge("logic_reviewer", "aggregate_report")

    # Conditional routing: high-risk -> auto-fix; low-risk -> export directly
    builder.add_conditional_edges(
        "aggregate_report",
        route_after_aggregate,
        {"generate_fix": "generate_fix", "export_report": "export_report"},
    )

    builder.add_edge("generate_fix", "verify_fix")

    # Self-Correction loop
    builder.add_conditional_edges(
        "verify_fix",
        route_after_verify,
        {"generate_fix": "generate_fix", "export_report": "export_report"},
    )

    builder.add_edge("export_report", END)

    return builder.compile()
