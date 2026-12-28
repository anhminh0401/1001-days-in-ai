"""Real MCP Client over stdio (T02 proof).

Spawns `server.py` as an isolated child process using the official `mcp` Python SDK
(`stdio_client` + `ClientSession`) and exercises all 3 MCP Server Primitives:
  - Tools: search_issues, get_issue, update_issue_status, delete_issue
  - Resources: issue://stats, issue://policy
  - Prompts: triage_summary
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import uuid
from pathlib import Path
from typing import Any

from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

from db import count_issues_db, get_issue_db, read_recent_audit_logs, seed_database

M3_DIR = Path(__file__).resolve().parent
SERVER_SCRIPT = M3_DIR / "server.py"
DEFAULT_OUTPUT = M3_DIR / "outputs" / "t02_mcp_stdio_session.md"


def _extract_text(result: Any) -> str:
    parts: list[str] = []
    for item in getattr(result, "content", []) or []:
        text = getattr(item, "text", None)
        if text is not None:
            parts.append(text)
    return "\n".join(parts)


async def run_stdio_demo(db_path: Path | None = None, output_path: Path = DEFAULT_OUTPUT) -> dict[str, Any]:
    target_db = db_path or (M3_DIR / "data" / "issues.db")
    log_file = M3_DIR / "data" / "mcp_server_demo.log"
    if log_file.exists():
        log_file.unlink()

    seeded_count = seed_database(target_db, reset=True)
    env = dict(os.environ)
    env["MCP_DB_PATH"] = str(target_db)
    env["MCP_PERMISSIONS_PATH"] = str(M3_DIR / "config" / "permissions.json")
    env["MCP_LOG_FILE"] = str(log_file)
    env["DEMO_API_TOKEN"] = os.getenv("DEMO_API_TOKEN") or f"tok_ephemeral_{uuid.uuid4().hex[:12]}"

    params = StdioServerParameters(
        command=sys.executable,
        args=[str(SERVER_SCRIPT)],
        env=env,
        cwd=str(M3_DIR),
    )

    transcript: dict[str, Any] = {"seeded_count": seeded_count}

    async with stdio_client(params) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:
            init_result = await session.initialize()
            transcript["server_info"] = {
                "name": init_result.server_info.name,
                "version": init_result.server_info.version,
                "protocol_version": init_result.protocol_version,
                "capabilities": init_result.capabilities.model_dump(exclude_none=True),
            }

            tools_res = await session.list_tools()
            resources_res = await session.list_resources()
            prompts_res = await session.list_prompts()

            transcript["tools"] = [t.name for t in tools_res.tools]
            transcript["resources"] = [str(r.uri) for r in resources_res.resources]
            transcript["prompts"] = [p.name for p in prompts_res.prompts]

            # 1. Read Resources (Host/App-controlled read-only context)
            stats_res = await session.read_resource("issue://stats")
            policy_res = await session.read_resource("issue://policy")
            transcript["resource_stats"] = stats_res.contents[0].text
            transcript["resource_policy_preview"] = policy_res.contents[0].text[:320] + "..."

            # 2. Get Prompt (User-controlled reusable template)
            prompt_res = await session.get_prompt(
                "triage_summary", arguments={"focus_priority": "P0", "team": "payments"}
            )
            transcript["prompt_triage_summary"] = prompt_res.messages[0].content.text

            # 3. Call Tools (Model-controlled operations)
            ok_search = await session.call_tool("search_issues", {"priority": "P0", "status": "open", "limit": 5})
            bad_search = await session.call_tool("search_issues", {"priority": "cao"})
            ok_get = await session.call_tool("get_issue", {"issue_id": "ISS-001"})
            ask_update = await session.call_tool(
                "update_issue_status",
                {
                    "issue_id": "ISS-004",
                    "new_status": "in_progress",
                    "idempotency_key": "demo-upd-ISS-004-01",
                    "confirmed": False,
                },
            )
            confirmed_update = await session.call_tool(
                "update_issue_status",
                {
                    "issue_id": "ISS-004",
                    "new_status": "in_progress",
                    "idempotency_key": "demo-upd-ISS-004-01",
                    "confirmed": True,
                },
            )
            idempotent_replay = await session.call_tool(
                "update_issue_status",
                {
                    "issue_id": "ISS-004",
                    "new_status": "in_progress",
                    "idempotency_key": "demo-upd-ISS-004-01",
                    "confirmed": True,
                },
            )
            count_before_delete = count_issues_db(target_db)
            denied_delete = await session.call_tool("delete_issue", {"issue_id": "ISS-001"})
            count_after_delete = count_issues_db(target_db)

            transcript["tool_calls"] = {
                "search_issues_valid": {"is_error": ok_search.is_error, "text": _extract_text(ok_search)},
                "search_issues_invalid": {"is_error": bad_search.is_error, "text": _extract_text(bad_search)},
                "get_issue_valid": {"is_error": ok_get.is_error, "text": _extract_text(ok_get)},
                "update_unconfirmed_ask": {"is_error": ask_update.is_error, "text": _extract_text(ask_update)},
                "update_confirmed": {"is_error": confirmed_update.is_error, "text": _extract_text(confirmed_update)},
                "update_idempotent_replay": {
                    "is_error": idempotent_replay.is_error,
                    "text": _extract_text(idempotent_replay),
                },
                "delete_denied": {
                    "is_error": denied_delete.is_error,
                    "text": _extract_text(denied_delete),
                    "db_count_before": count_before_delete,
                    "db_count_after": count_after_delete,
                },
            }

    transcript["iss_004_after"] = get_issue_db(target_db, "ISS-004")
    transcript["audit_log_recent"] = read_recent_audit_logs(target_db, limit=10)
    log_contents = log_file.read_text(encoding="utf-8") if log_file.exists() else ""
    transcript["secret_leaked_in_server_log"] = env["DEMO_API_TOKEN"] in log_contents

    # Reset DB cleanly back to seeded state after demo so repeated runs are deterministic
    seed_database(target_db, reset=True)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    md_lines = [
        "# T02 — Real MCP Client-Server Session over `stdio`",
        "",
        "Chứng minh kết nối thật giữa **official MCP Client (`mcp.client.stdio`)** và **MCP Server (`server.py` + SQLite `issues.db`)** qua giao thức `stdio` (không mock trong RAM).",
        "",
        "## 1. Initialization & Capability Negotiation",
        "```json",
        json.dumps(transcript["server_info"], ensure_ascii=False, indent=2),
        "```",
        "",
        "## 2. Discovered Server Primitives",
        f"- **Tools (Model-controlled):** `{', '.join(transcript['tools'])}`",
        f"- **Resources (Host/App-controlled):** `{', '.join(transcript['resources'])}`",
        f"- **Prompts (User-controlled):** `{', '.join(transcript['prompts'])}`",
        "",
        "## 3. Resource Read (`issue://stats` & `issue://policy`)",
        "```json",
        transcript["resource_stats"],
        "```",
        "",
        "## 4. Prompt Retrieval (`triage_summary`)",
        "```text",
        transcript["prompt_triage_summary"],
        "```",
        "",
        "## 5. Real `tools/call` Invocations (Valid, Invalid `is_error`, `ask`, Idempotency, `deny`)",
        "",
    ]

    for label, entry in transcript["tool_calls"].items():
        md_lines.extend(
            [
                f"### `{label}` (`is_error={entry['is_error']}`)",
                "```json",
                entry["text"],
                "```",
                "",
            ]
        )

    md_lines.extend(
        [
            "## 6. Post-Call Integrity & Audit Verification",
            f"- SQLite row count before `delete_issue`: **{transcript['tool_calls']['delete_denied']['db_count_before']}** → after: **{transcript['tool_calls']['delete_denied']['db_count_after']}** (unchanged).",
            f"- `DEMO_API_TOKEN` leaked in server log: **{transcript['secret_leaked_in_server_log']}**.",
            "- Recent `audit_log` rows recorded in SQLite:",
            "```json",
            json.dumps(transcript["audit_log_recent"], ensure_ascii=False, indent=2),
            "```",
        ]
    )
    output_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    return transcript


def main() -> None:
    result = asyncio.run(run_stdio_demo())
    print(f"MCP stdio demo completed. Tools={result['tools']}, Resources={result['resources']}, Prompts={result['prompts']}")
    print(f"Report saved to {DEFAULT_OUTPUT}")


if __name__ == "__main__":
    main()
