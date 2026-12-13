# Workflow Testing Contract

This is a mandatory workflow contract. The orchestrator must read and apply it when the condition in `ORCHESTRATOR.md` requires it. It is canonical active guidance; the backup archive is never a validator input.

Conditional appendices sit beside this core; load one only when its loading condition in the `ORCHESTRATOR.md` loading table holds: [`TESTING_APPENDIX_PRE.md`](./TESTING_APPENDIX_PRE.md) (PRE plan, bounded PRE scope handoff, PRE micro form) and [`TESTING_APPENDIX_SCOPED_UNITTEST.md`](./TESTING_APPENDIX_SCOPED_UNITTEST.md) (scoped `unittest` execution and evidence).

## Codebase preparation stage (PREPARE_CODEBASE)

`PLAN_REVIEW --approved--> PREPARE_CODEBASE` applies only to a current approved implementation plan with valid nonempty `preparation_targets`, including explicit existing-scaffold reconciliation. Missing legacy declarations and valid empty declarations use PRE only after required cleanup is absent or complete; malformed declarations return for revision rather than silently bypassing preparation.

The implementer owns this approved-production, baseline-required stage. A neutral scaffold must be valid for its type, non-null/constructor invariants, and declared PRE usage; it must not invent business behavior, use null merely to compile, or manufacture an expected-red runtime failure. The canonical `<workflow_id>-evidence/codebase-preparation.json` records current plan identity, entries, gaps, zero-entry rationale, and executed compile evidence. Every target is accounted for by an entry, gap, or approved completed reconciliation disposition.

Only a valid current-revision manifest narrows `planned_missing_contract` to declared gaps. Partial or zero-entry preparation may proceed when each obligation has valid readiness and current compile evidence; runtime errors are failures/blockers, never expected-red. Replanning preserves ownership/history: cleanup or replacement requires revised approved scope and fresh baseline, manifest, and PRE snapshots. Per-dispatch handoffs retain only their actual delta; the orchestrator derives aggregate workflow context from the trustworthy pre-preparation baseline and accepted reports, excluding preexisting/interleaved user work and net reversions.

## Testing Strategy Contract

For every workflow path that mutates production code, separate **verification intent** from **per-cycle execution scope**:

- The approved plan or approved compact execution artifact must include or reference a `verification_plan` with stable case IDs, deterministic expected results, case-selection policy, impact targets, and risk/trigger metadata.
- The `verification_plan` is the approved catalog of what may need to be proven; it is not an instruction to execute every case after every small change.
- `implementer` remains accountable for diff sanity and compile/build validation. An explicitly approved delegated `worker` may supply the factual implementation delta and permitted compile/static-check evidence under the existing production handoff, but any validation gap must be resolved before final testing; neither agent creates or runs the planned behavioral test suite. The only exception is execute-only local feedback on approved baseline manifest commands (see [Two-Phase Testing Contract](#two-phase-testing-contract)).
- Immediately before every tester dispatch, the orchestrator owns a bounded **test scope assessment** using the actual delta: changed files/symbols, implementation/remediation report and factual `impact_handoff` when available, known callers/consumers/dependencies, the approved verification intent, prior test/review evidence, and material risk signals.
- The orchestrator records that decision as a `test_execution_plan`. `tester` executes that plan and returns result/cause/evidence; it does not independently broaden the regression scope.
- Initial implementation uses `PLAN_REVIEW -> PRE_IMPLEMENT_TESTING -> IMPLEMENTATION -> TESTING -> CODE_REVIEW` when preparation is not required; a valid current nonempty preparation declaration inserts `PREPARE_CODEBASE` before PRE. Accepted production/mixed findings after review follow `REMEDIATION -> TESTING -> CODE_REVIEW/RE_REVIEW`, with `REMEDIATION_APPROVAL` when scope expands. Approved test-only findings go directly to final `TESTING`; no review remediation cycle returns to PRE.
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

Scoped `unittest` execution and evidence rules (exact method IDs, the frozen runner interface, and the paired plan and evidence validation) are in `TESTING_APPENDIX_SCOPED_UNITTEST.md`.

**Draft builder:** `python .agents/scripts/build_test_execution_plan.py` may produce the deterministic part of this plan from the verification-plan projection, the changed paths, the impact handoff, the trigger evaluation, and the runner profiles declared in `.agents/runner-profiles.json`. The orchestrator resolves every `unresolved_cases` and `runner_profile_gaps` entry, adds the judgment fields the builder never emits (`scope_mode`, confidence, reuse validity, `expansion_triggers`, `design_budget`, `tier`), and then removes `draft` and the emptied `unresolved_cases`. A plan carrying `draft: true` or a nonempty `unresolved_cases` list is never dispatchable; `tester_stage.py open` refuses it. A missing or unbound runner profile is a recorded gap, never a default runner.

### Deterministic static-check reuse

Selected cases backed by an allowlisted stdlib-only repository validator and marked `reuse_if_valid` in the plan are reuse-decided by `python .agents/scripts/run_cached_check.py --root <workspace> --workflow-id <id> --command <allowlisted command>`: a same-workflow cache entry with an identical workspace content fingerprint and a passed origin verdict is valid reuse; anything else runs fresh through the same wrapper. The fingerprint covers workspace content only — never Python, dependency, or environment identity — which is why allowlist membership requires the validator to stay standard-library-only; a validator that gains external dependencies must leave the allowlist. Reuse surfaces through the existing report shape (`case_results` with `evidence_mode: reused` and `origin_evidence_ref` to the cached log); `execution.commands` still lists only fresh executions. Behavioral test suites are never cached, and this mechanism never crosses workflow instances.

Selection rules:

1. Select every `always` verification case. Selection requires a per-case `execute` or `reuse` decision; legacy/missing `freshness_policy` is `fresh_required`.
2. Select an `impact_based` case only when the actual changed target or a verified consumer/dependency intersects its declared impact surface.
3. Select a `trigger_based` case only when its approved trigger is active.
4. Prefer focused execution. Do not select an entire module/feature suite solely because the changed file belongs to that module.
5. Use broad regression only when justified by a concrete expansion trigger, such as low-confidence blast-radius analysis, a selected test exposing unexpected downstream behavior, shared/core utility changes, public contract/schema changes, security boundaries, transaction/concurrency semantics, messaging/cache/distributed-state behavior, global runtime configuration, or another verified cross-cutting risk.
6. A remediation cycle must be assessed against the **remediation delta**, previous failure/review evidence, and affected neighbors. Do not automatically replay the initial implementation's entire test scope.
7. Scope selection may narrow execution only; it must not change approved expected results. If impact analysis reveals required verification outside the approved verification scope, use the normal scope-expansion approval path instead of silently adding tests.
8. Legacy physical reuse is limited to a passed, traceable execution from the same workflow instance. The staged explicit static-check exception below requires immutable source identity and the stricter full-lineage freshness gate; it does not change the legacy cache's scope. It must point directly to the original executed evidence (never reset its timestamp, overwrite it, or form a reference cycle) and retain check identity, scope, proven expectation, result/exit/log reference, relevant input snapshot (including dirty tracked and relevant untracked files plus adds/deletes/renames), and compatible environment/toolchain/profile. Record the original-snapshot-to-current delta with safe fingerprints/references, never secret values, and check the snapshot again before accepting the gate.
9. Reuse is invalid after a relevant input/dependency/configuration change, missing/unreadable metadata or first-run origin, failed/blocked/unknown/flaky result, assertion-invalidating finding, changed expectation, `fresh_required`, or unverifiable mutable external environment. Unknown dependency/input scope requires conservative execution. A repaired failure reruns the check that detected it; an earlier pass cannot satisfy the repair. Mutable external environments default to `fresh_required` unless approved pinned state/version identity is verifiable. Invalid reuse falls back to execution within scope, or blocks when it cannot execute.

### Staged B4 typed evidence requirements (D08; writer disabled)

The approved verification Markdown may contain one closed JSON fence with the reserved declaration object:

```json
{"evidence_requirements":[
  {"phase":"PRE_IMPLEMENT_TESTING","evidence_requirement":{"artifact_slot":"pre_test_report","binding":"current_cycle","case_id":"VP-001"}},
  {"phase":"TESTING","evidence_requirement":{"artifact_slot":"test_report","binding":"current_cycle","case_id":"VP-001"}}
]}
```

A declaration is exact per phase/case; legacy plans without the reserved block remain valid. The final draft builder projects declared requirements from the original Markdown; a contradictory projection is refused. PRE obligations and selected final decisions must carry the corresponding approved requirement unchanged. Current-cycle output targets need not exist at dispatch. The orchestrator may attach a separate `historical_input` (exact `explicit_evidence` source) to a PRE obligation or final decision with `mode: execute`; this is contextual input, never a replacement for the approved requirement, fresh observation or executed result. The same immutable input may also be declared directly as an evidence requirement. Typed historical execution reuse is permitted only for the narrow staged explicit static-check path described below, with its H13 freshness and approval guards; all other typed historical inputs require fresh execution. The same-instance legacy reuse contract above remains in effect; foreign runtime aliases, report self-reference and untyped immutable reuse origins are not authorized. No migration, automatic cross-instance reuse, pass carry-forward or plan rewriting.

### Batch-first final test execution (best effort)

In final `TESTING`, after scope selection and valid evidence-reuse decisions, `tester` SHOULD map the remaining `execute` cases to their approved executable checks before running commands. Prefer one runner invocation for checks with a known compatible build root/module, test runner/phase, and execution profile/isolation instead of invoking the build once per test file. Different files or selection categories alone do not require separate commands. When compatibility is uncertain or a concrete fixture, profile, or isolation conflict exists, split conservatively and briefly explain the split in the existing `test_report`; batching uncertainty alone must not block testing. Grouping never widens approved case scope or relaxes exact method-ID and evidence requirements for adopted scoped `unittest` groups.

Collect all runnable selected outcomes and assertion failures before remediation when the runner supports it; avoid per-file fix-and-rerun during initial collection. Preserve actual command exit codes, failed cases, and available logs in the canonical `test_report`. Do not default to Maven `maven.test.failure.ignore` or mask failures with `|| true`; any runner-specific continue-on-failure behavior must still report failures, incomplete checks, and the observed process status accurately. Build/compile or harness failures are not ordinary deferred assertion failures. Existing `tests_passed`, evidence freshness, and failure-routing gates remain mandatory. After remediation, regroup only the newly selected current-delta checks (including repaired defect-detecting checks), not the original batch by default.

### Semantic impact resolution (dormant)

The optional Jev semantic resolver for bounded `impact_based` ambiguity is dormant: the initial mode is `disabled`, and the complete resolver contract — pre-dispatch ordering rules, `jev_judge_batch` wiring, shared-state construction, shadow provenance rules, three-layer decision trace, and fallback handling — is archived verbatim in [`archived/SEMANTIC_SELECTOR_RESOLVER.md`](./archived/SEMANTIC_SELECTOR_RESOLVER.md). The rules that remain in force here: a `semantic_selector` trace in a `test_execution_plan` is provenance only; `selected_cases`/`decisions` stay authoritative; tester must not recompute semantic impact or call the resolver; and resolver failure falls back to the existing conservative selector without blocking `TESTING`. Shadow assessment runs only for a recorded calibration objective with an eligible bounded frontier and never removes a case the baseline would execute.

### Verification handoff and evidence routing

The orchestrator assembles `verification_handoff` inline before tester dispatch from selected approved expectations, actual delta/consumers, verified checks, gaps, decisions, constraints, and source references. References do not replace essential content; legacy missing mapping/handoff is reconstructed only from approved known facts or returned as a context gap. Tester dispatches include this handoff plus the approved verification plan, `testing_source_state`, implementation/remediation report, applicable rules/skills, and approved test-only findings.

When `semantic_selector` trace is present, it is provenance only for `tester`.
The final `selected_cases`/`decisions` remain authoritative; `tester` must not
recompute semantic impact or call the resolver independently.

Command metadata documents a check; it is not executed evidence. The shared path is upstream intent → verified existing checks → planner mapping → inline handoff; planners map approved obligations and do not produce exhaustive branch-level test recipes. Delivery has two tester phases, `PRE_IMPLEMENT_TESTING` and final `TESTING` (see [Two-Phase Testing Contract](#two-phase-testing-contract)). Conditional early tester support outside those states remains limited: feasibility is return-only; reproducer or parallel work requires approved verification scope, an explicit rationale and ownership boundary, frozen interface/expectation, and a checked source snapshot, without adding a state or changing approval. Production-surface preparation is instead the explicit implementer-owned `PREPARE_CODEBASE` state; it is never PRE evidence, and final `TESTING` fresh-runs relevant checks.

A `tests_passed` transition requires all selected required cases and triggered conditional cases to have passed current execution or valid reuse evidence. `executed`, `reused`, and `satisfied` counts remain distinct; `commands` lists only this cycle's executions. Approved cases excluded by impact assessment do not count as skipped failures when the execution plan records a concrete rationale. Missing evidence blocks review and completion.

Compile assessment is independent of behavioral test freshness. `compile_validation` records `mode: executed | reused`; reuse needs the same origin, snapshot, compatibility, and invalidation checks above, with an explicit per-cycle validity assessment rather than an inferred test policy.

Route tester failures by evidence classification:

- `production_code` -> `IMPLEMENTATION` for initial implementation or `REMEDIATION` for remediation.
- `test_artifact` -> `TESTING` with approved test-only correction scope.
- `environment_or_tooling` -> `BLOCKED`, then `resume_testing` after resolution.
- `verification_plan_gap` -> `BLOCKED`, resolve through clarification/planner as appropriate, then regenerate the execution plan before `resume_testing`.
- `unknown` -> `BLOCKED` and gather additional evidence before selecting a mutation owner.

A mutation or plan-revision route requires all current failure classifications to support that route. Mixed route ownership or unresolved classifications use the existing stage-specific BLOCKED edge and recorded blocker; do not select a mutation owner from a matching subset. PRE uses the same conservative rule. Every observed failed case requires its own classified failure diagnostic keyed by case_id. A report-level diagnostic remains valid for compile/runner failures without a corresponding observed failed case; it cannot substitute for a case diagnostic.

Do not automatically treat every failed test as a production-code defect. Preserve original failing evidence when tester-owned artifacts are corrected and rerun, and preserve the impact/exclusion rationale for each testing cycle.

## Two-Phase Testing Contract

Initial implementation has two tester-owned phases with separate evidence roles: `PRE_IMPLEMENT_TESTING` (spec-first baseline, after production and verification scope approval and before behavioral implementation) and `TESTING` (final post-implementation gate, the only source of `tests_passed`). A required `PREPARE_CODEBASE` scaffold stage precedes PRE; it is implementer-owned and never substitutes for either tester phase. Per-workflow rows, guards, and the planning/approval loops are authoritative in each `state-model.md`; this section holds the shared policy. Both tester-owned phases run under the stage-clock wall-clock SLO in [`RUNTIME_CONTRACT.md`](./RUNTIME_CONTRACT.md); the clock is advisory and never replaces any gate in this contract.

### Routing

- Initial `PLAN_REVIEW --approved-->` enters PRE before the first implementation. When a valid current nonempty `preparation_targets` declaration or required cleanup/reconciliation exists, approval first enters `PREPARE_CODEBASE`; missing legacy declarations and valid empty declarations enter PRE only when no preparation/reconciliation remains, while malformed declarations return for clarification/planning. After review, in-scope production/mixed findings go straight to `REMEDIATION`; expanded scope requires `REMEDIATION_APPROVAL --approved--> REMEDIATION`. A missing detecting check is created/extended by `tester` during final `TESTING` within approved verification scope. Test-only findings go directly to `TESTING`.
- Zero-obligation scope has no skip transition. When the approved `verification_plan` records `zero_obligation_rationale` (compile/build validation alone suffices), PRE still runs with `obligations: []`; tester returns manifest `entries: []` with that rationale and `pre_test_report.status: ready` without observations, and the orchestrator emits `baseline_ready`. `entries: []` without the rationale is `spec_or_scope_change_required`.
- On entry set `testing.pre_implementation.status: not_started` (this clears `legacy_not_run`, which is invalid alongside any non-null PRE artifact slot) together with `source_state` (`implementation` for new executions; `remediation` is historical only), before recording any PRE artifact slot, and keep `source_state` across spec loops; it selects the `baseline_ready` and `spec_or_scope_change_required` targets. Map `pre_test_report` to events: `status: ready` → `baseline_ready`; blocker class `test_artifact` → `test_artifact_failure`; `verification_plan_gap` → `spec_or_scope_change_required`; `environment_or_tooling` or `unknown` → `pre_testing_blocked`. `production_code` is not a PRE class because red is an observation. Record `testing.pre_implementation.status` (`baseline_ready` or `blocked`) accordingly.
- A PRE blocker records `execution.blocker.resume_target: PRE_IMPLEMENT_TESTING` and resumes only with `resume_pre_testing`, never `resume_testing` or `resume_remediation`.
- `plan_revision_ready` is the only way back to PRE without re-approval when no preparation or reconciliation production work remains, and its guard defines "authorization covers the delta": the delta stays inside approved production and verification scope with approved expected results and public contracts unchanged (quick adds `quick_eligibility_holds`). A revision with new scaffolds or required cleanup uses the full planning/approval route into conditional preparation. Otherwise planning uses `plan_ready`/`quick_plan_ready` to approval, and a quick update that is no longer eligible uses `escalate_to_standard`. Remediation of feature/bug/quick has no planning state, so every spec change there goes to `REMEDIATION_APPROVAL`.
- Bug `COMPLEXITY_ASSESSMENT` records `planning.mode` on every exit to planning or `PLAN_REVIEW` (including `provided_plan_ready`) so a PRE spec change returns to the matching planning state.

### PRE dispatch and report

The PRE plan build rule, the bounded PRE scope handoff with its completeness check, and the PRE micro form are in `TESTING_APPENDIX_PRE.md`.

`baseline_ready` confirms only that the manifest, artifacts, and observation classification are usable by implementation. It does not assert behavior correctness, does not raise final coverage counters, and creates no evidence reusable for `tests_passed`. `planned_missing_contract` is a readiness classification, not a compile pass.

For a preparation workflow, preserve a trustworthy workspace baseline from immediately before preparation (including relevant dirty/untracked hashes) in the evidence/boundary records. The implementation report referenced by final `test_execution_plan.source_change_ref` carries that immutable baseline reference, accepted preparation/implementation handoff references, and factual net workflow production context (adds, modifications, deletions, surviving symbols/consumers). It excludes preexisting user work and net reversions; uncertain ownership or provenance is a gap/blocker, not a verified scope. This aggregate context is for tester/reviewer selection only and never replaces a per-dispatch `impact_handoff.changed_files` or assurance `changed_paths` equality.

Persisted additions (additive; `runtime_schema_version` stays `1`). Tester-owned artifacts of one workflow live together under the evidence directory `.agents/orchestration/runtime/<workflow_id>-evidence/`; the runtime state itself stays at `.agents/orchestration/runtime/<workflow_id>.json`. Legacy flat artifacts remain readable history and are not migrated:

```yaml
workflow_definition_version: 6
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
  codebase_preparation_manifest: null # three preparation workflows only
```

- `pre_test_execution_plan` (JSON): `workflow_id`, `workflow_name`, `verification_plan_ref`, `source_state`, `source_snapshot_ref` (`<workflow_id>-evidence/pre-baseline.json`, array of `{path, sha256}`), `obligations[] {requirement_or_case_ids, expected_result, existing_check, artifact_action}`, `existing_checks[]` (shape of `verification_handoff.existing_checks`), `zero_obligation_rationale`, `constraints[]`.
- `base_spec_test_manifest` (JSON): `workflow_id`, `verification_plan_ref`, `source_snapshot_ref`, `zero_obligation_rationale`, `entries[] {artifact_id, requirement_or_case_ids, path, command, cwd, surface, expected_result, assertion_refs[], spec_ref}`.
- `pre_test_report` (Markdown with fenced YAML `context_preflight:` then `pre_test_report:`): `status` (`ready` | `failed` | `blocked`), `pre_test_execution_plan_ref`, `manifest_ref`, `source_snapshot_ref`, `observations[] {artifact_id, requirement_or_case_ids, observation, reason, diagnostic, command, exit_code, evidence_refs}`, `artifact_changes[] {path, action, reason}`, `blockers[] {classification, detail, evidence_ref}` using the existing tester failure classes.
- `codebase_preparation_manifest` (JSON): `workflow_id`, `implementation_plan_ref` with revision/content identity, `entries[] {surface_id, path, symbol, kind: file|class|method|dto|route|schema, task_ids[], signature}`, `gaps[] {surface_id, path_or_symbol, reason}`, `no_scaffold_rationale` (required when `entries` is empty), and `compile_validation_ref`. See the [illustrative manifest](../models/codebase-preparation.sample.json): its refs and digests are placeholders that must be replaced with actual workspace-relative evidence and measured hashes; its optional `reconciliation_report_ref` only locates an approved completed cleanup disposition retained in report/history and is not a new required field. A target can instead have an approved completed reconciliation disposition retained in report/history; cleanup-only targets need no surviving symbol and are not missing-contract gaps.
- `verification_plan` adds optional `zero_obligation_rationale` (string or null).

### Restricted PRE report grammar

The canonical Markdown has exactly one closed fenced `pre_test_report:` mapping; preceding prose and a separate context-preflight fence are allowed. Fields use two-space indentation, nonblank single-line plain or quoted scalars, and flat block-list mappings for observations, blockers and artifact_changes. Empty sections use `[]`; requirement/case IDs and evidence_refs use inline scalar lists. Comments and blank lines are allowed. Plain `null` or `~` is allowed only for top-level `manifest_ref` on an unsuccessful report; omit other absent optional fields. Quote scalar text containing YAML punctuation.

Reject flow mappings, nested mappings/lists inside items (including execution_summary children), block scalars, anchors, aliases, tags, plain null elsewhere, duplicate keys, multiple PRE blocks and unclosed fences. This is a restricted projection, not general YAML; malformed incident reports are never made acceptable. Preseal validation still precedes delivery snapshots or state publication.

The first offending line in document order reports `PRE report <field_path> at line <N>: <reason>`. Paths are `pre_test_report.<key>` or `pre_test_report.<section>[<zero-based-index>].<key>` (the item path when no key parses); document-level errors name `pre_test_report` and the offending fence. Lines are 1-based in the original document after removing a BOM, count CRLF as one break and include preceding prose/fences.

Semantic readiness exceptions have no grammar line number: every `not_executed` observation must state a nonblank raw/scalar reason or refuse `PRE report pre_test_report.observations[<i>].reason: not_executed requires a stated readiness exception reason`. Grammar failures retain the document-line diagnostic above. Final failure `file_refs`, `artifact_refs` and `stack_trace_ref` are exact paths: never trim; C0/DEL is `<field>[<index>]: control character U+XXXX`. A nonexistent full `path:line[:column]` with an existing regular path prefix is refused; put line locations in `probable_cause` or `log_excerpt` instead.


### Single canonical report artifact

- Each testing slot persists exactly one canonical file, in exactly one format: `codebase_preparation_manifest` JSON, `test_execution_plan` JSON, `base_spec_test_manifest` JSON, `pre_test_report` Markdown (fenced YAML), and `test_report` JSON. Never persist a second format twin of the same report (for example a Markdown copy beside the canonical JSON report).
- The canonical slot file is overwritten in place by the newest cycle, and the runtime-state slot keeps pointing at the same path. The current `test_report.failures[]` contains unresolved failures of the current cycle only. Preserve prior failures in the immutable core artifact history and original runner evidence JSON/logs, not in the current passed report or manually copied per-cycle files. Filename variants such as `cycle<N>-test-report.*`, `test-report-initial*.json`, or a `final-test-report.*` duplicate of a canonical `test-report.*` are prohibited.
- This rule governs every testing slot, in `PRE_IMPLEMENT_TESTING` and final `TESTING` alike; `test_execution_plan` persists at `<workflow_id>-evidence/test-execution.json`. The orchestrator creates the evidence directory at the first preparation or testing dispatch and persists its own slot artifacts (`pre_test_execution_plan`, `test_execution_plan`, baseline/boundary references) there; the implementer writes the preparation manifest and the tester writes tester-owned artifacts beside them.
- Evidence-directory content is limited to workflow artifacts, runner evidence, dispatch/boundary records, and fingerprints. Environment evidence is recorded as versions/fingerprints/paths inside evidence JSON — never by persisting the environment itself (no `.venv`, `node_modules`, or caches inside the evidence directory).
- Dispatch-assurance bookkeeping directories keep their own narrow contract in `SUBAGENT_DISPATCH_ARTIFACT_GUIDE.md` and stay separate from the workflow evidence directory.
- Partitioned PRE worker partials are intermediates governed by `PRE_TEST_PARTITIONER.md`, not canonical slot files; this rule neither renames nor forbids them.

Stage-return records are not report twins: the tester-owned liveness sidecar `<workflow_id>-evidence/cycle-state.json` (`{cycle_token, phase: received | scope_mapped | running | writing_report | done, updated_at}`) is a dispatch/liveness record under the dispatch/boundary-record allowance above and never mirrors report content. Every tester report carries the dispatched `cycle_token` at top level — final `test_report` JSON and `pre_test_report` fenced YAML alike — and cycle delivery is defined by token equality with `execution.dispatch_return.cycle_token` per the stage-return guard in [`RUNTIME_CONTRACT.md`](./RUNTIME_CONTRACT.md). A report carrying a superseded token is readable history and never satisfies the current cycle's return check.

### F unused-cycle abandonment

Only newly created, explicitly pinned `knowledge-core/flex-v1` deliveries gain protected
unused-cycle retirement. Creation stays disabled operationally pending the coordinated
reader/native-fence rollout in [RUNTIME_CONTRACT](./RUNTIME_CONTRACT.md#f-reader-first-tester-retirement-creation-remains-disabled-operationally).
In PRE or TESTING, use `tester_stage.py abandon` with the exact token and raw state SHA only
for an unchecked waiting cycle proven undispatched under the publication guard. A second
open requires explicit abandonment first unless the old cycle was genuinely delivered or
conclusively consumed by closed recovery. Legacy repeated-open semantics are unchanged.

Abandonment retains protected chained identity and input snapshots, removes the two open
blocks in one CAS, and returns `dispatch_authorized: false`. It creates no result or attempt
and resets no cumulative budget/counter. Reopen gets a fresh token; old envelopes, prepared
proposals and late reports are inert. After interrupted envelope publication, reconcile the
exact durable state/lock, abandon that waiting cycle and reopen; never infer no-start from
a missing envelope, report, metric or CLI error.

F may actually dispatch unreserved POST attempt 2 only after the accepted designated writer
and a genuine failed tester return under unchanged intent, approval, checked scope/plan/
controls and original verification identity. Blocked reports resolving failed qualify;
success, rejection, recovery-only or exhausted history does not. Abandonment grants no
credit and cannot launder an ineligible predecessor. Pending PRE still needs an approved
earlier ID; pending POST remains forbidden. Unsafe or uncertain activity stays held for
existing finalization/recovery, not an override. At a settled abandoned frontier, fresh actual
user cancellation or an independently genuine operational tooling blocker uses only the
existing transition routes. No tester result is fabricated. Result schemas, handoff shapes,
role write ownership and independent final verification remain unchanged.


### S raw versus effective results (disabled)

For a pinned `knowledge-core/flex-v2` instance the tester still reports raw results exactly as
above; `failed`, `blocked` and missing cases are never rewritten. Only the orchestrator-derived
effective gate may route on verified individual deferrals, and only with a current real POST
execution (`baseline_ready` always needs the actual PRE report and manifest). An unsealed failed
PRE or POST report is retained for original-role correction; a sealed report is corrected only as
an immutable successor that reproduces the sealed facts. Canonical table:
[RUNTIME_CONTRACT S section](./RUNTIME_CONTRACT.md#s-flexible-guard-profile-creation-disabled).

### Partitioned PRE integration and recovery (dormant)

Partitioned PRE integration is dormant tooling: the prepare/finalize aggregation barrier (`validate_pre_partition_aggregation.py` prepare/finalize), the canonical integrator profile, and the recovery/precedence rules live in [`PRE_TEST_PARTITIONER.md`](./PRE_TEST_PARTITIONER.md) and are not an active execution path. Single-tester PRE remains the only authorized execution; no partial worker outcome, stale sibling evidence, or aggregation result authorizes `baseline_ready` or raises final coverage.

### Implementer local feedback

During `IMPLEMENTATION`/`REMEDIATION`, `implementer` may re-run exactly the commands in the approved `base_spec_test_manifest` for red/green feedback. This is execute-only local feedback: it never edits tests, fixtures, assertions, expectations, or the manifest, and never widens the suite. Record it as `implementation_feedback[] {artifact_id, command, exit_code, result}` inside the implementation/remediation report (no separate slot); it is not final evidence and is never copied into `test_report.case_results`. Compile/build validation stays separate. A discrepancy found while coding is routed immediately to the orchestrator before any out-of-scope mutation.

Feedback is selective: run only the manifest commands relevant to the current change, not the whole manifest by default. Selecting narrows which approved commands are re-run; it never adds a command, widens a scoped group, or turns feedback into evidence.

### Final `TESTING` assessment and bounded design

Before dispatching `TESTING`, extend the `test_execution_plan` with `design_budget {estimate_minutes, max_batches: 1}` and `permitted_artifact_actions[] {requirement_or_case_ids, action: reuse | repair | extend | create}` beside `expansion_triggers`. The budget is a finite effort estimate for the cycle, not a test-count quota. For review remediation, `TESTING` first repairs/extends/creates approved detecting checks if required, then executes fresh selected verification on the remediation delta. The first post-implementation cycle fresh-runs every direct base obligation: PRE observations and `implementation_feedback` are invalid after production mutation. Later remediation cycles select by remediation delta under the normal freshness contract, and the check that detected a defect reruns after its fix.

`TESTING` performs one consolidated assessment/amendment batch by default: assess the relevant baseline against the approved spec delta, direct mandatory obligations, and selected current-delta cases; compare coverage with mapped expected outcomes; apply permitted actions once; run final verification; then report or stop for re-scope. Tester stop conditions and amendment/retirement rules live in `.agents/agent_instructions/playbooks/tester/final_testing.md`; report shape references live in `../models/`, while the core ownership and pass invariants remain in `tester.md`.

When tester returns a `gap_report`, a mandatory gap blocks completion and routes to `BLOCKED`/planning handling; an optional improvement is recorded or deferred without a pass claim. Dispatch a targeted planner only for a material decision, and ask the user only when production or verification scope exceeds existing authorization.

Redispatch carries the cumulative design budget, actual usage, and expansion history; never reset it implicitly. After each cycle add `test_report.design_budget.used_minutes` and `batches_used` to `testing.design_budget`, and record every re-scope in `expansions` before redispatch. Normal reruns of selected detecting checks are not a new design batch; runner time (`runner_seconds`) is tracked separately, and required checks are never cut to fit a design estimate.

### Micro-tier testing cycle

A `TESTING` cycle whose delta is small and bounded runs under a reduced ceremony tier so its cost matches its size. The tier is metadata in the `test_execution_plan` (`tier: micro | standard` plus `tier_rationale`); it never changes transitions, guards, approval, or the `tests_passed` evidence bar.

**Assignment (deterministic):** assign `tier: micro` when all of the following hold — changed files ≤ 2; selected direct obligations ≤ 4; no public contract, schema, or API change; no cross-cutting risk tag (shared/core utility, security boundary, transaction/concurrency, messaging/cache/distributed state, global runtime configuration); `scope_mode: focused`; no expansion trigger. Every other configuration is `tier: standard`, which is the unchanged default path. `PRE_IMPLEMENT_TESTING` uses the separate PRE tier rule below.

**PRE tier (deterministic):** assign `tier: micro` to a `pre_test_execution_plan` only when all of the following hold — no preparation ran (`preparation_targets` is empty or absent and `artifacts.codebase_preparation_manifest` is `null`); `approval.approved_scope` has 1 or 2 entries and each is an exact workspace-relative file path; the plan has 1 to 4 core obligations; every obligation's `artifact_action` is `reuse` or `extend`; and the union of `risk_tags` over the referenced verification cases is empty. PRE tier eligibility uses only the approved scope and the approved PRE obligations, never an implementation delta. Every other PRE plan is `tier: standard`; a zero-obligation plan keeps its existing rule and carries no tier. The tier shortens the PRE plan and report form only, as described by the PRE micro form in `TESTING_APPENDIX_PRE.md`, and `tester_stage.py open` rejects a `tier: micro` claim that fails this rule.

**Minimal instances:** the plan and report keep their existing shapes — a micro cycle is a documented minimal instance, not a second schema. A micro plan may keep its `decisions` inline and compact (≤ 4 entries), omit semantic trace entirely, include `scoped_execution` only when actually used, and carry a minimal `verification_handoff` (approved expectations plus the actual delta, inline). A micro report is valid with `status`, the stage-return `cycle_token`, the three references, `testing_source_state`, `execution` (commands and counts) including `runner_seconds`, a minimal `design_budget {estimate_minutes, used_minutes}`, one `case_results` entry per selected case, `failures` when present, and `conclusion`; empty or null `test_artifacts`, `artifact_changes`, `scoped_execution`, `gap_report`, and `coverage` blocks are acceptable for a micro cycle. The always-present `runner_seconds` and minimal `design_budget` keep runner-versus-wall measurement and cumulative budget accounting intact. Every per-case result, classification, and pass rule elsewhere in this contract and in `tester.md` applies unchanged.

A filled minimal instance is kept as a shape reference in [`test-report.micro.sample.yaml`](../models/test-report.micro.sample.yaml).

**Static-check reuse pre-marking:** a micro plan marks its allowlisted static checks `reuse_if_valid` so [Deterministic static-check reuse](#deterministic-static-check-reuse) applies from the first cycle, not only on retests.

**One-way escalation:** any mandatory `gap_report`, evidence of a wider blast radius, `second_batch_required`, a stage-clock SLO exceedance, or any need outside the minimal scope escalates the cycle — the orchestrator redispatches under `tier: standard` with the full profile. A tier never drops an obligation, weakens a guard, or changes approved expected results; freshness and reuse rules are identical in both tiers. The stage-clock SLO is not lowered because of a tier.

### Definition-version resume and migration

`workflow_definition_version` pins the workflow definition a record was created under; the current version is `6` and equals each Markdown `schema_version`. Runtime schema remains 1.

- Terminal records stay readable in historical/read-only mode; verify original v1, pilot/native or core evidence in its original shape, without live Git replay. Do not execute historical terminal phases or reconstruct missing receipts.
- A nonterminal record at version 5 or earlier (including code review) or without a version cannot resume under definition 6. Finish on the exact pinned old harness, or obtain separate explicit approval to restart/replan with a new workflow ID and pristine v6 template. Preserve old state, artifacts, approved decisions and actual workspace delta; the new plan must reconcile that delta. Do not merely change the version field, append a synthetic migration event, enroll an in-flight record, or invent a PRE/knowledge receipt.
- A separately designed migration requires explicit reviewed approval, exact original evidence and a verified migration procedure. There is no general v5-to-v6 migration helper. The earlier `definition_migrated` event and `workflow_definition_version: 5` rule belong to the pinned v5 harness, not to v6 activation.
- New v6 delivery requires default policy/bootstrap and durable binding even when capture is disabled; new standalone code review has no knowledge enrollment. DIRECT is unchanged. Rollback: select the prior pinned harness for new work, preserve v6 runtime and real domain docs/index, resolve or finish in-flight v6 on its pinned harness. Never silently downgrade.


### Core report delivery validation

On staged core PRE/final tester close, validate the exact canonical report bytes, current token, pinned execution plan and input evidence before sealing. Ready/passed requires existing complete success evidence and no blockers/failures. Failed/blocked reports retain classified diagnostics and available evidence, without fabricating successful observations or a missing PRE manifest. The actual result checker and resolution still validate the return event; stage-close liveness does not authorize success. Recheck report and dependency hashes under the existing state CAS, and retain report bytes in the existing content-addressed artifact store before publication. An orphan snapshot after refusal is not authority. Unprofiled and B1 records have no redelivery operation or new persisted delivery revision; the separately pinned staged B2 profile adds the following revision contract.

For the staged `knowledge-core/b2-v1` profile, each seal pins an immutable `tester-delivery/v2` record with exact report and dependency snapshots, dispatch/cycle/intent/claim and workspace digest. `activation-publish --publish-operation redeliver` accepts `report`, `supersedes` and `correction_reason` only before resolution, with native terminal and idle delegation, unchanged workspace/dependencies and mechanically equivalent whole JSON or PRE line endings. The prior candidate is superseded atomically with the active revision, and must be re-indexed before resolution. The same content is idempotent; the two-correction cap is derived across the same logical slot from immutable lineage, not a mutable counter. Semantic or execution changes require the existing fresh-dispatch/recovery path. Fresh B2 enrollment remains disabled; no automatic legacy migration.

When a B2 seal cannot be resolved, verified artifact rejection retains the expected revision plus exact observed mismatch evidence, or the exact return projection that contradicts the seal. Recovery without an ordinary result retains the sealed report as historical evidence, not as an accepted return. A later dispatch opens a fresh cycle under existing bounded retry rules. Never reuse a sealed report as evidence of new execution, a native terminal callback, or no-start.

Pinned harness uses a separate pre-delivery bounded mechanical correction protocol, not B2 redelivery. Outstanding/held `correction_boundary` blocks tester close. After a settled correction, close validates the canonical report under the original cycle token; no test result, measurement, case or evidence identity may change. A correction task must not execute tests/builds or shell/code. Context observations, immutable original/attempt snapshots and charged correction lineage are retained under the [runtime correction protocol](./RUNTIME_CONTRACT.md#harness-profile-admission-and-correction). Invalid preflight is not correctable and uncertain lifecycle/delta stays held.

### Staged explicit static-check reuse (D08/D09, writer disabled)

The reserved approved JSON declaration may include `static_reuse: [{case_id, freshness_policy: reuse_if_valid, command, expectation}]` as a JSON key beside `evidence_requirements` (same final case required). Only existing allowlisted stdlib checks are supported. Run the origin through `run_cached_check.py --evidence-case-id <case> --cycle-token <token> --json` (forces fresh execution); include the emitted `execution_witness_ref` and `log_path` in executed case evidence. A final selected reuse decision must identify exactly one explicit final source and provide nonempty `validity_assessment`. The original approved expectation, exact selected delivery, original executed witness/log, current source identity, whole strict Git workspace digest and validator fingerprint must match. Every intervening mutation must have a committed zero-delta pin and matching pre/post snapshot; unknown, failure, drift, test remediation and first post direct cases execute fresh instead. The report's reused row uses the original retained log pointer in both `origin_evidence_ref` and `evidence_refs`; it cannot cite a report as fresh execution or chain reused origins. PRE and behavioral/environment-dependent reuse remain unsupported. No automatic cross-instance cache lookup; ordinary same-instance legacy cache unchanged.
