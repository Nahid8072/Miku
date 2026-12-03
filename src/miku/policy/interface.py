"""Keep authorization engines independent of transport and filesystem code."""

from typing import Protocol

from miku.domain.models import AuthorizationDecision, Resource, ToolRequest


class PolicyEngine(Protocol):
    """Evaluate trusted context with fail-closed authorization semantics.

    Implementations must deny on missing, invalid, or ambiguous policy state.
    They must not execute tools or treat an approval as a policy decision.
    The future execution boundary must also deny if an engine raises.
    """

    def evaluate(self, request: ToolRequest, resource: Resource) -> AuthorizationDecision:
        """Return an authorization result without performing a protected operation."""
        ...
