"""Versioned prompt template loader with strict variable rendering, XML escaping, and SHA-256 hashing."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

ROOT = Path(__file__).resolve().parent.parent
PROMPTS_DIR = ROOT / "prompts"

PLACEHOLDER_RE = re.compile(r"\{\{\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*\}\}")
TICKET_TAG_RE = re.compile(r"<\s*/?\s*ticket\b[^>]*>", flags=re.IGNORECASE)


@dataclass(frozen=True)
class RenderedPrompt:
    template_id: str
    version: str
    sha256_hash: str
    system_prompt: str
    user_prompt: str


def escape_user_ticket(raw_ticket: str) -> str:
    """Escape spoofed XML delimiter tags and angle brackets so user data cannot break out of <ticket>."""
    escaped = TICKET_TAG_RE.sub(lambda m: m.group(0).replace("<", "&lt;").replace(">", "&gt;"), raw_ticket)
    escaped = escaped.replace("<", "&lt;").replace(">", "&gt;")
    return escaped.strip()


def _strict_render(template_text: str, variables: Mapping[str, str]) -> str:
    """Render {{var}} strictly; raises KeyError if any placeholder variable is missing."""
    required_vars = set(PLACEHOLDER_RE.findall(template_text))
    missing = [var for var in sorted(required_vars) if var not in variables]
    if missing:
        raise KeyError(f"Missing required prompt template variable(s): {', '.join(missing)}")

    def _replace(match: re.Match[str]) -> str:
        name = match.group(1)
        val = variables[name]
        if not isinstance(val, str):
            raise TypeError(f"Template variable '{name}' must be str, got {type(val).__name__}")
        return val

    return PLACEHOLDER_RE.sub(_replace, template_text)


def load_and_render_prompt(
    template_name: str,
    raw_ticket: str,
    prompts_dir: Path = PROMPTS_DIR,
) -> RenderedPrompt:
    """Load versioned template file, strictly render variables with escaped user input, and compute hash."""
    path = prompts_dir / f"{template_name}.txt"
    if not path.exists():
        raise FileNotFoundError(f"Prompt template not found: {path}")

    raw_file = path.read_text(encoding="utf-8")
    file_hash = hashlib.sha256(raw_file.encode("utf-8")).hexdigest()[:16]

    meta: dict[str, str] = {}
    body = raw_file
    if raw_file.startswith("---"):
        parts = raw_file.split("---", 2)
        if len(parts) == 3:
            for line in parts[1].splitlines():
                if ":" in line:
                    k, v = line.split(":", 1)
                    meta[k.strip()] = v.strip()
            body = parts[2].strip()

    template_id = meta.get("template_id")
    version = meta.get("version")
    if not template_id or not version:
        raise ValueError(f"Template {path.name} is missing required metadata 'template_id' or 'version'.")

    if "===USER_TURN===" not in body:
        raise ValueError(f"Template {path.name} must separate system and user turns with '===USER_TURN==='.")

    system_template, user_template = body.split("===USER_TURN===", 1)
    safe_ticket = escape_user_ticket(raw_ticket)

    rendered_system = _strict_render(system_template.strip(), {})
    rendered_user = _strict_render(user_template.strip(), {"ticket": safe_ticket})

    return RenderedPrompt(
        template_id=template_id,
        version=version,
        sha256_hash=file_hash,
        system_prompt=rendered_system,
        user_prompt=rendered_user,
    )
