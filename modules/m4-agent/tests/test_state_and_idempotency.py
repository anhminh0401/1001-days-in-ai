"""Tests for A02, AG 06, AG 09: TypedPlan replanning, atomic checkpoint, resume & idempotency."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from agent.guardrails import GuardrailEngine
from agent.loop import build_default_plan
from agent.memory_store import ScopedMemoryStore
from agent.schemas import PlanStep, StateCheckpoint
from agent.state_store import StateStore, utc_now_iso
from agent.tools import ToolExecutor


def test_checkpoint_atomic_save_load_and_corrupt_rejection(state_store: StateStore) -> None:
    plan = build_default_plan("run-001", "Fix VIP discount bug")
    state = StateCheckpoint(
        run_id="run-001",
        trace_id="tr-abc",
        mode="execute",
        turn=2,
        total_tokens=500,
        plan=plan,
        updated_at=utc_now_iso(),
    )
    state_store.save_checkpoint(state)
    loaded = state_store.load_checkpoint()
    assert loaded.run_id == "run-001"
    assert loaded.plan.goal == "Fix VIP discount bug"
    assert state_store.plan_md_path.exists()

    # Corrupt checkpoint must fail hard schema validation (never silently ignored)
    state_store.state_path.write_text('{"run_id": "broken"}', encoding="utf-8")
    with pytest.raises(ValidationError):
        state_store.load_checkpoint()


def test_typed_plan_replan_keeps_goal_immutable(state_store: StateStore) -> None:
    plan = build_default_plan("run-002", "Fix invoice tax bug without touching tests/")
    state = StateCheckpoint(
        run_id="run-002",
        trace_id="tr-002",
        plan=plan,
        updated_at=utc_now_iso(),
    )
    state_store.save_checkpoint(state)

    state_store.update_step(state, step_id="S1", status="done", evidence="Found tax failure")
    updated = state_store.update_step(
        state,
        step_id="S2",
        status="failed",
        failure_reason="Initial guess src/pricing.py was wrong; bug is in src/tax.py",
        replan_steps=[
            PlanStep(
                step_id="S4",
                title="Normalize region casing in src/tax.py",
                status="pending",
                done_when="pytest tests/test_pricing.py::test_tax_case_insensitive_region exits 0",
            )
        ],
    )
    assert updated.goal == "Fix invoice tax bug without touching tests/"
    assert updated.version == 2
    assert updated.replan_count == 1
    assert any(s.step_id == "S4" for s in updated.steps)
    assert len(updated.failed_approaches) == 1

    brief = StateStore.build_resume_brief(state)
    assert "ALREADY COMPLETED STEPS" in brief
    assert "S1 [DONE]" in brief
    assert "FAILED APPROACHES" in brief
    assert "S4 [PENDING]" in brief


def test_edit_file_idempotency_prevents_double_side_effect(
    sandbox_ws: Path,
    guardrails: GuardrailEngine,
    state_store: StateStore,
    memory_store: ScopedMemoryStore,
) -> None:
    plan = build_default_plan("run-idem", "Fix VIP bug")
    state = StateCheckpoint(
        run_id="run-idem", trace_id="tr-idem", plan=plan, updated_at=utc_now_iso()
    )
    state_store.save_checkpoint(state)

    executor = ToolExecutor(
        workspace_root=sandbox_ws,
        guardrails=guardrails,
        state_store=state_store,
        memory_store=memory_store,
        llm_client=None,
    )
    args = {
        "path": "src/pricing.py",
        "old_text": "effective_discount = discount_pct - 5.0 if is_vip else discount_pct",
        "new_text": "effective_discount = discount_pct + 5.0 if is_vip else discount_pct",
        "step_id": "S2",
    }
    first = executor.execute(mode="execute", tool_name="edit_file", raw_args=args, state=state)
    assert first["ok"] is True
    assert first["replayed"] is False
    assert first["read_back_verified"] is True

    # Replay after simulated crash/resume with same run_id + step_id must NOT fail or re-apply
    second = executor.execute(mode="execute", tool_name="edit_file", raw_args=args, state=state)
    assert second["ok"] is True
    assert second["replayed"] is True

    # Same idempotency_key with DIFFERENT payload must raise conflict error
    conflict_args = {**args, "new_text": "effective_discount = discount_pct + 9.0 if is_vip else discount_pct"}
    third = executor.execute(mode="execute", tool_name="edit_file", raw_args=conflict_args, state=state)
    assert third["ok"] is False
    assert "IDEMPOTENCY_CONFLICT" in third["message"]
