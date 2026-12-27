# State Model — Feature Development

`name: wf_feature_development` · `schema_version: 6`

Deliver a clarified new feature or enhancement through exploration, optional design, approved planning, implementation, tester verification, and code review.

- **Initial state:** `REQUIREMENT_ANALYSIS`
- **Terminal states:** `COMPLETED`, `CANCELLED`

> Authoritative state model in Markdown so any tool or harness can follow it by reading. Each state lists its agent, expected outputs, and allowed events; the transition table below defines every legal move and its guard. The orchestrator (main agent) maintains the runtime state manually — there is no automatic engine, so treat this as the checklist of record.

## States

`PRE_IMPLEMENT_TESTING` is the tester-owned spec-first baseline phase between approval and production mutation; `TESTING` remains the final post-implementation gate and consumes the orchestrator's inline verification mapping/handoff. Both phases are defined in [`ORCHESTRATOR.md`](../contracts/TESTING_CONTRACT.md#two-phase-testing-contract).

`compile_validation` and `test_report` may record `executed` or valid `reused` evidence; selected obligations do not pass without current execution or valid same-workflow origin evidence.

| State | Agent | Approval | Terminal |
|---|---|---|---|
| `REQUIREMENT_ANALYSIS` | `req_analyzer` | — | — |
| `CLARIFICATION_REQUIRED` | `main` | — | — |
| `CODEBASE_EXPLORATION` | `explorer` | — | — |
| `DESIGN` | `uiux_designer` | — | — |
| `DESIGN_REVIEW` | `main` | yes | — |
| `PLANNING` | `planner` | — | — |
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
| `CANCELLED` | `main` | — | yes |

### `REQUIREMENT_ANALYSIS`

Normalize the feature goal and review any supplied implementation plan for reuse before new planning.

- **Agent:** `req_analyzer`
- **Approval required:** no
- **Expected outputs:** `requirement_brief`, `blocking_questions`, `feature_classification`, `supplied_plan_review`, `plan_reuse_recommendation`
- **Allowed events:** `requirements_ready`, `clarification_needed`, `blocked`, `cancelled`
- **Metadata · raw context:** `user_prompt`, `source_snapshots`, `agent_outputs`
- **Metadata · additional context:** `user_clarifications`, `constraints`, `workflow_selection`

### `CLARIFICATION_REQUIRED`

Obtain user answers for blocking requirement gaps.

- **Agent:** `main`
- **Approval required:** no
- **Expected outputs:** `user_clarifications`
- **Allowed events:** `clarification_received`, `cancelled`
- **Metadata · raw context:** `user_prompt`
- **Metadata · additional context:** `user_clarifications`, `notes`

### `CODEBASE_EXPLORATION`

Locate implementation surfaces, execution paths, dependencies, repository rules, and project skills relevant to the feature.

- **Agent:** `explorer`
- **Approval required:** no
- **Expected outputs:** `exploration_report`, `design_requirement_decision`, `unresolved_codebase_gaps`, `supplied_plan_validation`
- **Allowed events:** `design_required`, `design_not_required`, `blocked`, `provided_plan_ready`, `cancelled`
- **Metadata · raw context:** `agent_outputs`
- **Metadata · additional context:** `repository_rules`, `project_skills`, `constraints`, `notes`

### `DESIGN`

Produce an implementation-ready design specification or approved design artifact for UI/UX and interaction changes.

- **Agent:** `uiux_designer`
- **Approval required:** no
- **Expected outputs:** `design_spec`, `design_assumptions`, `design_questions`
- **Allowed events:** `design_ready`, `blocked`, `cancelled`
- **Metadata · raw context:** `source_snapshots`, `agent_outputs`
- **Metadata · additional context:** `repository_rules`, `project_skills`, `constraints`, `notes`

### `DESIGN_REVIEW`

Present the design for explicit user review and approval.

- **Agent:** `main`
- **Approval required:** yes
- **Expected outputs:** `design_approval_status`, `approved_design_scope`
- **Allowed events:** `approved`, `changes_requested`, `cancelled`, `provided_plan_ready`
- **Metadata · raw context:** `agent_outputs`
- **Metadata · additional context:** `user_clarifications`, `constraints`, `notes`

### `PLANNING`

Create a codebase-grounded planning set, or revise a reviewed supplied plan only where evidence requires changes. Persist separate spec, implementation-plan, tasks, and verification-plan Markdown artifacts; preserve the supplied-plan reference and valid decisions while normalizing them. Use an outcome-oriented change map that removes solution ambiguity without pre-writing routine implementation code.

- **Agent:** `planner`
- **Approval required:** no
- **Expected outputs:** `spec`, `implementation_plan`, `tasks`, `verification_plan`, `plan_questions`, `requested_implementation_scope`
- **Allowed events:** `plan_ready`, `plan_revision_ready`, `clarification_needed`, `blocked`, `cancelled`
- **Metadata · raw context:** `agent_outputs`
- **Metadata · additional context:** `repository_rules`, `project_skills`, `constraints`, `notes`

### `PLAN_REVIEW`

Present the four planning artifacts and scope for explicit user approval.

- **Agent:** `main`
- **Approval required:** yes
- **Expected outputs:** `plan_approval_status`, `approved_scope`, `approved_verification_scope`
- **Allowed events:** `approved`, `changes_requested`, `rejected`, `cancelled`
- **Metadata · raw context:** `agent_outputs`
- **Metadata · additional context:** `user_clarifications`, `constraints`, `notes`

### `PREPARE_CODEBASE`

Build only the approved production surfaces when a neutral scaffold is valid for the declared PRE usage. Record infeasible targets as gaps or blockers; this is prototype context, never behavioral evidence.

- **Agent:** `implementer`
- **Approval required:** no
- **Expected outputs:** `codebase_preparation_manifest`, `compile_validation`
- **Allowed events:** `codebase_prepared`, `preparation_blocked`, `cancelled`
- **Metadata · raw context:** `agent_outputs`
- **Metadata · additional context:** `repository_rules`, `project_skills`, `constraints`, `notes`

### `PRE_IMPLEMENT_TESTING`

Create or normalize the minimal spec-first test baseline from the approved `verification_plan` and return `base_spec_test_manifest` plus `pre_test_report`. Observations (`expected_red`, `passed`, `not_executed`, `blocked`) are readiness data for initial `IMPLEMENTATION`, never final evidence. Zero-obligation scope still runs this state with an empty manifest.

- **Agent:** `tester`
- **Approval required:** no
- **Expected outputs:** `pre_test_report`, `base_spec_test_manifest`, `test_artifacts`
- **Allowed events:** `baseline_ready`, `test_artifact_failure`, `pre_testing_blocked`, `spec_or_scope_change_required`, `cancelled`
- The PRE source is `IMPLEMENTATION` for the initial implementation only. Review remediation proceeds directly to `REMEDIATION`, then final `TESTING`.
- Approved [PRE units](../contracts/RUNTIME_RECOVERY_CORRECTION.md#multi-unit-pre) run as sequential tester attempts; `baseline_ready` reports only the complete fresh aggregate, and `test_artifact_failure` returns to the failing unit.
- **Metadata · raw context:** `agent_outputs`
- **Metadata · additional context:** `repository_rules`, `project_skills`, `constraints`, `notes`

### `IMPLEMENTATION`

Implement only the approved plan and scope. Re-running the approved `base_spec_test_manifest` commands is execute-only local feedback recorded as `implementation_feedback`; it is not final evidence.

- **Agent:** `implementer`
- **Approval required:** no
- **Expected outputs:** `changed_files`, `implementation_report`, `documentation_updates`, `comment_coverage`, `compile_validation`
- **Allowed events:** `implementation_ready`, `compile_failed`, `blocked`, `cancelled`
- **Metadata · raw context:** `agent_outputs`
- **Metadata · additional context:** `repository_rules`, `project_skills`, `constraints`, `notes`

### `TESTING`

Final post-implementation/remediation gate: update approved test-only artifacts (including any missing review-detecting checks), and re-assess the PRE baseline where applicable against the approved spec and the actual delta, amend test-only artifacts within the bounded design budget, then execute the orchestrator-selected `test_execution_plan` derived from approved verification intent plus the actual implementation/remediation delta. Focus on direct and impacted behavior; broad regression is conditional on explicit expansion triggers. PRE results and `implementation_feedback` are not reusable here.

- **Agent:** `tester`
- **Approval required:** no
- **Expected outputs:** `test_report`, `test_artifacts`, `test_execution_summary`, `failure_classification`, `verification_coverage`
- **Allowed events:** `tests_passed`, `production_failure`, `test_artifact_failure`, `testing_blocked`, `cancelled`
- `testing_source_state` is `IMPLEMENTATION`, `REMEDIATION`, or `TEST_REMEDIATION`.
- **Metadata · raw context:** `agent_outputs`
- **Metadata · additional context:** `repository_rules`, `project_skills`, `constraints`, `notes`

### `CODE_REVIEW`

Review the verified change set against repository rules, skills, contracts, side effects, and the detected stack.

- **Agent:** `code_reviewer`
- **Approval required:** no
- **Expected outputs:** `review_report`, `review_findings`, `review_summary`, `documentation_comment_findings`
- **Allowed events:** `review_accepted`, `findings_found`, `blocked`, `cancelled`
- **Metadata · raw context:** `agent_outputs`
- **Metadata · additional context:** `repository_rules`, `project_skills`, `constraints`, `notes`

### `REMEDIATION_APPROVAL`

Present only the remediation scope delta that is not already covered by the recorded production or verification approval.

- **Agent:** `main`
- **Approval required:** yes
- **Expected outputs:** `remediation_approval_status`, `requested_remediation_scope`, `requested_remediation_verification_scope`, `approved_remediation_scope`, `approved_remediation_verification_scope`
- **Allowed events:** `approved`, `rejected_or_deferred`, `cancelled`
- **Metadata · raw context:** `agent_outputs`
- **Metadata · additional context:** `user_clarifications`, `constraints`, `notes`

### `REMEDIATION`
Fix accepted review findings within the approved remediation scope.

- **Agent:** `implementer`
- **Approval required:** no
- **Expected outputs:** `remediated_findings`, `remediation_report`, `documentation_updates`, `comment_coverage`, `compile_validation`
- **Allowed events:** `remediation_ready`, `compile_failed`, `blocked`, `cancelled`
- **Metadata · raw context:** `agent_outputs`
- **Metadata · additional context:** `constraints`, `notes`

### `BLOCKED`

Preserve context and resolve missing information, permission, tooling, or scope blockers.

- **Agent:** `main`
- **Approval required:** no
- **Expected outputs:** `blocker_resolution`, `resume_target`
- **Allowed events:** `resume_analysis`, `resume_planning`, `resume_implementation`, `resume_pre_testing`, `resume_codebase_preparation`, `resume_testing`, `resume_remediation_approval`, `cancelled`
- **Metadata · raw context:** `agent_outputs`
- **Metadata · additional context:** `user_clarifications`, `constraints`, `notes`

### `COMPLETED`

Write and record a concise final report with requirement-by-requirement `completed`, `not completed`, or `open` status and evidence references, alongside the final implementation, verification, review, and residual risks. When production code changed, completion requires successful compile/build evidence and a passing impact-selected tester report.

- **Agent:** `main`
- **Approval required:** no
- **Expected outputs:** `final_report`
- **Terminal:** yes
- **Metadata · raw context:** `agent_outputs`
- **Metadata · additional context:** `constraints`, `notes`

### `CANCELLED`

Record cancellation or rejection without further execution.

- **Agent:** `main`
- **Approval required:** no
- **Terminal:** yes
- **Metadata · additional context:** `notes`

## Transitions

Every `cancelled` row records the user-consented host [`cancel` action](../contracts/RUNTIME_RECOVERY_CORRECTION.md#host-cancel-action), available from every nonterminal state. It is not an agent result event, and a regular `transition-publish` cannot cancel. Cancel reports open attempts, children without terminal signals, pending Git publications and unreadable evidence; it does not stop writers or settle Git. Retain all partial delivery evidence.

Host `successor-rewind` is not a table event. It reopens the earliest affected phase, and only invalidated or stale work, under the [stale cutoff and rewind](../contracts/RUNTIME_RECOVERY_CORRECTION.md#stale-cutoff-and-rewind) guard. Rerun work re-enters the gates below; a rewind never bypasses `PRE_IMPLEMENT_TESTING`, `TESTING`, code review or remediation approval.

Every legal move. A transition may fire only when its guard holds; approval-gated targets also require the explicit user approval noted on the state above.

| From | Event | Guard | To |
|---|---|---|---|
| `REQUIREMENT_ANALYSIS` | `clarification_needed` | `blocking_questions_present` | `CLARIFICATION_REQUIRED` |
| `CLARIFICATION_REQUIRED` | `clarification_received` | `user_response_recorded_and_resume_state_is_requirement_analysis` | `REQUIREMENT_ANALYSIS` |
| `REQUIREMENT_ANALYSIS` | `requirements_ready` | `goal_scope_and_acceptance_criteria_sufficient` | `CODEBASE_EXPLORATION` |
| `CODEBASE_EXPLORATION` | `design_required` | `ui_ux_or_interaction_design_required` | `DESIGN` |
| `CODEBASE_EXPLORATION` | `design_not_required` | `implementation_surfaces_identified` | `PLANNING` |
| `CODEBASE_EXPLORATION` | `provided_plan_ready` | `supplied_plan_review_recommends_reuse_and_exploration_confirms_scope_and_design_not_required_and_verification_scope_complete` | `PLAN_REVIEW` |
| `DESIGN` | `design_ready` | `design_spec_complete` | `DESIGN_REVIEW` |
| `DESIGN_REVIEW` | `changes_requested` | `user_requested_design_changes` | `DESIGN` |
| `DESIGN_REVIEW` | `approved` | `explicit_user_design_approval` | `PLANNING` |
| `DESIGN_REVIEW` | `provided_plan_ready` | `explicit_user_design_approval_and_supplied_plan_covers_approved_design_and_verification_scope_complete` | `PLAN_REVIEW` |
| `PLANNING` | `plan_ready` | `no_blocking_plan_questions_and_verification_plan_complete` | `PLAN_REVIEW` |
| `PLANNING` | `plan_revision_ready` | `pre_revision_delta_within_approved_production_and_verification_scope_and_approved_expected_results_and_public_contracts_unchanged_and_no_preparation_or_reconciliation_required` | `PRE_IMPLEMENT_TESTING` |
| `PLAN_REVIEW` | `changes_requested` | `user_requested_plan_changes` | `PLANNING` |
| `PLAN_REVIEW` | `approved` | `explicit_user_plan_approval_and_production_and_verification_scope_recorded_and_knowledge_declaration_valid_and_preparation_targets_declared` | `PREPARE_CODEBASE` |
| `PLAN_REVIEW` | `approved` | `explicit_user_plan_approval_and_production_and_verification_scope_recorded_and_knowledge_declaration_valid_and_no_preparation_targets_declared` | `PRE_IMPLEMENT_TESTING` |
| `PLAN_REVIEW` | `rejected` | `user_rejected_plan` | `CANCELLED` |
| `PREPARE_CODEBASE` | `codebase_prepared` | `scaffold_manifest_recorded_and_created_surfaces_match_approved_plan_and_all_targets_accounted_for_and_compile_evidence_valid` | `PRE_IMPLEMENT_TESTING` |
| `PREPARE_CODEBASE` | `preparation_blocked` | `preparation_blocker_recorded_with_resume_target` | `BLOCKED` |
| `PRE_IMPLEMENT_TESTING` | `baseline_ready` | `pre_test_report_ready_and_manifest_recorded_and_pre_source_is_implementation` | `IMPLEMENTATION` |
| `PRE_IMPLEMENT_TESTING` | `test_artifact_failure` | `approved_test_only_correction_scope_available` | `PRE_IMPLEMENT_TESTING` |
| `PRE_IMPLEMENT_TESTING` | `pre_testing_blocked` | `pre_testing_blocker_recorded_with_resume_target` | `BLOCKED` |
| `PRE_IMPLEMENT_TESTING` | `spec_or_scope_change_required` | `spec_change_recorded_and_pre_source_is_implementation` | `PLANNING` |
| `IMPLEMENTATION` | `compile_failed` | `compile_failure_within_approved_scope` | `IMPLEMENTATION` |
| `IMPLEMENTATION` | `implementation_ready` | `approved_changes_applied_with_required_documentation_complete_and_comment_coverage_assessed_and_compile_evidence_valid` | `TESTING` |
| `TESTING` | `tests_passed` | `selected_verification_satisfied_with_valid_evidence_and_test_report_passed` | `CODE_REVIEW` |
| `TESTING` | `production_failure` | `testing_source_state_is_implementation` | `IMPLEMENTATION` |
| `TESTING` | `production_failure` | `testing_source_state_is_remediation` | `REMEDIATION` |
| `TESTING` | `production_failure` | `testing_source_state_is_test_remediation` | `REMEDIATION` |
| `TESTING` | `test_artifact_failure` | `approved_test_only_correction_scope_available` | `TESTING` |
| `TESTING` | `testing_blocked` | `testing_blocker_recorded` | `BLOCKED` |
| `CODE_REVIEW` | `findings_found` | `accepted_actionable_production_or_mixed_findings_present_and_fully_contained_in_approved_production_scope` | `REMEDIATION` |
| `CODE_REVIEW` | `findings_found` | `accepted_actionable_test_only_findings_present_and_fully_contained_in_approved_verification_scope` | `TESTING` |
| `CODE_REVIEW` | `findings_found` | `accepted_actionable_findings_require_production_or_verification_scope_expansion` | `REMEDIATION_APPROVAL` |
| `REMEDIATION_APPROVAL` | `approved` | `explicit_user_remediation_approval_and_production_or_mixed_scope_delta_recorded` | `REMEDIATION` |
| `REMEDIATION_APPROVAL` | `approved` | `explicit_user_remediation_approval_and_test_only_verification_scope_delta_recorded` | `TESTING` |
| `REMEDIATION_APPROVAL` | `rejected_or_deferred` | `unapproved_scope_expanding_findings_recorded_as_blocker_or_deferred_work` | `BLOCKED` |
| `CODE_REVIEW` | `review_accepted` | `no_blocking_findings_and_completion_artifacts_present_and_knowledge_targets_reconciled` | `COMPLETED` |
| `REMEDIATION` | `compile_failed` | `compile_failure_within_approved_scope` | `REMEDIATION` |
| `REMEDIATION` | `remediation_ready` | `accepted_findings_addressed_with_required_documentation_complete_and_comment_coverage_assessed_and_compile_evidence_valid` | `TESTING` |
| `REQUIREMENT_ANALYSIS` | `blocked` | `blocker_recorded` | `BLOCKED` |
| `CODEBASE_EXPLORATION` | `blocked` | `blocker_recorded` | `BLOCKED` |
| `DESIGN` | `blocked` | `blocker_recorded` | `BLOCKED` |
| `PLANNING` | `blocked` | `blocker_recorded` | `BLOCKED` |
| `IMPLEMENTATION` | `blocked` | `blocker_recorded` | `BLOCKED` |
| `CODE_REVIEW` | `blocked` | `blocker_recorded` | `BLOCKED` |
| `REMEDIATION` | `blocked` | `blocker_recorded` | `BLOCKED` |
| `BLOCKED` | `resume_analysis` | `analysis_blocker_resolved` | `REQUIREMENT_ANALYSIS` |
| `BLOCKED` | `resume_planning` | `planning_blocker_resolved` | `PLANNING` |
| `BLOCKED` | `resume_implementation` | `implementation_blocker_resolved_and_scope_approved` | `IMPLEMENTATION` |
| `BLOCKED` | `resume_testing` | `testing_blocker_resolved_and_verification_scope_authoritative` | `TESTING` |
| `BLOCKED` | `resume_pre_testing` | `pre_testing_blocker_resolved_and_resume_target_is_pre_implement_testing_and_verification_scope_authoritative` | `PRE_IMPLEMENT_TESTING` |
| `BLOCKED` | `resume_codebase_preparation` | `preparation_blocker_resolved_and_resume_target_is_prepare_codebase` | `PREPARE_CODEBASE` |
| `BLOCKED` | `resume_remediation_approval` | `scope_expansion_decision_ready_for_user_approval` | `REMEDIATION_APPROVAL` |
| `CLARIFICATION_REQUIRED` | `cancelled` | `user_cancelled` | `CANCELLED` |
| `REQUIREMENT_ANALYSIS` | `cancelled` | `user_cancelled` | `CANCELLED` |
| `DESIGN_REVIEW` | `cancelled` | `user_cancelled` | `CANCELLED` |
| `PLANNING` | `clarification_needed` | `blocking_plan_questions_present_and_resume_state_recorded` | `CLARIFICATION_REQUIRED` |
| `CLARIFICATION_REQUIRED` | `clarification_received` | `user_response_recorded_and_resume_state_is_planning` | `PLANNING` |
| `PREPARE_CODEBASE` | `cancelled` | `user_cancelled` | `CANCELLED` |
| `PRE_IMPLEMENT_TESTING` | `cancelled` | `user_cancelled` | `CANCELLED` |
| `IMPLEMENTATION` | `cancelled` | `user_cancelled` | `CANCELLED` |
| `TESTING` | `cancelled` | `user_cancelled` | `CANCELLED` |
| `CODE_REVIEW` | `cancelled` | `user_cancelled` | `CANCELLED` |
| `REMEDIATION` | `cancelled` | `user_cancelled` | `CANCELLED` |
| `BLOCKED` | `cancelled` | `user_cancelled` | `CANCELLED` |
| `CODEBASE_EXPLORATION` | `cancelled` | `user_cancelled` | `CANCELLED` |
| `DESIGN` | `cancelled` | `user_cancelled` | `CANCELLED` |
| `PLANNING` | `cancelled` | `user_cancelled` | `CANCELLED` |
| `PLAN_REVIEW` | `cancelled` | `user_cancelled` | `CANCELLED` |
| `REMEDIATION_APPROVAL` | `cancelled` | `user_cancelled` | `CANCELLED` |

## Leaving CODE_REVIEW or REMEDIATION

Neither source has a direct BLOCKED resume edge. Preserve the actual diagnostic. To stop, use the host [`cancel` action](../contracts/RUNTIME_RECOVERY_CORRECTION.md#host-cancel-action). Children may still write after cancellation; inspect the reported workspaces and `git diff`. Preserve all delta and evidence. Any successor needs separate approval and an isolated physical checkout, not inherited unfinished changes.

If settlement is uncertain, preserve the original and `inspect(workflow_id)` from any main. Follow [unresolved-work handling](../contracts/RUNTIME_RECOVERY_CORRECTION.md#unresolved-work): a veto closes itself, a missing or bad return permits a same-work replacement claim or `non-delivery` without a terminal, and an unclaimed arm can be repeated only for the same work. An open attempt with a terminal needs `reconcile-snapshot` before finalization; an already `integrated/no_delta` reviewer finalizes directly. Otherwise use user-consented `cancel`. Main must inspect the old child's workspace and `git diff`; it may still be writing. A legal BLOCKED edge may still cite the latest exact `not_started` or `not_delivered` through `recovery_resolution`, reviews included. Already BLOCKED instances use only their recorded legal resolution/cancellation; do not invent `resume_code_review` or `resume_remediation`. Operational blockers apply only to PREPARE_CODEBASE, PRE_IMPLEMENT_TESTING, IMPLEMENTATION and TESTING. See [cancellation and inventory prerequisites](../contracts/RUNTIME_CONTRACT.md#read-only-runtime-exit-inventory).

## Runtime state template

Definition 6 delivery: the null policy is a template-only bootstrap placeholder. Use `create_workflow`, submit `bootstrap-publish` at the returned revision and validate before the first child. See [Default v6 core lifecycle](../contracts/RUNTIME_CONTRACT.md#default-v6-core-lifecycle).

The orchestrator instantiates and maintains this structure per workflow run (persist where needed, e.g. `.agents/orchestration/runtime/<workflow_id>.json`). This JSON template is schema-backed: it must validate against [`runtime-state.schema.json`](./runtime-state.schema.json), which composes the shared `../runtime-state.common.schema.json`. Persisted instances use `runtime_schema_version` independently from this workflow definition's `schema_version`.

```json
{
  "runtime_schema_version": 1,
  "workflow_definition_version": 6,
  "workflow_id": null,
  "workflow_name": "wf_feature_development",
  "status": "running",
  "current_state": "REQUIREMENT_ANALYSIS",
  "previous_state": null,
  "active_agent": "req_analyzer",
  "request": {
    "summary": null,
    "classification": "new_feature",
    "source_refs": [],
    "acceptance_criteria": []
  },
  "artifacts": {
    "requirement_brief": null,
    "supplied_implementation_plan": null,
    "spec": null,
    "tasks": null,
    "final_report": null,
    "plan_review_report": null,
    "exploration_report": null,
    "design_spec": null,
    "implementation_plan": null,
    "verification_plan": null,
    "test_execution_plan": null,
    "pre_test_execution_plan": null,
    "base_spec_test_manifest": null,
    "pre_test_report": null,
    "codebase_preparation_manifest": null,
    "implementation_report": null,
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
