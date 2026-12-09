"""Graph builder for CodeGuard-Agent (Phase 1: Linear StateGraph)."""

from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from app.graph.nodes import export_report_node, parse_diff_node, review_code_node
from app.graph.state import ReviewState


def build_review_graph():
    """Construct and compile the Phase 1 linear StateGraph."""
    builder = StateGraph(ReviewState)

    builder.add_node("parse_diff", parse_diff_node)
    builder.add_node("review_code", review_code_node)
    builder.add_node("export_report", export_report_node)

    builder.add_edge(START, "parse_diff")
    builder.add_edge("parse_diff", "review_code")
    builder.add_edge("review_code", "export_report")
    builder.add_edge("export_report", END)

    return builder.compile()
