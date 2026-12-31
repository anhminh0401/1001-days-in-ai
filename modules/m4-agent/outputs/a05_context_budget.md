# A05 — Context Engineering Budget & Scoped Long-Term Memory (AG 05, AG 08)

- **Run ID:** `run-a05-ctx` | **Status:** `stopped` | **Turns:** 10 | **KV-Cache Prefix Stable Across All Turns:** **`True`**

## 1. Per-Turn Context Token Measurement (Before vs After Clearing / Compaction)
| Turn | Est. Tokens Before | Est. Tokens After | Saved Tokens | Stale Tool Results Cleared | Compacted (75%+) | Prefix Hash (KV-Cache) |
|---:|---:|---:|---:|---:|---|---|
| 1 | 1503 | 1503 | 0 | 0 | `False` | `e55ae1f40e35aa3c` |
| 2 | 2520 | 2520 | 0 | 0 | `False` | `e55ae1f40e35aa3c` |
| 3 | 2562 | 2562 | 0 | 0 | `False` | `e55ae1f40e35aa3c` |
| 4 | 3150 | 2181 | 969 | 1 | `False` | `e55ae1f40e35aa3c` |
| 5 | 2677 | 2677 | 0 | 0 | `False` | `e55ae1f40e35aa3c` |
| 6 | 3052 | 2576 | 476 | 2 | `False` | `e55ae1f40e35aa3c` |
| 7 | 3069 | 2632 | 437 | 1 | `False` | `e55ae1f40e35aa3c` |
| 8 | 3221 | 2184 | 1037 | 1 | `True` | `e55ae1f40e35aa3c` |
| 9 | 2514 | 2514 | 0 | 0 | `False` | `e55ae1f40e35aa3c` |
| 10 | 2919 | 2443 | 476 | 2 | `False` | `e55ae1f40e35aa3c` |

## 2. Scoped Long-Term Memory Snapshot (`AG 08`)
- Records for `(team-ai, dev-01)` (updated in-place, never duplicated): `[{"key": "pricing_test_cmd", "value": "pytest tests/test_pricing.py -q", "scope_tenant": "team-ai", "scope_user": "dev-01", "source": "run-a05-ctx-verified", "updated_at": "2026-12-31T08:37:53+00:00"}]`
- Records visible to `(team-other, dev-01)` (tenant isolation): `[]`
- Credential write-path rejection: `AG08_CREDENTIAL_BLOCKED: Credentials/secrets must never be stored in long-term memory.`
