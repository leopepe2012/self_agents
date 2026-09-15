# OMP subagent setup

This project uses OMP-native adapters in `.omp/agents/*.md`. Each adapter keeps OMP metadata small and tells the spawned agent to read the matching shared contract in `.agents/agent_instructions/*.md` when that file exists.

The shared instruction file is optional for projects that do not carry `.agents/agent_instructions/*.md`. A missing shared file should be reported as a warning, not thrown as a hard task failure.

The orchestration guide `.agents/orchestration/ORCHESTRATOR.md` is also optional. When it is unavailable, OMP continues with `.omp/AGENTS.md` and the project gate, and reports a warning rather than failing the task.

Start OMP from the project root (`.`) so `.omp/config.yml` is loaded. Native OMP project settings only check the current working directory's `.omp/`; they do not walk up to an ancestor `.omp/`.

Model role changes made from OMP should stay project-local through `modelRoleStorage: project`.

## Roles and fallback

| Role | Agent | Primary | Fallback |
| --- | --- | --- | --- |
| default | main orchestrator | `anthropic/claude-opus-5:medium` | `anthropic/claude-sonnet-5:high` |
| advisor | OMP built-in advisor | `openai-codex/gpt-5.6-sol:medium` | `anthropic/claude-opus-5:medium` |
| analyze | `req_analyzer` | `anthropic/claude-opus-5:medium` | `openai-codex/gpt-5.6-sol:medium` |
| explore | `explorer` | `openai-codex/gpt-5.6-terra:high` | `openai-codex/gpt-5.6-luna:max` |
| plan | `planner` | `anthropic/claude-opus-5:high` | `openai-codex/gpt-5.6-sol:high` |
| implement | `implementer` | `anthropic/claude-sonnet-5:high` | `openai-codex/gpt-5.6-terra:high`, then `openai-codex/gpt-5.6-luna:max` |
| test | `tester` | `openai-codex/gpt-5.6-terra:high` | `openai-codex/gpt-5.6-luna:max` |
| review | `code_reviewer` | `openai-codex/gpt-5.6-sol:medium` | `anthropic/claude-opus-5:medium` |
| design | `uiux_designer` | `anthropic/claude-sonnet-5:high` | `openai-codex/gpt-5.6-sol:high` |

The adapters use one role alias each, such as `@implement`. OMP 18.1.22 resolves the alias through `modelRoles` and applies the role-specific `retry.fallbackChains` entry when retry fallback is needed.

`advisor` is a built-in model role, configured separately from task agent overrides. Its model applies when the OMP advisor is enabled.

`task.agentAdvisor` enables a separate advisor for `planner`, `implementer`, `code_reviewer`, and the bundled `reviewer`. These advised subagents use the `advisor` model role; other project agents remain unadvised.

## Dispatch

Use exact OMP agent names in the task tool: `req_analyzer`, `explorer`, `planner`, `implementer`, `tester`, `code_reviewer`, and `uiux_designer`.

Bundled OMP agents are routed away from global defaults in this repository: `task` uses `@implement`, `sonic` and `scout` use `@explore`, and bundled reviewers use `@review`.

The generic bundled `task` and `sonic` agents are disabled because their native prompts grant full write access. Use the seven project agents instead, with one active owner for each production area and handoff to `tester` for planned test execution.

Child agent spawning is closed in this initial setup. Reopen it per agent only when a workflow needs nested delegation.

## Verification checklist

- `omp config get modelRoles --json`
- `omp config get retry.fallbackChains --json`
- `omp config get modelRoleStorage --json`
- `omp config get task.agentModelOverrides --json`
- `omp models`
- Start a fresh `omp` session from the project root (`.`); verify the task tool lists the seven project agents and the resolved model badge shows the expected role model on spawn.
