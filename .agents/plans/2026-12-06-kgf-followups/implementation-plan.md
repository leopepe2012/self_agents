# Knowledge guard follow-ups — implementation plan

Proposed; [spec](spec.md), [tasks](tasks.md), [verification contract](verification-plan.md). Python stdlib/unittest; retain existing recovery and immutable-evidence mechanisms.

```yaml
quick_execution_brief:
  objective: Close the two historical lookup crashes and remaining guard-fix evidence gaps without changing approved semantics.
  source_context_refs: [.agents/orchestration/runtime/wf-quick-kgf-followups-20261206-evidence/handoffs/quick-update-brief.md, .agents/orchestration/runtime/wf-quick-kgf-followups-20261206-evidence/handoffs/context-assessment.md, .agents/plans/2026-12-06-knowledge-guard-fixes/implementation-plan.md]
  expected_behavior: [Malformed retained history rejects diagnostically, valid history is unchanged, amended PRE retry resolves pending, fresh evidence closes only demonstrated followups]
  change_map:
    - id: CHG-001
      requirement_refs: [REQ-001]
      target: .agents/scripts/knowledge_recovery.py
      symbols: [historical_stage]
      action: modify
      intent: [Reject missing historical frontier before schedule replay, reject missing intent_provenance before pointer lookup]
      notes: [Reuse reject diagnostics; preserve frontier zero and all valid pointer and schedule semantics]
    - id: CHG-002
      requirement_refs: [REQ-001]
      target: .agents/tests/test_knowledge_candidate_integration.py
      symbols: [CandidateIntegrationTests]
      action: modify
      intent: [Tester adds focused malformed retained-history cases using existing evidence fixture conventions]
      notes: [Exercise historical_stage itself so upstream provenance checks cannot mask either lookup]
    - id: CHG-003
      requirement_refs: [REQ-002]
      target: .agents/tests/test_harness_admission.py
      symbols: [HarnessAdmissionTests.test_kgf_amended_schedule_prepares_added_pre_retry]
      action: modify
      intent: [Tester extends existing VP-008 through real amendment publication and pending resolution]
      notes: [Do not stop at manually assigning staging_amendments and arm; retain original pin assertions]
    - id: CHG-004
      requirement_refs: [REQ-003, REQ-004, REQ-005]
      target: Existing checks and current-workflow receipts
      symbols: []
      action: inspect
      intent: [Tester produces canonical fresh evidence; main updates prior final report afterward]
      notes: [No additional implementer mutation authority]
  preserve: [DEC-001 through DEC-010, immutable provenance, original intent pins, retry budgets, historical schedule frontier semantics]
  constraints: [Only CHG-001 is production work, tests belong to tester, final report belongs to main]
  risk_check:
    level: low
    escalation_triggers: [Need for another production module, changed approval or schedule semantics]
```
```yaml
knowledge_bootstrap: false
knowledge_targets: []
knowledge_registry_changes: []
no_knowledge_rationale:
  - capability: harness.core-admission
    code: docs_still_accurate
    capture_class: legacy
    paths: [.agents/scripts/knowledge_recovery.py, .agents/tests/test_knowledge_candidate_integration.py, .agents/tests/test_harness_admission.py]
    note: Existing core-admission rules already require verified frontier replay and approved pending PRE scheduling; diagnostic hardening and missing evidence do not change those rules.
  - capability: harness.core-owner-recovery
    code: docs_still_accurate
    capture_class: legacy
    paths: [.agents/scripts/knowledge_recovery.py]
    note: Retained-history rejection does not alter owner enrollment, lineage authority or recovery permissions documented in core-owner-recovery.
```

## Scope and ordering

```yaml
planned_paths: [.agents/scripts/knowledge_recovery.py]
planned_verification_paths: [.agents/tests/test_knowledge_candidate_integration.py, .agents/tests/test_harness_admission.py]
preparation_targets: []
no_preparation_rationale: Existing callable surfaces and fixtures support PRE; no new surface or scaffold cleanup is needed.
staging_schedule:
  writer_dispatch_id: s-impl-001
  before_writer_dispatch_ids: [s-pre-tester-001, s-pre-tester-002]
```

`planned_paths` is implementer-only. Main must pass its union with `planned_verification_paths` to the scope/knowledge check, with separate role permissions. F-3 reuses unmodified activation/default-activation tests; F-4 reads runtime evidence; neither adds a write path. `.agents/plans/2026-12-06-knowledge-guard-fixes/final-report.md` is main-owned after evidence and deliberately excluded.

PRE establishes red cases before the writer. At `historical_stage` lines 594–597, replace absence-sensitive historical frontier and provenance access with explicit local `reject(...)` checks. Do not treat index zero as absence, fabricate provenance, default to a current schedule, suppress pointer integrity errors or alter valid replay. The diagnostic must identify which historical evidence is missing; exact wording is not a new public contract.

Verified fixture distinction: the existing harness VP-008 prepares and arms but manually seeds amendment pointers and never resolves. Extend it using the publication pattern in `test_knowledge_activation.KgfAmendmentAndRevisionTests.test_kgf_amendment_publication_appends_pointer_and_preserves_intent`; run actual prepare/arm/resolve and keep pending reconciliation real. Existing upstream fixture stubs are not proof of installed hooks.

Baseline captured before planning: `.agents/orchestration/runtime/wf-quick-kgf-followups-20261206-evidence/009-baseline-planner-PlannerQKF.json`, HEAD `1c28a4405e141cf2aa0b6298109628c02c1db094`. Four resolved Markdown targets are within this workspace. CodeGraph is unavailable (no index); direct reads supplied evidence. No checks were run by planner. Main owns mandatory prospective/core plan validation before review; staleness is unmeasured, advisory.

Rollout: one bounded source delivery after PRE, implementer scoped compile (temp PYTHONPYCACHEPREFIX), final tester evidence, review, then main report reconciliation. Do not restart mid-claim or operate core from tests. Missing installed receipts leave REQ-004 open rather than broadening this fix.
