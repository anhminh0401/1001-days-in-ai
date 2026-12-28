"""Security controls for Module 3: permission policy (allow / ask / deny) & secret redaction.

All authorization decisions and secret redaction happen in deterministic code at the
server/host boundary — never delegated to LLM prompts or untrusted tool annotations.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Literal
from urllib.parse import quote, quote_plus

PolicyDecision = Literal["allow", "ask", "deny"]

DEFAULT_POLICY_PATH = Path(__file__).resolve().parent / "config" / "permissions.json"

ENV_SECRET_KEYS: tuple[str, ...] = (
    "DEMO_API_TOKEN",
    "GEMINI_API_KEY",
    "GEMINI_API_KEY_2",
    "GEMINI_API_KEY_3",
    "GEMINI_API_KEY_4",
    "GEMINI_API_KEY_5",
    "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY",
    "GITHUB_TOKEN",
)

SECRET_REGEX_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"AIza[0-9A-Za-z_-]{20,}"),
    re.compile(r"sk-[A-Za-z0-9_-]{16,}"),
    re.compile(r"ghp_[A-Za-z0-9]{20,}"),
    re.compile(r"(?i)(Bearer\s+)[A-Za-z0-9._~+/=-]{8,}"),
    re.compile(r"(?i)((?:api[_-]?key|api[_-]?token|access[_-]?token|secret|password)\s*[=:]\s*)([^\s\"',;}{]+)"),
)


def collect_env_secrets(extra_secrets: Iterable[str] | None = None) -> list[str]:
    """Read configured secrets from environment variables (never hardcoded)."""
    found: list[str] = []
    for key in ENV_SECRET_KEYS:
        val = os.getenv(key, "").strip()
        if len(val) >= 6 and val not in found:
            found.append(val)
    if extra_secrets:
        for val in extra_secrets:
            clean = str(val).strip()
            if len(clean) >= 6 and clean not in found:
                found.append(clean)
    # Longest first so partial prefixes don't mask longer secrets
    found.sort(key=len, reverse=True)
    return found


def redact_secrets(text: str, extra_secrets: Iterable[str] | None = None) -> str:
    """Replace any configured env secret (raw or URL-encoded) and common token patterns with [REDACTED]."""
    if not text:
        return text

    sanitized = str(text)
    for secret in collect_env_secrets(extra_secrets):
        for variant in {secret, quote(secret, safe=""), quote_plus(secret)}:
            if variant and variant in sanitized:
                sanitized = sanitized.replace(variant, "[REDACTED]")

    # Apply regex patterns preserving label prefix where captured
    sanitized = SECRET_REGEX_PATTERNS[0].sub("[REDACTED]", sanitized)
    sanitized = SECRET_REGEX_PATTERNS[1].sub("[REDACTED]", sanitized)
    sanitized = SECRET_REGEX_PATTERNS[2].sub("[REDACTED]", sanitized)
    sanitized = SECRET_REGEX_PATTERNS[3].sub(r"\1[REDACTED]", sanitized)
    sanitized = SECRET_REGEX_PATTERNS[4].sub(r"\1[REDACTED]", sanitized)
    return sanitized


def redact_object(value: Any, extra_secrets: Iterable[str] | None = None) -> Any:
    """Recursively redact secrets inside dicts, lists, and strings."""
    if isinstance(value, str):
        return redact_secrets(value, extra_secrets)
    if isinstance(value, dict):
        return {str(k): redact_object(v, extra_secrets) for k, v in value.items()}
    if isinstance(value, list):
        return [redact_object(v, extra_secrets) for v in value]
    if isinstance(value, tuple):
        return [redact_object(v, extra_secrets) for v in value]
    return value


@dataclass(frozen=True)
class PolicyEvaluation:
    tool_name: str
    decision: PolicyDecision
    reason: str
    permitted: bool
    error_code: str | None = None


class PermissionPolicy:
    """Loads allow/ask/deny policy from JSON and enforces default-deny rules."""

    def __init__(self, policy_path: Path | None = None) -> None:
        self.policy_path = policy_path or DEFAULT_POLICY_PATH
        raw = json.loads(self.policy_path.read_text(encoding="utf-8"))
        self.version: str = raw.get("policy_version", "1.0.0")
        self.default_decision: PolicyDecision = raw.get("default_decision", "deny")
        self.rules: dict[str, dict[str, Any]] = raw.get("rules", {})

    def decision_for(self, tool_name: str) -> tuple[PolicyDecision, str]:
        rule = self.rules.get(tool_name)
        if not rule:
            return (
                self.default_decision,
                f"Tool '{tool_name}' is not in the allowlist; applying default policy '{self.default_decision}'.",
            )
        return (
            rule.get("decision", self.default_decision),
            rule.get("reason", "Configured policy rule."),
        )

    def evaluate(self, tool_name: str, *, confirmed: bool = False) -> PolicyEvaluation:
        decision, reason = self.decision_for(tool_name)
        if decision == "allow":
            return PolicyEvaluation(
                tool_name=tool_name,
                decision="allow",
                reason=reason,
                permitted=True,
            )
        if decision == "ask":
            if confirmed:
                return PolicyEvaluation(
                    tool_name=tool_name,
                    decision="ask",
                    reason=f"Approved by explicit user/host confirmation. {reason}",
                    permitted=True,
                )
            return PolicyEvaluation(
                tool_name=tool_name,
                decision="ask",
                reason=reason,
                permitted=False,
                error_code="CONFIRMATION_REQUIRED",
            )
        return PolicyEvaluation(
            tool_name=tool_name,
            decision="deny",
            reason=reason,
            permitted=False,
            error_code="PERMISSION_DENIED",
        )
