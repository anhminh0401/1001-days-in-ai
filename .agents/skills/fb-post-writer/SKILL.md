---
name: fb-post-writer
description: Chuyển hóa tin tức AI (mock-project/content/digests/), ghi chú học tập, hoặc ghi chép cá nhân (mock-project/content/inbox/) thành bài đăng Facebook Fanpage chuẩn phong cách 1001 days in AI (Text hoặc Carousel).
---

# Skill: Facebook Post Writer (1001 days in AI)

## Khi nào sử dụng
- Người dùng muốn viết bài Facebook từ 1 tin AI, 1 bài thực hành trong `modules/`, hoặc 1 ghi chú trong `mock-project/content/inbox/`.

## Quy trình thực hiện (5 bước)

1. **Xác định đầu vào & Chống trùng lặp:**
   - Đọc nguồn đầu vào (`mock-project/content/digests/`, `mock-project/content/inbox/`, kết quả thực hành trong `modules/`, hoặc `private/roadmap.json` nếu có).
   - Đọc `mock-project/data/topics_history.jsonl` để xác định `Ngày XX` tiếp theo và kiểm tra trùng qua `python mock-project/scripts/check_duplicate.py`.
2. **Kiểm tra nguyên tắc nguồn & bản quyền (`AGENTS.md`):**
   - Diễn giải lại hoàn toàn bằng ngôn ngữ, ví dụ đời thường và kết quả thực hành thật của tác giả; tuyệt đối không chép nguyên văn tài liệu đóng phí hay bịa kết quả test.
3. **Soạn bài theo đúng cấu trúc `mock-project/templates/fb_post.md`:**
   - Hook mạnh 1–2 dòng đầu, đoạn ngắn dễ đọc trên điện thoại, code-switching Việt–Anh kèm ẩn dụ đời thường, 3–4 gạch đầu dòng thực chiến + câu hỏi mở.
   - Nếu phù hợp trực quan hóa, soạn thêm dàn ý Carousel 5–7 slide.
4. **Lưu file & Ghi lịch sử:**
   - Lưu vào `mock-project/content/episodes/day-XXX-<slug>/fb_post.md`.
   - Cập nhật `mock-project/data/topics_history.jsonl` bằng `python mock-project/scripts/check_duplicate.py --add ...`.
5. **QA Checklist:** Kiểm tra hook, ẩn dụ thuật ngữ, link nguồn đầy đủ và giọng văn tự nhiên.
