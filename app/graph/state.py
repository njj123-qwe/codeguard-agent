"""LangGraph State definition (Phase 3: Static analysis + Self-Correction loop)."""

from __future__ import annotations

import operator
from typing import Annotated, Any, TypedDict


class ReviewState(TypedDict):
    """Shared state passed across nodes in CodeGuard-Agent."""

    raw_diff: str
    parsed_files: list[dict[str, Any]]
    raw_issues: Annotated[list[dict[str, Any]], operator.add]
    aggregated_issues: list[dict[str, Any]]
    has_critical_issues: bool
    risk_score: int

    # Phase 3: Auto-fix & Self-Correction state
    fix_filename: str
    fixed_code: str
    fix_explanation: str
    fix_patch_diff: str
    fix_verified: bool
    verification_error: str
    fix_retries: int
    max_retries: int

    # Phase 4 placeholder (used in next phase for human feedback loop)
    human_feedback: str
    approval_status: str

    final_report: str
