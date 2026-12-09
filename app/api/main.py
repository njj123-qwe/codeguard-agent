"""FastAPI backend with SSE streaming and Human-in-the-Loop resume endpoints."""

from __future__ import annotations

import json
import uuid
from typing import Any, Iterator, Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from langgraph.types import Command
from pydantic import BaseModel, Field

from app.config import get_settings
from app.graph.builder import (
    build_review_graph,
    create_sqlite_checkpointer,
    make_initial_state,
)

app = FastAPI(
    title="CodeGuard-Agent API",
    description="基于 LangGraph 的自动化代码审查与人工审批修复助手",
    version="1.0.0",
)

_checkpointer = create_sqlite_checkpointer()
_graph = build_review_graph(checkpointer=_checkpointer)


class ReviewRequest(BaseModel):
    raw_diff: str = Field(..., min_length=1, description="标准 Git Unified Diff 文本")
    thread_id: str | None = Field(default=None, description="可选会话 ID，不传则自动生成")
    max_retries: int = Field(default=2, ge=0, le=5, description="修复自检最大重试次数")


class ResumeRequest(BaseModel):
    action: Literal["approve", "revise", "reject"] = Field(description="人工审批动作")
    feedback: str = Field(default="", description="可选修改意见或审批备注")


def _sse_event(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _serialize_state_snapshot(thread_id: str) -> dict[str, Any]:
    config = {"configurable": {"thread_id": thread_id}}
    snapshot = _graph.get_state(config)
    values = dict(snapshot.values) if snapshot.values else {}
    interrupts = []
    for task in getattr(snapshot, "tasks", []) or []:
        for intr in getattr(task, "interrupts", []) or []:
            interrupts.append(intr.value)

    return {
        "thread_id": thread_id,
        "next_nodes": list(snapshot.next) if snapshot.next else [],
        "interrupted": len(interrupts) > 0,
        "interrupt_payload": interrupts[0] if interrupts else None,
        "state": {
            "risk_score": values.get("risk_score", 0),
            "has_critical_issues": values.get("has_critical_issues", False),
            "aggregated_issues": values.get("aggregated_issues", []),
            "fix_filename": values.get("fix_filename", ""),
            "fix_explanation": values.get("fix_explanation", ""),
            "fix_patch_diff": values.get("fix_patch_diff", ""),
            "fix_verified": values.get("fix_verified", False),
            "fix_retries": values.get("fix_retries", 0),
            "approval_status": values.get("approval_status", "pending"),
            "final_report": values.get("final_report", ""),
        },
    }


@app.get("/health")
def health() -> dict[str, Any]:
    settings = get_settings()
    return {
        "status": "ok",
        "mode": "live_llm" if settings.has_live_llm else "mock",
        "model": settings.llm_model if settings.has_live_llm else "mock-deterministic",
    }


@app.get("/graph/mermaid")
def get_mermaid() -> dict[str, str]:
    return {"mermaid": _graph.get_graph().draw_mermaid()}


def generate_review_sse_events(
    raw_diff: str,
    thread_id: str,
    max_retries: int = 2,
) -> Iterator[str]:
    """Yield Server-Sent Events (SSE) for each LangGraph node update and interrupt."""
    config = {"configurable": {"thread_id": thread_id}}
    yield _sse_event("started", {"thread_id": thread_id})
    for chunk in _graph.stream(
        make_initial_state(raw_diff, max_retries=max_retries),
        config=config,
        stream_mode="updates",
    ):
        for node_name, update in chunk.items():
            if node_name == "__interrupt__":
                payload = update[0].value if isinstance(update, tuple) and update else {}
                yield _sse_event("interrupt", {"thread_id": thread_id, "payload": payload})
            else:
                yield _sse_event(
                    "node_update",
                    {
                        "thread_id": thread_id,
                        "node": node_name,
                        "keys": list(update.keys()) if isinstance(update, dict) else [],
                    },
                )
    final_snapshot = _serialize_state_snapshot(thread_id)
    yield _sse_event("done", final_snapshot)


@app.post("/reviews/stream")
def stream_review(req: ReviewRequest) -> StreamingResponse:
    """Start a code review run and stream node progress via Server-Sent Events (SSE)."""
    thread_id = req.thread_id or f"pr-{uuid.uuid4().hex[:8]}"
    return StreamingResponse(
        generate_review_sse_events(req.raw_diff, thread_id, req.max_retries),
        media_type="text/event-stream",
    )


@app.post("/reviews/{thread_id}/resume")
def resume_review(thread_id: str, req: ResumeRequest) -> dict[str, Any]:
    """Resume an interrupted review thread with a human approval decision."""
    config = {"configurable": {"thread_id": thread_id}}
    snapshot = _graph.get_state(config)
    if not snapshot.values:
        raise HTTPException(status_code=404, detail=f"Thread '{thread_id}' not found.")

    _graph.invoke(
        Command(resume={"action": req.action, "feedback": req.feedback}),
        config=config,
    )
    return _serialize_state_snapshot(thread_id)


@app.get("/reviews/{thread_id}")
def get_review_state(thread_id: str) -> dict[str, Any]:
    """Retrieve persisted review state for a given thread_id."""
    snapshot = _serialize_state_snapshot(thread_id)
    if not snapshot["state"]["final_report"] and not snapshot["interrupted"] and not snapshot["state"]["aggregated_issues"]:
        raise HTTPException(status_code=404, detail=f"Thread '{thread_id}' not found.")
    return snapshot
