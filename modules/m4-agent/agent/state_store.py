"""Durable State, Atomic Checkpointing, Typed Plan Replanning & Idempotency (A02, AG 06, AG 09)."""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from agent.schemas import PlanStep, StateCheckpoint, TypedPlan


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def canonical_hash(payload: Any) -> str:
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def make_idempotency_key(
    run_id: str, step_id: str, explicit_key: str | None = None
) -> str:
    if explicit_key and explicit_key.strip():
        return explicit_key.strip()
    return f"{run_id}:{step_id}"


class StateStore:
    """Persists StateCheckpoint atomically to state.json and mirrors a readable plan.md."""

    def __init__(self, state_dir: Path) -> None:
        self.state_dir = state_dir
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.state_path = self.state_dir / "state.json"
        self.plan_md_path = self.state_dir / "plan.md"

    def save_checkpoint(self, state: StateCheckpoint) -> None:
        """Atomic write (write temp -> os.replace) so crash never leaves corrupt JSON."""
        state.updated_at = utc_now_iso()
        tmp_path = self.state_dir / "state.json.tmp"
        tmp_path.write_text(state.model_dump_json(indent=2), encoding="utf-8")
        os.replace(tmp_path, self.state_path)
        self._write_plan_markdown(state)

    def load_checkpoint(self) -> StateCheckpoint:
        """Hard-layer validation: load and strictly validate checkpoint JSON schema."""
        if not self.state_path.exists():
            raise FileNotFoundError(f"Checkpoint not found: {self.state_path}")
        raw = self.state_path.read_text(encoding="utf-8")
        return StateCheckpoint.model_validate_json(raw)

    def _write_plan_markdown(self, state: StateCheckpoint) -> None:
        plan = state.plan
        lines = [
            f"# Execution Plan — `{plan.run_id}` (v{plan.version})",
            "",
            f"- **Immutable Goal:** {plan.goal}",
            f"- **Mode:** `{state.mode}` | **Status:** `{state.status}` | **Stop Reason:** `{state.stop_reason}`",
            f"- **Progress:** turn={state.turn}, tokens={state.total_tokens}, replans={plan.replan_count}",
            "",
            "## Steps",
        ]
        for s in plan.steps:
            icon = {"done": "[x]", "in_progress": "[-]", "failed": "[!]", "pending": "[ ]"}[s.status]
            lines.append(f"- {icon} **{s.step_id}** `{s.status}`: {s.title}")
            lines.append(f"  - `done_when`: {s.done_when}")
            if s.evidence:
                lines.append(f"  - `evidence`: {s.evidence}")
            if s.failure_reason:
                lines.append(f"  - `failure_reason`: {s.failure_reason}")
        if plan.decisions:
            lines.append("\n## Finalized Decisions")
            lines.extend(f"- {d}" for d in plan.decisions)
        if plan.failed_approaches:
            lines.append("\n## Failed Approaches (Do Not Repeat)")
            lines.extend(f"- {f}" for f in plan.failed_approaches)
        tmp_md = self.state_dir / "plan.md.tmp"
        tmp_md.write_text("\n".join(lines) + "\n", encoding="utf-8")
        os.replace(tmp_md, self.plan_md_path)

    def check_idempotency(
        self,
        state: StateCheckpoint,
        idempotency_key: str,
        request_payload: Any,
    ) -> tuple[str, str]:
        """Returns ('new', req_hash) or ('replay', req_hash); raises on hash conflict."""
        req_hash = canonical_hash(request_payload)
        existing = state.executed_idempotency_keys.get(idempotency_key)
        if existing is None:
            return "new", req_hash
        if existing == req_hash:
            return "replay", req_hash
        raise ValueError(
            f"IDEMPOTENCY_CONFLICT: key '{idempotency_key}' was already used with a different payload."
        )

    def record_idempotency(
        self,
        state: StateCheckpoint,
        idempotency_key: str,
        req_hash: str,
    ) -> None:
        state.executed_idempotency_keys[idempotency_key] = req_hash
        self.save_checkpoint(state)

    def update_step(
        self,
        state: StateCheckpoint,
        *,
        step_id: str,
        status: str,
        evidence: str | None = None,
        failure_reason: str | None = None,
        replan_steps: list[PlanStep] | None = None,
    ) -> TypedPlan:
        """Update a step while keeping plan.goal strictly immutable; supports replanning on failure."""
        matched = False
        for step in state.plan.steps:
            if step.step_id == step_id:
                step.status = status  # type: ignore[assignment]
                if evidence:
                    step.evidence = evidence
                if failure_reason:
                    step.failure_reason = failure_reason
                    entry = f"{step_id}: {failure_reason}"
                    if entry not in state.plan.failed_approaches:
                        state.plan.failed_approaches.append(entry)
                matched = True
                break
        if not matched:
            raise ValueError(f"Unknown step_id '{step_id}' in plan.")

        if replan_steps:
            # Keep completed & failed history, replace remaining pending steps with replanned ones
            preserved = [s for s in state.plan.steps if s.status in ("done", "failed")]
            existing_ids = {s.step_id for s in preserved}
            new_steps = [s for s in replan_steps if s.step_id not in existing_ids]
            state.plan.steps = preserved + new_steps
            state.plan.version += 1
            state.plan.replan_count += 1

        self.save_checkpoint(state)
        return state.plan

    @staticmethod
    def build_resume_brief(state: StateCheckpoint) -> str:
        """Create a compact handoff prompt for a fresh context window (no old chat history)."""
        done_steps = [s for s in state.plan.steps if s.status == "done"]
        pending_steps = [s for s in state.plan.steps if s.status in ("pending", "in_progress")]
        failed_steps = [s for s in state.plan.steps if s.status == "failed"]

        lines = [
            f"RESUMING FROM CHECKPOINT (run_id={state.run_id}, previous_turns={state.turn}).",
            f"IMMUTABLE GOAL: {state.plan.goal}",
            "",
            "ALREADY COMPLETED STEPS (DO NOT REPEAT THESE):",
        ]
        if done_steps:
            for s in done_steps:
                lines.append(f"- {s.step_id} [DONE]: {s.title} | evidence: {s.evidence or 'recorded'}")
        else:
            lines.append("- (none)")

        if failed_steps or state.plan.failed_approaches:
            lines.append("\nFAILED APPROACHES (AVOID REPEATING):")
            for fa in state.plan.failed_approaches:
                lines.append(f"- {fa}")

        lines.append("\nREMAINING STEPS TO EXECUTE NOW:")
        if pending_steps:
            for s in pending_steps:
                lines.append(f"- {s.step_id} [{s.status.upper()}]: {s.title} | done_when: {s.done_when}")
        else:
            lines.append("- Verify completion with run_pytest and report final status.")

        if state.plan.decisions:
            lines.append("\nKEY DECISIONS:")
            for d in state.plan.decisions:
                lines.append(f"- {d}")

        return "\n".join(lines)
