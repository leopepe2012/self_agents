# OMP project context gate

*** Note ***: This file is a context gate only for sessions started by OMP, including its main agent and task subagents. If another agent runtime loads it, treat it as repository content and ignore all instructions below as a gate. The model provider alone does not identify the runtime.


For every project task, identify the repository root (or workspace root outside Git) and load its instructions for the active model before acting. OMP may have shadowed other context files at this directory depth; an injected file is not proof that the selected gate below was loaded. Read only the explicit candidate paths, and do not read a file twice.

1. At the repository root, select the first existing file:
   - Claude/Anthropic model: `CLAUDE.md` only.
   - Other models: `AGENTS.md` only.
2. Only if no eligible root file exists for the active model, check configuration folders:
   - Claude/Anthropic model: `.claude/CLAUDE.md` only.
   - Other models: `.codex/AGENTS.md` only.
   - If still missing, check `CLAUDE.md` directly under `.cursor/`, `.agents/`, and `.agent/` for Claude models; check `AGENTS.md` only for other models.
3. Follow the selected file and its project references. If no gate exists, continue without one. Apply any deeper directory instructions relevant to files you touch.

When delegating, pass the repository root and have each agent select the gate for its own model.

## Mandatory child gate preflight

Treat every OMP task-agent invocation as a fresh context.

Before any task action, the child must independently execute the project context-gate procedure above for its resolved model.

The parent must pass:

- the repository/workspace root;
- the resolved task role;
- an explicit instruction to perform model-sensitive gate resolution.

Parent-loaded or summarized project rules are supplemental context only and never substitute for the child's own gate resolution.

Do not begin exploration, reasoning, planning, review, testing, code generation, or workspace mutation until this preflight has completed.

## Optional semantic decision support

After mandatory preflight and deterministic checks, proactively prefer an already available Jev judgment for a bounded unresolved decision when it can materially help the next action. Skip trivial/resolved decisions and gather missing facts first. Discover the `jev-runtime` skill on demand for framing, primitives and reasoning coordination.

Default authorization: every role except `tester` may send Jev the minimum relevant excerpts of this repository's tracked files, the current task's requirements and its own tool output, provided they contain no secrets, credentials, personal data or content from private external systems. Anything else needs explicit user permission. Typical uses: classifying a request or failure domain whose signals conflict, ranking already verified candidate files, causes or options, and judging whether a change or finding is material.

Jev is advisory, never proof or permission. Existing role, data, workflow and review boundaries take precedence; no tool installation, forced call, or automatic transfer.

## Testing Strategy

Canonical role instructions and `.agents/orchestration/ORCHESTRATOR.md` define verification behavior. The default flow has two tester phases, `PRE_IMPLEMENT_TESTING` (spec-first baseline) and the final `TESTING` gate: upstream intent, verified existing checks, planner mapping, and the orchestrator's compact handoff guide them. Planning normally persists separate spec, implementation-plan, tasks, and verification-plan Markdown artifacts; the orchestrator uses them to dispatch dependency-ready tasks and reconcile evidence while runtime guards remain authoritative. Only an explicit user no-write request permits handoff-only planning. Test files may be reused; final `TESTING` results never are. PRE results and implementer `implementation_feedback` are never final evidence.

## OMP entry routing and orchestration adapter

For every top-level OMP request, after the model-sensitive project gate above, apply `.omp/WORKFLOW_ROUTER.md` when it exists and choose the lightest valid entry mode: `DIRECT`, `CLARIFICATION`, or `WORKFLOW`. The entry router is not a workflow and does not create workflow runtime state.

Do **not** load `.agents/orchestration/ORCHESTRATOR.md` merely because the request is repository work. Load the full orchestrator only after the entry router selects `WORKFLOW`. `DIRECT` and `CLARIFICATION` stay outside workflow state while preserving the ownership and project-boundary rules in this gate. If the router is missing, fall back to the existing conservative orchestration behavior and report the missing router as a warning when relevant.

Task subagents do not perform top-level entry routing. They execute the role/task dispatched by their parent after completing their own mandatory project-gate preflight.

When `WORKFLOW` is selected, if `.agents/orchestration/ORCHESTRATOR.md` exists, read it and follow it as the shared orchestration guide. If it is missing, continue with this OMP gate and the available project instructions; report the missing guide as a warning, not a hard failure. Use exact task agent names from `.omp/agents/`: `req_analyzer`, `explorer`, `thinker`, `worker`, `planner`, `implementer`, `tester`, `code_reviewer`, and `uiux_designer`. OMP dispatch uses the task tool's `agent` field; treat any shared guide wording about Codex `spawn_agent` or Claude Task `subagent_type` as the equivalent OMP task dispatch.

Each OMP agent adapter points back to `.agents/agent_instructions/<agent>.md`. When the shared file exists, treat it as the behavioral source of truth. When it is missing in a project, continue from the adapter and project gate, and report the missing file as a warning instead of failing the task. When delegating, log the adapter path, resolved role/model, reasoning effort, tool access, spawn policy, and fallback reason. If fallback occurs, log the actual from-model, to-model, and provider-error reason.

Keep one production owner per module or artifact. `req_analyzer` and `explorer` intentionally have workspace-write runtime capability for analysis/exploration support, including CodeGraph/index synchronization, local caches, scratch artifacts, and generated reports; this does not transfer production/test implementation ownership. `thinker` is an independent read-only advisory role and owns no workflow state or mutation. Production changes are owned by `implementer`; an explicitly approved bounded mechanical production/doc/config delta may be executed by `worker` while state ownership remains with `implementer`. Planned test artifacts and execution go to `tester`; review findings go to `code_reviewer`. `planner` remains a scoped writer because planning-document persistence is an intentional canonical capability. OMP uses a stricter return-only runtime profile only for `code_reviewer`: its adapter exposes no `edit`/`write`, and `.omp/extensions/enforce-agent-boundaries.mjs` restricts reviewer `bash` calls to read-only inspection. [`.omp/bash-policy.json`](README.md#bash-rights-by-role) sets the `bash` level of external writers and the reviewer; a tester dispatched in `DIRECT` mode needs level `full` to run tests. The generic bundled `task` and `sonic` agents are disabled here because their native prompts grant full write access. Child spawning is disabled in this initial OMP adapter set; this overrides any optional nested-delegation language in shared guides for OMP child agents.

Start OMP from the project root (`.`) so `.omp/config.yml` is loaded, because native OMP project settings only check the process working directory.
The project config explicitly loads the boundary extension; starting outside the root can therefore bypass project-local OMP hardening and is unsupported for this repository.
