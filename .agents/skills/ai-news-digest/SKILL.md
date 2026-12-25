---
name: ai-news-digest
description: Thu thập, lọc nhiễu và kiểm chứng tin tức AI nổi bật (model mới, công cụ thực chiến, nghiên cứu dễ áp dụng) từ RSS và nguồn chính chủ, kiểm tra trùng lặp với lịch sử kênh và lưu bản tin ngày vào mock-project/content/digests/.
---

# Skill: AI News Digest (1001 days in AI)

## Khi nào sử dụng
- Người dùng yêu cầu tổng hợp tin AI hôm nay / tuần này, tìm chủ đề mới cho kênh, hoặc chạy tác vụ định kỳ buổi sáng.

## Quy trình thực hiện (5 bước)

1. **Kéo tin thô từ nguồn RSS & Hacker News:**
   ```powershell
   .\.venv\Scripts\python.exe mock-project\scripts\fetch_rss.py --hours 72 --limit 25
   ```
2. **Bổ sung nguồn chính chủ không có RSS ổn định:**
   Đọc `mock-project/config/sources.json` (mục `web_sources_for_search`), dùng `search_web` quét nhanh tin mới nhất trong 72h từ Anthropic News, Google DeepMind, The Batch, và Hugging Face Daily Papers.
3. **Lọc nhiễu & Kiểm chứng nguồn gốc:**
   - Loại bỏ tin đồn, bài clickbait, bài PR không có sản phẩm/demo thật.
   - Ưu tiên tối đa **3–5 tin giá trị nhất** cho người tự học & thực chiến AI; mọi số liệu bám sát link nguồn gốc.
4. **Kiểm tra trùng lặp & Gắn kết lộ trình học:**
   - Đọc `mock-project/data/topics_history.jsonl` (hoặc chạy `python mock-project/scripts/check_duplicate.py --title "..." --url "..."`) để loại tin trùng.
   - Nếu có `private/roadmap.json` trên máy local, gợi ý cách nối tin vào module đang học.
5. **Xuất bản tin ngày:**
   - Tạo file `mock-project/content/digests/YYYY-MM-DD.md` theo đúng mẫu `mock-project/templates/news_digest.md`.
   - Tóm gọn 3–5 dòng cho người dùng và đề xuất **1 chủ đề tốt nhất** để triển khai thành gói nội dung `Ngày XX`.
