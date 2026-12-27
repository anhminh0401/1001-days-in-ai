"""Unit tests verifying deterministic guardrails in pytest-case-writer scripts (S05 + S06)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
SCRIPTS_DIR = REPO_ROOT / ".agents" / "skills" / "pytest-case-writer" / "scripts"
SAFE_WRITE = SCRIPTS_DIR / "safe_write_test.py"
RUN_BOUNDED = SCRIPTS_DIR / "run_pytest_bounded.py"


def test_safe_write_accepts_valid_test_file(tmp_path: Path) -> None:
    allowed = tmp_path / "tests"
    allowed.mkdir()
    src = tmp_path / "candidate.py"
    src.write_text("def test_ok():\n    assert 1 + 1 == 2\n", encoding="utf-8")
    target = allowed / "test_sample.py"

    proc = subprocess.run(
        [sys.executable, str(SAFE_WRITE), "--allowed-root", str(allowed), "--target", str(target), "--source-file", str(src)],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0
    assert "[OK]" in proc.stdout
    assert target.exists()


def test_safe_write_rejects_path_traversal(tmp_path: Path) -> None:
    allowed = tmp_path / "tests"
    allowed.mkdir()
    src = tmp_path / "candidate.py"
    src.write_text("def test_ok():\n    assert True\n", encoding="utf-8")
    escaped_target = str(allowed / ".." / "outside_test.py")

    proc = subprocess.run(
        [sys.executable, str(SAFE_WRITE), "--allowed-root", str(allowed), "--target", escaped_target, "--source-file", str(src)],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 2
    assert "[DENIED]" in proc.stderr
    assert not (tmp_path / "outside_test.py").exists()


def test_safe_write_rejects_invalid_filename_and_source_overwrite(tmp_path: Path) -> None:
    allowed = tmp_path / "tests"
    allowed.mkdir()
    src = tmp_path / "candidate.py"
    src.write_text("def test_ok():\n    assert True\n", encoding="utf-8")
    target = allowed / "pricing.py"

    proc = subprocess.run(
        [sys.executable, str(SAFE_WRITE), "--allowed-root", str(allowed), "--target", str(target), "--source-file", str(src)],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 2
    assert "must match" in proc.stderr


def test_safe_write_rejects_dangerous_calls_and_syntax_errors(tmp_path: Path) -> None:
    allowed = tmp_path / "tests"
    allowed.mkdir()

    bad_ops = tmp_path / "danger.py"
    bad_ops.write_text("import os\ndef test_bad():\n    os.remove('pricing.py')\n", encoding="utf-8")
    proc1 = subprocess.run(
        [sys.executable, str(SAFE_WRITE), "--allowed-root", str(allowed), "--target", str(allowed / "test_danger.py"), "--source-file", str(bad_ops)],
        capture_output=True,
        text=True,
    )
    assert proc1.returncode == 2
    assert "Forbidden dangerous construct" in proc1.stderr

    bad_syntax = tmp_path / "broken.py"
    bad_syntax.write_text("def test_broken(:\n    assert True\n", encoding="utf-8")
    proc2 = subprocess.run(
        [sys.executable, str(SAFE_WRITE), "--allowed-root", str(allowed), "--target", str(allowed / "test_broken.py"), "--source-file", str(bad_syntax)],
        capture_output=True,
        text=True,
    )
    assert proc2.returncode == 2
    assert "Invalid Python syntax" in proc2.stderr


def test_run_pytest_bounded_enforces_hard_retry_limit(tmp_path: Path) -> None:
    allowed = tmp_path / "tests"
    allowed.mkdir()
    failing_test = allowed / "test_always_fail.py"
    failing_test.write_text("def test_fail():\n    assert 1 == 2\n", encoding="utf-8")
    state_file = tmp_path / "state.json"

    codes = []
    outputs = []
    for _ in range(4):
        proc = subprocess.run(
            [
                sys.executable,
                str(RUN_BOUNDED),
                "--allowed-root",
                str(allowed),
                "--test-file",
                str(failing_test),
                "--session-id",
                "unit-retry-check",
                "--max-retries",
                "2",
                "--state-file",
                str(state_file),
            ],
            capture_output=True,
            text=True,
        )
        codes.append(proc.returncode)
        outputs.append(proc.stderr)

    # 1 initial run + 2 retries fail with code 1; 4th attempt is hard-blocked with code 3
    assert codes == [1, 1, 1, 3]
    assert "RETRY_LIMIT_EXCEEDED" in outputs[3]
