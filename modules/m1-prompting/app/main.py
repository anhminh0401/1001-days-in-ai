"""Real FastAPI mini app exposing create-log-ticket API (HTTP 422 validation) and triage endpoint."""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query

from app.db import DEFAULT_DB_PATH, get_ticket_by_id, init_db, insert_ticket, list_tickets
from app.llm_client import ValidationRetryExhaustedError
from app.pipeline import process_ticket
from app.schemas import CreateLogTicketRequest, RawTicketInput, TicketRecord


def create_app(db_path: Path | None = None) -> FastAPI:
    resolved_db = db_path or Path(os.environ.get("TICKET_DB_PATH", str(DEFAULT_DB_PATH)))
    init_db(resolved_db)

    application = FastAPI(
        title="Bug Ticket Triage & Log API",
        version="1.0.0",
        description="Module 1 Prompting mini app (P01-P03) with strict Pydantic + SQLite CHECK enforcement.",
    )
    application.state.db_path = resolved_db

    @application.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "db": str(application.state.db_path)}

    @application.post("/api/v1/tickets", response_model=TicketRecord, status_code=201)
    def create_log_ticket(payload: CreateLogTicketRequest) -> TicketRecord:
        try:
            return insert_ticket(payload, db_path=application.state.db_path)
        except sqlite3.IntegrityError as exc:
            raise HTTPException(status_code=400, detail=f"Database constraint rejected payload: {exc}") from exc

    @application.get("/api/v1/tickets", response_model=list[TicketRecord])
    def get_tickets(limit: int = Query(default=50, ge=1, le=200)) -> list[TicketRecord]:
        return list_tickets(limit=limit, db_path=application.state.db_path)

    @application.get("/api/v1/tickets/{ticket_id}", response_model=TicketRecord)
    def get_ticket(ticket_id: int) -> TicketRecord:
        record = get_ticket_by_id(ticket_id, db_path=application.state.db_path)
        if not record:
            raise HTTPException(status_code=404, detail=f"Ticket {ticket_id} not found")
        return record

    @application.post("/api/v1/triage", response_model=TicketRecord, status_code=201)
    def triage_raw_ticket(req: RawTicketInput) -> TicketRecord:
        try:
            result = process_ticket(
                raw_ticket=req.raw_ticket,
                template_name=req.template_name,
                thinking_mode=req.thinking_mode,
                db_path=application.state.db_path,
            )
            return result.persisted_record
        except ValidationRetryExhaustedError as exc:
            raise HTTPException(
                status_code=422,
                detail={"error": str(exc), "validation_errors": exc.validation_errors},
            ) from exc
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc

    return application


app = create_app()
