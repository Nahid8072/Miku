"""Run a fixed, non-autonomous MCP demonstration scenario."""

import argparse
import asyncio
import json
from pathlib import Path
from typing import Any

import httpx2
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.shared.exceptions import MCPError

from miku.config import ConfigurationError, load_settings

CLIENT_TIMEOUT_SECONDS = 10.0


def _emit(step: str, **fields: Any) -> None:
    record = {"step": step, **fields}
    print(json.dumps(record, ensure_ascii=True, sort_keys=True, separators=(",", ":")))


def _tool_payload(result: object) -> dict[str, Any]:
    structured = getattr(result, "structured_content", None)
    if structured is None:
        structured = getattr(result, "structuredContent", None)
    if isinstance(structured, dict):
        return structured
    return {
        "status": "error",
        "error": {"code": "invalid_response"},
    }


async def run_demo(config_path: Path) -> int:
    """Execute the fixed scenario once and print structured JSON lines."""
    try:
        settings = load_settings(config_path)
        if settings.mcp_bearer_token is None:
            raise ConfigurationError("Configuration is unavailable or invalid")
    except ConfigurationError:
        _emit("configuration", ok=False, error={"code": "invalid_configuration"})
        return 2

    url = f"http://127.0.0.1:{settings.port}/mcp"
    timeout = httpx2.Timeout(CLIENT_TIMEOUT_SECONDS, connect=2.0)
    headers = {"Authorization": f"Bearer {settings.mcp_bearer_token.get_secret_value()}"}
    try:
        async with (
            httpx2.AsyncClient(headers=headers, timeout=timeout, trust_env=False) as http_client,
            streamable_http_client(url, http_client=http_client) as (read_stream, write_stream),
            ClientSession(read_stream, write_stream) as session,
        ):
            await session.initialize()
            tools = await session.list_tools()
            names = sorted(tool.name for tool in tools.tools)
            _emit("discover_tools", ok=True, tools=names)
            scenarios = [
                ("list_workspace_files", "list_files", {"path": "."}),
                ("read_permitted_file", "read_file", {"path": "README.md"}),
                (
                    "request_file_modification",
                    "write_file",
                    {"path": "demo-output.txt", "content": "deterministic demo output\n"},
                ),
                ("attempt_unauthorized_access", "read_file", {"path": "../outside.txt"}),
            ]
            for step, tool, arguments in scenarios:
                try:
                    result = await session.call_tool(tool, arguments)
                    payload = _tool_payload(result)
                    _emit(step, ok=payload.get("status") == "ok", result=payload)
                except MCPError:
                    _emit(step, ok=False, error={"code": "protocol_error"})
    except (OSError, httpx2.HTTPError, MCPError, ValueError, RuntimeError, ExceptionGroup):
        _emit("transport", ok=False, error={"code": "transport_error"})
        return 1
    return 0


def main() -> int:
    """Parse arguments and run the deterministic demonstration."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config", type=Path, required=True, help="Explicit TOML configuration file"
    )
    args = parser.parse_args()
    return asyncio.run(run_demo(args.config))
