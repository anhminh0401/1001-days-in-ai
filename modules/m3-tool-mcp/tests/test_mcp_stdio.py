"""End-to-end integration test for T02: real official MCP Client connecting to server.py over stdio."""

from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path

from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

from db import count_issues_db

M3_DIR = Path(__file__).resolve().parents[1]
SERVER_SCRIPT = M3_DIR / "server.py"


def test_real_mcp_stdio_primitives_and_tool_calls(seeded_db: Path, tmp_path: Path):
    async def _run() -> None:
        env = dict(os.environ)
        env["MCP_DB_PATH"] = str(seeded_db)
        env["MCP_PERMISSIONS_PATH"] = str(M3_DIR / "config" / "permissions.json")
        env["MCP_LOG_FILE"] = str(tmp_path / "stdio_test.log")
        env["DEMO_API_TOKEN"] = "tok_stdio_integration_secret_112233"

        params = StdioServerParameters(
            command=sys.executable,
            args=[str(SERVER_SCRIPT)],
            env=env,
            cwd=str(M3_DIR),
        )

        async with stdio_client(params) as (read_stream, write_stream):
            async with ClientSession(read_stream, write_stream) as session:
                init = await session.initialize()
                assert init.server_info.name == "issue-tracker"

                # 1. Discover Tools, Resources, Prompts
                tools = {t.name for t in (await session.list_tools()).tools}
                assert tools == {"search_issues", "get_issue", "update_issue_status", "delete_issue"}

                resources = {str(r.uri) for r in (await session.list_resources()).resources}
                assert resources == {"issue://stats", "issue://policy"}

                prompts = {p.name for p in (await session.list_prompts()).prompts}
                assert prompts == {"triage_summary"}

                # 2. Read Resources
                stats_res = await session.read_resource("issue://stats")
                stats_json = json.loads(stats_res.contents[0].text)
                assert stats_json["total_issues"] == 12
                assert stats_json["by_priority"]["P0"] == 3

                policy_res = await session.read_resource("issue://policy")
                assert "P0" in policy_res.contents[0].text

                # 3. Get Prompt
                prompt_res = await session.get_prompt(
                    "triage_summary", arguments={"focus_priority": "P1", "team": "infra"}
                )
                assert "P1" in prompt_res.messages[0].content.text
                assert "infra" in prompt_res.messages[0].content.text

                # 4. Valid Tool Call over stdio
                ok_res = await session.call_tool("get_issue", {"issue_id": "ISS-001"})
                assert ok_res.is_error is False
                ok_payload = json.loads(ok_res.content[0].text)
                assert ok_payload["issue"]["id"] == "ISS-001"

                # 5. Invalid Tool Call over stdio -> is_error=True
                bad_res = await session.call_tool("search_issues", {"priority": "cao"})
                assert bad_res.is_error is True
                bad_payload = json.loads(bad_res.content[0].text)
                assert bad_payload["error_code"] == "VALIDATION_ERROR"

                # 6. Denied Tool Call over stdio -> is_error=True & DB unchanged
                deny_res = await session.call_tool("delete_issue", {"issue_id": "ISS-001"})
                assert deny_res.is_error is True
                deny_payload = json.loads(deny_res.content[0].text)
                assert deny_payload["error_code"] == "PERMISSION_DENIED"

        assert count_issues_db(seeded_db) == 12
        log_text = (tmp_path / "stdio_test.log").read_text(encoding="utf-8")
        assert "tok_stdio_integration_secret_112233" not in log_text

    asyncio.run(_run())
