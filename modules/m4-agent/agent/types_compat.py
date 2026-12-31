"""Lightweight compatibility shim so offline unit tests run even without google-genai installed."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

try:
    from google.genai import types as gtypes  # type: ignore[import-not-found]
except ImportError:  # pragma: no cover - fallback for minimal grading environments
    @dataclass
    class _FunctionResponse:
        name: str
        response: dict[str, Any]

    @dataclass
    class _FunctionCall:
        name: str
        args: dict[str, Any] = field(default_factory=dict)

    @dataclass
    class _Part:
        text: str | None = None
        function_call: _FunctionCall | None = None
        function_response: _FunctionResponse | None = None

        @classmethod
        def from_text(cls, *, text: str) -> "_Part":
            return cls(text=text)

        @classmethod
        def from_function_response(cls, *, name: str, response: dict[str, Any]) -> "_Part":
            return cls(function_response=_FunctionResponse(name=name, response=response))

    @dataclass
    class _Content:
        role: str
        parts: list[_Part] = field(default_factory=list)

    @dataclass
    class _FunctionDeclaration:
        name: str
        description: str = ""
        parameters_json_schema: dict[str, Any] = field(default_factory=dict)

    @dataclass
    class _Tool:
        function_declarations: list[_FunctionDeclaration] = field(default_factory=list)

    class _FunctionCallingConfigMode:
        AUTO = "AUTO"
        NONE = "NONE"

    class _CompatTypes:
        Content = _Content
        Part = _Part
        FunctionDeclaration = _FunctionDeclaration
        Tool = _Tool
        FunctionCallingConfigMode = _FunctionCallingConfigMode

    gtypes = _CompatTypes()  # type: ignore[assignment]

__all__ = ["gtypes"]
