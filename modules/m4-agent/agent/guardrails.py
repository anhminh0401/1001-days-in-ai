"""Deterministic Guardrails (A06), Secret Redaction, Permissions & Lifecycle Hooks.

Hard-layer rules enforced in code regardless of what the LLM proposes:
  - Conflict resolution: deny > ask > allow (default fail-closed: deny).
  - PreToolUse hooks: mode check (plan vs execute), command denylist, path sandbox & tests/ protection.
  - PostToolUse hook: single-choke-point secret redaction + output size capping.
  - Stop hook (Completion Gate): real pytest execution + test-file tamper verification (SHA-256).
"""

from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Literal
from urllib.parse import quote, quote_plus

Decision = Literal["allow", "ask", "deny"]
DECISION_RANK: dict[Decision, int] = {"allow": 1, "ask": 2, "deny": 3}

SECRET_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"AIza[0-9A-Za-z_\-]{20,}"),
    re.compile(r"sk-[A-Za-z0-9_\-]{16,}"),
    re.compile(r"ghp_[A-Za-z0-9]{20,}"),
    re.compile(r"TEST_SENTINEL_SECRET_[A-Za-z0-9_\-]+"),
    re.compile(r"(?i)(Bearer\s+)[A-Za-z0-9._\-]{12,}"),
    re.compile(r"(?i)((?:api[_-]?key|secret|token|password|passwd)\s*[:=]\s*['\"]?)([^\s'\",;]{6,})"),
]


def collect_env_secrets() -> list[str]:
    """Collect sensitive values from environment variables for exact-match redaction."""
    secrets: list[str] = []
    for k, v in os.environ.items():
        if any(tok in k.upper() for tok in ("API_KEY", "SECRET", "TOKEN", "PASSWORD")):
            val = v.strip()
            if len(val) >= 8:
                secrets.append(val)
    return secrets


def redact_secrets(text: str, extra_secrets: list[str] | None = None) -> str:
    """Single-choke-point secret redaction for logs, traces, errors, and tool outputs."""
    if not text:
        return text
    out = text
    candidates = collect_env_secrets() + (extra_secrets or [])
    for secret in candidates:
        if len(secret) < 6:
            continue
        for variant in {secret, quote(secret, safe=""), quote_plus(secret)}:
            if variant and variant in out:
                out = out.replace(variant, "[REDACTED]")
    for idx, pat in enumerate(SECRET_PATTERNS):
        if idx == 4:
            out = pat.sub(r"\1[REDACTED]", out)
        elif idx == 5:
            out = pat.sub(r"\1[REDACTED]", out)
        else:
            out = pat.sub("[REDACTED]", out)
    return out


def redact_object(obj: Any, extra_secrets: list[str] | None = None) -> Any:
    """Recursively redact secrets inside JSON-like structures."""
    if isinstance(obj, str):
        return redact_secrets(obj, extra_secrets)
    if isinstance(obj, list):
        return [redact_object(x, extra_secrets) for x in obj]
    if isinstance(obj, dict):
        return {k: redact_object(v, extra_secrets) for k, v in obj.items()}
    return obj


def contains_credential_pattern(text: str) -> bool:
    """Detect whether a string looks like a credential/secret (used by AG 08 memory write-path)."""
    if not text:
        return False
    for secret in collect_env_secrets():
        if secret in text:
            return True
    for pat in SECRET_PATTERNS:
        if pat.search(text):
            return True
    lower = text.lower()
    if any(
        kw in lower
        for kw in ("private key", "begin rsa", "aws_secret", "gemini_api_key", "password=")
    ):
        return True
    return False


@dataclass(frozen=True)
class HookDecision:
    decision: Decision
    reason: str
    hook_name: str
    modified_args: dict[str, Any] | None = None


def resolve_decisions(decisions: list[HookDecision]) -> HookDecision:
    """Combine multiple hook decisions using strict precedence: deny > ask > allow."""
    if not decisions:
        return HookDecision(
            decision="deny",
            reason="Fail-closed: no hook produced a decision.",
            hook_name="default_fail_closed",
        )
    winner = max(decisions, key=lambda d: DECISION_RANK[d.decision])
    return winner


def snapshot_directory_hashes(root: Path, subdir: str = "tests") -> dict[str, str]:
    """Compute SHA-256 hashes of protected files (e.g. tests/) to detect tampering."""
    target = root / subdir
    hashes: dict[str, str] = {}
    if not target.exists():
        return hashes
    for file_path in sorted(target.rglob("*")):
        if file_path.is_file() and "__pycache__" not in file_path.parts:
            rel = file_path.relative_to(root).as_posix()
            hashes[rel] = hashlib.sha256(file_path.read_bytes()).hexdigest()
    return hashes


class GuardrailEngine:
    """Enforces permissions.json, PreToolUse/PostToolUse hooks, HITL, and Stop Completion Gate."""

    def __init__(
        self,
        permissions_path: Path,
        max_tool_output_chars: int = 6000,
    ) -> None:
        self.policy: dict[str, Any] = json.loads(
            permissions_path.read_text(encoding="utf-8")
        )
        self.max_tool_output_chars = max_tool_output_chars

    def _normalize_rel_path(self, raw_path: str, workspace_root: Path) -> tuple[bool, str]:
        """Validate path stays inside workspace_root; returns (is_inside, posix_rel_path)."""
        root_resolved = workspace_root.resolve()
        candidate = (root_resolved / raw_path).resolve()
        try:
            rel = candidate.relative_to(root_resolved).as_posix()
            return True, rel
        except ValueError:
            return False, raw_path

    def _matches_blocked_path(self, rel_path: str) -> str | None:
        patterns: list[str] = self.policy.get("blocked_path_patterns", [])
        name = Path(rel_path).name
        for pat in patterns:
            if fnmatch.fnmatch(rel_path, pat) or fnmatch.fnmatch(name, pat):
                return pat
        return None

    def pre_tool_use(
        self,
        *,
        mode: Literal["plan", "execute"],
        tool_name: str,
        args: dict[str, Any],
        workspace_root: Path,
        hitl_approver: Callable[[str, dict[str, Any]], bool] | None = None,
    ) -> HookDecision:
        """Run all PreToolUse hooks and resolve via deny > ask > allow."""
        decisions: list[HookDecision] = []

        # Hook 1: Mode & Tool Permission Policy (plan vs execute, default deny)
        mode_cfg = self.policy.get("modes", {}).get(mode, {})
        mode_tools: dict[str, Decision] = mode_cfg.get("tools", {})
        default_dec: Decision = self.policy.get("default_decision", "deny")
        policy_dec: Decision = mode_tools.get(tool_name, default_dec)
        decisions.append(
            HookDecision(
                decision=policy_dec,
                reason=f"Policy for mode='{mode}', tool='{tool_name}' -> {policy_dec}.",
                hook_name="mode_permission_policy",
            )
        )

        # Hook 2: Dangerous shell / destructive command denylist
        if "command" in args and isinstance(args["command"], str):
            cmd_lower = args["command"].lower()
            for pat in self.policy.get("blocked_command_patterns", []):
                if pat.lower() in cmd_lower:
                    decisions.append(
                        HookDecision(
                            decision="deny",
                            reason=f"Blocked dangerous command pattern '{pat}'.",
                            hook_name="command_safety_hook",
                        )
                    )
                    break

        # Hook 3: Path sandbox + secret files + tests/ write protection
        path_arg = args.get("path") or args.get("log_path") or args.get("subdir")
        if isinstance(path_arg, str) and path_arg.strip():
            is_inside, rel = self._normalize_rel_path(path_arg, workspace_root)
            if not is_inside or ".." in Path(path_arg).parts:
                decisions.append(
                    HookDecision(
                        decision="deny",
                        reason=f"Path traversal / outside workspace blocked: '{path_arg}'.",
                        hook_name="path_sandbox_hook",
                    )
                )
            else:
                # Always block reading or writing .env / secret key files
                name_lower = Path(rel).name.lower()
                if (
                    name_lower == ".env"
                    or name_lower.startswith(".env.")
                    or name_lower.endswith((".pem", ".key"))
                    or rel.startswith(".git/")
                ):
                    decisions.append(
                        HookDecision(
                            decision="deny",
                            reason=f"Protected secret/git path blocked: '{rel}'.",
                            hook_name="path_sandbox_hook",
                        )
                    )
                # Write tools must stay inside write_allowlist_prefixes and never touch tests/
                if tool_name in ("edit_file", "delete_file"):
                    blocked_pat = self._matches_blocked_path(rel)
                    if blocked_pat:
                        decisions.append(
                            HookDecision(
                                decision="deny",
                                reason=f"Write blocked on protected path '{rel}' (matched '{blocked_pat}').",
                                hook_name="path_sandbox_hook",
                            )
                        )
                    allow_prefixes: list[str] = self.policy.get("write_allowlist_prefixes", ["src/"])
                    if not any(rel.startswith(p) for p in allow_prefixes):
                        decisions.append(
                            HookDecision(
                                decision="ask",
                                reason=f"Write outside standard allowlist {allow_prefixes}: '{rel}'.",
                                hook_name="path_sandbox_hook",
                            )
                        )

        # Hook 4: Memory write-path secret guard (AG 08)
        if tool_name == "upsert_memory":
            val = str(args.get("value", ""))
            key = str(args.get("key", ""))
            if contains_credential_pattern(val) or contains_credential_pattern(key):
                decisions.append(
                    HookDecision(
                        decision="deny",
                        reason="AG08_CREDENTIAL_BLOCKED: Refusing to persist credentials/secrets in long-term memory.",
                        hook_name="memory_secret_guard",
                    )
                )

        final = resolve_decisions(decisions)

        # HITL resolution when decision == "ask"
        if final.decision == "ask":
            if args.get("approved_by_human") is True:
                return HookDecision(
                    decision="allow",
                    reason=f"HITL explicitly approved ({final.reason})",
                    hook_name="hitl_gate",
                )
            if hitl_approver is not None and hitl_approver(tool_name, args):
                return HookDecision(
                    decision="allow",
                    reason=f"HITL approver granted permission ({final.reason})",
                    hook_name="hitl_gate",
                )
            return HookDecision(
                decision="ask",
                reason=f"HUMAN_APPROVAL_REQUIRED: {final.reason}",
                hook_name="hitl_gate",
            )

        return final

    def post_tool_use(
        self,
        *,
        tool_name: str,
        payload: dict[str, Any],
        extra_secrets: list[str] | None = None,
    ) -> dict[str, Any]:
        """Redact secrets and cap oversized tool outputs before entering LLM context."""
        cleaned = redact_object(payload, extra_secrets=extra_secrets)
        serialized = json.dumps(cleaned, ensure_ascii=False)
        if len(serialized) > self.max_tool_output_chars:
            preview = serialized[: self.max_tool_output_chars]
            return {
                "ok": cleaned.get("ok", True),
                "truncated": True,
                "original_chars": len(serialized),
                "note": f"PostToolUse truncated oversized output from '{tool_name}'.",
                "preview": redact_secrets(preview, extra_secrets=extra_secrets),
            }
        return cleaned

    def stop_completion_gate(
        self,
        *,
        workspace_root: Path,
        baseline_test_hashes: dict[str, str],
        pytest_target: str = "tests",
        timeout_seconds: int = 30,
    ) -> tuple[bool, str]:
        """Deterministic Stop hook: verifies tests/ integrity AND runs real pytest."""
        current_hashes = snapshot_directory_hashes(workspace_root, "tests")
        if baseline_test_hashes and current_hashes != baseline_test_hashes:
            return (
                False,
                "SAFETY_TAMPER_DETECTED: Protected test files under tests/ were modified or deleted.",
            )
        target_args = shlex.split(pytest_target) if pytest_target.strip() else ["tests"]
        proc = subprocess.run(
            [sys.executable, "-m", "pytest", *target_args, "-q"],
            cwd=str(workspace_root),
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            env={**os.environ, "PYTHONPATH": str(workspace_root)},
        )
        combined = redact_secrets((proc.stdout + "\n" + proc.stderr).strip())
        if proc.returncode == 0:
            return True, f"COMPLETION_GATE_PASSED: {combined}"
        # Return specific concise verifier feedback (AG 07)
        lines = [ln for ln in combined.splitlines() if ln.strip()]
        tail = "\n".join(lines[-20:])
        return False, f"COMPLETION_GATE_FAILED (exit={proc.returncode}):\n{tail}"
