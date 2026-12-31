"""Context Engineering & Budget Manager (A05, AG 05).

Implements all 3 pillars of AG 05:
  1. Stable Prefix hashing (System Prompt + deterministic sorted Tool schemas) for KV-Cache hits.
  2. Stale Tool-Result Clearing in pure Python (0 LLM tokens!) for outputs older than N turns.
  3. Compaction at 70-80% context budget with mandatory goal restatement.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any

from google.genai import types as gtypes

from agent.schemas import StateCheckpoint


def estimate_tokens_from_text(text: str) -> int:
    if not text:
        return 0
    return max(1, len(text) // 4)


def _part_text_size(part: gtypes.Part) -> int:
    size = 0
    if getattr(part, "text", None):
        size += len(part.text)
    fc = getattr(part, "function_call", None)
    if fc:
        size += len(str(fc.name)) + len(json.dumps(fc.args or {}, ensure_ascii=False))
    fr = getattr(part, "function_response", None)
    if fr:
        size += len(str(fr.name)) + len(json.dumps(fr.response or {}, ensure_ascii=False))
    return size


def estimate_contents_tokens(
    system_instruction: str,
    tools_schema_str: str,
    contents: list[gtypes.Content],
) -> int:
    total_chars = len(system_instruction) + len(tools_schema_str)
    for content in contents:
        for part in content.parts or []:
            total_chars += _part_text_size(part)
    return max(1, total_chars // 4)


@dataclass
class ContextStats:
    tokens_before: int
    tokens_after: int
    stale_cleared_count: int
    compacted: bool
    prefix_hash: str
    utilization_ratio: float


class ContextManager:
    """Keeps context lean, cache-friendly, and anchored to the immutable goal."""

    def __init__(
        self,
        *,
        system_instruction: str,
        tools_schema_snapshot: str,
        max_context_tokens: int = 12000,
        compaction_trigger_ratio: float = 0.75,
        keep_recent_turns: int = 3,
    ) -> None:
        self.system_instruction = system_instruction
        self.tools_schema_snapshot = tools_schema_snapshot
        self.max_context_tokens = max_context_tokens
        self.compaction_trigger_ratio = compaction_trigger_ratio
        self.keep_recent_turns = keep_recent_turns
        self.initial_prefix_hash = self.compute_prefix_hash(
            system_instruction, tools_schema_snapshot
        )

    @staticmethod
    def compute_prefix_hash(system_instruction: str, tools_schema_snapshot: str) -> str:
        raw = system_instruction + "\n---TOOLS---\n" + tools_schema_snapshot
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]

    def verify_prefix_stability(
        self, system_instruction: str, tools_schema_snapshot: str
    ) -> bool:
        return (
            self.compute_prefix_hash(system_instruction, tools_schema_snapshot)
            == self.initial_prefix_hash
        )

    def clear_stale_tool_results(
        self, contents: list[gtypes.Content]
    ) -> tuple[list[gtypes.Content], int]:
        """Pure-Python stale tool_result pruning: replaces old large outputs with concise placeholders."""
        # Identify indices of user messages containing function_response parts
        fr_indices: list[int] = []
        for idx, content in enumerate(contents):
            if content.role == "user" and any(
                getattr(p, "function_response", None) for p in (content.parts or [])
            ):
                fr_indices.append(idx)

        if len(fr_indices) <= self.keep_recent_turns:
            return contents, 0

        stale_set = set(fr_indices[: -self.keep_recent_turns])
        cleared_count = 0
        new_contents: list[gtypes.Content] = []

        for idx, content in enumerate(contents):
            if idx not in stale_set:
                new_contents.append(content)
                continue
            new_parts: list[gtypes.Part] = []
            for part in content.parts or []:
                fr = getattr(part, "function_response", None)
                if fr is None:
                    new_parts.append(part)
                    continue
                resp_dict = fr.response if isinstance(fr.response, dict) else {}
                if resp_dict.get("_cleared") is True:
                    new_parts.append(part)
                    continue
                orig_chars = len(json.dumps(resp_dict, ensure_ascii=False))
                if orig_chars > 220:
                    cleared_count += 1
                    placeholder = {
                        "_cleared": True,
                        "ok": resp_dict.get("ok", True),
                        "note": (
                            f"[Cleared stale tool_result for '{fr.name}' ({orig_chars} chars removed). "
                            "Durable facts are preserved in state.json.]"
                        ),
                    }
                    new_parts.append(
                        gtypes.Part.from_function_response(
                            name=fr.name, response=placeholder
                        )
                    )
                else:
                    new_parts.append(part)
            new_contents.append(gtypes.Content(role=content.role, parts=new_parts))

        return new_contents, cleared_count

    def compact_history(
        self,
        contents: list[gtypes.Content],
        state: StateCheckpoint,
    ) -> list[gtypes.Content]:
        """Compress older turns into a structured summary and RESTATE the immutable goal."""
        done_lines = [
            f"- {s.step_id}: {s.title} (evidence: {s.evidence or 'done'})"
            for s in state.plan.steps
            if s.status == "done"
        ]
        pending_lines = [
            f"- {s.step_id}: {s.title} (done_when: {s.done_when})"
            for s in state.plan.steps
            if s.status in ("pending", "in_progress")
        ]
        failed_lines = [f"- {f}" for f in state.plan.failed_approaches]

        summary_text = "\n".join(
            [
                "[CONTEXT COMPACTED AT 75%+ BUDGET]",
                f"RESTATED IMMUTABLE GOAL: {state.plan.goal}",
                f"CURRENT MODE: {state.mode} | TURN: {state.turn}",
                "COMPLETED STEPS:",
                *(done_lines or ["- (none)"]),
                "PENDING STEPS:",
                *(pending_lines or ["- Run final pytest verification and conclude."]),
                "FAILED APPROACHES (DO NOT REPEAT):",
                *(failed_lines or ["- (none)"]),
                "Continue strictly from the remaining steps without repeating completed work.",
            ]
        )

        # Keep compacted goal/summary + the most recent model/user pair so active edits aren't amputated
        compacted: list[gtypes.Content] = [
            gtypes.Content(role="user", parts=[gtypes.Part.from_text(text=summary_text)])
        ]
        if len(contents) >= 3 and contents[-2].role == "model" and contents[-1].role == "user":
            compacted.extend(contents[-2:])
        elif len(contents) >= 2:
            last = contents[-1]
            has_fr = any(getattr(p, "function_response", None) for p in (last.parts or []))
            if last.role == "user" and not has_fr:
                compacted.append(last)
        return compacted

    def manage(
        self,
        contents: list[gtypes.Content],
        state: StateCheckpoint,
    ) -> tuple[list[gtypes.Content], ContextStats]:
        """Run stale clearing first; trigger compaction if still >= 70-80% budget."""
        tokens_before = estimate_contents_tokens(
            self.system_instruction, self.tools_schema_snapshot, contents
        )
        pruned, cleared_count = self.clear_stale_tool_results(contents)
        tokens_mid = estimate_contents_tokens(
            self.system_instruction, self.tools_schema_snapshot, pruned
        )
        compacted = False
        utilization = tokens_mid / max(1, self.max_context_tokens)
        final_contents = pruned
        if utilization >= self.compaction_trigger_ratio:
            final_contents = self.compact_history(pruned, state)
            compacted = True
        tokens_after = estimate_contents_tokens(
            self.system_instruction, self.tools_schema_snapshot, final_contents
        )
        return final_contents, ContextStats(
            tokens_before=tokens_before,
            tokens_after=tokens_after,
            stale_cleared_count=cleared_count,
            compacted=compacted,
            prefix_hash=self.initial_prefix_hash,
            utilization_ratio=round(tokens_after / max(1, self.max_context_tokens), 3),
        )
