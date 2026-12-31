"""Shared pytest fixtures for Module 4 Agent hard-layer tests."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

M4_DIR = Path(__file__).resolve().parents[1]
if str(M4_DIR) not in sys.path:
    sys.path.insert(0, str(M4_DIR))

from agent.guardrails import GuardrailEngine
from agent.memory_store import ScopedMemoryStore
from agent.state_store import StateStore
from agent.tracer import JsonlTracer
from agent.workspace_utils import create_sandbox_workspace


@pytest.fixture()
def guardrails() -> GuardrailEngine:
    return GuardrailEngine(M4_DIR / "config" / "permissions.json")


@pytest.fixture()
def sandbox_ws(tmp_path: Path) -> Path:
    return create_sandbox_workspace(tmp_path / "ws", init_git=True)


@pytest.fixture()
def state_store(tmp_path: Path) -> StateStore:
    return StateStore(tmp_path / "state")


@pytest.fixture()
def memory_store(tmp_path: Path) -> ScopedMemoryStore:
    return ScopedMemoryStore(tmp_path / "memory")


@pytest.fixture()
def tracer(tmp_path: Path) -> JsonlTracer:
    return JsonlTracer(tmp_path / "traces" / "run.jsonl", run_id="run-test01")
