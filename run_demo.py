"""CLI demo runner for CodeGuard-Agent (Phase 4: Persistent Human-in-the-Loop)."""

from __future__ import annotations

import uuid
from pathlib import Path

from langgraph.types import Command

from app.graph.builder import (
    build_review_graph,
    create_sqlite_checkpointer,
    make_initial_state,
)


def main() -> None:
    diff_path = Path(__file__).parent / "examples" / "sample_buggy.diff"
    raw_diff = diff_path.read_text(encoding="utf-8")

    checkpointer = create_sqlite_checkpointer()
    graph = build_review_graph(checkpointer=checkpointer)

    print("=== LangGraph Mermaid 结构 ===")
    print(graph.get_graph().draw_mermaid())

    thread_id = f"demo-{uuid.uuid4().hex[:8]}"
    config = {"configurable": {"thread_id": thread_id}}

    print(f"\n=== 1. 启动审查任务 (thread_id={thread_id}) ===")
    first_result = graph.invoke(make_initial_state(raw_diff), config=config)

    if "__interrupt__" in first_result:
        interrupt_payload = first_result["__interrupt__"][0].value
        print("\n=== 2. 工作流已在 human_approval 节点挂起，等待人工审批 ===")
        print(f"文件: {interrupt_payload['filename']}")
        print(f"风险分: {interrupt_payload['risk_score']}/100")
        print(f"说明: {interrupt_payload['fix_explanation']}")

        print("\n=== 3. 模拟人工审批：点击 Approve 恢复执行 ===")
        final_result = graph.invoke(
            Command(resume={"action": "approve", "feedback": "LGTM, 准许导出 Patch"}),
            config=config,
        )
    else:
        final_result = first_result

    print("\n=== 最终审查报告 ===")
    print(final_result["final_report"])


if __name__ == "__main__":
    main()
