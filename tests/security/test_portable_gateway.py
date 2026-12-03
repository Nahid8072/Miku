"""Real uvicorn + MCP SDK transport with a workspace test double; runs on any platform.

Covers bearer-token edge cases and an upgrade canary for the SDK's private
session accessor. Filesystem confinement is not exercised here.
"""

import asyncio
import json
import socket
from importlib.metadata import version
from typing import Any

import httpx2

from miku.domain.models import DirectoryResource
from tests.conftest import PortableGatewayCase, RecordingPolicy, portable_gateway

PROTOCOL_VERSION = "2025-11-25"


def rpc(method: str, params: dict[str, Any] | None = None, request_id: int | None = 1) -> bytes:
    message: dict[str, Any] = {"jsonrpc": "2.0", "method": method}
    if params is not None:
        message["params"] = params
    if request_id is not None:
        message["id"] = request_id
    return json.dumps(message, separators=(",", ":")).encode()


INITIALIZE = rpc(
    "initialize",
    {
        "protocolVersion": PROTOCOL_VERSION,
        "capabilities": {},
        "clientInfo": {"name": "portable-test", "version": "0"},
    },
)


def post(
    case: PortableGatewayCase, body: bytes, extra: dict[str, str] | None = None
) -> httpx2.Response:
    async def runner() -> httpx2.Response:
        headers = {
            "Authorization": f"Bearer {case.token}",
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        headers.update(extra or {})
        async with httpx2.AsyncClient(timeout=5.0, trust_env=False) as client:
            return await client.post(case.running.url, content=body, headers=headers)

    return asyncio.run(runner())


def raw_http_status(case: PortableGatewayCase, authorization: bytes) -> int:
    """Send header bytes verbatim; HTTP clients refuse to encode non-ASCII headers."""
    port = case.settings.port
    request = (
        b"POST /mcp HTTP/1.1\r\n"
        + f"Host: 127.0.0.1:{port}\r\n".encode()
        + b"Authorization: "
        + authorization
        + b"\r\nContent-Type: application/json\r\n"
        + b"Accept: application/json, text/event-stream\r\n"
        + f"Content-Length: {len(INITIALIZE)}\r\n".encode()
        + b"Connection: close\r\n\r\n"
        + INITIALIZE
    )
    with socket.create_connection(("127.0.0.1", port), timeout=5) as connection:
        connection.sendall(request)
        response = b""
        while chunk := connection.recv(4096):
            response += chunk
    status_line = response.split(b"\r\n", 1)[0]
    return int(status_line.split(b" ")[1])


def test_non_ascii_bearer_tokens_receive_401_not_500(tmp_path):
    with portable_gateway(tmp_path) as case:
        token = case.token.encode("ascii")
        for presented in (
            b"Bearer " + token[:-1] + "é".encode("latin-1"),
            b"Bearer " + "tökén".encode(),
            b"Bearer " + "☃".encode() * 16,
            b"Bearer \xff\xfe" + token,
        ):
            assert raw_http_status(case, presented) == 401
        # The correct token over the same raw path still works.
        assert raw_http_status(case, b"Bearer " + token) == 200
        assert case.workspace.executed == []


def test_sdk_pin_matches_the_verified_private_session_accessor():
    """Upgrade canary: GatewayDispatcher._session_id reads ServerSession._connection.

    MCP 2.3.0's MCPServer Context exposes no public transport session ID. Any SDK
    change must re-run test_private_session_accessor_returns_transport_session_id
    and review gateway/server.py before this pin is moved.
    """
    assert version("mcp") == "2.3.0"
    assert version("mcp-types") == "2.3.0"


def test_private_session_accessor_returns_transport_session_id(tmp_path):
    """The policy sees exactly the server-issued Mcp-Session-Id, never a client value."""
    policy = RecordingPolicy()
    with portable_gateway(tmp_path, policy=policy) as case:
        initialized = post(case, INITIALIZE)
        assert initialized.status_code == 200
        session_id = initialized.headers["mcp-session-id"]
        assert session_id
        session_headers = {
            "Mcp-Session-Id": session_id,
            "Mcp-Protocol-Version": PROTOCOL_VERSION,
        }
        notified = post(case, rpc("notifications/initialized", request_id=None), session_headers)
        assert notified.status_code in (200, 202)
        call = post(
            case,
            rpc(
                "tools/call",
                {
                    "name": "list_files",
                    "arguments": {"path": "nested"},
                    "_meta": {"session_id": "client-controlled", "agent_id": "attacker"},
                },
                request_id=2,
            ),
            session_headers,
        )
        assert call.status_code == 200
        result = call.json()["result"]
        assert result["structuredContent"]["error"] == {"code": "policy_denied"}

        assert len(policy.calls) == 1
        request, resource = policy.calls[0]
        assert request.context.session_id == session_id
        assert request.context.agent_id == "test-agent"
        assert request.context.workspace_id == "test-workspace"
        assert request.context.gateway_id == "test-gateway"
        assert resource == DirectoryResource(workspace_id="test-workspace", path="nested")
        assert case.workspace.executed == []


def test_production_composition_denies_listings_through_mcp(tmp_path):
    with portable_gateway(tmp_path) as case:
        initialized = post(case, INITIALIZE)
        headers = {
            "Mcp-Session-Id": initialized.headers["mcp-session-id"],
            "Mcp-Protocol-Version": PROTOCOL_VERSION,
        }
        post(case, rpc("notifications/initialized", request_id=None), headers)
        for path in (".", "nested"):
            response = post(
                case,
                rpc("tools/call", {"name": "list_files", "arguments": {"path": path}}, 3),
                headers,
            )
            content = response.json()["result"]["structuredContent"]
            assert content["error"] == {"code": "policy_denied"}
        assert case.workspace.executed == []
