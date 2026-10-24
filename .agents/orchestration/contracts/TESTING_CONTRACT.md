# Workflow Testing Contract

This is a mandatory workflow contract. The orchestrator must read and apply it when the condition in `ORCHESTRATOR.md` requires it. It is canonical active guidance; the backup archive is never a validator input.

## Testing Strategy Contract

For every workflow path that mutates production code, separate **verification intent** from **per-cycle execution scope**:

- The approved plan or approved compact execution artifact must include or reference a `verification_plan` with stable case IDs, deterministic expected results, case-selection policy, impact targets, and risk/trigger metadata.
- The `verification_plan` is the approved catalog of what may need to be proven; it is not an instruction to execute every case after every small change.
- `implementer` owns diff sanity checking plus compile/build validation; it does not create or run the planned behavioral test suite. The only exception is execute-only local feedback on approved baseline manifest commands (see [Two-Phase Testing Contract](#two-phase-testing-contract)).
- Immediately before every tester dispatch, the orchestrator owns a bounded **test scope assessment** using the actual delta: changed files/symbols, implementation/remediation report and factual `impact_handoff` when available, known callers/consumers/dependencies, the approved verification intent, prior test/review evidence, and material risk signals.
- The orchestrator records that decision as a `test_execution_plan`. `tester` executes that plan and returns result/cause/evidence; it does not independently broaden the regression scope.
- Initial implementation uses `PLAN_REVIEW -> PRE_IMPLEMENT_TESTING -> IMPLEMENTATION -> TESTING -> CODE_REVIEW`. Accepted production/mixed findings after review follow `REMEDIATION -> TESTING -> CODE_REVIEW/RE_REVIEW`, with `REMEDIATION_APPROVAL` when scope expands. Approved test-only findings go directly to final `TESTING`; no review remediation cycle returns to PRE.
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

  # Present when a selected obligation uses the supported scoped unittest runner.
  # `case_ids` remain verification obligations; `expected_test_ids` are executable methods.
  scoped_execution:
    version: 1
    runner: unittest
    groups:
      - id: EXEC-001
        case_ids: [VP-001]
        cwd: <workspace-relative directory>
        granularity: method
        test_source: {module: <module>, file: <workspace-relative file>}
        expected_test_ids: [<module.Class.test_method>]
        input_snapshot: {ref: <snapshot reference>, files: [{path: <path>, sha256: <sha256>}]}
        expansion_reason: <null or approved reason>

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

### Scoped unittest execution and evidence

For the supported Python `unittest` runner, the orchestrator selects verification obligations and `tester` maps every obligation marked `execute` to exact executable method IDs. A full test-file path, discovery result, wildcard, or command string never substitutes for `expected_test_ids`. Tester deduplicates the method list while preserving every obligation-to-method mapping; one method may support multiple case IDs and runs once per input snapshot, runner profile, and expectation.

Each scoped group must carry nonempty unique `case_ids`, a workspace-relative `cwd`, `granularity: method`, `test_source {module, file}`, nonempty unique `expected_test_ids`, and `input_snapshot {ref, files[{path, sha256}]}`. An intended wider class, file, or suite scope still requires the explicit collected method-ID list and a recorded `expansion_reason`; it is not a fallback to full-file execution.

Tester invokes the frozen runner interface with the plan and group ID:

```text
python .agents/scripts/run_scoped_tests.py --plan <execution-plan.json> --group <group-id> --output <evidence.json>
python .agents/scripts/validate_test_scope_selector.py --root <workspace> --execution-plan <execution-plan.json> --evidence <evidence.json>
```

The runner evidence records interface version, workflow and phase identity, group and case IDs, workspace/test-source identity, expected/resolved/executed method IDs, per-method outcomes, matching input snapshot, integer exit code, and duration. The validator requires exact planned/resolved/executed identity sets, not matching counts. For `TESTING`, every executed method must pass and exit code must be zero. For PRE, all-passed exit-zero evidence requires `pre_classification: passed`; expected-red evidence requires `pre_classification: expected_red`, `expected_red_reason: behavioral_mismatch`, at least one failed assertion outcome, and a nonzero exit code. An `error` outcome is a harness, runtime, or environment exception and never qualifies as expected-red; skipped or unclassified failing evidence is also invalid. `planned_missing_contract` remains a PRE-report readiness exception, not scoped executed evidence. Missing, extra, unresolved, skipped, mismatched-source, stale-snapshot, or incomplete scoped evidence is a gate gap, never permission to run the whole file.

For an adopted `TESTING` scoped group, evidence must also record `post_input_snapshot`, `snapshot_match: true`, and no `snapshot_error`; the post-run snapshot must establish that the executed inputs still match the planned `input_snapshot`. A no-argument `validate_test_scope_selector.py` pass validates static contract wiring only. It does not prove runner execution, scoped evidence, or satisfaction of an adopted execution gate. An adopted current-cycle plan with `interface_version: 1` and scoped groups requires the paired plan and evidence validation invocation above; absent artifact flags, plan, evidence, required snapshot fields, or a snapshot match is a gate gap.

Terminal legacy records remain preserved and read-only. An active workflow adopts scoped execution only through explicit existing metadata/history; after adoption it must not silently downgrade to legacy/static-only validation when plan or evidence is missing.

The scoped runner is tester-owned. Standalone checks that do not support this identity contract continue as separately documented commands; do not claim they have scoped unittest evidence. The persisted `test_report` references scoped evidence by `evidence_ref`; the identity sets `expected/resolved/executed_test_ids` live only in the runner evidence JSON and are not duplicated inside the report.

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

The initial operational mode is `disabled`. When the frontier is non-empty,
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

Shadow is available only for a recorded calibration objective with an eligible bounded frontier; it does not run by default. During shadow calibration, semantic resolution may record hypothetical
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

Initial implementation has two tester-owned phases with separate evidence roles: `PRE_IMPLEMENT_TESTING` (spec-first baseline, after production and verification scope approval and before mutation) and `TESTING` (final post-implementation gate, the only source of `tests_passed`). Per-workflow rows, guards, and the planning/approval loops are authoritative in each `state-model.md`; this section holds the shared policy. Both tester-owned phases run under the stage-clock wall-clock SLO in [`RUNTIME_CONTRACT.md`](./RUNTIME_CONTRACT.md); the clock is advisory and never replaces any gate in this contract.

### Routing

- Initial `PLAN_REVIEW --approved-->` enters PRE before the first implementation. After review, in-scope production/mixed findings go straight to `REMEDIATION`; expanded scope requires `REMEDIATION_APPROVAL --approved--> REMEDIATION`. A missing detecting check is created/extended by `tester` during final `TESTING` within approved verification scope. Test-only findings go directly to `TESTING`.
- Zero-obligation scope has no skip transition. When the approved `verification_plan` records `zero_obligation_rationale` (compile/build validation alone suffices), PRE still runs with `obligations: []`; tester returns manifest `entries: []` with that rationale and `pre_test_report.status: ready` without observations, and the orchestrator emits `baseline_ready`. `entries: []` without the rationale is `spec_or_scope_change_required`.
- On entry set `testing.pre_implementation.status: not_started` (this clears `legacy_not_run`, which is invalid alongside any non-null PRE artifact slot) together with `source_state` (`implementation` for new executions; `remediation` is historical only), before recording any PRE artifact slot, and keep `source_state` across spec loops; it selects the `baseline_ready` and `spec_or_scope_change_required` targets. Map `pre_test_report` to events: `status: ready` → `baseline_ready`; blocker class `test_artifact` → `test_artifact_failure`; `verification_plan_gap` → `spec_or_scope_change_required`; `environment_or_tooling` or `unknown` → `pre_testing_blocked`. `production_code` is not a PRE class because red is an observation. Record `testing.pre_implementation.status` (`baseline_ready` or `blocked`) accordingly.
- A PRE blocker records `execution.blocker.resume_target: PRE_IMPLEMENT_TESTING` and resumes only with `resume_pre_testing`, never `resume_testing` or `resume_remediation`.
- `plan_revision_ready` is the only way back to PRE without re-approval, and its guard defines "authorization covers the delta": the delta stays inside approved production and verification scope with approved expected results and public contracts unchanged (quick adds `quick_eligibility_holds`). Otherwise planning uses `plan_ready`/`quick_plan_ready` to approval, and a quick update that is no longer eligible uses `escalate_to_standard`. Remediation of feature/bug/quick has no planning state, so every spec change there goes to `REMEDIATION_APPROVAL`.
- Bug `COMPLEXITY_ASSESSMENT` records `planning.mode` on every exit to planning or `PLAN_REVIEW` (including `provided_plan_ready`) so a PRE spec change returns to the matching planning state.

### PRE dispatch and report

Build `pre_test_execution_plan` from the approved `verification_plan` and a source/test snapshot taken before implementation. This phase has no `source_change_ref`, `impact_handoff`, production delta, or POST impact semantic selector. The **orchestrator only** may optionally call Jev for *PRE partition feasibility* under [`PRE_TEST_PARTITIONER.md`](./PRE_TEST_PARTITIONER.md); it must never narrow PRE obligations and tester never invokes Jev. A two-partition candidate is not dispatch authorization. Use the executable pre/post worker guard in `validate_pre_partition_dispatch.py` and the deterministic **prepare/finalize aggregation barrier** in `validate_pre_partition_aggregation.py` as described below. Keep single-tester PRE unless isolated concurrent runtime capability and end-to-end canonical artifact handling have been independently verified against live OMP traces (see `.agents/plans/2026-10-19-pre-partition-live-pilot-runbook.md`); neither partial results nor guard success alone authorizes `baseline_ready`. With no safe partition use ordinary single-tester PRE. Tester returns `base_spec_test_manifest`, `pre_test_report`, and assertion traceability under the PRE profile in `tester.md`, which defines the observation set and classification rules.

#### Bounded PRE scope handoff (orchestrator-owned)

Before dispatch, summarize **every approved core** `verification_mapping` entry in a compact PRE handoff; preserve the original `pre_test_execution_plan.obligations` and source/test snapshot. This is dispatch guidance, not a new required runtime schema: include it inline, or as optional additive plan metadata only when supported.

- **Primary behavior:** retain stable `PRE-O-*` / approved legacy mapping identity, all requirement/case IDs, observable Given–When–Then outcome, deterministic `expected_result`, `existing_check`, `coverage_gap`, `artifact_action`, and approved spec reference. One mapping need not equal one test method/file. Missing provenance or expectation is a plan gap, not an invented target.
- **Initial targets:** reference only verified existing test/assertion paths, directly needed fixtures and public/observable interfaces; record unresolved targets as gaps, never fabricate paths or scan the whole module by default.
- **Artifact policy:** reuse → extend → create; a new test artifact needs an approved uncovered behavior and recorded coverage gap. Calling an existing service/mapper/utility is not itself a test obligation. Independently approved component contracts/defects/risks remain valid.
- **Deferred cases:** label POST-only `impact_based`/`trigger_based` cases as deferred (when known); do not use the POST impact selector, implementation delta or Jev to narrow PRE.
- **Expansion:** permit only targeted additional reads for an evidenced missing check, needed fixture/interface, approved contract ambiguity or verified dependency/risk; record reason, evidence and target in the handoff/report. New expected behavior or verification scope follows existing planner/approval routing, never ad-hoc tester expansion.
- **Stop/effort:** stop when all assigned approved obligations have traceable baseline evidence/readiness outcomes, or return a named gap/blocker when evidence, environment or the cumulative design budget prevents completion. Budget exhaustion never silently drops a mandatory obligation.

**Completeness check:** reconcile the handoff against the full approved PRE mapping (exactly once per atomic entry across partitions, including valid legacy IDs). For `obligations: []`, require the approved `zero_obligation_rationale`; do not fabricate a main case. A partitioned worker receives only its assigned obligations, while the orchestrator checks total coverage. This policy does not change partition authority, scoped-runner evidence, `baseline_ready` semantics or final `TESTING`.

`baseline_ready` confirms only that the manifest, artifacts, and observation classification are usable by implementation. It does not assert behavior correctness, does not raise final coverage counters, and creates no evidence reusable for `tests_passed`. `planned_missing_contract` is a readiness classification, not a compile pass.

Persisted additions (additive; `runtime_schema_version` stays `1`). Tester-owned artifacts of one workflow live together under the evidence directory `.agents/orchestration/runtime/<workflow_id>-evidence/`; the runtime state itself stays at `.agents/orchestration/runtime/<workflow_id>.json`. Legacy flat artifacts remain readable history and are not migrated:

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
  pre_test_execution_plan: null   # <workflow_id>-evidence/pre-test-execution.json
  base_spec_test_manifest: null   # <workflow_id>-evidence/base-spec-manifest.json
  pre_test_report: null           # <workflow_id>-evidence/pre-test-report.md
```

- `pre_test_execution_plan` (JSON): `workflow_id`, `workflow_name`, `verification_plan_ref`, `source_state`, `source_snapshot_ref` (`<workflow_id>-evidence/pre-baseline.json`, array of `{path, sha256}`), `obligations[] {requirement_or_case_ids, expected_result, existing_check, artifact_action}`, `existing_checks[]` (shape of `verification_handoff.existing_checks`), `zero_obligation_rationale`, `constraints[]`.
- `base_spec_test_manifest` (JSON): `workflow_id`, `verification_plan_ref`, `source_snapshot_ref`, `zero_obligation_rationale`, `entries[] {artifact_id, requirement_or_case_ids, path, command, cwd, surface, expected_result, assertion_refs[], spec_ref}`.
- `pre_test_report` (Markdown with fenced YAML `context_preflight:` then `pre_test_report:`): `status` (`ready` | `failed` | `blocked`), `pre_test_execution_plan_ref`, `manifest_ref`, `source_snapshot_ref`, `observations[] {artifact_id, requirement_or_case_ids, observation, reason, diagnostic, command, exit_code, evidence_refs}`, `artifact_changes[] {path, action, reason}`, `blockers[] {classification, detail, evidence_ref}` using the existing tester failure classes.
- `verification_plan` adds optional `zero_obligation_rationale` (string or null).

### Single canonical report artifact

- Each testing slot persists exactly one canonical file, in exactly one format: `test_execution_plan` JSON, `base_spec_test_manifest` JSON, `pre_test_report` Markdown (fenced YAML), and `test_report` JSON. Never persist a second format twin of the same report (for example a Markdown copy beside the canonical JSON report).
- The canonical slot file is overwritten in place by the newest cycle, and the runtime-state slot keeps pointing at the same path. A superseded failed cycle is represented inside the final `test_report.failures[]` plus its untouched runner evidence JSON and logs — never by copying the whole report to a per-cycle file. Filename variants such as `cycle<N>-test-report.*`, `test-report-initial*.json`, or a `final-test-report.*` duplicate of a canonical `test-report.*` are prohibited.
- This rule governs every testing slot, in `PRE_IMPLEMENT_TESTING` and final `TESTING` alike; `test_execution_plan` persists at `<workflow_id>-evidence/test-execution.json`. The orchestrator creates the evidence directory at the first testing dispatch and persists its own slot artifacts (`pre_test_execution_plan`, `test_execution_plan`) there; the tester writes tester-owned artifacts beside them.
- Evidence-directory content is limited to workflow artifacts, runner evidence, dispatch/boundary records, and fingerprints. Environment evidence is recorded as versions/fingerprints/paths inside evidence JSON — never by persisting the environment itself (no `.venv`, `node_modules`, or caches inside the evidence directory).
- Dispatch-assurance bookkeeping directories keep their own narrow contract in `SUBAGENT_DISPATCH_ARTIFACT_GUIDE.md` and stay separate from the workflow evidence directory.
- Partitioned PRE worker partials are intermediates governed by `PRE_TEST_PARTITIONER.md`, not canonical slot files; this rule neither renames nor forbids them.

### Partitioned PRE integration and recovery

If and only if isolated sibling tester dispatch is supported and authorized by the existing approval/mutation gates, the orchestrator calls **`validate_pre_partition_aggregation.py --mode prepare`** after both worker handoffs and Stage 3 postflight. The script accepts normalized JSON `--plan --policy --dispatch --preflight --postflight --partials`; it checks exact-once approved PRE obligation coverage, assertion/observation evidence, mutation attribution and freshness. A failed or blocked worker produces a *recovery recommendation*, never canonical readiness. Reuse a sibling's prior work only while its same-snapshot evidence remains valid; stale evidence or unresolved isolation falls back to ordinary single-tester PRE or the existing blocker/spec revision path.

A separate canonical `tester` dispatch with `profile: pre_partition_integrator` owns integrating worker test-only deltas, reconciling shared test fixtures, rerunning checks invalidated by reconciliation, and writing **one** canonical `base_spec_test_manifest` JSON and `pre_test_report` Markdown/YAML. Then the orchestrator calls **`validate_pre_partition_aggregation.py --mode finalize`** with the same inputs plus `--prepared --canonical`. Its `transition_candidate: baseline_ready` is only a check result; it never emits events. Before any transition, independently verify the persisted canonical artifacts match the validated normalized JSON projections (the script does not parse arbitrary Markdown), context preflight, checked mutation baselines and current PRE state. Atomically record **one** `baseline_ready` event only when all normal PRE guards pass; repeat attempts must detect the prior event and cannot emit again. No partial evidence raises final coverage or satisfies `tests_passed`.

**Recovery and precedence:** `verification_plan_gap` returns through existing spec/approval rules; `test_artifact` may receive a targeted tester retry with a fresh snapshot check; `environment_or_tooling` and `unknown` route to `pre_testing_blocked`. A changed scope/expected behavior requires approval; retries never silently drop obligations. Unknown/unsafe isolation or integration conflicts force sequential PRE. No workflow state/schema/version changes.

### Implementer local feedback

During `IMPLEMENTATION`/`REMEDIATION`, `implementer` may re-run exactly the commands in the approved `base_spec_test_manifest` for red/green feedback. This is execute-only local feedback: it never edits tests, fixtures, assertions, expectations, or the manifest, and never widens the suite. Record it as `implementation_feedback[] {artifact_id, command, exit_code, result}` inside the implementation/remediation report (no separate slot); it is not final evidence and is never copied into `test_report.case_results`. Compile/build validation stays separate. A discrepancy found while coding is routed immediately to the orchestrator before any out-of-scope mutation.

### Final `TESTING` assessment and bounded design

Before dispatching `TESTING`, extend the `test_execution_plan` with `design_budget {estimate_minutes, max_batches: 1}` and `permitted_artifact_actions[] {requirement_or_case_ids, action: reuse | repair | extend | create}` beside `expansion_triggers`. The budget is a finite effort estimate for the cycle, not a test-count quota. For review remediation, `TESTING` first repairs/extends/creates approved detecting checks if required, then executes fresh selected verification on the remediation delta. The first post-implementation cycle fresh-runs every direct base obligation: PRE observations and `implementation_feedback` are invalid after production mutation. Later remediation cycles select by remediation delta under the normal freshness contract, and the check that detected a defect reruns after its fix.

`TESTING` performs one consolidated assessment/amendment batch by default: assess the relevant baseline against the approved spec delta, direct mandatory obligations, and selected current-delta cases; compare coverage with mapped expected outcomes; apply permitted actions once; run final verification; then report or stop for re-scope. Tester stop conditions, amendment classes, retirement rule, and report fields live in `tester.md`.

When tester returns a `gap_report`, a mandatory gap blocks completion and routes to `BLOCKED`/planning handling; an optional improvement is recorded or deferred without a pass claim. Dispatch a targeted planner only for a material decision, and ask the user only when production or verification scope exceeds existing authorization.

Redispatch carries the cumulative design budget, actual usage, and expansion history; never reset it implicitly. After each cycle add `test_report.design_budget.used_minutes` and `batches_used` to `testing.design_budget`, and record every re-scope in `expansions` before redispatch. Normal reruns of selected detecting checks are not a new design batch; runner time (`runner_seconds`) is tracked separately, and required checks are never cut to fit a design estimate.

### Definition-version resume and migration

`workflow_definition_version` pins the workflow definition a record was created under; the current version is `3` and equals each Markdown `schema_version`. Resume policy:

- Terminal records stay readable in historical/read-only mode regardless of version.
- A nonterminal record that lacks the version or carries an older one is blocked from resume until explicitly migrated; `validate_runtime_state.py --state` reports the migration requirement.
- Migration is explicit and manual: preserve approval, history, artifacts, blockers, correlation, and timestamps; set `workflow_definition_version: 3`; add the missing v3 template fields (`testing.pre_implementation`, `testing.design_budget`, the three PRE artifact slots as `null`); append exactly one history entry; run `validate_runtime_state.py --state` on the result. Re-applying it to an already migrated record changes nothing.
- Records before approval continue on the new topology; records at initial plan approval enter PRE, whereas review remediation approval enters REMEDIATION; records already in implementation, remediation, testing, or review set `testing.pre_implementation.status: legacy_not_run` and continue without a retrospective PRE report or pass. `legacy_not_run` with a non-null PRE artifact slot is invalid.

Add a migration helper only if an inventory of nonterminal runtime records shows repeated need.
