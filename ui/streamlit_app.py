"""Streamlit interactive workbench for CodeGuard-Agent."""

from __future__ import annotations

import sys
import uuid
from pathlib import Path

ROOT_DIR = str(Path(__file__).resolve().parent.parent)
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

import streamlit as st
from langgraph.types import Command

from app.config import get_settings
from app.graph.builder import (
    build_review_graph,
    create_sqlite_checkpointer,
    make_initial_state,
)

st.set_page_config(page_title="CodeGuard-Agent | LangGraph PR 审查助手", layout="wide")


@st.cache_resource
def get_graph():
    return build_review_graph(checkpointer=create_sqlite_checkpointer())


def load_sample_diff() -> str:
    sample_path = Path(__file__).resolve().parent.parent / "examples" / "sample_buggy.diff"
    return sample_path.read_text(encoding="utf-8")


def main() -> None:
    graph = get_graph()
    settings = get_settings()

    st.title("CodeGuard-Agent：基于 LangGraph 的自动化代码审查助手")
    st.caption("并行多维度审查 · Pydantic 结构化输出 · AST 自检反思循环 · Human-in-the-Loop 审批流 · SQLite 持久化")

    with st.sidebar:
        st.header("运行配置")
        if settings.has_live_llm:
            st.success(f"在线 LLM 模式：`{settings.llm_model}`")
        else:
            st.info("本地 Mock 演示模式（在 `.env` 配置 `LLM_API_KEY` 可切换 DeepSeek / 通义千问）")

        if "thread_id" not in st.session_state:
            st.session_state.thread_id = f"ui-{uuid.uuid4().hex[:8]}"

        st.text_input("当前 Thread ID（持久化会话）", key="thread_id")
        if st.button("新建会话 Thread"):
            st.session_state.thread_id = f"ui-{uuid.uuid4().hex[:8]}"
            st.session_state.pop("last_interrupt", None)
            st.session_state.pop("final_report", None)
            st.session_state.pop("fix_patch_diff", None)
            st.session_state.pop("trace_log", None)
            st.rerun()

        with st.expander("查看 LangGraph 状态机定义（Mermaid）"):
            st.code(graph.get_graph().draw_mermaid(), language="mermaid")

    if "diff_input" not in st.session_state:
        st.session_state.diff_input = load_sample_diff()

    col_btn1, col_btn2 = st.columns([1, 4])
    with col_btn1:
        if st.button("加载内置 Buggy Diff 示例"):
            st.session_state.diff_input = load_sample_diff()
            st.rerun()

    raw_diff = st.text_area(
        "粘贴 Git Diff（例如 `git diff` 输出）",
        value=st.session_state.diff_input,
        height=240,
    )

    if st.button("开始自动化代码审查", type="primary"):
        if not raw_diff.strip():
            st.warning("请先输入有效的 Git Diff。")
            return

        config = {"configurable": {"thread_id": st.session_state.thread_id}}
        trace_log: list[str] = []
        interrupt_payload = None

        with st.status("正在执行 LangGraph 审查工作流...", expanded=True) as status:
            for chunk in graph.stream(
                make_initial_state(raw_diff),
                config=config,
                stream_mode="updates",
            ):
                for node_name, update in chunk.items():
                    if node_name == "__interrupt__":
                        interrupt_payload = update[0].value if isinstance(update, tuple) and update else {}
                        msg = "⏸️ 工作流在 `human_approval` 节点暂停，等待人工审批"
                        trace_log.append(msg)
                        st.write(msg)
                    else:
                        msg = f"✅ 节点 `{node_name}` 执行完成"
                        trace_log.append(msg)
                        st.write(msg)

            if interrupt_payload:
                status.update(label="已暂停：等待人工审批修复方案", state="complete")
            else:
                status.update(label="审查完成", state="complete")

        snapshot = graph.get_state(config)
        st.session_state.trace_log = trace_log
        st.session_state.last_interrupt = interrupt_payload
        st.session_state.final_report = snapshot.values.get("final_report", "")
        st.session_state.fix_patch_diff = snapshot.values.get("fix_patch_diff", "")

    # Human-in-the-Loop approval panel
    if st.session_state.get("last_interrupt"):
        payload = st.session_state["last_interrupt"]
        st.divider()
        st.subheader("人工审批工作台（Human-in-the-Loop）")
        st.warning(
            f"检测到高危问题（风险分 `{payload.get('risk_score', 0)}/100`），"
            f"Agent 已自动生成修复方案并通过校验：`{payload.get('fix_verified')}`。"
        )
        st.markdown(f"**改动说明**：{payload.get('fix_explanation', '')}")
        st.code(payload.get("fix_patch_diff", ""), language="diff")

        feedback = st.text_input("审批备注 / 打回修改意见（可选）", placeholder="例如：请增加类型注解或保留原函数签名")
        c1, c2, c3 = st.columns(3)

        def _resume(action: str) -> None:
            config = {"configurable": {"thread_id": st.session_state.thread_id}}
            result = graph.invoke(
                Command(resume={"action": action, "feedback": feedback}),
                config=config,
            )
            if "__interrupt__" in result:
                st.session_state.last_interrupt = result["__interrupt__"][0].value
            else:
                st.session_state.last_interrupt = None
            st.session_state.final_report = result.get("final_report", "")
            st.session_state.fix_patch_diff = result.get("fix_patch_diff", "")
            st.rerun()

        with c1:
            if st.button("批准并导出 Patch", type="primary", use_container_width=True):
                _resume("approve")
        with c2:
            if st.button("附意见打回重写", use_container_width=True):
                _resume("revise")
        with c3:
            if st.button("拒绝修复（仅导出报告）", use_container_width=True):
                _resume("reject")

    if st.session_state.get("final_report"):
        st.divider()
        st.markdown(st.session_state["final_report"])
        if st.session_state.get("fix_patch_diff"):
            st.download_button(
                label="下载可应用的 .patch 文件",
                data=st.session_state["fix_patch_diff"],
                file_name="codeguard_fix.patch",
                mime="text/x-diff",
            )


if __name__ == "__main__":
    main()
