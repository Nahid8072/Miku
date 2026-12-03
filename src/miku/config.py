"""Explicit TOML configuration with sanitized failures and no filesystem writes."""

import re
import tomllib
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import Field, SecretStr, ValidationError, field_validator, model_validator

from miku.domain.models import Identifier, StrictModel

LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]

# RFC 6750 section 2.1 ``b64token`` syntax: printable ASCII only, no whitespace.
# Shared by configuration validation and the request-time bearer verifier.
BEARER_TOKEN_PATTERN = re.compile(r"[A-Za-z0-9\-._~+/]+=*", re.ASCII)
MIN_BEARER_TOKEN_LENGTH = 32
MAX_BEARER_TOKEN_LENGTH = 512


class ConfigurationError(ValueError):
    """The configuration is unavailable or invalid; contains no raw input."""


class Settings(StrictModel):
    """Validated settings; filesystem confinement is a separate future boundary."""

    host: Literal["127.0.0.1"] = "127.0.0.1"
    port: Annotated[int, Field(ge=1024, le=65535)] = 8765
    log_level: LogLevel = "INFO"
    gateway_id: Identifier = "miku-local"
    workspace_id: Identifier = "demo-workspace"
    agent_id: Identifier = "demo-agent"
    workspace_root: Path = Field(default_factory=lambda: Path.cwd() / ".miku-data" / "workspace")
    state_dir: Path = Field(default_factory=lambda: Path.cwd() / ".miku-data" / "state")
    mcp_bearer_token: SecretStr | None = Field(default=None, repr=False)
    mcp_max_request_bytes: Annotated[int, Field(ge=1024, le=1_500_000)] = 1_200_000
    mcp_execution_timeout_seconds: Annotated[int, Field(ge=1, le=30)] = 5

    @field_validator("mcp_bearer_token")
    @classmethod
    def validate_bearer_token(cls, value: SecretStr | None) -> SecretStr | None:
        """Require an explicit high-entropy local bearer token when MCP is configured.

        The token must use RFC 6750 ``b64token`` characters (ASCII letters, digits,
        and ``-._~+/`` with optional trailing ``=``). A non-ASCII token could never
        be compared safely or sent in an HTTP header, so it is refused at startup.
        """
        if value is not None:
            secret = value.get_secret_value()
            if (
                len(secret) < MIN_BEARER_TOKEN_LENGTH
                or len(secret) > MAX_BEARER_TOKEN_LENGTH
                or len(set(secret)) < 16
            ):
                raise ValueError("MCP bearer tokens must be long and non-repetitive")
            if BEARER_TOKEN_PATTERN.fullmatch(secret) is None:
                raise ValueError("MCP bearer tokens must use RFC 6750 token characters")
        return value

    @model_validator(mode="after")
    def validate_locations(self) -> Self:
        """Require absolute, disjoint data locations without creating them."""
        if not self.workspace_root.is_absolute() or not self.state_dir.is_absolute():
            raise ValueError("Configured data locations must be absolute")
        workspace = self.workspace_root.resolve()
        state = self.state_dir.resolve()
        if workspace.parent == workspace or state.parent == state:
            raise ValueError("A filesystem root cannot be a data location")
        if workspace.is_relative_to(state) or state.is_relative_to(workspace):
            raise ValueError("Workspace and state locations must not overlap")
        return self


def load_settings(path: Path | None = None) -> Settings:
    """Load explicit TOML, resolving relative locations against its parent.

    No environment variables or implicit config files are loaded. Any parse,
    validation, or filesystem error prevents startup without echoing raw input.
    """
    try:
        if path is None:
            return Settings()
        config_path = path.resolve()
        with config_path.open("rb") as source:
            values = tomllib.load(source)
        for field in ("workspace_root", "state_dir"):
            if field in values:
                value = values[field]
                if not isinstance(value, str) or not value:
                    raise ValueError("Data locations must be non-empty strings")
                location = Path(value)
                if not location.is_absolute():
                    location = config_path.parent / location
                # Preserve links/components for the native workspace opener to reject.
                # Resolving here would silently turn a junction into its outside target.
                values[field] = location
        return Settings.model_validate(values)
    except (OSError, ValueError, RuntimeError, ValidationError):
        raise ConfigurationError("Configuration is unavailable or invalid") from None
