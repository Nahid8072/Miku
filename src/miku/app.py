"""A foundation status command, not an MCP server or filesystem tool runner."""

import argparse
import json
import logging
from pathlib import Path

from miku.config import ConfigurationError, load_settings
from miku.logging import LogEvent, configure_logging, log_event
from miku.policy.deny import DenyAllPolicyEngine
from miku.policy.interface import PolicyEngine


def create_policy_engine() -> PolicyEngine:
    """Select the only runtime engine; configuration cannot enable authorization."""
    return DenyAllPolicyEngine()


def main() -> int:
    """Validate configuration and report the deliberately inactive foundation."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, help="Explicit TOML configuration file")
    args = parser.parse_args()
    configure_logging()
    try:
        settings = load_settings(args.config)
    except ConfigurationError:
        log_event(LogEvent.CONFIGURATION_REJECTED, level=logging.ERROR)
        return 2
    configure_logging(settings.log_level)
    create_policy_engine()
    log_event(LogEvent.APPLICATION_STARTED)
    print(
        json.dumps(
            {
                "status": "foundation_only",
                "policy": "deny_all",
                "execution_enabled": False,
            }
        )
    )
    return 0
