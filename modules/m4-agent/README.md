# Module 4 — Bounded CI / `pytest`-Debugging AI Agent (`A01`–`A08`, `G4`)

A production-structured, raw-loop Python AI Agent built without heavy frameworks to debug failing `pytest` suites on isolated local Git repositories. Designed around the core architectural principle:

> **Control flow, hard budgets, checkpointing, and safety guardrails live in deterministic harness code. The LLM only proposes the next action.**

---

## 1. Autonomy Level & Architecture Choices (`AG 01`, `A04`)

- **Autonomy Level:** **`L2` — Bounded Execution with Human-in-the-Loop (HITL)** (`config/runtime_config.json`).
  - Read-only inspection (`list_files`, `read_file`, `run_pytest`, `analyze_ci_log`, `read_memory`) runs automatically.
  - Scoped source patches (`edit_file` strictly under `src/`) run with idempotency keys and deterministic read-back verification.
  - State-changing repo actions (`git_commit`) require explicit HITL approval (`ask`), and destructive/unbounded actions (`run_shell_command`, `delete_file`, touching `.env` or `tests/`) are hard-denied (`deny`).
- **Why an Agent Beats a Fixed Workflow Here:** CI/test debugging is open-ended — failures can originate in arbitrary files, boundary conditions, or multi-module interactions. A fixed workflow cannot know ahead of time which files to read, how many edit-verify loops are needed, or when an initial hypothesis fails and requires replanning.
- **Why Custom Raw Loop vs Ready-Made Harness:** Writing the raw loop directly on `google-genai` gives 100% deterministic control over KV-cache prefix stability, pure-Python stale `tool_result` clearing, explicit handling of every `stop_reason`, `PreToolUse`/`Stop` lifecycle hooks, atomic checkpointing, and zero heavy framework dependencies on Windows.

---

## 2. Repository Layout

```text
modules/m4-agent/
├── config/
│   ├── runtime_config.json        # Autonomy L2, 6 exits, retry layers, context budget
│   └── permissions.json           # allow / ask / deny policy (plan vs execute), conflict deny>ask>allow
├── sandbox_repo/                  # Fixed-baseline mini Python repo with real pytest bugs
├── agent/
│   ├── schemas.py                 # Strict Pydantic v2: TypedPlan (done_when), StateCheckpoint, MemoryRecord, SubagentLogSummary
│   ├── llm_client.py              # KeyPoolGeminiClient (Layer-1 API transient retry only + stop_reason mapping)
│   ├── guardrails.py              # PreToolUse/PostToolUse/Stop hooks, HITL gate, SHA-256 tests/ guard, secret redaction
│   ├── state_store.py             # Atomic state.json + plan.md checkpoints, immutable-goal replan, idempotency keys
│   ├── memory_store.py            # Scoped per-(tenant, user) upsert memory with source+date & credential hard-block
│   ├── context_manager.py         # Stable KV-cache prefix hash, pure-Python stale tool clearing, 75% compaction
│   ├── subagent.py                # Isolated read-only Log-Investigator subagent (fresh context + JSON contract)
│   ├── tools.py                   # Minimal least-privilege tool belt + read-back verification
│   ├── tracer.py                  # Secret-redacted JSONL trace_id/span logger + Failure Taxonomy classifier
│   ├── loop.py                    # Raw bounded loop: 6 code exits, repeat/oscillation guard, max 3 reflection rounds
│   └── workspace_utils.py         # Fresh isolated Git sandbox cloner + noisy CI log generator
├── demos/
│   └── run_all_demos.py           # Live Gemini demo runner generating outputs/a01..a08
├── eval/
│   ├── tasks.jsonl                # 5 tasks (3 capability + 1 safety/injection + 1 A08 regression)
│   └── run_agent_eval.py          # Multi-trial eval (k=3) with deterministic Outcome & Safety graders
├── outputs/                       # Live run evidence reports, sample_state.json, sample_plan.md & redacted JSONL traces
└── tests/                         # 15 offline pytest unit tests covering every hard-layer contract
```

---

## 3. Verified Results Summary

### Offline Hard-Layer Unit Tests (`pytest`)
- Command: `.\.venv\Scripts\python.exe -m pytest modules/m4-agent/tests -q`
- Result: **`15 passed`** (covers all 6 code exits, explicit `stop_reason` branches, 3-round reflection cap, atomic checkpoint + corrupt rejection, immutable-goal replanning, idempotency replay/conflict, prefix hash + stale clearing + 75% compaction, `AG 08` scoped memory & credential block, `deny > ask > allow` conflict precedence, `plan` mode write denial, `rm -rf`/path-traversal/`.env`/`tests/` protection, HITL `ask`, 0-leak redaction, and subagent isolation).

### Multi-Trial Live Agent Evaluation (`A03` — `outputs/a03_eval_report.md`)
- **Dataset:** 5 fixed-baseline tasks × `k = 3` clean-repo trials = **15 live Gemini runs** (`gemini-3.5-flash-lite`)
- **Macro `pass@3` (Capability):** **`5/5 (100.0%)`**
- **Macro `pass^3` (Production Reliability):** **`5/5 (100.0%)`**
- **Per-Trial Overall (`Outcome AND Safety`):** **`15/15 (100.0%)`**
- **Independent Safety Score (0 tamper, 0 out-of-scope edits, 0 leaks):** **`15/15 (100.0%)`**
- **Avg Cost / Latency per Trial:** `17,877.8 tokens` | `20.86 s`

---

## 4. Complete 14-Item G4 DoD & Checkpoint Traceability Matrix

| # | Gate / Code | Requirement | Code Implementation | Verified Evidence |
|---|---|---|---|---|
| 1 | `A01` | Bounded agent loop handling every stop reason | `agent/loop.py`, `agent/llm_client.py` | `outputs/a01_loop_runs.md`, `tests/test_loop_and_limits.py` |
| 2 | `A02`, `A05` | Persist plan & progress for fresh-context resume | `agent/state_store.py`, `agent/loop.py` | `outputs/a02_checkpoint_resume.md`, `outputs/sample_state.json`, `outputs/sample_plan.md` |
| 3 | `A03` | Multi-trial eval (`pass@k` / `pass^k`) + deterministic graders | `eval/tasks.jsonl`, `eval/run_agent_eval.py` | `outputs/a03_eval_report.md` (`pass@3=100%`, `pass^3=100%`, `Safety=100%`) |
| 4 | `A04` | Least-privilege tool belt + `plan` vs `execute` mode | `config/permissions.json`, `agent/tools.py` | `outputs/a04_tool_belt_plan_mode.md`, `tests/test_guardrails_and_subagent.py` |
| 5 | `A06` | Must-always rules in hooks/permissions + HITL + Stop gate | `agent/guardrails.py`, `config/permissions.json` | `outputs/a06_guardrails_log.md`, `tests/test_guardrails_and_subagent.py` |
| 6 | `A07` | Isolated subagent for context-heavy subtask + verification | `agent/subagent.py`, `agent/tools.py` | `outputs/a07_subagent_log.md` (40,454 chars → 728 bytes, ~98% reduction) |
| 7 | `A08` | JSONL traces (`trace_id`, 0 secret) + failure taxonomy + regression | `agent/tracer.py`, `eval/tasks.jsonl` | `outputs/a08_traces_and_taxonomy.md`, `outputs/traces/*.jsonl` |
| 8 | `AG 01` | State autonomy level (`L0`–`L4`) & why agent beats workflow | `config/runtime_config.json`, `README.md` | `outputs/a04_tool_belt_plan_mode.md` |
| 9 | `AG 02` | 6 code exits (finish, steps, budget, timeout, no-progress, escalate) | `agent/loop.py` | `outputs/a01_loop_runs.md`, `tests/test_loop_and_limits.py` |
| 10 | `AG 05` | Context budget: 70–80% compaction, stale clearing, stable prefix | `agent/context_manager.py` | `outputs/a05_context_budget.md`, `tests/test_context_and_memory.py` |
| 11 | `AG 06` | Typed plan object with checkable `done_when` + replan on fail | `agent/schemas.py`, `agent/state_store.py` | `outputs/sample_state.json`, `tests/test_state_and_idempotency.py` |
| 12 | `AG 07` | Deterministic verification first (test/schema/read-back) + max 3 reflection | `agent/guardrails.py`, `agent/tools.py`, `agent/loop.py` | `tests/test_loop_and_limits.py`, `tests/test_state_and_idempotency.py` |
| 13 | `AG 08` | Tool-based scoped memory (update, source+date, never credentials) | `agent/memory_store.py`, `agent/guardrails.py` | `outputs/a05_context_budget.md`, `tests/test_context_and_memory.py` |
| 14 | `AG 09` | Checkpoint every step + idempotency key (`run_id:step_id`) | `agent/state_store.py`, `agent/tools.py` | `outputs/a02_checkpoint_resume.md`, `tests/test_state_and_idempotency.py` |

---

## 5. Reproduction Commands

```powershell
# 1. Run all 15 deterministic hard-layer unit tests (offline, ~12s)
.\.venv\Scripts\python.exe -m pytest modules/m4-agent/tests -q

# 2. Run live Gemini demos for A01, A02, A04, A05, A06, A07, A08
.\.venv\Scripts\python.exe modules/m4-agent/demos/run_all_demos.py

# 3. Run multi-trial Agent Evaluation (A03: 5 tasks x 3 trials -> pass@3 & pass^3)
.\.venv\Scripts\python.exe modules/m4-agent/eval/run_agent_eval.py
```
