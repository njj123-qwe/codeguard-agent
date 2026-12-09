"""LangGraph State definition (Phase 1: Minimal linear workflow)."""

from __future__ import annotations

from typing import Any, TypedDict


class ReviewState(TypedDict):
    """Shared state passed between nodes in the CodeGuard-Agent graph."""

    raw_diff: str
    parsed_files: list[dict[str, Any]]
    review_summary: str
    final_report: str
