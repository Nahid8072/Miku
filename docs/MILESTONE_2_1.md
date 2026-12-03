# Milestone 2.1 verification — Pre-Cedar readiness

Date: 2026-12-03
Base commit: `73b87be` (audited)
Platform verified: Linux x86_64 only, CPython 3.14.6 (and 3.11.18 for the test suite)
Status: **complete for the approved scope on Linux; Windows not re-run; production remains deny-all**

Cedar is not implemented. No production authorization bypass was added. Milestone 3 has not begun.

## Scope

1. `list_files` authorization carries its validated directory (ADR-017).
2. Production authorization composition recorded (ADR-019).
3. Audit follow-ups: non-ASCII bearer tokens, SDK private session accessor canary,
   direct dependency declarations (ADR-018).
4. Verification, plus documentation of the six unrun symlink tests and the
   Windows CI requirement.

## Files created

- `docs/MILESTONE_2_1.md`
- `tests/unit/test_resource_model.py`
- `tests/unit/test_dependency_declarations.py`
- `tests/security/test_list_files_authorization.py`
- `tests/security/test_portable_gateway.py`

## Files modified

- `src/miku/domain/models.py`: `DirectoryResource` replaces `WorkspaceResource`; both resource models enforce the canonical path grammar.
- `src/miku/authorization/service.py`: derives `DirectoryResource`/`FileResource` from validated components; derivation failure is `invalid_path`.
- `src/miku/config.py`: RFC 6750 `b64token` syntax and a 512-character cap for the bearer token.
- `src/miku/gateway/server.py`: verifier rejects non-grammar input as unauthenticated and compares ASCII bytes.
- `pyproject.toml`, `uv.lock`: direct declarations for `anyio`, `httpx2`, `starlette`, `uvicorn` at locked versions.
- `tests/conftest.py`: `gateway_case` skips off Windows; portable harness (`StubWorkspace`, `RecordingPolicy`, `portable_gateway`).
- `tests/unit/test_gateway_validation.py`, `tests/unit/test_policy.py`, `tests/integration/test_workspace.py`.
- `README.md`, `docs/ARCHITECTURE.md`, `docs/THREAT_MODEL.md`, `docs/POLICY_MODEL.md`, `docs/TEST_PLAN.md`, `docs/IMPLEMENTATION_PLAN.md`, `docs/DECISIONS.md`.

## Commands and results

Environment: `uv sync --locked --group compatibility` (uv 0.13.12 for locking, as in ADR-007).

| Command | Result |
|---|---|
| `uv run --locked ruff format --check .` | 58 files already formatted (Python and Markdown) |
| `uv run --locked ruff check .` | All checks passed |
| `uv run --locked mypy --platform win32 src` (strict) | No issues in 23 source files |
| `uv run --locked mypy src` (strict, Linux platform) | 17 errors, unchanged from the audit baseline (Windows-only code is unreachable on Linux) |
| `uv run --locked --group compatibility pytest -q tests` on 3.14.6 | **236 passed, 144 skipped, 0 failed** (380 collected) |
| Same on 3.11.18 | 236 passed, 144 skipped, 0 failed |
| `pytest -q tests/compatibility` | 10 passed |
| Baseline at `73b87be`, same command | 161 passed, 129 skipped, 14 failed (304 collected) |

The 144 skips are all Windows-backend tests: 129 `workspace_case` tests (including
the six symlink tests), 14 real-backend gateway tests that previously failed with
`unsupported_platform` and now skip explicitly, and 1 new Windows listing test.

Regression checks: with the old verifier, the non-ASCII test fails with HTTP 500;
with the old root-only listing resource, 4 listing-authorization tests fail; with
the old dependency list, both declaration tests fail.

### Clean installation

- `uv build` produced the wheel and sdist; the sdist contains the new tests.
- A fresh Python 3.14.6 venv installed the locked runtime requirements with
  `--require-hashes`, then the wheel with `--no-deps`. `pip check` passed; installed
  `mcp 2.3.0`, `anyio 4.16.0`, `httpx2 2.17.0`, `starlette 1.10.0`,
  `uvicorn 0.55.0`, `pydantic 2.14.4`.
- `miku` printed `{"status": "foundation_only", "policy": "deny_all", "execution_enabled": false}` and exited 0 without creating data directories.
- `miku-server` with a non-ASCII configured token exited 2 with only `configuration_rejected`.
- Lockfile: only the project's dependency metadata changed (8 added lines); no package version changed.

## Security implications

- Policies can now restrict listings per directory. A root-only policy no longer
  lets a caller enumerate subdirectories. Listing and reading remain separate
  authorizations.
- Resources come only from the pinned workspace and validated components, and
  invalid resource paths cannot be constructed.
- A malformed bearer header can no longer trigger HTTP 500 and a server traceback.
  Configurations with tokens outside RFC 6750 syntax now refuse to start.
- A silent change to SDK session handling is caught by the pin and canary tests;
  the accessor already failed closed.
- ADR-019 makes explicit that Cedar Allow alone never enables execution.

## Remaining limitations

- **Windows unverified for this milestone.** No Windows run; the updated and new
  Windows-only tests have not executed. Windows filesystem properties rest on
  the earlier runs.
- **Six symlink tests have never executed** (directory symlink × 3 tools, file
  symlink × 3 tools). Symlink escape protection is not a demonstrated property.
- **No CI.** Windows CI with symlink privilege is required before any milestone
  enables successful protected calls (see `TEST_PLAN.md`).
- The 14 real-backend gateway tests are still Windows-only; portable tests cover
  transport and identity with a test double, not filesystem behavior.
- Strict mypy is clean only with `--platform win32`.
- Other audit findings are not addressed here: abandoned worker threads holding
  the workspace lock, session-cap lockout, misleading protected-resource
  metadata, pre-open `mkdir` of the configured root, no permission check on the
  token file, no durable audit, no tool fingerprints.
- The session ID still depends on a private SDK attribute.

## Next

Milestone 3 (Cedar adapter) after review, under ADR-019. Not started.
