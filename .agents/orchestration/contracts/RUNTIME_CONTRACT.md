# Workflow Runtime Contract

This is a mandatory workflow contract. The orchestrator must read and apply it when the condition in `ORCHESTRATOR.md` requires it. It is canonical active guidance; the backup archive is never a validator input.

## Workflow and Runtime Contract Validation

After changing a workflow definition, state model, transition, approval state, runtime template, runtime-state schema, or the supported-workflow catalog, run:

```bash
python .agents/scripts/validate_workflow_contracts.py
python .agents/scripts/validate_runtime_state.py
```

The workflow validator is structural and read-only. It checks workflow identity, state/section parity, transition/event consistency, reachability, approval guards, production-mutation routing through `PRE_IMPLEMENT_TESTING` and `TESTING`, PRE ownership and its required transition rows, `baseline_ready` and `tests_passed` routing, and runtime-template alignment.

The runtime-state validator checks the JSON Schema Draft 2020-12 contracts under `.agents/orchestration/`, verifies each workflow schema against its Markdown state model, validates every embedded runtime template, and can validate persisted runtime-state instances:

```bash
python .agents/scripts/validate_runtime_state.py --state .agents/orchestration/runtime/<workflow_id>.json
```

For persisted instances, schema validation is supplemented with state-model semantics: `current_state` and `previous_state` must be legal, `active_agent` must own the current state, `approval.required` must match the current state's approval gate, terminal states must carry the matching terminal status, `workflow_id` / `metadata.updated_at` must be materialized, a nonterminal record must carry the current `workflow_definition_version`, and `testing.pre_implementation.status: legacy_not_run` requires null PRE artifact slots.

Run the lifecycle smoke suite after changing transition semantics, approval handling, runtime persistence, or resume behavior:

```bash
python -m unittest discover -s .agents/tests -p "test_workflow_lifecycle_smoke.py" -v
```

The smoke harness is test-only. It replays explicit legal/illegal events against the Markdown transition table and validates persisted state after each simulated transition; it does not dispatch agents, infer whether natural-language guards are true, or act as a production workflow engine.

Neither validator executes workflows, infers business guards, generates state models, or replaces manual review of workflow semantics. CI runs the validators and lifecycle smoke suite together with `validate_agent_contracts.py`.

## Loading a Workflow

After selection:

1. Read the workflow Markdown file for intent and flow.
2. Load the referenced `state-model.md` as the authoritative state and transition definition and load that workflow's `runtime-state.schema.json`.
3. Create a runtime state instance from the embedded runtime-state template, preserving `runtime_schema_version`.
4. Assign a unique non-empty `workflow_id`, preserve the workflow `name` exactly, and set `metadata.updated_at`.
5. Ensure `active_agent`, `approval.required`, and `status` are consistent with the initial state.
6. Validate the initialized instance against the workflow runtime-state schema and state-model semantics before first persistence.
7. Store persisted runtime state as JSON at a project-local location such as `.agents/orchestration/runtime/<workflow_id>.json`.
8. Before resuming a persisted workflow, validate the stored instance with `validate_runtime_state.py --state <path>` or an equivalent implementation. A schema/version/semantic mismatch, including a missing or stale `workflow_definition_version` on a nonterminal record, blocks resume until explicitly migrated or repaired. Before any definition-version resume or migration, also read and apply [Definition-version resume and migration](./TESTING_CONTRACT.md#definition-version-resume-and-migration).
9. Do not modify the workflow definition while a workflow instance is running. Record instance-specific data only in runtime state and artifacts.

## Optional PRE partition runtime trace (Stage 3)

Orchestrator may persist `testing.pre_implementation.partition_dispatch` or an
exact artifact reference to the frozen Stage 2 candidate, Stage 3 preflight,
post-worker delta audit, worker receipts/partial outputs, live provider-probe
evidence and fallback reason. The machine-readable checks are owned by
`validate_pre_partition_dispatch.py` (see `DISPATCH_CONTRACT.md`).

Keep the existing `PRE_IMPLEMENT_TESTING` state, `active_agent: tester`,
canonical PRE slots and approval/transition guards. Worker partial results and
passing guard output are **not** `baseline_ready` or `tests_passed`.
Unverified preflight/runtime capability => normal single-tester PRE. Canonical integration must pass `validate_pre_partition_aggregation.py` prepare/finalize and the standard PRE transition guards before `baseline_ready`; a successful validator output is not itself an event.

## Runtime State Ownership

The orchestrator must update runtime state after every agent result, user decision, approval, failure, and transition.

At minimum, maintain:

- `current_state`, `previous_state`, and `active_agent`.
- Request summary and classification.
- Artifact references produced by agents.
- Approval status and approved scope.
- Retry and review-cycle counters.
- Transition history.
- `metadata` for raw and additional context.

Subagents may propose a transition event, but the orchestrator must validate that the event exists for the current state and that its guard is satisfied.

`runtime_schema_version` versions persisted runtime-state instances independently from the Markdown workflow definition's `schema_version`. Never silently rewrite or coerce a persisted instance from one runtime schema version to another. When a future schema version is introduced, migration must be explicit and preserve workflow history, approvals, artifact references, and unresolved blockers.

## Metadata Contract

Every runtime state contains:

```yaml
metadata:
  raw_context:
    user_prompt: null
    source_snapshots: []
    agent_outputs: []
  additional_context:
    user_clarifications: []
    repository_rules: []
    project_skills: []
    constraints: []
    notes: []
    workflow_selection: {}
  tags: []
  correlation: {}
  updated_at: null
```

Use `raw_context` for unnormalized evidence or references to it, such as the original prompt, issue payloads, document extracts, logs, tool output, and full agent handoffs.

Use `additional_context` for normalized or supplemental context, such as user clarifications, applicable repository rules, inherited skill instructions, approved constraints, assumptions, and orchestrator notes.

Prefer references or artifact paths over duplicating large or sensitive payloads. Never persist secrets, credentials, private tokens, or unnecessary personal data. Label facts, hypotheses, and unresolved gaps separately.

Each state definition lists the metadata keys it expects to read or update. Preserve prior metadata unless it is explicitly superseded by verified newer evidence.

## Transition Evaluation

After a state completes:

1. Verify that the agent returned the required outputs.
2. Verify the `context_preflight` receipt or equivalent runtime gate evidence. A project-gate bootstrap is supporting context only: it identifies a bounded entrypoint and never replaces the child's independent authoritative/deeper gate resolution.
3. Validate the agent's mutation boundary using the declared baseline policy: compare against the pre-dispatch baseline when `baseline_required: true`; otherwise validate the no-write/isolation contract from runtime/tool evidence and the child handoff without running repository-wide Git status/diff solely for this check.
4. Save raw output, boundary evidence, and normalized artifacts.
5. Evaluate the proposed event against the transition list.
6. Check the transition guard using verified state data.
7. Update `previous_state`, `current_state`, `active_agent`, `history`, and `metadata.updated_at`; set `approval.required` from the target state's approval metadata and set terminal `status` when entering `COMPLETED`, `DEFERRED`, or `CANCELLED`.
8. Validate the updated runtime state against its schema and state-model semantics before persisting it or dispatching the target state.
9. Stop at approval states until explicit user approval is received.
10. Do not treat silence, tool approval, partial feedback, or an agent recommendation as user approval.

## Approval Boundaries

The orchestrator is the workflow approval owner. Write-owning agents verify authoritative approval evidence supplied by the orchestrator; they must not independently re-request approval when a still-valid approved scope already covers the intended mutation. A write-owning agent invoked directly outside an approved workflow must obtain explicit user approval before its first workspace mutation.

User approval is required before implementation when the selected workflow reaches an approval state. Approval is scope-bound: accepted review findings that stay within the already approved production and verification scopes may proceed to the appropriate remediation owner, while findings that expand either scope must return to an explicit remediation approval state before mutation.

The orchestrator must record:

- The exact requested scope.
- The files, modules, or artifacts expected to change when known.
- Material migrations, dependencies, external effects, or destructive operations.
- The user's approval status.
- The approved scope that write-enabled agents may act within.

If implementation expands beyond the approved scope, return to the relevant review or approval state.

Every implementation or remediation scope must account for the risk-based documentation/comment policy in the canonical implementer instructions. The implementer must return `documentation_updates`, a `comment_coverage` assessment including justified `not_required` entries where appropriate, and successful `compile_validation`. Missing documentation or intent context blocks handoff only when the policy requires it; trivial/self-evident logic does not require artificial comments. The approved verification scope must cover tester-owned artifacts required by the verification plan; missing mandatory tester evidence blocks completion.

## Failure, Timeout, and Blocked Handling

- If an agent is missing required context, move to the workflow's clarification or blocked state instead of guessing.
- If an indexed MCP or specialized connector fails, use the documented fallback and record the limitation in metadata.
- If a spawned explorer times out, the parent continues targeted exploration and does not spawn a replacement explorer for the same task.
- If an implementer finds an out-of-scope issue, preserve the current changes, record the blocker, and return control to the orchestrator.
- If tester reports `environment_or_tooling`, `verification_plan_gap`, or `unknown`, route to the workflow's `BLOCKED` handling instead of guessing or mutating production code.
- If a review finding is uncertain, gather evidence before routing it to remediation.
- Never transition to `COMPLETED` while a required approval, blocking finding, failed compile/build, failed or blocked mandatory tester verification, unresolved mandatory artifact, incomplete documentation/comment assessment, or a required documentation/comment update remains.

## Stage Clock and Wall-Clock SLO

Testing stages carry a wall-clock SLO so a stalled dispatch becomes visible instead of silently consuming hours. The clock is advisory telemetry: it never drops obligations, weakens a guard, creates a transition, or replaces the effort-based `design_budget`.

Maintain an optional `execution.stage_clock` object while a tester-owned stage is open:

```yaml
stage_clock:
  state: PRE_IMPLEMENT_TESTING | TESTING
  dispatched_at: <ISO-8601 timestamp recorded before spawning the tester child>
  returned_at: null            # set when the child returns
  slo_minutes: null            # null = default; may only exceed the default
  slo_scope_reason: null       # required by contract when slo_minutes is set
  checked_at: null             # last check_stage_clock.py run
  elapsed_minutes: null        # final elapsed recorded at child return
  status: within_slo | exceeded | unmonitored | unknown
  escalations: []              # {at, elapsed_minutes, slo_minutes, action, decided_by}
```

Default SLOs: `PRE_IMPLEMENT_TESTING` 30 minutes, `TESTING` 20 minutes. The clock resets on every re-entry of the state (each remediation/retest cycle is a fresh clock), and partitioned PRE integration stays covered by the PRE clock.

Scope adjustment: when the approved verification scope or plan is materially larger than a default cycle, the orchestrator may record `slo_minutes` greater than the default, with `slo_scope_reason` pointing at the approved scope evidence. A value below the default is invalid; `check_stage_clock.py` enforces `max(default, recorded)` and warns on a below-default or reason-less recording.

Orchestrator duties:

1. Before spawning a tester child in `PRE_IMPLEMENT_TESTING` or `TESTING`, record `{state, dispatched_at, slo_minutes, slo_scope_reason}` and persist the updated runtime state.
2. Run `python .agents/scripts/check_stage_clock.py --root <workspace> --workflow-id <id> --json` right after recording, whenever control returns to the orchestrator while the stage is open, and when the child returns; record `checked_at` and, at return, `returned_at`, `elapsed_minutes`, and the final `status`.
3. On `exceeded`, append an escalation entry `{at, elapsed_minutes, slo_minutes, action: surfaced_to_user, decided_by: user}` and surface the exceedance to the user at the next interaction point; the user decides whether to keep waiting, abort, or re-dispatch. The orchestrator never aborts a child on the clock alone.

Timestamps are ISO-8601 with an explicit timezone offset. Legacy records without `stage_clock` fall back to the newest `history` entry timestamp whose target equals the current state; a missing fallback yields `unknown`, not a pass or fail.

## Completion

A workflow is complete only when its terminal-state guard is satisfied and the runtime state contains:

- Final outcome summary.
- Relevant artifact references.
- Compile/build, tester verification, and review status when applicable.
- Documentation updates and risk-based comment coverage assessment, including justified `not_required` entries.
- Deferred issues or residual risks.
- Final metadata and transition history.

The orchestrator writes a concise Markdown final report before entering `COMPLETED`, verifies that its resolved path is within the workspace and follows the discovered plan/report convention, stores its workspace-relative path in `artifacts.final_report`, and reports every requirement as `completed`, `not completed`, or `open`. Each row or section must include relevant artifact/evidence references. Use `completed` only for a requirement with its required evidence; use `not completed` for a requirement that failed, was deferred, or was intentionally left out; use `open` when the requirement remains unresolved or needs a decision. Never summarize an open or partial requirement as completed.

After any production mutation, a passing mandatory `test_report`/verification coverage is required before completion.

## Runtime Artifact Retention

Runtime artifacts are working evidence, not permanent storage. Retention is manual and opt-in: the orchestrator may suggest pruning after a workflow reaches a terminal state, and nothing is deleted automatically.

- Keep set (per terminal workflow): the runtime-state JSON; the planning, slot, and final-report artifacts it references (`pre_test_execution_plan`, `base_spec_test_manifest`, `pre_test_report`, `test_report`, final report); runner evidence, logs, and snapshots referenced by the final `test_report`, the final report, or a final review; and dispatch and boundary records of the final cycle that remain referenced.
- Prune-eligible: superseded per-cycle intermediates (old selector logs, boundary audits, dispatch envelopes, report copies already represented in the final report) and environment residue (`.venv`, caches) inside the workflow evidence directory.
- Never prune: artifacts of a nonterminal workflow, or any file still referenced by a live runtime state, final report, or a cross-workflow reuse chain (check all `runtime/*.json` references before applying).
- The supported tool is `.agents/scripts/prune_runtime_artifacts.py` (dry-run by default, terminal-only, fail-closed); its summary is printed, not persisted as a new runtime file.
