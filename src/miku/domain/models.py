"""Domain contracts, not evidence of authentication or filesystem confinement."""

from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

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


class WorkspaceResource(StrictModel):
    kind: Literal["workspace"] = "workspace"
    workspace_id: Identifier


class FileResource(StrictModel):
    """A candidate file resource, not a validated filesystem handle."""

    kind: Literal["file"] = "file"
    workspace_id: Identifier
    path: RelativePath


Resource = Annotated[WorkspaceResource | FileResource, Field(discriminator="kind")]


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
