import asyncio
from dataclasses import dataclass
from typing import Any

import pytest
from mcp.shared.exceptions import MCPError

from miku.config import Settings
from miku.gateway.server import create_mcp_server, strict_tool_call_parameters


@dataclass
class RawContext:
    method: str
    params: Any


async def call_next(ctx):
    return "continued"


def run_middleware(ctx):
    return asyncio.run(strict_tool_call_parameters(ctx, call_next))


@pytest.mark.parametrize(
    "params",
    [
        {"name": "read_file", "arguments": {"path": "x", "agent_id": "attacker"}},
        {"name": "read_file", "arguments": {"path": "x"}, "inputResponses": {}},
        {"name": "read_file", "arguments": {"path": "x"}, "requestState": "x"},
        {"name": "read_file", "arguments": {"path": "x"}, "task": {}},
        {"name": "read_file", "arguments": {"path": 1}},
        {"name": "list_files", "arguments": None},
        {"name": "write_file", "arguments": {"path": "x", "content": 1}},
        {"name": "write_file", "arguments": {"path": "x"}},
        {"name": "list_files", "arguments": {"path": ".", "workspace_id": "other"}},
        {"name": "missing_tool", "arguments": {}},
        {"arguments": {}},
    ],
)
def test_strict_raw_tool_call_validation_rejects_before_sdk_dispatch(params):
    with pytest.raises(MCPError) as error:
        run_middleware(RawContext("tools/call", params))
    assert error.value.code == -32602
    assert "attacker" not in str(error.value)


@pytest.mark.parametrize(
    "params",
    [
        {"name": "list_files"},
        {"name": "list_files", "arguments": {}},
        {"name": "list_files", "arguments": {"path": "."}},
        {"name": "read_file", "arguments": {"path": "README.md"}},
        {"name": "write_file", "arguments": {"path": "x", "content": "data"}},
        {"name": "read_file", "arguments": {"path": "README.md"}, "_meta": {}},
    ],
)
def test_strict_raw_tool_call_validation_accepts_exact_narrow_shape(params):
    assert run_middleware(RawContext("tools/call", params)) == "continued"


def test_non_tool_methods_are_not_rewritten():
    assert run_middleware(RawContext("tools/list", None)) == "continued"


def test_server_construction_requires_explicit_bearer_token(tmp_path):
    settings = Settings(workspace_root=tmp_path / "workspace", state_dir=tmp_path / "state")
    with pytest.raises(ValueError, match="unavailable or invalid"):
        create_mcp_server(object(), settings)  # type: ignore[arg-type]


def test_repetitive_long_bearer_token_is_rejected(tmp_path):
    with pytest.raises(ValueError, match="non-repetitive"):
        Settings(
            workspace_root=tmp_path / "workspace",
            state_dir=tmp_path / "state",
            mcp_bearer_token="a" * 32,
        )
