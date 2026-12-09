"""Unit tests for CodeGuard-Agent (Diff parser, Static analyzer, LangGraph flow, HITL, API)."""

from __future__ import annotations

from pathlib import Path

import pytest
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command

from app.api import main as api_main
from app.graph import builder as graph_builder
from app.graph.builder import build_review_graph, make_initial_state
from app.tools.diff_parser import parse_unified_diff
from app.tools.static_analyzer import run_static_analysis, verify_python_fix

SAMPLE_DIFF_PATH = Path(__file__).resolve().parent.parent / "examples" / "sample_buggy.diff"


@pytest.fixture(autouse=True)
def force_mock_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ensure unit tests never require a live API key or spend tokens."""
    monkeypatch.setenv("LLM_API_KEY", "")


def test_parse_unified_diff_and_static_check() -> None:
    raw_diff = SAMPLE_DIFF_PATH.read_text(encoding="utf-8")
    parsed = parse_unified_diff(raw_diff)
    assert len(parsed) == 1
    assert parsed[0]["filename"] == "app/services/user_service.py"
    assert len(parsed[0]["added_lines"]) > 10

    findings = run_static_analysis(parsed)
    titles = [f["title"] for f in findings]
    assert any("硬编码敏感凭证" in t for t in titles)
    assert any("SQL f-string" in t for t in titles)


def test_verify_python_fix_catches_syntax_and_security_errors() -> None:
    ok, err = verify_python_fix("def broken(:\n    pass")
    assert not ok
    assert "语法校验失败" in err

    ok2, err2 = verify_python_fix('PASSWORD = "hardcoded_secret_value"')
    assert not ok2
    assert "硬编码敏感凭证" in err2

    ok3, err3 = verify_python_fix("def add(a: int, b: int) -> int:\n    return a + b\n")
    assert ok3
    assert err3 == ""


def test_hitl_approve_and_reject_and_revise_flows() -> None:
    raw_diff = SAMPLE_DIFF_PATH.read_text(encoding="utf-8")
    graph = build_review_graph(checkpointer=MemorySaver())

    # 1) Approve flow
    cfg_approve = {"configurable": {"thread_id": "test-approve"}}
    res1 = graph.invoke(make_initial_state(raw_diff), config=cfg_approve)
    assert "__interrupt__" in res1
    assert res1["__interrupt__"][0].value["type"] == "human_approval_required"

    res1_final = graph.invoke(Command(resume={"action": "approve", "feedback": "LGTM"}), config=cfg_approve)
    assert res1_final["approval_status"] == "approved"
    assert "CodeGuard-Agent 代码审查报告" in res1_final["final_report"]
    assert "```diff" in res1_final["final_report"]

    # 2) Revise flow -> loops back to generate_fix -> interrupts again -> then approve
    cfg_revise = {"configurable": {"thread_id": "test-revise"}}
    res2 = graph.invoke(make_initial_state(raw_diff), config=cfg_revise)
    assert "__interrupt__" in res2

    res2_again = graph.invoke(
        Command(resume={"action": "revise", "feedback": "请补充类型注解"}),
        config=cfg_revise,
    )
    assert "__interrupt__" in res2_again
    assert "请补充类型注解" in res2_again["__interrupt__"][0].value["fix_explanation"]

    res2_done = graph.invoke(Command(resume={"action": "approve"}), config=cfg_revise)
    assert res2_done["approval_status"] == "approved"

    # 3) Reject flow -> clears patch and still exports report
    cfg_reject = {"configurable": {"thread_id": "test-reject"}}
    graph.invoke(make_initial_state(raw_diff), config=cfg_reject)
    res3_done = graph.invoke(Command(resume={"action": "reject", "feedback": "手动修复"}), config=cfg_reject)
    assert res3_done["approval_status"] == "rejected"
    assert res3_done["fix_patch_diff"] == ""


def test_self_correction_retry_loop(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify verify_fix loops back to generate_fix when first fix has invalid Python syntax."""
    attempts = {"count": 0}
    original_generate = graph_builder.generate_fix_node

    def flaky_generate(state):
        attempts["count"] += 1
        if attempts["count"] == 1:
            return {
                "fix_filename": "app/services/user_service.py",
                "fixed_code": "def invalid_syntax(:\n    pass",
                "fix_explanation": "broken attempt",
                "fix_patch_diff": "",
            }
        return original_generate(state)

    monkeypatch.setattr(graph_builder, "generate_fix_node", flaky_generate)
    graph = build_review_graph(checkpointer=MemorySaver())
    raw_diff = SAMPLE_DIFF_PATH.read_text(encoding="utf-8")
    cfg = {"configurable": {"thread_id": "test-retry"}}

    res = graph.invoke(make_initial_state(raw_diff, max_retries=2), config=cfg)
    assert "__interrupt__" in res
    assert attempts["count"] == 2
    snapshot = graph.get_state(cfg)
    assert snapshot.values["fix_retries"] == 1
    assert snapshot.values["fix_verified"] is True


def test_fastapi_endpoints(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(api_main, "_graph", build_review_graph(checkpointer=MemorySaver()))

    health_body = api_main.health()
    assert health_body["status"] == "ok"

    mermaid_body = api_main.get_mermaid()
    assert "human_approval" in mermaid_body["mermaid"]

    raw_diff = SAMPLE_DIFF_PATH.read_text(encoding="utf-8")
    sse_payload = "".join(api_main.generate_review_sse_events(raw_diff, "api-test-1"))
    assert "event: started" in sse_payload
    assert "event: interrupt" in sse_payload

    resume_body = api_main.resume_review(
        "api-test-1",
        api_main.ResumeRequest(action="approve", feedback="approved from api test"),
    )
    assert resume_body["interrupted"] is False
    assert resume_body["state"]["approval_status"] == "approved"

    persisted = api_main.get_review_state("api-test-1")
    assert persisted["state"]["approval_status"] == "approved"
