# Architecture Decision Log

Record material decisions here using: date, status, context, decision, alternatives, consequences.

## ADR-001 — Python application with Cedar authorization
- **Status:** Proposed
- **Context:** Need a manageable implementation language for MCP integration, TUI, and local orchestration while using a dedicated policy language.
- **Decision:** Use Python for gateway orchestration, domain models, permits, storage, workspace tools, control API, TUI, and tests. Use Cedar for authorization policy semantics behind a `PolicyEngine` adapter.
- **Integration note:** The official Cedar engine is Rust. `cedarpy` offers Python bindings but is community-maintained and not officially supported by the Cedar team. Verify packaging/platform support before committing to it.
- **Consequences:** Fast iteration and one main application language; a dependency/integration risk remains at the Cedar boundary. The adapter limits that risk.

## ADR-002 — Official MCP Python SDK v2
- **Status:** Proposed
- **Context:** Need a maintained, standard MCP client/server implementation.
- **Decision:** Use the official `mcp` Python SDK v2 and verify examples against current docs. The v2 API renamed the high-level server class to `MCPServer`; avoid old v1 examples.
- **Consequences:** Keep protocol implementation delegated to the official SDK. Pin the exact compatible release in the lockfile after initial smoke tests.

## ADR-003 — Textual TUI
- **Status:** Proposed
- **Context:** Need a compact, high-quality terminal control room rather than a large web frontend.
- **Decision:** Use Textual for the operator UI.
- **Consequences:** Cross-platform terminal UI. Keep it as a separate process from MCP transport.

## ADR-004 — Local Streamable HTTP for MVP
- **Status:** Proposed
- **Context:** MCP stdio reserves stdin/stdout, while a full-screen TUI needs terminal input/output.
- **Decision:** Run gateway over Streamable HTTP bound only to `127.0.0.1`; TUI connects through a separate authenticated operator/control interface.
- **Consequences:** Adds local service authentication and Host/Origin validation requirements. Do not bind to external interfaces.

## ADR-005 — Protected server, not universal proxy
- **Status:** Proposed
- **Context:** A universal proxy for arbitrary third-party MCP tools creates broad compatibility and security scope.
- **Decision:** Miku registers and executes its own narrow protected tools in the MVP.
- **Consequences:** Smaller, more testable scope; later versions may explore upstream server mediation.

## ADR-006 — Deterministic demo client, no LLM agent
- **Status:** Accepted for MVP
- **Context:** Building an autonomous agent is not necessary to evaluate the gateway's enforcement properties.
- **Decision:** Use a scripted MCP client to generate reproducible scenarios. Add an LLM-connected client only as an optional later integration.
- **Consequences:** Demo isolates gateway behavior and is easy to reproduce; it does not evaluate model behavior.

## ADR-007 — Milestone 0 package and dependency boundary
- **Date/status:** 2026-12-03; accepted for Milestone 0.
- **Context:** The host is Windows 11 x64 with CPython 3.14.6, Python 3.13.5, pip, Rust, and MSVC Build Tools. There was no existing implementation or environment.
- **Decision:** Use distribution `miku-gateway`, import package `miku`, a `src/` layout, a locally bootstrapped uv 0.13.12, Hatchling 1.33.0, and a committed `uv.lock`. Declare Python 3.11+ and select Python 3.14 for development. Actual verification is on 3.14.6 only.
- **Dependencies:** Pydantic 2.14.4 is the only direct runtime dependency. Development tools are pytest 9.2.0, Ruff 0.17.6, and mypy 2.4.1. Exact transitive versions and hashes are in the lockfile.
- **Alternatives:** Global pip installations risk contaminating the existing interpreter. Handwritten requirements without a resolver lock do not provide equivalent reproducibility.
- **Consequences:** The source distribution has an explicit file allowlist, and Ruff excludes `.miku-data`, even before Git initialization. Local tooling, caches, state, and credentials must never enter distributable artifacts. No Git repository or remote is created as part of this milestone.

## ADR-008 — Validate future dependencies without integrating them
- **Date/status:** 2026-12-03; accepted.
- **Decision:** Keep `mcp==2.3.0`, `textual==8.2.8`, and `cedarpy==4.12.2` in an optional `compatibility` dependency group. Only `tests/compatibility` imports them; the installed foundation does not require them.
- **Evidence:** The Windows CPython 3.14 cedarpy wheel installs and evaluates native policies. Its release Cargo.lock identifies Cedar 4.12.0. MCP v2 imports and transport signatures are verified against the installed official package. Textual completes a headless lifecycle.
- **MCP API:** Use `MCPServer` from `mcp.server`, `Context` from `mcp.server.mcpserver`, and transport configuration on `run`/`streamable_http_app`. The client uses `httpx2`, and `streamable_http_client` yields two streams. Mounted ASGI applications must manage the MCP session manager lifespan. Caller metadata and transport session IDs do not establish authenticated identity.
- **Cedar semantics:** Native probes cover Allow, implicit Deny, explicit Forbid, validation, malformed policy/schema, and missing context. Cedar can return Allow together with evaluation errors from another policy. Miku's future adapter must deny on any such diagnostics, on `NoDecision`, or on an exception.
- **Consequences:** ADR-001 remains proposed for production integration. The dependency evidence supports ADR-002/003, but no MCP server or operator UI has been implemented. No claim is made about live protocol behavior or interactive terminal rendering.
- **Sources:** https://github.com/modelcontextprotocol/python-sdk/blob/v2.3.0/docs/migration.md ; https://textual.textualize.io/getting_started/ ; https://github.com/k9securityio/cedar-py/blob/v4.12.2/Cargo.lock

## ADR-009 — Immutable contracts and unconditional default denial
- **Date/status:** 2026-12-03; accepted.
- **Decision:** Use strict, frozen Pydantic models with rejected extra fields and nested typed argument models. Retain no mutable caller dictionaries. Preserve content exactly and exclude write content from model representations.
- **Authorization:** `PolicyEngine` is a structural protocol. `DenyAllPolicyEngine` is the only application implementation and always returns `deny/policy_unavailable` without I/O. Configuration cannot select an allow engine.
- **Decision model:** Default to denial. An Allow requires an explicit SHA-256 policy revision and an unambiguous `policy_allowed` reason. Review is not a policy decision; an Allow is not an execution capability.
- **Consequences:** Models are data contracts, not security proofs. Authentication, resource derivation, path confinement, revision verification, canonicalization, and execution-time checks remain future work. Future code must not bypass validation with Pydantic's `model_construct` or unvalidated `model_copy(update=...)`.

## ADR-010 — Explicit configuration and allowlisted diagnostics
- **Date/status:** 2026-12-03; accepted.
- **Decision:** Load only an explicitly selected TOML file, or safe in-code defaults. Reject unknown fields and invalid values, enforce loopback configuration, and keep state and workspace paths disjoint. Resolve supplied relative locations against the config directory. Do not read environment configuration or create directories.
- **Logging:** Emit JSON on stderr using a closed schema of event/reason codes and UUID correlation IDs. Strip raw messages, arguments, arbitrary extras, exception details, and stack traces before dispatching Miku logger records. Do not change the root logger.
- **Alternatives:** Pattern-based secret redaction can miss unknown secret formats; arbitrary structured dictionaries still leak content. Allowlisting reduces that risk.
- **Consequences:** Diagnostics deliberately contain limited debugging detail and are not durable audit. Third-party logging requires separate review. Configuration path checks are not a filesystem sandbox.

## ADR-011 — Execution prerequisites take precedence over milestone ordering
- **Date/status:** 2026-12-03; accepted for implementation planning.
- **Context:** Earlier milestones describe successful calls, while integrity and audit were grouped under Milestone 6.
- **Decision:** Keep public execution disabled until all controls required for an operation exist. Introduce minimal integrity verification and durable audit before successful protected calls; Milestone 6 expands them. Writes remain disabled until exact approvals and permits exist.
- **Windows work:** Milestone 1 must define portable path syntax, reject Windows aliases and link escapes, and state how opened-file identity and concurrent filesystem changes are handled. Do not equate `resolve()`/containment checks with atomic confinement.
- **Consequences:** Milestone 1 may test filesystem primitives using explicit fixtures, but must not add a runtime authorization bypass. The trusted-host assumption does not make Miku an OS sandbox.

## ADR-012 — Windows handle-relative workspace backend
- **Date/status:** 2026-12-03; accepted for Milestone 1.
- **Decision:** Use standard-library ctypes with explicit native prototypes/ABI checks for Windows 64-bit/local NTFS. Open the trusted root from its drive, then use single-component `NtCreateFile` calls relative to held directory handles with `FILE_OPEN_REPARSE_POINT`. Enumerate with `NtQueryDirectoryFile`; inspect actual handles before data access.
- **Rejection:** Unsupported platforms/filesystems, reparse points, hard-linked regular files, case-sensitive directories, invalid names, unknown native errors, and resource-limit violations fail closed. There is no weaker `Path.resolve()`/open fallback.
- **Paths:** Use bounded ASCII `/`-separated relative names and exact stored case. Reject ADS, device/UNC/drive paths, DOS devices, traversal, short-name aliases, and Unicode filenames. Reserve `.miku-*` for staging. Preserve UTF-8 file contents exactly.
- **Configuration:** Preserve configured path components rather than resolving junctions away. Existing overlap checks still compare resolved locations, but the native opener receives the original path.
- **Consequences:** No new dependency is needed. POSIX operations are unavailable. The native boundary requires independent review before stronger isolation claims, and retained handles can block directory rename/deletion until the workspace closes.
- **Sources:** https://learn.microsoft.com/en-us/windows/win32/api/winternl/nf-winternl-ntcreatefile ; https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/ntifs/nf-ntifs-ntquerydirectoryfile ; https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-getfileinformationbyhandle

## ADR-013 — One internal executor with fresh policy checks
- **Date/status:** 2026-12-03; accepted for Milestone 1.
- **Decision:** `ToolExecutor` revalidates requests, binds workspace identity, derives resources, evaluates policy before entering the runner, prepares safe handles, and evaluates again immediately before data access. A changed revision, malformed result, denial, or exception blocks execution.
- **Default:** `DenyAllPolicyEngine` remains the only shipped implementation. Test-only engines are injected through the same `PolicyEngine` protocol; no configuration/CLI bypass exists. The CLI's Milestone 0 JSON status remains unchanged.
- **Consequences:** This is an internal foundation, not an externally usable gateway. Permits, audit, and integrity gates remain mandatory before enabling live successful calls.

## ADR-014 — Staged writes committed by handle
- **Date/status:** 2026-12-03; accepted for Milestone 1.
- **Context:** An adversarial Windows test demonstrated that exclusive file sharing does not prevent an outside hard link from being created to an open file. In-place overwrite could then change that outside alias.
- **Decision:** Never write the old target's data stream. Create a random 256-bit private staging name in the held parent, write/flush and inspect its handle, then commit using `NtSetInformationFile(FileRenameInformation)` relative to that parent. A previously absent target must still be absent at commit. Existing-target replacement changes the directory entry without following destination links.
- **Failure behavior:** Failed staging or commit preserves the old target; cleanup deletes the staging object by handle. A crash/cleanup failure can leave an orphan; reserved names are inaccessible through tools and cause listings to fail closed.
- **Consequences:** Replacement does not preserve old ACLs, ADS, encryption, metadata, or file identity. It is not compare-and-swap on the original target. Crash durability/exactly-once execution are not guaranteed. Hostile local actors racing links against staging files require OS isolation/permissions; this implementation does not prove complete race safety.
- **Sources:** https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/ntifs/ns-ntifs-_file_rename_information ; https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/ntifs/nf-ntifs-ntsetinformationfile


## ADR-015 — Local bearer authentication with server-owned MCP context
- **Date/status:** 2026-12-03; accepted for Milestone 2.
- **Context:** MCP v2 caller metadata is untrusted, while the generated argument models ignore unknown fields. Loopback alone is not authentication.
- **Decision:** Require an explicit local bearer token for `miku-server`; reject startup without it. Require at least 32 characters and non-repetitive content as minimal format checks, use constant-time comparison, and derive the sole demo principal from server configuration. Use the SDK connection's server-generated/ownership-checked session ID. Validate exact loopback Host and Origin through the SDK transport controls. Bind only `127.0.0.1` and use stateful Streamable HTTP JSON responses.
- **Raw validation:** Gateway middleware accepts only exact argument keys for the three tools before SDK coercion. Identity/workspace/session/task/input-response/request-state fields are rejected rather than treated as authority.
- **Consequences:** A static config-resident token is only a local demo credential; operators must generate a unique random value and protect the file. It is not multi-user identity, OAuth enrollment, or operator-control authentication. The MCP SDK may expose protected-resource metadata as part of its auth composition, but no authorization server issues tokens. Token rotation/storage and separate control-plane credentials remain future work.

## ADR-016 — Transport success remains separate from execution authority
- **Date/status:** 2026-12-03; accepted for Milestone 2.
- **Decision:** Every MCP tool body creates a fresh immutable `ToolRequest` from trusted server context and invokes the existing `ToolExecutor`. Production server composition injects no permitting policy and therefore still denies all filesystem operations. Successful MCP filesystem behavior is confined to tests that explicitly inject a fixture through the same executor.
- **Limits:** Request bodies are capped (default 1,200,000 bytes), sessions are capped at 16 with a 300-second idle timeout, and executor deadlines default to five seconds. Python cannot preempt a native filesystem syscall already running in a worker thread; an outer response timeout is an ambiguity boundary, not rollback or proof of exactly-once execution.
- **Consequences:** A correctly rejecting gateway is a valid Milestone 2 result. Cedar, approvals/permits, tool fingerprints, durable audit, operator control, and the TUI remain mandatory before live successful protected execution.
