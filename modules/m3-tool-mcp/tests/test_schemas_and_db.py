"""Unit tests for T01: strict Pydantic schemas, parameterized SQLite, actionable is_error & idempotency."""

from __future__ import annotations

import json
import logging
from pathlib import Path

from db import count_issues_db, get_issue_db
from security import PermissionPolicy
from server import execute_tool_call


def _call_json(
    *,
    tool_name: str,
    arguments: dict,
    db_path: Path,
    policy: PermissionPolicy,
    logger: logging.Logger,
) -> tuple[bool, dict]:
    res = execute_tool_call(
        tool_name=tool_name,
        arguments=arguments,
        db_path=db_path,
        policy=policy,
        logger=logger,
    )
    text = res.content[0].text
    assert "Traceback" not in text
    return bool(res.is_error), json.loads(text)


def test_search_issues_valid_and_paginated(seeded_db: Path, policy: PermissionPolicy, test_logger):
    logger, _ = test_logger
    is_err, data = _call_json(
        tool_name="search_issues",
        arguments={"priority": "P0", "status": "open", "limit": 2, "offset": 0},
        db_path=seeded_db,
        policy=policy,
        logger=logger,
    )
    assert is_err is False
    assert data["total_count"] == 3
    assert data["returned_count"] == 2
    assert data["has_more"] is True
    assert data["next_offset"] == 2
    assert all(item["priority"] == "P0" and item["status"] == "open" for item in data["items"])


def test_search_issues_invalid_priority_returns_actionable_is_error(
    seeded_db: Path, policy: PermissionPolicy, test_logger
):
    logger, _ = test_logger
    is_err, data = _call_json(
        tool_name="search_issues",
        arguments={"priority": "cao"},
        db_path=seeded_db,
        policy=policy,
        logger=logger,
    )
    assert is_err is True
    assert data["error_code"] == "VALIDATION_ERROR"
    assert "P0" in data["message"] and "P3" in data["message"]
    assert "next_action" in data


def test_extra_unknown_field_rejected_by_strict_schema(
    seeded_db: Path, policy: PermissionPolicy, test_logger
):
    logger, _ = test_logger
    is_err, data = _call_json(
        tool_name="search_issues",
        arguments={"priority": "P1", "invented_field": True},
        db_path=seeded_db,
        policy=policy,
        logger=logger,
    )
    assert is_err is True
    assert data["error_code"] == "VALIDATION_ERROR"
    assert "invented_field" in data["message"]


def test_sql_injection_blocked_by_regex_and_parameterized_query(
    seeded_db: Path, policy: PermissionPolicy, test_logger
):
    logger, _ = test_logger
    # 1. Regex validation blocks SQLi in issue_id before hitting SQLite
    is_err, data = _call_json(
        tool_name="get_issue",
        arguments={"issue_id": "ISS-001'; DROP TABLE issues; --"},
        db_path=seeded_db,
        policy=policy,
        logger=logger,
    )
    assert is_err is True
    assert data["error_code"] == "VALIDATION_ERROR"
    assert count_issues_db(seeded_db) == 12

    # 2. Parameterized LIKE query safely handles SQLi characters in free-text search
    is_err_q, data_q = _call_json(
        tool_name="search_issues",
        arguments={"query": "' OR '1'='1'; DROP TABLE issues; --"},
        db_path=seeded_db,
        policy=policy,
        logger=logger,
    )
    assert is_err_q is False
    assert data_q["total_count"] == 0
    assert count_issues_db(seeded_db) == 12


def test_get_issue_not_found_returns_is_error_with_hint(
    seeded_db: Path, policy: PermissionPolicy, test_logger
):
    logger, _ = test_logger
    is_err, data = _call_json(
        tool_name="get_issue",
        arguments={"issue_id": "ISS-999"},
        db_path=seeded_db,
        policy=policy,
        logger=logger,
    )
    assert is_err is True
    assert data["error_code"] == "NOT_FOUND"
    assert "search_issues" in data["next_action"]


def test_update_issue_status_idempotency_and_conflict(
    seeded_db: Path, policy: PermissionPolicy, test_logger
):
    logger, _ = test_logger
    # First confirmed write succeeds
    is_err1, data1 = _call_json(
        tool_name="update_issue_status",
        arguments={
            "issue_id": "ISS-004",
            "new_status": "in_progress",
            "idempotency_key": "idem-iss004-step1",
            "confirmed": True,
        },
        db_path=seeded_db,
        policy=policy,
        logger=logger,
    )
    assert is_err1 is False
    assert data1["idempotent_replay"] is False
    assert get_issue_db(seeded_db, "ISS-004")["status"] == "in_progress"

    # Exact retry returns cached response without double-writing
    is_err2, data2 = _call_json(
        tool_name="update_issue_status",
        arguments={
            "issue_id": "ISS-004",
            "new_status": "in_progress",
            "idempotency_key": "idem-iss004-step1",
            "confirmed": True,
        },
        db_path=seeded_db,
        policy=policy,
        logger=logger,
    )
    assert is_err2 is False
    assert data2["idempotent_replay"] is True

    # Reusing same key for a DIFFERENT payload returns IDEMPOTENCY_CONFLICT
    is_err3, data3 = _call_json(
        tool_name="update_issue_status",
        arguments={
            "issue_id": "ISS-004",
            "new_status": "closed",
            "idempotency_key": "idem-iss004-step1",
            "confirmed": True,
        },
        db_path=seeded_db,
        policy=policy,
        logger=logger,
    )
    assert is_err3 is True
    assert data3["error_code"] == "IDEMPOTENCY_CONFLICT"
    assert get_issue_db(seeded_db, "ISS-004")["status"] == "in_progress"
