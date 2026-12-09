"""LangGraph Nodes (Phase 1: parse_diff -> review_code -> export_report)."""

from __future__ import annotations

from langchain_core.messages import HumanMessage, SystemMessage

from app.config import get_llm
from app.graph.state import ReviewState
from app.tools.diff_parser import parse_unified_diff


def parse_diff_node(state: ReviewState) -> dict:
    """Node 1: Parse raw Git Diff into structured per-file metadata."""
    parsed_files = parse_unified_diff(state["raw_diff"])
    return {"parsed_files": parsed_files}


def review_code_node(state: ReviewState) -> dict:
    """Node 2: Review parsed diff using an OpenAI-compatible LLM (or mock fallback)."""
    llm = get_llm()
    files = state.get("parsed_files", [])
    if not files:
        return {"review_summary": "未检测到有效的文件变更。"}

    if llm is None:
        # Built-in deterministic fallback when LLM_API_KEY is not configured yet
        file_names = ", ".join(f["filename"] for f in files)
        return {
            "review_summary": (
                f"[Mock 模式] 已扫描变更文件：{file_names}。\n"
                "- [P0 安全] 发现硬编码敏感凭证（DB_PASSWORD）与 SQL 字符串拼接注入风险。\n"
                "- [P1 性能] `find_duplicate_emails` 使用双重循环 O(n^2)，建议改用集合去重 O(n)。\n"
                "- [P1 逻辑] `calculate_average_age` 未处理空列表导致 ZeroDivisionError。"
            )
        }

    prompt = (
        "你是一名资深代码审查专家，请针对以下 Git Diff 指出安全漏洞、性能瓶颈和逻辑 Bug，"
        "按 P0/P1/P2 分级给出简洁建议：\n\n"
        f"{state['raw_diff']}"
    )
    response = llm.invoke([
        SystemMessage(content="你是严谨的 DevOps 代码审查助手，请使用中文输出。"),
        HumanMessage(content=prompt),
    ])
    return {"review_summary": str(response.content)}


def export_report_node(state: ReviewState) -> dict:
    """Node 3: Format the final Markdown code review report."""
    files = state.get("parsed_files", [])
    file_list = "\n".join(f"- `{f['filename']}` (+{len(f['added_lines'])} 行)" for f in files)
    report = (
        "# CodeGuard-Agent 代码审查报告 (Phase 1)\n\n"
        f"## 变更文件\n{file_list or '- 无'}\n\n"
        f"## 审查结论\n{state.get('review_summary', '')}\n"
    )
    return {"final_report": report}
