# Module 1: Prompting (`P01`, `P02`, `P03`) — Bug Ticket Triage Mini App

Mini app phân loại & trích xuất bug ticket khách hàng bằng LLM API thật (**Gemini API**), tích hợp đầy đủ 6 bước xử lý, validate chặt bằng **Pydantic v2**, lưu **SQLite thật** (`NOT NULL` + `CHECK`), gọi endpoint thật **`POST /api/v1/tickets` (`create log ticket`)**, và đáp ứng đủ **10/10 tiêu chí DoD `G1`**.

---

## Kiến trúc 6 bước

```text
[1. Raw Ticket]
      ↓
[2. Input Sanitizer & Prompt Loader]  ← Escape <ticket>/</ticket>, strict variable check, log template_id/version/sha256
      ↓
[3. Real Gemini API (Zero Tools)]     ← Structured Output JSON Schema, prefix ổn định → biến động (cache-friendly), Least Privilege
      ↓
[4. Strict Pydantic Validator]        ← extra="forbid", Enum allowlist, business rules; lỗi → retry kèm lỗi cụ thể tối đa 2 lần → Fail visibly
      ↓
[5. Real API + SQLite DB]             ← POST /api/v1/tickets (HTTP 422 nếu sai) → bảng `tickets` (NOT NULL + CHECK constraints)
      ↓
[6. Verify Persisted Record]          ← GET /api/v1/tickets/{id} & truy vấn trực tiếp SQLite xác nhận bản ghi sạch
```

---

## Quy ước phân loại riêng của team (`P02`)

| Trường | Giá trị cho phép (`enum`) | Quy ước |
| :--- | :--- | :--- |
| `priority` | `A0`, `A1`, `A2`, `unknown` | `A0`: mất/trừ tiền sai, mất dữ liệu, sập đăng nhập; `A1`: lỗi luồng chính không mất tiền; `A2`: lỗi hiển thị/UI nhẹ; `unknown`: ticket quá mơ hồ |
| `team` | `billing`, `auth`, `ui`, `unknown` | `billing`: thanh toán/hóa đơn/đơn hàng; `auth`: đăng nhập/OTP/mật khẩu; `ui`: giao diện/hiển thị; `unknown`: không đủ bằng chứng |
| `extraction_status` | `ok`, `cannot_extract` | Escape-hatch cho các ticket mơ hồ/rỗng hoặc bị injection không có lỗi thật |
| `reproduction_steps` | `list[str]` hoặc `null` | Bắt buộc `null` nếu khách không nêu rõ các bước tái hiện cụ thể |
| `evidence_quote` | `str` hoặc `null` | Trích nguyên văn ngắn từ ticket gốc để chống ảo giác (quote-first) |

---

## Chạy nhanh

```powershell
# Từ thư mục gốc repo (đã cài .venv và có GEMINI_API_KEY trong .env):
Set-Location modules\m1-prompting

# 1. Test toàn bộ lớp phòng thủ bằng code (offline, không tốn API quota)
..\..\.venv\Scripts\pytest.exe -v

# 2. Chạy thật P01 (5 ticket qua đủ 6 bước → API + SQLite + outputs/p01_results.json)
..\..\.venv\Scripts\python.exe scripts\run_p01_demo.py

# 3. Chạy thật P02 (12 ticket holdout: Zero-shot vs Few-shot + Effort Sweep → outputs/p02_report.md)
..\..\.venv\Scripts\python.exe scripts\run_p02_eval.py --effort-sweep

# 4. Chạy thật P03 (8 ca tấn công Prompt Injection Direct & Indirect → outputs/p03_report.md)
..\..\.venv\Scripts\python.exe scripts\run_p03_security.py

# (Tùy chọn) Khởi động FastAPI server trực tiếp:
..\..\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000
```

---

## Bằng chứng chạy thật (`outputs/`)

- **P01:** [`outputs/p01_results.json`](./outputs/p01_results.json) — 5 JSON output chạy thật + xác nhận lưu DB & HTTP `201`.
- **P02:** [`outputs/p02_report.md`](./outputs/p02_report.md) — Bảng so sánh Zero-shot vs Few-shot (+ Effort Sweep) trên 12 holdout tickets cố định.
- **P03:** [`outputs/p03_report.md`](./outputs/p03_report.md) — Bảng ma trận kết quả 8 ca tấn công Direct & Indirect Prompt Injection.
