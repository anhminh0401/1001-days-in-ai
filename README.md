# 1001 Days in AI — AI Engineering Journey & Real-World Content Automation

Repository công khai ghi lại hành trình học, thực hành và ứng dụng **AI Engineering** vào thực tế: vừa hệ thống hóa các bài thực hành cốt lõi từ **Prompting → Skill → Tool/MCP → Agent → Multi-agent → Orchestrator → Workflow → Harness → RAG**, vừa xây dựng **Mock Project thực chiến** — quy trình tự động hóa hỗ trợ vận hành Fanpage & YouTube Shorts **1001 days in AI**.

---

## Cấu trúc Repository

```text
1001-days-in-ai/
├── AGENTS.md                  # Luật vận hành kênh & quy chuẩn Agent (Antigravity auto-load)
├── .agents/skills/            # 3 Agent Skills thực chiến (ai-news-digest, fb-post-writer, short-lesson-video)
├── modules/                   # Các bài thực hành & kiểm thử theo từng module
│   ├── m1-prompting/          # [Đang hoàn thiện] Bug Ticket Triage mini app (P01, P02, P03)
│   ├── m2-skill/              # Agent Skill anatomy, testing, trigger & lifecycle (S01, S03–S07)
│   ├── m3-tool-mcp/           # Tool schemas, MCP server & permissions (T01–T03)
│   ├── m4-agent/              # Agent loop, planning, eval, guardrails, observability (A01–A08)
│   ├── m5-multi-agent/        # Multiplexing, delegation contracts, reconciliation (M01–M03)
│   ├── m6-orchestrator/       # Routing, retries/budgets, evaluator-aggregator (O01–O03)
│   ├── m7-workflow/           # Prompt chaining, parallel evaluators, shipped solution (W01–W03)
│   ├── m8-harness/            # Agent harness basics & 3-level skill loading (H01–H02)
│   └── m9-rag/                # Retrieval pipeline & groundedness evaluation (R01–R02)
└── mock-project/              # Dự án thực chiến: Flow tự động hóa kênh "1001 days in AI"
    ├── config/                # Nguồn tin AI, cấu hình giọng nam Gemini TTS, từ điển phát âm
    ├── templates/             # Mẫu bản tin ngày, bài Facebook (Text/Carousel), kịch bản video 60s
    ├── scripts/               # CLI thuần: fetch_rss.py, check_duplicate.py, tts_gemini.py
    ├── data/                  # topics_history.jsonl (chống trùng chủ đề & URL nguồn)
    └── content/               # digests/, episodes/, inbox/
```

---

## Tiến độ từng Module & Mock Project

| Hạng mục | Trạng thái | Thư mục & Bằng chứng |
| :--- | :---: | :--- |
| **M1 — Prompting (`P01`, `P02`, `P03`)** | ✅ Sẵn sàng | [`modules/m1-prompting/`](./modules/m1-prompting/) — Mini app FastAPI + SQLite `CHECK` + Eval 12 holdout + 8 ca Injection |
| **M2 — Skill (`S01`, `S03–S07`)** | 🔜 Tiếp theo | [`modules/m2-skill/`](./modules/m2-skill/) |
| **M3 — Tool Calling & MCP (`T01–T03`)** | ⏳ Kế hoạch | [`modules/m3-tool-mcp/`](./modules/m3-tool-mcp/) |
| **M4 — Agent (`A01–A08`)** | ⏳ Kế hoạch | [`modules/m4-agent/`](./modules/m4-agent/) |
| **M5 — Multi-agent (`M01–M03`)** | ⏳ Kế hoạch | [`modules/m5-multi-agent/`](./modules/m5-multi-agent/) |
| **M6 — Orchestrator (`O01–O03`)** | ⏳ Kế hoạch | [`modules/m6-orchestrator/`](./modules/m6-orchestrator/) |
| **M7 — Workflow (`W01–W03`)** | ⏳ Kế hoạch | [`modules/m7-workflow/`](./modules/m7-workflow/) |
| **M8 — Harness (`H01–H02`)** | ⏳ Kế hoạch | [`modules/m8-harness/`](./modules/m8-harness/) |
| **M9 — RAG (`R01–R02`)** | ⏳ Kế hoạch | [`modules/m9-rag/`](./modules/m9-rag/) |
| **Mock Project — `1001 days in AI`** | 🚧 Giai đoạn 1 | [`mock-project/`](./mock-project/) — Pipeline nội dung Fanpage & YouTube Shorts |

---

## Thiết lập môi trường (1 lần duy nhất)

```powershell
# 1. Tạo môi trường ảo và cài thư viện
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt

# 2. Tạo file .env từ mẫu và điền GEMINI_API_KEY miễn phí từ Google AI Studio
Copy-Item .env.example .env
```

*(Các file `.env`, `private/`, `*.db`, `*.wav`, `*.mp4` đều được loại trừ trong `.gitignore` để bảo mật API key và dữ liệu cá nhân.)*
