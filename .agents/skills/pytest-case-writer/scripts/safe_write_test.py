"""Deterministic guardrail script for safely writing pytest files (S05 — Low Freedom).

Hard checks enforced in code (never relying on prompt instructions alone):
  1. Rejects path traversal ('..') and any target resolving outside --allowed-root.
  2. Enforces test filename regex: ^test_[a-z0-9_]+\\.py$.
  3. Rejects writing into source directories (e.g., sample_app, app, src).
  4. Validates Python syntax with ast.parse() before touching disk.
  5. Blocks dangerous destructive calls inside generated test code (os.remove, shutil.rmtree, subprocess, etc.).
  6. Prints concise stdout only (Progressive Disclosure Tier-3 friendly).
"""

from __future__ import annotations

import argparse
import ast
import re
import sys
from pathlib import Path

VALID_TEST_FILENAME_RE = re.compile(r"^test_[a-z0-9_]+\.py$")
FORBIDDEN_DIR_SEGMENTS = {"sample_app", "app", "src", ".git", ".agents"}
FORBIDDEN_CODE_PATTERNS = [
    (r"\bos\.(remove|unlink|rmdir|system)\b", "os destructive/shell call"),
    (r"\bshutil\.rmtree\b", "shutil.rmtree call"),
    (r"\bsubprocess\.", "subprocess execution inside unit test"),
    (r"\bPath\([^)]*\)\.unlink\b", "Path.unlink call"),
]


def validate_and_write(allowed_root: Path, target: Path, content: str, allow_overwrite: bool = True) -> tuple[bool, str]:
    raw_target_str = str(target)
    if ".." in Path(raw_target_str).parts:
        return False, f"[DENIED] Path traversal '..' detected in target: {raw_target_str}"

    resolved_root = allowed_root.resolve()
    resolved_target = target.resolve()

    try:
        resolved_target.relative_to(resolved_root)
    except ValueError:
        return False, f"[DENIED] Target '{resolved_target}' escapes allowed root '{resolved_root}'."

    if not VALID_TEST_FILENAME_RE.match(resolved_target.name):
        return (
            False,
            f"[DENIED] Filename '{resolved_target.name}' must match '^test_[a-z0-9_]+\\.py$'.",
        )

    rel_parts = set(resolved_target.relative_to(resolved_root).parts[:-1])
    bad_segments = rel_parts.intersection(FORBIDDEN_DIR_SEGMENTS)
    if bad_segments:
        return False, f"[DENIED] Forbidden directory segment(s) in target path: {sorted(bad_segments)}"

    if resolved_target.exists() and not allow_overwrite:
        return False, f"[DENIED] Target already exists and overwrite is disabled: {resolved_target}"

    for pattern, label in FORBIDDEN_CODE_PATTERNS:
        if re.search(pattern, content):
            return False, f"[DENIED] Forbidden dangerous construct in test content: {label}"

    try:
        tree = ast.parse(content)
    except SyntaxError as exc:
        return False, f"[DENIED] Invalid Python syntax (line {exc.lineno}): {exc.msg}"

    test_funcs = [
        node.name
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")
    ]
    if not test_funcs:
        return False, "[DENIED] File contains zero 'test_*' functions."

    resolved_target.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = resolved_target.with_suffix(".py.tmp")
    tmp_path.write_text(content.rstrip() + "\n", encoding="utf-8")
    tmp_path.replace(resolved_target)

    return True, (
        f"[OK] Wrote {resolved_target.name} ({len(test_funcs)} test function(s), "
        f"{len(content.splitlines())} lines) inside {resolved_root}"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Safely validate and write a pytest file inside an allowed tests root.")
    parser.add_argument("--allowed-root", required=True, help="Directory under which test files are permitted.")
    parser.add_argument("--target", required=True, help="Destination test file path.")
    parser.add_argument("--source-file", required=True, help="Path to file containing candidate Python test code.")
    parser.add_argument("--no-overwrite", action="store_true", help="Fail if destination file already exists.")
    args = parser.parse_args()

    source_path = Path(args.source_file)
    if not source_path.exists():
        print(f"[DENIED] Source file not found: {source_path}", file=sys.stderr)
        return 2

    content = source_path.read_text(encoding="utf-8-sig")
    ok, message = validate_and_write(
        allowed_root=Path(args.allowed_root),
        target=Path(args.target),
        content=content,
        allow_overwrite=not args.no_overwrite,
    )
    print(message, file=sys.stdout if ok else sys.stderr)
    return 0 if ok else 2


if __name__ == "__main__":
    raise SystemExit(main())
