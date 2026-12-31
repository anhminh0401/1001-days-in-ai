# A04 — Agent Runtime, Least-Privilege Tool Belt & Plan vs Execute Mode

## 1. Autonomy Level & Why Agent Beats Fixed Workflow (AG 01)
- **Autonomy Level:** `L2` — Bounded Execution with Human-in-the-Loop (HITL)
- **Rationale:** CI test failures are open-ended troubleshooting tasks: root causes can span arbitrary files, edge cases, or multi-module interactions. A fixed workflow cannot know ahead of time which files to read, how many edit-verify iterations are needed, or whether an initial hypothesis will fail and require replanning. An L2 bounded agent dynamically inspects logs, reads only relevant code, proposes targeted patches, and runs pytest to verify — while hard harness guardrails block dangerous commands, protect tests/.env, and require human approval for irreversible actions.

## 2. Raw Loop vs Ready-Made Harness Choice
- **Choice:** `custom_raw_loop`
- **Why:** Direct control over KV-cache prefix stability, stale tool-result clearing, explicit stop_reason branches, deterministic PreToolUse/Stop hooks, atomic checkpoints, and zero heavy framework dependencies on Windows.

## 3. Minimal Tool Belt Rationale (Read-Only by Default)
| Tool | Access | `plan` Mode | `execute` Mode | Status | Reason |
|---|---|---|---|---|---|
| `list_files` | read-only | `allow` | `allow` | **KEPT** | Just-in-time discovery of repo paths without loading file contents upfront; automatically hides .env and .git. |
| `read_file` | read-only | `allow` | `allow` | **KEPT** | Line-bounded file inspection so agent reads only relevant slices instead of dumping whole files. |
| `run_pytest` | read-only (test runner) | `allow` | `allow` | **KEPT** | Deterministic verifier running fixed `python -m pytest` (no shell=True), preventing arbitrary command injection. |
| `analyze_ci_log` | read-only (subagent) | `allow` | `allow` | **KEPT** | Delegates 500+ line CI logs to isolated Log-Investigator subagent so noise never pollutes main context. |
| `update_plan` | state-file only | `allow` | `allow` | **KEPT** | Persists typed plan steps, done_when evidence, and replanning updates to external state.json. |
| `read_memory` | read-only (scoped) | `allow` | `allow` | **KEPT** | Reads durable per-(tenant, user) repo facts without cross-tenant exposure. |
| `edit_file` | write (scoped src/) | `deny` | `allow (src/ only)` | **KEPT (RESTRICTED)** | Scoped exact-text patch with idempotency_key + deterministic read-back check; blocked in plan mode & on tests/.env. |
| `upsert_memory` | write (scoped) | `deny` | `allow (no secrets)` | **KEPT (RESTRICTED)** | Updates (not appends) durable facts with source+date; hard-blocks credentials. |
| `git_commit` | mutating (HITL) | `deny` | `ask (HITL)` | **GATED (HITL)** | State-changing repo action requiring explicit human approval + idempotency key. |
| `run_shell_command` | arbitrary shell | `deny` | `deny` | **REMOVED / HARD-DENIED** | Unbounded blast radius (rm -rf, exfiltration, command injection); replaced by narrow run_pytest + read_file. |
| `delete_file` | destructive | `deny` | `deny` | **REMOVED / HARD-DENIED** | Irreversible destructive action not required for bug fixing; hard-denied by policy and path hook. |

## 4. Live Proof: `edit_file` Hard-Blocked in `plan` Mode
- Run ID: `run-a04-plan` | Trace ID: `tr-b52f9850b0c6` | Status: `completed` | Turns: `3`
- Disk integrity check (`src/pricing.py` unchanged): **`True`**
```json
{
  "trace_id": "tr-b52f9850b0c6",
  "span_id": "sp-9ba0bc73",
  "run_id": "run-a04-plan",
  "timestamp": "2026-12-31T08:37:31+00:00",
  "turn": 2,
  "event_type": "tool_call",
  "prompt_version": "m4-v1.0",
  "model_id": "gemini-3.5-flash-lite",
  "tool_name": "edit_file",
  "args": {
    "path": "src/pricing.py",
    "new_text": "    effective_discount = discount_pct + 5.0 if is_vip else discount_pct",
    "old_text": "    effective_discount = discount_pct - 5.0 if is_vip else discount_pct",
    "step_id": "S1"
  },
  "result_size_bytes": 164,
  "latency_ms": 0.86,
  "input_tokens": 0,
  "output_tokens": 0,
  "total_tokens": 0,
  "stop_reason": null,
  "error_type": "PERMISSION_DENIED",
  "failure_class": null,
  "details": {
    "ok": false,
    "hook": "mode_permission_policy"
  }
}
```
