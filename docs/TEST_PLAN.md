# Test Plan

## Milestone 2.1 coverage

New tests that run on every platform:

- `tests/unit/test_resource_model.py`: root and subdirectory `DirectoryResource`
  values are distinct; both resource models reject non-canonical, traversal,
  drive/ADS/device, reserved, and non-ASCII paths, unknown kinds, and extra fields.
- `tests/security/test_list_files_authorization.py`: through the real
  `ToolExecutor` with a workspace test double, the policy receives the validated
  directory (`"."` for root) at both evaluations; a root-only policy denies
  subdirectories and a `public`-only policy denies root, siblings, children, and
  case variants without entering the runner (negative); allowed listings reach
  the runner (positive); ambiguous paths fail before policy; client-supplied
  resource fields and other-workspace contexts are rejected; the production
  engine denies root and subdirectory listings.
- `tests/security/test_portable_gateway.py`: real uvicorn + MCP SDK with the test
  double. Non-ASCII bearer header bytes get 401 (previously 500); the SDK
  private session accessor canary checks the policy's session ID against the
  server-issued `Mcp-Session-Id` while caller `_meta` is ignored; `mcp` and
  `mcp-types` are pinned to 2.3.0; production composition denies listings.
- `tests/unit/test_gateway_validation.py`: verifier and configuration accept
  only RFC 6750 `b64token` tokens and never raise on non-ASCII input; the session
  accessor returns `None` if SDK internals change.
- `tests/unit/test_dependency_declarations.py`: every third-party module imported
  by `src/miku` maps to a declared runtime dependency.

Windows-only: `tests/integration/test_workspace.py` now asserts the listing
resource path and adds a root-only listing policy test on the real backend. These
have not been executed yet.

The real-backend gateway fixture (`gateway_case`) now skips explicitly off
Windows, like `workspace_case`, instead of failing with `unsupported_platform`.
Those 14 tests still only run on Windows.

### Outstanding: symlink tests and Windows CI

Six real symlink tests have never run: the `directory_symlink` variants of
`test_directory_links_never_access_the_outside_target` and all three variants of
`test_file_symlink_is_rejected` (`list_files`, `read_file`, `write_file`). They
skip on `WinError 1314`. Until they pass on Windows, symlink-escape protection is
not a verified property. Before any milestone enables successful protected calls,
add Windows CI (x64, local NTFS, symlink privilege via Developer Mode or an
elevated runner) that runs the full suite with `--platform win32` typing, fails
if any of the six skip, and records counts. A Linux job should run formatting,
linting, `mypy --platform win32 src`, and the portable tests.

### Verified commands (Linux, Milestone 2.1)

```bash
uv sync --locked --group compatibility
uv run --locked ruff format --check .
uv run --locked ruff check .
uv run --locked mypy --platform win32 src
uv run --locked --group compatibility pytest -q tests
uv run --locked --group compatibility pytest -q tests/compatibility
```

## Milestone 2 coverage

`tests/integration/test_mcp_gateway.py` starts a real uvicorn Streamable HTTP
service on loopback and uses the official MCP client. It verifies discovery of
exactly `list_files`, `read_file`, and `write_file`; default-deny valid calls;
structured denial results; absence of write side effects; successful write/read/
list behavior only with an injected test policy; server-controlled identity and
one SDK-generated session ID; rejection of extra identity arguments, missing
fields, wrong argument types, and traversal without exposing outside content.

`tests/security/test_mcp_gateway_transport.py` uses raw HTTP requests against the
same real service. It verifies valid loopback initialization, valid exact Origin,
HTTP 401 for missing/wrong bearer tokens, HTTP 403 for invalid Origin, HTTP 421
for invalid Host values, HTTP 413 for oversized bodies, closed malformed-JSON
handling, non-JSON POST rejection, and fabricated-session rejection before any
policy/executor invocation.

`tests/integration/test_demo_client.py` runs the deterministic client against both
production-style deny-all and isolated injected-policy compositions. It verifies
fixed discovery/list/read/write/unauthorized steps, structured output, no default
write, and successful execution only under the test policy.

`tests/security/test_execution_deadline.py` verifies expired deadlines stop before
policy or filesystem work and invalid deadline values fail closed. CLI tests verify
the MCP server refuses startup without an explicit non-repetitive bearer token of
at least 32 characters. Unit tests cover exact raw `tools/call` shapes, rejection
of task/input-response/request-state extensions, `_meta` pass-through, and server
construction without a token.

These tests use real MCP communication. They do not treat transport success as
authorization. They also do not prove OAuth identity, multi-user session isolation,
complete denial-of-service resistance, or cancellation of a blocked native syscall.

## Milestone 1 coverage

`tests/unit/test_workspace_paths.py` tests the portable grammar and limits.
`tests/integration/test_workspace.py` exercises the three operations through
`ToolExecutor`, including exact UTF-8 bytes, overwrite semantics, nested paths,
sorted listings, denial, policy errors/revocation/revision changes, forged models,
workspace binding, byte limits, invalid encoding, and closed-handle behavior.

`tests/security/test_workspace.py` covers traversal, actual absolute outside
paths, drive/UNC/device paths, ADS, DOS devices, case/short-name aliases, links,
root/ancestor junctions, configuration preserving junctions for rejection,
target substitution, and failures without outside writes.

Race/failure regressions include:

- A policy callback attempts to rename a held parent or remove an open target.
- A new destination appears after preparation; commit must not replace it.
- A junction appears before preparation or at a previously missing target.
- A hard link is added after initial metadata checks; revalidation denies.
- A late hard link to the old target retains old bytes after staged replacement.
- A substituted destination hard link is replaced without modifying its outside inode.
- Partial staging writes and failed commits preserve the old target and clean up staging.
- Orphan staging files cannot be read/written by tools and make listings fail closed.

These are targeted interleavings, not exhaustive concurrent-state exploration.
The test fixture uses a neutral temporary CWD so a native relative-path regression
cannot accidentally target repository files. Permitting policy fixtures exist
only in tests, and successful calls always pass through the application boundary.

Windows symlink tests skip explicitly on error 1314 (privilege unavailable).
Junction and hard-link failures do not silently skip. Unsupported backend platforms
are tested for denial; no positive POSIX filesystem support is claimed.
The full suite retains every Milestone 0 test, including CLI status behavior.
See `MILESTONE_1.md` for exact commands, counts, and remaining gaps.

## Milestone 0 coverage

The implemented tests cover strict configuration, invalid startup, immutable typed
requests, rejection of caller approval fields, unambiguous decision models,
unconditional default denial without filesystem I/O, and secret-safe diagnostic
logging (including additional logging handlers).

CLI integration tests launch the installed module from a temporary directory and
verify that it does not create runtime data. Optional compatibility probes validate
MCP v2 imports/signatures, a headless Textual lifecycle, and the native cedarpy
validation/evaluation contracts. They are not Miku integration features.

The authoritative commands, versions, results, and clean-install procedure are in
`MILESTONE_0.md`. The security and integration scenarios below remain requirements
for later milestones; their absence is not a passed security gate.

## Testing layers

### Unit tests
- Request canonicalization is deterministic and versioned.
- Invalid JSON values and unsupported arguments are rejected.
- Cedar adapter maps inputs and results correctly.
- Policy parse/validation/evaluation failures fail closed.
- Workspace path validation rejects absolute paths, `..`, null bytes, symlink traversal, and malformed paths.
- Tool fingerprints change when any security-relevant definition/schema field changes.
- Permit expiry, revocation, binding, and state transitions are correct.
- Audit redaction removes secrets and does not store tool output contents by default.

### Integration tests
- MCP client discovers and calls `list_files`, `read_file`, and `write_file` through Miku.
- A policy-allowed read executes and returns expected content.
- A write becomes pending and produces no filesystem change before approval.
- An approved exact write executes once.
- Denied requests do not reach the tool runner.
- TUI/control API can list and resolve pending requests without exposing operator tokens.

### Adversarial/security tests
1. `../` traversal and encoded/alternate path forms.
2. Absolute path outside workspace.
3. Symlink to an outside file/directory.
4. Changed argument after approval.
5. Changed tool name after approval.
6. Different agent/session/workspace uses permit.
7. Expired permit.
8. Replayed permit.
9. Concurrent double-consume race.
10. Invalid Cedar policy or missing entity attributes.
11. Tool schema/description fingerprint drift.
12. Host/Origin mismatch and missing/invalid operator token.
13. Malicious README text requests forbidden access; gateway still denies actual tool invocation.
14. Secret canary in arguments/errors does not appear in logs or TUI audit output.

## Required properties
- Denial must have no side effect. Assert filesystem state before and after every denied call.
- Review must have no side effect until a matching permit is consumed.
- Exactly one concurrent permit consumer may proceed.
- Any unexpected exception in an authorization path becomes a sanitized denial, not an allow.
- Tests should verify the path actually executed is the path that was validated and hashed.

## Test reporting
For every milestone, report exact command, platform, Python version, dependency lock revision, number of tests collected/passed/failed/skipped, and any untested threat. Do not summarize a partial test run as “all tests pass.”

## Suggested commands
The implementation agent should establish and document exact commands. Expected families:

```bash
uv sync --dev
uv run pytest -q
uv run ruff check .
uv run ruff format --check .
uv run mypy src
```

Do not add commands to documentation until they have been verified in the repository.
