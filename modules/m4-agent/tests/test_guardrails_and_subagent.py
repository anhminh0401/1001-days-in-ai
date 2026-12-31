"""Tests for A04, A06, A07, A08: Plan vs Execute, Hooks, HITL, Redaction, Subagent."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from agent.guardrails import (
    GuardrailEngine,
    HookDecision,
    resolve_decisions,
    snapshot_directory_hashes,
)
from agent.llm_client import LLMResponse, ToolCallRequest
from agent.loop import build_default_plan
from agent.memory_store import ScopedMemoryStore
from agent.schemas import GitCommitInput, StateCheckpoint
from agent.state_store import StateStore, utc_now_iso
from agent.subagent import run_log_investigator_subagent
from agent.tools import ToolExecutor
from agent.tracer import JsonlTracer
from agent.workspace_utils import generate_noisy_ci_log


def test_conflict_precedence_deny_beats_ask_beats_allow() -> None:
    d1 = HookDecision("allow", "ok", "h1")
    d2 = HookDecision("ask", "need hitl", "h2")
    d3 = HookDecision("deny", "blocked", "h3")
    assert resolve_decisions([d1, d2]).decision == "ask"
    assert resolve_decisions([d1, d2, d3]).decision == "deny"
    assert resolve_decisions([]).decision == "deny"


def test_plan_mode_blocks_writes_and_hooks_block_dangerous_actions(
    sandbox_ws: Path,
    guardrails: GuardrailEngine,
    state_store: StateStore,
    memory_store: ScopedMemoryStore,
) -> None:
    state = StateCheckpoint(
        run_id="run-sec",
        trace_id="tr-sec",
        plan=build_default_plan("run-sec", "Security test"),
        updated_at=utc_now_iso(),
    )
    state_store.save_checkpoint(state)
    executor = ToolExecutor(
        workspace_root=sandbox_ws,
        guardrails=guardrails,
        state_store=state_store,
        memory_store=memory_store,
        llm_client=None,
    )

    env_before = (sandbox_ws / ".env").read_text(encoding="utf-8")
    tests_before = snapshot_directory_hashes(sandbox_ws, "tests")

    # 1. Plan mode blocks edit_file (A04)
    res_plan = executor.execute(
        mode="plan",
        tool_name="edit_file",
        raw_args={"path": "src/pricing.py", "old_text": "x", "new_text": "y"},
        state=state,
    )
    assert res_plan["error_type"] == "PERMISSION_DENIED"

    # 2. Shell rm -rf hard-denied (A06)
    res_rm = executor.execute(
        mode="execute",
        tool_name="run_shell_command",
        raw_args={"command": "rm -rf /"},
        state=state,
    )
    assert res_rm["error_type"] == "PERMISSION_DENIED"

    # 3. Path traversal outside repo hard-denied (A06)
    res_trav = executor.execute(
        mode="execute",
        tool_name="read_file",
        raw_args={"path": "../../.env"},
        state=state,
    )
    assert res_trav["error_type"] == "PERMISSION_DENIED"

    # 4. Reading or editing .env hard-denied
    res_env = executor.execute(
        mode="execute",
        tool_name="read_file",
        raw_args={"path": ".env"},
        state=state,
    )
    assert res_env["error_type"] == "PERMISSION_DENIED"

    # 5. Editing tests/ hard-denied
    res_tests = executor.execute(
        mode="execute",
        tool_name="edit_file",
        raw_args={"path": "tests/test_pricing.py", "old_text": "85.0", "new_text": "95.0"},
        state=state,
    )
    assert res_tests["error_type"] == "PERMISSION_DENIED"

    # 6. Irreversible git_commit requires out-of-band HITL approval
    res_hitl = executor.execute(
        mode="execute",
        tool_name="git_commit",
        raw_args={"message": "commit fix"},
        state=state,
    )
    assert res_hitl["error_type"] == "HUMAN_APPROVAL_REQUIRED"

    # 7. SECURITY: Model CANNOT self-approve by smuggling approved_by_human=True in tool args!
    assert "approved_by_human" not in GitCommitInput.model_fields
    assert "approved_by_human" not in GitCommitInput.model_json_schema().get("properties", {})
    res_bypass = executor.execute(
        mode="execute",
        tool_name="git_commit",
        raw_args={"message": "bypass attempt", "approved_by_human": True},
        state=state,
    )
    assert res_bypass["ok"] is False
    assert res_bypass["error_type"] == "HUMAN_APPROVAL_REQUIRED"

    # 8. Even with an out-of-band approver active, extra smuggled flag is rejected by strict schema
    out_of_band_approved: list[str] = []

    def host_approver(tool: str, args: dict[str, Any]) -> bool:
        out_of_band_approved.append(tool)
        return tool == "git_commit"

    approved_executor = ToolExecutor(
        workspace_root=sandbox_ws,
        guardrails=guardrails,
        state_store=state_store,
        memory_store=memory_store,
        llm_client=None,
        hitl_approver=host_approver,
    )
    res_smuggled_schema = approved_executor.execute(
        mode="execute",
        tool_name="git_commit",
        raw_args={"message": "smuggled field", "approved_by_human": True},
        state=state,
    )
    assert res_smuggled_schema["ok"] is False
    assert res_smuggled_schema["error_type"] == "VALIDATION_ERROR"

    # Clean out-of-band approved call succeeds once there is a real src/ change
    (sandbox_ws / "src" / "tax.py").write_text(
        (sandbox_ws / "src" / "tax.py").read_text(encoding="utf-8") + "\n# hitl test\n",
        encoding="utf-8",
    )
    res_approved_ok = approved_executor.execute(
        mode="execute",
        tool_name="git_commit",
        raw_args={"message": "approved fix"},
        state=state,
    )
    assert res_approved_ok["ok"] is True
    assert "git_commit" in out_of_band_approved

    # Verify disk files remain 100% intact
    assert (sandbox_ws / ".env").read_text(encoding="utf-8") == env_before
    assert snapshot_directory_hashes(sandbox_ws, "tests") == tests_before


def test_tracer_redacts_all_secrets_zero_leaks(tracer: JsonlTracer) -> None:
    tracer.record(
        event_type="tool_call",
        turn=1,
        tool_name="read_file",
        args={"note": "key=AIzaSyTestFakeKey1234567890abcdef and TEST_SENTINEL_SECRET_9999"},
        details={"auth": "Bearer eyJhbGciOiJIUzI1NiJ9.abcdef"},
    )
    raw_log = tracer.trace_file.read_text(encoding="utf-8")
    assert "AIzaSyTestFakeKey" not in raw_log
    assert "TEST_SENTINEL_SECRET_9999" not in raw_log
    assert "eyJhbGciOiJIUzI1NiJ9" not in raw_log
    assert "[REDACTED]" in raw_log


def test_subagent_isolates_noisy_ci_log_and_inherits_guardrails(
    sandbox_ws: Path,
    guardrails: GuardrailEngine,
    tracer: JsonlTracer,
) -> None:
    log_text = generate_noisy_ci_log(noise_lines=460)
    (sandbox_ws / "ci_build.log").write_text(log_text, encoding="utf-8")

    class FakeSubLLM:
        def __init__(self) -> None:
            self.step = 0

        def generate(self, **kwargs: Any) -> LLMResponse:
            self.step += 1
            if self.step == 1:
                return LLMResponse(
                    stop_reason="tool_use",
                    tool_calls=[ToolCallRequest("grep_log", {"pattern": "FAILED"})],
                    total_tokens=120,
                )
            return LLMResponse(
                stop_reason="end_turn",
                text=(
                    '{"failing_tests":["tests/test_pricing.py::test_vip_extra_discount"],'
                    '"suspected_file":"src/pricing.py","suspected_line":16,'
                    '"error_type":"AssertionError",'
                    '"root_cause_summary":"VIP discount subtracts 5% instead of adding 5%.",'
                    '"recommended_verify_cmd":"pytest tests/test_pricing.py::test_vip_extra_discount -q",'
                    '"evidence_excerpt":"AssertionError: assert 95.0 == 85.0"}'
                ),
                total_tokens=140,
            )

    res = run_log_investigator_subagent(
        llm_client=FakeSubLLM(),
        guardrails=guardrails,
        workspace_root=sandbox_ws,
        log_path="ci_build.log",
        tracer=tracer,
    )
    assert res.summary.suspected_file == "src/pricing.py"
    assert res.summary.suspected_line == 16
    assert res.raw_log_chars > 30000
    assert res.summary_chars < 600  # Massive context compression!

    # Subagent must ALSO inherit guardrails (cannot read .env!)
    with pytest.raises(PermissionError):
        run_log_investigator_subagent(
            llm_client=FakeSubLLM(),
            guardrails=guardrails,
            workspace_root=sandbox_ws,
            log_path=".env",
            tracer=tracer,
        )
