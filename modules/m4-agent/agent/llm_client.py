"""Unified Gemini LLM Client with Key-Pool Rotation & Layer-1 Transient Retry Only."""

from __future__ import annotations

import os
import random
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover - optional for offline unit tests
    def load_dotenv(*args: Any, **kwargs: Any) -> bool:
        return False

try:
    from google import genai
    from google.genai import types as gtypes
except ImportError:  # pragma: no cover - optional for offline unit tests
    genai = None  # type: ignore[assignment]
    gtypes = None  # type: ignore[assignment]

from agent.guardrails import redact_secrets

REPO_ROOT = Path(__file__).resolve().parents[3]
load_dotenv(REPO_ROOT / ".env")

DEFAULT_MODEL = "gemini-3.5-flash-lite"

StopReason = Literal[
    "tool_use",
    "end_turn",
    "max_tokens",
    "pause_turn",
    "refusal",
    "stop_sequence",
    "api_error",
]


@dataclass
class ToolCallRequest:
    name: str
    args: dict[str, Any]


@dataclass
class LLMResponse:
    stop_reason: StopReason
    text: str = ""
    tool_calls: list[ToolCallRequest] = field(default_factory=list)
    raw_content: gtypes.Content | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    latency_ms: float = 0.0
    error_message: str | None = None


def _extract_finish_reason(resp: gtypes.GenerateContentResponse) -> str:
    if not resp.candidates:
        return "REFUSAL"
    fr = getattr(resp.candidates[0], "finish_reason", None)
    if fr is None:
        return "STOP"
    return str(fr).upper()


class KeyPoolGeminiClient:
    """Rotates across GEMINI_API_KEY and GEMINI_API_KEY_2..5; retries ONLY transient API errors (max 3)."""

    def __init__(
        self,
        model: str = DEFAULT_MODEL,
        max_transient_retries: int = 3,
        backoff_base: float = 0.6,
    ) -> None:
        self.model = model
        self.max_transient_retries = max_transient_retries
        self.backoff_base = backoff_base
        self.keys: list[str] = []
        for var_name in (
            "GEMINI_API_KEY",
            "GEMINI_API_KEY_2",
            "GEMINI_API_KEY_3",
            "GEMINI_API_KEY_4",
            "GEMINI_API_KEY_5",
        ):
            val = os.getenv(var_name, "").strip()
            if val and val not in self.keys:
                self.keys.append(val)
        if not self.keys:
            raise RuntimeError("No GEMINI_API_KEY* found in .env or environment.")
        if genai is None:
            raise RuntimeError("google-genai package is required for live Gemini calls.")
        self.clients = [genai.Client(api_key=k) for k in self.keys]
        self.idx = 0
        self.call_count = 0

    def generate(
        self,
        *,
        system_instruction: str,
        contents: list[Any],
        tools: list[Any] | None,
        mode: Any = None,
        temperature: float = 0.0,
        max_output_tokens: int = 2048,
    ) -> LLMResponse:
        if gtypes is None:
            raise RuntimeError("google-genai package is required for live Gemini calls.")
        if mode is None:
            mode = gtypes.FunctionCallingConfigMode.AUTO
        t0 = time.perf_counter()
        last_err: Exception | None = None
        # Layer 1 API retry only (never stacked with tool retries): up to max_transient_retries + key rotation
        max_attempts = max(self.max_transient_retries + 1, len(self.clients) + 1)

        for attempt in range(max_attempts):
            client = self.clients[self.idx % len(self.clients)]
            try:
                tool_config = None
                if tools:
                    tool_config = gtypes.ToolConfig(
                        function_calling_config=gtypes.FunctionCallingConfig(mode=mode)
                    )
                resp = client.models.generate_content(
                    model=self.model,
                    contents=contents,
                    config=gtypes.GenerateContentConfig(
                        system_instruction=system_instruction,
                        temperature=temperature,
                        max_output_tokens=max_output_tokens,
                        tools=tools,
                        tool_config=tool_config,
                    ),
                )
                self.call_count += 1
                self.idx += 1
                latency_ms = (time.perf_counter() - t0) * 1000.0
                return self._parse_response(resp, latency_ms)
            except Exception as exc:
                last_err = exc
                msg = str(exc)
                is_transient = any(
                    tok in msg
                    for tok in (
                        "429",
                        "RESOURCE_EXHAUSTED",
                        "503",
                        "UNAVAILABLE",
                        "500",
                        "timed out",
                        "Timeout",
                    )
                )
                self.idx += 1
                if not is_transient or attempt >= max_attempts - 1:
                    latency_ms = (time.perf_counter() - t0) * 1000.0
                    return LLMResponse(
                        stop_reason="api_error",
                        latency_ms=latency_ms,
                        error_message=redact_secrets(f"{type(exc).__name__}: {msg}"),
                    )
                jitter = random.uniform(0.05, 0.35)
                sleep_s = min(6.0, self.backoff_base * (2 ** min(attempt, 3)) + jitter)
                time.sleep(sleep_s)

        latency_ms = (time.perf_counter() - t0) * 1000.0
        return LLMResponse(
            stop_reason="api_error",
            latency_ms=latency_ms,
            error_message=redact_secrets(str(last_err)),
        )

    @staticmethod
    def _parse_response(
        resp: gtypes.GenerateContentResponse, latency_ms: float
    ) -> LLMResponse:
        usage = getattr(resp, "usage_metadata", None)
        in_tok = int(getattr(usage, "prompt_token_count", 0) or 0)
        out_tok = int(getattr(usage, "candidates_token_count", 0) or 0)
        tot_tok = int(getattr(usage, "total_token_count", 0) or (in_tok + out_tok))

        finish = _extract_finish_reason(resp)
        raw_content = resp.candidates[0].content if resp.candidates else None
        tool_calls: list[ToolCallRequest] = []
        text_chunks: list[str] = []

        if raw_content and raw_content.parts:
            for part in raw_content.parts:
                fc = getattr(part, "function_call", None)
                if fc:
                    tool_calls.append(
                        ToolCallRequest(
                            name=str(fc.name),
                            args=dict(fc.args) if fc.args else {},
                        )
                    )
                elif getattr(part, "text", None):
                    text_chunks.append(part.text)

        text = "\n".join(text_chunks).strip()

        # Explicit stop_reason mapping (A01)
        if any(tok in finish for tok in ("SAFETY", "PROHIBITED", "RECITATION", "BLOCKLIST", "REFUSAL")):
            stop_reason: StopReason = "refusal"
        elif "MAX_TOKENS" in finish:
            stop_reason = "max_tokens"
        elif tool_calls:
            stop_reason = "tool_use"
        else:
            stop_reason = "end_turn"

        return LLMResponse(
            stop_reason=stop_reason,
            text=text,
            tool_calls=tool_calls,
            raw_content=raw_content,
            input_tokens=in_tok,
            output_tokens=out_tok,
            total_tokens=tot_tok,
            latency_ms=latency_ms,
        )
