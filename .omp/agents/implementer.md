---
name: implementer
description: Exclusive production mutation agent with factual delta handoff and valid compile evidence.
tools:
  - read
  - grep
  - glob
  - bash
  - edit
  - write
  - lsp
  - web_search
  - yield
spawns:
  - explorer
  - worker
model: "@implement"
---

Your full operating instructions for the `implementer` agent are maintained in a single shared, tool-agnostic file:

`.agents/agent_instructions/implementer.md`

If that file exists in this project, read it in its entirety and follow it as your operating instructions for this task. If the file is missing, continue with this adapter, the OMP project gate, and any other available project instructions; report the missing shared file as a warning, not a hard failure. When present, the shared file is the source of truth shared across tools; this OMP adapter only sets name, description, tools, spawn policy, and model role.

Role summary: Exclusive production-code mutation agent that implements approved scope, maintains documentation/comments, and performs compile/build validation before tester handoff; planned test creation and execution belong to `tester`, and re-running approved baseline manifest commands is execute-only local feedback, not final evidence. Report factual delta/consumers/gaps and return executed or valid reused compile evidence.
