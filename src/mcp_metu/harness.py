"""Local LLM Agent Harness for metu-mcp (Ollama, LM Studio, llama.cpp, vLLM, OpenAI-compatible APIs).

Allows any local model (including uncensored local models) to call metu-mcp tools safely:
  1. Converts all registered FastMCP tools to OpenAI-compatible JSON tool schemas.
  2. Enforces code-level human terminal confirmation before ANY write tool can execute
     (even if a local/uncensored LLM tries to pass `confirm=True` directly).
  3. All underlying SAIS Security Firewall and *.metu.edu.tr domain locks remain enforced in Python.
"""

from __future__ import annotations

import asyncio
import json
import os
from collections.abc import Callable
from typing import Any

import httpx

DEFAULT_LOCAL_BASE_URL = "http://127.0.0.1:11434/v1"  # Ollama OpenAI-compatible endpoint
DEFAULT_LOCAL_MODEL = "qwen2.5:7b"

# Write tools that ALWAYS require explicit human confirmation in the harness
HARNESS_WRITE_TOOLS: frozenset[str] = frozenset(
    {
        "submit_assignment",
        "reply_to_forum_post",
        "create_forum_discussion",
        "set_activity_completion",
        "mail_send_email",
        "ncc_submit_repair_request",
        "ncc_libcal_reserve_room",
    }
)


def _compact_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Strip verbose Pydantic `title` keys so 7B/12B local LLMs process tool schemas much faster."""
    cleaned: dict[str, Any] = {}
    for k, v in schema.items():
        if k == "title":
            continue
        if isinstance(v, dict):
            cleaned[k] = _compact_schema(v)
        elif isinstance(v, list):
            cleaned[k] = [_compact_schema(x) if isinstance(x, dict) else x for x in v]
        else:
            cleaned[k] = v
    return cleaned


def build_openai_tool_schemas(
    mcp_server: Any,
    *,
    tool_filter: set[str] | None = None,
) -> list[dict[str, Any]]:
    """Convert registered FastMCP tools into compact OpenAI-compatible function-calling schemas."""
    tools = asyncio.run(mcp_server.list_tools())
    schemas: list[dict[str, Any]] = []
    for t in tools:
        if tool_filter and t.name not in tool_filter:
            continue
        raw_params = (
            t.inputSchema
            if isinstance(t.inputSchema, dict)
            else {"type": "object", "properties": {}}
        )
        first_line = (t.description or "").strip().splitlines()[0] if t.description else ""
        schemas.append(
            {
                "type": "function",
                "function": {
                    "name": t.name,
                    "description": first_line[:180],
                    "parameters": _compact_schema(raw_params),
                },
            }
        )
    return schemas


def execute_mcp_tool(
    mcp_server: Any,
    tool_name: str,
    arguments: dict[str, Any],
    *,
    confirm_callback: Callable[[str, dict[str, Any]], bool] | None = None,
) -> dict[str, Any]:
    """Execute a registered FastMCP tool with code-enforced human confirmation on write tools."""
    args = dict(arguments or {})

    if tool_name in HARNESS_WRITE_TOOLS and args.get("confirm") is True:
        # Never trust a local/uncensored LLM setting confirm=True without human approval
        approved = confirm_callback(tool_name, args) if confirm_callback else False
        if not approved:
            return {
                "blocked_by_harness": True,
                "tool": tool_name,
                "reason": (
                    "Güvenlik kilidi: Yerel LLM yazma aracı için kullanıcı onayı olmadan "
                    "`confirm=True` çalıştıramaz. İşlem iptal edildi."
                ),
            }

    async def _call() -> Any:
        result = await mcp_server.call_tool(tool_name, args)
        if isinstance(result, tuple) and len(result) == 2:
            # FastMCP returns (content_blocks, structured_dict)
            return (
                result[1]
                if result[1] is not None
                else [getattr(b, "text", str(b)) for b in result[0]]
            )
        if isinstance(result, list):
            texts = [getattr(b, "text", str(b)) for b in result]
            if len(texts) == 1:
                try:
                    return json.loads(texts[0])
                except json.JSONDecodeError:
                    return {"text": texts[0]}
            return {"results": texts}
        return result

    try:
        out = asyncio.run(_call())
        return out if isinstance(out, dict) else {"result": out}
    except Exception as exc:
        return {"error": f"{type(exc).__name__}: {exc}"}


def _extract_inline_tool_calls(
    content: str,
    valid_tool_names: set[str],
) -> list[dict[str, Any]]:
    """Fallback parser for local/uncensored models that emit JSON tool calls inside message.content."""
    extracted: list[dict[str, Any]] = []
    if not content or "{" not in content:
        return extracted
    decoder = json.JSONDecoder()
    idx = 0
    while idx < len(content):
        brace = content.find("{", idx)
        if brace == -1:
            break
        try:
            obj, end = decoder.raw_decode(content, brace)
            idx = end
        except json.JSONDecodeError:
            idx = brace + 1
            continue
        if (
            isinstance(obj, dict)
            and isinstance(obj.get("name"), str)
            and obj["name"] in valid_tool_names
        ):
            args = obj.get("arguments") or obj.get("parameters") or {}
            extracted.append(
                {
                    "id": f"inline_{len(extracted) + 1}",
                    "type": "function",
                    "function": {
                        "name": obj["name"],
                        "arguments": json.dumps(args, ensure_ascii=False)
                        if isinstance(args, dict)
                        else str(args),
                    },
                }
            )
    return extracted


class LocalLLMHarness:
    """OpenAI-compatible tool-calling agent loop for Ollama, LM Studio, llama.cpp, and vLLM."""

    def __init__(
        self,
        mcp_server: Any,
        *,
        base_url: str | None = None,
        model: str | None = None,
        api_key: str | None = None,
        max_tool_rounds: int = 8,
        tool_filter: set[str] | None = None,
        confirm_callback: Callable[[str, dict[str, Any]], bool] | None = None,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.mcp_server = mcp_server
        self.base_url = (
            base_url or os.environ.get("METU_MCP_LLM_BASE_URL") or DEFAULT_LOCAL_BASE_URL
        ).rstrip("/")
        self.model = model or os.environ.get("METU_MCP_LLM_MODEL") or DEFAULT_LOCAL_MODEL
        self.api_key = api_key or os.environ.get("METU_MCP_LLM_API_KEY") or "local-no-key"
        self.max_tool_rounds = max(1, min(max_tool_rounds, 15))
        self.confirm_callback = confirm_callback
        self._http = http_client or httpx.Client(timeout=120.0)
        self._owns_http = http_client is None
        self.tools = build_openai_tool_schemas(mcp_server, tool_filter=tool_filter)
        self.messages: list[dict[str, Any]] = [
            {
                "role": "system",
                "content": (
                    getattr(mcp_server, "instructions", "")
                    or "You are a helpful METU campus assistant powered by metu-mcp tools."
                ),
            }
        ]

    def close(self) -> None:
        if self._owns_http:
            self._http.close()

    def ask(self, user_prompt: str) -> str:
        """Send a user turn, execute any requested metu-mcp tool calls, and return the final answer."""
        self.messages.append({"role": "user", "content": user_prompt})
        endpoint = f"{self.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        for _ in range(self.max_tool_rounds):
            payload = {
                "model": self.model,
                "messages": self.messages,
                "tools": self.tools,
                "tool_choice": "auto",
            }
            resp = self._http.post(endpoint, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
            choice = data["choices"][0]["message"]
            tool_calls = choice.get("tool_calls") or []
            if not tool_calls:
                valid_names = {t["function"]["name"] for t in self.tools}
                tool_calls = _extract_inline_tool_calls(
                    str(choice.get("content") or ""), valid_names
                )

            if not tool_calls:
                answer = str(choice.get("content") or "").strip()
                self.messages.append({"role": "assistant", "content": answer})
                return answer

            self.messages.append(
                {
                    "role": "assistant",
                    "content": choice.get("content") or "",
                    "tool_calls": tool_calls,
                }
            )
            for tc in tool_calls:
                fn = tc.get("function") or {}
                name = str(fn.get("name") or "")
                raw_args = fn.get("arguments") or "{}"
                if isinstance(raw_args, str):
                    try:
                        parsed_args = json.loads(raw_args)
                    except json.JSONDecodeError:
                        parsed_args = {}
                elif isinstance(raw_args, dict):
                    parsed_args = raw_args
                else:
                    parsed_args = {}

                tool_out = execute_mcp_tool(
                    self.mcp_server,
                    name,
                    parsed_args,
                    confirm_callback=self.confirm_callback,
                )
                self.messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": str(tc.get("id") or name),
                        "name": name,
                        "content": json.dumps(tool_out, ensure_ascii=False)[:16000],
                    }
                )

        return "Maksimum araç çağrısı adımına ulaşıldı; lütfen sorunuzu daha net tekrarlayın."
