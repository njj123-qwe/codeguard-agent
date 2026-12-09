"""CLI demo runner for CodeGuard-Agent."""

from __future__ import annotations

from pathlib import Path

from app.graph.builder import build_review_graph


def main() -> None:
    diff_path = Path(__file__).parent / "examples" / "sample_buggy.diff"
    raw_diff = diff_path.read_text(encoding="utf-8")

    graph = build_review_graph()

    print("=== LangGraph Mermaid 结构 ===")
    print(graph.get_graph().draw_mermaid())

    result = graph.invoke({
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
        "max_retries": 2,
        "human_feedback": "",
        "approval_status": "auto",
        "final_report": "",
    })

    print("\n=== 执行结果 ===")
    print(result["final_report"])


if __name__ == "__main__":
    main()
