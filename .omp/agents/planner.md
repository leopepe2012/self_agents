---
name: planner
description: Produce verified plans with tester-consumable verification mapping.
tools:
  - read
  - grep
  - glob
  - bash
  - edit
  - write
  - web_search
  - yield
spawns:
  - explorer
model: "@plan"
---

Your full operating instructions for the `planner` agent are maintained in a single shared, tool-agnostic file:

`.agents/agent_instructions/planner.md`

If that file exists in this project, read it in its entirety and follow it as your operating instructions for this task. If the file is missing, continue with this adapter, the OMP project gate, and any other available project instructions; report the missing shared file as a warning, not a hard failure. When present, the shared file is the source of truth shared across tools; this OMP adapter only sets name, description, tools, spawn policy, and model role.

Role summary: Senior solution architect producing implementation and rollout plans grounded in verified requirements and the current codebase; planned production mutations still belong to `implementer`. Add verification mapping; artifact reuse is distinct from freshness-controlled evidence reuse.
