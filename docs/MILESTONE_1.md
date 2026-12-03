# Milestone 1 — restricted workspace and tool execution

Date: 2026-12-03. Scope ends at Milestone 1.

## Outcome

Implemented exactly three internal operations: `list_files`, `read_file`, and
`write_file`. Every application call passes through `ToolExecutor`, which keeps
the existing `PolicyEngine` abstraction and defaults to `DenyAllPolicyEngine`.
Successful tests use an explicitly injected policy fixture through that same
boundary. There is no runtime allow-all setting.

The application remains inaccessible to external tool callers. No MCP server,
TUI, Cedar adapter, shell execution tool, approval permits, tool fingerprints,
or durable audit implementation was added. The CLI's Milestone 0 status JSON is
unchanged.

## Architecture decisions

ADRs 012–014 in `DECISIONS.md` record the final implementation:

- A Windows 64-bit/local fixed NTFS backend using standard-library ctypes.
  Unsupported platforms/filesystems fail closed; there is no weaker path fallback.
- Root and descendant traversal using single-component opens relative to held
  directory handles, with reparse processing disabled and handle inspection.
- Rejection of reparse points, multiply linked files, case-sensitive directories,
  unsupported filenames, ambiguous paths, and unknown native failures.
- Frozen request revalidation, workspace identity binding, derived resources,
  initial policy evaluation, and a fresh evaluation/revision check before data I/O.
- Handle-based enumeration and reads; random private staging files committed
  through a handle-relative native rename for writes.
- Bounded ASCII path syntax, exact stored case, a default 1 MiB UTF-8 byte limit,
  and at most 1000 entries per listing. Parent directories must already exist.
- Preservation of configured path components so root junctions cannot be
  silently resolved away before the workspace opener sees them.

The Windows backend pins ancestor directories without delete sharing. It opens
data file handles exclusively, but this does not freeze hard-link counts.
Explicit context-manager lifetime and a per-workspace lock own those handles.

## Security evidence

The suite covers:

- Valid create, replace, read, and nonrecursive sorted listing.
- Exact UTF-8 bytes, including CRLF, combining characters, and embedded NUL content.
- Traversal, absolute paths, drive-relative paths, UNC/device prefixes, ADS, DOS
  devices, short-name aliases, case aliases, malformed names, and reserved staging names.
- Real Windows junctions, workspace-root/ancestor junctions, and hard links.
- Default denial, policy exceptions, malformed decisions, revocation, revision
  changes, workspace mismatch, and unchecked-model-copy revalidation.
- File byte limits, listing limits, invalid UTF-8, incomplete reads, locked files,
  and wrong-type/missing targets.
- Parent/file rename attempts, intervening destinations, junction substitution,
  and hard links introduced after initial metadata checks.
- Late outside hard links to the old target retaining their original bytes after
  staged replacement, including a destination swapped immediately before commit.
- Partial staging-write failures and failed commits preserving the old target.
  Cleanup uses a staging handle, not an untrusted pathname.
- Orphan staging files being inaccessible to tools and causing listings to fail closed.
- Instructions in file content providing no authority to access outside files.

**These tests are targeted interleavings, not proof of complete race-safe isolation.**
All fixtures contain synthetic data. A neutral temporary CWD protects repository
files even if a native relative-path implementation regresses.

## Commands and results

Verification host: Windows 11 x64, CPython 3.14.6, uv 0.13.12. Native filesystem
tests ran on local NTFS using both the system temporary drive and the project's
`H:` drive (including the workspace path containing spaces).

Tool processes used:

```text
UV_CACHE_DIR=H:\Edu Materials\10Th trimester\FYDP -1\Miku\.miku-data\uv-cache
UV_PYTHON_DOWNLOADS=never
PYTHONIOENCODING=utf-8
```

Commands were run from the repository root in Git Bash:

```bash
.miku-data/tooling/Scripts/uv.exe run --locked --group compatibility ruff format .
.miku-data/tooling/Scripts/uv.exe run --locked --group compatibility ruff format --check .
.miku-data/tooling/Scripts/uv.exe run --locked --group compatibility ruff check .
.miku-data/tooling/Scripts/uv.exe run --locked --group compatibility mypy src
.miku-data/tooling/Scripts/uv.exe run --locked --group compatibility pytest tests -q -rs
.miku-data/tooling/Scripts/uv.exe run --locked --group compatibility pytest tests -q -rs --basetemp=.miku-data/milestone1-verification
.miku-data/tooling/Scripts/uv.exe run --locked --group compatibility miku
.miku-data/tooling/Scripts/uv.exe pip check --python .venv/Scripts/python.exe
```

Results:

- **264 tests collected: 258 passed, 0 failed, 6 skipped.**
- All 77 Milestone 0 tests remain in the full suite and pass.
- The 187 new cases contribute 181 passes and 6 skips.
- The six skips are actual Windows symlink tests: three file-symlink operations
  and three directory-symlink operations. This account lacks symlink privilege/
  Developer Mode (`WinError 1314`). They are untested coverage, not passes.
- Real junction/hard-link tests do not skip and passed.
- Formatting and lint passed; strict mypy reported no issues in 18 source files.
- All 50 packages in the development environment remain dependency-consistent.
- CLI exits 0 with `foundation_only`, `deny_all`, and `execution_enabled: false`.

Targeted development commands also executed:

```bash
.miku-data/tooling/Scripts/uv.exe run --locked --group compatibility pytest tests/integration/test_workspace.py::test_valid_operations_use_the_same_authorization_boundary -q
.miku-data/tooling/Scripts/uv.exe run --locked --group compatibility pytest tests/unit/test_workspace_paths.py tests/integration/test_workspace.py tests/security/test_workspace.py -q
```

Early runs exposed fixture setup/validation issues (4 failed, 159 passed, 6 skipped
in the initial focused suite), then an important race regression (1 failed,
250 passed, 6 skipped in an expanded full run). That regression demonstrated
hard-link creation despite exclusive sharing and led to staged replacement.
The first focused Win32 relative-rename probe failed closed with one setup error;
the implemented native `NtSetInformationFile` path passed the focused probe.
The final suite above includes regressions for these findings.

### Dependency and installation checks

No runtime dependency was added and `uv.lock` is unchanged. Its SHA-256 remains:

```text
6356388c293b5d9977151bb4b23fffa3c263aea573044ca586134f436149116c
```

A wheel was built and installed into a new clean environment:

```bash
.miku-data/tooling/Scripts/uv.exe build --wheel --no-sources
.miku-data/tooling/Scripts/uv.exe venv --python "C:/Python314/python.exe" .miku-data/milestone1-clean
.miku-data/tooling/Scripts/uv.exe pip sync --python .miku-data/milestone1-clean/Scripts/python.exe --require-hashes .miku-data/runtime-requirements.txt
.miku-data/tooling/Scripts/uv.exe pip install --python .miku-data/milestone1-clean/Scripts/python.exe --no-deps dist/miku_gateway-0.1.0-py3-none-any.whl
.miku-data/tooling/Scripts/uv.exe pip check --python .miku-data/milestone1-clean/Scripts/python.exe
```

The runtime requirements export is the unchanged, hash-checked Milestone 0 export
from the same lockfile. All six clean-runtime packages are compatible.

From `.miku-data/milestone1-clean`:

```bash
Scripts/python.exe -I -m miku
Scripts/miku.exe
```

Both commands passed. An isolated inline Python probe imported the installed
native backend, opened a disposable empty workspace, and confirmed the default
executor denied a typed listing request without adding workspace files. It also
verified the package was loaded from the clean environment and MCP, Textual,
cedarpy, and pytest were absent.

The wheel has 23 package/metadata entries, including the new workspace and
authorization modules. It contains no local environments, caches, test fixtures,
or runtime data. uv's warning about the cache being beneath the source tree is
addressed by the existing explicit build allowlists and archive inspection.

The final package was also built from its source distribution and reinstalled:

```bash
.miku-data/tooling/Scripts/uv.exe build --no-sources
.miku-data/tooling/Scripts/uv.exe pip install --python .miku-data/milestone1-clean/Scripts/python.exe --no-deps --reinstall dist/miku_gateway-0.1.0-py3-none-any.whl
```

The source archive has 48 entries and excludes runtime/cache/environment files.
All Python modules in the 23-entry wheel match the final source byte-for-byte.
The refreshed clean runtime still passes package consistency and the isolated
status-command probe. The final formatting gate reports 42 files already
formatted; typing and the 258-pass/6-skip suite remain successful.

### Platform inspection

Read-only environment probes also ran `wsl.exe --list --quiet` and Python version/
module checks through `wsl.exe --distribution Ubuntu-24.04 --exec python3`.
WSL has Python 3.12.3 but no uv, pip, or ensurepip. No WSL environment was installed
and no POSIX execution suite was run. POSIX filesystem operations intentionally
deny regardless; no cross-platform confinement claim is made.

## Exact files

Created:

```text
src/miku/authorization/__init__.py
src/miku/authorization/service.py
src/miku/workspace/__init__.py
src/miku/workspace/errors.py
src/miku/workspace/paths.py
src/miku/workspace/models.py
src/miku/workspace/_windows.py
src/miku/workspace/sandbox.py
tests/unit/test_workspace_paths.py
tests/integration/test_workspace.py
tests/security/test_workspace.py
docs/MILESTONE_1.md
```

Modified:

```text
pyproject.toml
src/miku/config.py
tests/conftest.py
README.md
docs/ARCHITECTURE.md
docs/THREAT_MODEL.md
docs/IMPLEMENTATION_PLAN.md
docs/TEST_PLAN.md
docs/DECISIONS.md
```

Generated environments, test directories, and build artifacts remain under
existing ignored locations. The original handoff folder and accepted
`docs/MILESTONE_0.md` were not changed. No Git initialization or remote action
was performed.

## Guarantees within the stated scope

For the supported backend and a trusted, exclusively managed synthetic workspace:

- Tool callers cannot choose a host root, supply approval flags, bypass the
  policy engine, or use an unsupported tool.
- Invalid path forms fail before native data operations.
- Static reparse/hard-link entries and ambiguous types/names fail closed.
- Filesystem data access uses inspected handles rather than a separately reopened
  user pathname; writes commit a private file to a held parent/name.
- Denials and failed pre-commit writes do not modify the requested target or
  outside canary contents. New-target races do not overwrite an intervening file.
- Unknown failures return fixed error codes without exposing raw native messages,
  contents, or credentials.

## Remaining concerns and explicit limitations

1. **Hostile local races are not fully isolated.** Windows sharing does not freeze
   link counts. A same-user attacker inspecting the directory could race a hard
   link against a staging file. Independent OS isolation/permissions are required
   for that threat. Memory mappings, malicious filters, ACL changes, and hostile
   volume configuration have not been proven safe.
2. **Symlink privilege gap:** six real symlink cases still require execution in
   suitable Windows CI or an appropriately configured development environment.
3. **Platform scope:** native ABI/NTFS behavior is tested only on Windows 11 x64
   with Python 3.14.6. Other Windows versions/architectures are unverified;
   unsupported platforms/filesystems deny.
4. **Replacement semantics:** the new file inherits parent permissions/metadata.
   Old explicit ACLs, ADS, encryption, metadata, and file identity are not preserved.
   The commit is not compare-and-swap on the original target identity.
5. **Crash/recovery:** pre-commit crashes or cleanup failures can leave private
   staging content. Reserved names are rejected by tools and block listings.
   A crash after commit may precede the response. Directory crash durability and
   exactly-once execution are not established.
6. **Native boundary review:** the ctypes/native implementation needs independent
   review before stronger security claims. Directory listings are bounded but not
   atomic snapshots; native I/O has no application-level cancellation deadline.
7. **Future enforcement:** real Cedar authorization, exact write approvals/permits,
   tool integrity, durable audit, and authenticated transport remain unimplemented.
   The permissive path is exercised only by trusted tests; default application
   execution stays disabled.

Milestone 2 must not begin without the user's review. No Milestone 2 work was started.
