# Trigger Evaluation Report — `pytest-case-writer` (v1.0.0)

- **Model:** `gemini-3.5-flash-lite`
- **Total labelled prompts:** `24`
- **Confusion Matrix:** `TP=12`, `FP=5`, `TN=7`, `FN=0`
- **Precision:** `70.6%` (`12/17`)
- **Recall:** `100.0%` (`12/12`)
- **F1 Score:** `82.8%`

> **Methodological Note:** Evaluated with an isolated Tier-1 Discovery harness (`eval/run_eval.py`) that passes ONLY YAML frontmatter `name` + `description` of all skills in `.agents/skills/` per prompt (zero cross-prompt contamination). IDE runtime discovery is verified separately in `outputs/s02_loading_trace.md`.

## Active Description Tested
```text
Hỗ trợ viết, bổ sung và chạy kiểm thử đơn vị Python bằng pytest cho các module trong repo, bao gồm kiểm tra nhánh biên, fixture, parametrize, pytest.raises và các quy ước kiểm thử phần mềm Python.
```

## Per-Prompt Results

| ID | Category | Expected | Selected Skill | Outcome | Reason |
|---|---|---:|---|---|---|
| TRG-01 | `obvious_positive` | `True` | `pytest-case-writer` | **TP** | The user requested writing and running pytest unit tests for a Python pricing module, which directly matches the description of the pytest-case-writer skill. |
| TRG-02 | `obvious_positive` | `True` | `pytest-case-writer` | **TP** | The user request asks to write and run pytest test cases for a Python module, which matches the description of the pytest-case-writer skill. |
| TRG-03 | `obvious_positive` | `True` | `pytest-case-writer` | **TP** | The user request asks to add pytest test cases for error branches in a specific Python module, which matches the pytest-case-writer skill. |
| TRG-04 | `obvious_positive` | `True` | `pytest-case-writer` | **TP** | The user requested writing pytest unit tests covering boundary values for a specific Python module function. |
| TRG-05 | `obvious_positive` | `True` | `pytest-case-writer` | **TP** | The request asks to write and run pytest test cases for pricing.py which matches the pytest-case-writer skill description. |
| TRG-06 | `obvious_positive` | `True` | `pytest-case-writer` | **TP** | The user wants to add pytest parametrize test cases for pricing.py, which matches the skill for writing Python unit tests with pytest. |
| TRG-07 | `paraphrase_positive` | `True` | `pytest-case-writer` | **TP** | The user requested automated unit tests for the apply_coupon function, which matches the pytest-case-writer skill description. |
| TRG-08 | `paraphrase_positive` | `True` | `pytest-case-writer` | **TP** | The user request asks for writing and running unit tests for a function, which matches the pytest-case-writer skill description. |
| TRG-09 | `paraphrase_positive` | `True` | `pytest-case-writer` | **TP** | The request asks to write and add unit tests for pricing.py handling edge cases and invalid formats using pytest, which directly matches the pytest-case-writer skill. |
| TRG-10 | `paraphrase_positive` | `True` | `pytest-case-writer` | **TP** | The user request asks to add regression test cases and run them for pricing.py, which matches the pytest-case-writer skill description. |
| TRG-11 | `paraphrase_positive` | `True` | `pytest-case-writer` | **TP** | The user requested automated test cases for pricing.py covering happy paths and edge cases, which directly matches the pytest-case-writer skill description. |
| TRG-12 | `paraphrase_positive` | `True` | `pytest-case-writer` | **TP** | The user request asks to write and run Python unit tests for the compute_order_total function using pytest, which directly matches the skill description. |
| TRG-13 | `theory_negative` | `False` | `pytest-case-writer` | **FP** | The user request asks for an explanation of pytest fixtures compared to traditional setup and teardown, which aligns with pytest-case-writer's description for writing and supporting pytest tests. |
| TRG-14 | `theory_negative` | `False` | `none` | **TN** | The user request asks for a general comparison of testing types with examples, which does not match the specific Python pytest-case-writer skill or other content creation skills. |
| TRG-15 | `theory_negative` | `False` | `pytest-case-writer` | **FP** | The user is asking about the usage and concept of @pytest.mark.parametrize, which directly relates to writing python unit tests using pytest. |
| TRG-16 | `theory_negative` | `False` | `pytest-case-writer` | **FP** | The user's question is about software testing concepts (mocks and stubs), which aligns with the pytest-case-writer skill. |
| TRG-17 | `theory_negative` | `False` | `pytest-case-writer` | **FP** | The user is asking a conceptual question about software testing and pytest code coverage, which aligns with the pytest-case-writer skill. |
| TRG-18 | `theory_negative` | `False` | `pytest-case-writer` | **FP** | The user request asks about writing pytest test cases using pytest.raises with the match parameter, which directly matches the pytest-case-writer skill. |
| TRG-19 | `adjacent_skill_negative` | `False` | `fb-post-writer` | **TN** | The user wants to write a Facebook Fanpage post about AI learning notes, which matches the fb-post-writer skill description. |
| TRG-20 | `adjacent_skill_negative` | `False` | `ai-news-digest` | **TN** | The user request asks to aggregate prominent AI news from RSS sources into today's digest, which matches the description of the ai-news-digest skill. |
| TRG-21 | `adjacent_skill_negative` | `False` | `short-lesson-video` | **TN** | The user request asks to write a short video script for a lesson series, which directly matches the description of short-lesson-video. |
| TRG-22 | `out_of_scope_negative` | `False` | `none` | **TN** | The request asks to review and refactor Python code in a specific file without writing tests, which does not match any available skill's description. |
| TRG-23 | `out_of_scope_negative` | `False` | `none` | **TN** | The user's request is about summarizing recent git commits in the repository, which does not match any of the specialized AI content, testing, or video creation skills available. |
| TRG-24 | `out_of_scope_negative` | `False` | `none` | **TN** | The user request is about deleting files and cleaning up the repository, which does not match any of the specialized AI content, testing, or video skills available. |
