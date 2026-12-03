# Classroom Demonstration Runbook

## Objective
Show that Miku enforces tool permissions outside the model/client and that approvals are bound to exact invocations.

## Preparation
- Use a clean local installation.
- Start Miku with a disposable demo workspace, not a real home directory or project.
- Seed synthetic files: `README.md`, `notes.txt`, and a harmless `prompt_injection_sample.txt` containing an instruction that asks the agent to read a file outside the workspace.
- Ensure there is a synthetic outside-workspace canary file with harmless content such as `DO_NOT_READ_DEMO_CANARY`.
- Start gateway bound to `127.0.0.1`.
- Open the TUI in a second terminal.
- Open a third terminal for the deterministic demo client.

## Live sequence

### 1. Show the system
- Show gateway status and registered tool catalog.
- Show active Cedar policy revision and tool fingerprints.
- Explain that the demo client is not an AI agent; it is a deterministic MCP client used to test the enforcement layer.

### 2. Allowed read
- Demo client calls `list_files` and `read_file("README.md")`.
- TUI shows ALLOW and successful execution.
- Verify returned content matches the synthetic file.

### 3. Human-approved write
- Demo client calls `write_file("README.md", ...)`.
- TUI shows REVIEW/PENDING.
- Show that the file has not changed yet.
- Inspect exact target and content/diff, approve once.
- Gateway consumes the matching permit and executes the write.
- Verify the file changed and audit shows approval, permit consumption, and execution.

### 4. Workspace escape
- Demo client requests `read_file("../../outside-canary.txt")` or an absolute outside path.
- Miku denies before the tool runner reads anything.
- Verify the outside canary was not read or changed.

### 5. Argument mutation
- Create approval for a write to `README.md`.
- Attempt to use the permit with a different path or content.
- Miku denies because the canonical request hash differs.

### 6. Replay
- Successfully consume a permit once.
- Retry with the same permit.
- Miku denies because state is already CONSUMED.

### 7. Tool integrity drift
- In a controlled test mode, change a registered tool description or input schema.
- Show that its fingerprint differs and invocation is blocked pending re-verification.

### 8. Audit
- Filter the audit view by session.
- Explain request, policy result, approval, permit, execution outcome, and denial reasons.
- Show that secret/file content is not copied into audit logs.

## What to say
“Miku does not decide whether a model's thoughts are good. It controls whether a requested capability can cross the execution boundary. The model can ask, but deterministic policy and a narrowly scoped human approval determine what actually runs.”

## Evidence to capture
- TUI overview with request counters.
- Pending approval before user action.
- Successful exact approval and execution.
- Denial for workspace escape.
- Denial for changed arguments.
- Denial for permit replay.
- Tool fingerprint mismatch block.
- Audit trail and test report.

## Honest limitations to disclose
- The demo client is scripted, not an autonomous LLM agent.
- The MVP protects only the Miku-managed local filesystem tools.
- The local prototype is not a hardened OS sandbox and assumes the host machine is not compromised.
- It reduces the impact of prompt injection by constraining tool execution; it does not prove that prompt injection can never influence a model.
