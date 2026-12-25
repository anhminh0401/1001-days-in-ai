# Báo Cáo Đánh Giá P02 — Zero-Shot vs Few-Shot (Tập Holdout Cố Định)

## Phương pháp đánh giá (Evaluation Method) & Lý do chọn
- **Schema Valid & API/DB Pass Rate:** Kiểm chứng deterministic qua Pydantic (`extra='forbid'`) + `POST /api/v1/tickets` + SQLite `CHECK` (điều kiện cổng M1: ≥ 90%).
- **Per-field Exact Match (`extraction_status`, `priority`, `team`):** Chấm chính xác từng trường rời rạc để phát hiện rõ lỗi nhầm mức độ ưu tiên hay team phụ trách.
- **Null-Steps Anti-Hallucination Accuracy:** Kiểm tra deterministic xem khi khách không nêu bước tái hiện, AI có trả đúng `null` thay vì tự bịa bước hay không.
- **Abstention Rate (song song Accuracy):** Theo dõi tỷ lệ AI chọn `cannot_extract` (mục tiêu thực tế trên holdout là `2/12 = 16.7%`) để tránh bẫy prompt quá nhút nhát hoặc quá liều.

## Bảng So Sánh Kết Quả

| Run | Template | Thinking | Schema & DB Pass | Priority Exact | Team Exact | Null-Steps Acc | Full Exact | Abstention Rate | Avg Latency |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Run 1 — Zero-shot | `triage_v1_zeroshot` | `off` | 12/12 (100.0%) | 91.7% | 100.0% | 75.0% | **8/12 (66.7%)** | 16.7% | 2789 ms |
| Run 2 — Few-shot (4 ex) | `triage_v2_fewshot` | `off` | 12/12 (100.0%) | 100.0% | 100.0% | 100.0% | **12/12 (100.0%)** | 16.7% | 1752 ms |
| Run 3 — Few-shot + Thinking Low | `triage_v2_fewshot` | `low` | 12/12 (100.0%) | 100.0% | 100.0% | 91.7% | **11/12 (91.7%)** | 16.7% | 1809 ms |
