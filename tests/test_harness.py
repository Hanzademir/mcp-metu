"""Unit tests for the local LLM harness, OpenAI tool-schema bridge, and write-confirmation guard."""

from __future__ import annotations

import json

import httpx

from mcp_metu import server
from mcp_metu.harness import (
    LocalLLMHarness,
    build_openai_tool_schemas,
    execute_mcp_tool,
)


def test_openai_tool_schema_export_contains_core_tools():
    schemas = build_openai_tool_schemas(server.mcp)
    names = {s["function"]["name"] for s in schemas}
    assert "sais_security_policy" in names
    assert "sais_get_transcript" in names
    assert "calculate_gpa" in names
    assert "ncc_submit_repair_request" in names
    assert len(schemas) >= 35


def test_harness_blocks_unapproved_write_tool_from_local_llm():
    # Even if a local/uncensored LLM passes confirm=True directly, harness blocks without human approval
    res = execute_mcp_tool(
        server.mcp,
        "mail_send_email",
        {"to": ["a@metu.edu.tr"], "subject": "hi", "body": "test", "confirm": True},
        confirm_callback=lambda _name, _args: False,
    )
    assert res.get("blocked_by_harness") is True


def test_local_llm_harness_executes_tool_call_and_returns_answer():
    calls = {"n": 0}

    def handler(req: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": "",
                                "tool_calls": [
                                    {
                                        "id": "call_1",
                                        "type": "function",
                                        "function": {
                                            "name": "sais_security_policy",
                                            "arguments": "{}",
                                        },
                                    }
                                ],
                            }
                        }
                    ]
                },
            )
        body = json.loads(req.content.decode("utf-8"))
        tool_msgs = [m for m in body["messages"] if m["role"] == "tool"]
        assert len(tool_msgs) == 1
        assert "STRICT_READ_ONLY" in tool_msgs[0]["content"]
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": "SAIS Güvenlik Duvarı STRICT_READ_ONLY modunda aktif.",
                        }
                    }
                ]
            },
        )

    harness = LocalLLMHarness(
        server.mcp,
        base_url="http://127.0.0.1:11434/v1",
        model="qwen2.5:7b",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    try:
        ans = harness.ask("SAIS güvenlik politikası nedir?")
        assert "STRICT_READ_ONLY" in ans
    finally:
        harness.close()
