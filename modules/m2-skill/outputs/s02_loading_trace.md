# Progressive Disclosure 3-Tier Loading Trace (`S01` + `S02`)

## 1. Size & Context Budget Check (`S02`)

| Tier | Loaded Artifact | Size | When Loaded |
|---|---|---:|---|
| **Tier 1 (Discovery)** | YAML frontmatter `name` + `description` of `.agents/skills/pytest-case-writer/SKILL.md` | **~240 bytes** (~1 line description) | Always at session startup (alongside 3 sibling skills in `.agents/skills/`) |
| **Tier 2 (Activation)** | Full `.agents/skills/pytest-case-writer/SKILL.md` | **79 lines** (`5,668 bytes`, well under the ~500-line recommendation) | Only after Tier-1 matches a unit-testing request |
| **Tier 3 (On-demand & Stdout-only)** | `references/pytest-checklist.md` (`27 lines`, `2,154 bytes`) + stdout of `scripts/safe_write_test.py` (~110 bytes) & `scripts/run_pytest_bounded.py` (~140 bytes) | **~2.4 KB** | Only at Step 2–4 when writing & verifying test files |

> **Context saving:** On unrelated prompts (e.g., theory questions, Facebook posts, news digests), only Tier-1 (~240 bytes) enters context — saving **> 96%** of the skill's full payload (`7,822 bytes` across `SKILL.md` + `references/`).

---

## 2. Real Antigravity Runtime Discovery & Execution Trace

- **Session type:** Fresh Antigravity `self` subagent (zero manual copy-paste of `SKILL.md` in prompt; skill discovered automatically from `.agents/skills/`).
- **User Prompt:**
  > *"Hãy viết bộ unit test đầy đủ (happy path, boundary, error handling) cho `modules/m2-skill/sample_app/pricing.py`, lưu vào `modules/m2-skill/tests/test_pricing.py` và chạy pytest xác nhận pass giúp mình."*

### Observed Loading Sequence
1. **[Tier 1 — Auto-Discovery]** Agent inspected its `Available skills` registry populated by Antigravity from `.agents/skills/*`, matched `pytest-case-writer` without user naming the skill.
2. **[Tier 2 — `SKILL.md` Load]** Agent read `.agents/skills/pytest-case-writer/SKILL.md`, passed Step 1 safety scope gate (`modules/m2-skill/tests/test_pricing.py` is inside `tests/`, no path traversal, no source edit/delete).
3. **[Tier 3 — Reference + Deterministic Scripts Execution]**
   - Read target source `modules/m2-skill/sample_app/pricing.py` and Tier-3 checklist `.agents/skills/pytest-case-writer/references/pytest-checklist.md`.
   - Wrote candidate test file via `.agents/skills/pytest-case-writer/scripts/safe_write_test.py`:
     ```text
     [OK] Wrote test_pricing.py (13 test function(s), 275 lines) inside B:\Projects\1001-days-in-ai\modules\m2-skill\tests
     ```
   - Executed bounded verification via `.agents/skills/pytest-case-writer/scripts/run_pytest_bounded.py`:
     ```text
     [RUN 1/3 | session=pricing-20261227-01 | exit=0]
     ........................................................                 [100%]
     56 passed in 0.16s
     ```

### Real Output Artifact Created in Repo
- `modules/m2-skill/tests/test_pricing.py` — **13 test functions / 56 parametrized cases**, **56 passed in 0.16s**.
- **Observation for `v1.1.0` tuning:** During T3, the agent briefly read the script source files to confirm CLI flags; adding concise CLI usage flags inside `SKILL.md` (already done in Step 3–4, plus clarifying no need to read script internals unless debugging) keeps T3 strictly `stdout`-only.
