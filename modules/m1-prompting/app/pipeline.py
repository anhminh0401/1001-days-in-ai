"""6-step end-to-end bug ticket triage pipeline."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import httpx

from app.db import DEFAULT_DB_PATH, get_ticket_by_id, insert_ticket
from app.llm_client import LLMCallResult, ThinkingMode, run_triage_with_retries
from app.prompt_loader import RenderedPrompt, load_and_render_prompt
from app.schemas import CreateLogTicketRequest, TicketRecord


@dataclass
class PipelineResult:
    rendered_prompt: RenderedPrompt
    llm_result: LLMCallResult
    persisted_record: TicketRecord
    api_status_code: int
    verified_in_db: bool


def process_ticket(
    raw_ticket: str,
    template_name: str = "triage_v2_fewshot",
    model_name: str | None = None,
    thinking_mode: ThinkingMode = "off",
    db_path: Path = DEFAULT_DB_PATH,
    api_base_url: str | None = None,
    raw_caller: Callable[[str, str, str, ThinkingMode], str] | None = None,
    persist: bool = True,
) -> PipelineResult:
    rendered = load_and_render_prompt(template_name=template_name, raw_ticket=raw_ticket)
    llm_result = run_triage_with_retries(
        rendered=rendered,
        model_name=model_name,
        thinking_mode=thinking_mode,
        raw_caller=raw_caller,
    )

    payload = CreateLogTicketRequest(
        raw_ticket=raw_ticket,
        extraction_status=llm_result.output.extraction_status,
        title=llm_result.output.title,
        priority=llm_result.output.priority,
        team=llm_result.output.team,
        reproduction_steps=llm_result.output.reproduction_steps,
        evidence_quote=llm_result.output.evidence_quote,
        prompt_template_id=rendered.template_id,
        prompt_version=rendered.version,
        prompt_hash=rendered.sha256_hash,
        model_name=llm_result.model_name,
    )

    if not persist:
        dummy = TicketRecord(id=0, created_at="not-persisted", **payload.model_dump())
        return PipelineResult(
            rendered_prompt=rendered,
            llm_result=llm_result,
            persisted_record=dummy,
            api_status_code=200,
            verified_in_db=False,
        )

    if api_base_url:
        resp = httpx.post(
            f"{api_base_url.rstrip('/')}/api/v1/tickets",
            json=payload.model_dump(),
            timeout=15.0,
        )
        resp.raise_for_status()
        record = TicketRecord(**resp.json())
        status_code = resp.status_code
        verify_resp = httpx.get(f"{api_base_url.rstrip('/')}/api/v1/tickets/{record.id}", timeout=10.0)
        verified = verify_resp.status_code == 200 and verify_resp.json().get("id") == record.id
    else:
        record = insert_ticket(payload, db_path=db_path)
        status_code = 201
        fetched = get_ticket_by_id(record.id, db_path=db_path)
        verified = fetched is not None and fetched.id == record.id

    return PipelineResult(
        rendered_prompt=rendered,
        llm_result=llm_result,
        persisted_record=record,
        api_status_code=status_code,
        verified_in_db=verified,
    )
