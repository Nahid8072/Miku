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
- `File`: a relative path within a Workspace.

Context attributes should include only trusted, normalized values such as `workspaceId`, `pathClass`, `riskClass`, and `toolFingerprint`. Never trust a caller to assert its own role, approval status, workspace root, or policy version.

## Suggested starter policies

These are design examples. Validate them against the actual Cedar schema and the exact Cedar engine/binding version before use. The coding agent must add positive and negative policy tests.

```cedar
// Default behavior is implicit deny when no permit policy matches.

permit (
    principal is Agent,
    action == Action::"list_files",
    resource is Workspace
);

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
    resource.workspaceId == context.workspaceId &&
    context.pathClass == "workspace"
};

// Explicit hard-deny examples. A forbid overrides a permit.
forbid (
    principal,
    action,
    resource
)
when {
    context.pathClass == "outside_workspace"
};
```

The precise Cedar entity attributes and schema declarations must be made consistent. Cedar policies should not try to perform filesystem path resolution; Python's workspace layer computes the canonical path classification and enforces the actual filesystem boundary.

## Approval workflow mapping

| Tool | Cedar evaluation | Miku workflow |
|---|---|---|
| `list_files` | Permit for configured workspace | Execute after normal validation |
| `read_file` | Permit only for in-workspace file | Execute after normal validation |
| `write_file` | Permit only for in-workspace file and permitted risk class | Create pending request; require human approval and matching one-time permit |
| Unknown tool | No matching permit | Deny |
| Outside-workspace path | Explicit forbid / no permit | Hard deny; approval cannot override |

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
