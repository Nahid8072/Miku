"""Domain contracts, not evidence of authentication or filesystem confinement."""

from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from miku.workspace.errors import WorkspaceError
from miku.workspace.paths import validate_path

Identifier = Annotated[
    str, StringConstraints(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_.:-]+$")
]
RelativePath = Annotated[str, StringConstraints(min_length=1, max_length=1024)]
Revision = Annotated[str, StringConstraints(pattern=r"^sha256:[0-9a-f]{64}$")]
DecisionEffect = Literal["allow", "deny"]
DecisionReason = Literal["policy_unavailable", "policy_denied", "policy_allowed", "policy_error"]


class StrictModel(BaseModel):
    """Reject coercion and extra fields; keep nested contracts immutable."""

    model_config = ConfigDict(
        strict=True,
        frozen=True,
        extra="forbid",
        validate_default=True,
        hide_input_in_errors=True,
        revalidate_instances="always",
    )


class RequestContext(StrictModel):
    """Identity supplied by a future trusted gateway, never by tool arguments."""

    gateway_id: Identifier
    agent_id: Identifier
    session_id: Identifier
    workspace_id: Identifier


class ListFilesArguments(StrictModel):
    path: RelativePath = "."


class ReadFileArguments(StrictModel):
    path: RelativePath


class WriteFileArguments(StrictModel):
    path: RelativePath
    content: Annotated[str, StringConstraints(max_length=1_048_576)] = Field(repr=False)


class ListFilesCall(StrictModel):
    tool: Literal["list_files"] = "list_files"
    arguments: ListFilesArguments = Field(default_factory=ListFilesArguments)


class ReadFileCall(StrictModel):
    tool: Literal["read_file"] = "read_file"
    arguments: ReadFileArguments


class WriteFileCall(StrictModel):
    tool: Literal["write_file"] = "write_file"
    arguments: WriteFileArguments


ToolCall = Annotated[ListFilesCall | ReadFileCall | WriteFileCall, Field(discriminator="tool")]


class ToolRequest(StrictModel):
    """A typed request; path validation and canonical hashing are still required."""

    request_id: UUID
    context: RequestContext
    call: ToolCall


ROOT_DIRECTORY = "."
"""Canonical resource path for the workspace root directory."""


def _canonical_path(path: str, *, allow_root: bool) -> tuple[str, ...]:
    """Return validated components only when ``path`` is already in canonical form."""
    try:
        parts = validate_path(path, allow_root=allow_root)
    except WorkspaceError:
        raise ValueError("Resource paths must satisfy the workspace path grammar") from None
    if ("/".join(parts) or ROOT_DIRECTORY) != path:
        raise ValueError("Resource paths must be canonical")
    return parts


class DirectoryResource(StrictModel):
    """A ``list_files`` target derived by ``ToolExecutor`` from validated components.

    ``path`` is ``"."`` for the workspace root and otherwise the canonical
    ``/``-joined relative directory path. Policies can therefore distinguish a
    root listing from any subdirectory listing. The value is never copied from a
    caller-supplied resource field; tool arguments carry no resource identity.
    """

    kind: Literal["directory"] = "directory"
    workspace_id: Identifier
    path: RelativePath

    @model_validator(mode="after")
    def validate_path_grammar(self) -> Self:
        """Reject non-canonical or grammar-violating directory paths."""
        _canonical_path(self.path, allow_root=True)
        return self

    @property
    def is_root(self) -> bool:
        """Whether this resource names the workspace root directory."""
        return self.path == ROOT_DIRECTORY

    @classmethod
    def from_components(cls, workspace_id: Identifier, parts: tuple[str, ...]) -> Self:
        """Build the resource from components already returned by ``validate_path``."""
        return cls(workspace_id=workspace_id, path="/".join(parts) or ROOT_DIRECTORY)


class FileResource(StrictModel):
    """A candidate file resource, not a validated filesystem handle."""

    kind: Literal["file"] = "file"
    workspace_id: Identifier
    path: RelativePath

    @model_validator(mode="after")
    def validate_path_grammar(self) -> Self:
        """Reject root, non-canonical, or grammar-violating file paths."""
        _canonical_path(self.path, allow_root=False)
        return self

    @classmethod
    def from_components(cls, workspace_id: Identifier, parts: tuple[str, ...]) -> Self:
        """Build the resource from non-empty components returned by ``validate_path``."""
        return cls(workspace_id=workspace_id, path="/".join(parts))


Resource = Annotated[DirectoryResource | FileResource, Field(discriminator="kind")]


class AuthorizationDecision(StrictModel):
    """A policy result; even an allow does not constitute an execution permit."""

    effect: DecisionEffect = "deny"
    reason: DecisionReason = "policy_unavailable"
    policy_revision: Revision | None = None

    @model_validator(mode="after")
    def validate_outcome(self) -> Self:
        """Prevent incomplete or contradictory results from representing allow."""
        if self.effect == "allow":
            if self.reason != "policy_allowed" or self.policy_revision is None:
                raise ValueError("Allow requires a policy revision and policy_allowed reason")
        elif self.reason == "policy_allowed":
            raise ValueError("Deny cannot carry a policy_allowed reason")
        return self
