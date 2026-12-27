# State Model — Quick Update

`name: wf_quick_update` · `schema_version: 6`

Deliver a small, bounded non-feature update through concise requirement analysis, evidence-proportional exploration, compact planning, explicit approval, implementation, tester verification, review, and remediation.

- **Initial state:** `QUICK_ANALYSIS`
- **Terminal states:** `COMPLETED`, `DEFERRED`, `CANCELLED`

> The orchestrator maintains runtime state manually. This workflow reduces planning ceremony, not context gathering or quality gates. `DEFERRED` means the quick path is no longer appropriate and gathered evidence should be handed to a standard workflow.

## States

`PRE_IMPLEMENT_TESTING` is the tester-owned spec-first baseline phase between approval and production mutation; `TESTING` remains the final post-implementation gate and consumes the orchestrator's inline verification mapping/handoff. Both phases are defined in [`ORCHESTRATOR.md`](../contracts/TESTING_CONTRACT.md#two-phase-testing-contract).

`compile_validation` and `test_report` may record `executed` or valid `reused` evidence; selected obligations do not pass without current execution or valid same-workflow origin evidence.

| State | Agent | Approval | Terminal |
|---|---|---|---|
| `QUICK_ANALYSIS` | `req_analyzer` | — | — |
| `CLARIFICATION_REQUIRED` | `main` | — | — |
| `CONTEXT_ASSESSMENT` | `main` | — | — |
| `TARGETED_EXPLORATION` | `explorer` | — | — |
| `QUICK_PLANNING` | `planner` | — | — |
| `PLAN_REVIEW` | `main` | yes | — |
| `PREPARE_CODEBASE` | `implementer` | — | — |
| `PRE_IMPLEMENT_TESTING` | `tester` | — | — |
| `IMPLEMENTATION` | `implementer` | — | — |
| `TESTING` | `tester` | — | — |
| `CODE_REVIEW` | `code_reviewer` | — | — |
| `REMEDIATION_APPROVAL` | `main` | yes | — |
| `REMEDIATION` | `implementer` | — | — |
| `BLOCKED` | `main` | — | — |
| `COMPLETED` | `main` | — | yes |
| `DEFERRED` | `main` | — | yes |
| `CANCELLED` | `main` | — | yes |

### `QUICK_ANALYSIS`

Normalize the request into a concise quick-update brief without designing the solution.

- **Agent:** `req_analyzer`
- **Approval required:** no
- **Expected outputs:** `quick_update_brief`, `primary_request_type`, `expected_behavior`, `acceptance_criteria`, `known_targets`, `context_gaps`, `blocking_questions`, `quick_update_candidate`
- **Allowed events:** `analysis_ready`, `clarification_needed`, `not_quick_candidate`, `blocked`, `cancelled`
- **Metadata · raw context:** `agent_outputs`
- **Metadata · additional context:** `constraints`, `notes`

### `CLARIFICATION_REQUIRED`

Obtain missing requirement, expected-behavior, acceptance, scope, or external evidence.

- **Agent:** `main`
- **Approval required:** no
- **Expected outputs:** `user_clarifications`, `resume_target`
- **Allowed events:** `clarification_received`, `cancelled`
- **Metadata · raw context:** `agent_outputs`
- **Metadata · additional context:** `constraints`, `notes`

### `CONTEXT_ASSESSMENT`

Decide whether planner context is already sufficient or targeted repository exploration is required. Do not author the implementation solution.

- **Agent:** `main`
- **Approval required:** no
- **Expected outputs:** `context_sufficiency`, `context_gap_summary`, `exploration_questions`, `quick_eligibility`, `risk_level`, `escalation_triggers`
- **Allowed events:** `context_sufficient`, `exploration_required`, `clarification_needed`, `escalate_to_standard`, `blocked`, `cancelled`
- **Metadata · raw context:** `agent_outputs`
- **Metadata · additional context:** `constraints`, `notes`

### `TARGETED_EXPLORATION`

Resolve only repository-context gaps required for safe quick planning, including targets, consumers, tests, constraints, and unexpected impact.

- **Agent:** `explorer`
- **Approval required:** no
- **Expected outputs:** `exploration_report`, `confirmed_files`, `confirmed_symbols`, `consumers`, `existing_tests`, `local_constraints`, `unexpected_impact`, `remaining_gaps`
- **Allowed events:** `context_ready`, `clarification_needed`, `escalate_to_standard`, `blocked`, `cancelled`
- **Metadata · raw context:** `agent_outputs`
- **Metadata · additional context:** `constraints`, `notes`

### `QUICK_PLANNING`

Produce a concise four-artifact planning set: spec, implementation plan, tasks, and a deterministic tester-consumable verification plan. The implementation plan identifies the change map and material constraints without pre-writing routine implementation code or embedding verification-plan content. `quick_execution_brief` remains an alias to the implementation-plan artifact.

- **Agent:** `planner`
- **Approval required:** no
- **Expected outputs:** `spec`, `implementation_plan`, `tasks`, `verification_plan`, `quick_execution_brief`, `requested_scope`, `requested_verification_scope`, `risk_check`, `escalation_triggers`
- **Allowed events:** `quick_plan_ready`, `plan_revision_ready`, `clarification_needed`, `exploration_required`, `escalate_to_standard`, `blocked`, `cancelled`
- **Metadata · raw context:** `agent_outputs`
- **Metadata · additional context:** `constraints`, `notes`

### `PLAN_REVIEW`

Present the compact four planning artifacts, risks, and bounded scopes for explicit user approval.

- **Agent:** `main`
- **Approval required:** yes
- **Expected outputs:** `plan_approval_status`, `approved_scope`, `approved_verification_scope`
- **Allowed events:** `approved`, `changes_requested`, `rejected`, `cancelled`
- **Metadata · raw context:** `agent_outputs`
- **Metadata · additional context:** `constraints`, `notes`

### `PREPARE_CODEBASE`

Build only the approved production surfaces when a neutral scaffold is valid for the declared PRE usage. Record infeasible targets as gaps or blockers; this is prototype context, never behavioral evidence.

- **Agent:** `implementer`
- **Approval required:** no
- **Expected outputs:** `codebase_preparation_manifest`, `compile_validation`
- **Allowed events:** `codebase_prepared`, `preparation_blocked`, `cancelled`
- **Metadata · raw context:** `agent_outputs`
- **Metadata · additional context:** `constraints`, `notes`

### `PRE_IMPLEMENT_TESTING`

Create or normalize the minimal spec-first test baseline from the approved `verification_plan` and return `base_spec_test_manifest` plus `pre_test_report`, keeping the baseline minimal and preserving quick eligibility. Observations (`expected_red`, `passed`, `not_executed`, `blocked`) are readiness data for initial `IMPLEMENTATION`, never final evidence. Zero-obligation scope still runs this state with an empty manifest.

- **Agent:** `tester`
- **Approval required:** no
- **Expected outputs:** `pre_test_report`, `base_spec_test_manifest`, `test_artifacts`
- **Allowed events:** `baseline_ready`, `test_artifact_failure`, `pre_testing_blocked`, `spec_or_scope_change_required`, `cancelled`
- The PRE source is `IMPLEMENTATION` for the initial implementation only. Review remediation proceeds directly to `REMEDIATION`, then final `TESTING`.
- Approved [PRE units](../contracts/RUNTIME_RECOVERY_CORRECTION.md#multi-unit-pre) run as sequential tester attempts; `baseline_ready` reports only the complete fresh aggregate, and `test_artifact_failure` returns to the failing unit.
- **Metadata · raw context:** `agent_outputs`
- **Metadata · additional context:** `constraints`, `notes`

### `IMPLEMENTATION`

Apply only the approved production/runtime change and complete documentation/comment coverage and compile/build validation. Re-running the approved `base_spec_test_manifest` commands is execute-only local feedback recorded as `implementation_feedback`; it is not final evidence.

- **Agent:** `implementer`
- **Approval required:** no
- **Expected outputs:** `changed_files`, `implementation_report`, `documentation_updates`, `comment_coverage`, `compile_validation`
- **Allowed events:** `implementation_ready`, `compile_failed`, `blocked`, `cancelled`
- **Metadata · raw context:** `agent_outputs`
- **Metadata · additional context:** `constraints`, `notes`

### `TESTING`

Final post-implementation/remediation gate: update approved test-only artifacts (including any missing review-detecting checks), and re-assess the PRE baseline where applicable against the approved spec and the actual delta, amend test-only artifacts within the bounded design budget, then execute the orchestrator-selected `test_execution_plan` derived from approved verification intent plus the actual implementation/remediation delta. Focus on direct and impacted behavior; broad regression is conditional on explicit expansion triggers. PRE results and `implementation_feedback` are not reusable here.

- **Agent:** `tester`
- **Approval required:** no
- **Expected outputs:** `test_report`, `test_artifacts`, `test_execution_summary`, `failure_classification`, `verification_coverage`
- **Allowed events:** `tests_passed`, `production_failure`, `test_artifact_failure`, `testing_blocked`, `cancelled`
- **Metadata · raw context:** `agent_outputs`
- **Metadata · additional context:** `constraints`, `notes`

### `CODE_REVIEW`

Review changed code against the approved quick execution brief, expected behavior, verification evidence, and repository rules.

- **Agent:** `code_reviewer`
- **Approval required:** no
- **Expected outputs:** `review_report`, `review_findings`, `review_summary`, `documentation_comment_findings`
- **Allowed events:** `review_accepted`, `findings_found`, `blocked`, `cancelled`
- **Metadata · raw context:** `agent_outputs`
- **Metadata · additional context:** `constraints`, `notes`

### `REMEDIATION_APPROVAL`

Present only review-driven production or verification scope delta not covered by the existing approval.

- **Agent:** `main`
- **Approval required:** yes
- **Expected outputs:** `remediation_approval_status`, `requested_remediation_scope`, `requested_remediation_verification_scope`, `approved_remediation_scope`, `approved_remediation_verification_scope`
- **Allowed events:** `approved`, `rejected_or_deferred`, `cancelled`
- **Metadata · raw context:** `agent_outputs`
- **Metadata · additional context:** `constraints`, `notes`

### `REMEDIATION`

Address accepted production/runtime review findings within the approved remediation scope.

- **Agent:** `implementer`
- **Approval required:** no
- **Expected outputs:** `remediated_findings`, `remediation_report`, `documentation_updates`, `comment_coverage`, `compile_validation`
- **Allowed events:** `remediation_ready`, `compile_failed`, `blocked`, `cancelled`
- **Metadata · raw context:** `agent_outputs`
- **Metadata · additional context:** `constraints`, `notes`

### `BLOCKED`

Resolve evidence, access, tooling, environment, approval, or unexpected-scope blockers without weakening workflow gates.

- **Agent:** `main`
- **Approval required:** no
- **Expected outputs:** `blocker_resolution`, `resume_target`, `standard_workflow_handoff`
- **Allowed events:** `resume_analysis`, `resume_context_assessment`, `resume_exploration`, `resume_planning`, `resume_implementation`, `resume_pre_testing`, `resume_codebase_preparation`, `resume_testing`, `resume_remediation_approval`, `escalate_to_standard`, `cancelled`
- **Metadata · raw context:** `agent_outputs`
- **Metadata · additional context:** `constraints`, `notes`

### `COMPLETED`

Write and record a concise final report with requirement-by-requirement `completed`, `not completed`, or `open` status and evidence references, alongside the completed change, compile/build validation, tester evidence, review outcome, and residual risks.

- **Agent:** `main`
- **Approval required:** no
- **Expected outputs:** `final_report`
- **Terminal:** yes
- **Metadata · raw context:** `agent_outputs`
- **Metadata · additional context:** `constraints`, `notes`

### `DEFERRED`

Close the quick workflow because quick eligibility no longer holds. Preserve reusable artifacts and the recommended standard-workflow handoff.

- **Agent:** `main`
- **Approval required:** no
- **Terminal:** yes
- **Metadata · raw context:** `agent_outputs`
- **Metadata · additional context:** `constraints`, `notes`

### `CANCELLED`

Record user cancellation or rejection without further mutation.

- **Agent:** `main`
- **Approval required:** no
- **Terminal:** yes
- **Metadata · raw context:** `agent_outputs`
- **Metadata · additional context:** `constraints`, `notes`

## Transitions

Every `cancelled` row records the user-consented host [`cancel` action](../contracts/RUNTIME_RECOVERY_CORRECTION.md#host-cancel-action), available from every nonterminal state. It is not an agent result event, and a regular `transition-publish` cannot cancel. Cancel reports open attempts, children without terminal signals, pending Git publications and unreadable evidence; it does not stop writers or settle Git. Retain all partial delivery evidence.

Host `successor-rewind` is not a table event. It reopens the earliest affected phase, and only invalidated or stale work, under the [stale cutoff and rewind](../contracts/RUNTIME_RECOVERY_CORRECTION.md#stale-cutoff-and-rewind) guard. Rerun work re-enters the gates below; a rewind never bypasses `PRE_IMPLEMENT_TESTING`, `TESTING`, code review or remediation approval.

| From | Event | Guard | To |
|---|---|---|---|
| `QUICK_ANALYSIS` | `analysis_ready` | `normalized_quick_update_brief_complete_and_no_blocking_requirement_gap` | `CONTEXT_ASSESSMENT` |
| `QUICK_ANALYSIS` | `clarification_needed` | `blocking_requirement_or_expected_behavior_missing` | `CLARIFICATION_REQUIRED` |
| `QUICK_ANALYSIS` | `not_quick_candidate` | `analysis_establishes_standard_workflow_is_required_and_handoff_target_recorded` | `DEFERRED` |
| `QUICK_ANALYSIS` | `blocked` | `blocker_recorded` | `BLOCKED` |
| `QUICK_ANALYSIS` | `cancelled` | `user_cancelled` | `CANCELLED` |
| `CLARIFICATION_REQUIRED` | `clarification_received` | `user_response_recorded_and_resume_state_is_quick_analysis` | `QUICK_ANALYSIS` |
| `CLARIFICATION_REQUIRED` | `clarification_received` | `user_response_recorded_and_resume_state_is_context_assessment` | `CONTEXT_ASSESSMENT` |
| `CLARIFICATION_REQUIRED` | `clarification_received` | `user_response_recorded_and_resume_state_is_targeted_exploration` | `TARGETED_EXPLORATION` |
| `CLARIFICATION_REQUIRED` | `clarification_received` | `user_response_recorded_and_resume_state_is_quick_planning` | `QUICK_PLANNING` |
| `CLARIFICATION_REQUIRED` | `cancelled` | `user_cancelled` | `CANCELLED` |
| `CONTEXT_ASSESSMENT` | `context_sufficient` | `planner_has_sufficient_verified_requirement_and_repository_context_and_quick_eligibility_holds` | `QUICK_PLANNING` |
| `CONTEXT_ASSESSMENT` | `exploration_required` | `specific_repository_context_gaps_recorded_for_targeted_exploration` | `TARGETED_EXPLORATION` |
| `CONTEXT_ASSESSMENT` | `clarification_needed` | `missing_external_or_requirement_evidence_blocks_context_decision_and_resume_state_recorded` | `CLARIFICATION_REQUIRED` |
| `CONTEXT_ASSESSMENT` | `escalate_to_standard` | `quick_eligibility_failed_and_standard_workflow_handoff_target_recorded` | `DEFERRED` |
| `CONTEXT_ASSESSMENT` | `blocked` | `blocker_recorded` | `BLOCKED` |
| `TARGETED_EXPLORATION` | `context_ready` | `requested_repository_context_resolved_and_quick_eligibility_still_holds` | `QUICK_PLANNING` |
| `TARGETED_EXPLORATION` | `clarification_needed` | `external_or_product_evidence_required_and_resume_state_recorded` | `CLARIFICATION_REQUIRED` |
| `TARGETED_EXPLORATION` | `escalate_to_standard` | `exploration_reveals_non_quick_scope_or_risk_and_handoff_target_recorded` | `DEFERRED` |
| `TARGETED_EXPLORATION` | `blocked` | `blocker_recorded` | `BLOCKED` |
| `QUICK_PLANNING` | `quick_plan_ready` | `quick_execution_brief_and_verification_plan_complete_and_scope_bounded_and_quick_eligibility_holds` | `PLAN_REVIEW` |
| `QUICK_PLANNING` | `plan_revision_ready` | `pre_revision_delta_within_approved_production_and_verification_scope_and_approved_expected_results_and_public_contracts_unchanged_and_no_preparation_or_reconciliation_required_and_quick_eligibility_holds` | `PRE_IMPLEMENT_TESTING` |
| `QUICK_PLANNING` | `clarification_needed` | `blocking_plan_question_present_and_resume_state_recorded` | `CLARIFICATION_REQUIRED` |
| `QUICK_PLANNING` | `exploration_required` | `planner_identifies_specific_unverified_repository_context_needed_for_safe_planning` | `TARGETED_EXPLORATION` |
| `QUICK_PLANNING` | `escalate_to_standard` | `planner_identifies_non_quick_scope_or_risk_and_handoff_target_recorded` | `DEFERRED` |
| `QUICK_PLANNING` | `blocked` | `blocker_recorded` | `BLOCKED` |
| `PLAN_REVIEW` | `changes_requested` | `user_requested_quick_plan_changes` | `QUICK_PLANNING` |
| `PLAN_REVIEW` | `approved` | `explicit_user_plan_approval_and_production_and_verification_scope_recorded_and_knowledge_declaration_valid_and_preparation_targets_declared` | `PREPARE_CODEBASE` |
| `PLAN_REVIEW` | `approved` | `explicit_user_plan_approval_and_production_and_verification_scope_recorded_and_knowledge_declaration_valid_and_no_preparation_targets_declared` | `PRE_IMPLEMENT_TESTING` |
| `PLAN_REVIEW` | `rejected` | `user_rejected_plan` | `CANCELLED` |
| `PRE_IMPLEMENT_TESTING` | `baseline_ready` | `pre_test_report_ready_and_manifest_recorded_and_pre_source_is_implementation` | `IMPLEMENTATION` |
| `PREPARE_CODEBASE` | `codebase_prepared` | `scaffold_manifest_recorded_and_created_surfaces_match_approved_plan_and_all_targets_accounted_for_and_compile_evidence_valid` | `PRE_IMPLEMENT_TESTING` |
| `PREPARE_CODEBASE` | `preparation_blocked` | `preparation_blocker_recorded_with_resume_target` | `BLOCKED` |
| `PRE_IMPLEMENT_TESTING` | `test_artifact_failure` | `approved_test_only_correction_scope_available` | `PRE_IMPLEMENT_TESTING` |
| `PRE_IMPLEMENT_TESTING` | `pre_testing_blocked` | `pre_testing_blocker_recorded_with_resume_target` | `BLOCKED` |
| `PRE_IMPLEMENT_TESTING` | `spec_or_scope_change_required` | `spec_change_recorded_and_pre_source_is_implementation` | `QUICK_PLANNING` |
| `IMPLEMENTATION` | `compile_failed` | `compile_failure_within_approved_scope` | `IMPLEMENTATION` |
| `IMPLEMENTATION` | `implementation_ready` | `approved_change_applied_with_required_documentation_complete_and_comment_coverage_assessed_and_compile_evidence_valid` | `TESTING` |
| `IMPLEMENTATION` | `blocked` | `blocker_recorded_without_out_of_scope_mutation` | `BLOCKED` |
| `TESTING` | `tests_passed` | `selected_verification_satisfied_with_valid_evidence_and_test_report_passed` | `CODE_REVIEW` |
| `TESTING` | `production_failure` | `testing_source_state_is_implementation` | `IMPLEMENTATION` |
| `TESTING` | `production_failure` | `testing_source_state_is_remediation` | `REMEDIATION` |
| `TESTING` | `production_failure` | `testing_source_state_is_test_remediation` | `REMEDIATION` |
| `TESTING` | `test_artifact_failure` | `approved_test_only_correction_scope_available` | `TESTING` |
| `TESTING` | `testing_blocked` | `testing_blocker_recorded` | `BLOCKED` |
| `CODE_REVIEW` | `findings_found` | `accepted_actionable_production_or_mixed_findings_present_and_fully_contained_in_approved_production_scope` | `REMEDIATION` |
| `CODE_REVIEW` | `findings_found` | `accepted_actionable_test_only_findings_present_and_fully_contained_in_approved_verification_scope` | `TESTING` |
| `CODE_REVIEW` | `findings_found` | `accepted_actionable_findings_require_production_or_verification_scope_expansion` | `REMEDIATION_APPROVAL` |
| `CODE_REVIEW` | `review_accepted` | `approved_expected_behavior_verified_and_no_blocking_findings_and_knowledge_targets_reconciled` | `COMPLETED` |
| `CODE_REVIEW` | `blocked` | `blocker_recorded` | `BLOCKED` |
| `REMEDIATION_APPROVAL` | `approved` | `explicit_user_remediation_approval_and_production_or_mixed_scope_delta_recorded` | `REMEDIATION` |
| `REMEDIATION_APPROVAL` | `approved` | `explicit_user_remediation_approval_and_test_only_verification_scope_delta_recorded` | `TESTING` |
| `REMEDIATION_APPROVAL` | `rejected_or_deferred` | `unapproved_scope_expanding_findings_recorded_as_blocker_or_deferred_work` | `BLOCKED` |
| `REMEDIATION` | `compile_failed` | `compile_failure_within_approved_scope` | `REMEDIATION` |
| `REMEDIATION` | `remediation_ready` | `accepted_findings_addressed_with_required_documentation_complete_and_comment_coverage_assessed_and_compile_evidence_valid` | `TESTING` |
| `REMEDIATION` | `blocked` | `blocker_recorded_without_out_of_scope_mutation` | `BLOCKED` |
| `BLOCKED` | `resume_analysis` | `analysis_blocker_resolved` | `QUICK_ANALYSIS` |
| `BLOCKED` | `resume_context_assessment` | `context_assessment_blocker_resolved` | `CONTEXT_ASSESSMENT` |
| `BLOCKED` | `resume_exploration` | `exploration_blocker_resolved` | `TARGETED_EXPLORATION` |
| `BLOCKED` | `resume_planning` | `planning_blocker_resolved` | `QUICK_PLANNING` |
| `BLOCKED` | `resume_implementation` | `implementation_blocker_resolved_and_scope_approved` | `IMPLEMENTATION` |
| `BLOCKED` | `resume_testing` | `testing_blocker_resolved_and_verification_scope_authoritative` | `TESTING` |
| `BLOCKED` | `resume_pre_testing` | `pre_testing_blocker_resolved_and_resume_target_is_pre_implement_testing_and_verification_scope_authoritative` | `PRE_IMPLEMENT_TESTING` |
| `BLOCKED` | `resume_codebase_preparation` | `preparation_blocker_resolved_and_resume_target_is_prepare_codebase` | `PREPARE_CODEBASE` |
| `BLOCKED` | `resume_remediation_approval` | `scope_expansion_decision_ready_for_user_approval` | `REMEDIATION_APPROVAL` |
| `BLOCKED` | `escalate_to_standard` | `blocker_resolution_establishes_non_quick_scope_or_risk_and_handoff_target_recorded` | `DEFERRED` |
| `PREPARE_CODEBASE` | `cancelled` | `user_cancelled` | `CANCELLED` |
| `PRE_IMPLEMENT_TESTING` | `cancelled` | `user_cancelled` | `CANCELLED` |
| `IMPLEMENTATION` | `cancelled` | `user_cancelled` | `CANCELLED` |
| `TESTING` | `cancelled` | `user_cancelled` | `CANCELLED` |
| `CODE_REVIEW` | `cancelled` | `user_cancelled` | `CANCELLED` |
| `REMEDIATION` | `cancelled` | `user_cancelled` | `CANCELLED` |
| `BLOCKED` | `cancelled` | `user_cancelled` | `CANCELLED` |
| `CONTEXT_ASSESSMENT` | `cancelled` | `user_cancelled` | `CANCELLED` |
| `TARGETED_EXPLORATION` | `cancelled` | `user_cancelled` | `CANCELLED` |
| `QUICK_PLANNING` | `cancelled` | `user_cancelled` | `CANCELLED` |
| `PLAN_REVIEW` | `cancelled` | `user_cancelled` | `CANCELLED` |
| `REMEDIATION_APPROVAL` | `cancelled` | `user_cancelled` | `CANCELLED` |

## Leaving CODE_REVIEW or REMEDIATION

Neither source has a direct BLOCKED resume edge. Preserve the actual diagnostic. To stop, use the host [`cancel` action](../contracts/RUNTIME_RECOVERY_CORRECTION.md#host-cancel-action). Children may still write after cancellation; inspect the reported workspaces and `git diff`. Preserve all delta and evidence. Any successor needs separate approval and an isolated physical checkout, not inherited unfinished changes.

If settlement is uncertain, preserve the original and `inspect(workflow_id)` from any main. Follow [unresolved-work handling](../contracts/RUNTIME_RECOVERY_CORRECTION.md#unresolved-work): a veto closes itself, a missing or bad return permits a same-work replacement claim or `non-delivery` without a terminal, and an unclaimed arm can be repeated only for the same work. An open attempt with a terminal needs `reconcile-snapshot` before finalization; an already `integrated/no_delta` reviewer finalizes directly. Otherwise use user-consented `cancel`. Main must inspect the old child's workspace and `git diff`; it may still be writing. A legal BLOCKED edge may still cite the latest exact `not_started` or `not_delivered` through `recovery_resolution`, reviews included. Already BLOCKED instances use only their recorded legal resolution/cancellation; do not invent `resume_code_review` or `resume_remediation`. Operational blockers apply only to PREPARE_CODEBASE, PRE_IMPLEMENT_TESTING, IMPLEMENTATION and TESTING. See [cancellation and inventory prerequisites](../contracts/RUNTIME_CONTRACT.md#read-only-runtime-exit-inventory).

## Runtime state template

Definition 6 delivery: the null policy is a template-only bootstrap placeholder. Use `create_workflow`, submit `bootstrap-publish` at the returned revision and validate before the first child. See [Default v6 core lifecycle](../contracts/RUNTIME_CONTRACT.md#default-v6-core-lifecycle).

The orchestrator instantiates and maintains this structure per workflow run. This JSON template is schema-backed by [`runtime-state.schema.json`](./runtime-state.schema.json), which composes the shared `../runtime-state.common.schema.json`.

```json
{
  "runtime_schema_version": 1,
  "workflow_definition_version": 6,
  "workflow_id": null,
  "workflow_name": "wf_quick_update",
  "status": "running",
  "current_state": "QUICK_ANALYSIS",
  "previous_state": null,
  "active_agent": "req_analyzer",
  "request": {
    "summary": null,
    "classification": "quick_update",
    "source_refs": [],
    "acceptance_criteria": []
  },
  "quick_update": {
    "kind": "unknown",
    "eligibility": "pending",
    "context_sufficiency": "unknown",
    "risk_level": "unknown",
    "rationale": [],
    "context_gaps": [],
    "escalation_triggers": [],
    "handoff_workflow": null
  },
  "artifacts": {
    "quick_update_brief": null,
    "exploration_report": null,
    "quick_execution_brief": null,
    "spec": null,
    "implementation_plan": null,
    "tasks": null,
    "verification_plan": null,
    "final_report": null,
    "test_execution_plan": null,
    "pre_test_execution_plan": null,
    "base_spec_test_manifest": null,
    "pre_test_report": null,
    "codebase_preparation_manifest": null,
    "implementation_report": null,
    "remediation_report": null,
    "documentation_updates": [],
    "comment_coverage": [],
    "compile_validation": null,
    "test_report": null,
    "test_artifacts": [],
    "review_report": null
  },
  "approval": {
    "required": false,
    "status": "not_required",
    "requested_scope": [],
    "approved_scope": [],
    "approved_verification_scope": [],
    "remediation_status": "not_required",
    "requested_remediation_scope": [],
    "requested_remediation_verification_scope": [],
    "approved_remediation_scope": [],
    "approved_remediation_verification_scope": []
  },
  "testing": {
    "source_state": null,
    "cycle": 0,
    "max_cycles": 3,
    "last_result": null,
    "last_failure_classification": null,
    "pre_implementation": {
      "status": "not_started",
      "source_state": null
    },
    "design_budget": {
      "estimate_minutes": null,
      "used_minutes": 0,
      "batches_used": 0,
      "expansions": []
    }
  },
  "execution": {
    "project_knowledge": {
      "mode": "knowledge-v2",
      "adoption_ref": "workflow-definition:6/default-knowledge-v2",
      "policy": null,
      "plan_check": null,
      "intent": null,
      "results": [],
      "outstanding_boundary": null,
      "expected_review": null,
      "review": null,
      "completion": null
    },
    "retry_count": 0,
    "review_cycle": 0,
    "max_review_cycles": 3,
    "blocker": null
  },
  "metadata": {
    "raw_context": {
      "user_prompt": null,
      "source_snapshots": [],
      "agent_outputs": []
    },
    "additional_context": {
      "user_clarifications": [],
      "repository_rules": [],
      "project_skills": [],
      "constraints": [],
      "notes": [],
      "workflow_selection": {}
    },
    "tags": [],
    "correlation": {},
    "updated_at": null
  },
  "history": []
}
```
