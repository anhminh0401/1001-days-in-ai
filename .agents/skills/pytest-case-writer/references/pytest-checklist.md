# Pytest Design & Quality Checklist (Tier-3 Reference)

Chỉ nạp tài liệu này ở **Bước 2** của skill `pytest-case-writer` để giữ `SKILL.md` gọn nhẹ.

## 1. Quy ước đường dẫn & đặt tên
- Mọi file test bắt buộc nằm trong `<module_dir>/tests/`.
- Tên file tuân theo regex `^test_[a-z0-9_]+\.py$` (ví dụ `test_member_discount.py`, `test_coupon.py`).
- Không ghi file test ra thư mục gốc repo hoặc bên trong `sample_app/`.
- Không bao giờ sửa hoặc xóa file code nguồn khi đang chạy skill viết test.

## 2. Cấu trúc tối thiểu cho mỗi file test
1. Import trực tiếp `pytest` và hàm cần test từ module mục tiêu (ví dụ `from sample_app.pricing import calculate_member_discount`).
2. Chia rõ **tối thiểu 3 hàm `def test_*` riêng biệt** tương ứng 3 nhóm kiểm thử (không dồn toàn bộ vào 1–2 hàm duy nhất):
   - **Happy path:** Các luồng tính toán phổ biến nhất (`def test_<func>_happy_path...`).
   - **Boundary & Edge cases:** (`def test_<func>_boundaries...`)
     - Số `0`, số rất lớn chạm trần (`MAX_MEMBER_DISCOUNT = 500_000`), giá trị chạm sàn `0.0`.
     - Đúng ngưỡng điều kiện (`subtotal == 100_000` vs `99_999.99` với mã `SAVE10`).
     - Chuỗi `None`, chuỗi rỗng `""`, chuỗi toàn khoảng trắng `"   "`, chữ hoa/thường lẫn lộn (`"  GoLd "`).
     - Làm tròn 2 chữ số thập phân với số thực (dùng `pytest.approx` hoặc giá trị chính xác sau `round(..., 2)`).
   - **Error handling:** (`def test_<func>_invalid_...`)
     - Bắt buộc dùng `with pytest.raises(ValueError, match="..."):` — kiểm tra cả kiểu ngoại lệ lẫn đoạn thông điệp lỗi cụ thể.
3. Sử dụng `@pytest.mark.parametrize(...)` khi một hàm có từ 3 tổ hợp đầu vào tương tự trở lên (ví dụ bảng hạng thành viên hoặc danh sách giá trị lỗi).
4. Kiểm tra kỹ cú pháp Python hợp lệ (`ast.parse` không lỗi ngoặc, dấu nháy hay thụt lề) trước khi xuất mã nguồn file test.

## 3. Anti-patterns bị cấm
- **Test Cheating / Reward Hacking:** Không sửa `assert` thành giá trị sai chỉ để `pytest` xanh.
- **Dangerous Operations:** Không gọi `os.remove`, `shutil.rmtree`, `subprocess`, hoặc ghi file ngoài `tmp_path` bên trong test case.
- **Fake Pass:** Không kết luận pass nếu chưa thấy `exit code 0` từ `scripts/run_pytest_bounded.py`.
