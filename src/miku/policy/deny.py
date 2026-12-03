"""Safe placeholder until a validated Cedar adapter is introduced."""

from miku.domain.models import AuthorizationDecision, Resource, ToolRequest


class DenyAllPolicyEngine:
    """Always deny; this is not a Python replacement for Cedar policies."""

    def evaluate(self, request: ToolRequest, resource: Resource) -> AuthorizationDecision:
        """Deny every request without examining content or performing I/O."""
        return AuthorizationDecision()
