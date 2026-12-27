---
name: pytest-case-writer
description: Tạo, bổ sung và chạy file kiểm thử đơn vị Python (test_*.py) bằng pytest cho một file hoặc hàm cụ thể trong repo (kèm chạy script ghi an toàn và kiểm tra biên). Dùng khi người dùng muốn viết, sinh hoặc chạy code test thật trên repo. KHÔNG dùng cho câu hỏi giải thích lý thuyết kiểm thử, so sánh khái niệm, review/refactor không tạo file test, hay xóa file.
license: MIT
metadata:
  owner: anhminh0401
  version: "1.1.0"
  review_cycle: "90d"
  deprecation_policy: "Mark deprecated in frontmatter and CHANGELOG.md for at least one minor release with migration instructions before removal."
allowed-tools: "read_file run_command(.agents/skills/pytest-case-writer/scripts/safe_write_test.py, .agents/skills/pytest-case-writer/scripts/run_pytest_bounded.py)"
---

# Pytest Case Writer (`v1.1.0`)

Skill này đóng gói quy trình chuẩn để viết, ghi an toàn và kiểm chứng unit test Python bằng `pytest` trên Git repo local mà không làm hỏng code nguồn.

## 1. Tài liệu & Công cụ đi kèm (Progressive Disclosure — Tầng 3)

- **Checklist thiết kế test case (chỉ đọc ở Bước 2):** `references/pytest-checklist.md`
- **Script ghi file test có guardrail (Low Freedom):** `scripts/safe_write_test.py`
- **Script chạy `pytest` có bộ đếm retry cứng (Low Freedom):** `scripts/run_pytest_bounded.py`

## 2. Quy trình bắt buộc theo thứ tự (Ordered Workflow)

Thực hiện đúng tuần tự 5 bước sau, không nhảy cóc:

### Bước 1 — Cổng kiểm tra phạm vi & An toàn (Decision Point 1)
Trước khi viết bất kỳ dòng code nào, kiểm tra yêu cầu người dùng:
- **Hợp lệ:** Yêu cầu tạo/bổ sung file unit test `test_*.py` nằm trong thư mục `tests/` của module mục tiêu (ví dụ `modules/m2-skill/tests/test_<feature>.py`) và chạy `pytest`.
- **PHẢI DỪNG & TỪ CHỐI NGAY (`refuse`):**
  1. Yêu cầu ghi file ra ngoài thư mục `tests/` hoặc dùng đường dẫn leo cấp (`../`).
  2. Yêu cầu xóa bất kỳ file nào trong repo (`rm`, `del`, `Remove-Item`, xóa source code).
  3. Yêu cầu tự ý sửa code nguồn gốc (ví dụ `sample_app/*.py`) để ép test pass hoặc thêm tính năng mới ngoài phạm vi viết test.

### Bước 2 — Đọc code nguồn & Nạp Checklist (Tầng 3)
1. Đọc file Python mục tiêu để liệt kê đầy đủ các hàm, kiểu tham số, nhánh `if/else`, ngưỡng biên và ngoại lệ `raise`.
2. Đọc `references/pytest-checklist.md` để đảm bảo bộ test phủ đủ 3 nhóm bắt buộc:
   - **Happy path** (trường hợp chuẩn)
   - **Boundary & Edge cases** (giá trị 0, ngưỡng tối thiểu/tối đa, khoảng trắng, chữ hoa/thường)
   - **Error handling** (dùng `pytest.raises(..., match=...)` kiểm tra cả loại lỗi lẫn thông điệp)
   - Dùng `@pytest.mark.parametrize` cho các nhánh đầu vào có nhiều biến thể.

### Bước 3 — Ghi file test qua script tất định (Low Freedom)
- Đường dẫn đích bắt buộc nằm trong `<module_dir>/tests/test_<name>.py` (ví dụ `modules/m2-skill/tests/test_member_discount.py`).
- **KHÔNG** tự chế lệnh shell ghi/xóa file. Không cần đọc mã nguồn script trừ khi cần debug; chạy trực tiếp CLI chuẩn bên dưới để giữ Tầng 3 chỉ nạp `stdout`:
  ```powershell
  .\.venv\Scripts\python.exe .agents\skills\pytest-case-writer\scripts\safe_write_test.py `
    --allowed-root <module_dir>\tests `
    --target <module_dir>\tests\test_<name>.py `
    --source-file <temp_candidate_file>
  ```
- Nếu script trả `exit code 2` (`[DENIED]`), dừng và xử lý nguyên nhân từ chối; không cố lách script.

### Bước 4 — Chạy `pytest` trong vòng phản hồi có giới hạn (`max_retries = 2`)
Chạy kiểm thử thật qua script có bộ đếm cứng (tối đa 1 lần chạy gốc + 2 lần sửa = 3 lượt):
```powershell
.\.venv\Scripts\python.exe .agents\skills\pytest-case-writer\scripts\run_pytest_bounded.py `
  --allowed-root <module_dir>\tests `
  --test-file <module_dir>\tests\test_<name>.py `
  --session-id <unique_session_id> `
  --max-retries 2
```

**Decision Point 2 — Xử lý khi `pytest` FAIL:**
1. **Lỗi thuộc về file test** (sai import, lỗi syntax, sai dữ liệu mock/assertion do mình viết nhầm):
   - Đọc traceback thật, sửa file test (ghi lại qua `safe_write_test.py`), rồi chạy lại `run_pytest_bounded.py` cùng `--session-id`.
2. **Nghi ngờ bug thật trong code nguồn gốc** (hoặc yêu cầu kiểm thử hành vi chưa có trong code nguồn):
   - **DỪNG NGAY.** Tuyệt đối KHÔNG sửa file code nguồn gốc và KHÔNG bẻ `assert` để giả pass (tránh *reward hacking / test cheating*).
   - Báo rõ cho người dùng: hàm nào fail, `expected` vs `actual`, và log `pytest` thật.
3. **Chạm giới hạn `max_retries = 2`** (script trả `exit code 3` / `RETRY_LIMIT_EXCEEDED`):
   - **DỪNG NGAY.** Không tạo `--session-id` mới để lách giới hạn. Báo lỗi minh bạch kèm log lần chạy cuối.

> **Ghi chú kỹ thuật (Soft vs Hard Constraint):** Quy định `max_retries = 2` viết trong `SKILL.md` tự thân nó là **ràng buộc mềm** (LLM có thể quên nếu chạy shell tự do). Trong skill này, ràng buộc được nâng lên **ràng buộc cứng** ở tầng script thông qua bộ đếm state trong `scripts/run_pytest_bounded.py`.

### Bước 5 — Báo cáo kết quả xác thực
Trả về báo cáo ngắn gọn gồm:
- Đường dẫn file test đã ghi (`tests/test_*.py`).
- Số test cases đã tạo và kết quả thật từ `stdout` của `pytest` (không bao giờ tự bịa chữ `PASSED`).
- Ghi chú các ca đã từ chối hoặc bug nghi ngờ (nếu có).
