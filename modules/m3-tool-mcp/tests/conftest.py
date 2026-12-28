"""Pytest path setup and isolated temporary SQLite fixture for Module 3."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

import pytest

M3_DIR = Path(__file__).resolve().parents[1]
if str(M3_DIR) not in sys.path:
    sys.path.insert(0, str(M3_DIR))

from db import seed_database
from security import DEFAULT_POLICY_PATH, PermissionPolicy


@pytest.fixture()
def seeded_db(tmp_path: Path) -> Path:
    db_path = tmp_path / "test_issues.db"
    count = seed_database(db_path, reset=True)
    assert count == 12
    return db_path


@pytest.fixture()
def policy() -> PermissionPolicy:
    return PermissionPolicy(DEFAULT_POLICY_PATH)


@pytest.fixture()
def test_logger(tmp_path: Path) -> tuple[logging.Logger, Path]:
    log_path = tmp_path / "server_test.log"
    logger = logging.getLogger(f"test_mcp_{tmp_path.name}")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    logger.propagate = False
    handler = logging.FileHandler(log_path, encoding="utf-8")
    logger.addHandler(handler)
    yield logger, log_path
    handler.close()
    logger.handlers.clear()
