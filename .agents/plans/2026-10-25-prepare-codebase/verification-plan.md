# PREPARE_CODEBASE verification plan

Approved for implementation by the current user request on 2026-10-25. This approval authorizes the reviewed scope and test work; it does not claim completion or authorize a commit.

References: [spec](spec.md), [tasks](tasks.md), [reviewed source](../2026-10-25-prepare-codebase-stage-plan.md) §6–9. Preserve VP-PREP IDs; mapping-entry PRE-O IDs identify obligations, not executable tests.

## Execution and evidence

A PRE replan shortcut (`plan_revision_ready`) may return directly to PRE only without required preparation/reconciliation; otherwise expect the existing full approval path to preparation. Directly affected global-version neighboring fixtures must be inventoried by exact file/ID and assigned by the orchestrator for bounded repair; no new/changed failure may be waived as historical.

PRE uses current workflow routing before production edits (TASK-001). Capture repository/input snapshots, existing exact test IDs and command/exit/result/reason. Author only the minimum checks for approved uncovered core outcomes. Record new behavior as expected-red only when an executed approved assertion fails; missing contracts are readiness classifications, and runtime/environment errors are gaps/blockers. PRE does not prove tests_passed.

POST scope remains orchestrator-owned from actual production delta and approved cases. TASK-004 permits one consolidated amendment batch in the five existing test modules; no helper-coverage expansion or dependency addition. Estimated test-design effort: PRE 30 minutes, POST 30 minutes; these are planning estimates, not permission to skip an obligation or reset cumulative budget. Stop and report mandatory gaps if one batch is insufficient. Compile/build checks belong to implementer; final case execution belongs to tester.

Use exact method IDs with repository scoped execution groups; never replace a selected method with file discovery. The existing-check lists below abbreviate repeated module/class prefixes after semicolons; resolve fully qualified IDs and record expected/resolved/executed sets before execution. For renamed `_version_3` → `_version_4` record the identity migration. Proposed checks below remain authoring targets, not claims that executable methods already exist.

All new/changed task tests must pass. Preexisting failure classification requires exact baseline ID + reason + valid unchanged relevant input evidence, never a total failure-count waiver; new/changed failures must be investigated/remediated. Standalone validator commands are separate evidence, never fabricated method IDs:

```bash
python .agents/scripts/validate_workflow_contracts.py
python .agents/scripts/validate_runtime_state.py
python .agents/scripts/validate_agent_contracts.py
python .agents/scripts/validate_test_scope_selector.py
```

Local harness tests prove routing/assurance and static policy presence. Declaration interpretation, scaffold execution/reconciliation and aggregate orchestration are agent policies: fixtures must not be described as a live provider run. No new orchestration automation is required. Preserve live pilot/watch-item limitation in final reporting.

```yaml
verification_plan:
  objective: Prove the reviewed conditional preparation contract, compatibility and local validator/assurance wiring without widening runtime machinery.
  source_acceptance_criteria: [REQ-001, REQ-002, REQ-003, REQ-004, REQ-005, REQ-006, REQ-007]
  environment:
    prerequisites: [Python available, repository unittest fixtures and scoped runner resolved, temporary Git fixtures supported for assurance tests]
    constraints: [No full-file discovery substitution, no production mutation by tester, no existing runtime record migration, no provider-backed pilot claim]
  cases:
    - id: VP-PREP-01
      objective: "conditional approval routing"
      level: integration
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: ["conditional approval routing"]
      risk_tags: [global-runtime, workflow-contract]
      triggers: []
      setup: [Use temporary fixtures and current approved artifacts; preserve actual workspace]
      inputs: "Approved/missing/empty/malformed declarations for each of three workflows; no required cleanup versus required cleanup."
      steps: [Resolve or author the mapped checks, exercise the stated fixture variants, assert the expected outcome and retain evidence]
      expected_result: "Given each of feature/bug/quick with explicit approval, valid nonempty scaffold or reconciliation targets routes to PREPARE_CODEBASE then PRE; missing legacy or valid empty targets routes directly to PRE only if no required reconciliation remains; malformed declaration cannot dispatch."
      evidence_required: [Exact selected method identities, matching current pre/post input snapshots, commands and exit codes, per-method outcomes, assertion or static-contract references]
    - id: VP-PREP-02
      objective: "preparation outcome and PRE readiness"
      level: contract
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: ["preparation outcome and PRE readiness"]
      risk_tags: [global-runtime, workflow-contract]
      triggers: []
      setup: [Use temporary fixtures and current approved artifacts; preserve actual workspace]
      inputs: "Full/partial/zero entries; infeasible non-null or constructor/PRE usage; stale manifest; legacy absent declaration; runtime exception and failed assertion contrasted."
      steps: [Resolve or author the mapped checks, exercise the stated fixture variants, assert the expected outcome and retain evidence]
      expected_result: "Given valid current-revision preparation, entries/gaps/completed reconciliation account every target; partial/zero-entry result with rationale and compile pass can reach PRE; preparation blocker resumes only to preparation. Only prepared current-revision missing declared targets narrow planned_missing_contract; absent preparation retains legacy readiness. Infeasible stubs record gap/blocker and runtime errors never qualify as expected-red."
      evidence_required: [Exact selected method identities, matching current pre/post input snapshots, commands and exit codes, per-method outcomes, assertion or static-contract references]
    - id: VP-PREP-03
      objective: "global version and migration compatibility"
      level: contract
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: ["global version and migration compatibility"]
      risk_tags: [global-runtime, workflow-contract]
      triggers: []
      setup: [Use temporary fixtures and current approved artifacts; preserve actual workspace]
      inputs: "All four templates; terminal/nonterminal v3 fixtures; migrated fixtures and repeated migration policy."
      steps: [Resolve or author the mapped checks, exercise the stated fixture variants, assert the expected outcome and retain evidence]
      expected_result: "Given current definitions, all four headers/templates use version 4 while runtime schema stays 1; only three have preparation enum/slot and code-review topology remains equal to baseline. Terminal legacy state is readable, unmigrated old nonterminal state fails, explicit migration preserves history/approval/artifacts/blockers and is idempotent."
      evidence_required: [Exact selected method identities, matching current pre/post input snapshots, commands and exit codes, per-method outcomes, assertion or static-contract references]
    - id: VP-PREP-04
      objective: "approved role-state dispatch"
      level: contract
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: ["approved role-state dispatch"]
      risk_tags: [global-runtime, mutation-boundary]
      triggers: []
      setup: [Use temporary fixtures and current approved artifacts; preserve actual workspace]
      inputs: "Approved implementer preparation and invalid role/approval/artifact/task variants."
      steps: [Resolve or author the mapped checks, exercise the stated fixture variants, assert the expected outcome and retain evidence]
      expected_result: "Given matching runtime/artifact/task/approval context, implementer PREPARE_CODEBASE dispatch passes; wrong role/state or absent approval/spec/task still rejects without weakening existing checks."
      evidence_required: [Exact selected method identities, matching current pre/post input snapshots, commands and exit codes, per-method outcomes, assertion or static-contract references]
    - id: VP-PREP-05
      objective: "assurance boundary and workflow impact provenance"
      level: integration
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: ["assurance boundary and workflow impact provenance"]
      risk_tags: [global-runtime, mutation-boundary]
      triggers: []
      setup: [Use temporary fixtures and current approved artifacts; preserve actual workspace]
      inputs: "Preparation-only file; implementation-only change; dirty tracked/untracked user files; reverted workflow change; forged cumulative dispatch handoff."
      steps: [Resolve or author the mapped checks, exercise the stated fixture variants, assert the expected outcome and retain evidence]
      expected_result: "Given a dirty tracked/untracked user baseline, accepted preparation creates a scaffold-only file and accepted IMPLEMENTATION leaves it unchanged while changing another production file: each handoff equals its own dispatch delta and assurance accepts; report/verification aggregate references the immutable pre-preparation baseline, includes both net production paths and excludes user changes/net reversions. Putting cumulative paths in the implementation dispatch handoff rejects."
      evidence_required: [Exact selected method identities, matching current pre/post input snapshots, commands and exit codes, per-method outcomes, assertion or static-contract references]
    - id: VP-PREP-06
      objective: "revision and cleanup ownership"
      level: integration
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: ["revision and cleanup ownership"]
      risk_tags: [global-runtime, mutation-boundary]
      triggers: []
      setup: [Use temporary fixtures and current approved artifacts; preserve actual workspace]
      inputs: "Retained/renamed/removed scaffold; user-modified file; cleanup-only revision; insufficient cleanup approval; fresh versus stale manifest/snapshot."
      steps: [Resolve or author the mapped checks, exercise the stated fixture variants, assert the expected outcome and retain evidence]
      expected_result: "Given PRE requests planning revision, retained/changed/removed scaffold ownership and revised approval scope are reconciled before mutation; unrelated user edits are preserved, unauthorized cleanup blocks. Cleanup-only retains explicit preparation target until completed approved disposition; zero-entry rationale is valid and removed surface is not a missing-contract gap. Manifest/PRE snapshots refresh while prior disposition/baseline/history references remain readable."
      evidence_required: [Exact selected method identities, matching current pre/post input snapshots, commands and exit codes, per-method outcomes, assertion or static-contract references]
    - id: VP-PREP-07
      objective: "contract invariants and scope preservation"
      level: contract
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: ["contract invariants and scope preservation"]
      risk_tags: [global-runtime, workflow-contract]
      triggers: []
      setup: [Use temporary fixtures and current approved artifacts; preserve actual workspace]
      inputs: "Current tree plus missing/invalid preparation pins, owner, artifact slot, event and forbidden bypass mutations."
      steps: [Resolve or author the mapped checks, exercise the stated fixture variants, assert the expected outcome and retain evidence]
      expected_result: "Given the coordinated change tree, pinned markers and normal gates remain valid; invalid preparation row/guard/owner/slot/event is rejected. Four standalone validators pass; stage-clock, dispatch-return, dispatch_assurance production and existing runtime records have no task delta; code-review differs only in definition metadata."
      evidence_required: [Exact selected method identities, matching current pre/post input snapshots, commands and exit codes, per-method outcomes, assertion or static-contract references]
  execution_order: [VP-PREP-01, VP-PREP-02, VP-PREP-03, VP-PREP-04, VP-PREP-05, VP-PREP-06, VP-PREP-07]
  verification_mapping:
    - pre_obligation_id: PRE-O-001
      requirement_or_case_ids: [REQ-001, VP-PREP-01]
      observable_surface: "conditional approval routing"
      expected_result: "Given each of feature/bug/quick with explicit approval, valid nonempty scaffold or reconciliation targets routes to PREPARE_CODEBASE then PRE; missing legacy or valid empty targets routes directly to PRE only if no required reconciliation remains; malformed declaration cannot dispatch."
      existing_check: "test_workflow_lifecycle_smoke.WorkflowLifecycleSmokeTests.test_feature_happy_path_reaches_completed; test_bug_full_planning_happy_path_reaches_completed; test_quick_update_direct_context_happy_path_reaches_completed"
      coverage_gap: "Conditional branches and malformed declaration policy are absent."
      artifact_action: extend
      source_ref: "spec.md requirement REQ-001"
    - pre_obligation_id: PRE-O-002
      requirement_or_case_ids: [REQ-002, VP-PREP-02]
      observable_surface: "preparation outcome and PRE readiness"
      expected_result: "Given valid current-revision preparation, entries/gaps/completed reconciliation account every target; partial/zero-entry result with rationale and compile pass can reach PRE; preparation blocker resumes only to preparation. Only prepared current-revision missing declared targets narrow planned_missing_contract; absent preparation retains legacy readiness. Infeasible stubs record gap/blocker and runtime errors never qualify as expected-red."
      existing_check: null
      coverage_gap: "No preparation manifest/readiness contract or block/resume cases."
      artifact_action: create
      source_ref: "spec.md requirement REQ-002"
    - pre_obligation_id: PRE-O-003
      requirement_or_case_ids: [REQ-003, VP-PREP-03]
      observable_surface: "global version and migration compatibility"
      expected_result: "Given current definitions, all four headers/templates use version 4 while runtime schema stays 1; only three have preparation enum/slot and code-review topology remains equal to baseline. Terminal legacy state is readable, unmigrated old nonterminal state fails, explicit migration preserves history/approval/artifacts/blockers and is idempotent."
      existing_check: "test_runtime_state_schema.PreImplementTestingSchemaTests.test_vp001_all_templates_have_workflow_definition_version_3; test_vp009a_terminal_legacy_record_without_definition_version_is_valid; test_vp009d_migrated_record_validates_and_preserves_fields"
      coverage_gap: "Version 4/all-workflow migration and preparation slot/enum assertions need extension."
      artifact_action: extend
      source_ref: "spec.md requirement REQ-003"
    - pre_obligation_id: PRE-O-004
      requirement_or_case_ids: [REQ-004, VP-PREP-04]
      observable_surface: "approved role-state dispatch"
      expected_result: "Given matching runtime/artifact/task/approval context, implementer PREPARE_CODEBASE dispatch passes; wrong role/state or absent approval/spec/task still rejects without weakening existing checks."
      existing_check: "test_validate_subagent_dispatch.DispatchTests.test_valid_implementer; test_wrong_role_state; test_approval_missing; test_missing_spec; test_unknown_task"
      coverage_gap: "PREPARE_CODEBASE implementer role-state pairing is currently rejected."
      artifact_action: extend
      source_ref: "spec.md requirement REQ-004"
    - pre_obligation_id: PRE-O-005
      requirement_or_case_ids: [REQ-005, VP-PREP-05]
      observable_surface: "assurance boundary and workflow impact provenance"
      expected_result: "Given a dirty tracked/untracked user baseline, accepted preparation creates a scaffold-only file and accepted IMPLEMENTATION leaves it unchanged while changing another production file: each handoff equals its own dispatch delta and assurance accepts; report/verification aggregate references the immutable pre-preparation baseline, includes both net production paths and excludes user changes/net reversions. Putting cumulative paths in the implementation dispatch handoff rejects."
      existing_check: "test_dispatch_assurance.AssuranceTests.test_postflight_tracks_real_delta_and_preserves_dirty_baseline"
      coverage_gap: "Two-stage unchanged-scaffold acceptance plus aggregate reference contract is uncovered."
      artifact_action: extend
      source_ref: "spec.md requirement REQ-005"
    - pre_obligation_id: PRE-O-006
      requirement_or_case_ids: [REQ-006, VP-PREP-06]
      observable_surface: "revision and cleanup ownership"
      expected_result: "Given PRE requests planning revision, retained/changed/removed scaffold ownership and revised approval scope are reconciled before mutation; unrelated user edits are preserved, unauthorized cleanup blocks. Cleanup-only retains explicit preparation target until completed approved disposition; zero-entry rationale is valid and removed surface is not a missing-contract gap. Manifest/PRE snapshots refresh while prior disposition/baseline/history references remain readable."
      existing_check: "test_workflow_lifecycle_smoke.WorkflowLifecycleSmokeTests.test_feature_spec_change_from_pre_routes_through_planning_and_back"
      coverage_gap: "Preparation revision and cleanup-only dispositions/authorization/freshness are uncovered."
      artifact_action: extend
      source_ref: "spec.md requirement REQ-006"
    - pre_obligation_id: PRE-O-007
      requirement_or_case_ids: [REQ-007, VP-PREP-07]
      observable_surface: "contract invariants and scope preservation"
      expected_result: "Given the coordinated change tree, pinned markers and normal gates remain valid; invalid preparation row/guard/owner/slot/event is rejected. Four standalone validators pass; stage-clock, dispatch-return, dispatch_assurance production and existing runtime records have no task delta; code-review differs only in definition metadata."
      existing_check: "test_contract_validators.ContractValidatorTests.test_workflow_contract_validator_accepts_current_contract_tree; test_agent_contract_validator_accepts_current_contract_tree; test_workflow_validator_rejects_plan_review_approval_bypassing_pre; test_workflow_validator_rejects_implementer_bypassing_testing; test_workflow_validator_rejects_schema_version_other_than_definition_version"
      coverage_gap: "Preparation-specific negative mutations need assertions; existing invariant checks are reusable artifacts."
      artifact_action: extend
      source_ref: "spec.md requirement REQ-007"
  non_goals: [Live agent/provider pilot, broad unrelated regression, dormant partition or Jev activation]
  zero_obligation_rationale: null
```

## Exact authoring targets retained from source

| Case | Obligation / expected result | Exact executable selection / evidence |
|---|---|---|
| VP-PREP-01 | Legacy missing/valid empty → PRE; valid nonempty → preparation → PRE; malformed không dispatch | Existing `test_workflow_lifecycle_smoke.WorkflowLifecycleSmokeTests.test_feature_happy_path_reaches_completed`, `test_bug_full_planning_happy_path_reaches_completed`, `test_quick_update_direct_context_happy_path_reaches_completed`; proposed same class `test_preparation_declaration_routing` (3 workflows + malformed/empty/missing subcases); contract assertions for orchestrator declaration validation |
| VP-PREP-02 | Block/resume và partial/no-scaffold gate account targets; không invent behavior hoặc nhận runtime error là expected-red | Proposed `test_workflow_lifecycle_smoke.WorkflowLifecycleSmokeTests.test_preparation_blocked_and_resumed`; proposed `test_contract_validators.ContractValidatorTests.test_preparation_manifest_and_pre_readiness_contract` (valid-stub usage, partial/zero entries + rationale, prepared-only narrowing, legacy compatibility) |
| VP-PREP-03 | Version 4 mọi template/header; PREPARE enum/slot chỉ 3 workflows, code-review topology giữ nguyên; migration preserve history | Existing `test_runtime_state_schema.PreImplementTestingSchemaTests.test_vp001_all_templates_have_workflow_definition_version_3` đổi assertion/name sang `_4` (baseline ghi old→new identity); existing same class `test_vp009a_terminal_legacy_record_without_definition_version_is_valid`, `test_vp009d_migrated_record_validates_and_preserves_fields`; proposed same class `test_preparation_schema_and_all_workflow_v4_migration` |
| VP-PREP-04 | Approved implementer preparation được dispatch; wrong role/missing approval/artifact/task reject | Existing `test_validate_subagent_dispatch.DispatchTests.test_valid_implementer`, `test_wrong_role_state`, `test_approval_missing`, `test_missing_spec`, `test_unknown_task`; proposed same class `test_valid_prepare_codebase_implementer` |
| VP-PREP-05 | Per-dispatch assurance accept không chứa unchanged scaffold; workflow aggregate có scaffold + implementation delta và loại user changes; cumulative dispatch handoff reject | Existing `test_dispatch_assurance.AssuranceTests.test_postflight_tracks_real_delta_and_preserves_dirty_baseline`; proposed same class `test_preparation_then_implementation_preserves_dispatch_delta_and_aggregate_refs` |
| VP-PREP-06 | PRE→planning→approval reconcile unchanged/changed/removed scaffold; cleanup-only giữ preparation target đến completed approved disposition, zero-entry rationale hợp lệ, không tạo missing-contract gap; fresh manifest/snapshot/history | Existing `test_workflow_lifecycle_smoke.WorkflowLifecycleSmokeTests.test_feature_spec_change_from_pre_routes_through_planning_and_back`; proposed same class `test_preparation_revision_requires_no_pending_preparation_for_direct_pre` (topology-only direct-PRE guard; cleanup/freshness evidence belongs to the bounded real-agent pilot); proposed `test_contract_validators.ContractValidatorTests.test_preparation_revision_requires_ownership_and_cleanup_scope` |
| VP-PREP-07 | Pins/ownership/guard/slots + bypass protection đúng; existing checks không drift | Existing `test_contract_validators.ContractValidatorTests.test_workflow_contract_validator_accepts_current_contract_tree`, `test_agent_contract_validator_accepts_current_contract_tree`, `test_workflow_validator_rejects_plan_review_approval_bypassing_pre`, `test_workflow_validator_rejects_implementer_bypassing_testing`, `test_workflow_validator_rejects_schema_version_other_than_definition_version`; proposed same class `test_preparation_contract_rejects_pin_owner_slot_and_event_drift` |

Existing/proposed mapping above is the authoritative bounded catalog. Tester may combine compatible assertions in these targets without losing any expected outcome, and records actual resolved exact IDs in the execution plan. No broad suite run is required by this plan. Neighbor regression outside these seven direct cases needs impact/trigger-based selection from actual changed inputs, not default discovery.
