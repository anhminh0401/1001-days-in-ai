# Bounded Feedback Loop Execution Logs (`S06`)

All logs below come from live runs of `.agents/skills/pytest-case-writer/scripts/safe_write_test.py` and `.agents/skills/pytest-case-writer/scripts/run_pytest_bounded.py` against `modules/m2-skill/sample_app/pricing.py`.

---

## Scenario A — Real `FAIL -> FIX -> PASS` Loop (Resolved Within `max_retries = 2`)

1. **Attempt 1 (deliberate test expectation error: expected `600_000.0` instead of capped `500_000.0`):**
   ```text
   [OK] Wrote test_feedback_loop.py (3 test function(s), 12 lines) inside B:\Projects\1001-days-in-ai\modules\m2-skill\tests
   [RUN 1/3 | session=demo-s06-fix | exit=1]
   .F.                                                                      [100%]
   ================================== FAILURES ===================================
   ________________________ test_member_discount_vip_cap _________________________
       def test_member_discount_vip_cap():
           # Deliberate wrong expectation in attempt 1 (forgot 500_000 cap -> expected 600_000)
   >       assert calculate_member_discount(4_000_000, "vip") == 600_000.0
   E       AssertionError: assert 500000.0 == 600000.0
   E        +  where 500000.0 = calculate_member_discount(4000000, 'vip')
   tests\test_feedback_loop.py:9: AssertionError
   FAILED tests/test_feedback_loop.py::test_member_discount_vip_cap - AssertionError
   1 failed, 2 passed in 0.14s
   EXIT_CODE=1
   ```
2. **Decision Point 2 Evaluation:** Traceback confirms `calculate_member_discount` enforces `MAX_MEMBER_DISCOUNT = 500_000.0` as designed; fault is in the test assertion (not a bug in `pricing.py`). Safe to fix the test file and retry (`1/2` retries used).
3. **Attempt 2 (fixed assertion written via `safe_write_test.py`, re-run via `run_pytest_bounded.py`):**
   ```text
   [OK] Wrote test_feedback_loop.py (3 test function(s), 12 lines) inside B:\Projects\1001-days-in-ai\modules\m2-skill\tests
   [RUN 2/3 | session=demo-s06-fix | exit=0]
   ...                                                                      [100%]
   3 passed in 0.04s
   EXIT_CODE=0
   ```

---

## Scenario B — Hard Stop When Hitting `max_retries = 2` (`EXIT_CODE = 3`)

Demonstrates that retry bounding is enforced as a **hard deterministic counter** in `scripts/run_pytest_bounded.py`, not just a soft instruction in `SKILL.md`:

```text
--- ATTEMPT 1 ---
[RUN 1/3 | session=demo-s06-limit | exit=1]
FAILED tests/test_limit_demo.py::test_unresolved_mismatch - assert 1 == 2
EXIT_CODE=1

--- ATTEMPT 2 ---
[RUN 2/3 | session=demo-s06-limit | exit=1]
FAILED tests/test_limit_demo.py::test_unresolved_mismatch - assert 1 == 2
EXIT_CODE=1

--- ATTEMPT 3 ---
[RUN 3/3 | session=demo-s06-limit | exit=1]
FAILED tests/test_limit_demo.py::test_unresolved_mismatch - assert 1 == 2
EXIT_CODE=1

--- ATTEMPT 4 (HARD BLOCKED — pytest NOT executed) ---
[STOPPED] RETRY_LIMIT_EXCEEDED: session 'demo-s06-limit' already used 3/3 runs (max_retries=2). Stop automatic fixing and escalate to human with last pytest log.
EXIT_CODE=3
```

---

## Soft vs Hard Constraint Boundary (Explicitly Documented for `S06`)
- **Soft constraint (prompt layer):** Writing `max_retries = 2` inside `SKILL.md` alone does not guarantee the LLM stops retrying if the harness gives unrestricted shell access.
- **Hard constraint (script layer):** `scripts/run_pytest_bounded.py` persists attempt counts per `--session-id` and refuses execution with `exit code 3` after `1 + max_retries` runs. *(Remaining limit: if an unconstrained agent invents a brand-new `--session-id` or bypasses the script via raw shell, only a runtime hook / `allowed-tools` restriction at the harness layer can block that completely.)*
