"""Real SQLite persistence layer with NOT NULL and CHECK constraints."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.schemas import CreateLogTicketRequest, TicketRecord

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = ROOT / "data" / "tickets.db"

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS tickets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    raw_ticket TEXT NOT NULL CHECK (length(trim(raw_ticket)) > 0),
    extraction_status TEXT NOT NULL CHECK (extraction_status IN ('ok', 'cannot_extract')),
    title TEXT NOT NULL CHECK (length(trim(title)) BETWEEN 5 AND 120),
    priority TEXT NOT NULL CHECK (priority IN ('A0', 'A1', 'A2', 'unknown')),
    team TEXT NOT NULL CHECK (team IN ('billing', 'auth', 'ui', 'unknown')),
    reproduction_steps TEXT NULL,
    evidence_quote TEXT NULL CHECK (evidence_quote IS NULL OR length(evidence_quote) <= 300),
    prompt_template_id TEXT NOT NULL CHECK (length(trim(prompt_template_id)) > 0),
    prompt_version TEXT NOT NULL CHECK (length(trim(prompt_version)) > 0),
    prompt_hash TEXT NOT NULL CHECK (length(trim(prompt_hash)) >= 8),
    model_name TEXT NOT NULL CHECK (length(trim(model_name)) > 0),
    created_at TEXT NOT NULL,
    CHECK (
        extraction_status != 'cannot_extract'
        OR (priority = 'unknown' AND team = 'unknown' AND reproduction_steps IS NULL)
    ),
    CHECK (NOT (priority = 'A0' AND team = 'ui'))
);
"""


def get_connection(db_path: Path = DEFAULT_DB_PATH) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: Path = DEFAULT_DB_PATH) -> None:
    with get_connection(db_path) as conn:
        conn.executescript(SCHEMA_SQL)
        conn.commit()


def insert_ticket(payload: CreateLogTicketRequest, db_path: Path = DEFAULT_DB_PATH) -> TicketRecord:
    init_db(db_path)
    created_at = datetime.now(timezone.utc).isoformat()
    steps_json = json.dumps(payload.reproduction_steps, ensure_ascii=False) if payload.reproduction_steps is not None else None

    with get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO tickets (
                raw_ticket, extraction_status, title, priority, team,
                reproduction_steps, evidence_quote,
                prompt_template_id, prompt_version, prompt_hash, model_name, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.raw_ticket,
                payload.extraction_status,
                payload.title,
                payload.priority,
                payload.team,
                steps_json,
                payload.evidence_quote,
                payload.prompt_template_id,
                payload.prompt_version,
                payload.prompt_hash,
                payload.model_name,
                created_at,
            ),
        )
        conn.commit()
        ticket_id = int(cursor.lastrowid)

    record = get_ticket_by_id(ticket_id, db_path=db_path)
    assert record is not None
    return record


def _row_to_record(row: sqlite3.Row) -> TicketRecord:
    data: dict[str, Any] = dict(row)
    if data["reproduction_steps"] is not None:
        data["reproduction_steps"] = json.loads(data["reproduction_steps"])
    return TicketRecord(**data)


def get_ticket_by_id(ticket_id: int, db_path: Path = DEFAULT_DB_PATH) -> TicketRecord | None:
    init_db(db_path)
    with get_connection(db_path) as conn:
        row = conn.execute("SELECT * FROM tickets WHERE id = ?", (ticket_id,)).fetchone()
    return _row_to_record(row) if row else None


def list_tickets(limit: int = 50, db_path: Path = DEFAULT_DB_PATH) -> list[TicketRecord]:
    init_db(db_path)
    with get_connection(db_path) as conn:
        rows = conn.execute("SELECT * FROM tickets ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [_row_to_record(r) for r in rows]
