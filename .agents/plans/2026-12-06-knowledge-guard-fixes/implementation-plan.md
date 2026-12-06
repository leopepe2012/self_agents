# Knowledge guard fixes — implementation plan

Status: proposed, awaiting user approval. [Spec and decisions](spec.md) · [Tasks](tasks.md) · [Verification plan](verification-plan.md).

Goal: implement REQ-001–REQ-010 without invalidating retained workflows or weakening ordinary mutation, approval or evidence boundaries. Architecture: retain the existing Python/Git/CAS engine; add one small shared staging-amendment module, content-control identity, and explicit VP revision evidence. No new dependency, state machine or profile.

## Verified basis

The [exploration report](../../orchestration/runtime/wf-feat-knowledge-guard-fixes-20261206-evidence/handoffs/exploration-report.md) maps current producers/readers/tests. Direct planning reads confirmed `scope_controls`, `make_scope_check`, `read_scope_check`, `verify_scope_controls`, `bind_intent`, planner `declare/register/verify_control`, activation `plan_check/bind_checked/_publish_update`, runtime operation routing, `knowledge_plan_contract.verify_plan_contract`, historical schedule comparisons and B3 immutable-extension precedent. CodeGraph has no index; bounded source reads were used instead.

Important facts: removing the staged refusal alone is insufficient: sparse baseline equality, raw dispatch delta, filtered planner index provenance, retained receipt dictionary equality and historical schedule checks are separate consumers. `knowledge_reuse_freshness.static_snapshot` is also called by `run_cached_check.py`; carry the validated control context through both callers. The previous review snapshot is an opaque hash; it cannot yield exact historical per-path differences by itself.

## Change map

| ID | Verified targets / symbols | Action and outcome | Requirements / constraints |
|---|---|---|---|
| CHG-001 | `.agents/scripts/check_knowledge_targets.py`: `scope_controls`, `make_scope_check`, `read_scope_check`, `verify_scope_controls`, `scope_matches_intent`, `direct_plan_content_only`; `.agents/scripts/knowledge_plan_controls.py`: `identity`, `declare`, `register`, `validate_control`, `verify_control`, `content_only`, `verify_prewrite`, supplied registration and recovery | Modify: implement DEC-001/002, emitting content-only new controls and versioned filtered-index declarations. Accept pre-existing nonignored untracked declaration-time controls and unchanged supplied no-write plans. Preserve old receipt shape/metadata on recomputation and old open-window provenance. | REQ-001–003; no retrospective authorship claim, HEAD-window drift or non-control-index bypass. |
| CHG-002 | `check_knowledge_targets.py`: `strict_v6_git_boundary`, baseline/delta consumers; `knowledge_core.py`: prepare/claim/resolve baseline and ordinary delta checks; `knowledge_activation.py`: bind; `knowledge_recovery.py`, `knowledge_owner_recovery.py`, `knowledge_delivery_revision.py`, `knowledge_return_correction.py`, `knowledge_return_rejection.py`: strict boundary callers; `knowledge_reuse_freshness.py`: `static_snapshot`; `run_cached_check.py`: witness capture; `impact_handoff_normalization.py`: source and mutation pin checks; `build_test_execution_plan.py`: final source check | Modify: thread exact trusted control identity through every affected strict boundary. Default remains no staged exemptions when no verified scope exists. Normalize only content-stable control candidate-membership noise in baseline comparisons and ordinary deltas. Verify pinned bytes/mode separately before excluding that noise. Do not subtract actual control mutations from a dispatch that did not authorize them. | REQ-001–003; freshness evidence remains content-based, not silently reusable after semantic changes. |
| CHG-003 | `.agents/scripts/knowledge_core.py`: `prepare`, `arm`, `claim_dispatch`, `check_dispatch_schedule` | Modify: scheduled pending membership guard is profile-independent and before baseline capture. Preserve no-schedule harness refusal and other no-schedule behavior, stage exceptions, schedule order, existing allocation/retry budgets. Claim rechecks the same effective schedule to close prepare/arm-to-spawn drift. Arm mismatch reports sorted top-level key names only. | REQ-004, REQ-008; DEC-008; no persisted allocation on prepare/arm refusal. |
| CHG-004 | New `.agents/scripts/knowledge_staging_schedule.py`; `.agents/scripts/knowledge_request_validation.py`: operation fields/build allowlist; `.agents/scripts/knowledge_runtime.py`: preflight/publish routing and live reconcile; `.agents/scripts/knowledge_activation.py`: `_publish_update`; `.agents/scripts/knowledge_core.py`: schedule consumers; `.agents/scripts/check_knowledge_targets.py`: result reconciliation/raw CLI; `.agents/scripts/knowledge_recovery.py`: `historical`, `historical_stage`; `.agents/scripts/knowledge_provenance.py`: capture/verify revision lineage | Create shared proposal/validation/effective-schedule reader; modify integrations for DEC-003/004. Publish amendment pointers under the existing state lock and CAS, use `knowledge_provenance.store` for immutable records, and keep original intent/scope evidence untouched. Validate exact approval and history frontiers at both preview and publication. Resolve each historical boundary against only prior amendments. Carry amended reservation continuity across explicit intent revisions. | REQ-005; structured operation_outcome remains supplied by existing runtime failure machinery; stale CAS or failure gives no retry authorization. |
| CHG-005 | `.agents/scripts/knowledge_plan_contract.py`: verification identity/retention/validation; `.agents/scripts/knowledge_activation.py`: `plan_check`, `bind_checked`, `bind_fragment`; `.agents/scripts/check_knowledge_targets.py`: scope admission and `bind_intent`; `.agents/scripts/knowledge_plan_controls.py`: planner slot/revision control admission; `.agents/scripts/knowledge_request_validation.py`, `.agents/scripts/knowledge_runtime.py`: revision inputs; `.agents/scripts/knowledge_provenance.py`, `.agents/scripts/knowledge_recovery.py`: retained revision checks | Modify: implement DEC-005/006. Retain original VP bytes, produce deterministic review diff, validate separate exact approval, and grant only that revision's exact VP exemption. Compare canonical protected cases/mappings using validated report/manifest lineage through existing stage-evidence readers. Preserve old receipts without new optional identity extension; refuse unsupported new revision rather than invent a legacy snapshot. | REQ-006; failed PRE alone does not lock the case; no same-approval direct revision bypass. |
| CHG-006 | `.agents/scripts/knowledge_plan_contract.py`: shared successful receipt validator; `.agents/scripts/knowledge_transition.py`: PLAN_REVIEW and remediation receipt consumers; `.agents/scripts/knowledge_activation.py`: bind input validation; `.agents/scripts/check_knowledge_targets.py`: both `revision_unreconciled_delta` sites | Modify: validate shape/outcome before dereference, then preserve exact receipt recomputation. Enrich path diagnostics without changing refusal or fabricating per-path history from a digest. | REQ-007, REQ-009; DEC-008. |
| CHG-007 | `.agents/orchestration/contracts/RUNTIME_CONTRACT.md`: control, core lifecycle, staging/retry and harness sections; `.agents/orchestration/ORCHESTRATOR.md`: core checklist; `docs/domain/harness/core-admission.md`, `docs/domain/harness/knowledge-intent-binding.md`, `docs/domain/index.md` | Modify: document approved CLI/evidence contracts and risks, correct the harness-only wording, reserve PRE retries before approval, and give a concrete result-reconcile-before-index recipe. Extend registry mappings without changing existing capability/doc identities; capture new durable behavior in the existing docs and link this planning folder. | REQ-010 and documentation of REQ-001–006; DEC-007/009/010. |

All basenames in CHG-002 are under `.agents/scripts/`. The exact lists below, not wildcard interpretation of this table, define proposed mutation scope.

## Exact planned production paths

```text
.agents/scripts/check_knowledge_targets.py
.agents/scripts/knowledge_plan_controls.py
.agents/scripts/knowledge_core.py
.agents/scripts/knowledge_activation.py
.agents/scripts/knowledge_runtime.py
.agents/scripts/knowledge_request_validation.py
.agents/scripts/knowledge_plan_contract.py
.agents/scripts/knowledge_recovery.py
.agents/scripts/knowledge_provenance.py
.agents/scripts/knowledge_transition.py
.agents/scripts/knowledge_delivery_revision.py
.agents/scripts/knowledge_return_correction.py
.agents/scripts/knowledge_return_rejection.py
.agents/scripts/knowledge_owner_recovery.py
.agents/scripts/knowledge_reuse_freshness.py
.agents/scripts/run_cached_check.py
.agents/scripts/impact_handoff_normalization.py
.agents/scripts/build_test_execution_plan.py
.agents/scripts/knowledge_staging_schedule.py
.agents/orchestration/contracts/RUNTIME_CONTRACT.md
.agents/orchestration/ORCHESTRATOR.md
docs/domain/harness/core-admission.md
docs/domain/harness/knowledge-intent-binding.md
docs/domain/index.md
```

Only `knowledge_staging_schedule.py` is a new production file. No workflow schema/template or native JavaScript guard mutation is planned: the new optional pointer lineage is validated by the shared runtime/context/historical readers; current raw-profile checks do not enumerate or reject this field. If implementation discovers a closed schema requiring more paths, return for scope revision rather than silently expanding this list.

## Exact planned verification paths

```text
.agents/tests/test_knowledge_scope.py
.agents/tests/test_knowledge_plan_controls.py
.agents/tests/test_knowledge_candidate_integration.py
.agents/tests/test_harness_admission.py
.agents/tests/test_check_knowledge_targets.py
.agents/tests/test_knowledge_default_activation.py
.agents/tests/test_knowledge_activation.py
.agents/tests/test_run_cached_check.py
.agents/tests/test_contract_validators.py
```

These are existing test files, extended/reused by tester only. Validators are existing executable checks, not additional mutation paths. Detailed obligations and commands belong exclusively to [verification-plan.md](verification-plan.md).

## Material implementation guidance and ordering

1. Reader compatibility and central identity rules precede new writers. Use retained wire discriminants and optional versioned extensions, not a wholesale plan-contract/profile version bump. New records must fail closed in unsupported old readers; current readers must keep legacy historical/in-flight evidence valid.
2. Preserve base intent/schedule equality checks against the original evidence. Apply verified amendments as an explicit overlay only where execution needs the effective schedule; never mutate the loaded base object or make a caller-supplied override authoritative. A history prefix plus previous amendment pointer prevents retroactive authorization.
3. Validate control eligibility before using it to exempt staged paths. Preserve staged non-control, unmerged/hidden index, gitlink, unborn repository, regular-file and exact-path checks. A new general helper must not change `tracked_exact` for runtime evidence or unrelated lifecycle files.
4. Keep approved control content drift distinct from index membership drift. In planner windows, explicit declared ownership permits intended content changes; outside them, the approved bytes/mode are authoritative. Retain existing HEAD-change refusal. Standalone tools with no canonical verified workflow cannot invent exemptions; a supplied workflow context must be checked by existing context/pointer readers.
5. VP diff preview and approval are two distinct facts. An approval-required preview cannot satisfy transition receipt validation. A successful receipt exposes the approved diff; bind rechecks it rather than trusting a stale digest. Keep mapping protection many-to-many and preserve failed observations as immutable history.
6. The checklist's pre-index operation is **raw result reconciliation**, not an invented `core-request-preflight core-resolve`. Supply original intent ref/hash, actual armed dispatch baseline ref/hash, exact dispatch ID and `--allow-pending` only for an eligible earlier scheduled ID outside TESTING. If an amendment exists, additionally supply the verified canonical runtime via paired schedule-state flags. The subsequent ordinary result validation, tester close, index, core resolve and commit remain mandatory. Pre-index success is neither acceptance nor permission to skip them.

### Self-hosted execution and rollout

The orchestrator will bind this reviewed schedule before PRE: `{"writer_dispatch_id":"s-impl-001","before_writer_dispatch_ids":["s-pre-tester-001","s-pre-tester-002","s-pre-tester-003"]}`. Reserving these IDs is not increasing attempt budgets; unused reservations confer no extra executions. Never need the not-yet-shipped amendment operation to run this feature's initial PRE retries.

Use one coordinated implementer delivery for coupled reader/writer changes. Python CLI guards load changes immediately, while OMP hooks need restart: do not invoke intermediate mixed-version guards, restart mid-claim, hand-edit runtime or reconstruct evidence. At a quiescent settled boundary, orchestrator verifies retained current-instance evidence with the compatible code and coordinates OMP restart/rebind under existing lifecycle rules. Reader-first packaging is required even when no native JS file changes. Rollback before new records is an ordinary source rollback; after publication, keep compatible readers until drain/release or quarantine, retaining all evidence. No enrollment activation is included.

## Preparation declaration

```yaml
preparation_targets: []
no_preparation_rationale: PRE obligations exercise existing CLI and public runtime boundaries; expected refusals expose missing behavior without importing the proposed new module, and no existing scaffold requires reconciliation.
```

## Knowledge v2 declaration

The task's disabled-policy premise was corrected: pinned policy is auto/ready, SHA-256 `367fc86a3fd220c81ff63ce1ae70cc8b45dff9f6b524c12660290f2c3c9b63b3`. Existing identities were checked against the registry and all five existing matching capability documents. Preserve existing source mappings; `extend_sources` below adds only these exact proposed paths. Schedule amendment belongs to core admission, not a new capability. Registry-only duplicate ownership is avoided where an existing row already covers a shared source.

```yaml
knowledge_bootstrap: false
knowledge_targets:
  - capability: harness.core-admission
    doc: docs/domain/harness/core-admission.md
    operation: update
    capture_class: new_behavior
    tasks: [TASK-003, TASK-004, TASK-006]
  - capability: harness.knowledge-intent-binding
    doc: docs/domain/harness/knowledge-intent-binding.md
    operation: update
    capture_class: new_behavior
    tasks: [TASK-002, TASK-005, TASK-006]
knowledge_registry_changes:
  - capability: harness.core-admission
    doc: docs/domain/harness/core-admission.md
    operation: extend_sources
    sources: [.agents/scripts/knowledge_staging_schedule.py, .agents/scripts/knowledge_request_validation.py, .agents/scripts/knowledge_provenance.py, .agents/scripts/knowledge_delivery_revision.py, .agents/scripts/knowledge_return_rejection.py, .agents/scripts/knowledge_reuse_freshness.py, .agents/scripts/run_cached_check.py, .agents/tests/test_harness_admission.py, .agents/tests/test_knowledge_default_activation.py, .agents/tests/test_run_cached_check.py, .agents/tests/test_contract_validators.py, .agents/orchestration/contracts/RUNTIME_CONTRACT.md, .agents/orchestration/ORCHESTRATOR.md]
    tasks: [TASK-006]
  - capability: harness.knowledge-intent-binding
    doc: docs/domain/harness/knowledge-intent-binding.md
    operation: extend_sources
    sources: [.agents/scripts/knowledge_plan_controls.py, .agents/scripts/knowledge_plan_contract.py, .agents/tests/test_knowledge_scope.py, .agents/tests/test_knowledge_plan_controls.py]
    tasks: [TASK-006]
no_knowledge_rationale:
  - capability: harness.core-owner-recovery
    code: docs_still_accurate
    capture_class: new_behavior
    paths: [.agents/scripts/knowledge_owner_recovery.py, .agents/scripts/knowledge_core.py, .agents/scripts/knowledge_provenance.py, .agents/scripts/knowledge_recovery.py, .agents/scripts/knowledge_request_validation.py]
    note: Owner enrollment, transfer authority and exact content restoration remain as documented; shared control identity and schedule replay changes are captured in core admission without changing owner recovery authority.
  - capability: harness.result-contract-evidence
    code: docs_still_accurate
    capture_class: new_behavior
    paths: [.agents/scripts/impact_handoff_normalization.py, .agents/scripts/build_test_execution_plan.py]
    note: Exact path transport and independent context observation remain unchanged; validated staged-control handling is captured in core admission and changes no report evidence rule.
  - capability: harness.tester-report-validation
    code: docs_still_accurate
    capture_class: mechanical
    paths: [.agents/tests/test_knowledge_activation.py]
    note: Additional activation and revision tests do not alter tester report grammar, preseal validation or successful observation semantics described by this complete existing capability.
```

Planner did not execute checks, per assignment. Orchestrator must run the v2 prospective/core plan check with **all exact production and verification paths above**, inspect the prospective source union and retain its receipt before PLAN_REVIEW; a finding returns to planning. Scoped staleness is advisory and has not been measured here. Disabled-policy or no-capability rationales are not substituted for this declaration.

## Readiness assessment / handoff

Traceable outcome: all REQ/AC IDs map through spec, tasks and verification. Actionable map: verified readers/writers and exact mutation paths are listed. Sufficient design: DEC-001–010 resolve compatibility, approval, identity, chronology, failed-PRE evidence and rollout. Behavior-first PRE: reuse/extend existing fixtures at consumer boundaries, no new test engine or helper-only obligations. Deterministic verification: separate case/mapping artifact covers every AC.

No unresolved material design/evidence blocker; proposed event `plan_ready`, subject to orchestrator-run mandatory plan checks and explicit user review of DEC-002–006/010. No test/build/validator, prospective check or staleness command was run by planner. External incident internals were not opened; B1–B4 are source-backed requested regressions, not a claim of incident recovery.
