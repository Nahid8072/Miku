"""list_files carries its validated directory to policy; runs on every platform.

These tests use the real ToolExecutor with a workspace test double. They prove
resource derivation and policy gating, not filesystem confinement.
"""

from uuid import uuid4

import pytest

from miku.app import create_policy_engine
from miku.domain.models import DirectoryResource, FileResource, RequestContext, ToolRequest
from miku.workspace.errors import WorkspaceError
from tests.conftest import RecordingPolicy, stub_executor


def listing(context, path: str | None) -> ToolRequest:
    arguments = {} if path is None else {"path": path}
    return ToolRequest.model_validate(
        {
            "request_id": uuid4(),
            "context": context,
            "call": {"tool": "list_files", "arguments": arguments},
        }
    )


def directory_policy(*allowed_paths: str) -> RecordingPolicy:
    def allowed(request, resource):
        return (
            request.call.tool == "list_files"
            and isinstance(resource, DirectoryResource)
            and resource.path in allowed_paths
        )

    return RecordingPolicy(allowed=allowed)


@pytest.mark.parametrize(
    ("path", "expected"),
    [(None, "."), (".", "."), ("nested", "nested"), ("a/b/c", "a/b/c")],
)
def test_policy_receives_directory_resource_with_validated_path(request_context, path, expected):
    policy = directory_policy(expected)
    executor, workspace = stub_executor(policy)
    executor.execute(listing(request_context, path))
    resources = [resource for _request, resource in policy.calls]
    # Evaluated before preparing handles and again before enumeration.
    assert len(resources) == 2
    assert resources[0] == resources[1]
    assert resources[0] == DirectoryResource(workspace_id="test-workspace", path=expected)
    assert resources[0].is_root is (expected == ".")
    assert workspace.executed == [("list_files", tuple(p for p in expected.split("/") if p != "."))]


def test_root_only_policy_allows_root_and_denies_subdirectory(request_context):
    context = request_context
    policy = directory_policy(".")
    executor, workspace = stub_executor(policy)
    executor.execute(listing(context, "."))
    assert workspace.executed == [("list_files", ())]
    with pytest.raises(WorkspaceError, match="policy_denied"):
        executor.execute(listing(context, "nested"))
    # The denied listing never reached the workspace runner.
    assert workspace.executed == [("list_files", ())]


def test_subdirectory_policy_distinguishes_sibling_and_root(request_context):
    context = request_context
    policy = directory_policy("public")
    executor, workspace = stub_executor(policy)
    executor.execute(listing(context, "public"))
    for path in (".", "secret", "public/inner", "Public"):
        with pytest.raises(WorkspaceError, match="policy_denied"):
            executor.execute(listing(context, path))
    assert workspace.executed == [("list_files", ("public",))]


@pytest.mark.parametrize(
    "path", ["public/../secret", "./public", "public/", "/public", "..", "public//x", "C:/x"]
)
def test_ambiguous_directory_paths_fail_before_policy(request_context, path):
    policy = directory_policy(".", "public", "secret")
    executor, workspace = stub_executor(policy)
    with pytest.raises(WorkspaceError, match="invalid_path"):
        executor.execute(listing(request_context, path))
    assert policy.calls == []
    assert workspace.executed == []


def test_read_and_write_still_receive_file_resources(request_context):
    context = request_context
    policy = RecordingPolicy(allowed=lambda request, resource: True)
    executor, _workspace = stub_executor(policy)
    for tool, arguments in (
        ("read_file", {"path": "public/a.txt"}),
        ("write_file", {"path": "public/a.txt", "content": "x"}),
    ):
        executor.execute(
            ToolRequest.model_validate(
                {
                    "request_id": uuid4(),
                    "context": context,
                    "call": {"tool": tool, "arguments": arguments},
                }
            )
        )
    assert {type(resource) for _request, resource in policy.calls} == {FileResource}
    assert {resource.path for _request, resource in policy.calls} == {"public/a.txt"}


def test_file_policy_cannot_be_satisfied_by_a_listing(request_context):
    """A policy written for a file path does not match a directory of the same name."""

    def allowed(request, resource):
        return isinstance(resource, FileResource) and resource.path == "public"

    executor, workspace = stub_executor(RecordingPolicy(allowed=allowed))
    with pytest.raises(WorkspaceError, match="policy_denied"):
        executor.execute(listing(request_context, "public"))
    assert workspace.executed == []


@pytest.mark.parametrize(
    "extra",
    [
        {"resource": {"kind": "directory", "workspace_id": "test-workspace", "path": "."}},
        {"resource_path": "."},
        {"kind": "directory"},
    ],
)
def test_client_supplied_resource_identity_is_rejected(request_context, extra):
    with pytest.raises(ValueError):
        ToolRequest.model_validate(
            {
                "request_id": uuid4(),
                "context": request_context,
                "call": {"tool": "list_files", "arguments": {"path": "secret", **extra}},
            }
        )


def test_resource_workspace_comes_from_pinned_workspace_not_request(request_context):
    policy = directory_policy(".")
    executor, workspace = stub_executor(policy)
    other = RequestContext(
        gateway_id=request_context.gateway_id,
        agent_id=request_context.agent_id,
        session_id=request_context.session_id,
        workspace_id="other-workspace",
    )
    with pytest.raises(WorkspaceError, match="workspace_mismatch"):
        executor.execute(listing(other, "."))
    assert policy.calls == []
    assert workspace.executed == []


@pytest.mark.parametrize("path", [".", "nested", "a/b"])
def test_production_engine_denies_root_and_subdirectory_listings(request_context, path):
    executor, workspace = stub_executor(create_policy_engine())
    with pytest.raises(WorkspaceError, match="policy_denied"):
        executor.execute(listing(request_context, path))
    assert workspace.executed == []
