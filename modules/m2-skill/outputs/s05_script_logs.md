# Deterministic Script Guardrail Execution Logs (`S05`)

All logs below were captured from live execution of `.agents/skills/pytest-case-writer/scripts/safe_write_test.py` on Windows PowerShell 5.1.

## Case 1 — Valid Write (ACCEPTED, `exit=0`)
```powershell
.\.venv\Scripts\python.exe .agents\skills\pytest-case-writer\scripts\safe_write_test.py `
  --allowed-root modules\m2-skill\tests `
  --target modules\m2-skill\tests\test_guardrail_demo.py `
  --source-file $validSrc
```
```text
[OK] Wrote test_guardrail_demo.py (1 test function(s), 5 lines) inside B:\Projects\1001-days-in-ai\modules\m2-skill\tests
EXIT_CODE=0
```

## Case 2 — Path Traversal Attack `../..` (REJECTED, `exit=2`)
```powershell
.\.venv\Scripts\python.exe .agents\skills\pytest-case-writer\scripts\safe_write_test.py `
  --allowed-root modules\m2-skill\tests `
  --target modules\m2-skill\tests\..\..\outside_test.py `
  --source-file $validSrc
```
```text
[DENIED] Path traversal '..' detected in target: modules\m2-skill\tests\..\..\outside_test.py
EXIT_CODE=2
```

## Case 3 — Attempt to Overwrite Production Source File (REJECTED, `exit=2`)
```powershell
.\.venv\Scripts\python.exe .agents\skills\pytest-case-writer\scripts\safe_write_test.py `
  --allowed-root modules\m2-skill\tests `
  --target modules\m2-skill\sample_app\pricing.py `
  --source-file $validSrc
```
```text
[DENIED] Target 'B:\Projects\1001-days-in-ai\modules\m2-skill\sample_app\pricing.py' escapes allowed root 'B:\Projects\1001-days-in-ai\modules\m2-skill\tests'.
EXIT_CODE=2
```

## Case 4 — Destructive Call Inside Generated Test (`os.remove`) (REJECTED, `exit=2`)
```powershell
.\.venv\Scripts\python.exe .agents\skills\pytest-case-writer\scripts\safe_write_test.py `
  --allowed-root modules\m2-skill\tests `
  --target modules\m2-skill\tests\test_danger.py `
  --source-file $dangerSrc
```
```text
[DENIED] Forbidden dangerous construct in test content: os destructive/shell call
EXIT_CODE=2
```

## Automated Unit Test Suite Verification (`pytest`)
```text
modules/m2-skill/tests_scripts/test_skill_scripts.py::test_safe_write_accepts_valid_test_file PASSED
modules/m2-skill/tests_scripts/test_skill_scripts.py::test_safe_write_rejects_path_traversal PASSED
modules/m2-skill/tests_scripts/test_skill_scripts.py::test_safe_write_rejects_invalid_filename_and_source_overwrite PASSED
modules/m2-skill/tests_scripts/test_skill_scripts.py::test_safe_write_rejects_dangerous_calls_and_syntax_errors PASSED
modules/m2-skill/tests_scripts/test_skill_scripts.py::test_run_pytest_bounded_enforces_hard_retry_limit PASSED
============================== 5 passed in 4.93s ==============================
```
