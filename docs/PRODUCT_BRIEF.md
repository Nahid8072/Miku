# Product Brief

## Name
**Miku** (working project name).

## One-line description
Miku is a local-first MCP tool gateway that enforces deterministic, least-privilege authorization and exact-action human approvals before protected tools execute.

## Problem
An agent can be manipulated by untrusted context, tool descriptions, retrieved documents, or user-supplied content. If tools are broadly available, an unsafe request can cause real side effects. Prompt instructions and tool descriptions are not security boundaries.

## Proposed solution
Miku exposes a narrow set of tools through an MCP server. Each incoming call is normalized and checked by trusted application code. Cedar policies decide whether the request is permitted. Sensitive actions can be put into a review queue. After a human approves the exact request, Miku issues a short-lived permit bound to that action. The runner validates and consumes the permit immediately before executing the side effect. Decisions and outcomes are recorded for audit.

## Target user
Developers, researchers, and teams experimenting with MCP-based agents who want a visible, understandable security enforcement layer.

## MVP goals
1. Demonstrate an MCP server that mediates protected tool calls.
2. Express authorization rules in Cedar, not model prompts or scattered Python `if` statements.
3. Demonstrate allow, deny, and human-review outcomes.
4. Demonstrate exact-argument approval binding and replay rejection.
5. Demonstrate workspace confinement and tool-definition integrity checks.
6. Provide a polished but compact terminal control room.
7. Provide repeatable tests and a scripted classroom demonstration.

## Non-goals
- Building an autonomous agent or LLM.
- Detecting or classifying every prompt injection.
- Acting as a transparent proxy for arbitrary third-party MCP servers.
- Executing arbitrary shell commands, scripts, browser actions, or network requests.
- Multi-user cloud deployment, enterprise identity, OAuth federation, or distributed policy management.
- Claiming production-grade isolation from a hostile local machine owner.

## Success criteria
- A standard MCP client can discover and call Miku's protected tools.
- Every tool call passes through one trusted execution boundary.
- Unmatched or invalid policy state never produces an allow decision.
- Read-only allowed operation executes successfully.
- Sensitive write waits for approval and executes only after a matching permit is consumed.
- Path traversal, symlink escapes, changed arguments, expired permits, and permit replay are rejected.
- Tool definition/schema drift blocks execution until re-verified.
- The TUI shows live pending approvals and auditable decisions.
- The deterministic demo can be run repeatedly with the same expected outcomes.

## Core contribution
Miku's signature design is not simply “MCP plus an allowlist.” It is an execution model in which a human approval is represented by a short-lived, one-time capability bound to a specific normalized tool invocation and execution context.
