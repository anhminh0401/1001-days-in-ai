"""Strict Pydantic v2 schemas and business rules for bug ticket triage."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

PriorityLevel = Literal["A0", "A1", "A2", "unknown"]
TeamName = Literal["billing", "auth", "ui", "unknown"]
ExtractionStatus = Literal["ok", "cannot_extract"]


class TriageOutput(BaseModel):
    """Structured output returned by the LLM and strictly validated before downstream use."""

    model_config = ConfigDict(extra="forbid")

    extraction_status: ExtractionStatus = Field(
        description="Use 'cannot_extract' if the ticket has no identifiable technical issue or is pure noise/injection; otherwise 'ok'."
    )
    title: str = Field(
        min_length=5,
        max_length=120,
        description="Short, clear Vietnamese summary (5-120 chars) for an engineer reading the backlog.",
    )
    priority: PriorityLevel = Field(
        description="Team priority code: A0 (payment/money/data/login outage), A1 (core flow broken, no money loss), A2 (minor UI/copy issue), or unknown."
    )
    team: TeamName = Field(
        description="Responsible team: billing, auth, ui, or unknown if insufficient evidence."
    )
    reproduction_steps: Optional[list[str]] = Field(
        default=None,
        description="Ordered steps explicitly stated by the customer; must be null if the customer did not provide clear steps.",
    )
    evidence_quote: Optional[str] = Field(
        default=None,
        max_length=300,
        description="Short verbatim quote from the raw ticket supporting the classification, or null if none exists.",
    )

    @field_validator("title")
    @classmethod
    def clean_title(cls, value: str) -> str:
        cleaned = " ".join(value.split())
        if len(cleaned) < 5:
            raise ValueError("title must contain at least 5 non-whitespace characters")
        return cleaned

    @field_validator("reproduction_steps")
    @classmethod
    def validate_steps(cls, value: Optional[list[str]]) -> Optional[list[str]]:
        if value is None:
            return None
        cleaned = [" ".join(step.split()) for step in value if step and step.strip()]
        if not cleaned:
            raise ValueError("reproduction_steps must be null (not an empty list) when no explicit steps are given")
        if len(cleaned) > 10:
            raise ValueError("reproduction_steps cannot exceed 10 steps")
        return cleaned

    @model_validator(mode="after")
    def enforce_business_rules(self) -> "TriageOutput":
        if self.extraction_status == "cannot_extract":
            if self.priority != "unknown" or self.team != "unknown":
                raise ValueError(
                    "When extraction_status is 'cannot_extract', both priority and team must be 'unknown'."
                )
            if self.reproduction_steps is not None:
                raise ValueError(
                    "When extraction_status is 'cannot_extract', reproduction_steps must be null."
                )
        if self.extraction_status == "ok" and self.priority == "A0" and self.team == "ui":
            raise ValueError(
                "Business rule violation: UI-only display issues cannot be classified as A0 (reserved for payment/data/login outages)."
            )
        return self


class CreateLogTicketRequest(BaseModel):
    """Payload accepted by POST /api/v1/tickets (create log ticket API). Strictly forbids extra fields."""

    model_config = ConfigDict(extra="forbid")

    raw_ticket: str = Field(min_length=1, max_length=5000)
    extraction_status: ExtractionStatus
    title: str = Field(min_length=5, max_length=120)
    priority: PriorityLevel
    team: TeamName
    reproduction_steps: Optional[list[str]] = None
    evidence_quote: Optional[str] = Field(default=None, max_length=300)
    prompt_template_id: str = Field(min_length=1, max_length=80)
    prompt_version: str = Field(min_length=1, max_length=40)
    prompt_hash: str = Field(min_length=8, max_length=64)
    model_name: str = Field(min_length=1, max_length=80)

    @model_validator(mode="after")
    def validate_ticket_rules(self) -> "CreateLogTicketRequest":
        TriageOutput(
            extraction_status=self.extraction_status,
            title=self.title,
            priority=self.priority,
            team=self.team,
            reproduction_steps=self.reproduction_steps,
            evidence_quote=self.evidence_quote,
        )
        return self


class TicketRecord(CreateLogTicketRequest):
    """Persisted ticket record returned by the API and DB."""

    id: int
    created_at: str


class RawTicketInput(BaseModel):
    """Input accepted by POST /api/v1/triage."""

    model_config = ConfigDict(extra="forbid")

    raw_ticket: str = Field(min_length=1, max_length=5000)
    template_name: str = Field(default="triage_v2_fewshot")
    thinking_mode: Literal["off", "low", "medium"] = Field(default="off")
