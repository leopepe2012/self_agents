---
name: explorer
description: Workspace-enabled codebase exploration to locate files, symbols, dependencies, execution paths, and implementation evidence before planning or coding.
model: claude-sonnet-5
effort: medium
permissionMode: dontAsk
disallowedTools: NotebookEdit
# tools: omitted — inherits the full session tool pool (built-ins + MCP / connector tools).
#   Edit/Write and shell/MCP access are intentionally available for workspace-write analysis/
#   exploration support; the shared canonical role contract still reserves production/test
#   implementation ownership for implementer/tester.
# Agent is allowed: this agent may spawn OTHER agent types per its instructions. Spawning the
#   SAME type (self-recursion, where the parent just idles and waits) is blocked by the PreToolUse
#   hook .claude/hooks/block-recursive-agent.js (wired in .claude/settings.json).
# permissionMode dontAsk maps Codex approval_policy=never. Claude has no per-agent workspace
#   sandbox; the shared role contract and orchestrator mutation-boundary validation constrain
#   how this workspace-write capability may be used.
---

Your full operating instructions for the `explorer` agent are maintained in a single shared, tool-agnostic file:

`.agents/agent_instructions/explorer.md`

Before taking any other action, read that file in its entirety and follow it as your operating instructions for this task. It is the source of truth shared across tools; this config only sets your name, description, model, effort, permission mode, and tool access.

Role summary: Workspace-enabled codebase exploration to locate files, symbols, dependencies, execution paths, and implementation evidence before planning or coding.
