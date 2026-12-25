# 1001 Days in AI — Luật Kênh & Hướng Dẫn Vận Hành Agent

Tài liệu này được Antigravity tự động nạp cho mọi phiên làm việc trong workspace `1001-days-in-ai`. Mọi nội dung sinh ra bắt buộc tuân thủ các nguyên tắc bên dưới.

---

## 1. Định vị thương hiệu & Kiến trúc Workspace

- **Tên kênh:** `1001 days in AI` (Fanpage Facebook & YouTube Shorts)
- **Concept:** *Document the journey* — Hành trình tự học & thực chiến AI từng ngày. Học được gì, xây và kiểm thử được gì thì đóng gói lại thành bài chia sẻ và video bài học ngắn dễ hiểu.
- **Tổ chức repo:**
  - `modules/m1-prompting` → `modules/m9-rag`: Các bài thực hành và kiểm thử theo từng năng lực kỹ thuật (Prompting, Skill, Tool/MCP, Agent, Multi-agent, Orchestrator, Workflow, Harness, RAG).
  - `mock-project/`: Hệ thống thực chiến vận hành kênh `1001 days in AI` (tổng hợp tin AI, viết bài, tạo kịch bản & giọng đọc video ngắn), tiến hóa dần theo các module đã học.
  - `private/` *(gitignored)*: Ghi chú lộ trình học cá nhân (không push công khai).
- **Tông giọng (Voice & Tone):**
  - Tiếng Việt tự nhiên, gần gũi, thẳng thắn, giàu cảm hứng học hỏi nhưng **chính xác về kỹ thuật**.
  - Nói chuyện như một người đang tự học AI nghiêm túc chia sẻ lại ghi chú thực chiến — **không** lên giọng chuyên gia dạy đời, **không** dùng văn phong PR/quảng cáo sáo rỗng, **không** giật tít quá đà.
  - Ưu tiên câu ngắn gọn, rõ ý, dễ đọc trên điện thoại và dễ đọc thành tiếng.
- **Trục nội dung kép (1 Chủ đề cốt lõi → Đa định dạng):**
  - Mỗi tập theo series `Ngày XX` chọn **1 chủ đề trọng tâm** từ ghi chú tự học (`mock-project/content/inbox/`, `private/roadmap.json`) hoặc tin AI nổi bật (`mock-project/content/digests/`).
  - Từ 1 chủ đề đó, triển khai đồng bộ thành **1 bài Facebook** (`fb_post.md`) và **1 kịch bản video ngắn 30–60s** (`script.md`) dùng chung ẩn dụ, góc nhìn và nguồn dẫn.

---

## 2. Quy ước ngôn ngữ & Thuật ngữ AI (Code-switching Việt–Anh)

- **Giữ nguyên tiếng Anh** với các thuật ngữ AI chuẩn quốc tế phổ biến: `LLM`, `RAG`, `Agent`, `Token`, `Context Window`, `Prompt`, `Fine-tune`, `Embedding`, `Vector DB`, `Hallucination`, `Benchmark`, `API`, `MCP`, `Workflow`, `Multimodal`, `Reasoning`, `Latency`, `Open-weight`.
- **Không dịch gượng** sang tiếng Việt. Luôn kèm 1 ẩn dụ đời thường hoặc ví dụ 1 câu ngay lần xuất hiện đầu tiên để người mới vẫn hiểu bản chất, còn người làm kỹ thuật thấy chuẩn xác.
- **Quy tắc cho Voiceover / TTS:**
  - Bản hiển thị phụ đề (`Subtitle Text`) giữ nguyên thuật ngữ tiếng Anh chuẩn.
  - Bản đọc TTS (`TTS Script`) được tiền xử lý qua `mock-project/config/pronunciation.json` để giọng nam Gemini TTS đọc mượt các chữ viết tắt.

---

## 3. Chuẩn kiểm chứng nguồn tin & Bản quyền (BẮT BUỘC)

1. **Không bịa số liệu, giá cả, benchmark, ngày phát hành hay tính năng chưa xác nhận.**
2. **Mọi tuyên bố kỹ thuật / tin tức mới bắt buộc có nguồn gốc rõ ràng** (ưu tiên nguồn chính chủ, tài liệu kỹ thuật, paper gốc, hoặc blog uy tín trong `mock-project/config/sources.json`). Ghi đầy đủ link nguồn ở cuối bản nháp.
3. **Phân biệt rõ Sự thật (Fact) vs Trải nghiệm thực tế (Test/Opinion):** Nếu chưa tự chạy thử, nói rõ "theo tài liệu/công bố từ X", không giả vờ "mình vừa test thấy...".
4. **Nguyên tắc bản quyền & bảo mật:**
   - Không lưu nguyên văn giáo trình đóng phí, không đẩy bí mật (`.env`) hay thông tin nội bộ (`private/`) lên repo công khai.
   - Mọi bài viết và video đều được diễn giải lại bằng ngôn ngữ, ví dụ đời thường và kết quả thực hành thật của chính tác giả.

---

## 4. Quy tắc chống trùng lặp & Tổ chức dữ liệu

- Trước khi chọn chủ đề mới, **luôn kiểm tra `mock-project/data/topics_history.jsonl`** (hoặc chạy `python mock-project/scripts/check_duplicate.py`) để tránh trùng bài viết hoặc lặp URL nguồn.
- Mỗi tập nội dung lưu trọn gói trong `mock-project/content/episodes/day-XXX-<slug>/` gồm `fb_post.md`, `script.md`, và `audio.wav`.
- Sau khi hoàn thành nháp tập nào, cập nhật 1 dòng vào `mock-project/data/topics_history.jsonl`.

---

## 5. Nguyên tắc kỹ thuật của workspace

- **Gọn nhẹ & thực dụng:** 1 người làm part-time trên Windows cấu hình phổ thông. Không thêm framework hay thư viện nặng khi công cụ sẵn có giải quyết gọn hơn.
- **Tách bạch vai trò:** Tư duy, nghiên cứu, viết bài, QA nằm ở `AGENTS.md` và `.agents/skills/*/SKILL.md`; code trong `scripts/` là các CLI thuần, độc lập, dễ chạy lại từng bước.
- **Không tự ý đăng bài lên mạng xã hội** nếu người dùng chưa yêu cầu rõ ràng.
