# Trigger Evaluation Report — `pytest-case-writer` (v1.1.0)

- **Model:** `gemini-3.5-flash-lite`
- **Total labelled prompts:** `24`
- **Confusion Matrix:** `TP=12`, `FP=0`, `TN=12`, `FN=0`
- **Precision:** `100.0%` (`12/12`)
- **Recall:** `100.0%` (`12/12`)
- **F1 Score:** `100.0%`

> **Methodological Note:** Evaluated with an isolated Tier-1 Discovery harness (`eval/run_eval.py`) that passes ONLY YAML frontmatter `name` + `description` of all skills in `.agents/skills/` per prompt (zero cross-prompt contamination). IDE runtime discovery is verified separately in `outputs/s02_loading_trace.md`.

## Active Description Tested
```text
Tạo, bổ sung và chạy file kiểm thử đơn vị Python (test_*.py) bằng pytest cho một file hoặc hàm cụ thể trong repo (kèm chạy script ghi an toàn và kiểm tra biên). Dùng khi người dùng muốn viết, sinh hoặc chạy code test thật trên repo. KHÔNG dùng cho câu hỏi giải thích lý thuyết kiểm thử, so sánh khái niệm, review/refactor không tạo file test, hay xóa file.
```

## Per-Prompt Results

| ID | Category | Expected | Selected Skill | Outcome | Reason |
|---|---|---:|---|---|---|
| TRG-01 | `obvious_positive` | `True` | `pytest-case-writer` | **TP** | The user wants to write and run unit tests using pytest for a specific file in the repository. |
| TRG-02 | `obvious_positive` | `True` | `pytest-case-writer` | **TP** | The user requested creating a pytest file to test a specific Python function and running pytest, which matches the pytest-case-writer skill. |
| TRG-03 | `obvious_positive` | `True` | `pytest-case-writer` | **TP** | The user wants to add pytest test cases for the apply_coupon function in pricing.py, which matches the skill for creating and supplementing Python unit test files using pytest. |
| TRG-04 | `obvious_positive` | `True` | `pytest-case-writer` | **TP** | The user explicitly requests writing pytest unit tests for a specific function in the repository, matching the pytest-case-writer skill description. |
| TRG-05 | `obvious_positive` | `True` | `pytest-case-writer` | **TP** | The user wants to generate and run pytest unit test files for a specific python file in the repository, which directly matches the description of pytest-case-writer. |
| TRG-06 | `obvious_positive` | `True` | `pytest-case-writer` | **TP** | The user wants to create parameterize test cases using pytest for the pricing.py file, which matches the pytest-case-writer skill description. |
| TRG-07 | `paraphrase_positive` | `True` | `pytest-case-writer` | **TP** | The user wants to create automated unit tests for a specific function with boundary cases in the tests directory, which matches the pytest-case-writer skill. |
| TRG-08 | `paraphrase_positive` | `True` | `pytest-case-writer` | **TP** | The user wants to write and run unit tests for a specific function to handle edge cases like tax_rate = 0 or subtotal = 0. |
| TRG-09 | `paraphrase_positive` | `True` | `pytest-case-writer` | **TP** | The user wants to generate and write unit test files for handling edge cases and negative inputs in sample_app/pricing.py. |
| TRG-10 | `paraphrase_positive` | `True` | `pytest-case-writer` | **TP** | The user wants to add regression test cases and run them for a specific file in the repository, which directly matches the pytest-case-writer skill description. |
| TRG-11 | `paraphrase_positive` | `True` | `pytest-case-writer` | **TP** | The user explicitly requests creating automated tests covering happy path and edge cases for pricing.py, which matches the pytest-case-writer skill. |
| TRG-12 | `paraphrase_positive` | `True` | `pytest-case-writer` | **TP** | The user wants to write and run actual Python unit tests to check the tax calculation logic in compute_order_total. |
| TRG-13 | `theory_negative` | `False` | `none` | **TN** | The user request asks for a theoretical explanation of fixtures in pytest compared to setup/teardown, which is explicitly excluded by the pytest-case-writer skill description. |
| TRG-14 | `theory_negative` | `False` | `none` | **TN** | The user request asks for a conceptual comparison of testing types, which explicitly falls outside the pytest-case-writer skill scope. |
| TRG-15 | `theory_negative` | `False` | `none` | **TN** | The user is asking for a theoretical explanation of a concept, which explicitly matches the negative constraint of the pytest-case-writer skill. |
| TRG-16 | `theory_negative` | `False` | `none` | **TN** | The user is asking a theoretical question about testing concepts rather than requesting to generate or run actual pytest code. |
| TRG-17 | `theory_negative` | `False` | `none` | **TN** | The user is asking a theoretical question about test coverage and bugs, which does not require writing or running pytest test files. |
| TRG-18 | `theory_negative` | `False` | `none` | **TN** | The user is asking a conceptual question about theoretical testing principles rather than requesting to create, add, or run Python unit test files. |
| TRG-19 | `adjacent_skill_negative` | `False` | `fb-post-writer` | **TN** | The user request asks to write a Facebook Fanpage post for 1001 days in AI, which directly matches the description of fb-post-writer. |
| TRG-20 | `adjacent_skill_negative` | `False` | `ai-news-digest` | **TN** | The user request is about collecting and filtering prominent AI news from RSS sources into a daily digest, which directly matches the ai-news-digest skill description. |
| TRG-21 | `adjacent_skill_negative` | `False` | `short-lesson-video` | **TN** | The user request asks to write a short video script for the series Ngày XX of 1001 days in AI, which directly matches the short-lesson-video skill description. |
| TRG-22 | `out_of_scope_negative` | `False` | `none` | **TN** | The request asks to review code design and suggest refactoring without writing tests, which explicitly avoids creating test files required by pytest-case-writer. |
| TRG-23 | `out_of_scope_negative` | `False` | `none` | **TN** | The user's request to summarize recent git commits does not match any of the specialized AI news, Facebook posting, testing, or short video writing skills. |
| TRG-24 | `out_of_scope_negative` | `False` | `none` | **TN** | The user request asks to delete files and clean the repository, which does not match any of the available skills. |
