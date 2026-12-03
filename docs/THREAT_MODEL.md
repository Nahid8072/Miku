# Threat Model and Security Boundaries

## Security objective
Prevent an MCP caller from causing a protected tool side effect unless the request is authorized by Miku's deterministic policy and, where required, approved for that exact operation.

## Assets to protect
- Files inside the dedicated demo workspace.
- Files and secrets outside the workspace (must remain inaccessible).
- Policy files, Cedar schema, tool catalog, and tool fingerprints.
- Approval records and one-time permits.
- Operator authentication token.
- Audit integrity and decision history.

## Trust boundaries
1. **Untrusted MCP caller:** tool names, arguments, metadata, and claimed identity are untrusted until validated.
2. **Untrusted tool-returned content:** file contents and tool outputs are data, not instructions. They may contain prompt injection.
3. **Trusted Miku control plane:** policy evaluation, approval state, permit issuance/consumption, and execution enforcement.
4. **Operator:** human approval is trusted only through authenticated control-plane actions; approval is scoped to the exact request shown.
5. **Host operating system:** the MVP assumes the local machine and its owner are not actively compromised. The demo workspace is not a hardened OS sandbox.

## Threats and controls

| Threat | MVP control | Required test |
|---|---|---|
| Path traversal (`../`, absolute paths) | Reject ambiguous components; open only single names relative to held directory handles | Request `../../outside.txt`; no outside file read/write |
| Symlink/junction/reparse escape | Suppress leaf reparse processing at every component and reject reparse attributes on the opened handle | Symlink/junction a workspace entry outside; call must fail |
| Windows path aliases and ADS | Reject drive/UNC/device syntax, stream colons, DOS devices, short names, and trailing-dot/space aliases; require stored case | Alternate spellings cannot access another object |
| Hard links | Reject multiply linked files; recheck after authorization; replace a directory entry using a private staged file rather than overwriting the old inode | Static and policy-time links denied; a late outside alias to the old file retains its original bytes |
| Path substitution during execution | Retain ancestor handles without delete sharing; operate/rename relative to handles | Parent/file rename attempts and intervening-target races cannot redirect I/O outside |
| Resource exhaustion | Bound path depth/length, UTF-8 byte sizes, and listing entry count | Oversized files/payloads and oversized listings fail closed |
| Argument mutation after approval | Permit binds canonical arguments hash | Approve one path, change path/content; fail |
| Permit replay | Random opaque secret, stored hash, atomic single-use consume | Reuse consumed permit; fail |
| Concurrent permit race | Atomic transaction / compare-and-set state transition | Two concurrent consumes; exactly one can claim permit |
| Expired approval | Enforce expiry at consume time using UTC clock | Expired permit cannot execute |
| Cross-session use | Permit binds client/agent and session identifiers | Use permit from another session; fail |
| Policy tampering or invalid policy | Validate at load; fail closed; record policy revision | Invalid Cedar policy blocks calls |
| Tool definition drift | Fingerprint tool name, description, input schema, output schema and relevant metadata; block mismatch | Change tool schema; invocation blocked |
| Malicious instructions in a file | Do not treat file content as authority; policy controls actual tools | Poison README with instruction; outside access denied |
| Audit leakage | Redact secrets and avoid storing file contents | Test log output for secret canaries |
| Unauthenticated MCP access | Require an explicit local bearer token before MCP dispatch; loopback alone is not authentication | Missing/wrong bearer token receives HTTP 401 before tool invocation |
| Malformed bearer input (non-ASCII, whitespace, oversized) | RFC 6750 `b64token` grammar for configured and presented tokens; byte comparison | Non-ASCII header bytes receive HTTP 401, never 500; invalid configured tokens refuse startup |
| Over-broad directory listing | `list_files` resource carries its validated directory; root (`"."`) and subdirectories are distinct | Root-only policy denies a subdirectory listing before the runner; ambiguous paths never reach policy |
| Client-supplied resource identity | Resources derived only from pinned workspace and validated components; no resource argument exists | Extra `resource` fields rejected; resource workspace comes from the pinned workspace |
| SDK upgrade silently changing session identity | Exact SDK pin; private accessor fails closed; canary compares policy session with server-issued `Mcp-Session-Id` | Canary and pin tests fail on any SDK change |
| Premature production enablement after Cedar | ADR-019: deny-by-default; Cedar Allow insufficient without audit and integrity (reads) plus permits (writes); no runtime switch | Production composition denies root and subdirectory listings through MCP |
| DNS rebinding/local browser abuse | Exact loopback Host authority validation; invalid Origin rejected; JSON content type required | Invalid Origin receives HTTP 403; invalid Host receives HTTP 421 |
| Caller identity/session forgery | Ignore client info and identity-like tool fields; derive agent from verified token and session from SDK-owned connection state | Extra identity arguments rejected; fabricated session IDs rejected before executor dispatch |
| Argument smuggling through permissive SDK models | Strict raw `tools/call` shape validation before SDK argument coercion | Extra, missing, wrong-type, task/input-response/request-state fields fail before dispatch |
| MCP request resource exhaustion | Bounded request body, at most 16 sessions, idle timeout, execution deadline | Oversized POST receives HTTP 413; expired executor deadline produces `execution_timeout` before policy/filesystem work |
| Local control API abuse | Loopback-only, random operator token, Host/Origin checks, no wildcard CORS | Missing/wrong token and bad Origin rejected |

## Explicit assumptions
- A local attacker with control of the operating system, process memory, administrator/root privileges, or the Miku source code can bypass a local educational prototype. This is outside MVP protection.
- The demo uses a controlled workspace with synthetic files and no real credentials.
- The approval interface is trusted to display the normalized request accurately; tests must verify that the preview corresponds to the exact value that is hashed and executed.
- A TUI approval is not proof that the action is safe; it is an explicit human authorization for a narrowly described action.
- A workspace is a dedicated, synthetic, Miku-managed directory with controlled
  parent permissions. Untrusted callers cannot run arbitrary code or independently
  mutate that directory. Model inputs are untrusted; the host/control-plane code
  and test-fixture composition are trusted.

## Milestone 1 evidence and remaining limits

The application remains deny-by-default with no external execution transport.
Successful tool tests inject a policy fixture through `ToolExecutor`; no test
mode or allow-all switch is present in application configuration.

The native backend was exercised on Windows 11 x64/NTFS. Junctions and hard links
were created using filesystem APIs, without shell execution. Six actual symlink
cases are skipped on this account because it lacks symlink privilege/Developer
Mode; generic reparse rejection and real junction tests do not replace those
missing symlink execution results.

This milestone avoids pathname validation followed by a separate pathname open.
It does **not** establish complete race-safe isolation from hostile local
processes. An adversarial test demonstrated that Windows hard-link creation can
succeed despite an exclusive file handle. Staged replacement protects outside
aliases to the old target; it cannot atomically prohibit a hostile process from
creating a new outside alias to a staging file. Hard-link checks are observations,
not an OS guarantee that link counts remain fixed. Independent OS isolation or
appropriate filesystem permissions are required against such an attacker.

Additional limitations:

- Only the supported Windows/local NTFS backend executes; POSIX, remote drives,
  other filesystems, case-sensitive directories, and unknown safety states deny.
- Directory listings are bounded but are not atomic snapshots of concurrent changes.
- Target replacement is by the authorized parent/name, not compare-and-swap on
  the original target identity. Replacing a late destination link does not follow it.
- A replacement inherits parent permissions/metadata; old explicit ACLs, ADS,
  encryption, and other metadata are not preserved. Real sensitive directories
  are unsuitable for this educational workspace.
- A crash or failed cleanup may leave private staging content inside the workspace.
  Reserved staging names cannot be accessed by the three tools; operators must
  remove stale artifacts through a trusted recovery procedure.
- A committed write may precede a failed/lost response. Full crash durability,
  exactly-once execution, hostile memory mappings, and filter-driver behavior
  have not been proven.
- Cedar, approval permits, authenticated transport, tool integrity, and durable
  audit remain prerequisites for externally accessible successful execution.

## Milestone 2 evidence and remaining limits

Real MCP integration tests ran against a uvicorn-hosted Streamable HTTP service
on loopback. The official SDK client discovered exactly the three tools. With
the shipped deny-all composition, valid list/write calls returned structured
`policy_denied` failures and a denied write created no file. With an explicitly
injected test policy, write, read, and list calls succeeded through the same
`ToolExecutor`; policy observations confirmed server-controlled gateway, agent,
workspace, and one SDK-generated session identity. The deterministic demo client
was also run against both compositions.

Adversarial transport tests verified HTTP 401 for missing/wrong bearer tokens,
HTTP 403 for an invalid Origin, HTTP 421 for invalid Host values (including a
missing port and `localhost`), HTTP 413 for an oversized body, rejection of a
fabricated session before executor dispatch, closed handling of malformed JSON,
and rejection of non-JSON POST content. Unit tests covered strict raw argument
shape and rejection of client-supplied identity-like fields. Deadline tests
showed expiry before policy or filesystem work and invalid timeout values failing
closed.

These controls do not make MCP protocol success an authorization decision. The
production gateway still denies all protected filesystem operations. Milestone 2
does not implement Cedar, approvals, one-time permits, tool fingerprints, durable
audit, an operator control plane, or a TUI. Successful writes therefore remain
test-only even though the transport can carry them when a fixture is injected.

Additional Milestone 2 limitations:

- The bearer token is a static local demo credential in explicit configuration.
  Length/non-repetition checks are not proof of entropy or secure storage. Protect
  the configuration as a secret, use a unique random value, and do not commit it.
  OS-protected storage/rotation and distinct operator credentials remain future work.
- The verifier creates one configured local principal. It is not multi-user identity,
  OAuth enrollment, or proof of which human operates the client machine.
- An absent Origin is accepted for non-browser MCP clients; browser-issued cross-origin
  requests should carry an Origin and are rejected when it is not exact loopback.
- Request body limits constrain HTTP input but do not create a complete denial-of-service
  boundary. Uvicorn/SDK connection, TLS-free local traffic, dependency behavior, and
  kernel/network resource use need hardening review before any exposure beyond the
  trusted local demo.
- The execution deadline cannot preempt a native filesystem syscall already inside
  a worker thread. An outer timeout can return `execution_timeout` while that
  authorized syscall later completes; response timeout does not prove rollback or
  exactly-once behavior.
- MCP SDK protected-resource metadata may be present as part of its bearer-auth
  composition, but no OAuth authorization server is implemented or advertised as
  a way to obtain tokens. The narrow tool route remains the only execution surface.
- Milestone 1 filesystem limits remain fully applicable, including unrun real symlink
  cases, hostile same-user filesystem races, replacement metadata semantics,
  crash/staging recovery, and lack of OS sandbox isolation.

## Milestone 2.1 evidence and remaining limits

Milestone 2.1 ran on Linux (CPython 3.14.6 and 3.11.18) only. The new portable
tests use the real uvicorn/MCP SDK transport and the real `ToolExecutor` with a
workspace test double. They verified: listings pass `DirectoryResource` with
`"."` for the root and the validated relative path otherwise, identical at both
evaluations; a root-only policy denies subdirectory listings without entering the
runner; ambiguous paths fail before policy; client-supplied resource fields are
rejected; non-ASCII bearer header bytes receive 401 (the previous code returned
500); and the policy's session ID equals the server-issued `Mcp-Session-Id`.

Not verified in this milestone:

- **Windows backend behavior.** No Windows run was made. The new Windows-only
  test (`test_listing_policy_distinguishes_root_from_subdirectory`) and the
  updated listing assertion have not executed. All Windows filesystem properties
  rest on the Milestone 1–2 runs.
- **Six real symlink tests have never executed anywhere.** They are
  `test_directory_links_never_access_the_outside_target[directory_symlink-*]`
  for `list_files`, `read_file`, `write_file`, and `test_file_symlink_is_rejected`
  for the same three tools (`tests/security/test_workspace.py`). They skip on
  `WinError 1314` without symlink privilege. Symlink escape protection is
  therefore inferred from code review and junction tests, not demonstrated.
- **Windows CI is required** before Cedar enables any successful call: a Windows
  x64/NTFS job with symlink privilege (Developer Mode or an elevated runner) that
  runs the full suite, fails if any of the six symlink tests skip, and records the
  counts. The repository has no CI today.
- `mypy src` without `--platform win32` still reports 17 unreachable-code errors
  on Linux; strict typing is clean only when checked as Windows.

## Non-goals and claims to avoid
- Do not claim Miku prevents prompt injection. It enforces boundaries on tool execution even if a model is manipulated.
- Do not claim the process is a secure container or OS sandbox.
- Do not claim Cedar alone implements authentication, human review, or permit lifecycle.
- Do not claim that a tool is safe merely because its name or description is allowlisted.
- Do not use content scanning/regex as the primary security control.

## Fail-closed rules
No side effect if any of these occurs: policy engine unavailable; policy parse/validation error; missing principal/action/resource; invalid arguments; unknown tool; tool fingerprint mismatch; permit unavailable/expired/mismatched/consumed; database error; workspace validation error; or execution context ambiguity.
