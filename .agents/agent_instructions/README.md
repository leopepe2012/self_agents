# Shared Agent Instructions (single source of truth)

The operating instructions for each agent type live here **once**, tool-agnostically. Each per-tool config **references** the matching file and instructs the agent to read it at the start of a task — there is no build step and no generated files to keep in sync.

## Mandatory context gate

All agent types also share [`CONTEXT_GATE.md`](./CONTEXT_GATE.md). Every invocation must read it before task actions, independently resolve the repository/workspace instruction gate for its own runtime/model, and treat parent-provided rule summaries as supplemental context only. When a task consumes documents, tickets, discussions, logs, web content, uploads, tool output, or other evidence-plane sources, the gate also requires [`SOURCE_TRUST.md`](./SOURCE_TRUST.md), which separates executable control-plane instructions from evidence.

## Prompt authoring (optional)

For new or revised agent-facing instructions, see the [Prompt Writing Guide](./policies/PROMPT_WRITING_GUIDE.md). It favors clear structure and complete task context over prompt compression. Load the [ASD-STE100 skill](../skills/community/asd-ste100/SKILL.md) only when needed. Neither resource adds a context-gate step, dispatch field, runtime linting, or automatic rewriting.

**User-facing reporting (optional):** See the [Human-Facing Reporting Guide](./policies/HUMAN_REPORTING_GUIDE.md) for status-first reporting with evidence for the problem, delivered change, and verified outcome. Canonical subagent handoffs and test/review reports still follow their existing role and result contracts; this pointer adds no context-gate step or automatic rewriting.

## Files

| Shared instructions (edit this) | Referenced by (Claude) | Referenced by (Codex) | Referenced by (OMP) |
|---|---|---|---|
| `req_analyzer.md` | `.claude/agents/req_analyzer.md` | `.codex/agents/req_analyzer.toml` | `.omp/agents/req_analyzer.md` |
| `explorer.md` | `.claude/agents/explorer.md` | `.codex/agents/explorer.toml` | `.omp/agents/explorer.md` |
| `thinker.md` | `.claude/agents/thinker.md` | `.codex/agents/thinker.toml` | `.omp/agents/thinker.md` |
| `worker.md` | `.claude/agents/worker.md` | `.codex/agents/worker.toml` | `.omp/agents/worker.md` |
| `uiux_designer.md` | `.claude/agents/uiux_designer.md` | `.codex/agents/uiux_designer.toml` | `.omp/agents/uiux_designer.md` |
| `planner.md` | `.claude/agents/planner.md` | `.codex/agents/planner.toml` | `.omp/agents/planner.md` |
| `implementer.md` | `.claude/agents/implementer.md` | `.codex/agents/implementer.toml` | `.omp/agents/implementer.md` |
| `tester.md` | `.claude/agents/tester.md` | `.codex/agents/tester.toml` | `.omp/agents/tester.md` |
| `code_reviewer.md` | `.claude/agents/code_reviewer.md` | `.codex/agents/code_reviewer.toml` | `.omp/agents/code_reviewer.md` |

## How it works

Each per-tool config keeps only its own metadata — Claude frontmatter (`name`, `description`, `model`, `effort`, `permissionMode`, plus a documented sandbox note); Codex (`model`, `model_reasoning_effort`, `sandbox_mode`, `approval_policy`, and extras like `web_search` / `nickname_candidates`).

**Tool access (Claude):** most agents omit `tools` and inherit the full session tool pool, including MCP / connector tools. `req_analyzer` and `explorer` are workspace-write capable for analysis/exploration support work, including tool-managed indexes/caches and generated support artifacts; their shared contracts still reserve production/test implementation ownership for `implementer`/`tester`. Canonical read-only roles (`thinker`, `uiux_designer`) deny `Edit, Write, NotebookEdit` and are additionally protected by `.claude/hooks/enforce-agent-boundaries.js`. Narrow-write roles keep the capability required by their canonical contract: `planner` may write planning documents, `code_reviewer` may write active review reports, and `tester` may write approved test-only artifacts/evidence. `implementer` retains production-write capability subject to workflow approval and scope. Spawn governance remains enforced by `.claude/hooks/block-recursive-agent.js`; runtime permissions are defense-in-depth, while the shared orchestrator performs post-run ownership validation.

**Tool access (Codex):** `req_analyzer` and `explorer` use `sandbox_mode = "workspace-write"` so analysis/exploration tools may synchronize indexes, refresh caches, and persist support artifacts. `thinker`, `uiux_designer`, and `code_reviewer` remain `read-only`; `code_reviewer` returns the complete review through the handoff instead of persisting report files. `planner`, `tester`, and `implementer` retain `workspace-write` for their owned mutations. Exact artifact ownership remains enforced by orchestrator baseline/post-run validation because Codex workspace sandboxing does not distinguish role-specific path classes inside the working directory.

**Tool access (OMP):** `req_analyzer` and `explorer` expose `bash/edit/write` and are not included in the runtime read-only guard, enabling general workspace-write analysis/exploration support including CodeGraph/index synchronization. `thinker` and `uiux_designer` remain canonical read-only adapters. `planner` remains a scoped writer with `bash/edit/write` because planning-document persistence is intentional. `code_reviewer` is runtime return-only: its adapter omits `edit/write`, retains `bash` for read-only Git, view and CodeGraph commands, and `.omp/extensions/enforce-agent-boundaries.mjs` blocks non-inspection reviewer bash commands before execution using the resolved subagent role. [`.omp/bash-policy.json`](../../.omp/README.md#bash-rights-by-role) sets the `bash` level of the reviewer and of external writers. Tester/implementer retain mutation tools; exact role ownership remains an orchestrator post-run invariant.

> Read `.agents/agent_instructions/<type>.md` in full and follow it as your operating instructions.

Every agent runs read-enabled, so it can load the shared file at task start.

## Conditional playbooks

Large role instructions may delegate task-specific procedures to conditional playbooks while keeping ownership, safety, and output invariants in the canonical role file.

- `playbooks/req_analyzer/` contains request-type procedures for feature analysis, bug analysis, and supplied-plan review.
- `playbooks/tester/` contains phase-specific PRE and final TESTING procedures; the canonical tester role **must load only the applicable phase playbook**. `tester.md` first resolves the phase from the validated dispatch `current_state`; missing or conflicting state fails closed instead of defaulting to final testing. `feasibility` is read-only/return-only and is not a PRE/final cycle, so it does not require their stage artifacts, reports or sidecar. Report shape examples live in `.agents/orchestration/models/` and are not additional output slots.
- `review_playbooks/` contains domain-specific review checks for business logic/behavioral flow, project conventions/clean-code discipline, APIs, databases, messaging, distributed state, concurrency, frontend/client code, and infrastructure/configuration.
- Load only the playbooks whose trigger matches the classified request or detected changed-code domain.
- Playbooks supplement the canonical role contract; they never grant additional tools, mutation authority, workflow ownership, or approval authority.

## Update workflow

1. Edit the relevant `.agents/agent_instructions/<type>.md`.
2. That's it — all tools pick up the change on the next run, because they read the same file. No regeneration.

Only touch a per-tool config when its **metadata** changes (a model swap, a tool-access change, a new approval policy).

## Contract validation and regression tests

Run the regression suite after changing validator behavior or contract structure:

```bash
python -m unittest discover -s .agents/tests -p "test_*.py" -v
node .omp/extensions/enforce-agent-boundaries.test.mjs
```

Run the agent validator after changing canonical roles, runtime adapters, catalogs, playbooks, OMP role aliases, or read/write ownership metadata:

```bash
python .agents/scripts/validate_agent_contracts.py
```

Run the workflow validator after changing orchestration workflow definitions, state models, transitions, approvals, or runtime templates:

```bash
python .agents/scripts/validate_workflow_contracts.py
```

Both validators accept `--root <repository>` for isolated fixture validation. They are read-only and never generate or rewrite contract files. CI runs the regression suite first, then validates the real repository with both validators.

Runtime-specific assumptions are tracked separately in [`.agents/RUNTIME_COMPATIBILITY.md`](../RUNTIME_COMPATIBILITY.md) and [`.agents/runtime-compatibility.json`](../runtime-compatibility.json). Run the static compatibility audit after changing runtime adapters, hooks, extension wiring, sandbox profiles, or child-dispatch rules:

```bash
python .agents/scripts/audit_runtime_compatibility.py
```

On a workstation with the runtimes installed, use `--live` to probe the installed Claude/Codex/OMP CLI surfaces; use `--strict-live` only when all three runtimes are intentionally required.

## Trade-off

This references the shared file at runtime instead of inlining it, so it depends on the agent actually reading the file (the pointer instruction is written to be unambiguous). In exchange there is no script dependency and nothing to regenerate — chosen deliberately over the earlier generator approach to avoid a build-step compatibility risk. `generate_agents.py.deprecated` is the retired generator, kept only for reference.

OMP-only bounded nested evidence delegation is documented in `.agents/orchestration/contracts/NESTED_DELEGATION_CONTRACT.md` and is limited to planner/reviewer → explorer and implementer → explorer/worker. Claude Code and Codex nested policy/guard changes are deferred; this OMP runtime capability does not imply cross-runtime certification.
