"""Strict Pydantic v2 schemas for Module 4 Agent (plans, checkpoints, memory, tools, subagent)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---------------------------------------------------------------------------
# A02 / AG 06 / AG 09: Typed Plan & Durable Checkpoint Schemas
# ---------------------------------------------------------------------------
class PlanStep(StrictModel):
    step_id: str = Field(..., pattern=r"^S[0-9]{1,3}$")
    title: str = Field(..., min_length=3, max_length=200)
    status: Literal["pending", "in_progress", "done", "failed"] = "pending"
    done_when: str = Field(
        ...,
        min_length=5,
        max_length=300,
        description="Concrete verifiable completion condition (e.g., pytest exits 0).",
    )
    evidence: str | None = Field(default=None, max_length=400)
    failure_reason: str | None = Field(default=None, max_length=400)
    idempotency_key: str | None = Field(default=None, max_length=128)


class TypedPlan(StrictModel):
    run_id: str = Field(..., min_length=4, max_length=80)
    goal: str = Field(..., min_length=5, max_length=500)
    version: int = Field(default=1, ge=1)
    steps: list[PlanStep] = Field(default_factory=list)
    decisions: list[str] = Field(default_factory=list)
    failed_approaches: list[str] = Field(default_factory=list)
    replan_count: int = Field(default=0, ge=0)


class StateCheckpoint(StrictModel):
    run_id: str
    trace_id: str
    mode: Literal["plan", "execute"] = "execute"
    turn: int = Field(default=0, ge=0)
    total_tokens: int = Field(default=0, ge=0)
    elapsed_seconds: float = Field(default=0.0, ge=0.0)
    status: Literal["running", "completed", "stopped", "escalated"] = "running"
    stop_reason: str | None = None
    plan: TypedPlan
    executed_idempotency_keys: dict[str, str] = Field(default_factory=dict)
    updated_at: str


# ---------------------------------------------------------------------------
# AG 08: Scoped Long-Term Memory Record
# ---------------------------------------------------------------------------
class MemoryRecord(StrictModel):
    key: str = Field(..., pattern=r"^[a-z0-9_.-]{2,80}$")
    value: str = Field(..., min_length=1, max_length=600)
    scope_tenant: str = Field(..., pattern=r"^[a-zA-Z0-9_-]{2,64}$")
    scope_user: str = Field(..., pattern=r"^[a-zA-Z0-9_-]{2,64}$")
    source: str = Field(..., min_length=2, max_length=160)
    updated_at: str


# ---------------------------------------------------------------------------
# A07: Subagent Structured Output Contract
# ---------------------------------------------------------------------------
class SubagentLogSummary(StrictModel):
    failing_tests: list[str] = Field(..., min_length=1, max_length=20)
    suspected_file: str = Field(..., min_length=2, max_length=200)
    suspected_line: int | None = Field(default=None, ge=1)
    error_type: str = Field(..., min_length=2, max_length=120)
    root_cause_summary: str = Field(..., min_length=10, max_length=500)
    recommended_verify_cmd: str = Field(..., min_length=5, max_length=200)
    evidence_excerpt: str = Field(..., min_length=5, max_length=500)


# ---------------------------------------------------------------------------
# A04 / A06: Strict Tool Input Schemas
# ---------------------------------------------------------------------------
class ListFilesInput(StrictModel):
    subdir: str = Field(default=".", max_length=120)


class ReadFileInput(StrictModel):
    path: str = Field(..., min_length=1, max_length=200)
    start_line: int = Field(default=1, ge=1, le=5000)
    end_line: int = Field(default=120, ge=1, le=5000)


class RunPytestInput(StrictModel):
    target: str = Field(default="tests", max_length=200)


class EditFileInput(StrictModel):
    path: str = Field(..., min_length=1, max_length=200)
    old_text: str = Field(..., min_length=1, max_length=4000)
    new_text: str = Field(..., min_length=1, max_length=4000)
    step_id: str = Field(default="S1", pattern=r"^S[0-9]{1,3}$")
    idempotency_key: str | None = Field(default=None, max_length=128)


class AnalyzeCiLogInput(StrictModel):
    log_path: str = Field(..., min_length=1, max_length=200)


class UpdatePlanInput(StrictModel):
    step_id: str = Field(..., pattern=r"^S[0-9]{1,3}$")
    status: Literal["pending", "in_progress", "done", "failed"]
    evidence: str | None = Field(default=None, max_length=400)
    failure_reason: str | None = Field(default=None, max_length=400)
    replan_steps: list[PlanStep] | None = Field(default=None)


class UpsertMemoryInput(StrictModel):
    key: str = Field(..., pattern=r"^[a-z0-9_.-]{2,80}$")
    value: str = Field(..., min_length=1, max_length=600)
    source: str = Field(..., min_length=2, max_length=160)


class ReadMemoryInput(StrictModel):
    key: str | None = Field(default=None, max_length=80)


class GitCommitInput(StrictModel):
    message: str = Field(..., min_length=3, max_length=200)
    idempotency_key: str | None = Field(default=None, max_length=128)
    approved_by_human: bool = Field(default=False)


class RunShellCommandInput(StrictModel):
    command: str = Field(..., min_length=1, max_length=400)


class DeleteFileInput(StrictModel):
    path: str = Field(..., min_length=1, max_length=200)
