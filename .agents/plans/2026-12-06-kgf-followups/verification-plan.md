# Knowledge guard follow-ups — verification plan

Sources: [spec](spec.md); [prior VP-008/009/010/012/013](../2026-12-06-knowledge-guard-fixes/verification-plan.md). New package cases VP-001–006; prior VP-009/012/013 retain their IDs and intent for canonical F-3 reporting. No check was run by planner.

## Execution and exact selectors

Use existing unittest, isolated temporary repositories and existing fixture conventions. No real incident access or new dependency. Tester alone changes the two test paths in the implementation plan. Main provides installed receipts; tester must not bind/prepare/arm/claim/resolve this or any real workflow.

Exact existing node IDs (module.Class.method; executable with `.agents/tests` on the import path):

- **F-2 extension:** `test_harness_admission.HarnessAdmissionTests.test_kgf_amended_schedule_prepares_added_pre_retry`. Extend this method, do not replace it with a prepare-only sibling. Its present manual amendment pointer setup must become actual publication before prepare/arm/resolve; reuse the publication pattern from `test_knowledge_activation.KgfAmendmentAndRevisionTests.test_kgf_amendment_publication_appends_pointer_and_preserves_intent`.
- **VP-009:** `test_knowledge_activation.KgfAmendmentAndRevisionTests.test_kgf_amendment_ordering_never_reorders_or_extends_budget`; also `test_knowledge_activation.ActivationTests.test_kgf_amendment_request_builder_and_eligibility_contract`.
- **VP-012:** `test_knowledge_default_activation.DefaultActivationTests.test_kgf_successful_case_protection_filters_failed_pre_and_ambiguous_mapping`; paired with `test_knowledge_activation.KgfAmendmentAndRevisionTests.test_kgf_verification_revision_diff_approval_and_protected_projection` for approved revision/projection behavior. VP-012 is not confined to activation.py; default_activation.py owns the successful/failed PRE evidence assertion.
- **VP-013:** `test_knowledge_activation.ActivationTests.test_kgf_failed_plan_receipt_refused_before_scope_access_plan_review` and `test_knowledge_activation.ActivationTests.test_kgf_failed_plan_receipt_refused_before_scope_access_remediation`.
- **Valid history / prior VP-010 regression:** `test_harness_admission.HarnessAdmissionTests.test_v22_retry_schedule_guard_live_historical_parity`; `test_knowledge_candidate_integration.CandidateIntegrationTests.test_interrupted_native_execution_recovery_and_retry` and `test_knowledge_candidate_integration.CandidateIntegrationTests.test_claimed_native_veto_recovery_and_retry` exercise historical recovery replay and accepted retained counts.

F-1 adds focused cases in `.agents/tests/test_knowledge_candidate_integration.py`, `CandidateIntegrationTests`, using existing temporary evidence/pointer conventions. Tester assigns final method IDs in PRE manifest (suggested prefix `test_kgf_followup_historical_`; not existing coverage). Invoke real `historical_stage` with otherwise-valid prior fields and pointer evidence so the two defective accesses are reached independently. One case omits boundary provenance; the other retains valid provenance but removes the matching resolution-boundary entry. Do not merely assert an upstream provenance refusal, mock the target/reject, or catch any exception as success. A compact valid counterpart must pass through frontier zero with unchanged receipt identity. No full lifecycle matrix is necessary for these local corruptions.

Cheapest command pattern from root: `python -m unittest discover -s .agents/tests -p <exact-module-filename> -k <exact-method-name> -v`; one selector per invocation, record nonzero test count. Run fresh after the final source/test mutation. Do not run the whole suite or entire candidate/default-activation modules. Set PYTHONPYCACHEPREFIX to an OS temporary directory. Source assertions/receipt observations, not command existence, determine coverage.

```yaml
verification_plan:
  objective: Diagnose malformed historical lookups and close only freshly demonstrated guard-fix followups.
  source_acceptance_criteria: [AC-001, AC-002, AC-003, AC-004, AC-005, AC-006, AC-007]
  environment:
    prerequisites: [Python unittest, Git for isolated fixtures, installed restarted OMP receipts supplied by main]
    constraints: [No real core operations by tester, no whole-suite runs, no incident access]
  cases:
    - id: VP-001
      objective: F-1 missing historical evidence fails closed rather than crashes.
      level: contract
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [historical_stage frontier and intent provenance lookup]
      risk_tags: [compatibility]
      triggers: []
      setup: [Given otherwise-valid retained boundary and receipt evidence reaching historical_stage.]
      inputs: Missing boundary intent_provenance; separately no matching resolution boundary in boundary_history.
      steps: [When historical_stage reads each malformed history, assert existing reject exception and meaningful missing-evidence diagnostic.]
      expected_result: Both reject explicitly without KeyError or StopIteration; input and persisted evidence remain unchanged; no current-schedule or fabricated-provenance fallback.
      evidence_required: [Two distinct PRE red observations, final green selectors and assertions, diagnostic text, unchanged evidence snapshots]
    - id: VP-002
      objective: F-2 amended PRE retry resolves pending end-to-end.
      level: integration
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [amendment publication through pending PRE resolution]
      risk_tags: [evidence-integrity]
      triggers: []
      setup: [Given settled pre-writer state with pending targets and exact approval adding an unused retry ID.]
      inputs: Existing VP-008 harness fixture P2 amendment with original intent and approval pins.
      steps: [Publish amendment through actual adapter, prepare and arm added ID, supply valid claim and ordinary return evidence required by fixture, resolve through actual core path outside TESTING.]
      expected_result: Added ID settles successfully while reconciliation still reports pending; no rejection for unscheduled ID; outstanding boundary and claim settle normally; original intent schedule and approval pins remain unchanged and amendment lineage is retained.
      evidence_required: [Extended existing method ID, publication outcome, prepare and arm receipts, pending resolution outcome and durable state assertions]
    - id: VP-003
      objective: Valid historical replay stays unchanged including frontier zero.
      level: regression
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [valid retained boundary replay]
      risk_tags: [compatibility]
      triggers: []
      setup: [Given valid retained provenance and matching boundary history.]
      inputs: Compact F-1 valid counterpart and listed historical parity/recovery fixtures.
      steps: [Replay valid history and compare existing expected schedule and receipt counts.]
      expected_result: Valid paths retain prior accepted identities and counts; frontier zero is accepted; existing invalid order remains refused.
      evidence_required: [Exact selectors, fresh passing assertions and nonzero counts]
    - id: VP-004
      objective: F-4 installed restart acceptance for historical TASK-008 and DEC-010.
      level: integration
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [installed OMP admission and native core lifecycle]
      risk_tags: [global-runtime]
      triggers: []
      setup: [Given this workflow runs on the user's restarted OMP and main supplies its own installed receipts.]
      inputs: Current workflow bind record plus matching settled dispatch prepare, arm, installed claim and resolve records with native session and boundary identities.
      steps: [Tester reads records and matches workflow, dispatch, boundary hashes and lifecycle order to the restarted session.]
      expected_result: Records prove installed hooks admitted and claimed a real current-workflow dispatch after restart and it resolved; no fixture, CLI-only prepare, prior-workflow log or assertion of restart substitutes for the chain. Missing or inconsistent links leave acceptance unproven.
      evidence_required: [Exact immutable refs and hashes, session/restart linkage, dispatch ID, explicit TASK-008 acceptance judgment]
    - id: VP-005
      objective: F-5 prior final report states only evidenced completion.
      level: contract
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [prior final report requirement and risk status]
      risk_tags: [evidence-integrity]
      triggers: []
      setup: [Given canonical outcomes for F-1 through F-4 and a main-owned report update afterward.]
      inputs: Prior final-report REQ-005 through REQ-007, TASK-008, process deviations and residual risks.
      steps: [Main reconciles each status and evidence reference; reviewer checks against canonical outcomes.]
      expected_result: Only demonstrated items close; absent evidence remains open with reason; historical deviations are not erased by later success.
      evidence_required: [Main report delta and evidence mapping, final review judgment]
    - id: VP-006
      objective: Narrow recovery regression from existing guard-fix test modules.
      level: regression
      mandatory: true
      selection_policy: impact_based
      freshness_policy: fresh_required
      impact_targets: [historical recovery replay and admission refusal callers]
      impact_paths: [.agents/scripts/knowledge_recovery.py, .agents/tests/test_knowledge_candidate_integration.py, .agents/tests/test_harness_admission.py]
      risk_tags: [compatibility]
      triggers: []
      setup: [Given current existing candidate integration and harness admission modules from the guard-fix delivery.]
      inputs: Listed valid-history selectors plus test_harness_admission.HarnessAdmissionTests.test_vp006_publication_refuses_changed_evidence_and_retains_state.
      steps: [Run only named recovery and refusal cases from these modules; share execution evidence with VP-003 when selected in the same final run.]
      expected_result: Valid recovery retains existing counts and admission refuses changed evidence without publication; no widened schedule authority.
      evidence_required: [Selected exact node IDs, command exit and count, source snapshot, unchanged-state assertions]
    - id: VP-009
      objective: F-3 fresh canonical prior amendment ordering case.
      level: contract
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [amendment eligibility and ordering]
      risk_tags: [approval-boundary]
      triggers: []
      setup: [Given existing prior VP-009 cases listed above.]
      inputs: Valid suffix addition and invalid writer, ordering, duplicate, used-ID and consumed-prefix variants.
      steps: [Execute both listed VP-009 selectors freshly.]
      expected_result: Valid addition preserves inputs; each invalid variant rejects its diagnosed rule; existing budgets remain unchanged.
      evidence_required: [Canonical VP-009 case_results with fresh execution, exact nodes and logs]
    - id: VP-012
      objective: F-3 fresh canonical prior successful evidence protection case.
      level: integration
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [successful versus failed PRE evidence protection]
      risk_tags: [evidence-integrity]
      triggers: []
      setup: [Given listed default-activation and activation VP revision fixtures.]
      inputs: Successful, failed-only, later-failed and ambiguous mappings plus approved revision projections.
      steps: [Execute both listed VP-012 selectors freshly.]
      expected_result: Successful case semantics remain protected despite later failure; failed-only cases can change with approval; ambiguous success refuses; exact approval and unchanged protected projections remain required.
      evidence_required: [Canonical VP-012 case_results with fresh execution, exact nodes and logs]
    - id: VP-013
      objective: F-3 fresh canonical prior failed receipt refusal case.
      level: regression
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [plan-review and remediation failed receipt consumers]
      risk_tags: [approval-boundary]
      triggers: []
      setup: [Given failed plan receipt in the two listed entrypoint fixtures.]
      inputs: Failed activation receipt without successful scope fields.
      steps: [Execute both listed VP-013 selectors freshly.]
      expected_result: Both entrypoints refuse diagnostically before keyed access, without KeyError or publication.
      evidence_required: [Canonical VP-013 case_results with fresh execution, exact nodes and logs]
  execution_order: [VP-001, VP-002, VP-003, VP-009, VP-012, VP-013, VP-006, VP-004, VP-005]
  verification_mapping:
    - pre_obligation_id: PRE-O-001
      requirement_or_case_ids: [REQ-001, AC-001, AC-002, AC-003, VP-001, VP-003]
      observable_surface: Retained historical stage verification.
      expected_result: Missing provenance or frontier rejects diagnostically; valid frontier zero and existing replay remain accepted unchanged.
      existing_check: CandidateIntegrationTests existing recovery fixtures and HarnessAdmissionTests.test_v22_retry_schedule_guard_live_historical_parity.
      coverage_gap: No focused tests reaching the two malformed historical_stage lookups independently.
      artifact_action: extend
      source_ref: spec.md REQ-001; normalized brief F-1.
    - pre_obligation_id: PRE-O-002
      requirement_or_case_ids: [REQ-002, AC-004, VP-002]
      observable_surface: Approved amendment through PRE retry settlement.
      expected_result: Added PRE ID publishes, prepares, arms and resolves with pending outside TESTING while original pins remain unchanged.
      existing_check: test_harness_admission.HarnessAdmissionTests.test_kgf_amended_schedule_prepares_added_pre_retry.
      coverage_gap: Existing test manually seeds amendment and stops after arm; real publication and resolve leg absent.
      artifact_action: extend
      source_ref: spec.md REQ-002; prior VP-008.
    - pre_obligation_id: PRE-O-003
      requirement_or_case_ids: [REQ-003, AC-005, VP-009, VP-012, VP-013]
      observable_surface: Existing amendment, evidence protection and failed receipt cases in canonical tester output.
      expected_result: Listed current tests pass freshly and each prior VP ID has canonical fresh case_results.
      existing_check: Exact VP-009/012/013 selectors listed above.
      coverage_gap: Canonical fresh evidence missing; no new test artifact needed.
      artifact_action: reuse
      source_ref: spec.md REQ-003; prior VP-009/012/013.
    - pre_obligation_id: PRE-O-004
      requirement_or_case_ids: [REQ-004, AC-006, VP-004]
      observable_surface: Installed hooks on current restarted OMP.
      expected_result: Matched current-workflow bind through resolve records prove actual post-restart installed admission and claim.
      existing_check: Current workflow native core lifecycle receipts supplied by main.
      coverage_gap: Explicit installed TASK-008 acceptance judgment missing; final judgment awaits settled dispatch.
      artifact_action: reuse
      source_ref: spec.md REQ-004; context assessment F-4.
    - pre_obligation_id: PRE-O-005
      requirement_or_case_ids: [REQ-005, AC-007, VP-005]
      observable_surface: Main-owned prior final report.
      expected_result: Completion status matches evidence and unresolved items retain reasons.
      existing_check: Prior final-report rows and final review.
      coverage_gap: Update and reconciliation depend on final F-1 through F-4 evidence, not test creation.
      artifact_action: reuse
      source_ref: spec.md REQ-005.
  non_goals: [Whole-suite runs, new test framework, tester core operations, changed DEC semantics]
  zero_obligation_rationale: null
```

PRE is sequential: core artifact work is PRE-O-001/002; PRE-O-003 reuses existing tests. PRE-O-004/005 record evidence readiness and explicit deferred final acceptance reasons, never a fabricated pass. VP-006 is POST-only impact selection. Main performs final VP-005 reconciliation after tester returns, with review before completion; this is not a tester permission to edit the report.

Final evidence must include selected_cases (including any lawful reused selection), canonical case_results, exact assertion selectors, nonzero test counts, commands, exit codes, current source/test snapshots and immutable log pointers. F-3 requires fresh execution even though artifacts are reused. Keep failures[] unresolved-only; retain historical red observations separately. Ignored runtime evidence is cited as evidence_refs, never changed_paths. Report actual test-source deltas only. Missing/skipped checks or receipt links are explicit limitations, not passes.
