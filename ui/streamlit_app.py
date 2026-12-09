"""Commercial Code Review UI — GitHub PR + CodeRabbit / Cursor BugBot Inspired Design."""

from __future__ import annotations

import html
import sys
import uuid
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import streamlit as st
from langgraph.types import Command

from app.graph.builder import (
    build_review_graph,
    create_sqlite_checkpointer,
    make_initial_state,
)

st.set_page_config(
    page_title="CodeGuard AI · 智能代码审查",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded",
)

CODEGUARD_CSS = """
<style>
:root {
    --bg: #FFFFFF;
    --sidebar-bg: #F6F8FA;
    --surface: #FFFFFF;
    --ink: #1F2328;
    --secondary: #59636E;
    --muted: #8B949E;
    --accent: #0071E3;
    --border: #D1D9E0;
    --border-light: #EAECEF;
    --red-bg: #FEF2F2;
    --red-ink: #DC2626;
    --amber-bg: #FFFBEB;
    --amber-ink: #D97706;
    --blue-bg: #EFF6FF;
    --blue-ink: #2563EB;
    --green-bg: #ECFDF5;
    --green-ink: #15803D;
}

html, body, [class*="css"], .stApp {
    font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", "PingFang SC",
                 "Segoe UI", "Helvetica Neue", sans-serif !important;
    color: var(--ink) !important;
    background-color: var(--bg) !important;
    -webkit-font-smoothing: antialiased;
}

#MainMenu, footer { visibility: hidden; }
header[data-testid="stHeader"] {
    background: rgba(255, 255, 255, 0.88) !important;
    backdrop-filter: blur(12px);
    border-bottom: 1px solid var(--border-light);
}

.block-container {
    max-width: 940px !important;
    padding-top: 1.8rem !important;
    padding-bottom: 4rem !important;
}

/* ===== Sidebar (GitHub / Linear Style) ===== */
section[data-testid="stSidebar"] {
    background-color: var(--sidebar-bg) !important;
    border-right: 1px solid var(--border-light) !important;
    width: 264px !important;
}
section[data-testid="stSidebar"] .block-container {
    padding: 1.25rem 1rem !important;
}
.sb-brand {
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 4px 4px 16px 4px;
}
.sb-logo {
    width: 30px;
    height: 30px;
    border-radius: 8px;
    background: linear-gradient(135deg, #0071E3 0%, #1D4ED8 100%);
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
}
.sb-name {
    font-size: 15.5px;
    font-weight: 700;
    color: var(--ink);
    letter-spacing: -0.02em;
}
.sb-label {
    font-size: 11.5px;
    font-weight: 600;
    color: var(--muted);
    padding: 14px 6px 6px 6px;
}
section[data-testid="stSidebar"] .stButton > button {
    width: 100%;
    text-align: left !important;
    justify-content: flex-start !important;
    border-radius: 10px !important;
    padding: 0.48rem 0.8rem !important;
    font-size: 13.5px !important;
    font-weight: 500 !important;
    background: transparent !important;
    color: #374151 !important;
    border: 1px solid transparent !important;
    box-shadow: none !important;
}
section[data-testid="stSidebar"] .stButton > button:hover {
    background: #EAECEF !important;
    color: var(--ink) !important;
}
section[data-testid="stSidebar"] button[data-testid="stBaseButton-primary"] {
    background: #FFFFFF !important;
    color: var(--ink) !important;
    border: 1px solid var(--border) !important;
    justify-content: center !important;
    font-weight: 600 !important;
    box-shadow: 0 1px 2px rgba(0,0,0,0.04) !important;
}
.sb-footer {
    margin-top: 24px;
    padding: 12px;
    border-radius: 10px;
    background: #FFFFFF;
    border: 1px solid var(--border-light);
    font-size: 12px;
    color: var(--secondary);
}

/* ===== Main Header & PR Status Bar ===== */
.pr-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding-bottom: 16px;
    margin-bottom: 20px;
    border-bottom: 1px solid var(--border-light);
}
.pr-title {
    font-size: 24px;
    font-weight: 700;
    letter-spacing: -0.025em;
    color: var(--ink);
    margin: 0;
}
.pr-sub {
    font-size: 13.5px;
    color: var(--secondary);
    margin-top: 4px;
}
.status-chip {
    font-size: 12.5px;
    font-weight: 600;
    padding: 5px 12px;
    border-radius: 999px;
    white-space: nowrap;
}
.chip-pending { background: var(--amber-bg); color: var(--amber-ink); border: 1px solid #FDE68A; }
.chip-approved { background: var(--green-bg); color: var(--green-ink); border: 1px solid #BBF7D0; }
.chip-rejected { background: #F3F4F6; color: #4B5563; border: 1px solid #E5E7EB; }
.chip-ready { background: var(--blue-bg); color: var(--blue-ink); border: 1px solid #BFDBFE; }

/* ===== Summary KPI Row ===== */
.kpi-row {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 14px;
    margin-bottom: 22px;
}
.kpi-card {
    background: #F6F8FA;
    border: 1px solid var(--border-light);
    border-radius: 14px;
    padding: 16px 18px;
}
.kpi-label {
    font-size: 12.5px;
    color: var(--secondary);
    margin-bottom: 4px;
}
.kpi-val {
    font-size: 26px;
    font-weight: 700;
    color: var(--ink);
    letter-spacing: -0.02em;
}
.kpi-sub {
    font-size: 12px;
    color: var(--muted);
    margin-top: 4px;
}

/* ===== CodeRabbit-style Finding Cards ===== */
.finding-card {
    background: #FFFFFF;
    border: 1px solid var(--border-light);
    border-radius: 14px;
    padding: 16px 20px;
    margin-bottom: 12px;
    box-shadow: 0 1px 2px rgba(0, 0, 0, 0.02);
}
.finding-top {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    margin-bottom: 8px;
}
.finding-left {
    display: flex;
    align-items: center;
    gap: 8px;
    flex-wrap: wrap;
}
.sev-badge {
    font-size: 11.5px;
    font-weight: 700;
    padding: 2px 8px;
    border-radius: 6px;
}
.sev-P0 { background: var(--red-bg); color: var(--red-ink); }
.sev-P1 { background: var(--amber-bg); color: var(--amber-ink); }
.sev-P2 { background: var(--blue-bg); color: var(--blue-ink); }
.cat-badge {
    font-size: 11.5px;
    font-weight: 500;
    color: var(--secondary);
    background: #F3F4F6;
    padding: 2px 8px;
    border-radius: 6px;
}
.finding-title {
    font-size: 14.8px;
    font-weight: 600;
    color: var(--ink);
}
.file-loc {
    font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
    font-size: 12px;
    color: var(--secondary);
    background: #F6F8FA;
    padding: 3px 8px;
    border-radius: 6px;
}
.finding-desc {
    font-size: 13.8px;
    color: #374151;
    line-height: 1.6;
    margin-bottom: 8px;
}
.finding-fix {
    font-size: 13.2px;
    color: #1D4ED8;
    background: #F8FAFC;
    border-left: 3px solid #0071E3;
    padding: 8px 12px;
    border-radius: 0 8px 8px 0;
}

/* ===== Approval Gate Card (GitHub Merge Box Style) ===== */
.gate-card {
    background: #FFFFFF;
    border: 1px solid #BFDBFE;
    border-radius: 16px;
    padding: 20px 24px;
    margin: 20px 0;
    box-shadow: 0 4px 18px rgba(0, 113, 227, 0.06);
}
.gate-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 10px;
}
.gate-title {
    font-size: 16px;
    font-weight: 700;
    color: var(--ink);
}
.gate-desc {
    font-size: 13.8px;
    color: var(--secondary);
    margin-bottom: 14px;
}

/* ===== Buttons & Inputs ===== */
.stButton > button {
    border-radius: 10px !important;
    font-size: 13.5px !important;
    font-weight: 500 !important;
    padding: 0.52rem 1.15rem !important;
    background: #FFFFFF !important;
    color: var(--ink) !important;
    border: 1px solid var(--border) !important;
}
.stButton > button:hover {
    background: #F6F8FA !important;
    border-color: #9CA3AF !important;
}
button[data-testid="stBaseButton-primary"] {
    background: #0071E3 !important;
    color: #FFFFFF !important;
    border: none !important;
    box-shadow: 0 2px 8px rgba(0, 113, 227, 0.22) !important;
}
button[data-testid="stBaseButton-primary"]:hover {
    background: #0062C4 !important;
    color: #FFFFFF !important;
}
.stTextArea textarea, .stTextInput input {
    border-radius: 10px !important;
    border: 1px solid var(--border) !important;
    background: #FFFFFF !important;
    color: var(--ink) !important;
    font-size: 13.8px !important;
}
</style>
"""

CATEGORY_LABELS = {
    "security": "安全",
    "performance": "性能",
    "logic": "逻辑",
    "static": "静态规则",
}


@st.cache_resource
def get_graph():
    return build_review_graph(checkpointer=create_sqlite_checkpointer())


def load_sample_diff() -> str:
    return (ROOT_DIR / "examples" / "sample_buggy.diff").read_text(encoding="utf-8")


def _init_state() -> None:
    if "reviews" not in st.session_state:
        tid = f"pr-{uuid.uuid4().hex[:6]}"
        st.session_state.reviews = {
            tid: {
                "title": "新代码审查",
                "diff_input": load_sample_diff(),
                "started": False,
                "interrupt": None,
                "state": {},
            }
        }
        st.session_state.active_tid = tid


def _render_sidebar() -> None:
    with st.sidebar:
        st.markdown(
            """
            <div class="sb-brand">
                <div class="sb-logo">
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#FFFFFF" stroke-width="2.2">
                        <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>
                    </svg>
                </div>
                <span class="sb-name">CodeGuard AI</span>
            </div>
            """,
            unsafe_allow_html=True,
        )

        if st.button("＋  新建代码审查", type="primary", use_container_width=True):
            tid = f"pr-{uuid.uuid4().hex[:6]}"
            st.session_state.reviews[tid] = {
                "title": "新代码审查",
                "diff_input": load_sample_diff(),
                "started": False,
                "interrupt": None,
                "state": {},
            }
            st.session_state.active_tid = tid
            st.rerun()

        st.markdown("<div class='sb-label'>审查记录</div>", unsafe_allow_html=True)
        for tid, item in reversed(list(st.session_state.reviews.items())):
            prefix = "● " if tid == st.session_state.active_tid else ""
            if st.button(f"{prefix}{item['title']}", key=f"rev_{tid}", use_container_width=True):
                st.session_state.active_tid = tid
                st.rerun()

        st.markdown(
            """
            <div class="sb-footer">
                <div style="font-weight:600;color:#1F2328;margin-bottom:2px;">自动审查引擎</div>
                <div>安全 · 性能 · 逻辑并行检测<br/>高危补丁需人工审批生效</div>
            </div>
            """,
            unsafe_allow_html=True,
        )


def main() -> None:
    st.markdown(CODEGUARD_CSS, unsafe_allow_html=True)
    _init_state()
    graph = get_graph()
    _render_sidebar()

    tid = st.session_state.active_tid
    review = st.session_state.reviews[tid]
    state_vals = review.get("state", {})
    interrupt_payload = review.get("interrupt")

    # Header Status Chip
    if interrupt_payload:
        chip_html = "<span class='status-chip chip-pending'>⏸ 等待人工审批</span>"
    elif state_vals.get("approval_status") == "approved":
        chip_html = "<span class='status-chip chip-approved'>✓ 已批准并生成补丁</span>"
    elif state_vals.get("approval_status") == "rejected":
        chip_html = "<span class='status-chip chip-rejected'>已拒绝补丁（仅导出报告）</span>"
    else:
        chip_html = "<span class='status-chip chip-ready'>就绪</span>"

    st.markdown(
        f"""
        <div class="pr-header">
            <div>
                <h1 class="pr-title">{html.escape(review['title'])}</h1>
                <div class="pr-sub">提交 Git Diff 自动检测安全漏洞、性能瓶颈与逻辑缺陷，并生成可验证修复补丁</div>
            </div>
            {chip_html}
        </div>
        """,
        unsafe_allow_html=True,
    )

    # ===== Input Stage =====
    if not review["started"]:
        raw_diff = st.text_area(
            "粘贴 Git Diff（默认已预置示例 PR：`app/services/user_service.py`）",
            value=review["diff_input"],
            height=260,
        )
        c_run, c_reset, _ = st.columns([1.4, 1.3, 3])
        with c_run:
            start_btn = st.button("开始智能审查", type="primary", use_container_width=True)
        with c_reset:
            if st.button("恢复示例 Diff", use_container_width=True):
                review["diff_input"] = load_sample_diff()
                st.rerun()

        if start_btn:
            if not raw_diff.strip():
                st.warning("请先粘贴有效的 Git Diff。")
            else:
                review["diff_input"] = raw_diff
                config = {"configurable": {"thread_id": tid}}
                with st.spinner("正在执行静态预检与多维度并行代码审查..."):
                    res = graph.invoke(make_initial_state(raw_diff), config=config)

                snap = graph.get_state(config).values
                parsed = snap.get("parsed_files", [])
                if parsed:
                    review["title"] = f"PR · {Path(parsed[0]['filename']).name}"
                review["started"] = True
                review["state"] = dict(snap)
                review["interrupt"] = res["__interrupt__"][0].value if "__interrupt__" in res else None
                st.rerun()
        return

    # ===== Results Stage =====
    issues = state_vals.get("aggregated_issues", [])
    risk_score = state_vals.get("risk_score", 0)
    p0_cnt = sum(1 for i in issues if i.get("severity") == "P0")
    p1_cnt = sum(1 for i in issues if i.get("severity") == "P1")
    p2_cnt = sum(1 for i in issues if i.get("severity") == "P2")
    fix_verified = state_vals.get("fix_verified", False)

    st.markdown(
        f"""
        <div class="kpi-row">
            <div class="kpi-card">
                <div class="kpi-label">综合风险评分</div>
                <div class="kpi-val">{risk_score} <span style="font-size:14px;color:#8B949E;">/ 100</span></div>
                <div class="kpi-sub">{"高危阻断，建议修复" if risk_score >= 60 else "风险可控"}</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-label">检出问题总数</div>
                <div class="kpi-val">{len(issues)}</div>
                <div class="kpi-sub">P0 严重 {p0_cnt} · P1 重要 {p1_cnt} · P2 建议 {p2_cnt}</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-label">修复补丁校验</div>
                <div class="kpi-val" style="color:{'#15803D' if fix_verified else '#59636E'};">{"已通过" if fix_verified else "未生成"}</div>
                <div class="kpi-sub">AST 语法与安全规则双重核验</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # ===== Human-in-the-Loop Approval Gate =====
    if interrupt_payload:
        st.markdown(
            f"""
            <div class="gate-card">
                <div class="gate-header">
                    <span class="gate-title">建议修复补丁 · 等待您的审批</span>
                    <span class="status-chip chip-pending">Human-in-the-Loop</span>
                </div>
                <div class="gate-desc">{html.escape(interrupt_payload.get('fix_explanation', ''))}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.code(interrupt_payload.get("fix_patch_diff", ""), language="diff")

        feedback = st.text_input(
            "审批意见（打回重写时可填写具体要求）",
            placeholder="例如：请保留原函数签名并补充完整类型注解...",
        )
        b1, b2, b3 = st.columns(3)

        def _resume(action: str) -> None:
            config = {"configurable": {"thread_id": tid}}
            with st.spinner("正在处理审批并恢复工作流..."):
                res = graph.invoke(
                    Command(resume={"action": action, "feedback": feedback}),
                    config=config,
                )
            snap = graph.get_state(config).values
            review["state"] = dict(snap)
            review["interrupt"] = res["__interrupt__"][0].value if "__interrupt__" in res else None
            st.rerun()

        with b1:
            if st.button("✓ 批准并导出补丁", type="primary", use_container_width=True):
                _resume("approve")
        with b2:
            if st.button("↻ 附意见打回重写", use_container_width=True):
                _resume("revise")
        with b3:
            if st.button("✕ 拒绝补丁（仅导报告）", use_container_width=True):
                _resume("reject")

    # ===== Findings List =====
    st.markdown("#### 代码审查发现")
    for issue in issues:
        sev = issue.get("severity", "P2")
        cat = CATEGORY_LABELS.get(issue.get("category", ""), issue.get("category", ""))
        st.markdown(
            f"""
            <div class="finding-card">
                <div class="finding-top">
                    <div class="finding-left">
                        <span class="sev-badge sev-{html.escape(sev)}">{html.escape(sev)}</span>
                        <span class="cat-badge">{html.escape(cat)}</span>
                        <span class="finding-title">{html.escape(issue.get('title', ''))}</span>
                    </div>
                    <span class="file-loc">{html.escape(issue.get('filename', ''))}:L{issue.get('line', 0)}</span>
                </div>
                <div class="finding-desc">{html.escape(issue.get('description', ''))}</div>
                <div class="finding-fix"><b>修复建议：</b>{html.escape(issue.get('suggestion', ''))}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    # ===== Final Approved Patch Export =====
    if not interrupt_payload and state_vals.get("fix_patch_diff"):
        st.markdown("#### 已批准修复补丁（Unified Patch）")
        st.code(state_vals["fix_patch_diff"], language="diff")
        st.download_button(
            label="下载 .patch 补丁文件",
            data=state_vals["fix_patch_diff"],
            file_name="codeguard_fix.patch",
            mime="text/x-diff",
            type="primary",
        )


if __name__ == "__main__":
    main()
