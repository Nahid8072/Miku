# Cedar Policy Model

## Responsibility split
- **Cedar:** deterministic authorization decision (Permit/Forbid) based on principal, action, resource, and trusted context.
- **Miku workflow:** decides whether an otherwise permitted operation requires human review, stores pending approval, issues permits, handles expiry/replay, and audits.
- **Tool runner:** validates the permit and performs the constrained side effect.

`REVIEW` is not a native Cedar decision. Do not encode a third decision in Cedar or infer approval from a missing policy result.

## Entity model (initial proposal)

- `Agent`: the MCP client identity registered by Miku (not a caller-supplied free-form label).
- `Action`: tool-level action, for example `list_files`, `read_file`, or `write_file`.
- `Workspace`: a configured Miku-managed workspace.
- `Directory`: the target of `list_files`. Built from `DirectoryResource(workspace_id, path)`; `path` is `"."` for the workspace root and otherwise the canonical `/`-joined relative directory (for example `nested` or `a/b`). Root and subdirectory listings are therefore distinct resources (ADR-017).
- `File`: the target of `read_file`/`write_file`, built from `FileResource(workspace_id, path)`.

`ToolExecutor` derives these resources from the pinned workspace identity and the components accepted by the path grammar. They are never read from tool arguments, which have no resource field. Both resource models reject non-canonical paths, so `./x`, `x/`, and `a/../b` cannot reach policy.

Context attributes should include only trusted, normalized values such as `workspaceId`, `riskClass`, and `toolFingerprint`. Never trust a caller to assert its own role, approval status, workspace root, or policy version. There is no `pathClass` attribute: outside-workspace, traversal, and ambiguous paths are rejected before policy evaluation and never reach Cedar, so a policy cannot (and need not) forbid them. Use directory or path-prefix conditions for sensitive areas inside the workspace.

## Suggested starter policies

These are design examples. Validate them against the actual Cedar schema and the exact Cedar engine/binding version before use. The coding agent must add positive and negative policy tests.

```cedar
// Default behavior is implicit deny when no permit policy matches.

// Root listing only; a subdirectory listing is a different resource.
permit (
    principal is Agent,
    action == Action::"list_files",
    resource is Directory
)
when {
    resource.workspaceId == context.workspaceId &&
    resource.path == "."
};

permit (
    principal is Agent,
    action == Action::"read_file",
    resource is File
)
when {
    resource.workspaceId == context.workspaceId
};

// Writes may be policy-eligible but Miku's workflow still requires
// exact human approval before the tool runner performs the write.
permit (
    principal is Agent,
    action == Action::"write_file",
    resource is File
)
when {
    resource.workspaceId == context.workspaceId
};

// Explicit hard-deny example inside the workspace. A forbid overrides a permit.
forbid (
    principal,
    action == Action::"list_files",
    resource is Directory
)
when {
    resource.path == "private" || resource.path like "private/*"
};
```

The precise Cedar entity attributes and schema declarations must be made consistent. Cedar policies should not try to perform filesystem path resolution; Python's workspace layer computes the canonical path classification and enforces the actual filesystem boundary.

## Approval workflow mapping

| Tool | Cedar evaluation | Miku workflow |
|---|---|---|
| `list_files` | Permit for the specific directory (`"."` root or a relative path) | Execute after normal validation, subject to ADR-019 read prerequisites |
| `read_file` | Permit only for in-workspace file | Execute after normal validation, subject to ADR-019 read prerequisites |
| `write_file` | Permit only for in-workspace file and permitted risk class | Create pending request; require human approval and matching one-time permit |
| Unknown tool | No matching permit | Deny |
| Outside-workspace or ambiguous path | Never evaluated: rejected by path validation first | Hard deny (`invalid_path`); approval cannot override |

## Production composition (ADR-019)

A Cedar Allow is necessary but never sufficient. Production stays deny-by-default after Cedar is integrated. A protected read succeeds only with a validated policy bundle, minimal durable audit written before the side effect, and a matching tool fingerprint. A write additionally needs a consumed intent-bound execution permit. No configuration or runtime switch can skip these gates; any missing prerequisite denies. The adapter accepts Allow only when Cedar returns `Allow` with zero diagnostics.

## Policy lifecycle
- Load policies and schema from controlled files.
- Validate the complete bundle before activation.
- If validation fails, do not activate it.
- Calculate and record a policy bundle hash/revision.
- A permit records the policy revision under which it was approved.
- If the active policy revision changes before execution, require re-evaluation; for this MVP, invalidate pending permits on policy revision change.
- Do not allow the TUI to edit and hot-reload raw policy text until validation, atomic activation, rollback, and audit are implemented.

## Cedar integration note
The official Cedar engine is implemented in Rust. The `cedarpy` package exposes Python bindings but is community-maintained and explicitly not an official Cedar team binding. Keep it behind `PolicyEngine` and verify supported Python/platform wheels and engine version in the actual development environment. If it is not viable, stop and report the issue; do not silently substitute Python booleans for Cedar.
