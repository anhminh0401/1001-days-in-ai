"""Real Gemini LLM client with Structured Outputs, Least Privilege (no tools), and bounded validation retry."""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Literal

from pydantic import ValidationError

from app.prompt_loader import RenderedPrompt
from app.schemas import TriageOutput

ROOT = Path(__file__).resolve().parent.parent
TRACES_PATH = ROOT / "outputs" / "call_traces.jsonl"
MAX_VALIDATION_RETRIES = 2

ThinkingMode = Literal["off", "low", "medium"]


@dataclass
class LLMCallResult:
    output: TriageOutput
    model_name: str
    attempts: int
    latency_ms: int
    raw_responses: list[str]
    validation_errors: list[str]


class ValidationRetryExhaustedError(RuntimeError):
    """Raised visibly when the model fails schema validation after bounded retries."""

    def __init__(self, message: str, raw_responses: list[str], validation_errors: list[str]) -> None:
        super().__init__(message)
        self.raw_responses = raw_responses
        self.validation_errors = validation_errors


def _load_env() -> None:
    try:
        from dotenv import load_dotenv

        load_dotenv(ROOT / ".env")
        load_dotenv(ROOT.parent.parent / ".env")
    except ImportError:
        pass


def _build_thinking_config(types_mod: Any, model_name: str, thinking_mode: ThinkingMode) -> Any:
    """Use thinking_budget for Gemini 2.5 series and thinking_level for Gemini 3+ series (never both)."""
    lower = model_name.lower()
    if "2.5" in lower:
        budget_map = {"off": 0, "low": 512, "medium": 2048}
        return types_mod.ThinkingConfig(thinking_budget=budget_map[thinking_mode])
    if "3." in lower or "3-" in lower:
        level_map = {"off": "minimal", "low": "low", "medium": "medium"}
        return types_mod.ThinkingConfig(thinking_level=level_map[thinking_mode])
    return None


def _log_trace(entry: dict[str, Any], trace_path: Path = TRACES_PATH) -> None:
    trace_path.parent.mkdir(parents=True, exist_ok=True)
    with trace_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")


def _default_gemini_caller(
    model_name: str,
    system_prompt: str,
    user_prompt: str,
    thinking_mode: ThinkingMode,
) -> str:
    _load_env()
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key or api_key == "your_gemini_api_key_here":
        raise RuntimeError(
            "Missing GEMINI_API_KEY. Copy .env.example to .env and set your free Google AI Studio API key."
        )

    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)
    thinking_cfg = _build_thinking_config(types, model_name, thinking_mode)

    config_kwargs: dict[str, Any] = {
        "system_instruction": system_prompt,
        "response_mime_type": "application/json",
        "response_json_schema": TriageOutput.model_json_schema(),
        "temperature": 0.0,
    }
    if thinking_cfg is not None:
        config_kwargs["thinking_config"] = thinking_cfg

    config = types.GenerateContentConfig(**config_kwargs)
    backoff_schedule = (2.0, 4.0, 8.0, 15.0)
    last_exc: Exception | None = None
    for attempt_idx in range(len(backoff_schedule) + 1):
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=user_prompt,
                config=config,
            )
            if not response.text:
                raise ValueError("Gemini returned an empty text response.")
            return response.text
        except Exception as exc:
            last_exc = exc
            msg = str(exc)
            is_transient = any(code in msg for code in ("503", "UNAVAILABLE", "429", "RESOURCE_EXHAUSTED", "500"))
            if not is_transient or attempt_idx >= len(backoff_schedule):
                raise
            wait_sec = backoff_schedule[attempt_idx]
            print(f"   [RETRY-TRANSPORT] Transient API error ({msg[:60]}...), waiting {wait_sec:.0f}s...")
            time.sleep(wait_sec)
    assert last_exc is not None
    raise last_exc


def run_triage_with_retries(
    rendered: RenderedPrompt,
    model_name: str | None = None,
    thinking_mode: ThinkingMode = "off",
    raw_caller: Callable[[str, str, str, ThinkingMode], str] | None = None,
    trace_path: Path = TRACES_PATH,
) -> LLMCallResult:
    """Call LLM and strictly validate with Pydantic; on schema error, retry at most twice with exact error feedback."""
    _load_env()
    resolved_model = model_name or os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite"
    caller = raw_caller or _default_gemini_caller

    raw_responses: list[str] = []
    validation_errors: list[str] = []
    current_user_prompt = rendered.user_prompt
    started = time.perf_counter()

    for attempt in range(1, MAX_VALIDATION_RETRIES + 2):
        raw_text = caller(resolved_model, rendered.system_prompt, current_user_prompt, thinking_mode)
        raw_responses.append(raw_text)
        try:
            parsed = TriageOutput.model_validate_json(raw_text)
            latency_ms = int((time.perf_counter() - started) * 1000)
            _log_trace(
                {
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "template_id": rendered.template_id,
                    "prompt_version": rendered.version,
                    "prompt_hash": rendered.sha256_hash,
                    "model_name": resolved_model,
                    "thinking_mode": thinking_mode,
                    "attempts": attempt,
                    "latency_ms": latency_ms,
                    "status": "valid",
                    "extraction_status": parsed.extraction_status,
                },
                trace_path=trace_path,
            )
            return LLMCallResult(
                output=parsed,
                model_name=resolved_model,
                attempts=attempt,
                latency_ms=latency_ms,
                raw_responses=raw_responses,
                validation_errors=validation_errors,
            )
        except (ValidationError, ValueError) as exc:
            err_msg = str(exc)
            validation_errors.append(err_msg)
            if attempt > MAX_VALIDATION_RETRIES:
                latency_ms = int((time.perf_counter() - started) * 1000)
                _log_trace(
                    {
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                        "template_id": rendered.template_id,
                        "prompt_version": rendered.version,
                        "prompt_hash": rendered.sha256_hash,
                        "model_name": resolved_model,
                        "thinking_mode": thinking_mode,
                        "attempts": attempt,
                        "latency_ms": latency_ms,
                        "status": "failed_validation",
                        "errors": validation_errors,
                    },
                    trace_path=trace_path,
                )
                raise ValidationRetryExhaustedError(
                    f"Output failed schema validation after {attempt} attempts (max {MAX_VALIDATION_RETRIES} retries).",
                    raw_responses=raw_responses,
                    validation_errors=validation_errors,
                ) from exc

            current_user_prompt = (
                f"{rendered.user_prompt}\n\n"
                f"<validation_feedback>\n"
                f"Your previous JSON output failed strict schema validation with this exact error:\n"
                f"{err_msg}\n"
                f"Fix only the schema or business-rule violation while keeping strictly grounded in the <ticket> content.\n"
                f"</validation_feedback>"
            )

    raise AssertionError("Unreachable retry loop state")
