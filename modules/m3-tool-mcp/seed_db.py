"""CLI helper to initialize and seed the local SQLite database for Module 3."""

from __future__ import annotations

import argparse
from pathlib import Path

from db import DEFAULT_DB_PATH, get_issue_stats_db, seed_database


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed local SQLite issues.db for Module 3 MCP Server.")
    parser.add_argument("--db-path", type=Path, default=DEFAULT_DB_PATH, help="Path to SQLite file.")
    parser.add_argument("--reset", action="store_true", help="Clear tables before seeding.")
    args = parser.parse_args()

    count = seed_database(args.db_path, reset=args.reset)
    stats = get_issue_stats_db(args.db_path)
    print(f"Seeded {count} issues at {args.db_path}")
    print(f"By priority: {stats['by_priority']} | By status: {stats['by_status']}")


if __name__ == "__main__":
    main()
