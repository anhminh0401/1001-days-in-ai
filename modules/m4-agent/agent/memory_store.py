"""Scoped Long-Term Memory Store (AG 08).

Enforces all 5 AG 08 write-path rules in code:
  1. Written explicitly through a tool (`upsert_memory`), never auto-dumped from raw chat.
  2. Strictly scoped per (tenant_id, user_id) -> zero cross-tenant/user leakage.
  3. Updates existing keys in place rather than appending conflicting entries.
  4. Always records `source` and `updated_at` ISO timestamp.
  5. Hard-blocks credentials/secrets/tokens from ever being persisted.
"""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

from agent.guardrails import contains_credential_pattern
from agent.schemas import MemoryRecord

SCOPE_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{2,64}$")


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


class ScopedMemoryStore:
    """File-backed per-(tenant, user) key-value long-term memory with atomic updates."""

    def __init__(self, base_dir: Path) -> None:
        self.base_dir = base_dir
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def _scope_file(self, tenant_id: str, user_id: str) -> Path:
        if not SCOPE_ID_RE.match(tenant_id) or not SCOPE_ID_RE.match(user_id):
            raise ValueError("Invalid tenant_id or user_id format.")
        return self.base_dir / f"{tenant_id}__{user_id}.json"

    def _load_scope(self, tenant_id: str, user_id: str) -> dict[str, dict]:
        path = self._scope_file(tenant_id, user_id)
        if not path.exists():
            return {}
        return json.loads(path.read_text(encoding="utf-8"))

    def _save_scope(self, tenant_id: str, user_id: str, data: dict[str, dict]) -> None:
        path = self._scope_file(tenant_id, user_id)
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, path)

    def upsert(
        self,
        *,
        tenant_id: str,
        user_id: str,
        key: str,
        value: str,
        source: str,
    ) -> dict:
        """Insert or UPDATE an existing memory key; hard-rejects credentials."""
        if contains_credential_pattern(key) or contains_credential_pattern(value):
            raise PermissionError(
                "AG08_CREDENTIAL_BLOCKED: Credentials/secrets must never be stored in long-term memory."
            )
        data = self._load_scope(tenant_id, user_id)
        action = "updated" if key in data else "created"
        record = MemoryRecord(
            key=key,
            value=value,
            scope_tenant=tenant_id,
            scope_user=user_id,
            source=source,
            updated_at=_utc_now(),
        )
        data[key] = record.model_dump()
        self._save_scope(tenant_id, user_id, data)
        return {"action": action, "record": record.model_dump()}

    def read(
        self,
        *,
        tenant_id: str,
        user_id: str,
        key: str | None = None,
    ) -> list[dict]:
        """Read memory strictly within (tenant_id, user_id) scope."""
        data = self._load_scope(tenant_id, user_id)
        if key:
            rec = data.get(key)
            return [rec] if rec else []
        return [data[k] for k in sorted(data.keys())]
