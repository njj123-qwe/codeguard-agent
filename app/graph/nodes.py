"""LangGraph Nodes (Phase 2: Parallel specialized reviewers + Structured Output)."""

from __future__ import annotations

from langchain_core.messages import HumanMessage, SystemMessage

from app.config import get_llm
from app.graph.state import ReviewState
from app.schemas import CodeIssue, ReviewerOutput
from app.tools.diff_parser import parse_unified_diff

SEVERITY_ORDER = {"P0": 0, "P1": 1, "P2": 2}
SEVERITY_WEIGHT = {"P0": 40, "P1": 20, "P2": 5}


def parse_diff_node(state: ReviewState) -> dict:
    """Parse raw Git Diff into structured per-file metadata."""
    parsed_files = parse_unified_diff(state["raw_diff"])
    return {"parsed_files": parsed_files}


def _run_specialist_reviewer(
    state: ReviewState,
    *,
    role_name: str,
    focus_prompt: str,
    mock_issues: list[CodeIssue],
) -> dict:
    """Helper to execute a specialized reviewer with Pydantic Structured Output."""
    files = state.get("parsed_files", [])
    if not files:
        return {"raw_issues": []}

    llm = get_llm()
    if llm is None:
        return {"raw_issues": [issue.model_dump() for issue in mock_issues]}

    structured_llm = llm.with_structured_output(ReviewerOutput)
    response: ReviewerOutput = structured_llm.invoke([
        SystemMessage(
            content=(
                f"你是资深 {role_name}。请严格审查用户的 Git Diff，"
                f"只关注你的专业领域：{focus_prompt}。请使用中文填写所有字段。"
            )
        ),
        HumanMessage(content=f"请审查以下 Git Diff：\n\n{state['raw_diff']}"),
    ])
    return {"raw_issues": [issue.model_dump() for issue in response.issues]}


def security_reviewer_node(state: ReviewState) -> dict:
    """Parallel Branch 1: Security vulnerability & secret leak reviewer."""
    first_file = state["parsed_files"][0]["filename"] if state.get("parsed_files") else "unknown"
    mock_issues = [
        CodeIssue(
            severity="P0",
            category="security",
            filename=first_file,
            line=4,
            title="硬编码数据库密码",
            description="源码中直接硬编码了生产环境密码 `DB_PASSWORD`，存在凭证泄露风险。",
            suggestion="使用环境变量 `os.getenv('DB_PASSWORD')` 或密钥管理服务读取。",
        ),
        CodeIssue(
            severity="P0",
            category="security",
            filename=first_file,
            line=8,
            title="SQL 注入漏洞",
            description="`get_user_by_name` 直接使用 f-string 拼接 `username` 构造 SQL，攻击者可注入恶意语句。",
            suggestion="改用参数化查询：`conn.execute('SELECT id, username, email FROM users WHERE username = ?', (username,))`。",
        ),
    ]
    return _run_specialist_reviewer(
        state,
        role_name="安全审查专家",
        focus_prompt="SQL 注入、命令注入、XSS、硬编码密钥/密码、不安全反序列化等安全隐患",
        mock_issues=mock_issues,
    )


def performance_reviewer_node(state: ReviewState) -> dict:
    """Parallel Branch 2: Algorithmic complexity & resource efficiency reviewer."""
    first_file = state["parsed_files"][0]["filename"] if state.get("parsed_files") else "unknown"
    mock_issues = [
        CodeIssue(
            severity="P1",
            category="performance",
            filename=first_file,
            line=13,
            title="双重循环导致 O(n^2) 时间复杂度",
            description="`find_duplicate_emails` 使用嵌套循环和 `in duplicates` 列表查找，数据量大时性能急剧下降。",
            suggestion="使用 `set` 记录已见邮箱，将时间复杂度优化至 O(n)。",
        ),
    ]
    return _run_specialist_reviewer(
        state,
        role_name="性能优化专家",
        focus_prompt="高时间/空间复杂度算法、N+1 数据库查询、未释放资源、重复计算等性能瓶颈",
        mock_issues=mock_issues,
    )


def logic_reviewer_node(state: ReviewState) -> dict:
    """Parallel Branch 3: Business logic, edge cases & maintainability reviewer."""
    first_file = state["parsed_files"][0]["filename"] if state.get("parsed_files") else "unknown"
    mock_issues = [
        CodeIssue(
            severity="P1",
            category="logic",
            filename=first_file,
            line=24,
            title="空列表导致 ZeroDivisionError",
            description="`calculate_average_age` 在 `users` 为空列表时直接除以 `len(users)` 会抛出除零异常。",
            suggestion="在计算前增加 `if not users: return 0.0` 防御性判断。",
        ),
        CodeIssue(
            severity="P2",
            category="logic",
            filename=first_file,
            line=2,
            title="未使用的导入模块 hashlib",
            description="新增了 `import hashlib` 但代码中未使用，影响代码整洁度。",
            suggestion="移除未使用的 `import hashlib`。",
        ),
    ]
    return _run_specialist_reviewer(
        state,
        role_name="代码逻辑与质量审查专家",
        focus_prompt="边界条件缺失、空指针/除零异常、错误处理不当、死代码与可维护性问题",
        mock_issues=mock_issues,
    )


def aggregate_report_node(state: ReviewState) -> dict:
    """Fan-in Node: Deduplicate, sort issues by severity, and compute risk score."""
    seen: set[tuple[str, int, str]] = set()
    unique_issues: list[dict] = []

    for issue in state.get("raw_issues", []):
        key = (issue.get("filename", ""), int(issue.get("line", 0)), issue.get("title", ""))
        if key not in seen:
            seen.add(key)
            unique_issues.append(issue)

    unique_issues.sort(key=lambda x: (SEVERITY_ORDER.get(x.get("severity", "P2"), 9), x.get("line", 0)))

    risk_score = min(100, sum(SEVERITY_WEIGHT.get(i.get("severity", "P2"), 0) for i in unique_issues))
    has_critical = any(i.get("severity") in {"P0", "P1"} for i in unique_issues)

    return {
        "aggregated_issues": unique_issues,
        "risk_score": risk_score,
        "has_critical_issues": has_critical,
    }


def export_report_node(state: ReviewState) -> dict:
    """Format the final structured Markdown code review report."""
    files = state.get("parsed_files", [])
    issues = state.get("aggregated_issues", [])
    risk_score = state.get("risk_score", 0)

    file_list = "\n".join(f"- `{f['filename']}` (+{len(f['added_lines'])} 行)" for f in files)
    issue_lines: list[str] = []
    for idx, issue in enumerate(issues, start=1):
        issue_lines.append(
            f"{idx}. **[{issue['severity']} | {issue['category']}] {issue['title']}** "
            f"(`{issue['filename']}:L{issue['line']}`)\n"
            f"   - 风险说明：{issue['description']}\n"
            f"   - 修复建议：{issue['suggestion']}"
        )

    report = (
        "# CodeGuard-Agent 代码审查报告\n\n"
        f"- **综合风险评分**：`{risk_score}/100`\n"
        f"- **发现问题总数**：`{len(issues)}`（存在 P0/P1 高危问题：`{'是' if state.get('has_critical_issues') else '否'}`）\n\n"
        f"## 变更文件\n{file_list or '- 无'}\n\n"
        f"## 问题清单（按严重度排序）\n"
        + ("\n".join(issue_lines) if issue_lines else "未发现明显问题。")
        + "\n"
    )
    return {"final_report": report}
