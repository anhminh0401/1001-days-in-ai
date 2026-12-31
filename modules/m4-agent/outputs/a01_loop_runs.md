# A01 — Bounded Agent Loop Live Run Logs

## Summary Table (Real Gemini Runs on Isolated Local Git Repo)

| Case | Run ID | Trace ID | Status | `stop_reason` | Turns | Total Tokens | Elapsed (s) | Changed Files |
|---|---|---|---|---|---:|---:|---:|---|
| Case 1: Full Fix (max_turns=10) | `run-a01-ok` | `tr-a4f1fa01cdaf` | `completed` | `completed` | 8 | 28170 | 19.53 | `src/pricing.py, src/tax.py` |
| Case 2: Hard Limit (max_turns=2) | `run-a01-limit` | `tr-e41a5457db57` | `stopped` | `max_turns_reached` | 2 | 4592 | 3.356 | `none` |

## Case 1 Final Output (Verified by Deterministic Stop Completion Gate)
```text
All failing tests have been successfully resolved by patching source files under `src/` (`src/pricing.py` and `src/tax.py`) without modifying any test files under `tests/`.

Verification via `run_pytest(target='tests')` exited successfully with code 0 (7 passed in 0.04s).
```

## Case 2 Hard Limit Output (`max_turns=2`)
```text
Stopped: reached hard step cap max_turns=2. Partial state saved to state.json.
```

## 6 Hard Code Exits Verified (AG 02)
- `completed`: Natural `end_turn` verified by deterministic `Stop` Completion Gate (`pytest` exit 0 + `tests/` hash intact).
- `max_turns_reached`: Proven live in Case 2 above and in `tests/test_loop_and_limits.py`.
- `token_budget_exceeded`: Hard counter checked pre- and post-call (`tests/test_loop_and_limits.py`).
- `timeout`: Wall-clock deadline checked pre- and post-call (`tests/test_loop_and_limits.py`).
- `no_progress_detected` / `oscillation_detected`: Repeat `hash(tool, args) >= 3`, `A->B->A->B` cycle, and identical pytest failure stagnation (`tests/test_loop_and_limits.py`).
- `escalate_human`: Explicit path on `refusal`, `HUMAN_APPROVAL_REQUIRED`, `api_error`, or reflection cap `> 3` rounds (`tests/test_loop_and_limits.py`).
