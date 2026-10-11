# Claude Code Workflow Orchestrator Guide

## Purpose

This guide defines how the main agent or orchestrator selects and executes one of the supported software-delivery workflows after the request has been clarified.

For OMP, this guide applies after the top-level entry router in `.omp/WORKFLOW_ROUTER.md` selects `WORKFLOW`. OMP `DIRECT` and `CLARIFICATION` entry modes do not create workflow runtime state and do not require this guide to be loaded. Other runtimes may continue to enter this orchestrator directly according to their own project gates.

The orchestrator owns workflow selection, runtime state, transitions, approvals, artifact references, retries, and completion. Subagents perform only the state assigned to them and must not advance the workflow independently.

Supported workflows:

| Workflow | Name | Definition |
|---|---|---|
| Feature Development | `wf_feature_development` | [`wf_feature_development/WORKFLOW.md`](./wf_feature_development/WORKFLOW.md) |
| Bug Resolution | `wf_bug_resolving` | [`wf_bug_resolving/WORKFLOW.md`](./wf_bug_resolving/WORKFLOW.md) |
| Quick Update | `wf_quick_update` | [`wf_quick_update/WORKFLOW.md`](./wf_quick_update/WORKFLOW.md) |
| Code Review and Remediation | `wf_code_review` | [`wf_code_review/WORKFLOW.md`](./wf_code_review/WORKFLOW.md) |

## Clarify Before Selecting a Workflow

Do not select a workflow from the user's first wording alone. First establish a normalized request brief, normally by using `req_analyzer` when the request contains external documents, issue links, incomplete requirements, or mixed intent.

The clarified brief should identify:

- The primary request type and any secondary request types.
- The intended outcome.
- Whether existing behavior is incorrect or a new behavior is requested.
- Whether a Git change set already exists.
- Available requirement, bug, design, or review evidence.
- Blocking questions that must be answered by the user.
- Known scope boundaries, constraints, and acceptance conditions.

Remain in clarification when a missing fact could materially change the workflow choice, implementation scope, or approval boundary.

## Optional Semantic Decision Support

For bounded workflow ambiguity remaining after existing guards, prefer an already-available, suitable lightweight decision tool (such as Jev or another System One tool) when it can simplify assessment. Do not require a specific provider or add setup/discovery work. Ask one narrow question using concise verified facts and explicit gaps. Tool output is advice, not new evidence or permission to bypass transition guards; the orchestrator owns the final event. If no suitable tool is available or its output is inconclusive, use normal assessment without retry.

## Optional Independent Thinker

`thinker` is an optional read-only advisory subagent for independent technical reasoning. It is not a required workflow state and does not own any transition.

Dispatch `thinker` when one or more of these conditions apply:

- an architecture or technical decision benefits from an independent second opinion;
- a proposed solution has meaningful trade-offs, hidden assumptions, compatibility concerns, or non-obvious failure modes;
- planner output needs solution-level challenge before approval;
- the user explicitly requests independent analysis, alternative solutions, or a solution review;
- the orchestrator has multiple plausible directions and wants a reasoned comparison before selecting the next workflow action.

Provide a self-contained context containing the problem or proposed solution, verified evidence or artifact references, constraints, and the exact decision or review question.

The `thinker` may inspect repository evidence and return recommendations, alternatives, risks, missing evidence, and targeted verification requests. Its result is advisory:

- it must not mutate the workspace or external systems;
- it must not create or advance workflow state;
- it must not approve scope or implementation;
- `planner` remains owner of implementation-ready plans;
- `code_reviewer` remains owner of final changed-code review judgment;
- the orchestrator decides how thinker findings affect the workflow.

When a thinker result materially challenges an existing plan or proposed solution, preserve the result in workflow metadata or an artifact reference and route the issue back to the appropriate owner rather than allowing `thinker` to rewrite or execute the solution.

## Supplied Implementation Plan Reuse

When the user or parent supplies an implementation plan, fix plan, remediation plan, rollout plan, or equivalent execution document:

1. Preserve the original document as a source artifact and dispatch `req_analyzer` in supplied-plan review mode.
2. Require a traceable review classification: `reusable`, `reusable_with_targeted_revisions`, `not_reusable`, or `blocked_by_missing_evidence`.
3. Validate repository-specific file, symbol, dependency, test, migration, rollout, and risk claims through the workflow's normal exploration states.
4. When the plan is reusable and required exploration or design evidence confirms it, preserve it as a source artifact and normalize its valid content into the four required planning artifacts before routing to the applicable user approval state. Do not regenerate equivalent decisions.
5. When only bounded gaps exist, dispatch `planner` to revise the supplied plan in place, preserving valid decisions and recording a revision summary.
6. Create a replacement plan only when the supplied plan is materially incompatible, unsafe, obsolete, contradictory, or missing core decisions. Record why reuse was rejected.
7. User approval remains mandatory before production/test implementation mutation, even when the supplied plan is reused unchanged. Workspace-support writes owned by `req_analyzer` or `explorer` (for example local index/cache sync, scratch analysis, or generated analysis artifacts) do not constitute implementation approval.

For code-changing work, a reusable plan must also provide a tester-consumable verification plan with deterministic expected results and a `verification_mapping` covering every core requirement, behavior, observable interface, and expected result. A supplied plan with an incomplete mapping must not bypass planner revision; when production decisions remain valid but only verification detail is missing, prefer a targeted planner revision instead of replacing the whole plan.

## Code Generation and Mutation Boundary

- `implementer` is the exclusive agent for generating and modifying production code, runtime configuration, schemas, migrations, build/dependency files, infrastructure-as-code, and production code-adjacent documentation or comments.
- `tester` is the exclusive agent for approved test-only source, test scripts, fixtures, mocks/stubs/fakes, snapshots/golden files, test-only harness configuration, and test reports/evidence.
- The main agent may clarify requirements, select workflows, manage state, present approvals, and summarize results, but must not generate implementation or test code or perform code-related writes itself.
- This boundary applies to direct requests, quick fixes, feature implementation, bug fixes, remediation, validation fixes, and code examples intended as deliverable output.
- For non-mutating production code generation, dispatch `implementer` with the requested output scope. For workspace writes, also provide the approved plan and exact approved scope.
- Never bypass the appropriate write-owning agent because a change is small, local, mechanical, or time-sensitive.

## Testing Strategy Contract

For every workflow path that mutates production code, separate **verification intent** from **per-cycle execution scope**:

- The approved plan or approved compact execution artifact must include or reference a `verification_plan` with stable case IDs, deterministic expected results, case-selection policy, impact targets, and risk/trigger metadata.
- The `verification_plan` is the approved catalog of what may need to be proven; it is not an instruction to execute every case after every small change.
- `implementer` owns diff sanity checking plus compile/build validation; it does not create or run the planned behavioral test suite. The only exception is execute-only local feedback on approved baseline manifest commands (see [Two-Phase Testing Contract](#two-phase-testing-contract)).
- Immediately before every tester dispatch, the orchestrator owns a bounded **test scope assessment** using the actual delta: changed files/symbols, implementation/remediation report and factual `impact_handoff` when available, known callers/consumers/dependencies, the approved verification intent, prior test/review evidence, and material risk signals.
- The orchestrator records that decision as a `test_execution_plan`. `tester` executes that plan and returns result/cause/evidence; it does not independently broaden the regression scope.
- Approval and review never bypass PRE: a production mutation follows `PLAN_REVIEW/REMEDIATION_APPROVAL -> PRE_IMPLEMENT_TESTING -> IMPLEMENTATION/REMEDIATION -> TESTING -> CODE_REVIEW/RE_REVIEW`. From review/approval states the only direct route into an implementer state is a contained finding with `approved_detecting_check_present`; tester `production_failure` (the failed check is the detecting check) and `BLOCKED` resume of an already-baselined mutation re-enter an implementer state directly. This optimization changes scope selection, not the quality gate.
- Test-only remediation remains tester-owned and must still complete its selected `TESTING` scope before review/re-review.

The per-cycle plan should use this shape:

```yaml
test_execution_plan:
  source_change_ref: <implementation/remediation reference>
  verification_plan_ref: <approved verification intent>
  testing_source_state: IMPLEMENTATION | REMEDIATION | TEST_REMEDIATION
  scope_mode: focused | expanded

  impact_assessment:
    changed_targets: []
    direct_surfaces: []
    affected_consumers: []
    risk_tags: []
    confidence: high | medium | low   # structural confidence; existing key retained
    structural_completeness: complete | partial | unknown
    structural_unknowns: []

    # Optional additive trace when semantic impact resolution is enabled.
    # Detailed contract: ./TEST_SCOPE_SELECTOR.md
    semantic_selector: {}

  selected_cases:
    direct: []
    impacted_regression: []
    conditional: []

  decisions:
    - case_id: <verification case id>
      mode: execute | reuse
      selection_source: deterministic | risk_override | jev_promoted | jev_narrowed | shadow_baseline | fallback_conservative
      assessment_ref: <semantic assessment reference or null>
      reason: <why this case needs execution or reuse is valid>
      evidence_ref: <origin evidence reference or null>
      validity_assessment: <current-delta assessment>

  excluded_cases:
    - case_id: <verification case id>
      reason: <why the actual delta does not require this case>

  execution_order:
    - direct
    - impacted_regression
    - conditional_if_triggered

  expansion_triggers: []

  verification_handoff:
    approved_expectations: []
    actual_delta_and_consumers: []
    coverage_gaps: []
    execution_and_evidence_decisions: []
    constraints: []
    source_refs: []
    existing_checks:
      - ref: <check reference>
        proven_coverage: <verified assertion>
        command: <command or null>
        cwd: <working directory or null>
        prerequisites: []
        verification_status: verified | gap | unknown
        artifact_action: reuse | extend | create
```

Selection rules:

1. Select every `always` verification case. Selection requires a per-case `execute` or `reuse` decision; legacy/missing `freshness_policy` is `fresh_required`.
2. Select an `impact_based` case only when the actual changed target or a verified consumer/dependency intersects its declared impact surface.
3. Select a `trigger_based` case only when its approved trigger is active.
4. Prefer focused execution. Do not select an entire module/feature suite solely because the changed file belongs to that module.
5. Use broad regression only when justified by a concrete expansion trigger, such as low-confidence blast-radius analysis, a selected test exposing unexpected downstream behavior, shared/core utility changes, public contract/schema changes, security boundaries, transaction/concurrency semantics, messaging/cache/distributed-state behavior, global runtime configuration, or another verified cross-cutting risk.
6. A remediation cycle must be assessed against the **remediation delta**, previous failure/review evidence, and affected neighbors. Do not automatically replay the initial implementation's entire test scope.
7. Scope selection may narrow execution only; it must not change approved expected results. If impact analysis reveals required verification outside the approved verification scope, use the normal scope-expansion approval path instead of silently adding tests.
8. Reuse only a passed, traceable execution from the same workflow instance. It must point directly to the original executed evidence (never reset its timestamp, overwrite it, or form a reference cycle) and retain check identity, scope, proven expectation, result/exit/log reference, relevant input snapshot (including dirty tracked and relevant untracked files plus adds/deletes/renames), and compatible environment/toolchain/profile. Record the original-snapshot-to-current delta with safe fingerprints/references, never secret values, and check the snapshot again before accepting the gate.
9. Reuse is invalid after a relevant input/dependency/configuration change, missing/unreadable metadata or first-run origin, failed/blocked/unknown/flaky result, assertion-invalidating finding, changed expectation, `fresh_required`, or unverifiable mutable external environment. Unknown dependency/input scope requires conservative execution. A repaired failure reruns the check that detected it; an earlier pass cannot satisfy the repair. Mutable external environments default to `fresh_required` unless approved pinned state/version identity is verifiable. Invalid reuse falls back to execution within scope, or blocks when it cannot execute.

### Semantic Impact Resolution

The orchestrator may use the shared impact-aware selector policy in
[`TEST_SCOPE_SELECTOR.md`](./TEST_SCOPE_SELECTOR.md) to resolve bounded semantic
ambiguity among `impact_based` verification cases. The selector is an
orchestration capability; Jev is an optional semantic resolver inside it and
never owns final test-scope decisions.

Preserve this ordering before every tester dispatch:

1. normalize the current implementation/remediation delta;
2. establish verified structural relations and assess structural confidence/completeness;
3. apply `always`, active-trigger, direct-behavior, and broad-regression risk rules;
4. exclude cases with no verified structural relation from semantic resolution;
5. build a bounded semantic candidate frontier only from remaining ambiguous `impact_based` cases;
6. treat an unexpectedly broad frontier as an impact-discovery confidence problem and use the conservative/expanded path rather than asking the resolver to filter a large catalog;
7. optionally run the semantic resolver;
8. reduce semantic results through orchestrator policy;
9. validate reuse/freshness requirements;
10. persist the final `test_execution_plan` and dispatch `tester`.

The initial operational mode is `shadow`. When the frontier is non-empty,
bounded, structurally evidenced, and eligible for semantic assessment, use the
registered `jev_judge_batch` tool when available rather than issuing independent
single-case calls. Build one shared state from the current delta, approved
behavior references, verified structural relations, material risk signals, and
explicit unknowns. Add one `noul` question per candidate keyed by its stable case
ID (or another stable assessment key linked back to the case). Each question asks
only whether the supplied delta materially affects the behavior verified by that
case using the supplied structural evidence; it must explicitly forbid inference
of undocumented dependencies.

Do not invoke Jev when the frontier is empty, structurally insufficient, or
already forced down a deterministic/risk fallback path. Validate the complete
batch before the SDK/network call. Preserve the returned judgment under the
matching assessment/case identity, then derive the normalized semantic and
policy outcomes defined by `TEST_SCOPE_SELECTOR.md`.

If `jev_judge_batch` is unavailable, authentication/configuration is missing, the
request times out, the response is malformed/incomplete, or another resolver
failure occurs, record `semantic_selector.fallback_reason` and continue with the
existing conservative selector. Resolver failure alone must not block `TESTING`.

In `shadow` mode, first compute the normal baseline selected/excluded scope and
keep that scope authoritative. Jev may populate semantic and hypothetical policy
provenance, including `narrowing_eligible`, but no shadow assessment may remove a
case the baseline would execute or bypass a deterministic selection.

`impact_assessment.confidence` is structural confidence: it describes confidence
in the verified blast-radius evidence, not confidence in a Jev judgment. Preserve
structural completeness/unknowns separately. A semantic result is recorded as an
advisory outcome (`strong_impact`, `uncertain`, or `low_impact`) and must not be
interpreted directly as permission to execute or exclude a case.

For semantic candidates, keep three decision layers distinct:

- **semantic outcome** — resolver signal only;
- **policy outcome** — orchestrator assessment such as `must_select`,
  `conservative_select`, `narrowing_eligible`, `narrowing_forbidden`,
  `more_evidence_required`, or `expanded_scope_required`;
- **final decision** — the canonical `execute`/`reuse` decision in the existing
  `test_execution_plan.decisions` entry, linked to semantic provenance through
  `assessment_ref` when applicable.

During the initial `shadow` rollout, semantic resolution may record hypothetical
`narrowing_eligible` outcomes, but it must not remove a case that the current
baseline selector would execute. Medium/low structural confidence, incomplete
candidate evidence, resolver failure, an unexpectedly broad frontier, or a
cross-cutting risk override disables semantic narrowing for that cycle and falls
back to the existing conservative selector.

The semantic resolver must not infer repository dependencies, add verification
cases outside approved scope, override deterministic gates, or be called by
`tester`. If testing reveals an unexpected affected surface, return that evidence
to the orchestrator for a fresh impact assessment.

The orchestrator assembles `verification_handoff` inline before tester dispatch from selected approved expectations, actual delta/consumers, verified checks, gaps, decisions, constraints, and source references. References do not replace essential content; legacy missing mapping/handoff is reconstructed only from approved known facts or returned as a context gap. Tester dispatches include this handoff plus the approved verification plan, `testing_source_state`, implementation/remediation report, applicable rules/skills, and approved test-only findings.

When `semantic_selector` trace is present, it is provenance only for `tester`.
The final `selected_cases`/`decisions` remain authoritative; `tester` must not
recompute semantic impact or call the resolver independently.

Command metadata documents a check; it is not executed evidence. The shared path is upstream intent → verified existing checks → planner mapping → inline handoff; planners map approved obligations and do not produce exhaustive branch-level test recipes. Delivery has two tester phases, `PRE_IMPLEMENT_TESTING` and final `TESTING` (see [Two-Phase Testing Contract](#two-phase-testing-contract)). Conditional early support outside those states remains limited: feasibility is return-only; preparation/reproducer or parallel work requires approved verification scope, an explicit rationale and ownership boundary, frozen interface/expectation, and a checked source snapshot, without adding a state or changing approval. Early preparation is never PRE evidence, and final `TESTING` fresh-runs it.

A `tests_passed` transition requires all selected required cases and triggered conditional cases to have passed current execution or valid reuse evidence. `executed`, `reused`, and `satisfied` counts remain distinct; `commands` lists only this cycle's executions. Approved cases excluded by impact assessment do not count as skipped failures when the execution plan records a concrete rationale. Missing evidence blocks review and completion.

Compile assessment is independent of behavioral test freshness. `compile_validation` records `mode: executed | reused`; reuse needs the same origin, snapshot, compatibility, and invalidation checks above, with an explicit per-cycle validity assessment rather than an inferred test policy.

Route tester failures by evidence classification:

- `production_code` -> `IMPLEMENTATION` for initial implementation or `REMEDIATION` for remediation.
- `test_artifact` -> `TESTING` with approved test-only correction scope.
- `environment_or_tooling` -> `BLOCKED`, then `resume_testing` after resolution.
- `verification_plan_gap` -> `BLOCKED`, resolve through clarification/planner as appropriate, then regenerate the execution plan before `resume_testing`.
- `unknown` -> `BLOCKED` and gather additional evidence before selecting a mutation owner.

Do not automatically treat every failed test as a production-code defect. Preserve original failing evidence when tester-owned artifacts are corrected and rerun, and preserve the impact/exclusion rationale for each testing cycle.

## Two-Phase Testing Contract

Verification of production mutation has two tester-owned phases with separate evidence roles: `PRE_IMPLEMENT_TESTING` (spec-first baseline, after production and verification scope approval and before mutation) and `TESTING` (final post-implementation gate, the only source of `tests_passed`). Per-workflow rows, guards, and the planning/approval loops are authoritative in each `state-model.md`; this section holds the shared policy.

### Routing

- Approval never bypasses PRE_IMPLEMENT_TESTING: `PLAN_REVIEW --approved-->` and production/mixed `REMEDIATION_APPROVAL --approved-->` always enter PRE. From review/approval states the only direct route into an implementer state is a contained review finding whose guard carries `approved_detecting_check_present`; `approved_detecting_check_missing` enters PRE incrementally. Tester `production_failure` (the failed check is the detecting check) and `BLOCKED` resume transitions (`resume_implementation`, `resume_remediation`) return to implementer states directly. Test-only remediation goes straight to `TESTING`; review-only paths never enter PRE.
- Zero-obligation scope has no skip transition. When the approved `verification_plan` records `zero_obligation_rationale` (compile/build validation alone suffices), PRE still runs with `obligations: []`; tester returns manifest `entries: []` with that rationale and `pre_test_report.status: ready` without observations, and the orchestrator emits `baseline_ready`. `entries: []` without the rationale is `spec_or_scope_change_required`.
- On entry set `testing.pre_implementation.status: not_started` (this clears `legacy_not_run`, which is invalid alongside any non-null PRE artifact slot) together with `source_state` (`implementation` | `remediation`), before recording any PRE artifact slot, and keep `source_state` across spec loops; it selects the `baseline_ready` and `spec_or_scope_change_required` targets. Map `pre_test_report` to events: `status: ready` → `baseline_ready`; blocker class `test_artifact` → `test_artifact_failure`; `verification_plan_gap` → `spec_or_scope_change_required`; `environment_or_tooling` or `unknown` → `pre_testing_blocked`. `production_code` is not a PRE class because red is an observation. Record `testing.pre_implementation.status` (`baseline_ready` or `blocked`) accordingly.
- A PRE blocker records `execution.blocker.resume_target: PRE_IMPLEMENT_TESTING` and resumes only with `resume_pre_testing`, never `resume_testing` or `resume_remediation`.
- `plan_revision_ready` is the only way back to PRE without re-approval, and its guard defines "authorization covers the delta": the delta stays inside approved production and verification scope with approved expected results and public contracts unchanged (quick adds `quick_eligibility_holds`). Otherwise planning uses `plan_ready`/`quick_plan_ready` to approval, and a quick update that is no longer eligible uses `escalate_to_standard`. Remediation of feature/bug/quick has no planning state, so every spec change there goes to `REMEDIATION_APPROVAL`.
- Bug `COMPLEXITY_ASSESSMENT` records `planning.mode` on every exit to planning or `PLAN_REVIEW` (including `provided_plan_ready`) so a PRE spec change returns to the matching planning state.

### PRE dispatch and report

Build `pre_test_execution_plan` from the approved `verification_plan` and a source/test snapshot taken before implementation. This phase has no `source_change_ref`, `impact_handoff`, production delta, semantic selector, or Jev. Tester returns `base_spec_test_manifest`, `pre_test_report`, and assertion traceability under the PRE profile in `tester.md`, which defines the observation set and classification rules.

`baseline_ready` confirms only that the manifest, artifacts, and observation classification are usable by implementation. It does not assert behavior correctness, does not raise final coverage counters, and creates no evidence reusable for `tests_passed`. `planned_missing_contract` is a readiness classification, not a compile pass.

Persisted additions (additive; `runtime_schema_version` stays `1`; slot paths follow `.agents/orchestration/runtime/<workflow_id>-<kind>.<ext>`):

```yaml
workflow_definition_version: 3
testing:
  pre_implementation:
    status: not_started | baseline_ready | blocked | legacy_not_run
    source_state: null | implementation | remediation
  design_budget:                  # cumulative across cycles
    estimate_minutes: null
    used_minutes: 0
    batches_used: 0
    expansions: []                # {cycle, reason, revised_estimate_minutes, decided_by: orchestrator | user, ref}
artifacts:
  pre_test_execution_plan: null   # <workflow_id>-pre-test-execution.json
  base_spec_test_manifest: null   # <workflow_id>-base-spec-manifest.json
  pre_test_report: null           # <workflow_id>-pre-test-report.md
```

- `pre_test_execution_plan` (JSON): `workflow_id`, `workflow_name`, `verification_plan_ref`, `source_state`, `source_snapshot_ref` (`<workflow_id>-pre-baseline.json`, array of `{path, sha256}`), `obligations[] {requirement_or_case_ids, expected_result, existing_check, artifact_action}`, `existing_checks[]` (shape of `verification_handoff.existing_checks`), `zero_obligation_rationale`, `constraints[]`.
- `base_spec_test_manifest` (JSON): `workflow_id`, `verification_plan_ref`, `source_snapshot_ref`, `zero_obligation_rationale`, `entries[] {artifact_id, requirement_or_case_ids, path, command, cwd, surface, expected_result, assertion_refs[], spec_ref}`.
- `pre_test_report` (Markdown with fenced YAML `context_preflight:` then `pre_test_report:`): `status` (`ready` | `failed` | `blocked`), `pre_test_execution_plan_ref`, `manifest_ref`, `source_snapshot_ref`, `observations[] {artifact_id, requirement_or_case_ids, observation, reason, diagnostic, command, exit_code, evidence_refs}`, `artifact_changes[] {path, action, reason}`, `blockers[] {classification, detail, evidence_ref}` using the existing tester failure classes.
- `verification_plan` adds optional `zero_obligation_rationale` (string or null).

### Implementer local feedback

During `IMPLEMENTATION`/`REMEDIATION`, `implementer` may re-run exactly the commands in the approved `base_spec_test_manifest` for red/green feedback. This is execute-only local feedback: it never edits tests, fixtures, assertions, expectations, or the manifest, and never widens the suite. Record it as `implementation_feedback[] {artifact_id, command, exit_code, result}` inside the implementation/remediation report (no separate slot); it is not final evidence and is never copied into `test_report.case_results`. Compile/build validation stays separate. A discrepancy found while coding is routed immediately to the orchestrator before any out-of-scope mutation.

### Final `TESTING` assessment and bounded design

Before dispatching `TESTING`, extend the `test_execution_plan` with `design_budget {estimate_minutes, max_batches: 1}` and `permitted_artifact_actions[] {requirement_or_case_ids, action: reuse | repair | extend | create}` beside `expansion_triggers`. The budget is a finite effort estimate for the cycle, not a test-count quota. The first post-implementation cycle fresh-runs every direct base obligation: PRE observations and `implementation_feedback` are invalid after production mutation. Later remediation cycles select by remediation delta under the normal freshness contract, and the check that detected a defect reruns after its fix.

`TESTING` performs one consolidated assessment/amendment batch by default: assess the relevant baseline against the approved spec delta, direct mandatory obligations, and selected current-delta cases; compare coverage with mapped expected outcomes; apply permitted actions once; run final verification; then report or stop for re-scope. Tester stop conditions, amendment classes, retirement rule, and report fields live in `tester.md`.

When tester returns a `gap_report`, a mandatory gap blocks completion and routes to `BLOCKED`/planning handling; an optional improvement is recorded or deferred without a pass claim. Dispatch a targeted planner only for a material decision, and ask the user only when production or verification scope exceeds existing authorization.

Redispatch carries the cumulative design budget, actual usage, and expansion history; never reset it implicitly. After each cycle add `test_report.design_budget.used_minutes` and `batches_used` to `testing.design_budget`, and record every re-scope in `expansions` before redispatch. Normal reruns of selected detecting checks are not a new design batch; runner time (`runner_seconds`) is tracked separately, and required checks are never cut to fit a design estimate.

### Definition-version resume and migration

`workflow_definition_version` pins the workflow definition a record was created under; the current version is `3` and equals each Markdown `schema_version`. Resume policy:

- Terminal records stay readable in historical/read-only mode regardless of version.
- A nonterminal record that lacks the version or carries an older one is blocked from resume until explicitly migrated; `validate_runtime_state.py --state` reports the migration requirement.
- Migration is explicit and manual: preserve approval, history, artifacts, blockers, correlation, and timestamps; set `workflow_definition_version: 3`; add the missing v3 template fields (`testing.pre_implementation`, `testing.design_budget`, the three PRE artifact slots as `null`); append exactly one history entry; run `validate_runtime_state.py --state` on the result. Re-applying it to an already migrated record changes nothing.
- Records before approval continue on the new topology; records at approval enter PRE after approval; records already in implementation, remediation, testing, or review set `testing.pre_implementation.status: legacy_not_run` and continue without a retrospective PRE report or pass. `legacy_not_run` with a non-null PRE artifact slot is invalid.

Add a migration helper only if an inventory of nonterminal runtime records shows repeated need.

## Workflow Selection

### Select `wf_quick_update`

Use this workflow as a low-ceremony delivery profile for a small, bounded update that is not a new feature and is likely to remain low risk after concise analysis.

Typical candidates include a narrow bug/regression fix, bounded configuration or mapping update, small maintenance change, behavior-preserving refactor, or similarly scoped correction.

Do not require the exact implementation target to be known before selection. `QUICK_ANALYSIS` normalizes the request, and `CONTEXT_ASSESSMENT` may dispatch `TARGETED_EXPLORATION` when planner context is incomplete. The workflow is **low-ceremony, not low-context**.

Do not use it when a new user/system capability or material public-contract, compatibility, schema/data, security, transaction/concurrency, messaging/cache/distributed-state, dependency, infrastructure/deployment, or broad cross-module risk is already known.

If eligibility stops holding during analysis, exploration, planning, or blocker resolution, finish the quick instance as `DEFERRED`, record the target standard workflow, and reuse gathered artifacts rather than restarting discovery.

This workflow does not replace `QUICK_FIX_PLANNING` inside `wf_bug_resolving`. Use the bug workflow when a defect requires normal investigation first and is only later proven localized and low risk.

### Select `wf_feature_development`

Use this workflow when the clarified request primarily requires creating or changing system behavior, including:

- A new feature or user capability.
- A feature enhancement.
- A technical change that introduces new runtime behavior, integration, schema, configuration, or operational capability.
- A UI/UX feature that requires design, planning, implementation, and review.
- A refactor that is coupled to an approved behavior or architecture change.

Do not select it merely because implementation may eventually be required. If the main purpose is correcting behavior that already has an expected contract, use `wf_bug_resolving`.

### Select `wf_bug_resolving`

Use this workflow when the clarified request states or establishes that existing behavior is wrong, including:

- A bug fix or regression.
- Actual behavior differs from expected behavior.
- An incident or defect requires code changes after evidence gathering.
- A Jira, Trello, GitHub, or similar issue describes reproduction steps and an expected result.

A suspected bug without sufficient evidence still uses this workflow, but remains in analysis or exploration until the defect and expected behavior are clear enough to plan a fix.

### Select `wf_code_review`

Use this workflow when a Git change set already exists and the primary objective is to inspect, assess, and optionally remediate it, including:

- Review staged, unstaged, committed, or untracked changes.
- Perform a pre-merge or post-implementation review.
- Re-review changes after remediation.
- Convert code-review findings into targeted fixes.

Do not select this workflow as the primary workflow for ordinary feature or bug implementation. Those workflows already contain a code-review state. Select `wf_code_review` when review itself is the entry point or main deliverable.


## Planner Output Granularity

Every workflow that dispatches `planner` must apply the canonical planning granularity contract in `.agents/agent_instructions/planner.md`.

The planner should remove **solution/design ambiguity**, not implementation-level coding discretion. Planner outputs should normally tell `implementer`:

- what behavior/outcome must change;
- where to inspect or modify (module/file/component and important symbols when verified);
- which solution/architecture decisions are already made;
- what must be preserved;
- what dependencies, sequencing, invariants, or special risks matter;
- how the result will be verified.

Do not require routine line-by-line coding instructions, full method bodies, detailed object construction, boilerplate, or pseudo-implementation merely to make a plan appear complete. Small code/pseudocode examples are appropriate only for non-obvious correctness constraints that prose cannot communicate as precisely.

Use an outcome-oriented **change map** for new/revised plans across `wf_feature_development`, both planning modes of `wf_bug_resolving`, and `wf_quick_update`. Existing artifact names remain authoritative; this is an output-granularity rule, not a runtime-schema migration.

Keep `verification_plan` precise and deterministic even when implementation guidance is compact. Implementation detail may be delegated to `implementer`; expected behavior must not be delegated to `tester`. Per-cycle execution scope is selected later by the orchestrator from the actual delta.

## Quick Update Context and Planning Profile

`wf_quick_update` shortens the path to execution by reducing planning ceremony, not by removing context acquisition or quality gates.

Ownership remains unchanged: `req_analyzer` owns normalized requirement context; `explorer` owns repository evidence when targeted exploration is required; `planner` owns `quick_execution_brief` and `verification_plan`; the orchestrator owns context-sufficiency routing, approvals, transitions, and workflow handoff.

`CONTEXT_ASSESSMENT` may skip `TARGETED_EXPLORATION` only when planner already has enough verified requirement and repository context. It must not author implementation decisions itself.

Keep `verification_plan` separate from `quick_execution_brief`. Runtime-state JSON is canonical persistence; YAML is only a compact model-facing serialization for dispatch.

Explicit user approval remains mandatory before implementation/test mutation. Analysis/exploration workspace-support writes may occur before that approval under their `workspace_write` boundary. Quick implementation follows the same compile/build -> tester verification -> code review sequence and the same remediation -> retest -> re-review loop as standard workflows.

## Bug Complexity and Planning Profile Selection

After `wf_bug_resolving` has enough evidence to describe the defect and probable change condition, first determine whether a supplied plan has been reviewed and can be reused. Route a verified reusable plan directly to `PLAN_REVIEW` only after its valid content is normalized into the four planning artifacts. Otherwise classify the planning need before dispatching a planner.

Record the decision in runtime state under:

```yaml
planning:
  complexity: simple | standard | complex
  risk_level: low | medium | high
  mode: quick_fix | full
  rationale: []
  escalation_triggers: []
  execution_profile:
    preferred_model: null
    preferred_reasoning_effort: null
    selected_agent_type: null
    fallback_agent_type: planner
```

### Choose the lightweight quick-fix path

Use `QUICK_FIX_PLANNING` for a deterministic, localized, low-risk correction such as a syntax fix, wrong assignment, incorrect mapping, simple field update, or bounded configuration change. All quick-fix eligibility guards in the workflow must pass.

Prefer:

```yaml
preferred_model: sonnet
preferred_reasoning_effort: medium
```

The output must be a concise quick-fix brief rather than an architecture-oriented implementation plan. A lightweight path still requires explicit scope approval, implementer compile/build validation, tester verification, and code review.

### Choose the full planning path

Use `FIX_PLANNING` when the issue has uncertain root cause, cross-module scope, public contract impact, compatibility risk, schema/data implications, security concerns, concurrency or transaction behavior, messaging/cache effects, infrastructure changes, or a broad blast radius.

Use the canonical full planner profile for this route.

### Runtime profile handling

Treat `execution_profile` as an orchestration preference:

1. Use a matching configured agent profile or a supported per-dispatch model/effort selection when available.
2. If the runtime cannot apply the preferred lightweight profile, use the canonical `planner` and constrain it to the quick-fix output contract.
3. Do not edit agent Markdown files during an active workflow instance merely to change a model.
4. Escalate to full planning immediately when new evidence violates a quick-fix eligibility guard.
5. Save the selected profile and rationale in runtime state and `metadata.additional_context.notes`.

## Ambiguous and Mixed Requests

Apply these rules in order:

1. Prefer the workflow that matches the user's requested outcome, not the proposed technical solution.
2. If the request contains both a feature and a bug, separate them into independent workflow instances unless one is strictly required to complete the other.
3. If existing code changes are supplied only as evidence for a bug, select `wf_bug_resolving`; if the user asks whether those changes are safe or correct, select `wf_code_review`.
4. If a review discovers a product requirement gap rather than a code defect, pause remediation and create a separate feature or bug workflow.
5. Record the selected workflow and the evidence used to choose it in runtime `metadata.additional_context.workflow_selection`.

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
8. Before resuming a persisted workflow, validate the stored instance with `validate_runtime_state.py --state <path>` or an equivalent implementation. A schema/version/semantic mismatch, including a missing or stale `workflow_definition_version` on a nonterminal record, blocks resume until explicitly migrated or repaired (see [Definition-version resume and migration](#definition-version-resume-and-migration)).
9. Do not modify the workflow definition while a workflow instance is running. Record instance-specific data only in runtime state and artifacts.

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

## Agent Dispatch Contract

For each state, provide the assigned agent with a self-contained task containing:

- Workflow ID and workflow name.
- Current state.
- State objective.
- Relevant artifact and metadata references.
- Repository/workspace root.
- Applicable project rules and skill context already discovered by the parent, as supplemental context only.
- An explicit requirement that the child independently resolves and reads its authoritative project gate before taking task actions; parent discovery does not satisfy the child's gate.
- A requirement that the child returns the `context_preflight` receipt defined by `.agents/agent_instructions/CONTEXT_GATE.md`.
- A mutation-boundary descriptor containing the role ownership class, approved scope reference when applicable, and workspace baseline reference when workspace state can change.
- Approved scope and authoritative approval evidence when the ownership class requires approved implementation/test scope. `workspace_write` analysis/exploration support does not require production approval evidence.
- Supplied-plan source, review classification, reusable scope, revision requirements, and original-plan traceability when applicable.
- Documentation and comment coverage requirements for every code-related implementation or remediation task.
- Expected output contract.
- Allowed transition events.

For `TESTING`, also provide the complete current `test_execution_plan` (or an exact accessible reference plus the selected expectations/decisions inline), the approved `verification_plan` reference, `testing_source_state`, changed files, implementation/remediation report reference, and any approved test-only findings to remediate. When semantic-selector trace exists, include it only as provenance; `selected_cases`, `excluded_cases`, and `decisions` remain the tester's execution authority.

For `PRE_IMPLEMENT_TESTING`, provide the `pre_test_execution_plan` (or an exact accessible reference plus its obligations inline), the approved `verification_plan` reference, the PRE source (`implementation` | `remediation`), and any existing checks. Do not provide implementation deltas, selector decisions, or Jev output.

Use canonical agent types from `CLAUDE.md` and `.claude/agents/*.md`.

Dispatch `code_reviewer` once per review state and require it to perform the review directly in its existing thread. It may spawn a different agent type (such as `explorer`) for supporting evidence, or return uncertain evidence to the orchestrator for an explicit `explorer` dispatch when the workflow provides that state; it must not spawn another `code_reviewer` (blocked by the recursion hook) or delegate the review judgment. In every review dispatch, instruct it to prioritize changed source code and runtime-affecting artifacts. Treat plans, handoffs, memory-bank files, and agent notes as secondary context to consult selectively unless the user explicitly requests full document review.

Do not send the full conversation when a compact state snapshot is sufficient. Preserve agent outputs in `metadata.raw_context.agent_outputs` or as referenced artifacts before compacting them into normalized workflow fields.

### Child Context Gate Invariant

Every dispatched agent is responsible for independently loading its authoritative repository instructions before task actions.

Parent discovery helps scope the task but does not satisfy the child's context gate. Each dispatch must therefore carry the repository/workspace root and explicitly require the child to perform its own gate preflight. Parent-provided project rules remain supplemental context.

Conceptually, every dispatch carries:

```yaml
context_gate:
  repository_root: <path>
  required: true
  inherit_parent_gate: false
  receipt_required: true
```

The child handoff must include the `context_preflight` receipt defined by `.agents/agent_instructions/CONTEXT_GATE.md`. A missing, incomplete, or contradictory receipt means the preflight is not verified. Do not advance workflow state until the agent completes the gate or the runtime provides equivalent verifiable gate evidence.

### Mutation Boundary Invariant

Every dispatch must declare one ownership class and whether that specific dispatch intends to mutate the workspace:

```yaml
mutation_boundary:
  ownership: read_only | workspace_write | planning_docs | review_reports | test_only | approved_production
  write_intent: none | support_artifacts | planning_docs | review_reports | test_artifacts | production
  baseline_required: true | false
  approved_scope_ref: <artifact-or-null>
  workspace_baseline_ref: <snapshot-or-null>
```

Use these ownership mappings:

- `req_analyzer`, `explorer` -> `workspace_write`.
- `thinker`, `uiux_designer` -> `read_only`.
- `planner` -> `planning_docs`.
- `code_reviewer` -> `review_reports`.
- `tester` -> `test_only`.
- `implementer` -> `approved_production`.

### Baseline capture policy

Do **not** capture a Git workspace baseline for every dispatch. Baseline capture is tied to actual write intent so read-only and return-only work does not repeatedly spawn `git status` / `git diff` processes.

Use these defaults:

- `read_only`: `write_intent: none`, `baseline_required: false`.
- `workspace_write`: default to `write_intent: none`, `baseline_required: false` when analysis/exploration can complete without workspace mutation. Set `write_intent: support_artifacts` only when the dispatch is expected to create/update scratch artifacts, normalized briefs, generated reports, or workspace-local index/cache state.
- `planning_docs`: default to `write_intent: planning_docs`, `baseline_required: true`; planning normally writes its required artifacts. Use `write_intent: none`, `baseline_required: false` only for an explicit user no-write request, recorded in the dispatch and runtime metadata.
- `review_reports`: use `write_intent: none`, `baseline_required: false` for return-only review runtimes such as the current OMP reviewer profile. Require a baseline only when an active review report will actually be persisted.
- `test_only`: `write_intent: test_artifacts`, `baseline_required: true`.
- `approved_production`: `write_intent: production`, `baseline_required: true`.

For `workspace_write` support operations that are guaranteed by the runtime/tool to stay inside isolated tool-managed cache/index state and cannot touch tracked product/test/configuration files, a Git baseline may remain `baseline_required: false`; record the isolated path/tool scope as boundary evidence instead. If that isolation cannot be established, capture the normal baseline before allowing the write.

When `baseline_required: true`, capture a baseline before dispatch that is sufficient to distinguish pre-existing user changes from agent-introduced changes. Prefer a Git status/diff snapshot plus path/content hashes for relevant modified or untracked files when practical. Do not attribute pre-existing changes to the child.

When `baseline_required: false`, **do not run Git status/diff solely for mutation-boundary capture**. Set `workspace_baseline_ref: null`. The child must honor `write_intent: none`; for an isolated support-state write, record the tool/path isolation evidence instead of a repository-wide Git snapshot.

After the child returns:

- If `baseline_required: true`, compare the post-run workspace state with the baseline and validate only the child-introduced delta.
- If `baseline_required: false`, do not perform a repository-wide post-run Git comparison solely for boundary validation. Validate the dispatch from runtime/tool evidence and the child handoff instead. Any observed write/edit, mutating shell/MCP action, changed-path report, or other mutation evidence that conflicts with `write_intent: none` is a boundary violation and must not be silently accepted.
- If a no-write dispatch discovers that mutation is required, the child must return that requirement before the first write; redispatch/resume with the appropriate `write_intent` and baseline policy rather than mutating opportunistically.

Allowed deltas when a baseline is required:

- `workspace_write`: workspace-local analysis/exploration support deltas are allowed, including tool-managed indexes/caches, scratch artifacts, normalized briefs, and generated reports. This class does not authorize production/runtime/test implementation changes, Git staging/commits, or external-system mutations unless separately assigned by a higher-priority instruction.
- `planning_docs`: only planning-document artifacts allowed by the planner contract are allowed.
- `review_reports`: only active review-report artifacts allowed by the reviewer contract are allowed.
- `test_only`: only approved tester-owned test artifacts and evidence are allowed.
- `approved_production`: only artifacts contained in the authoritative approved production scope are allowed.

If the boundary is violated, do not advance the workflow, do not silently accept the handoff, and do not automatically revert unrelated or pre-existing user work. Record the violating paths/actions and available evidence, preserve the workspace for inspection, and route to `BLOCKED` or manual resolution when the active workflow supports it.

If a dispatch with `baseline_required: true` cannot obtain a trustworthy baseline or equivalent runtime isolation evidence, mark boundary validation as `not_verified`; do not report it as passed. Treat this as a blocker when the workflow depends on verified mutation scope. A dispatch with `baseline_required: false` is not considered unverified merely because `workspace_baseline_ref` is null; its no-write/isolation contract is the applicable boundary.

Runtime hooks, sandboxes, or permission controls are defense-in-depth and do not replace the applicable boundary validation.

## Transition Evaluation

After a state completes:

1. Verify that the agent returned the required outputs.
2. Verify the `context_preflight` receipt or equivalent runtime gate evidence.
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

## Planning artifact persistence

The planning stage normally persists four separate Markdown files in the repository's established planning location. Discover the location from repository conventions and validate every resolved path stays within the workspace; do not hard-code a plan or report directory. The planner returns the four paths and the orchestrator records `artifacts.spec`, `artifacts.implementation_plan`, `artifacts.tasks`, and `artifacts.verification_plan`. The implementation plan excludes the verification-plan content, which remains a separate tester-consumable artifact. Existing workflow-specific plan keys remain aliases to `artifacts.implementation_plan`, not additional files.

Dispatch `planner` with `write_intent: planning_docs` and a captured baseline by default. Only an explicit user request for no file writes permits `write_intent: none`; the handoff must then retain the four-part content without persisted paths. For a reusable supplied plan, preserve the original reference and valid decisions, then dispatch or retain planner work sufficient to normalize it into the four artifacts before a supplied-plan route enters review. Do not add a workflow state or replace existing artifact references to do this: the existing extensible `artifacts` object carries the additional paths.

## Planning artifacts as the delivery framework

Treat the approved four artifacts as the delivery frame, while runtime state, transition guards, and approval boundaries remain authoritative. The spec's requirement IDs, goals, and settled decisions define approved scope and acceptance; the implementation plan supplies the change map, invariants, and material order; the task list supplies stable task IDs mapped to requirements, dependencies, and verification-case references; and the verification plan supplies approved expected results and checks.

Before dispatch, the main agent reads the relevant current artifacts and provides exact references, task and requirement IDs, applicable intent/constraints, and expected outputs. Select only unblocked tasks whose meaningful dependencies are satisfied, then delegate each task to its correct owner. After each handoff, update task coordination status, blockers, and evidence references. A checkbox or implementer self-report is progress evidence only: it is never completion or verification evidence by itself.

The orchestrator may maintain those coordination fields in the task artifact, but planner owns solution/specification changes. A scope, acceptance, or approved-plan change follows the existing planner and approval path. On resume, reconcile task status and artifact references with current runtime state and evidence; documents cannot bypass runtime guards. Derive the final report from spec requirement IDs matched to tasks and verification/review evidence, and never mark an open or partial requirement `completed`.
