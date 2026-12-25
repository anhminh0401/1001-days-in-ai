---
name: short-lesson-video
description: Viết kịch bản video bài học ngắn 9:16 (30-60s) cho series Ngày XX của 1001 days in AI, chuẩn bị bảng phân cảnh slide và tạo file giọng đọc bằng Gemini Flash TTS (hoặc nạp file thu âm giọng thật).
---

# Skill: Short Lesson Video (1001 days in AI)

## Khi nào sử dụng
- Người dùng muốn tạo kịch bản video ngắn 30–60s (YouTube Shorts / Reels), sinh audio voiceover bằng Gemini Flash TTS, hoặc nạp file giọng thu thật vào tập `Ngày XX`.

## Quy trình thực hiện (5 bước)

1. **Tái sử dụng trục nội dung:** Nếu `mock-project/content/episodes/day-XXX-<slug>/fb_post.md` đã tồn tại, đọc nó trước để dùng chung ẩn dụ, góc nhìn và nguồn dẫn.
2. **Viết kịch bản 30–60s theo `mock-project/templates/video_lesson_60s.md`:**
   - Dạy đúng 1 ý cốt lõi (~120–185 âm tiết tiếng Việt ≈ 35–52 giây).
   - Đặt lời đọc sạch trong khối `<!-- TTS_START --> ... <!-- TTS_END -->` và viết đầy đủ bảng Storyboard.
3. **Kiểm tra phát âm thuật ngữ Việt–Anh:** Kiểm tra các chữ viết tắt mới trong `mock-project/config/pronunciation.json`.
4. **Tạo hoặc nạp file Audio (`audio.wav`):**
   - Mặc định (Gemini Flash TTS — giọng nam):
     ```powershell
     .\.venv\Scripts\python.exe mock-project\scripts\tts_gemini.py --input mock-project\content\episodes\day-XXX-<slug>\script.md --output mock-project\content\episodes\day-XXX-<slug>\audio.wav
     ```
   - Chế độ giọng thu thật:
     ```powershell
     .\.venv\Scripts\python.exe mock-project\scripts\tts_gemini.py --voice-file path\to\recording.wav --output mock-project\content\episodes\day-XXX-<slug>\audio.wav
     ```
5. **Lưu & Cập nhật tracking:** Đảm bảo `script.md` và `audio.wav` nằm trong `mock-project/content/episodes/day-XXX-<slug>/` và cập nhật `mock-project/data/topics_history.jsonl`.
