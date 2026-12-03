# Initial Codex Task — Build Miku

You are the lead implementation engineer for **Miku**, a local-first, policy-enforcing MCP tool gateway. The repository contains the product brief, architecture, threat model, policy model, permit design, milestones, tests, and demo plan. Treat those documents as the requirements contract.

## Before coding
1. Read `AGENTS.md` and every source-of-truth document it lists.
2. Inspect the repository tree and available Python/Rust tooling. The expected development host may be Windows.
3. Verify the current official MCP Python SDK v2 API and compatibility of the proposed Cedar Python binding (`cedarpy`). Do not assume outdated examples or blindly install a dependency.
4. Produce a concise implementation plan for **Milestone 0 and Milestone 1 only**. Identify dependency and platform risks.
5. Do not start Milestones 2+ until the first milestone is reviewed and working.

## Product boundaries
- Build a protected MCP server, not a universal MCP proxy.
- Do not build an autonomous LLM agent. The demo client is deterministic.
- Do not add arbitrary shell, process, network, database, or host-filesystem tools.
- Miku's only initial tools are `list_files`, `read_file`, and `write_file` within a disposable workspace.
- The TUI is a separate operator process. Do not share MCP stdio with TUI input/output.
- Start with local Streamable HTTP bound to `127.0.0.1`, plus an authenticated local operator/control interface. Validate host/origin, use no permissive CORS, and do not bind to `0.0.0.0`.
- Python owns orchestration and enforcement. Cedar owns authorization policy evaluation. Keep Cedar integration behind a small `PolicyEngine` protocol.

## Security requirements
Implement the security invariants in `AGENTS.md`, `docs/THREAT_MODEL.md`, and `docs/EXECUTION_PERMITS.md`. In particular:
- fail closed;
- evaluate policy before every protected side effect;
- hard-deny workspace escapes;
- bind approvals to exact canonical tool arguments and identity context;
- use random, short-lived, one-time permits;
- store only a hash of the permit secret;
- consume permits atomically and reject replay;
- keep audit records free of secret values and file contents;
- pin tool schemas/definitions and block unexpected changes.

## First implementation request
Implement only the smallest runnable skeleton needed for Milestone 0/1:
- project/package structure;
- configuration and logging foundation;
- typed domain models for tool requests and decisions;
- a `PolicyEngine` interface and a tested deny-by-default placeholder (do not pretend Cedar integration is complete);
- a restricted workspace abstraction with tests for traversal and symlink rejection;
- the three filesystem tool functions behind one execution boundary;
- pytest setup and a basic test suite;
- a README update with verified setup/run commands.

If the Cedar binding cannot be reliably installed or used on the target environment, stop before integrating it. Document the blocker and propose options. Do not replace Cedar with hand-written Python authorization rules.

## Required output
After implementation, provide:
1. concise summary of what was built;
2. exact file list;
3. exact commands executed and test results;
4. platform/dependency notes;
5. security limitations;
6. recommendation for the next milestone.

Do not claim Miku is production-secure. This is an educational local prototype until independently reviewed and hardened.
