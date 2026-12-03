"""Run the authenticated loopback MCP gateway."""

import argparse
import logging
from pathlib import Path

import uvicorn

from miku.authorization.service import ToolExecutor
from miku.config import ConfigurationError, load_settings
from miku.gateway.server import create_mcp_server, create_starlette_app
from miku.logging import LogEvent, configure_logging, log_event
from miku.workspace.errors import WorkspaceError
from miku.workspace.sandbox import RestrictedWorkspace


def main() -> int:
    """Start the local gateway or exit without partial initialization."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config", type=Path, required=True, help="Explicit TOML configuration file"
    )
    args = parser.parse_args()
    configure_logging()
    try:
        settings = load_settings(args.config)
        if settings.mcp_bearer_token is None:
            raise ConfigurationError("Configuration is unavailable or invalid")
    except ConfigurationError:
        log_event(LogEvent.CONFIGURATION_REJECTED, level=logging.ERROR)
        return 2
    configure_logging(settings.log_level)
    try:
        # Configuration-controlled provisioning only. Client paths never reach this operation.
        settings.workspace_root.mkdir(parents=True, exist_ok=True)
        with RestrictedWorkspace(settings.workspace_root, settings.workspace_id) as workspace:
            executor = ToolExecutor(workspace)
            server = create_mcp_server(executor, settings)
            app = create_starlette_app(server, settings)
            log_event(LogEvent.APPLICATION_STARTED)
            uvicorn.run(
                app,
                host=settings.host,
                port=settings.port,
                log_level="warning",
                access_log=False,
            )
    except (OSError, WorkspaceError, ConfigurationError, ValueError):
        log_event(LogEvent.CONFIGURATION_REJECTED, level=logging.ERROR)
        return 2
    return 0
