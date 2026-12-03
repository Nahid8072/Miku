# Intent-Bound Execution Permits

## Purpose
A human approval must authorize one exact tool invocation, not grant broad permission to a tool or session.

## Canonical request binding
Build a canonical request document containing at least:

```json
{
  "gateway_id": "local-miku-instance",
  "agent_id": "registered-demo-agent",
  "session_id": "session-identifier",
  "workspace_id": "demo-workspace",
  "tool_server_id": "miku-filesystem-v1",
  "tool_name": "write_file",
  "tool_definition_fingerprint": "sha256:...",
  "arguments": {
    "path": "README.md",
    "content": "Updated documentation"
  },
  "policy_revision": "sha256:..."
}
```

Canonicalization must be deterministic and versioned. Define exact JSON rules (UTF-8, sorted object keys, no NaN/Infinity, stable number representation, preserve string bytes/code points, arrays retain order). Reject unsupported values. Do not normalize file content in a way that changes what is written. Hash the full canonical request using SHA-256.

## Permit lifecycle

`PENDING -> APPROVED -> CONSUMED`

Allowed terminal transitions also include `REJECTED`, `EXPIRED`, and `REVOKED`. No transition returns a consumed permit to approved.

A permit record should contain:
- random permit ID;
- cryptographically random opaque secret (at least 256 bits of entropy);
- only a cryptographic hash of the secret stored at rest;
- canonical request hash;
- tool name and definition fingerprint;
- registered agent/client and session IDs;
- workspace ID;
- policy revision;
- creation and expiry timestamps in UTC;
- state and approval audit metadata;
- consumption timestamp and execution correlation ID.

## Creation and use
1. A write request passes schema validation, workspace validation, tool fingerprint verification, and Cedar evaluation.
2. Miku stores a pending request, including the exact normalized arguments needed for execution. Apply safe redaction in the TUI; do not silently alter the actual argument payload.
3. The operator reviews the tool, resource path, and full relevant diff/content (bounded and safely escaped) and approves or rejects.
4. On approval, Miku creates a short-lived permit for the canonical request hash and stores only the secret hash. The secret is delivered only to the trusted gateway flow; it is never shown to or chosen by the model.
5. Immediately before execution, Miku reconstructs the canonical request from the exact operation it is about to execute and verifies every binding field.
6. In a database transaction, atomically change `APPROVED` to `CONSUMED` only if the secret hash, request hash, identities, policy revision, state, and expiry all match.
7. Only the process that successfully consumed the permit may invoke the runner.
8. Record execution success/failure. If the process crashes after consumption, do not allow replay; create a new approval for a retry.

This provides **at-most-once permit consumption**, not guaranteed exactly-once filesystem execution across crashes. Be explicit about that distinction.

## Atomicity and concurrency
Use a transaction with a conditional state update (for example, `UPDATE ... WHERE state='APPROVED' AND expires_at > now ...`) and verify exactly one row was updated. The database must enforce uniqueness and the transaction must be tested with concurrent consumers. Never implement one-time semantics as a read-then-write sequence outside a transaction.

## Expiration and revocation
- Use UTC-aware timestamps.
- Choose a short configurable expiry (for the demo, 60–120 seconds is reasonable).
- Check expiry at consumption, not only when displaying the request.
- Reject on policy revision mismatch, tool fingerprint mismatch, session mismatch, or workspace mismatch.
- A policy change invalidates outstanding approvals in the MVP.

## Never do these
- Never issue a reusable “approved tool” flag.
- Never bind a permit only to a tool name.
- Never trust a permit ID as a bearer secret if it is guessable.
- Never accept an agent-supplied “approved=true” argument.
- Never consume a permit before checking that its request hash matches.
- Never permit a retry by resetting a consumed permit to approved.
- Never let approval override the workspace hard-deny rule.
