"""Cedar-backed ``PolicyEngine`` adapter (Milestone 3, ADR-021; hardened in 3.1).

This module is the only place that imports ``cedarpy``. It is NOT selected by any
production composition: ``miku.app`` and ``miku.server_cli`` still use
``DenyAllPolicyEngine``. A Cedar Allow is necessary but not sufficient for future
production execution (durable audit, tool fingerprints, and write permits remain).

``cedarpy`` is a community-maintained binding (k9securityio/cedar-py), not an
official Cedar project binding. It is pinned in ``pyproject.toml``/``uv.lock``.
"""

import hashlib
import json
from dataclasses import dataclass
from importlib import metadata
from importlib.resources import files
from pathlib import Path
from typing import Any, Final, Literal
from uuid import UUID

import cedarpy
from pydantic import TypeAdapter

from miku.domain.models import (
    AuthorizationDecision,
    DirectoryResource,
    FileResource,
    RequestContext,
    Resource,
    Revision,
    ToolRequest,
    WorkspaceResource,
    resource_for,
)
from miku.workspace.paths import PATH_KEY_CHARACTERS, path_key, validate_path

BINDING_VERSION: Final = "miku-cedar-binding/2"
"""Version of the Python-side entity/action/context mapping; part of the revision.

``/2`` (Milestone 3.1): File/Directory entity IDs use the case-insensitive
``path_key`` and both entity types gain a ``pathKey`` attribute.
"""

CEDARPY_VERSION: Final = "4.12.2"
"""The only ``cedarpy`` release this adapter has been verified against.

Must equal the ``pyproject.toml``/``uv.lock`` pin. An engine refuses to load
(``engine_unverified``) under any other installed version, so a dependency bump
cannot silently keep old revisions valid: whoever bumps cedarpy must re-verify
the adapter and update this constant and ``CEDAR_ENGINE_VERSION`` together.
"""

CEDAR_ENGINE_VERSION: Final = "4.12.0"
"""The Cedar core (Rust ``cedar-policy`` crate) version bundled by ``CEDARPY_VERSION``.

cedarpy exposes no runtime API for it. Sources, checked 2026-12-03: the
CycloneDX SBOM shipped in the cedarpy 4.12.2 wheel
(``cedarpy-4.12.2.dist-info/sboms/cedarpy.cyclonedx.json``) lists
``cedar-policy``, ``cedar-policy-core`` and ``cedar-policy-formatter`` at 4.12.0,
and cedarpy's README release table maps cedarpy v4.12.2 to Cedar v4.12.0. The
engine re-reads that SBOM at load time and refuses to load if it disagrees.
"""

_SBOM_PATH: Final = "sboms/cedarpy.cyclonedx.json"

MAX_BUNDLE_TEXT_BYTES: Final = 256 * 1024

_RESOURCE: Final = TypeAdapter(Resource)
_REVISION: Final = TypeAdapter(Revision)

# Policies the adapter's own mapping relies on. They are validated (never
# evaluated) against a candidate schema, so a schema that does not declare every
# action/resource pairing the adapter produces, with every resource attribute and
# every context attribute present, required and String-typed, is rejected at load
# time. The strict validator reports optional attributes read without ``has``,
# wrong types, missing attributes, and resource types an action does not accept.
_ALL_CONTEXT: Final = (
    'context.gatewayId == "" && context.sessionId == "" && context.workspaceId == ""'
)
_PATH_ATTRS: Final = 'resource.workspaceId == "" && resource.path == "" && resource.pathKey == ""'
_BINDING_PROBE: Final = "\n".join(
    f'permit (principal is Agent, action == Action::"{action}", resource is {kind})'
    f" when {{ {_ALL_CONTEXT}{' && ' + _PATH_ATTRS if kind != 'Workspace' else ''} }};"
    for action, kind in (
        ("list_files", "Workspace"),
        ("list_files", "Directory"),
        ("read_file", "File"),
        ("write_file", "File"),
    )
)

# Load-time evaluation probe: every resource shape the adapter builds (root
# listing, nested directory listing, root-level and nested files) is run through
# the real request/entity construction and ``is_authorized`` against the
# candidate schema. Cedar validates the request (context shape) and the entities
# (attributes, types, and every parent edge) against the schema, so a narrowed
# context, an extra required attribute, or a hierarchy the adapter cannot satisfy
# fails here, before the engine exists, instead of denying every call later.
# The policy also checks the adapter's own hierarchy: each resource must be
# ``in`` the expected ancestor.
_PROBE_CONTEXT: Final = RequestContext(
    gateway_id="miku-probe-gateway",
    agent_id="miku-probe-agent",
    session_id="miku-probe-session",
    workspace_id="miku-probe-workspace",
)
_PROBE_REQUEST_ID: Final = UUID("00000000-0000-4000-8000-000000000000")
_PROBE_WORKSPACE: Final = 'Workspace::"miku-probe-workspace"'
_PROBE_DIRECTORY: Final = 'Directory::"miku-probe-workspace/probe/dir"'
_PROBE_CASES: Final = (
    ("list_files", ".", _PROBE_WORKSPACE),
    ("list_files", "Probe/Dir", _PROBE_WORKSPACE),
    ("list_files", "Probe/Dir", _PROBE_DIRECTORY),
    ("read_file", "Probe.txt", _PROBE_WORKSPACE),
    ("read_file", "Probe/Dir/File.txt", _PROBE_DIRECTORY),
    ("write_file", "Probe.txt", _PROBE_WORKSPACE),
    ("write_file", "Probe/Dir/File.txt", _PROBE_WORKSPACE),
    ("write_file", "Probe/Dir/File.txt", _PROBE_DIRECTORY),
)


def _probe_policy(tool: str, ancestor: str) -> str:
    return (
        f'permit (principal == Agent::"{_PROBE_CONTEXT.agent_id}",'
        f' action == Action::"{tool}", resource in {ancestor})'
        f' when {{ context.gatewayId == "{_PROBE_CONTEXT.gateway_id}"'
        f' && context.sessionId == "{_PROBE_CONTEXT.session_id}"'
        f' && context.workspaceId == "{_PROBE_CONTEXT.workspace_id}" }};'
    )


LoadFailure = Literal[
    "bundle_unreadable",
    "engine_unverified",
    "schema_invalid",
    "schema_binding_mismatch",
    "policy_invalid",
    "policy_validation_failed",
    "policy_not_case_normalized",
]


class PolicyLoadError(Exception):
    """The Cedar bundle cannot become active. Carries a closed code, never Cedar text."""

    def __init__(self, code: LoadFailure) -> None:
        self.code = code
        super().__init__(code)


def default_schema_text() -> str:
    """Return the packaged Miku Cedar schema text."""
    return files("miku.policy").joinpath("miku.cedarschema").read_text(encoding="utf-8")


def compute_policy_revision(
    schema_text: str,
    policies_text: str,
    binding_version: str = BINDING_VERSION,
    *,
    cedarpy_version: str = CEDARPY_VERSION,
    cedar_engine_version: str = CEDAR_ENGINE_VERSION,
) -> str:
    """Return ``sha256:<hex>`` over a canonical encoding of the bundle and engine.

    The encoding is canonical JSON (sorted keys, no whitespace, ASCII escapes) of
    the exact schema text, exact policy text, binding version, cedarpy version and
    Cedar core engine version. A change to any of the five (including whitespace
    or comments) changes the revision, and no concatenation ambiguity exists
    between fields.
    """
    payload = json.dumps(
        {
            "binding": binding_version,
            "cedar_engine": cedar_engine_version,
            "cedarpy": cedarpy_version,
            "policies": policies_text,
            "schema": schema_text,
        },
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    ).encode("ascii")
    return "sha256:" + hashlib.sha256(payload).hexdigest()


def installed_engine_versions() -> tuple[str, str]:
    """Return ``(cedarpy_version, cedar_engine_version)`` of the installed binding.

    Security-sensitive: these values go into every policy revision. Both are read
    from the installed distribution (package metadata and the wheel's CycloneDX
    SBOM) and must equal the verified ``CEDARPY_VERSION``/``CEDAR_ENGINE_VERSION``.
    Any mismatch, missing metadata, or unreadable SBOM raises
    ``PolicyLoadError("engine_unverified")``.
    """
    try:
        distribution = metadata.distribution("cedarpy")
        installed = distribution.version
        sbom_text = distribution.read_text(_SBOM_PATH)
        if sbom_text is None:
            raise PolicyLoadError("engine_unverified")
        sbom = json.loads(sbom_text)
        engines = {
            component.get("version")
            for component in sbom["components"]
            if isinstance(component, dict) and component.get("name") == "cedar-policy"
        }
    except PolicyLoadError:
        raise
    except Exception:
        raise PolicyLoadError("engine_unverified") from None
    if installed != CEDARPY_VERSION or engines != {CEDAR_ENGINE_VERSION}:
        raise PolicyLoadError("engine_unverified")
    return installed, CEDAR_ENGINE_VERSION


def _is_path_key_attribute(node: object) -> bool:
    return (
        isinstance(node, dict)
        and set(node) == {"."}
        and isinstance(node["."], dict)
        and node["."].get("attr") == "pathKey"
    )


def _normalized_literal(value: object) -> bool:
    return isinstance(value, str) and set(value) <= PATH_KEY_CHARACTERS


def _case_normalized(node: object) -> bool:
    """Check a Cedar JSON policy tree for case-sensitive path matching.

    Security-sensitive (M3-01). Rejects any read of the case-exact ``path``
    attribute; any ``File``/``Directory`` literal whose path part is not already a
    ``path_key``; any ``pathKey`` comparison or ``like`` pattern with a literal
    that is not lowercase key text; and any other use of ``pathKey``. Such a rule
    could never match a key, so a ``forbid`` written that way would silently miss
    case variants. Unknown shapes are walked generically and pass only if
    nothing below them is rejected.
    """
    if isinstance(node, list):
        return all(_case_normalized(item) for item in node)
    if not isinstance(node, dict):
        return True
    if set(node) == {"type", "id"} and node.get("type") in ("File", "Directory"):
        entity_id = node.get("id")
        if not isinstance(entity_id, str):
            return False
        return _normalized_literal(entity_id.partition("/")[2])
    if (
        set(node) == {"."}
        and isinstance(node["."], dict)
        and node["."].get("attr") in ("path", "pathKey")
    ):
        return False
    if set(node) == {"like"} and isinstance(node["like"], dict):
        body = node["like"]
        if _is_path_key_attribute(body.get("left")):
            pattern = body.get("pattern")
            if not isinstance(pattern, list):
                return False
            for element in pattern:
                if element == "Wildcard":
                    continue
                if not (isinstance(element, dict) and set(element) == {"Literal"}):
                    return False
                if not _normalized_literal(element["Literal"]):
                    return False
            return _case_normalized(body["left"]["."].get("left"))
    for operator in ("==", "!="):
        if set(node) == {operator} and isinstance(node[operator], dict):
            body = node[operator]
            left, right = body.get("left"), body.get("right")
            if _is_path_key_attribute(left) or _is_path_key_attribute(right):
                sides = (left, right)
                for side in sides:
                    if _is_path_key_attribute(side):
                        if not _case_normalized(side["."].get("left")):
                            return False
                    elif not (
                        isinstance(side, dict)
                        and set(side) == {"Value"}
                        and _normalized_literal(side["Value"])
                    ):
                        return False
                return True
    return all(_case_normalized(value) for value in node.values())


def policies_are_case_normalized(policies_text: str) -> bool:
    """Return True only if no policy can match File/Directory paths case-sensitively.

    Parses the policies into Cedar's JSON policy format with cedarpy and checks
    the tree with ``_case_normalized``. Any conversion failure returns False.
    """
    try:
        tree = json.loads(cedarpy.policies_to_json_str(policies_text))
    except Exception:
        return False
    return _case_normalized(tree)


def _read_bounded_text(path: Path) -> str:
    try:
        with path.open("rb") as source:
            data = source.read(MAX_BUNDLE_TEXT_BYTES + 1)
        if len(data) > MAX_BUNDLE_TEXT_BYTES:
            raise PolicyLoadError("bundle_unreadable")
        return data.decode("utf-8", errors="strict")
    except PolicyLoadError:
        raise
    except (OSError, UnicodeError, ValueError):
        raise PolicyLoadError("bundle_unreadable") from None


@dataclass(frozen=True, slots=True)
class CedarPolicyBundle:
    """Immutable schema and policy text. Construction does not validate it.

    Only ``CedarPolicyEngine`` validates a bundle; an unvalidated bundle grants
    nothing on its own.
    """

    schema_text: str
    policies_text: str

    @classmethod
    def from_files(
        cls, policies_path: Path, schema_path: Path | None = None
    ) -> "CedarPolicyBundle":
        """Read UTF-8 policy text (and optionally a schema) from controlled files.

        Without ``schema_path`` the packaged Miku schema is used. Any read,
        size, or decoding failure raises ``PolicyLoadError``.
        """
        policies = _read_bounded_text(policies_path)
        if schema_path is None:
            try:
                schema = default_schema_text()
            except (OSError, UnicodeError, ValueError):
                raise PolicyLoadError("bundle_unreadable") from None
        else:
            schema = _read_bounded_text(schema_path)
        return cls(schema_text=schema, policies_text=policies)

    @property
    def revision(self) -> str:
        """The deterministic revision for this bundle under the verified engine.

        Uses the verified ``CEDARPY_VERSION``/``CEDAR_ENGINE_VERSION``. An engine
        only exists when the installed binding matches them, so an engine built
        from this bundle has exactly this revision.
        """
        return compute_policy_revision(self.schema_text, self.policies_text)


def _entity(
    kind: str, entity_id: str, attrs: dict[str, str], parent: dict[str, str] | None
) -> dict[str, Any]:
    return {
        "uid": {"type": kind, "id": entity_id},
        "attrs": attrs,
        "parents": [] if parent is None else [parent],
    }


def _uid(kind: str, entity_id: str) -> dict[str, str]:
    return {"type": kind, "id": entity_id}


def _path_entity_id(workspace_id: str, parts: tuple[str, ...]) -> str:
    # Identifiers cannot contain "/", and path components cannot be empty or
    # contain "/", so "<workspace>/<key>" is unambiguous across workspaces. The
    # path part is the case-insensitive key, so names Windows treats as the same
    # are the same Cedar entity (and the same `in` hierarchy node).
    return workspace_id + "/" + path_key(parts)


class CedarPolicyEngine:
    """Evaluate Miku requests with Cedar; deny on anything but a clean Allow.

    The schema, policies, and adapter binding are parsed and validated in the
    constructor, which raises ``PolicyLoadError`` on any failure, so an engine
    instance only exists for a validated bundle. The revision is fixed for the
    lifetime of the instance; there is no reload.
    """

    def __init__(self, bundle: CedarPolicyBundle) -> None:
        if not isinstance(bundle, CedarPolicyBundle) or not (
            isinstance(bundle.schema_text, str) and isinstance(bundle.policies_text, str)
        ):
            raise PolicyLoadError("bundle_unreadable")
        cedarpy_version, engine_version = installed_engine_versions()
        try:
            schema = cedarpy.Schema.from_str(bundle.schema_text)
        except Exception:
            raise PolicyLoadError("schema_invalid") from None
        try:
            binding = cedarpy.validate_policies(_BINDING_PROBE, schema)
            binding_ok = binding.validation_passed is True and not binding.errors
        except Exception:
            binding_ok = False
        if not binding_ok:
            raise PolicyLoadError("schema_binding_mismatch")
        self._schema = schema
        if not self._probe_evaluation():
            raise PolicyLoadError("schema_binding_mismatch")
        try:
            policies = cedarpy.PolicySet.from_str(bundle.policies_text)
        except Exception:
            raise PolicyLoadError("policy_invalid") from None
        try:
            validation = cedarpy.validate_policies(bundle.policies_text, schema)
            policies_ok = validation.validation_passed is True and not validation.errors
        except Exception:
            policies_ok = False
        if not policies_ok:
            raise PolicyLoadError("policy_validation_failed")
        if not policies_are_case_normalized(bundle.policies_text):
            raise PolicyLoadError("policy_not_case_normalized")
        self._policies = policies
        self._revision: str = _REVISION.validate_python(
            compute_policy_revision(
                bundle.schema_text,
                bundle.policies_text,
                cedarpy_version=cedarpy_version,
                cedar_engine_version=engine_version,
            )
        )

    def _probe_evaluation(self) -> bool:
        """Run every resource shape through the real build and Cedar evaluation.

        Returns True only if each probe yields a genuine, error-free Allow. See
        ``_PROBE_CASES``. Never raises.
        """
        try:
            for tool, path, ancestor in _PROBE_CASES:
                probe_request = ToolRequest.model_validate(
                    {
                        "request_id": _PROBE_REQUEST_ID,
                        "context": _PROBE_CONTEXT,
                        "call": {"tool": tool, "arguments": {"path": path, "content": ""}}
                        if tool == "write_file"
                        else {"tool": tool, "arguments": {"path": path}},
                    }
                )
                parts = validate_path(path, allow_root=tool == "list_files")
                resource = resource_for(probe_request.call.tool, _PROBE_CONTEXT.workspace_id, parts)
                cedar_request, entities = self._build(probe_request, resource)
                result = cedarpy.is_authorized(
                    cedar_request,
                    cedarpy.PolicySet.from_str(_probe_policy(tool, ancestor)),
                    entities,
                    schema=self._schema,
                )
                if not (
                    isinstance(result, cedarpy.AuthzResult)
                    and result.decision is cedarpy.Decision.Allow
                    and result.diagnostics.errors == []
                    and len(result.diagnostics.reasons) == 1
                ):
                    return False
        except Exception:
            return False
        return True

    @property
    def revision(self) -> str:
        """The immutable revision of the validated bundle this engine enforces."""
        return self._revision

    def evaluate(self, request: ToolRequest, resource: Resource) -> AuthorizationDecision:
        """Return Allow only for a clean Cedar Allow; otherwise a denial.

        Never raises. Malformed input, inconsistent resources, Cedar Deny,
        NoDecision, any diagnostic error (even alongside Allow), unexpected
        result shapes, and exceptions all deny.
        """
        try:
            cedar_request, entities = self._build(request, resource)
            result = cedarpy.is_authorized(
                cedar_request, self._policies, entities, schema=self._schema
            )
            return self._interpret(result)
        except Exception:
            return AuthorizationDecision(effect="deny", reason="policy_error")

    def _build(self, request: object, resource: object) -> tuple[dict[str, Any], Any]:
        """Revalidate inputs and build the Cedar request and entities from them only."""
        valid = ToolRequest.model_validate(request)
        target = _RESOURCE.validate_python(resource)
        context = valid.context
        tool = valid.call.tool
        if target.workspace_id != context.workspace_id:
            raise ValueError("resource workspace does not match the trusted context")
        # The resource must be exactly the one Miku derives from this request's
        # validated path; a mismatched or substituted resource is malformed.
        parts = validate_path(valid.call.arguments.path, allow_root=tool == "list_files")
        if resource_for(tool, context.workspace_id, parts) != target:
            raise ValueError("resource does not match the validated request")

        workspace_uid = _uid("Workspace", context.workspace_id)
        entities: list[dict[str, Any]] = [
            _entity("Agent", context.agent_id, {}, None),
            _entity("Workspace", context.workspace_id, {}, None),
        ]
        parent = workspace_uid
        directory_parts = parts if isinstance(target, DirectoryResource) else parts[:-1]
        for depth in range(1, len(directory_parts) + 1):
            prefix = directory_parts[:depth]
            directory_id = _path_entity_id(context.workspace_id, prefix)
            attrs = {
                "workspaceId": context.workspace_id,
                "path": "/".join(prefix),
                "pathKey": path_key(prefix),
            }
            entities.append(_entity("Directory", directory_id, attrs, parent))
            parent = _uid("Directory", directory_id)
        if isinstance(target, WorkspaceResource):
            resource_uid = workspace_uid
        elif isinstance(target, DirectoryResource):
            resource_uid = parent
        elif isinstance(target, FileResource):
            file_id = _path_entity_id(context.workspace_id, parts)
            attrs = {
                "workspaceId": context.workspace_id,
                "path": target.path,
                "pathKey": path_key(parts),
            }
            entities.append(_entity("File", file_id, attrs, parent))
            resource_uid = _uid("File", file_id)
        else:  # pragma: no cover - the discriminated union is closed
            raise ValueError("unknown resource kind")

        cedar_request: dict[str, Any] = {
            "principal": _uid("Agent", context.agent_id),
            "action": _uid("Action", tool),
            "resource": resource_uid,
            "context": {
                "gatewayId": context.gateway_id,
                "sessionId": context.session_id,
                "workspaceId": context.workspace_id,
            },
        }
        # Validating entities against the schema rejects any hierarchy or
        # attribute shape the schema does not allow.
        handle = cedarpy.Entities.from_json_str(json.dumps(entities), schema=self._schema)
        return cedar_request, handle

    def _interpret(self, result: object) -> AuthorizationDecision:
        """Map a Cedar result to a decision; only an error-free Allow permits."""
        if not isinstance(result, cedarpy.AuthzResult):
            return AuthorizationDecision(effect="deny", reason="policy_error")
        decision = result.decision
        errors = result.diagnostics.errors
        reasons = result.diagnostics.reasons
        if not isinstance(errors, list) or errors or not isinstance(reasons, list):
            return AuthorizationDecision(effect="deny", reason="policy_error")
        if decision is cedarpy.Decision.Allow and reasons:
            return AuthorizationDecision(
                effect="allow", reason="policy_allowed", policy_revision=self._revision
            )
        if decision is cedarpy.Decision.Deny:
            return AuthorizationDecision(
                effect="deny", reason="policy_denied", policy_revision=self._revision
            )
        # NoDecision, an Allow without a determining policy, or an unknown value.
        return AuthorizationDecision(effect="deny", reason="policy_error")
