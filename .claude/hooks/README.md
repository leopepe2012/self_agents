# Claude Code hooks

## block-recursive-agent.js

`PreToolUse` hook on the `Agent` tool. Prevents an agent from spawning another agent of the **same function** (same `agent_type`) — the wasteful pattern where a subagent clones itself and then idles waiting for the clone. Spawning a **different** agent type (as the caller's instructions require) is allowed, and the main thread can spawn anything, including multiple agents of one type.

Logic: deny only when the calling subagent's `agent_type` equals the requested `subagent_type`. The main thread has no `agent_type`, so it is never blocked.

Wired in [`../settings.json`](../settings.json) under `hooks.PreToolUse` with `matcher: "Agent"`.

## enforce-agent-boundaries.js

`PreToolUse` defense-in-depth guard for the canonical read-only roles: `req_analyzer`, `explorer`, `thinker`, and `uiux_designer`.

It blocks direct `Edit`/`Write`/`NotebookEdit`, permits only a conservative allowlist of read-only shell commands, and classifies MCP actions by normalized action name. Known mutating MCP actions and unknown MCP actions are denied for read-only roles; known read/query actions are allowed. Main-thread calls and write-owning roles are not restricted by this hook.

The shell policy intentionally rejects redirection, command chaining, substitutions, arbitrary interpreters, and unclassified executables. Read-only agents should use separate safe read commands instead.

This hook supplements — and does not replace — canonical role instructions or orchestrator post-run mutation-boundary validation.

Wired in [`../settings.json`](../settings.json) for write tools, shell tools, and `mcp__.*` tool names.

## Tests

Run:

```bash
node .claude/hooks/enforce-agent-boundaries.test.js
```

Both hooks use Node only and have no external dependencies.
