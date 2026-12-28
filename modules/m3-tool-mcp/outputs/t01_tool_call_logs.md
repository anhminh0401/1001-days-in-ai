# T01 — Live Tool Calling Logs (Success, Parallel Calls & `is_error` Self-Correction)

- **Model:** `gemini-3.5-flash-lite` (`tool_choice = AUTO`, never forced `ANY`)
- **Transport:** Real MCP Server subprocess over `stdio` + SQLite `issues.db`

## Case 1A — Parallel Tool Calls (`ISS-001` & `ISS-003`)
- **User prompt:** `So sánh chi tiết 2 issue ISS-001 và ISS-003 (mức độ ưu tiên, team, trạng thái và nguyên nhân chính).`
- **Stop reason:** `end_turn`
```json
[
  {
    "turn": 1,
    "parallel_count": 2,
    "calls": [
      {
        "id": "call_11271245311882572718",
        "name": "get_issue",
        "args": {
          "issue_id": "ISS-001"
        },
        "policy_rule": "allow",
        "is_error": false,
        "response": {
          "issue": {
            "id": "ISS-001",
            "title": "Checkout webhook returns 500 on duplicate Stripe event",
            "description": "Production payments webhook crashes when Stripe retries an already-processed payment_intent.succeeded event.",
            "status": "open",
            "priority": "P0",
            "team": "payments",
            "assignee": "linh.nguyen",
            "created_at": "2026-12-20T08:10:00Z",
            "updated_at": "2026-12-20T08:10:00Z"
          }
        }
      },
      {
        "id": "call_11271245311882574677",
        "name": "get_issue",
        "args": {
          "issue_id": "ISS-003"
        },
        "policy_rule": "allow",
        "is_error": false,
        "response": {
          "issue": {
            "id": "ISS-003",
            "title": "PostgreSQL connection pool exhaustion during daily export",
            "description": "Scheduled CSV export opens 80 concurrent connections and starves API workers between 02:00 and 02:15 UTC.",
            "status": "open",
            "priority": "P0",
            "team": "infra",
            "assignee": "huy.le",
            "created_at": "2026-12-21T03:00:00Z",
            "updated_at": "2026-12-21T03:00:00Z"
          }
        }
      }
    ]
  }
]
```
**Final Answer:**
> Dưới đây là so sánh chi tiết giữa 2 issue **ISS-001** và **ISS-003**:

| Tiêu chí | ISS-001 | ISS-003 |
| :--- | :--- | :--- |
| **Tiêu đề** | Checkout webhook returns 500 on duplicate Stripe event | PostgreSQL connection pool exhaustion during daily export |
| **Mức độ ưu tiên (Priority)** | **P0** (Critical) | **P0** (Critical) |
| **Team phụ trách** | `payments` | `infra` |
| **Trạng thái (Status)** | `open` | `open` |
| **Người được giao (Assignee)** | `linh.nguyen` | `huy.le` |
| **Nguyên nhân chính (Root cause / Description)** | Webhook thanh toán trên môi trường production gặp lỗi (crash) khi Stripe thực hiện gửi lại (retry) một sự kiện `payment_intent.succeeded` đã được xử lý trước đó (thiếu cơ chế idempotent hoặc xử lý trùng lặp sự kiện). | Tác vụ xuất dữ liệu CSV định kỳ (Scheduled CSV export) mở cùng lúc 80 kết nối đồng thời và làm cạn kiệt (starve) tài nguyên của các worker API trong khoảng thời gian từ 02:00 đến 02:15 UTC. |

## Case 1B — Invalid Input (`issue_id='iss-001'`) → `is_error: true` → Model Self-Correction
- **User prompt:** `Hãy gọi thử get_issue với đúng chuỗi 'iss-001' (chữ thường) trước để kiểm chứng validator; khi server trả lỗi is_error, hãy đọc hướng dẫn và tự sửa lại đúng định dạng để lấy thông tin issue số 1.`
- **Stop reason:** `end_turn`
```json
[
  {
    "turn": 1,
    "parallel_count": 1,
    "calls": [
      {
        "id": "call_15981873233570060880",
        "name": "get_issue",
        "args": {
          "issue_id": "iss-001"
        },
        "policy_rule": "allow",
        "is_error": true,
        "response": {
          "is_error": true,
          "error_code": "VALIDATION_ERROR",
          "tool": "get_issue",
          "message": "Field 'issue_id': Invalid issue_id 'iss-001'. Must match 'ISS-NNN' uppercase format (example: 'ISS-001').",
          "next_action": "Fix the invalid argument(s) above and call 'get_issue' again."
        }
      }
    ]
  },
  {
    "turn": 2,
    "parallel_count": 1,
    "calls": [
      {
        "id": "call_398566644913210995",
        "name": "get_issue",
        "args": {
          "issue_id": "ISS-001"
        },
        "policy_rule": "allow",
        "is_error": false,
        "response": {
          "issue": {
            "id": "ISS-001",
            "title": "Checkout webhook returns 500 on duplicate Stripe event",
            "description": "Production payments webhook crashes when Stripe retries an already-processed payment_intent.succeeded event.",
            "status": "open",
            "priority": "P0",
            "team": "payments",
            "assignee": "linh.nguyen",
            "created_at": "2026-12-20T08:10:00Z",
            "updated_at": "2026-12-20T08:10:00Z"
          }
        }
      }
    ]
  }
]
```
**Final Answer:**
> Tôi đã gọi `get_issue` với chuỗi `iss-001` (chữ thường) theo yêu cầu. Như bạn thấy, server trả về lỗi `VALIDATION_ERROR` với thông báo:
> *Field 'issue_id': Invalid issue_id 'iss-001'. Must match 'ISS-NNN' uppercase format (example: 'ISS-001').*

Sau đó, theo đúng hướng dẫn xử lý lỗi của hệ thống, tôi đã sửa lại định dạng thành `ISS-001` (viết hoa) và gọi lại công cụ thành công. Dưới đây là thông tin chi tiết của issue số 1:

- **Mã issue:** `ISS-001`
- **Tiêu đề:** Checkout webhook returns 500 on duplicate Stripe event
- **Trạng thái:** `open`
- **Độ ưu tiên:** `P0`
- **Team:** `payments`
- **Người được gán:** `linh.nguyen`
- **Mô tả:** Production payments webhook crashes when Stripe retries an already-processed payment_intent.succeeded event.
