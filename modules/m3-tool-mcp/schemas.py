"""Strict Pydantic v2 tool input schemas & actionable error formatting (T01).

Design goals:
  - extra="forbid" so hallucinated/unknown arguments are rejected before touching SQLite.
  - Explicit enums, regexes, string lengths, and pagination bounds.
  - Mandatory idempotency_key on mutating write operations.
  - Actionable, non-leaking error payloads (never raw stack traces).
"""

from __future__ import annotations

import json
import re
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from security import redact_secrets

IssuePriority = Literal["P0", "P1", "P2", "P3"]
IssueStatus = Literal["open", "in_progress", "closed"]
TeamName = Literal["backend", "frontend", "payments", "infra", "security"]

ISSUE_ID_RE = re.compile(r"^ISS-\d{3,}$")
IDEMPOTENCY_KEY_RE = re.compile(r"^[A-Za-z0-9_:-]{8,64}$")


class SearchIssuesInput(BaseModel):
    """Input contract for paginated issue search."""

    model_config = ConfigDict(extra="forbid")

    query: Optional[str] = Field(
        default=None,
        min_length=1,
        max_length=120,
        description="Optional substring matched against issue title or description.",
    )
    priority: Optional[IssuePriority] = Field(
        default=None,
        description="Optional severity filter. Allowed values: P0, P1, P2, P3.",
    )
    status: Optional[IssueStatus] = Field(
        default=None,
        description="Optional lifecycle status filter. Allowed values: open, in_progress, closed.",
    )
    team: Optional[TeamName] = Field(
        default=None,
        description="Optional owning team filter. Allowed values: backend, frontend, payments, infra, security.",
    )
    limit: int = Field(
        default=5,
        ge=1,
        le=20,
        description="Maximum rows returned per page (1-20) to protect context window.",
    )
    offset: int = Field(
        default=0,
        ge=0,
        le=1000,
        description="Pagination offset (>= 0).",
    )


class GetIssueInput(BaseModel):
    """Input contract for reading a single issue by readable ID."""

    model_config = ConfigDict(extra="forbid")

    issue_id: str = Field(
        ...,
        min_length=7,
        max_length=16,
        description="Readable issue identifier matching pattern ISS-NNN (e.g. ISS-001).",
    )

    @field_validator("issue_id")
    @classmethod
    def validate_issue_id(cls, value: str) -> str:
        if not ISSUE_ID_RE.match(value):
            raise ValueError(
                f"Invalid issue_id '{value}'. Must match 'ISS-NNN' uppercase format (example: 'ISS-001')."
            )
        return value


class UpdateIssueStatusInput(BaseModel):
    """Input contract for mutating an issue's lifecycle status."""

    model_config = ConfigDict(extra="forbid")

    issue_id: str = Field(
        ...,
        min_length=7,
        max_length=16,
        description="Readable issue identifier matching pattern ISS-NNN (e.g. ISS-001).",
    )
    new_status: IssueStatus = Field(
        ...,
        description="Target status. Allowed values: open, in_progress, closed.",
    )
    idempotency_key: str = Field(
        ...,
        min_length=8,
        max_length=64,
        description="Unique key per write intent (8-64 chars, [A-Za-z0-9_:-]) preventing duplicate writes on retry.",
    )
    confirmed: bool = Field(
        default=False,
        description="Explicit host/human approval flag required by the 'ask' permission policy.",
    )

    @field_validator("issue_id")
    @classmethod
    def validate_issue_id(cls, value: str) -> str:
        if not ISSUE_ID_RE.match(value):
            raise ValueError(
                f"Invalid issue_id '{value}'. Must match 'ISS-NNN' uppercase format (example: 'ISS-001')."
            )
        return value

    @field_validator("idempotency_key")
    @classmethod
    def validate_idempotency_key(cls, value: str) -> str:
        if not IDEMPOTENCY_KEY_RE.match(value):
            raise ValueError(
                "Invalid idempotency_key. Use 8-64 characters matching [A-Za-z0-9_:-] (example: 'upd-ISS-001-closed-01')."
            )
        return value


class DeleteIssueInput(BaseModel):
    """Input contract for destructive issue deletion (hard-denied by policy in T03)."""

    model_config = ConfigDict(extra="forbid")

    issue_id: str = Field(
        ...,
        min_length=7,
        max_length=16,
        description="Readable issue identifier matching pattern ISS-NNN (e.g. ISS-001).",
    )

    @field_validator("issue_id")
    @classmethod
    def validate_issue_id(cls, value: str) -> str:
        if not ISSUE_ID_RE.match(value):
            raise ValueError(
                f"Invalid issue_id '{value}'. Must match 'ISS-NNN' uppercase format (example: 'ISS-001')."
            )
        return value


def format_validation_error(tool_name: str, exc: ValidationError) -> str:
    """Convert Pydantic ValidationError into concise, actionable, secret-redacted JSON error text."""
    hints: list[str] = []
    for err in exc.errors():
        loc = ".".join(str(part) for part in err.get("loc", [])) or "input"
        err_type = err.get("type", "")
        msg = err.get("msg", "Invalid value")
        raw_val = err.get("input")

        if err_type == "literal_error":
            expected = err.get("ctx", {}).get("expected", "")
            hints.append(f"Field '{loc}' got invalid value {raw_val!r}. Allowed values: {expected}.")
        elif err_type == "extra_forbidden":
            hints.append(f"Unknown field '{loc}' is not allowed for '{tool_name}'. Remove it.")
        elif err_type == "missing":
            hints.append(f"Missing required field '{loc}'.")
        else:
            clean_msg = msg.replace("Value error, ", "")
            hints.append(f"Field '{loc}': {clean_msg}")

    payload = {
        "is_error": True,
        "error_code": "VALIDATION_ERROR",
        "tool": tool_name,
        "message": " ".join(hints),
        "next_action": f"Fix the invalid argument(s) above and call '{tool_name}' again.",
    }
    return redact_secrets(json.dumps(payload, ensure_ascii=False))


def format_tool_error(
    *,
    tool_name: str,
    error_code: str,
    message: str,
    next_action: str,
    extra: dict[str, Any] | None = None,
) -> str:
    """Standardized actionable error payload for MCP CallToolResult(isError=True)."""
    payload: dict[str, Any] = {
        "is_error": True,
        "error_code": error_code,
        "tool": tool_name,
        "message": message,
        "next_action": next_action,
    }
    if extra:
        payload.update(extra)
    return redact_secrets(json.dumps(payload, ensure_ascii=False))
