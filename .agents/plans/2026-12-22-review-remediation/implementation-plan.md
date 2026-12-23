# Review remediation — implementation plan

**Goal:** enforce the same authority at admission and retained replay without rewriting history. Python core, Git receipts and Node OMP guard. [Specification](spec.md) · [Tasks](tasks.md) · [Verification](verification-plan.md). No new state fields, publishers, dependencies or workflow edges.

```json
{"planning_trace_version":1,"change_map":[
  {"id":"CHG-001","action":"modify","requirement_refs":["REQ-001","REQ-003","REQ-006"],"paths":[".agents/scripts/knowledge_execution_units.py",".agents/scripts/knowledge_transition.py",".agents/scripts/knowledge_transition_history.py"],"intent":"Enforce named scope, bind exit declarations and require current-entry exit evidence alongside verified survivor carry."},
  {"id":"CHG-002","action":"modify","requirement_refs":["REQ-002","REQ-003"],"paths":[".agents/scripts/knowledge_core.py",".agents/scripts/knowledge_projection.py"],"intent":"Date revision authority and derive affected heads from actual business uses, verified routes and corrections at the original frontier."},
  {"id":"CHG-003","action":"modify","requirement_refs":["REQ-004"],"paths":[".agents/scripts/knowledge-core-task-guard.mjs"],"intent":"Check resolved generic checkpoint operands against every registered runtime."},
  {"id":"CHG-004","action":"modify","requirement_refs":["REQ-005"],"paths":[".agents/scripts/knowledge_provenance.py"],"intent":"Rebuild direct approval packages from historical checks and compare the effective manifest with dispatch snapshots."},
  {"id":"CHG-005","action":"modify","requirement_refs":["REQ-001","REQ-002","REQ-003","REQ-004","REQ-005","REQ-006","REQ-010"],"paths":[".agents/orchestration/contracts/RUNTIME_RECOVERY_CORRECTION.md",".agents/orchestration/contracts/PLANNING_CONTRACT.md",".agents/domain/harness/core-admission.md",".agents/domain/harness/core-owner-recovery.md",".agents/domain/harness/knowledge-intent-binding.md"],"intent":"Correct recovery and carry rules and record admission, report authority, correction and direct approval invariants."},
  {"id":"CHG-006","action":"modify","requirement_refs":["REQ-009"],"paths":[".agents/scripts/check_dispatch_return.py",".agents/domain/harness/tester-report-validation.md",".agents/domain/index.md"],"intent":"Decode the PRE scalar once and register checker and tests under tester report validation."},
  {"id":"CHG-007","action":"modify","requirement_refs":["REQ-010"],"paths":[".agents/scripts/knowledge_stage_evidence.py",".agents/scripts/knowledge_core.py",".agents/scripts/knowledge_recovery.py",".agents/orchestration/contracts/RUNTIME_CONTRACT.md"],"intent":"Admit only the exact review input, enforce its identity at resolve and replay, and document the OMP sequence."},
  {"id":"CHG-008","action":"modify","requirement_refs":["REQ-001","REQ-002","REQ-003","REQ-004","REQ-005","REQ-006","REQ-009","REQ-010"],"paths":[".agents/scripts/knowledge-core-task-guard.mjs",".agents/scripts/knowledge_execution_units.py",".agents/scripts/knowledge_transition.py",".agents/scripts/knowledge_transition_history.py",".agents/scripts/knowledge_core.py",".agents/scripts/knowledge_projection.py",".agents/scripts/knowledge_provenance.py",".agents/scripts/check_dispatch_return.py",".agents/scripts/knowledge_stage_evidence.py",".agents/scripts/knowledge_recovery.py",".agents/orchestration/contracts/RUNTIME_RECOVERY_CORRECTION.md",".agents/orchestration/contracts/PLANNING_CONTRACT.md",".agents/orchestration/contracts/RUNTIME_CONTRACT.md",".agents/domain/harness/core-admission.md",".agents/domain/harness/core-owner-recovery.md",".agents/domain/harness/knowledge-intent-binding.md",".agents/domain/harness/tester-report-validation.md",".agents/domain/index.md"],"intent":"Conditional REMEDIATION only: correct accepted in-scope findings on the existing delivery surfaces, including their contract and knowledge consequences."}
]}
```

## Fresh activation

Generation 1, fresh baseline, default PRE, unprofiled, no handover. Use one knowledge writer and one earlier guard unit. A lone writer cannot opt into staged repair: `knowledge_execution_units.py:107–110,978–1013` requires a real dependency. The independent guard can settle first; the writer then documents its final policy and reconciles all knowledge. Dispatch each with its exact `execution_unit_id` and paths. Do not advance between units.

```yaml
execution_units:
  - unit_id: TASK-004
    state: IMPLEMENTATION
    role: implementer
    required: true
    dependencies: []
    change_ids: [CHG-003]
    paths: [.agents/scripts/knowledge-core-task-guard.mjs]
  - unit_id: TASK-002
    state: IMPLEMENTATION
    role: implementer
    required: true
    dependencies: [TASK-004]
    allow_dependency_revalidation: true
    change_ids: [CHG-001, CHG-002, CHG-004, CHG-005, CHG-006, CHG-007]
    paths: [.agents/scripts/knowledge_execution_units.py, .agents/scripts/knowledge_transition.py, .agents/scripts/knowledge_transition_history.py, .agents/scripts/knowledge_core.py, .agents/scripts/knowledge_projection.py, .agents/scripts/knowledge_provenance.py, .agents/scripts/check_dispatch_return.py, .agents/scripts/knowledge_stage_evidence.py, .agents/scripts/knowledge_recovery.py, .agents/orchestration/contracts/RUNTIME_RECOVERY_CORRECTION.md, .agents/orchestration/contracts/PLANNING_CONTRACT.md, .agents/orchestration/contracts/RUNTIME_CONTRACT.md, .agents/domain/harness/core-admission.md, .agents/domain/harness/core-owner-recovery.md, .agents/domain/harness/knowledge-intent-binding.md, .agents/domain/harness/tester-report-validation.md, .agents/domain/index.md]
```

Main retains this JSON via `put_evidence` and supplies its ref to `scope-plan --staging-ref` (`knowledge_staging_schedule.py:53–106`). Submit the distinct union of TASK-004 + TASK-002 as `approved_scope`, TASK-001 as `approved_verification_scope`; exactly those 24 planned paths. No separate expansion lists. Under this package use only `spec.md`, `implementation-plan.md`, `tasks.md` as `--control-path` values. Pin all four slots; `verification-plan.md` is protected, not a control or delivery path (`check_knowledge_targets.py:1357,1527–1553,1610–1617`).

```json
{"contract":"knowledge-staging-schedule/v2","writer_unit_id":"TASK-002","allowed_before_writer_units":["TASK-004"],"allowed_before_writer_checkpoints":["PRE_IMPLEMENT_TESTING"],"must_reconcile_by":"IMPLEMENTATION_EXIT"}
```

### Lifecycle at 193b545 (source analysis, not execution)

All rows require the same intent, settled effects, verified predecessors, remaining attempts/cycles and fresh evidence. Logical dispatch returns before the physical retry veto (`knowledge_core.py:686–703,798–819`). References below: S = `knowledge_staging_schedule.py`, U = `knowledge_execution_units.py`, P = `knowledge_projection.py`, T = `knowledge_transition.py`, H = `knowledge_transition_history.py`, M = `wf_bug_resolving/state-model.md`.

| Route | Admission and limits |
|---|---|
| PRE retry | Yes after `test_artifact_failure`, same checkpoint before any implementation (M:275; S:200–205,360–368). Not after a writer attempt. |
| Writer retry | Yes after settled unsuccessful writer, same unit, fresh TASK-004 receipt, no deferral (M:279; S:194–214,333–372,395–422). An accepted fresh writer cannot retry. |
| TESTING production failure | Yes from implementation only. Declare direct `failure_scope` (T:355–372; H:229–238). U:1025–1102 and S:350–359 require actual latest failed test return and reconciled receipt, matching plan, debt-free exit aggregate and accepted writer. If guard affected, repair it first then refresh writer on the new dependency; otherwise carry guard and replace writer. Never reopen debt or an earlier unit after its dependent (U:1484–1503). Zero-delta writer only on changed dependency receipts with previous accepted identity, unchanged regular files and complete pinned baseline, new compile and return (U:1115–1153,1179–1205); otherwise a real repair is necessary. `fix_ready` opens fresh TESTING. |
| Test-only retest | Yes: failed test self-loop or contained test-only findings directly to TESTING (M:285,288; P:514–518,578–603). TASK-003 owns the exact correction set as a subset; clean runs request none (`knowledge_plan_trace.py:270–280`). |
| Production/mixed findings | Yes: contained `findings_found` → default REMEDIATION (TASK-005, full declared scope, no unit ID) → `remediation_ready` → second TESTING → `tests_passed` → second CODE_REVIEW (M:287,295,281; U:1452–1469; S:369–372). P:578–603 and H:265–292 require published routes citing newer results. Further production failure from remediation or test remediation returns to REMEDIATION, not staged repair (T:355–359). |

Reservation is not a reason to edit. Phase ownership matters: without TASK-005 the trace rejects nonempty REMEDIATION even for approved implementation paths. Outside this scope, logical reapproval at REMEDIATION_APPROVAL fails `unit_staging_not_enabled` (`knowledge_activation.py:140–155`); stop for separately authorized fresh work, not a different schedule or plan path. A later PRE/preparation rewind past the writer likewise cannot cross S:360–368; the rewind fix concerns otherwise eligible graphs, not staging exemptions. Missing baseline proof with no substantive repair cannot be bypassed: stop for supported reconciliation or fresh work.

## Implementation boundaries

- **REQ-001, REQ-006:** `_pre_scope` must reject any declaration outside the combined tester approvals before comparing sorted full lists, including `[]` (`pre_unit_fields:2116–2119`). Accept only an exact validated nonempty receipt union contained in the declaration for debt remediation. Reconstruct via `_remediation_paths` and `remediation_scope` on claim, settlement and replay; no general fallback. In historical `baseline_ready` compare both `units` and `units_digest` with `b.pre_unit` before `verify_pre_rows(complete=True)` at the exit frontier. Keep default PRE unchanged and do not require a later optional skip to predate the closing arm.
- **REQ-002:** pass `reopened_work`'s cutoff to `_revision_chain`. For each contiguous successor after the verified old intent match the committed bind by retained authorization operation ID, workflow, source phase and exact intent, baseline, plan check and applicable revision decision facts (`knowledge_operations.link_result`). Match its subsequent ordinary decision publication by `transition_seqs` and `verify_retained_entry`, with exact plan, intent and direct `plan_revision_ready` or explicit `approved` route. Require strictly ordered pairs before the replay arm; live uses the committed prefix. Missing, undated, reordered or later authority cannot enable the exception. Do not redemand the original bind's date or change same-intent, no-start, spend, grant or independent admission rules.
- **REQ-003:** in `corrected_records:538–564` replace chronology with frontier-limited invalidation: target, linked settlement/delivery, business results in its original atomic group and proven stale uses. Later references are not deliveries. Preserve controls, spend, unrelated heads, debt accounting and Git. On a published `successor-rewind` verified by `verify_rewind` into IMPLEMENTATION only, let `completion_record` carry a disjoint unstaged independent survivor. In `satisfied_receipts` match the exact effective head, receipt, generation, intent, projection, scope, snapshots, dependency closure and settled debt. Any newer attempt shadows it. A withdrawn prerequisite prevents exit; replacing it invalidates dependent receipts. Do not broaden `post_repair_entry`, staged repair, migration or zero-delta authority.
- **Earlier rewind:** replacement `codebase_prepared` invalidates PRE based on the withdrawn preparation; replacement `baseline_ready` invalidates implementation based on the withdrawn PRE or preparation. In the effective route fold prove the old exit's withdrawn citation/affected aggregate, intervening verified rewind and newer accepted citation at the actual stage prefix and publication frontier. Retire only default and named heads derived from that basis. Never infer this from ordinary baseline or resume alone. Recompute affected work; existing `fix_ready`/`implementation_ready` and `tests_passed` retire older testing/review heads. Require latest accepted current-entry implementation return in `current_return` and historical exit reconstruction, including a current required contribution for unit rewinds. Use `implementation_entry` so self-loops and resumes preserve entry. No all-carried exit or retry of fresh survivors.
- **REQ-004:** `checkpointCommand` checks generic `path` and non-evidence `file` values after `checked`, using one strict inventory `runtimeDirs(root)` per qualifying call and `runtimeHit(dirs,resolved,false)` for read operands. Fail closed on inventory error. Preserve physical checks, missing proposed paths, exact state and designated same-workflow evidence, bridge-first classification, ordinary commands and child restrictions.
- **REQ-005:** in `knowledge_provenance.verify:298–365` validate the ordinary anchor of each direct chain against its checked `planning_slots`; use retained slot paths and approvals with `approved_artifacts`, not current files. Compare the direct preimage to the previous effective package and slots, derive only `advanced_manifest`, validate against new slots and each associated boundary. Distinguish implicit from explicit packages; only a genuinely absent field with sole checked implementation plan permits fallback, never null. Normalize helper failures to historical rejection. Explicit new approval starts a separate anchor; do not impose new proof on unrelated legacy ordinary history. No publication/CAS change.
- **REQ-007, REQ-008:** tester-only. Correct `RUNTIME_RECOVERY_CORRECTION.md:176,321–322` for the underlying CR-003/001 rules, align `PLANNING_CONTRACT.md:545–561` with narrow rewind carry versus existing staged POST repair. Update four capability rules, pitfalls and history links; distinguish logical vs physical retries in core admission. Preserve seven sections.
- **REQ-009:** `extract_pre_report_token` reads the entire same-line value in matching PRE fences. Reuse `knowledge_stage_evidence.yaml_scalar` (`:346–350`, `check_knowledge_targets.scalar:211–229`); compare decoded values, never a prefix. An invalid scalar or suffix invalidates the extraction even beside a valid value. Keep liveness separate from full preseal grammar. No change to JSON, sidecars or freshness.
- **REQ-010:** document under `RUNTIME_CONTRACT.md:533,1153–1160`. After actual reviewer return, retain its `result` object (not the envelope) via `put_evidence(name_hint="review-report", content=…)`. Publish the returned ref as `artifacts.review_report` via `ordinary-publish` before indexing/finalization, then pass the same pointer to `finalize-return` with original raw return and ordinary evidence. No report for incomplete review.
- Limit the exception in `verify_stage_artifact_update` to active CODE_REVIEW/code_reviewer and that slot. Require exact ignored same-workflow `<workflow>-evidence/core-input-review-report-<lowercase sha256>.json` under the runtime prefix, canonical object bytes and filename digest matching bytes. Preserve alias and physical checks. Reuse the identity check at `knowledge_core.py:1405–1412` and `knowledge_recovery.py:971–974` with original pointer and retained bytes, not today's slot. For this form require canonical bytes of the verified `payload.result` (including type distinctions); keep legacy non-core JSON/fenced reports and `verify_review_report`. No other `core-` exception. Authority still comes from the verified return, never a filename or slot.
- An unreferenced retained input grants nothing. After interruption inspect operation/slot and reuse identical bytes; after journal preparation resume the exact request, never republish the slot. Preserve candidate binding, immutable snapshots, CAS and one cycle increment (`knowledge_finalization.py:192–204,345–388`). Advisor uses the actual slot and digest (`advisor-reconciliation-enforcement.mjs:216–229`).
- **Rejected:** deriving a report inside finalization would also change candidate selection, journal construction and recovery ordering. Existing immutable host inputs already solve storage.
- **Rejected:** a dedicated publisher to the mutable allocated name needs extra host authority and collision/recovery rules. Direct main or reviewer writes violate the OMP boundary and do not solve read-only Codex.

```yaml
preparation_targets: []
no_preparation_rationale: Existing dispatch, correction, replay and guard interfaces support PRE without new surfaces or scaffold reconciliation.
```

```yaml
knowledge_bootstrap: false
knowledge_targets:
  - capability: harness.core-admission
    doc: .agents/domain/harness/core-admission.md
    operation: update
    capture_class: new_behavior
    tasks: [TASK-002]
  - capability: harness.core-owner-recovery
    doc: .agents/domain/harness/core-owner-recovery.md
    operation: update
    capture_class: new_behavior
    tasks: [TASK-002]
  - capability: harness.knowledge-intent-binding
    doc: .agents/domain/harness/knowledge-intent-binding.md
    operation: update
    capture_class: new_behavior
    tasks: [TASK-002]
  - capability: harness.tester-report-validation
    doc: .agents/domain/harness/tester-report-validation.md
    operation: update
    capture_class: new_behavior
    tasks: [TASK-002]
knowledge_registry_changes:
  - capability: harness.tester-report-validation
    doc: .agents/domain/harness/tester-report-validation.md
    operation: extend_sources
    sources: [.agents/scripts/check_dispatch_return.py, .agents/tests/test_check_dispatch_return.py]
    tasks: [TASK-002]
no_knowledge_rationale:
  - capability: unmapped
    code: no_capability
    capture_class: non_capability
    paths: [.agents/tests/test_knowledge_round2.py]
    note: Disposable atomic correction fixtures only; durable behavior belongs to core admission and recovery.
  - capability: harness.advisor-reconciliation
    code: no_behavior_change
    capture_class: mechanical
    paths: [.agents/tests/test_advisor_reconciliation_stage3.mjs]
    note: Exercise the existing exact report pointer and digest rule with the host filename; no advisor policy change.
```

After integration and settlement restart OMP from the repository root before TESTING, including after later host edits. Until restart avoid nested runtime operands (CR-004), quote-free PRE tokens only; do not rely on automated review persistence. CR-001/006 need named PRE, CR-002/005 changed authority, CR-003 correction; none is needed on the normal path. CR-007/008 are evidence gaps. Do not mix host versions or rely on a fix to authorize its own delivery. On incompatibility preserve evidence and reconcile; roll back only by approved coherent Git disposition or fix forward.
