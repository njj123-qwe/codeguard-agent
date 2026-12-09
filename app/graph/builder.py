"""Graph builder for CodeGuard-Agent (Phase 4: SqliteSaver + Human-in-the-Loop)."""

from __future__ import annotations

import sqlite3
from typing import Any, Literal

from langgraph.checkpoint.memory import MemorySaver
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph

from app.config import get_settings
from app.graph.nodes import (
    aggregate_report_node,
    export_report_node,
    generate_fix_node,
    human_approval_node,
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


def route_after_verify(state: ReviewState) -> Literal["generate_fix", "human_approval"]:
    """Conditional Edge: retry fix generation if verification failed and retries remain."""
    if not state.get("fix_verified", False) and state.get("fix_retries", 0) < state.get("max_retries", 2):
        return "generate_fix"
    return "human_approval"


def create_sqlite_checkpointer(db_path: str | None = None) -> SqliteSaver:
    """Create a thread-safe SQLite checkpointer for persistent workflow state."""
    path = db_path or get_settings().checkpoint_db_path
    conn = sqlite3.connect(path, check_same_thread=False)
    saver = SqliteSaver(conn)
    saver.setup()
    return saver


def make_initial_state(raw_diff: str, max_retries: int = 2) -> ReviewState:
    """Create a clean initial ReviewState payload."""
    return {
        "raw_diff": raw_diff,
        "parsed_files": [],
        "raw_issues": [],
        "aggregated_issues": [],
        "has_critical_issues": False,
        "risk_score": 0,
        "fix_filename": "",
        "fixed_code": "",
        "fix_explanation": "",
        "fix_patch_diff": "",
        "fix_verified": False,
        "verification_error": "",
        "fix_retries": 0,
        "max_retries": max_retries,
        "human_feedback": "",
        "approval_status": "pending",
        "final_report": "",
    }


def build_review_graph(checkpointer: Any | None = None):
    """Construct and compile the full CodeGuard-Agent StateGraph."""
    builder = StateGraph(ReviewState)

    builder.add_node("parse_diff", parse_diff_node)
    builder.add_node("static_check", static_check_node)
    builder.add_node("security_reviewer", security_reviewer_node)
    builder.add_node("performance_reviewer", performance_reviewer_node)
    builder.add_node("logic_reviewer", logic_reviewer_node)
    builder.add_node("aggregate_report", aggregate_report_node)
    builder.add_node("generate_fix", generate_fix_node)
    builder.add_node("verify_fix", verify_fix_node)
    builder.add_node("human_approval", human_approval_node)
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

    # Self-Correction loop -> Human-in-the-Loop approval
    builder.add_conditional_edges(
        "verify_fix",
        route_after_verify,
        {"generate_fix": "generate_fix", "human_approval": "human_approval"},
    )

    builder.add_edge("export_report", END)

    active_checkpointer = checkpointer if checkpointer is not None else MemorySaver()
    return builder.compile(checkpointer=active_checkpointer)
