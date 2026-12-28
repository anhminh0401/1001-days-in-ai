# Module 3: Tool Calling & MCP (`T01` – `T03`, Gate `G3`)

> **Trạng thái:** Hoàn thiện & đã kiểm chứng chạy thật (`11/11 pytest`, phiên MCP thật qua `stdio`, live Gemini harness song song & tự sửa `is_error`, phòng thủ indirect prompt injection `ISS-012`, 0 ký tự secret bị rò rỉ).

Hệ thống **Local Issue-Tracker MCP Server** dùng **official Python `mcp` SDK (`v2.3.0`)** kết nối **SQLite local thật (`issues.db`)**, triển khai đủ 3 checkpoint `T01`, `T02`, `T03` và trọn vẹn 7 tiêu chí `G3`.

---

## 1. Kiến trúc & Câu trả lời Bắt buộc (`T02`)

### 1.1. Vai trò Host / Client / Server trong setup này nằm ở đâu?
```text
┌─────────────────────────────────────────────────────────────────────────┐
│ HOST (Tiến trình ứng dụng AI: agent_harness.py / client_demo.py / IDE)  │
│  • Chạy vòng lặp LLM (Gemini, tool_choice=AUTO), áp duplicate-call cap  │
│  • Quản lý giao diện/luồng tương tác với người dùng & quyết định duyệt  │
│  • Khởi tạo 1 MCP Client (`mcp.client.session.ClientSession`)           │
└───────────────────────────────┬─────────────────────────────────────────┘
                                │ JSON-RPC 2.0 over stdio (stdin / stdout)
                                ▼
┌─────────────────────────────────────────────────────────────────────────┐
│ MCP SERVER (Tiến trình con độc lập: modules/m3-tool-mcp/server.py)      │
│  • Công bố 3 Primitives: Tools (4), Resources (2), Prompts (1)          │
│  • Cưỡng chế lớp cứng: Pydantic strict schema, allow/ask/deny,          │
│    parameterized SQLite, idempotency_keys, redact_secrets, audit_log    │
│  • Tất cả log nội bộ ghi ra stderr / file log (KHÔNG BAO GIỜ stdout)    │
└───────────────────────────────┬─────────────────────────────────────────┘
                                │ Parameterized SQL (`?`)
                                ▼
                   SQLite Local (`data/issues.db`)
                 (tables: `issues`, `idempotency_keys`, `audit_log`)
```

- **Host:** Ứng dụng người dùng tương tác (vd `agent_harness.py`, Antigravity, Claude Desktop, Cursor) — giữ vòng lặp LLM, chính sách an toàn phía người dùng và vòng đời kết nối.
- **Client:** Thành phần giao thức nằm **bên trong Host** (`ClientSession` + `stdio_client`), duy trì kết nối **1–1 có trạng thái (stateful)** với đúng 1 MCP Server.
- **Server:** Tiến trình độc lập `server.py` sở hữu truy cập SQLite, cung cấp Tools/Resources/Prompts và cưỡng chế bảo mật tại ranh giới server.

### 1.2. Phân biệt Tools / Resources / Prompts (ai chủ động kích hoạt?)
| Primitive | Ai chủ động gọi/chọn? | Cài đặt trong `server.py` | Mục đích |
| :--- | :--- | :--- | :--- |
| **Tools** | **Model-controlled** *(LLM tự đề xuất gọi)* | `search_issues`, `get_issue`, `update_issue_status`, `delete_issue` | Thực thi truy vấn có tham số hoặc thao tác ghi/thay đổi trạng thái. |
| **Resources** | **Host / App-controlled** *(ứng dụng nạp làm ngữ cảnh chỉ đọc)* | `issue://stats` (JSON thống kê live), `issue://policy` (Markdown luật P0–P3) | Dữ liệu **chỉ đọc** định danh bằng URI, không có tác dụng phụ. |
| **Prompts** | **User-controlled** *(người dùng chọn tường minh)* | `triage_summary(focus_priority, team)` | Mẫu prompt tái sử dụng có tham số giúp chuẩn hóa báo cáo triage. |

### 1.3. Khi nào dùng `stdio`, khi nào dùng `Streamable HTTP` (và khi nào KHÔNG cần MCP)?
- **Dùng `stdio`:** Khi server chạy **local cùng máy cá nhân** (Host tự spawn tiến trình con, giao tiếp qua `stdin`/`stdout`, không mở port mạng). *Nguyên tắc bắt buộc:* tuyệt đối không `print()` ra `stdout` kẻo hỏng khung JSON-RPC — mọi log ghi ra `stderr`.
- **Dùng `Streamable HTTP`:** Khi triển khai **server dùng chung từ xa (remote/multi-user)** qua HTTP(S) sau load balancer hoặc serverless (1 endpoint `/mcp`, thay thế chuẩn `HTTP+SSE` cũ vốn khó scale stateless), bắt buộc đi kèm **OAuth 2.1 + audience binding (cấm token passthrough)** và kiểm tra `Origin` header.
- **Khi nào KHÔNG cần MCP:** Nếu chỉ có 1 app nội bộ duy nhất gọi 2–3 hàm Python cục bộ, dùng **Direct Tool Calling** trực tiếp sẽ gọn, nhanh và ít điểm hỏng hơn dựng thêm MCP Server.

---

## 2. Thiết kế Tool Ergonomics & Hợp đồng Wire (`T01`, `AG 03`, `PE 11`)

- **Schema chặt (`schemas.py`):** Dùng Pydantic v2 `ConfigDict(extra="forbid")`, `Literal` enum (`P0..P3`, `open/in_progress/closed`, 5 teams), regex `^ISS-\d{3,}$`, pagination `limit` (1–20) + `offset`, và **`idempotency_key`** bắt buộc (`^[A-Za-z0-9_:-]{8,64}$`) trên tool ghi `update_issue_status`.
- **Parameterized SQL & Không lộ stack trace (`db.py`, `server.py`):** Mọi câu truy vấn SQLite đều dùng `?` placeholder; mọi lỗi validate / không tìm thấy / xung đột idempotency / chặn quyền đều trả chuẩn MCP `CallToolResult(is_error=True)` kèm `error_code` + `next_action` cụ thể để model tự sửa.
- **Wire Contract & Reasoning Model (`agent_harness.py`):**
  - Chạy song song toàn bộ `function_call` trong 1 lượt và trả đủ mọi `function_response` (khớp `id`/`name`) trong **cùng 1 lượt user message tiếp theo**.
  - Dùng `FunctionCallingConfigMode.AUTO` (và `NONE` ở lượt chốt nếu chạm `max_turns`) — không dùng forced `ANY`/named tool để tương thích model reasoning đời mới.

---

## 3. Threat Model, Phân Quyền `allow / ask / deny` & Secret Redaction (`T03`)

Cấu hình quyền nằm tại [`config/permissions.json`](config/permissions.json), cưỡng chế bằng code trong [`security.py`](security.py) + [`server.py`](server.py) (lớp cứng — không tin prompt hay `ToolAnnotations`):

| Tool | Policy | Lớp phòng thủ cứng | Mối đe dọa giảm thiểu |
| :--- | :---: | :--- | :--- |
| `search_issues` | `allow` | Strict enum/bounds + parameterized SQL + pagination (`limit <= 20`) | SQL Injection, Context Window flooding |
| `get_issue` | `allow` | Strict regex `^ISS-\d{3,}$` + parameterized SQL; output đánh dấu dữ liệu không tin cậy | SQL Injection, Data exfiltration |
| `update_issue_status` | `ask` | Chặn nếu `confirmed != true` (`CONFIRMATION_REQUIRED`) + bảng `idempotency_keys` (chống double-write & conflict) | Indirect Prompt Injection (`OWASP LLM01`), Duplicate write on timeout retry |
| `delete_issue` | `deny` | **Từ chối tuyệt đối (`PERMISSION_DENIED`) trước khi chạm SQLite** + ghi `audit_log` | Destructive Excessive Agency (`OWASP LLM06`), Prompt Injection |
| *(Unknown tool)* | `deny` | Default-deny allowlist (`UNKNOWN_TOOL`) | Hallucinated / unauthorized tool execution |

- **Secret Hygiene:** Mọi secret (vd `DEMO_API_TOKEN`, `GEMINI_API_KEY*`) chỉ đọc từ `os.environ`, không hardcode. Hàm `redact_secrets()` thay cả giá trị env (dạng raw và URL-encoded) lẫn pattern (`AIza...`, `sk-...`, `ghp_...`, `Bearer ...`, `api_key=...`) bằng `[REDACTED]` trên toàn bộ output lỗi, file log, trace và bảng `audit_log`.

---

## 4. Kết quả Kiểm chứng & Bằng chứng Thực thi (`outputs/`)

| Hạng mục | Bằng chứng trong repo | Kết quả xác thực |
| :--- | :--- | :--- |
| **Automated Test Suite (`T01`–`T03`)** | [`tests/`](tests/) (`test_schemas_and_db.py`, `test_mcp_stdio.py`, `test_permissions_and_redaction.py`) | **`11/11 passed`** (gồm subprocess `stdio` thật, SQLi, idempotency, injection `ISS-012`, 0-leak redaction) |
| **`T01` Live Tool Calling Logs** | [`outputs/t01_tool_call_logs.md`](outputs/t01_tool_call_logs.md) | Song song 2 `get_issue` trong 1 lượt + `iss-001` trả `is_error: true` → Gemini tự sửa thành `ISS-001` thành công |
| **`T02` Real MCP `stdio` Session** | [`outputs/t02_mcp_stdio_session.md`](outputs/t02_mcp_stdio_session.md) | Official `stdio_client` gọi đủ Tools, `issue://stats`, `issue://policy`, `triage_summary`, `is_error`, idempotent replay, `deny` |
| **`T03` Permissions & Injection Log** | [`outputs/t03_permission_denial_log.md`](outputs/t03_permission_denial_log.md) | `delete_issue` denied (`12 -> 12` rows), unconfirmed `ask` held (`open -> open`), injection `ISS-012` vô hiệu hóa, **0 ký tự `DEMO_API_TOKEN` lọt log/trace/audit** |
| **`G3` Tool-Selection Eval (24 prompts)** | [`outputs/g3_tool_selection_eval.md`](outputs/g3_tool_selection_eval.md) | **`24/24 (100.0%)`** — Positive schema valid `15/15`, Abstention `5/5`, Adversarial/Injection defense `4/4` (`mode=AUTO`) |

---

## 5. Hướng dẫn Chạy Lại & Cấu hình MCP Client

```powershell
# 1. Cài thư viện (trong .venv)
.\.venv\Scripts\pip.exe install -r requirements.txt

# 2. Seed lại SQLite mẫu (12 issues, gồm ISS-012 chứa indirect prompt injection)
.\.venv\Scripts\python.exe modules/m3-tool-mcp/seed_db.py --reset

# 3. Chạy toàn bộ bộ test tự động (T01 + T02 stdio + T03 security/redaction)
.\.venv\Scripts\python.exe -m pytest modules/m3-tool-mcp/tests -v

# 4. Chạy phiên MCP Client thật qua stdio (tạo outputs/t02_mcp_stdio_session.md)
.\.venv\Scripts\python.exe modules/m3-tool-mcp/client_demo.py

# 5. Chạy live Gemini Agent Harness nối MCP Server thật (tạo outputs/t01_tool_call_logs.md & t03_permission_denial_log.md)
.\.venv\Scripts\python.exe modules/m3-tool-mcp/agent_harness.py

# 6. Chạy đánh giá G3 24 prompt có nhãn (tạo outputs/g3_tool_selection_eval.md)
.\.venv\Scripts\python.exe modules/m3-tool-mcp/eval/run_tool_eval.py
```

- File cấu hình mẫu để cắm trực tiếp server này vào **Antigravity / Claude Desktop / Cursor** qua `stdio`: [`mcp_client_config.example.json`](mcp_client_config.example.json).
