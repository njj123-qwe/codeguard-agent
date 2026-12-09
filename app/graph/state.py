"""LangGraph State definition (Phase 2: Parallel fan-out with Reducer)."""

from __future__ import annotations

import operator
from typing import Annotated, Any, TypedDict


class ReviewState(TypedDict):
    """Shared state passed across nodes in CodeGuard-Agent.

    Note: `raw_issues` uses `Annotated[list[...], operator.add]` as a Reducer so
    parallel reviewer branches safely append findings without overwriting each other.
    """

    raw_diff: str
    parsed_files: list[dict[str, Any]]
    raw_issues: Annotated[list[dict[str, Any]], operator.add]
    aggregated_issues: list[dict[str, Any]]
    has_critical_issues: bool
    risk_score: int
    final_report: str
