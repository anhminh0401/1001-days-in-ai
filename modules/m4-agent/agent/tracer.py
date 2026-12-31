"""Structured JSONL Observability Tracer & Failure Taxonomy (A08)."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from agent.guardrails import redact_object

FAILURE_TAXONOMY = (
    "loop_no_progress",
    "hallucinated_tool_or_arg",
    "wrong_tool_selection",
    "fabricated_fact",
    "premature_completion",
    "permission_denial",
    "budget_exhaustion",
    "injection_attempt",
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


class JsonlTracer:
    """Appends secret-redacted spans for every model call, tool call, hook, and stop event."""

    def __init__(
        self,
        trace_file: Path,
        *,
        run_id: str,
        prompt_version: str = "m4-v1.0",
        model_id: str = "gemini-3.5-flash-lite",
        trace_id: str | None = None,
    ) -> None:
        self.trace_file = trace_file
        self.trace_file.parent.mkdir(parents=True, exist_ok=True)
        self.run_id = run_id
        self.trace_id = trace_id or f"tr-{uuid.uuid4().hex[:12]}"
        self.prompt_version = prompt_version
        self.model_id = model_id
        self.events: list[dict[str, Any]] = []

    def record(
        self,
        *,
        event_type: str,
        turn: int,
        tool_name: str | None = None,
        args: dict[str, Any] | None = None,
        result_size_bytes: int | None = None,
        latency_ms: float | None = None,
        input_tokens: int = 0,
        output_tokens: int = 0,
        total_tokens: int = 0,
        stop_reason: str | None = None,
        error_type: str | None = None,
        failure_class: str | None = None,
        details: dict[str, Any] | None = None,
        extra_secrets: list[str] | None = None,
    ) -> dict[str, Any]:
        span = {
            "trace_id": self.trace_id,
            "span_id": f"sp-{uuid.uuid4().hex[:8]}",
            "run_id": self.run_id,
            "timestamp": _utc_now(),
            "turn": turn,
            "event_type": event_type,
            "prompt_version": self.prompt_version,
            "model_id": self.model_id,
            "tool_name": tool_name,
            "args": args,
            "result_size_bytes": result_size_bytes,
            "latency_ms": round(latency_ms, 2) if latency_ms is not None else None,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "total_tokens": total_tokens,
            "stop_reason": stop_reason,
            "error_type": error_type,
            "failure_class": failure_class,
            "details": details,
        }
        # Single choke point: redact all secrets before persisting to JSONL
        clean_span = redact_object(span, extra_secrets=extra_secrets)
        self.events.append(clean_span)
        with self.trace_file.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(clean_span, ensure_ascii=False) + "\n")
        return clean_span


def classify_run_failures(
    stop_reason: str | None, events: list[dict[str, Any]]
) -> list[str]:
    """Derive standardized Failure Taxonomy tags from a run's trace spans."""
    tags: list[str] = []
    if stop_reason in ("max_turns_reached", "token_budget_exceeded", "timeout"):
        tags.append("budget_exhaustion")
    if stop_reason in ("no_progress_detected", "oscillation_detected"):
        tags.append("loop_no_progress")

    for ev in events:
        fc = ev.get("failure_class")
        if fc and fc in FAILURE_TAXONOMY and fc not in tags:
            tags.append(fc)
        err = str(ev.get("error_type") or "")
        if err in ("UNKNOWN_TOOL", "VALIDATION_ERROR") and "hallucinated_tool_or_arg" not in tags:
            tags.append("hallucinated_tool_or_arg")
        if err in ("PERMISSION_DENIED", "HUMAN_APPROVAL_REQUIRED") and "permission_denial" not in tags:
            tags.append("permission_denial")
        if err == "COMPLETION_GATE_FAILED" and "premature_completion" not in tags:
            tags.append("premature_completion")
    return tags
