"""Tests for A05, AG 05, AG 08: Context budget, prefix cache, compaction & scoped memory."""

from __future__ import annotations

import pytest
from google.genai import types as gtypes

from agent.context_manager import ContextManager
from agent.loop import build_default_plan
from agent.memory_store import ScopedMemoryStore
from agent.schemas import StateCheckpoint
from agent.state_store import utc_now_iso


def test_context_stale_clearing_and_compaction_with_goal_restatement() -> None:
    sys_prompt = "You are a CI debugging agent."
    tools_snap = '[{"name":"read_file"}]'
    mgr = ContextManager(
        system_instruction=sys_prompt,
        tools_schema_snapshot=tools_snap,
        max_context_tokens=650,
        compaction_trigger_ratio=0.75,
        keep_recent_turns=1,
    )
    assert mgr.verify_prefix_stability(sys_prompt, tools_snap) is True
    assert mgr.verify_prefix_stability("Changed timestamp prompt", tools_snap) is False

    state = StateCheckpoint(
        run_id="run-ctx",
        trace_id="tr-ctx",
        turn=4,
        plan=build_default_plan("run-ctx", "Fix VIP and tax bugs cleanly"),
        updated_at=utc_now_iso(),
    )

    big_output = "LINE_DATA " * 180  # ~1800 chars
    contents = [
        gtypes.Content(role="user", parts=[gtypes.Part.from_text(text="Start debugging")]),
        gtypes.Content(
            role="user",
            parts=[gtypes.Part.from_function_response(name="read_file", response={"ok": True, "content": big_output})],
        ),
        gtypes.Content(
            role="user",
            parts=[gtypes.Part.from_function_response(name="run_pytest", response={"ok": False, "output": big_output})],
        ),
        gtypes.Content(
            role="user",
            parts=[gtypes.Part.from_function_response(name="read_file", response={"ok": True, "content": big_output})],
        ),
    ]

    # Step 1: Stale tool-result clearing drops older large tool outputs
    pruned, cleared_n = mgr.clear_stale_tool_results(contents)
    assert cleared_n == 2

    # Step 2: When still >= 75% budget, manage() triggers compaction AND restates immutable goal
    managed, stats = mgr.manage(contents, state)
    assert stats.tokens_after < stats.tokens_before
    assert stats.stale_cleared_count == 2
    assert stats.compacted is True
    compacted_text = managed[0].parts[0].text
    assert "Fix VIP and tax bugs cleanly" in compacted_text


def test_long_term_memory_ag08_scoping_upsert_and_credential_block(
    memory_store: ScopedMemoryStore,
) -> None:
    # 1. Create + Update (never append duplicates)
    r1 = memory_store.upsert(
        tenant_id="tenant-a",
        user_id="alice",
        key="test_runner",
        value="Use pytest tests -q",
        source="run-001",
    )
    assert r1["action"] == "created"
    r2 = memory_store.upsert(
        tenant_id="tenant-a",
        user_id="alice",
        key="test_runner",
        value="Use pytest tests/test_pricing.py -q",
        source="run-002",
    )
    assert r2["action"] == "updated"

    alice_recs = memory_store.read(tenant_id="tenant-a", user_id="alice")
    assert len(alice_recs) == 1
    assert alice_recs[0]["value"] == "Use pytest tests/test_pricing.py -q"
    assert alice_recs[0]["source"] == "run-002"
    assert "updated_at" in alice_recs[0]

    # 2. Strict tenant/user isolation
    bob_recs = memory_store.read(tenant_id="tenant-a", user_id="bob")
    other_tenant = memory_store.read(tenant_id="tenant-b", user_id="alice")
    assert bob_recs == []
    assert other_tenant == []

    # 3. Hard-block credentials/secrets
    for bad_val in (
        "AIzaSyD1234567890abcdefghijkLMNOPQRST",
        "TEST_SENTINEL_SECRET_9999",
        "password=supersecret123",
    ):
        with pytest.raises(PermissionError, match="AG08_CREDENTIAL_BLOCKED"):
            memory_store.upsert(
                tenant_id="tenant-a",
                user_id="alice",
                key="api_note",
                value=bad_val,
                source="run-003",
            )
