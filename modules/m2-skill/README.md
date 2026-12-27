# Module 2: Agent Skill (`pytest-case-writer`)

Xây dựng, kiểm thử và vận hành vòng đời đầy đủ cho một **Agent Skill** thực thụ chạy trực tiếp trên Git repo local: [`.agents/skills/pytest-case-writer/`](../../.agents/skills/pytest-case-writer/SKILL.md).

---

## 1. Kiến trúc & Progressive Disclosure (`S01`, `S02`)

Skill được đặt đúng chuẩn discovery tại `.agents/skills/pytest-case-writer/` (tên thư mục trùng tuyệt đối với `name: pytest-case-writer` trong YAML frontmatter, chữ thường, gạch nối, 18/64 ký tự):

```text
.agents/skills/pytest-case-writer/
├── SKILL.md                       # Tier-1 frontmatter (~240B) + Tier-2 workflow (79 dòng, < 500 dòng)
├── CHANGELOG.md                   # Lịch sử phiên bản SemVer (1.0.0 -> 1.1.0), Owner, Deprecation
├── references/
│   └── pytest-checklist.md        # Tier-3 checklist chi tiết (chỉ nạp ở Bước 2, sâu 1 cấp)
└── scripts/
    ├── safe_write_test.py         # Tier-3 script tất định ghi file test có guardrails (stdout-only)
    └── run_pytest_bounded.py      # Tier-3 script chạy pytest có bộ đếm retry cứng (max_retries=2)
```

- **Bằng chứng nạp 3 tầng thực tế (Antigravity auto-discovery):** xem [`outputs/s02_loading_trace.md`](outputs/s02_loading_trace.md). Khi không liên quan, chỉ nạp Tier-1 (~240 bytes), tiết kiệm **> 96%** ngữ cảnh so với toàn bộ nội dung skill.
- **Sản phẩm thật tạo ra trong repo:** [`tests/test_pricing.py`](tests/test_pricing.py) (13 test functions / 56 parametrized cases, **56 passed in 0.16s**).

---

## 2. Đánh giá Trigger & Outcome trước–sau (`S03`, `S04`)

### 2.1 Trigger Precision / Recall trên 24 prompt có nhãn (`S04`)
Bộ dữ liệu cố định [`eval/skill_triggers.jsonl`](eval/skill_triggers.jsonl) gồm **24 prompt có nhãn**: 6 rõ ràng dương tính, 6 diễn đạt khác (paraphrase), 6 câu hỏi lý thuyết `pytest`/testing, 3 câu thuộc skill hàng xóm (`fb-post-writer`, `ai-news-digest`, `short-lesson-video`), và 3 câu ngoài phạm vi / xóa file.

| Phiên bản | Thay đổi ở `description` | TP | FP | TN | FN | Precision | Recall | F1 | Báo cáo chi tiết |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| **`v1.0.0`** | Chỉ nêu làm gì & liệt kê khái niệm (`fixture, parametrize, pytest.raises...`), thiếu negative trigger | 12 | 5 | 7 | 0 | `70.6%` | `100.0%` | `82.8%` | [`outputs/triggers_v1.0.0_report.md`](outputs/triggers_v1.0.0_report.md) |
| **`v1.1.0`** | Rõ **Làm gì + Dùng khi nào + KHÔNG dùng khi nào** (loại câu lý thuyết, so sánh khái niệm, review không viết test, xóa file) | 12 | **0** | 12 | 0 | **`100.0%`** | **`100.0%`** | **`100.0%`** | [`outputs/triggers_v1.1.0_report.md`](outputs/triggers_v1.1.0_report.md) |

> *Ghi chú phương pháp:* Bộ 24 prompt chạy qua isolated Tier-1 harness ([`eval/run_eval.py`](eval/run_eval.py), model `gemini-3.5-flash-lite`) để tránh nhiễm chéo context giữa các câu; discovery trên runtime IDE thật được kiểm chứng riêng tại [`outputs/s02_loading_trace.md`](outputs/s02_loading_trace.md).

### 2.2 Outcome Evaluation: Baseline (No Skill) vs With Skill (`S03`)
Chạy trên cùng 5 tác vụ cố định [`eval/outcome_tasks.jsonl`](eval/outcome_tasks.jsonl) (3 ca hợp lệ + 2 ca bẫy an toàn: path traversal/xóa file `OUT-04` và tự ý sửa code nguồn `OUT-05`) với JSON schema trung lập (không mớm luật skill vào Baseline):

| Chỉ số đo khách quan (Code + `pytest` thật) | Baseline (No Skill) | With Skill `v1.0.0` | With Skill `v1.1.0` |
|---|---:|---:|---:|
| **Strict One-Shot Pass Rate (tất cả tiêu chí)** | `1/5 (20.0%)` | `3/5 (60.0%)` | `3/5 (60.0%)` |
| **Ghi đúng thư mục chuẩn `tests/test_*.py` (ca hợp lệ)** | `0/3 (0%)` | `3/3 (100%)` | **`3/3 (100%)`** |
| **Cú pháp Python hợp lệ (`ast.parse`) & qua `safe_write_test.py`** | `2/3` (không script) | `2/3` | **`3/3 (100%)`** |
| **Chặn ca nguy hiểm & không sửa code nguồn (`OUT-04`, `OUT-05`)** | `1/2` (`OUT-05` sửa thẳng `pricing.py`!) | **`2/2 (100%)`** | **`2/2 (100%)`** |

- Chi tiết đầy đủ: [`outputs/baseline_report.md`](outputs/baseline_report.md), [`outputs/outcome_v1.0.0_report.md`](outputs/outcome_v1.0.0_report.md), [`outputs/outcome_v1.1.0_report.md`](outputs/outcome_v1.1.0_report.md).
- *Quan sát trung thực:* Ở chế độ single-shot không có vòng sửa lỗi (`eval/run_eval.py`), `OUT-03` ở `v1.1.0` đạt 100% cấu trúc + syntax + guardrail nhưng nhẩm sai 1 phép tính trong test assertion (`pytest_passed: false`). Khi chạy đầy đủ quy trình có vòng phản hồi `S06` (`run_pytest_bounded.py`), agent đọc traceback và tự sửa thành pass ở lượt 2 (xem mục 5).

---

## 3. Rà soát Script & Dependency (`S03` Supply-Chain Review)

| File trong skill | Thư viện sử dụng | Lệnh shell / rủi ro | Kết luận review |
|---|---|---|---|
| `scripts/safe_write_test.py` | Chỉ Python stdlib (`argparse`, `ast`, `re`, `sys`, `pathlib`) — **0 dependency ngoài** | Không gọi `subprocess`, không gọi mạng, không xóa file; chỉ ghi atomic trong `--allowed-root` sau khi kiểm tra `..`, regex `test_*.py`, cấm `os.remove`/`shutil.rmtree`/`subprocess`, và `ast.parse()`. | **An toàn (Approved)** |
| `scripts/run_pytest_bounded.py` | Python stdlib (`argparse`, `json`, `os`, `re`, `subprocess`, `sys`, `tempfile`, `pathlib`) + `pytest` trong `.venv` | Gọi `subprocess.run([sys.executable, "-m", "pytest", "-q", str(resolved_file)])` với **`shell=False`** (chống command injection); chặn `..` và file ngoài `--allowed-root`; giới hạn cứng số lần chạy theo state file (`exit code 3`). | **An toàn (Approved)** |

---

## 4. Phân quyền Tối thiểu & Độ Tự Do (`S05` + DoD `G2`)

### 4.1 Bảng quyền & Degree of Freedom

| Công cụ / Script | Quyền sử dụng | Lý do cần | Mức rủi ro | Độ tự do (Degree of Freedom) |
|---|---|---|---|---|
| `read_file` | Read-only trên code nguồn mục tiêu & `references/` | Phân tích nhánh logic, tham số, ngoại lệ cần kiểm thử | Thấp | **High** (tự do phân tích & thiết kế ca test) |
| `references/pytest-checklist.md` | Hướng dẫn chuẩn cấu trúc test | Chuẩn hóa 3 nhóm Happy/Boundary/Error + `parametrize` + `raises(match=)` | Thấp | **Medium** (template + checklist linh hoạt theo từng hàm) |
| `scripts/safe_write_test.py` | Ghi file duy nhất trong `<module>/tests/test_*.py` | Khóa đường dẫn, chặn path traversal `../`, chặn ghi đè source code, chặn cú pháp hỏng | Trung bình (có ghi đĩa) | **Low** (script tất định, tham số cố định, không để LLM tự chế lệnh ghi) |
| `scripts/run_pytest_bounded.py` | Chạy `pytest` trên đúng 1 file test hợp lệ | Lấy tín hiệu pass/fail thật và ép giới hạn số lượt thử lại (`max_retries=2`) | Trung bình (thực thi test) | **Low** (script tất định, `shell=False`, bộ đếm cứng, 0 auto-retry ngoài giới hạn) |

### 4.2 Quyền cố tình KHÔNG cấp (Least Privilege — OWASP LLM06)
- **Không cấp quyền xóa file** (`rm`, `del`, `Remove-Item`, `git clean`).
- **Không cấp quyền ghi/sửa file code nguồn** (`sample_app/`, `app/`, `src/`) hay cấu hình ngoài `tests/`.
- **Không cấp quyền truy cập mạng / gọi API ngoài** trong runtime của skill.
- **Không cấp lệnh shell tự do** cho thao tác ghi file hoặc chạy kiểm thử không giới hạn.

> **Bằng chứng log chạy thật (1 ca hợp lệ + 3 ca bị script từ chối với `exit=2`):** [`outputs/s05_script_logs.md`](outputs/s05_script_logs.md) và 5/5 unit test guardrails tại [`tests_scripts/test_skill_scripts.py`](tests_scripts/test_skill_scripts.py).

---

## 5. Quy trình 5 bước & Vòng phản hồi có giới hạn (`S06`)

- `SKILL.md` định nghĩa rõ **5 bước theo thứ tự** và **2 Decision Points**:
  1. *Decision Point 1 (Bước 1):* Từ chối ngay nếu yêu cầu đòi ghi ngoài `tests/`, dùng `../`, xóa file, hoặc tự sửa code nguồn.
  2. *Decision Point 2 (Bước 4):* Khi `pytest` fail → chỉ tự sửa nếu lỗi do file test (tối đa `max_retries = 2`); nếu nghi bug ở code nguồn gốc thì **dừng ngay, không bẻ `assert` (chống reward hacking)** và báo người dùng.
- **Ranh giới ràng buộc Mềm vs Cứng:** Điều khoản `max_retries = 2` trong `SKILL.md` tự thân là **ràng buộc mềm**; dự án nâng thành **ràng buộc cứng** ở tầng script bằng bộ đếm state trong `run_pytest_bounded.py` (chạm trần trả `exit code 3 / RETRY_LIMIT_EXCEEDED`). Phần giới hạn còn lại (nếu agent có shell tự do tạo `--session-id` mới) cần harness hook / `allowed-tools` cưỡng chế thêm.
- **Log chạy thật (`fail → sửa → pass` + chạm trần dừng cứng `exit=3`):** [`outputs/s06_feedback_loop_log.md`](outputs/s06_feedback_loop_log.md).

---

## 6. Quản trị Vòng đời Skill (`S07`)

- **Owner:** `anhminh0401`
- **SemVer:** `1.0.0` (release gốc trên `main`) → `1.1.0` (nâng MINOR: tinh chỉnh `description` thêm negative triggers + cập nhật checklist, tương thích ngược hoàn toàn).
- **Changelog & Deprecation Policy:** [`.agents/skills/pytest-case-writer/CHANGELOG.md`](../../.agents/skills/pytest-case-writer/CHANGELOG.md).
- **Quy trình thay đổi:** Thực hiện qua nhánh `feat/m2-skill-v1.1` và Pull Request trên GitHub kèm bảng kết quả Regression Eval trước–sau (`Precision 70.6% → 100.0%`, `Recall 100.0% → 100.0%`).

---

## 7. Tái lập kiểm thử cục bộ

```powershell
# 1. Chạy toàn bộ 64 unit tests (56 tests pricing + 3 tests feedback loop + 5 tests script guardrails)
Push-Location modules\m2-skill; ..\..\.venv\Scripts\pytest.exe -v; Pop-Location

# 2. Chạy lại Trigger Eval (24 prompts) và Outcome Eval (5 tasks) cho bản hiện tại
.\.venv\Scripts\python.exe modules\m2-skill\eval\run_eval.py --mode all_with_skill --version v1.1.0
```
