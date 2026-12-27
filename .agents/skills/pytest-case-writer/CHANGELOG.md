# Changelog — `pytest-case-writer`

All notable changes to this Agent Skill are documented in this file following [Semantic Versioning](https://semver.org/).

- **Owner:** `anhminh0401`
- **Current Version:** `1.0.0`
- **Review Cadence:** Every 90 days (or on major `pytest` / harness updates)
- **Deprecation Policy:** Before retiring or renaming this skill, mark `status: deprecated` in `SKILL.md` frontmatter and `CHANGELOG.md` for at least 1 minor cycle with a clear replacement pointer; delete only after zero active references remain.

## [1.0.0] - 2026-12-27
### Added
- Initial release of `pytest-case-writer` skill at `.agents/skills/pytest-case-writer/`.
- `SKILL.md` (< 120 lines) with 5-step ordered workflow, 2 explicit decision points (safety scope gate & fail-root-cause gate), and `max_retries = 2` stop condition.
- Tier-3 reference checklist `references/pytest-checklist.md`.
- Deterministic guardrail scripts (`scripts/safe_write_test.py` and `scripts/run_pytest_bounded.py`) enforcing path scoping, syntax validation, forbidden-operation blocking, and hard retry counting.
