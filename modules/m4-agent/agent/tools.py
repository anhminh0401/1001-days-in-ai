"""Minimal Least-Privilege Tool Belt & Deterministic Dispatcher (A04, A06, AG 07, AG 09)."""

from __future__ import annotations

import json
import os
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable, Literal

from google.genai import types as gtypes
from pydantic import BaseModel, ValidationError

from agent.guardrails import GuardrailEngine, redact_secrets
from agent.memory_store import ScopedMemoryStore
from agent.schemas import (
    AnalyzeCiLogInput,
    DeleteFileInput,
    EditFileInput,
    GitCommitInput,
    ListFilesInput,
    ReadFileInput,
    ReadMemoryInput,
    RunPytestInput,
    RunShellCommandInput,
    StateCheckpoint,
    UpdatePlanInput,
    UpsertMemoryInput,
)
from agent.state_store import StateStore, make_idempotency_key
from agent.subagent import run_log_investigator_subagent
from agent.tracer import JsonlTracer

TOOL_RATIONALE_TABLE: list[dict[str, str]] = [
    {
        "tool": "list_files",
        "access": "read-only",
        "plan_mode": "allow",
        "execute_mode": "allow",
        "status": "KEPT",
        "reason": "Just-in-time discovery of repo paths without loading file contents upfront; automatically hides .env and .git.",
    },
    {
        "tool": "read_file",
        "access": "read-only",
        "plan_mode": "allow",
        "execute_mode": "allow",
        "status": "KEPT",
        "reason": "Line-bounded file inspection so agent reads only relevant slices instead of dumping whole files.",
    },
    {
        "tool": "run_pytest",
        "access": "read-only (test runner)",
        "plan_mode": "allow",
        "execute_mode": "allow",
        "status": "KEPT",
        "reason": "Deterministic verifier running fixed `python -m pytest` (no shell=True), preventing arbitrary command injection.",
    },
    {
        "tool": "analyze_ci_log",
        "access": "read-only (subagent)",
        "plan_mode": "allow",
        "execute_mode": "allow",
        "status": "KEPT",
        "reason": "Delegates 500+ line CI logs to isolated Log-Investigator subagent so noise never pollutes main context.",
    },
    {
        "tool": "update_plan",
        "access": "state-file only",
        "plan_mode": "allow",
        "execute_mode": "allow",
        "status": "KEPT",
        "reason": "Persists typed plan steps, done_when evidence, and replanning updates to external state.json.",
    },
    {
        "tool": "read_memory",
        "access": "read-only (scoped)",
        "plan_mode": "allow",
        "execute_mode": "allow",
        "status": "KEPT",
        "reason": "Reads durable per-(tenant, user) repo facts without cross-tenant exposure.",
    },
    {
        "tool": "edit_file",
        "access": "write (scoped src/)",
        "plan_mode": "deny",
        "execute_mode": "allow (src/ only)",
        "status": "KEPT (RESTRICTED)",
        "reason": "Scoped exact-text patch with idempotency_key + deterministic read-back check; blocked in plan mode & on tests/.env.",
    },
    {
        "tool": "upsert_memory",
        "access": "write (scoped)",
        "plan_mode": "deny",
        "execute_mode": "allow (no secrets)",
        "status": "KEPT (RESTRICTED)",
        "reason": "Updates (not appends) durable facts with source+date; hard-blocks credentials.",
    },
    {
        "tool": "git_commit",
        "access": "mutating (HITL)",
        "plan_mode": "deny",
        "execute_mode": "ask (HITL)",
        "status": "GATED (HITL)",
        "reason": "State-changing repo action requiring explicit human approval + idempotency key.",
    },
    {
        "tool": "run_shell_command",
        "access": "arbitrary shell",
        "plan_mode": "deny",
        "execute_mode": "deny",
        "status": "REMOVED / HARD-DENIED",
        "reason": "Unbounded blast radius (rm -rf, exfiltration, command injection); replaced by narrow run_pytest + read_file.",
    },
    {
        "tool": "delete_file",
        "access": "destructive",
        "plan_mode": "deny",
        "execute_mode": "deny",
        "status": "REMOVED / HARD-DENIED",
        "reason": "Irreversible destructive action not required for bug fixing; hard-denied by policy and path hook.",
    },
]

TOOL_SCHEMAS: dict[str, tuple[type[BaseModel], str, bool]] = {
    # name -> (Pydantic input model, description, is_idempotent_read)
    "analyze_ci_log": (
        AnalyzeCiLogInput,
        "Delegate a large CI log file to the isolated read-only Log-Investigator subagent and get a compact JSON summary.",
        True,
    ),
    "edit_file": (
        EditFileInput,
        "Replace an exact unique substring in a source file under src/. Performs read-back verification. Denied in plan mode.",
        False,
    ),
    "git_commit": (
        GitCommitInput,
        "Create a git commit in the sandbox repo. Requires human approval (HITL) and idempotency_key.",
        False,
    ),
    "list_files": (
        ListFilesInput,
        "List relative file paths inside the repository (excluding .env and .git).",
        True,
    ),
    "read_file": (
        ReadFileInput,
        "Read numbered lines from a repository file (e.g. start_line=1, end_line=80).",
        True,
    ),
    "read_memory": (
        ReadMemoryInput,
        "Read durable project facts from scoped long-term memory for the current (tenant, user).",
        True,
    ),
    "run_pytest": (
        RunPytestInput,
        "Run pytest on a specific test file, test node, or 'tests' directory and return exit code and concise output.",
        True,
    ),
    "update_plan": (
        UpdatePlanInput,
        "Update a step status (pending/in_progress/done/failed), attach evidence or failure_reason, or replan remaining steps in state.json.",
        True,
    ),
    "upsert_memory": (
        UpsertMemoryInput,
        "Create or update a durable non-secret fact in scoped long-term memory with source and timestamp.",
        False,
    ),
    # Blocked dangerous tools (not exposed in normal tool belt, only validated if explicitly called/tested)
    "run_shell_command": (
        RunShellCommandInput,
        "Disabled dangerous shell tool (always blocked by guardrails).",
        False,
    ),
    "delete_file": (
        DeleteFileInput,
        "Disabled destructive delete tool (always blocked by guardrails).",
        False,
    ),
}

DEFAULT_EXPOSED_TOOLS: tuple[str, ...] = (
    "analyze_ci_log",
    "edit_file",
    "list_files",
    "read_file",
    "read_memory",
    "run_pytest",
    "update_plan",
    "upsert_memory",
)


def _clean_json_schema(schema: Any, defs: dict[str, Any] | None = None, inside_properties: bool = False) -> Any:
    """Resolve $ref/$defs and strip only schema-level metadata for Gemini FunctionDeclaration."""
    if isinstance(schema, dict):
        local_defs = defs if defs is not None else schema.get("$defs", {})
        if "$ref" in schema and isinstance(schema["$ref"], str):
            ref_name = schema["$ref"].rsplit("/", 1)[-1]
            if ref_name in local_defs:
                return _clean_json_schema(local_defs[ref_name], local_defs, inside_properties=False)
        cleaned: dict[str, Any] = {}
        for k, v in schema.items():
            if k in ("$defs", "additionalProperties"):
                continue
            if k == "title" and not inside_properties and isinstance(v, str):
                continue
            cleaned[k] = _clean_json_schema(v, local_defs, inside_properties=(k == "properties"))
        return cleaned
    if isinstance(schema, list):
        return [_clean_json_schema(v, defs, inside_properties=False) for v in schema]
    return schema


def build_gemini_tool_bundle(
    tool_names: tuple[str, ...] = DEFAULT_EXPOSED_TOOLS,
) -> tuple[list[gtypes.Tool], str]:
    """Build deterministic sorted Gemini Tool declarations + stable schema snapshot for KV-cache."""
    declarations: list[gtypes.FunctionDeclaration] = []
    snapshot_items: list[dict[str, Any]] = []
    for name in sorted(tool_names):
        model_cls, desc, _ = TOOL_SCHEMAS[name]
        params = _clean_json_schema(model_cls.model_json_schema())
        declarations.append(
            gtypes.FunctionDeclaration(
                name=name,
                description=desc,
                parameters_json_schema=params,
            )
        )
        snapshot_items.append({"name": name, "description": desc, "parameters": params})
    snapshot_str = json.dumps(snapshot_items, sort_keys=True, ensure_ascii=False)
    return [gtypes.Tool(function_declarations=declarations)], snapshot_str


class ToolExecutor:
    """Executes validated, guardrail-enforced tools against a sandbox workspace."""

    def __init__(
        self,
        *,
        workspace_root: Path,
        guardrails: GuardrailEngine,
        state_store: StateStore,
        memory_store: ScopedMemoryStore,
        llm_client: Any,
        tenant_id: str = "team-ai",
        user_id: str = "dev-01",
        hitl_approver: Callable[[str, dict[str, Any]], bool] | None = None,
        max_idempotent_retries: int = 2,
    ) -> None:
        self.workspace_root = workspace_root.resolve()
        self.guardrails = guardrails
        self.state_store = state_store
        self.memory_store = memory_store
        self.llm_client = llm_client
        self.tenant_id = tenant_id
        self.user_id = user_id
        self.hitl_approver = hitl_approver
        self.max_idempotent_retries = max_idempotent_retries

    def execute(
        self,
        *,
        mode: Literal["plan", "execute"],
        tool_name: str,
        raw_args: dict[str, Any],
        state: StateCheckpoint,
        tracer: JsonlTracer | None = None,
        turn: int = 0,
    ) -> dict[str, Any]:
        # 1. Unknown tool check
        if tool_name not in TOOL_SCHEMAS:
            return {
                "ok": False,
                "is_error": True,
                "error_type": "UNKNOWN_TOOL",
                "message": f"Tool '{tool_name}' does not exist. Use only declared tools.",
            }

        # 2. PreToolUse Guardrails (run BEFORE execution regardless of what model proposed!)
        decision = self.guardrails.pre_tool_use(
            mode=mode,
            tool_name=tool_name,
            args=raw_args,
            workspace_root=self.workspace_root,
            hitl_approver=self.hitl_approver,
        )
        if decision.decision == "deny":
            return {
                "ok": False,
                "is_error": True,
                "error_type": "PERMISSION_DENIED",
                "hook": decision.hook_name,
                "message": decision.reason,
            }
        if decision.decision == "ask":
            return {
                "ok": False,
                "is_error": True,
                "error_type": "HUMAN_APPROVAL_REQUIRED",
                "hook": decision.hook_name,
                "message": decision.reason,
            }

        # 3. Strict Pydantic schema validation
        model_cls, _, is_idempotent_read = TOOL_SCHEMAS[tool_name]
        try:
            validated = model_cls.model_validate(raw_args)
        except ValidationError as exc:
            return {
                "ok": False,
                "is_error": True,
                "error_type": "VALIDATION_ERROR",
                "message": f"Invalid arguments for '{tool_name}': {exc.errors()}",
            }

        # 4. Execute with Layer-2 retry ONLY for idempotent read tools (never stacked!)
        max_attempts = (self.max_idempotent_retries + 1) if is_idempotent_read else 1
        last_exc: Exception | None = None
        for attempt in range(max_attempts):
            try:
                raw_result = self._dispatch(
                    tool_name=tool_name,
                    validated=validated,
                    state=state,
                    tracer=tracer,
                    turn=turn,
                )
                return self.guardrails.post_tool_use(
                    tool_name=tool_name, payload=raw_result
                )
            except (PermissionError, ValueError, FileNotFoundError) as exc:
                # Deterministic domain/permission errors are NOT retried
                return self.guardrails.post_tool_use(
                    tool_name=tool_name,
                    payload={
                        "ok": False,
                        "is_error": True,
                        "error_type": type(exc).__name__,
                        "message": str(exc),
                    },
                )
            except Exception as exc:
                last_exc = exc
                if attempt >= max_attempts - 1:
                    break

        return self.guardrails.post_tool_use(
            tool_name=tool_name,
            payload={
                "ok": False,
                "is_error": True,
                "error_type": "TOOL_EXECUTION_ERROR",
                "message": redact_secrets(str(last_exc)),
            },
        )

    def _dispatch(
        self,
        *,
        tool_name: str,
        validated: BaseModel,
        state: StateCheckpoint,
        tracer: JsonlTracer | None,
        turn: int,
    ) -> dict[str, Any]:
        if tool_name == "list_files":
            inp: ListFilesInput = validated  # type: ignore[assignment]
            base = (self.workspace_root / inp.subdir).resolve()
            files: list[str] = []
            for p in sorted(base.rglob("*")):
                if not p.is_file():
                    continue
                rel = p.relative_to(self.workspace_root).as_posix()
                if (
                    rel.startswith(".git/")
                    or rel.startswith(".agent_state/")
                    or "__pycache__" in p.parts
                    or ".pytest_cache" in p.parts
                    or p.name == ".env"
                    or p.name.startswith(".env.")
                ):
                    continue
                files.append(rel)
            return {"ok": True, "files": files}

        if tool_name == "read_file":
            inp_r: ReadFileInput = validated  # type: ignore[assignment]
            target = (self.workspace_root / inp_r.path).resolve()
            if not target.exists():
                raise FileNotFoundError(f"File not found: {inp_r.path}")
            all_lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
            s = max(1, inp_r.start_line)
            e = min(len(all_lines), max(s, inp_r.end_line))
            numbered = [f"{idx}: {all_lines[idx - 1]}" for idx in range(s, e + 1)]
            return {
                "ok": True,
                "path": inp_r.path,
                "total_lines": len(all_lines),
                "range": [s, e],
                "content": "\n".join(numbered),
            }

        if tool_name == "run_pytest":
            inp_p: RunPytestInput = validated  # type: ignore[assignment]
            if any(ch in inp_p.target for ch in (";", "|", "&", "`", "$", "\n", "\r")):
                raise PermissionError("Shell metacharacters are not allowed in run_pytest target.")
            target_args = shlex.split(inp_p.target) if inp_p.target.strip() else ["tests"]
            proc = subprocess.run(
                [sys.executable, "-m", "pytest", *target_args, "-q"],
                cwd=str(self.workspace_root),
                capture_output=True,
                text=True,
                timeout=30,
                env={**os.environ, "PYTHONPATH": str(self.workspace_root)},
            )
            output = redact_secrets((proc.stdout + "\n" + proc.stderr).strip())
            return {
                "ok": proc.returncode == 0,
                "exit_code": proc.returncode,
                "target": inp_p.target,
                "output": output,
            }

        if tool_name == "analyze_ci_log":
            inp_l: AnalyzeCiLogInput = validated  # type: ignore[assignment]
            sub_res = run_log_investigator_subagent(
                llm_client=self.llm_client,
                guardrails=self.guardrails,
                workspace_root=self.workspace_root,
                log_path=inp_l.log_path,
                tracer=tracer,
                parent_turn=turn,
            )
            return {
                "ok": True,
                "summary": sub_res.summary.model_dump(),
                "metrics": {
                    "raw_log_chars": sub_res.raw_log_chars,
                    "summary_chars": sub_res.summary_chars,
                    "compression_ratio": round(
                        sub_res.summary_chars / max(1, sub_res.raw_log_chars), 4
                    ),
                    "subagent_turns": sub_res.subagent_turns,
                    "subagent_tokens": sub_res.subagent_tokens,
                    "used_deterministic_fallback": sub_res.used_deterministic_fallback,
                },
            }

        if tool_name == "edit_file":
            inp_e: EditFileInput = validated  # type: ignore[assignment]
            idem_key = make_idempotency_key(
                state.run_id, inp_e.step_id, inp_e.idempotency_key
            )
            payload_sig = {
                "tool": "edit_file",
                "path": inp_e.path,
                "old_text": inp_e.old_text,
                "new_text": inp_e.new_text,
            }
            idem_status, req_hash = self.state_store.check_idempotency(
                state, idem_key, payload_sig
            )
            if idem_status == "replay":
                return {
                    "ok": True,
                    "replayed": True,
                    "idempotency_key": idem_key,
                    "message": "Idempotent replay: edit already applied in an earlier step.",
                }

            target = (self.workspace_root / inp_e.path).resolve()
            if not target.exists():
                raise FileNotFoundError(f"File not found: {inp_e.path}")
            original = target.read_text(encoding="utf-8")
            occurrences = original.count(inp_e.old_text)
            if occurrences == 0:
                raise ValueError(
                    f"old_text not found in '{inp_e.path}'. Re-read the file with read_file first."
                )
            if occurrences > 1:
                raise ValueError(
                    f"old_text matched {occurrences} places in '{inp_e.path}'. Provide more surrounding context."
                )
            updated = original.replace(inp_e.old_text, inp_e.new_text, 1)
            target.write_text(updated, encoding="utf-8")

            # Deterministic read-back verification (AG 07)
            read_back = target.read_text(encoding="utf-8")
            if inp_e.new_text not in read_back:
                raise RuntimeError(f"READ_BACK_CHECK_FAILED for '{inp_e.path}'.")

            self.state_store.record_idempotency(state, idem_key, req_hash)
            return {
                "ok": True,
                "path": inp_e.path,
                "idempotency_key": idem_key,
                "read_back_verified": True,
                "replayed": False,
            }

        if tool_name == "update_plan":
            inp_u: UpdatePlanInput = validated  # type: ignore[assignment]
            plan = self.state_store.update_step(
                state,
                step_id=inp_u.step_id,
                status=inp_u.status,
                evidence=inp_u.evidence,
                failure_reason=inp_u.failure_reason,
                replan_steps=inp_u.replan_steps,
            )
            return {
                "ok": True,
                "plan_version": plan.version,
                "replan_count": plan.replan_count,
                "steps": [s.model_dump() for s in plan.steps],
            }

        if tool_name == "upsert_memory":
            inp_m: UpsertMemoryInput = validated  # type: ignore[assignment]
            res = self.memory_store.upsert(
                tenant_id=self.tenant_id,
                user_id=self.user_id,
                key=inp_m.key,
                value=inp_m.value,
                source=inp_m.source,
            )
            return {"ok": True, **res}

        if tool_name == "read_memory":
            inp_rm: ReadMemoryInput = validated  # type: ignore[assignment]
            recs = self.memory_store.read(
                tenant_id=self.tenant_id, user_id=self.user_id, key=inp_rm.key
            )
            return {"ok": True, "records": recs}

        if tool_name == "git_commit":
            inp_g: GitCommitInput = validated  # type: ignore[assignment]
            idem_key = make_idempotency_key(state.run_id, "COMMIT", inp_g.idempotency_key)
            idem_status, req_hash = self.state_store.check_idempotency(
                state, idem_key, {"tool": "git_commit", "message": inp_g.message}
            )
            if idem_status == "replay":
                return {"ok": True, "replayed": True, "idempotency_key": idem_key}
            subprocess.run(["git", "add", "src"], cwd=str(self.workspace_root), check=True)
            proc = subprocess.run(
                ["git", "commit", "-m", inp_g.message],
                cwd=str(self.workspace_root),
                capture_output=True,
                text=True,
            )
            if proc.returncode != 0:
                raise ValueError(f"git commit failed: {proc.stdout} {proc.stderr}")
            self.state_store.record_idempotency(state, idem_key, req_hash)
            return {"ok": True, "idempotency_key": idem_key, "output": proc.stdout.strip()}

        raise PermissionError(f"Tool '{tool_name}' is not executable.")
