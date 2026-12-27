"""Deterministic bounded pytest runner with hard retry counter (S05 + S06 — Low Freedom).

Exit codes:
  0 -> pytest passed within allowed attempts
  1 -> pytest ran and failed (caller may inspect stdout and fix test if attempts remain)
  2 -> guardrail validation failed (invalid path, traversal, missing file)
  3 -> RETRY_LIMIT_EXCEEDED (hard stop enforced in code; pytest NOT executed)
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

VALID_TEST_FILENAME_RE = re.compile(r"^test_[a-z0-9_]+\.py$")


def default_state_file(session_id: str) -> Path:
    safe_id = re.sub(r"[^a-zA-Z0-9_-]", "_", session_id)
    return Path(tempfile.gettempdir()) / f"pytest_case_writer_state_{safe_id}.json"


def run_bounded(
    allowed_root: Path,
    test_file: Path,
    session_id: str,
    max_retries: int,
    pythonpath: Path | None = None,
    state_file: Path | None = None,
) -> tuple[int, str]:
    if max_retries < 0 or max_retries > 5:
        return 2, f"[DENIED] max_retries must be between 0 and 5 (got {max_retries})."

    if ".." in test_file.parts:
        return 2, f"[DENIED] Path traversal '..' detected in test_file: {test_file}"

    resolved_root = allowed_root.resolve()
    resolved_file = test_file.resolve()

    try:
        resolved_file.relative_to(resolved_root)
    except ValueError:
        return 2, f"[DENIED] Test file '{resolved_file}' is outside allowed root '{resolved_root}'."

    if not VALID_TEST_FILENAME_RE.match(resolved_file.name):
        return 2, f"[DENIED] Test filename '{resolved_file.name}' must match '^test_[a-z0-9_]+\\.py$'."

    if not resolved_file.exists():
        return 2, f"[DENIED] Test file does not exist: {resolved_file}"

    state_path = state_file or default_state_file(session_id)
    state = {"session_id": session_id, "attempts": 0, "max_attempts": 1 + max_retries}
    if state_path.exists():
        try:
            loaded = json.loads(state_path.read_text(encoding="utf-8"))
            state["attempts"] = int(loaded.get("attempts", 0))
        except (ValueError, OSError):
            state["attempts"] = 0

    max_attempts = 1 + max_retries
    if state["attempts"] >= max_attempts:
        return (
            3,
            f"[STOPPED] RETRY_LIMIT_EXCEEDED: session '{session_id}' already used "
            f"{state['attempts']}/{max_attempts} runs (max_retries={max_retries}). "
            "Stop automatic fixing and escalate to human with last pytest log.",
        )

    state["attempts"] += 1
    state["max_attempts"] = max_attempts
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(json.dumps(state, indent=2), encoding="utf-8")

    env = os.environ.copy()
    if pythonpath is not None:
        env["PYTHONPATH"] = str(pythonpath.resolve()) + os.pathsep + env.get("PYTHONPATH", "")

    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", str(resolved_file)],
        capture_output=True,
        text=True,
        env=env,
        cwd=str(pythonpath.resolve() if pythonpath else resolved_root.parent),
    )

    header = f"[RUN {state['attempts']}/{max_attempts} | session={session_id} | exit={proc.returncode}]"
    output = "\n".join(part for part in [header, proc.stdout.strip(), proc.stderr.strip()] if part)
    return (0 if proc.returncode == 0 else 1), output


def main() -> int:
    parser = argparse.ArgumentParser(description="Run pytest with path guardrails and a hard retry limit.")
    parser.add_argument("--allowed-root", required=True, help="Allowed tests directory.")
    parser.add_argument("--test-file", required=True, help="Target pytest file inside allowed-root.")
    parser.add_argument("--session-id", required=True, help="Session identifier for bounded retry counting.")
    parser.add_argument("--max-retries", type=int, default=2, help="Max fix retries after initial run (default: 2).")
    parser.add_argument("--pythonpath", default=None, help="Optional module root added to PYTHONPATH.")
    parser.add_argument("--state-file", default=None, help="Optional explicit JSON state file path.")
    args = parser.parse_args()

    code, message = run_bounded(
        allowed_root=Path(args.allowed_root),
        test_file=Path(args.test_file),
        session_id=args.session_id,
        max_retries=args.max_retries,
        pythonpath=Path(args.pythonpath) if args.pythonpath else None,
        state_file=Path(args.state_file) if args.state_file else None,
    )
    print(message, file=sys.stdout if code == 0 else sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
