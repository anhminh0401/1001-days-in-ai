# Mock Project — Hệ Thống Tự Động Hóa Kênh "1001 days in AI"

Dự án ứng dụng thực tế toàn bộ kiến thức AI Engineering (`Prompting`, `Skill`, `Tool/MCP`, `Agent`, `Workflow`, `RAG`) để hỗ trợ 1 người vận hành part-time kênh **Fanpage Facebook** và **YouTube Shorts** `1001 days in AI`.

## 3 Luồng cốt lõi (Giai đoạn 1)

1. **Tổng hợp tin AI (`ai-news-digest`):** Kéo tin từ RSS chính chủ + Hacker News (`scripts/fetch_rss.py`), kiểm chứng nguồn gốc, chống trùng với `data/topics_history.jsonl`, xuất bản tin chọn lọc vào `content/digests/`.
2. **Viết bài chia sẻ (`fb-post-writer`):** Biến tin AI hoặc ghi chép tự học thành bài Facebook chuẩn mobile-first (Text hoặc Carousel 5–7 slide) theo mẫu `templates/fb_post.md`.
3. **Video bài học ngắn 9:16 (`short-lesson-video`):** Viết kịch bản 30–60s dùng chung ẩn dụ, chuẩn bị bảng phân cảnh slide và sinh giọng đọc nam Việt–Anh bằng Gemini Flash TTS (`scripts/tts_gemini.py`, hỗ trợ nạp file giọng thu thật qua `--voice-file`).

## Lệnh vận hành nhanh

```powershell
# Kéo tin AI mới nhất từ nguồn RSS uy tín
.\.venv\Scripts\python.exe mock-project\scripts\fetch_rss.py --hours 72

# Kiểm tra trùng lặp chủ đề / URL nguồn
.\.venv\Scripts\python.exe mock-project\scripts\check_duplicate.py --list

# Test đọc thử kịch bản mẫu bằng giọng nam Gemini Flash TTS
.\.venv\Scripts\python.exe mock-project\scripts\tts_gemini.py --input mock-project\content\episodes\day-000-tts-test\script.md --output mock-project\content\episodes\day-000-tts-test\audio.wav
```
