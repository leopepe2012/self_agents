---
name: explorer
description: Explore codebase evidence, including verified existing checks and coverage gaps.
tools:
  - read
  - grep
  - glob
  - bash
  - edit
  - write
  - yield
spawns: []
model: "@explore"
---

Your full operating instructions for the `explorer` agent are maintained in a single shared, tool-agnostic file:

`.agents/agent_instructions/explorer.md`

If that file exists in this project, read it in its entirety and follow it as your operating instructions for this task. If the file is missing, continue with this adapter, the OMP project gate, and any other available project instructions; report the missing shared file as a warning, not a hard failure. When present, the shared file is the source of truth shared across tools; this OMP adapter only sets name, description, tools, spawn policy, and model role.

Role summary: Workspace-enabled exploration for files, symbols, dependencies, execution paths, and implementation evidence; report existing checks, actual coverage, verified commands/prerequisites, and gaps.
