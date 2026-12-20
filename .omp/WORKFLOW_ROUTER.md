# OMP Entry Router

## Purpose

This policy governs how the top-level OMP session chooses the lightest valid execution path before loading the full workflow orchestrator.

The router has three entry modes:

```text
DIRECT
CLARIFICATION
WORKFLOW
```

The router is not a workflow and does not create workflow runtime state. It decides whether workflow-level coordination is required.

Core principle:

> Use the lightest execution path that preserves correctness, explicit scope, agent ownership, and repository policy.

## Scope

Apply this policy only to the top-level OMP session after the model-sensitive project context gate has completed.

Do not re-run entry routing inside task subagents. A dispatched subagent follows its assigned role contract, repository gate, and explicit task handoff.

The first-prompt bootstrap extension may remind the top-level session to apply this policy. The Markdown policy remains authoritative even when the reminder extension is unavailable.

## Entry Modes

### DIRECT

Use `DIRECT` only when the request can be executed safely without workflow lifecycle coordination.

A request is eligible when all of the following are true:

- the requested outcome is explicit;
- the user is asking for execution rather than only analysis/planning/review;
- the relevant target or bounded artifact scope is already known;
- available context is sufficient to act without material requirement assumptions;
- the expected change is localized and its blast radius is understood;
- no material architecture/design choice is required;
- no broad repository exploration or root-cause investigation is required;
- no material dependency relationship remains unknown;
- no high-risk or workflow-mandatory signal listed below is present.

Do not use file count, line count, or apparent mechanical simplicity as the sole eligibility test.

Typical V1 `DIRECT` cases include:

- exact documentation wording updates;
- bounded agent-instruction or orchestration-document maintenance;
- known-value model routing or fallback configuration changes;
- exact configuration updates whose semantics and target are already established;
- mechanical repository maintenance with no product/runtime behavior change;
- read-only inspection or lookup tasks that need no workflow lifecycle.

For V1, a production change that materially changes application/runtime behavior should default to `WORKFLOW`, even when small, so normal verification and review coordination remain intact.

### CLARIFICATION

Use `CLARIFICATION` when a missing fact could materially change:

- the requested outcome;
- the target or mutation scope;
- whether the work is direct or workflow-managed;
- the implementation direction;
- approval boundaries;
- relevant expected behavior.

Ask the smallest useful question when one bounded clarification is sufficient.

Do not dispatch `req_analyzer` merely because any detail is missing. Use workflow-level requirement normalization when the request contains multiple sources, documents, mixed intent, substantial ambiguity, or other evidence that benefits from structured analysis.

After clarification, re-evaluate the entry mode.

### WORKFLOW

Use `WORKFLOW` when the work requires managed analysis, exploration, planning, approval, testing/review coordination, remediation, or persistent workflow state.

After selecting `WORKFLOW`:

1. read `.agents/orchestration/ORCHESTRATOR.md`;
2. select the appropriate supported workflow;
3. load that workflow's `WORKFLOW.md`, state model, and runtime contract as required;
4. follow its normal ownership, approval, testing, review, remediation, and completion rules.

Typical `WORKFLOW` cases include:

- feature or capability development;
- bug/root-cause investigation and fix work;
- code review/remediation lifecycle;
- production behavior changes;
- multiple material implementation choices;
- architecture decisions;
- uncertain or cross-module blast radius;
- explicit approval checkpoints;
- verification/review lifecycle that materially affects correctness.

## DIRECT Ownership and Mutation Boundary

`DIRECT` removes workflow ceremony; it does not remove agent ownership.

Preserve the canonical ownership rules:

- production/runtime/configuration/code changes -> `implementer` by default, or `worker` only for explicitly authorized, low-risk, exact-target mechanical code/doc/config changes that satisfy the shared worker delegation contract;
- test-only artifacts and planned behavioral verification -> `tester`;
- review judgment -> `code_reviewer`;
- deep independent solution analysis -> `thinker` when needed;
- the top-level agent coordinates and reports but does not take over write ownership.

A task does not require a workflow merely because it modifies the repository, but a repository mutation must still use the correct write owner.

The user's explicit execution request authorizes only the exact bounded `DIRECT` scope stated or unambiguously implied by that request. Pass that approval evidence and scope to the write-owning agent.

If the user requested only analysis, review, planning, or a proposed diff, do not treat that request as mutation approval.

Before a DIRECT write or test run, check `python .agents/scripts/knowledge_runtime.py --inventory --root <checkout>`.
An incomplete inventory or **any unsettled v6 workflow across linked worktrees** blocks the whole checkout, even if idle, blocked or awaiting approval. Inspect the listed reasons and reconcile managed work first; do not dispatch an unmarked writer.

On main, call `authorize_scope` with `mode: "direct"`, the physical checkout `root` and ordered `items` of `{role, operation, targets, argv?}`. Confirm the resolved scope in the UI. Use `implementer:production`, `worker:mechanical` or `tester:test-edit` for writes. Put `DIRECT_SCOPE <id> <index>` on its own line in each corresponding task, using the returned ID and zero-based index. One grant covers one dispatch; the same started child may repeat its exact operations for up to 15 minutes. After restart, request a fresh grant. See [scoped admission](../.agents/orchestration/contracts/RUNTIME_CONTRACT.md#omp-scoped-admission).

## DIRECT Validation

Use proportionate validation for the exact direct change.

For execution, grant `tester:verify` with exact test targets and `argv`. The tester calls `verify_scope({argv, targets})` unchanged, not a shell. Verification grants do not permit edits.

Examples:

- documentation/instruction edit -> inspect resulting diff/content consistency;
- model/config value update -> validate syntax/shape and the affected configuration contract;
- mechanical non-runtime maintenance -> run the smallest relevant static check when one exists.

`DIRECT` does not automatically require the full workflow tester/reviewer lifecycle. When a DIRECT change is assigned to `worker`, require explicit user write authorization, precise target/operation, correct context/skills, and applicable baseline and diff/static validation; no speculative behavior changes. If the required validation or discovered impact becomes equivalent to workflow-managed delivery, escalate before broadening execution.

## Mandatory Escalation Signals

Do not remain in `DIRECT` when evidence reveals any of these:

- new product/system capability;
- unresolved root-cause investigation;
- public API or compatibility-contract change;
- schema, migration, or persistent-data semantics;
- security/authentication/authorization boundary;
- transaction or concurrency semantics;
- messaging, cache, distributed-state, or coordination semantics;
- production dependency introduction/removal/material upgrade;
- infrastructure or deployment behavior;
- architecture choice with material trade-offs;
- uncertain or unexpectedly broad blast radius;
- multiple modules/surfaces becoming materially affected;
- required verification outside the bounded direct scope;
- a new user decision or approval is required.

Escalation is not a failure. Preserve verified context and hand it to the selected workflow or clarification path.

## Scope Expansion During DIRECT

If a direct task discovers work outside the originally authorized bounded scope:

```text
DIRECT
  -> stop before out-of-scope mutation
  -> record the newly discovered evidence
  -> choose CLARIFICATION or WORKFLOW
  -> continue only after the applicable scope/approval contract is satisfied
```

Do not silently reinterpret the original direct request as approval for materially broader work.

## Relationship to Quick Update Workflow

`DIRECT` and `wf_quick_update` are intentionally different.

```text
DIRECT
  = no workflow lifecycle is required

wf_quick_update
  = a real low-ceremony workflow for bounded low-risk code/config work
    that still needs normalized analysis, planning/approval, testing,
    review, and remediation lifecycle
```

Do not rename or collapse `wf_quick_update` into `DIRECT`.

## Fallback

If this policy file cannot be loaded, do not block the user's task solely because the entry router is unavailable. Fall back to the existing conservative OMP orchestration behavior and report the missing router as a warning when relevant.

The runtime reminder extension is advisory/behavioral hardening. It must not become a correctness dependency or replace the repository's project gate and ownership rules.
