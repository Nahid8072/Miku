# Milestone 0 — engineering foundation verification

Date: 2026-12-03.

## Outcome and scope

The engineering foundation is implemented and the built wheel installs into a
fresh, isolated environment. The status command reports `foundation_only`,
`deny_all`, and `execution_enabled: false`.

Implemented:

- Python package/build configuration and a dependency lock.
- Formatting, linting, strict source type checking, and pytest.
- Explicit, validated TOML configuration with sanitized startup failures.
- JSON diagnostics with an allowlisted schema and sanitization before handler dispatch.
- Strict, nested, frozen tool-request, resource, context, and decision models.
- A `PolicyEngine` protocol and an unconditional deny implementation.
- Synthetic unit/integration tests and optional upstream dependency probes.

Not implemented: filesystem confinement or tools, a protected execution boundary,
Cedar application integration, MCP serving/client flows, a TUI, operator
authentication, permits, tool fingerprints, or durable SQLite audit.

## Environment and dependency evidence

- Windows 11 AMD64; local NTFS project volume.
- CPython 3.14.6 at `C:\Python314\python.exe`, conventional GIL build.
- Python 3.13.5 is also installed but was not tested for this milestone.
- Package manager: uv 0.13.12 in `.miku-data/tooling`.
- Build backend: Hatchling 1.33.0.
- Runtime: Pydantic 2.14.4, pydantic-core 2.50.5, annotated-types 0.8.0,
  typing-extensions 4.16.0, typing-inspection 0.4.5.
- Development: pytest 9.2.0, Ruff 0.17.6, mypy 2.4.1.
- Optional probes: official MCP SDK 2.3.0, Textual 8.2.8, cedarpy 4.12.2.
- cedarpy installed from its Windows CPython 3.14 wheel; no Rust compilation was needed.
  The upstream release lockfile identifies Cedar engine 4.12.0.

`uv.lock` SHA-256:

```text
6356388c293b5d9977151bb4b23fffa3c263aea573044ca586134f436149116c
```

The lock resolves 51 packages across supported platform/version conditions; 50
were installed in the Windows development environment. The clean runtime has six
packages including Miku. The runtime has no MCP, Textual, cedarpy, or pytest dependency.

## Commands and results

Commands were run in Git Bash at the repository root unless a different working
directory is stated. Tool invocations used these process-local environment values:

```text
UV_CACHE_DIR=H:\Edu Materials\10Th trimester\FYDP -1\Miku\.miku-data\uv-cache
UV_PYTHON_DOWNLOADS=never
PYTHONIOENCODING=utf-8
```

### Bootstrap and resolve

```bash
python --version
python -m pip --version
python -m venv .miku-data/tooling
.miku-data/tooling/Scripts/python.exe -m pip install --disable-pip-version-check uv==0.13.12
.miku-data/tooling/Scripts/uv.exe sync --group compatibility --python "C:/Python314/python.exe" --index-url https://pypi.org/simple
```

All completed successfully. Current PyPI metadata was checked before selecting
uv, Hatchling, Pydantic, pytest, Ruff, and mypy versions. The installed project is
editable in `.venv` for development.

### Quality checks

```bash
.miku-data/tooling/Scripts/uv.exe run --locked --group compatibility ruff format --check .
.miku-data/tooling/Scripts/uv.exe run --locked --group compatibility ruff check .
.miku-data/tooling/Scripts/uv.exe run --locked --group compatibility mypy src
.miku-data/tooling/Scripts/uv.exe run --locked --group compatibility pytest tests -q
.miku-data/tooling/Scripts/uv.exe pip check --python .venv/Scripts/python.exe
.miku-data/tooling/Scripts/uv.exe run --locked --group compatibility miku
```

Results:

- Formatting: passed, no changes required.
- Lint: all checks passed.
- Strict typing: no issues in 10 source files.
- pytest: **77 collected, 77 passed, 0 failed, 0 skipped**.
- Test breakdown: 64 unit, 3 CLI integration, 10 dependency compatibility probes.
- Installed-package consistency: all 50 development-environment packages compatible.
- Status command: exit 0; JSON status on stdout and a sanitized startup event on stderr.

The compatibility tests demonstrated native Cedar Allow, implicit Deny, explicit
Forbid, schema validation, invalid policy/schema handling, missing-context errors,
and Allow accompanied by errors. That last case is a required future adapter
fail-closed rule. These tests are dependency probes, not a Miku Cedar adapter.
MCP testing is limited to imports/signatures, and Textual testing is headless.

### Clean runtime installation

```bash
.miku-data/tooling/Scripts/uv.exe export --locked --no-dev --no-emit-project --format requirements-txt --output-file .miku-data/runtime-requirements.txt > /dev/null
.miku-data/tooling/Scripts/uv.exe venv --python "C:/Python314/python.exe" .miku-data/clean-install
.miku-data/tooling/Scripts/uv.exe pip sync --python .miku-data/clean-install/Scripts/python.exe --require-hashes .miku-data/runtime-requirements.txt
.miku-data/tooling/Scripts/uv.exe build --wheel --no-sources
.miku-data/tooling/Scripts/uv.exe pip install --python .miku-data/clean-install/Scripts/python.exe --no-deps dist/miku_gateway-0.1.0-py3-none-any.whl
.miku-data/tooling/Scripts/uv.exe pip check --python .miku-data/clean-install/Scripts/python.exe
```

All completed successfully. Runtime dependency artifacts were checked against
exported lockfile hashes. Miku was installed from the built wheel, without an
editable source reference.

From `.miku-data/clean-install`:

```bash
Scripts/python.exe -I -m miku
Scripts/miku.exe
```

Both exited 0 with the expected inactive-foundation JSON. A further isolated
Python probe constructed a typed read request and confirmed the installed
engine denied it. It also verified:

- `miku.__file__` belongs to the clean environment.
- The wheel contains `miku/py.typed`.
- `mcp`, `textual`, `cedarpy`, and `pytest` cannot be imported in the clean runtime.

The wheel archive was inspected: 15 entries, all under `miku/` or its distribution
metadata directory. No tooling, cache, environment, or runtime-state files were present.
uv warns that the local cache sits inside the source tree; explicit build allowlists
address this, and archive inspection checks the result.

The source distribution was also built:

```bash
.miku-data/tooling/Scripts/uv.exe build --sdist --no-sources
```

Build and archive inspection passed: 36 entries, all allowlisted project files or
package metadata, including the lockfile and this report. No local environments,
cache, runtime state, `.env`, or bytecode directories were included. The final
formatting check reported 30 files already formatted; lint, typing, and all 77
tests passed again.

### Issues found and resolved during verification

- Before an explicit Ruff exclusion existed, the first check descended into the
  local tooling/cache directory because this directory is not a Git repository.
  That check was stopped. `.miku-data` is now explicitly excluded. The initial
  commands were check-only and did not reformat dependencies.
- The initial source formatting check identified four files; their formatting was
  corrected. Subsequent formatting checks passed.
- The first full pytest run had **75 passed, 1 failed**. A focused rerun of
  `tests/unit/test_logging.py::test_formatter_does_not_stringify_untrusted_objects`
  reproduced the failure (**0 passed, 1 failed**).
- pytest 9.2 attaches capture handlers to non-propagating loggers. Formatting
  alone did not prevent those handlers from accessing raw records. Miku now
  sanitizes at the logger before dispatch, with a handler filter as well.
  A new regression test covers an additional handler placed before Miku's handler.
  The final suite is **77 passed**.

## Exact project files

Created:

```text
.python-version
pyproject.toml
uv.lock
src/miku/__init__.py
src/miku/__main__.py
src/miku/app.py
src/miku/config.py
src/miku/logging.py
src/miku/py.typed
src/miku/domain/__init__.py
src/miku/domain/models.py
src/miku/policy/__init__.py
src/miku/policy/interface.py
src/miku/policy/deny.py
tests/conftest.py
tests/unit/test_config.py
tests/unit/test_logging.py
tests/unit/test_models.py
tests/unit/test_policy.py
tests/integration/test_cli.py
tests/compatibility/test_dependencies.py
docs/MILESTONE_0.md
```

Updated:

```text
README.md
docs/ARCHITECTURE.md
docs/DECISIONS.md
docs/IMPLEMENTATION_PLAN.md
docs/TEST_PLAN.md
```

Generated local artifacts are covered by the existing `.gitignore`: `.venv/`,
`.miku-data/` (tooling, cache, clean environment, exported runtime requirements),
`dist/`, and quality-tool/Python caches. The source handoff folder is untouched.
No Git initialization, commits, or remote operations were performed.

## Decisions and limitations

ADRs 007–011 record dependency isolation, immutable contracts, unconditional
denial, explicit configuration, allowlisted logging, and the execution prerequisites
that must precede enabling protected operations.

- Python 3.11+ is declared, but this milestone was tested only on Windows CPython 3.14.6.
  POSIX, other interpreters, and free-threaded Python are unverified.
- Domain path fields do not enforce confinement. They intentionally remain candidate
  data until a filesystem boundary validates them.
- Frozen models prevent ordinary mutation; trusted code must not bypass validation
  with unchecked construction/copy APIs.
- A configured workspace/state separation check is not protection against later
  filesystem changes, Windows link/alias escapes, or races.
- Miku diagnostic sanitization does not configure third-party/root logging and is
  not a durable audit trail. Integrations must review their own logging paths.
- No network transport, manual terminal rendering, approval/permit concurrency,
  filesystem isolation, or complete demo has been tested or claimed.
- The demo runbook describes future behavior. This foundation is not production
  security infrastructure.

## Next milestone

Milestone 1: implement the restricted workspace and its single execution boundary,
with traversal, Windows alias, symlink/junction, hard-link, malformed-input, and
failure-path tests. Define concurrency and opened-file identity guarantees.
Keep the shipped composition deny-by-default, with no runtime bypass, until
authorization and the other mandatory execution controls exist.

Work stops at Milestone 0; no Milestone 1 code has been added.
