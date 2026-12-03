import asyncio
import secrets
from dataclasses import dataclass
from typing import Any

import pytest
from mcp.shared.exceptions import MCPError
from pydantic import SecretStr

from miku.config import ConfigurationError, Settings
from miku.gateway.server import (
    GatewayDispatcher,
    LocalBearerTokenVerifier,
    create_mcp_server,
    strict_tool_call_parameters,
)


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


TOKEN = "Abcdefghijklmnopqrstuvwxyz0123456789-._~+/"


def make_verifier(token: str = TOKEN) -> LocalBearerTokenVerifier:
    return LocalBearerTokenVerifier(
        SecretStr(token), agent_id="test-agent", resource="http://127.0.0.1:8765/mcp"
    )


@pytest.mark.parametrize(
    "presented",
    [
        TOKEN[:-1] + "é",  # Latin-1 range, reachable through HTTP header decoding
        "é" * len(TOKEN),
        TOKEN + "☃",
        "tökén",
        TOKEN + " ",
        " " + TOKEN,
        TOKEN[:10] + "\x00" + TOKEN[11:],
        "",
        "A" * 10_000,
    ],
)
def test_verifier_rejects_non_token_input_without_raising(presented):
    assert asyncio.run(make_verifier().verify_token(presented)) is None


def test_verifier_accepts_exact_token_and_rejects_others():
    verifier = make_verifier()
    accepted = asyncio.run(verifier.verify_token(TOKEN))
    assert accepted is not None
    assert accepted.client_id == "test-agent"
    assert asyncio.run(verifier.verify_token(TOKEN[:-1] + "X")) is None
    assert asyncio.run(verifier.verify_token(TOKEN + "=")) is None


def test_verifier_refuses_construction_with_non_ascii_secret():
    with pytest.raises(ConfigurationError):
        make_verifier(TOKEN + "é")


@pytest.mark.parametrize(
    "token",
    [
        TOKEN[:-1] + "é",
        "éèêë" + TOKEN,
        TOKEN[:20] + " " + TOKEN[20:],
        TOKEN + '"',
        TOKEN + "=x",
        TOKEN * 20,
    ],
)
def test_settings_reject_bearer_tokens_outside_rfc6750_syntax(tmp_path, token):
    with pytest.raises(ValueError):
        Settings(
            workspace_root=tmp_path / "workspace",
            state_dir=tmp_path / "state",
            mcp_bearer_token=token,
        )


@pytest.mark.parametrize("token", [TOKEN, TOKEN + "==", secrets.token_urlsafe(32)])
def test_settings_accept_rfc6750_bearer_tokens(tmp_path, token):
    settings = Settings(
        workspace_root=tmp_path / "workspace",
        state_dir=tmp_path / "state",
        mcp_bearer_token=token,
    )
    assert settings.mcp_bearer_token is not None


class _NoConnectionSession:
    pass


@dataclass
class _FakeContext:
    session: Any


def test_session_accessor_fails_closed_when_sdk_internals_change():
    """If the SDK drops the private attribute, no session ID is produced."""
    assert GatewayDispatcher._session_id(_FakeContext(_NoConnectionSession())) is None  # type: ignore[arg-type]

    class _WrongType:
        _connection = type("C", (), {"session_id": 123})()

    assert GatewayDispatcher._session_id(_FakeContext(_WrongType())) is None  # type: ignore[arg-type]
