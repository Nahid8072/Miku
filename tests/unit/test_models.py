from uuid import UUID

import pytest
from pydantic import ValidationError

from miku.domain.models import (
    AuthorizationDecision,
    FileResource,
    RequestContext,
    ToolRequest,
    WriteFileArguments,
    WriteFileCall,
)


@pytest.mark.parametrize(
    "call",
    [
        {"tool": "shell", "arguments": {"command": "whoami"}},
        {"tool": "read_file", "arguments": {"path": 123}},
        {"tool": "read_file", "arguments": {"path": ""}},
        {"tool": "read_file", "arguments": {"path": "notes.txt", "approved": True}},
        {"tool": "write_file", "arguments": {"path": "notes.txt", "content": b"data"}},
        {"tool": "write_file", "arguments": {"path": "notes.txt"}},
        {"tool": "list_files", "arguments": {}, "approved": True},
    ],
)
def test_requests_reject_unknown_tools_coercion_and_extra_authority(request_context, call):
    with pytest.raises(ValidationError):
        ToolRequest.model_validate(
            {
                "request_id": UUID("00000000-0000-4000-8000-000000000001"),
                "context": request_context,
                "call": call,
            }
        )


def test_mutable_input_is_not_retained(request_context):
    arguments = {"path": "notes.txt"}
    request = ToolRequest.model_validate(
        {
            "request_id": UUID("00000000-0000-4000-8000-000000000001"),
            "context": request_context,
            "call": {"tool": "read_file", "arguments": arguments},
        }
    )
    arguments["path"] = "changed.txt"
    assert request.call.arguments.path == "notes.txt"
    with pytest.raises(ValidationError):
        request.call.arguments.path = "changed.txt"
    with pytest.raises(ValidationError):
        request.context.agent_id = "different-agent"


def test_write_content_is_preserved_and_excluded_from_repr(request_context):
    content = "SECRET_CANARY\r\n\u00e9 e\u0301 \x00 \x1b[31m"
    request = ToolRequest(
        request_id=UUID("00000000-0000-4000-8000-000000000001"),
        context=request_context,
        call=WriteFileCall(arguments=WriteFileArguments(path="notes.txt", content=content)),
    )
    assert request.call.arguments.content == content
    assert "SECRET_CANARY" not in repr(request)


@pytest.mark.parametrize("field", ["agent_id", "session_id", "workspace_id", "gateway_id"])
def test_missing_identity_is_rejected(request_context, field):
    values = request_context.model_dump()
    del values[field]
    with pytest.raises(ValidationError):
        RequestContext.model_validate(values)


def test_resource_rejects_caller_authority_fields():
    with pytest.raises(ValidationError):
        FileResource.model_validate({"workspace_id": "demo", "path": "notes.txt", "approved": True})


@pytest.mark.parametrize(
    "values",
    [
        {"effect": "allow"},
        {"effect": "allow", "reason": "policy_allowed"},
        {"effect": "allow", "reason": "policy_error", "policy_revision": "sha256:" + "0" * 64},
        {"effect": "deny", "reason": "policy_allowed"},
        {"effect": "review"},
        {"effect": True},
        {"effect": "allow", "reason": "policy_allowed", "policy_revision": "latest"},
    ],
)
def test_incomplete_or_ambiguous_decisions_cannot_allow(values):
    with pytest.raises(ValidationError):
        AuthorizationDecision.model_validate(values)


def test_default_decision_is_denial():
    decision = AuthorizationDecision()
    assert decision.effect == "deny"
    assert decision.reason == "policy_unavailable"
    assert decision.policy_revision is None


def test_future_allow_requires_explicit_revision():
    decision = AuthorizationDecision(
        effect="allow", reason="policy_allowed", policy_revision="sha256:" + "0" * 64
    )
    assert decision.effect == "allow"
