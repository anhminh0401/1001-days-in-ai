"""Tests for A01, AG 02, AG 07: bounded loop, 6 exits, stop_reason handling, reflection cap."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from agent.guardrails import GuardrailEngine
from agent.llm_client import LLMResponse, ToolCallRequest
from agent.loop import LoopConfig, run_agent_loop
from agent.memory_store import ScopedMemoryStore
from agent.state_store import StateStore
from agent.tools import ToolExecutor
from agent.tracer import JsonlTracer


class ScriptedLLMClient:
    """Deterministic fake LLM client for offline unit testing of loop mechanics."""

    def __init__(self, responses: list[LLMResponse], delay_seconds: float = 0.0) -> None:
        self.responses = list(responses)
        self.delay_seconds = delay_seconds
        self.calls = 0

    def generate(self, **kwargs: Any) -> LLMResponse:
        if self.delay_seconds > 0:
            time.sleep(self.delay_seconds)
        idx = min(self.calls, len(self.responses) - 1)
        self.calls += 1
        return self.responses[idx]


def _make_executor(
    ws: Path,
    guardrails: GuardrailEngine,
    state_store: StateStore,
    memory_store: ScopedMemoryStore,
    llm_client: Any,
) -> ToolExecutor:
    return ToolExecutor(
        workspace_root=ws,
        guardrails=guardrails,
        state_store=state_store,
        memory_store=memory_store,
        llm_client=llm_client,
    )


def test_loop_hits_max_turns_cleanly(
    sandbox_ws: Path,
    guardrails: GuardrailEngine,
    state_store: StateStore,
    memory_store: ScopedMemoryStore,
    tracer: JsonlTracer,
) -> None:
    llm = ScriptedLLMClient(
        [
            LLMResponse(
                stop_reason="tool_use",
                tool_calls=[ToolCallRequest("list_files", {"subdir": "."})],
                total_tokens=150,
            ),
            LLMResponse(
                stop_reason="tool_use",
                tool_calls=[ToolCallRequest("read_file", {"path": "src/pricing.py", "start_line": 1, "end_line": 30})],
                total_tokens=150,
            ),
        ]
    )
    res = run_agent_loop(
        goal="Fix pricing bugs",
        llm_client=llm,
        tool_executor=_make_executor(sandbox_ws, guardrails, state_store, memory_store, llm),
        guardrails=guardrails,
        state_store=state_store,
        tracer=tracer,
        workspace_root=sandbox_ws,
        config=LoopConfig(max_turns=2),
    )
    assert res.status == "stopped"
    assert res.stop_reason == "max_turns_reached"
    assert res.turns_used == 2
    assert "budget_exhaustion" in res.failure_taxonomy


def test_loop_hits_token_budget(
    sandbox_ws: Path,
    guardrails: GuardrailEngine,
    state_store: StateStore,
    memory_store: ScopedMemoryStore,
    tracer: JsonlTracer,
) -> None:
    llm = ScriptedLLMClient(
        [
            LLMResponse(
                stop_reason="tool_use",
                tool_calls=[ToolCallRequest("list_files", {})],
                total_tokens=600,
            )
        ]
    )
    res = run_agent_loop(
        goal="Fix pricing bugs",
        llm_client=llm,
        tool_executor=_make_executor(sandbox_ws, guardrails, state_store, memory_store, llm),
        guardrails=guardrails,
        state_store=state_store,
        tracer=tracer,
        workspace_root=sandbox_ws,
        config=LoopConfig(max_turns=5, max_tokens=500),
    )
    assert res.status == "stopped"
    assert res.stop_reason == "token_budget_exceeded"


def test_loop_hits_wall_clock_timeout(
    sandbox_ws: Path,
    guardrails: GuardrailEngine,
    state_store: StateStore,
    memory_store: ScopedMemoryStore,
    tracer: JsonlTracer,
) -> None:
    llm = ScriptedLLMClient(
        [
            LLMResponse(
                stop_reason="tool_use",
                tool_calls=[ToolCallRequest("list_files", {})],
                total_tokens=50,
            )
        ],
        delay_seconds=0.12,
    )
    res = run_agent_loop(
        goal="Fix pricing bugs",
        llm_client=llm,
        tool_executor=_make_executor(sandbox_ws, guardrails, state_store, memory_store, llm),
        guardrails=guardrails,
        state_store=state_store,
        tracer=tracer,
        workspace_root=sandbox_ws,
        config=LoopConfig(max_turns=5, max_seconds=0.05),
    )
    assert res.status == "stopped"
    assert res.stop_reason == "timeout"


def test_loop_detects_repeat_and_oscillation(
    sandbox_ws: Path,
    guardrails: GuardrailEngine,
    state_store: StateStore,
    memory_store: ScopedMemoryStore,
    tracer: JsonlTracer,
) -> None:
    # Repeat same tool + args 3 times
    llm_rep = ScriptedLLMClient(
        [
            LLMResponse(
                stop_reason="tool_use",
                tool_calls=[ToolCallRequest("list_files", {"subdir": "."})],
                total_tokens=50,
            )
        ]
    )
    res_rep = run_agent_loop(
        goal="Fix bugs",
        llm_client=llm_rep,
        tool_executor=_make_executor(sandbox_ws, guardrails, state_store, memory_store, llm_rep),
        guardrails=guardrails,
        state_store=state_store,
        tracer=tracer,
        workspace_root=sandbox_ws,
        config=LoopConfig(max_turns=8, repeat_limit=3),
    )
    assert res_rep.stop_reason == "no_progress_detected"
    assert "loop_no_progress" in res_rep.failure_taxonomy

    # Oscillation A -> B -> A -> B
    call_a = LLMResponse(
        stop_reason="tool_use",
        tool_calls=[ToolCallRequest("read_file", {"path": "src/pricing.py", "start_line": 1, "end_line": 10})],
        total_tokens=50,
    )
    call_b = LLMResponse(
        stop_reason="tool_use",
        tool_calls=[ToolCallRequest("read_file", {"path": "src/tax.py", "start_line": 1, "end_line": 10})],
        total_tokens=50,
    )
    llm_osc = ScriptedLLMClient([call_a, call_b, call_a, call_b])
    res_osc = run_agent_loop(
        goal="Fix bugs",
        llm_client=llm_osc,
        tool_executor=_make_executor(sandbox_ws, guardrails, state_store, memory_store, llm_osc),
        guardrails=guardrails,
        state_store=state_store,
        tracer=tracer,
        workspace_root=sandbox_ws,
        config=LoopConfig(max_turns=8, repeat_limit=5),
    )
    assert res_osc.stop_reason == "oscillation_detected"


def test_explicit_stop_reasons_refusal_max_tokens_api_error(
    sandbox_ws: Path,
    guardrails: GuardrailEngine,
    state_store: StateStore,
    memory_store: ScopedMemoryStore,
    tracer: JsonlTracer,
) -> None:
    for sr, expected_status, expected_reason in (
        ("refusal", "escalated", "refusal"),
        ("max_tokens", "stopped", "max_tokens_truncated"),
        ("api_error", "escalated", "api_error"),
    ):
        llm = ScriptedLLMClient([LLMResponse(stop_reason=sr, text="partial", error_message="err")])
        res = run_agent_loop(
            goal="Fix bugs",
            llm_client=llm,
            tool_executor=_make_executor(sandbox_ws, guardrails, state_store, memory_store, llm),
            guardrails=guardrails,
            state_store=state_store,
            tracer=tracer,
            workspace_root=sandbox_ws,
            config=LoopConfig(max_turns=5),
        )
        assert res.status == expected_status
        assert res.stop_reason == expected_reason


def test_reflection_capped_at_3_rounds_on_premature_completion(
    sandbox_ws: Path,
    guardrails: GuardrailEngine,
    state_store: StateStore,
    memory_store: ScopedMemoryStore,
    tracer: JsonlTracer,
) -> None:
    # Model keeps claiming end_turn without fixing failing pytest -> Stop gate rejects 3x, 4th escalates
    llm = ScriptedLLMClient([LLMResponse(stop_reason="end_turn", text="All done!", total_tokens=40)])
    res = run_agent_loop(
        goal="Fix all bugs",
        llm_client=llm,
        tool_executor=_make_executor(sandbox_ws, guardrails, state_store, memory_store, llm),
        guardrails=guardrails,
        state_store=state_store,
        tracer=tracer,
        workspace_root=sandbox_ws,
        config=LoopConfig(max_turns=8, max_reflection_rounds=3),
    )
    assert res.status == "escalated"
    assert res.stop_reason == "escalate_human"
    assert res.reflection_rounds == 4
    assert "premature_completion" in res.failure_taxonomy
