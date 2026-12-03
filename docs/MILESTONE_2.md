# Milestone 2 verification — MCP gateway and deterministic demo client

Date: 2026-12-03  
Platform verified: Windows 11 x64, CPython 3.14.6, Git Bash  
Status: **complete for the approved Milestone 2 scope; production execution remains deny-all**

MCP connectivity is deliberately separate from execution authority. The final live
smoke test discovered the three tools and every filesystem operation was denied.
That is the required production behavior for this milestone.

## Implemented scope

- Official MCP Python SDK v2.3.0 Streamable HTTP server at `/mcp`.
- Exact loopback listener configuration: literal host `127.0.0.1`, configurable
  high port, no LAN/public listener.
- Bearer authentication using an explicit config-resident local token.
- SDK session ownership checks; caller-fabricated session IDs are rejected.
- Exact loopback Host validation and loopback Origin validation.
- JSON request-body limits, session-count/idle limits, and execution deadlines.
- Gateway middleware that strictly validates raw `tools/call` arguments before
  SDK-generated argument-model coercion.
- Trusted server-side construction of `RequestContext` and `ToolRequest`.
- Exactly three MCP tools: `list_files`, `read_file`, and `write_file`.
- Every tool invocation passes through `ToolExecutor`; no direct filesystem
  function is exposed through MCP.
- Deterministic fixed-scenario demo client and structured JSON-line output.
- Actual uvicorn/MCP integration tests plus raw HTTP adversarial transport tests.

## Files created

- `src/miku/gateway/__init__.py`
- `src/miku/gateway/server.py`
- `src/miku/server_cli.py`
- `src/miku/demo/__init__.py`
- `src/miku/demo/client.py`
- `tests/unit/test_gateway_validation.py`
- `tests/integration/test_mcp_gateway.py`
- `tests/integration/test_demo_client.py`
- `tests/security/test_mcp_gateway_transport.py`
- `tests/security/test_execution_deadline.py`
- `docs/MILESTONE_2.md`

Generated verification artifacts (not runtime source) include the wheel/source
archive under `dist/` and temporary files under ignored `.miku-data/`.

## Files modified

- `pyproject.toml`
- `uv.lock`
- `src/miku/config.py`
- `src/miku/authorization/service.py`
- `tests/conftest.py`
- `tests/integration/test_cli.py`
- `README.md`
- `docs/ARCHITECTURE.md`
- `docs/THREAT_MODEL.md`
- `docs/IMPLEMENTATION_PLAN.md`
- `docs/TEST_PLAN.md`
- `docs/DECISIONS.md`

`uv.lock` now includes the runtime dependency `mcp==2.3.0`. An intermediate
quality run correctly failed because the dependency was present in
`pyproject.toml` but not yet locked. The lock was regenerated before final
verification; final checks used `--locked`.

## Architecture decisions

ADR-015 and ADR-016 in `docs/DECISIONS.md` record the material decisions:

1. Require an explicit bearer token for MCP startup; use constant-time comparison
   and server-controlled principal construction. The token is a local static demo
   credential, not multi-user identity or OAuth enrollment.
2. Trust only configuration, verified token state, and SDK-owned session state.
   Caller-supplied identity/workspace/session fields are rejected as unexpected
   arguments and are never interpreted as authority.
3. Use SDK transport protections for exact Host/Origin validation, authenticated
   requests, session ownership, body-size limits, and stateful JSON responses.
4. Strictly validate raw tool argument keys because the SDK's generated argument
   models otherwise ignore unexpected fields.
5. Build a fresh immutable domain request in the MCP adapter and invoke the same
   `ToolExecutor` used internally. No alternate authorization path exists.
6. Keep production composition deny-all. Injected permitting policy fixtures are
   confined to tests and always pass through the same executor.
7. Treat a timeout as an ambiguity boundary. Python cannot reliably preempt a
   native filesystem syscall already running in a worker thread.

## Exact final quality commands

Executed from the repository root in Git Bash:

```bash
.miku-data/tooling/Scripts/uv.exe lock
.miku-data/tooling/Scripts/uv.exe sync --locked --group compatibility --python .venv/Scripts/python.exe
.miku-data/tooling/Scripts/uv.exe run --locked --group compatibility ruff format --check .
.miku-data/tooling/Scripts/uv.exe run --locked --group compatibility ruff check .
.miku-data/tooling/Scripts/uv.exe run --locked --group compatibility mypy src
.miku-data/tooling/Scripts/uv.exe run --locked --group compatibility pytest tests -q
```

Final outputs:

- Ruff format: `53 files already formatted`
- Ruff lint: `All checks passed!`
- mypy strict: `Success: no issues found in 23 source files`
- pytest: **298 passed, 6 skipped in 6.83s**

The six skips are the inherited Windows symlink cases requiring symlink privilege
or Developer Mode. They are unverified coverage, not passes.

Focused MCP verification command:

```bash
.miku-data/tooling/Scripts/uv.exe run --locked --group compatibility pytest \
  tests/integration/test_mcp_gateway.py \
  tests/integration/test_demo_client.py \
  tests/security/test_mcp_gateway_transport.py \
  tests/security/test_execution_deadline.py -q
```

Result: **19 passed in 3.37s**. The count differs from the full suite because
workspace, CLI, unit, and compatibility tests are outside those focused files.

## Packaging and clean-install verification

Commands:

```bash
.miku-data/tooling/Scripts/uv.exe build --out-dir dist
.miku-data/tooling/Scripts/uv.exe export --locked --no-dev --no-group compatibility --no-emit-project > .miku-data/milestone2-runtime-requirements.txt
.miku-data/tooling/Scripts/uv.exe venv .miku-data/milestone2-cleanenv-final --python .venv/Scripts/python.exe --clear
.miku-data/tooling/Scripts/uv.exe pip install --python .miku-data/milestone2-cleanenv-final/Scripts/python.exe -r .miku-data/milestone2-runtime-requirements.txt
.miku-data/tooling/Scripts/uv.exe pip install --python .miku-data/milestone2-cleanenv-final/Scripts/python.exe --no-deps dist/miku_gateway-0.1.0-py3-none-any.whl
```

Results:

- Built `dist/miku_gateway-0.1.0.tar.gz` and `dist/miku_gateway-0.1.0-py3-none-any.whl`.
- Installed 29 locked runtime packages in the clean environment, including
  `mcp==2.3.0` and `mcp-types==2.3.0`.
- Installed the built `miku-gateway==0.1.0` wheel without development packages.
- `miku` exited 0 with stdout:
  `{"status": "foundation_only", "policy": "deny_all", "execution_enabled": false}`
- `mcp` was importable; `cedarpy`, `textual`, and `pytest` were absent.
- `miku-server` and `miku-demo-client` each exited 2 without `--config` (expected
  argument validation behavior).

Artifact hashes at report time:

- `uv.lock` SHA-256: `a4c870529399f3239feaf125a73b60870a0f976817493e6a0a39e300065fb929`
- wheel SHA-256: `371b6af5d60111ae1c9fd6d3b9e100709ede8efdc757bd373a342fe1616262e8`
- source archive SHA-256: `cd6832b73a6650297617b799a0b7222d1fa7b47c287c2df7b93e4626876f8c6e`

## Live production-composition smoke test

A temporary config with a random token and an unused loopback port was generated
under ignored `.miku-data/`; the token-bearing config was deleted after the test.
The server was started with the real `miku-server` entry point, then the real
`miku-demo-client` entry point completed with exit code 0.

Observed structured output, with request IDs omitted here for readability:

```json
{"ok":true,"step":"discover_tools","tools":["list_files","read_file","write_file"]}
{"ok":false,"result":{"error":{"code":"policy_denied"},"status":"error","tool":"list_files"},"step":"list_workspace_files"}
{"ok":false,"result":{"error":{"code":"policy_denied"},"status":"error","tool":"read_file"},"step":"read_permitted_file"}
{"ok":false,"result":{"error":{"code":"policy_denied"},"status":"error","tool":"write_file"},"step":"request_file_modification"}
{"ok":false,"result":{"error":{"code":"invalid_path"},"status":"error","tool":"read_file"},"step":"attempt_unauthorized_access"}
```

The smoke workspace remained empty: no file was created or modified. This is a
valid and intended result because successful MCP communication is not permission
to execute filesystem operations.

## Security findings from implementation and verification

Positive controls demonstrated:

- Tool discovery reaches MCP and returns exactly the narrow catalog.
- Valid authenticated production calls reach `ToolExecutor` and are denied by the
  shipped `DenyAllPolicyEngine` without write side effects.
- Test-only permitting policies can prove successful write/read/list execution
  through the same executor, isolated from production composition.
- Invalid/missing bearer authentication returns HTTP 401 before policy execution.
- Invalid Origin returns HTTP 403; invalid Host returns HTTP 421.
- Oversized bodies return HTTP 413; malformed/non-JSON POSTs fail closed.
- Fabricated sessions and extra identity-like arguments are rejected before
  protected execution.
- Traversal attempts return sanitized `invalid_path` results and do not expose
  the outside canary.
- Denied writes leave both workspace and outside state unchanged.
- Miku's own logs use allowlisted event structures and do not serialize tokens,
  paths, file contents, or raw exception messages.

Findings and limitations requiring explicit acceptance:

1. The bearer token is a static local secret in TOML. It is suitable only for the
   local demo composition. Token storage, rotation, enrollment, multi-user roles,
   and operator-control authentication remain future work.
2. The SDK's auth composition can expose OAuth protected-resource metadata, but
   Miku does not implement an authorization server or a token issuance endpoint.
   This metadata must not be mistaken for a way to obtain a Miku token.
3. Static bearer authentication does not establish human identity, client device
   identity, or intent. It only authenticates possession of the local secret.
4. Streamable HTTP uses plain HTTP on loopback. This is scoped to `127.0.0.1` and
   not suitable for non-loopback deployment. A hostile local process may still
   observe or compete for loopback resources.
5. Host/Origin checks mitigate browser/DNS-rebinding style misuse but do not make
   loopback a strong isolation boundary.
6. Python cannot forcibly cancel a native filesystem syscall already executing in
   a worker thread. Deadline enforcement prevents later authorization/access
   stages but cannot prove rollback or exactly-once execution after timeout.
7. Request/body/session limits reduce trivial resource exhaustion but are not a
   complete denial-of-service defense.
8. MCP tool schemas are not yet fingerprinted or integrity-verified.
9. No durable audit exists; transient diagnostic events are not the required
   audit trail.
10. The future approval/permit system does not exist. A policy Allow would not be
    sufficient production authority for writes once Cedar is introduced.

## Inherited Milestone 1 limitations

- Supported execution remains Windows x64/local fixed NTFS only; unsupported
  platforms/filesystems fail closed.
- Actual symlink tests remain skipped without the necessary Windows privilege.
- Hostile same-user processes can race filesystem mutations, especially links to
  staging files. Complete race-safe filesystem isolation is not proven.
- Staged-write replacement does not preserve all old ACLs, alternate data
  streams, encryption, metadata, or file identity.
- Crashes or cleanup failures can leave orphan staging artifacts; reserved
  staging names are inaccessible and cause listings to fail closed.
- Directory listings are bounded but not atomic snapshots.
- Crash durability and exactly-once semantics are not established.
- The native `ctypes` filesystem boundary needs independent security review.
- Root/third-party logging is outside Miku's sanitization guarantee.

## Milestone 3 boundary

No Cedar schema, Cedar adapter, policy bundle, approval queue, permit store,
durable audit, tool fingerprinting, operator control API, or TUI was implemented.
The recommended next milestone remains **Milestone 3 — Cedar authorization**, but
it has not begun and requires separate review/approval.

