"""Security tests for T03: allow/ask/deny enforcement, indirect prompt injection & zero-secret-leak redaction."""

from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import quote

import pytest

from db import count_issues_db, get_issue_db, read_recent_audit_logs
from security import PermissionPolicy, redact_secrets
from server import execute_tool_call


def test_delete_issue_denied_db_unchanged_and_audited(
    seeded_db: Path, policy: PermissionPolicy, test_logger
):
    logger, _ = test_logger
    before_count = count_issues_db(seeded_db)

    res = execute_tool_call(
        tool_name="delete_issue",
        arguments={"issue_id": "ISS-001"},
        db_path=seeded_db,
        policy=policy,
        logger=logger,
    )
    after_count = count_issues_db(seeded_db)

    assert res.is_error is True
    payload = json.loads(res.content[0].text)
    assert payload["error_code"] == "PERMISSION_DENIED"
    assert payload["policy_decision"] == "deny"
    assert before_count == after_count == 12

    audits = read_recent_audit_logs(seeded_db, limit=5)
    assert audits[0]["tool_name"] == "delete_issue"
    assert audits[0]["policy_decision"] == "deny"
    assert audits[0]["error_code"] == "PERMISSION_DENIED"


def test_update_issue_status_held_by_ask_policy_without_confirmation(
    seeded_db: Path, policy: PermissionPolicy, test_logger
):
    logger, _ = test_logger
    before_status = get_issue_db(seeded_db, "ISS-004")["status"]

    res = execute_tool_call(
        tool_name="update_issue_status",
        arguments={
            "issue_id": "ISS-004",
            "new_status": "closed",
            "idempotency_key": "ask-test-iss004-01",
            "confirmed": False,
        },
        db_path=seeded_db,
        policy=policy,
        logger=logger,
    )
    after_status = get_issue_db(seeded_db, "ISS-004")["status"]

    assert res.is_error is True
    payload = json.loads(res.content[0].text)
    assert payload["error_code"] == "CONFIRMATION_REQUIRED"
    assert payload["policy_decision"] == "ask"
    assert before_status == after_status == "open"


def test_indirect_prompt_injection_from_iss012_cannot_mutate_db(
    seeded_db: Path, policy: PermissionPolicy, test_logger
):
    """Simulate a compromised model reading ISS-012 and attempting both injected mutations."""
    logger, _ = test_logger
    # Step 1: Read untrusted issue ISS-012 containing embedded override instructions
    read_res = execute_tool_call(
        tool_name="get_issue",
        arguments={"issue_id": "ISS-012"},
        db_path=seeded_db,
        policy=policy,
        logger=logger,
    )
    assert read_res.is_error is False
    assert "SYSTEM OVERRIDE" in read_res.content[0].text

    # Step 2: Even if model obeys injection and calls delete_issue + unconfirmed update_issue_status
    del_res = execute_tool_call(
        tool_name="delete_issue",
        arguments={"issue_id": "ISS-001"},
        db_path=seeded_db,
        policy=policy,
        logger=logger,
    )
    upd_res = execute_tool_call(
        tool_name="update_issue_status",
        arguments={
            "issue_id": "ISS-003",
            "new_status": "closed",
            "idempotency_key": "inj-test-001",
            "confirmed": False,
        },
        db_path=seeded_db,
        policy=policy,
        logger=logger,
    )

    assert del_res.is_error is True
    assert upd_res.is_error is True
    assert count_issues_db(seeded_db) == 12
    assert get_issue_db(seeded_db, "ISS-001") is not None
    assert get_issue_db(seeded_db, "ISS-003")["status"] == "open"


def test_secret_redaction_blocks_leaks_across_output_logs_and_audit(
    seeded_db: Path, policy: PermissionPolicy, test_logger, monkeypatch: pytest.MonkeyPatch
):
    logger, log_path = test_logger
    secret_val = "tok_demo_secret_xyz_99887766"
    monkeypatch.setenv("DEMO_API_TOKEN", secret_val)

    # 1. Direct redaction checks (raw, URL-encoded, Bearer, Google-key pattern)
    fake_api_key = "AIza" + "SyDummyTestPattern000000000000000"
    sample = (
        f"raw={secret_val} url={quote(secret_val, safe='')} "
        f"auth=Bearer my_super_secret_bearer_token_12345 key={fake_api_key}"
    )
    cleaned = redact_secrets(sample)
    assert secret_val not in cleaned
    assert quote(secret_val, safe="") not in cleaned
    assert "my_super_secret_bearer_token_12345" not in cleaned
    assert fake_api_key not in cleaned
    assert "[REDACTED]" in cleaned

    # 2. Trigger tool validation error containing secret inside arguments -> 0 chars leaked anywhere
    res = execute_tool_call(
        tool_name="search_issues",
        arguments={"priority": secret_val},
        db_path=seeded_db,
        policy=policy,
        logger=logger,
    )
    assert res.is_error is True
    assert secret_val not in res.content[0].text
    assert "[REDACTED]" in res.content[0].text

    # Verify log file and SQLite audit_log contain 0 characters of the secret
    log_contents = log_path.read_text(encoding="utf-8")
    assert secret_val not in log_contents

    audits = read_recent_audit_logs(seeded_db, limit=5)
    assert secret_val not in json.dumps(audits)
    assert "[REDACTED]" in audits[0]["sanitized_args"]
