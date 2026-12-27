# State Model — Bug Resolution

`name: wf_bug_resolving` · `schema_version: 6`

Resolve a verified defect or regression through bug clarification, impact exploration, evidence-based root-cause assessment, approved fixing, tester verification, and review.

- **Initial state:** `BUG_ANALYSIS`
- **Terminal states:** `COMPLETED`, `CANCELLED`

> Authoritative state model in Markdown so any tool or harness can follow it by reading. Each state lists its agent, expected outputs, and allowed events; the transition table below defines every legal move and its guard. The orchestrator (main agent) maintains the runtime state manually — there is no automatic engine, so treat this as the checklist of record.

## States

`PRE_IMPLEMENT_TESTING` is the tester-owned spec-first baseline phase between approval and production mutation; `TESTING` remains the final post-implementation gate and consumes the orchestrator's inline verification mapping/handoff. Both phases are defined in [`ORCHESTRATOR.md`](../contracts/TESTING_CONTRACT.md#two-phase-testing-contract).

`compile_validation` and `test_report` may record `executed` or valid `reused` evidence; selected obligations do not pass without current execution or valid same-workflow origin evidence.

| State | Agent | Approval | Terminal |
|---|---|---|---|
| `BUG_ANALYSIS` | `req_analyzer` | — | — |
| `CLARIFICATION_REQUIRED` | `main` | — | — |
| `IMPACT_EXPLORATION` | `explorer` | — | — |
| `ROOT_CAUSE_ASSESSMENT` | `explorer` | — | — |
| `COMPLEXITY_ASSESSMENT` | `main` | — | — |
| `QUICK_FIX_PLANNING` | `planner` | — | — |
| `FIX_PLANNING` | `planner` | — | — |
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

### `BUG_ANALYSIS`

Build a normalized bug brief and review any supplied fix or implementation plan for reuse.

- **Agent:** `req_analyzer`
- **Approval required:** no
- **Expected outputs:** `bug_brief`, `facts`, `clues`, `hypotheses`, `blocking_questions`, `planning_classification_hint`, `supplied_plan_review`, `plan_reuse_recommendation`
- **Allowed events:** `bug_brief_ready`, `quick_fix_candidate`, `clarification_needed`, `blocked`, `cancelled`
- **Metadata · raw context:** `user_prompt`, `source_snapshots`, `agent_outputs`
- **Metadata · additional context:** `user_clarifications`, `constraints`, `workflow_selection`

### `CLARIFICATION_REQUIRED`

Obtain missing reproduction, expected behavior, environment, scope, or access information.

- **Agent:** `main`
- **Approval required:** no
- **Expected outputs:** `user_clarifications`
- **Allowed events:** `clarification_received`, `cancelled`
- **Metadata · raw context:** `user_prompt`
- **Metadata · additional context:** `user_clarifications`, `notes`

### `IMPACT_EXPLORATION`

Trace affected code paths, data flows, contracts, dependencies, and blast radius using indexed tools when available.

- **Agent:** `explorer`
- **Approval required:** no
- **Expected outputs:** `exploration_report`, `affected_symbols`, `impact_map`, `evidence_gaps`
- **Allowed events:** `impact_mapped`, `blocked`, `cancelled`
- **Metadata · raw context:** `agent_outputs`
- **Metadata · additional context:** `repository_rules`, `project_skills`, `constraints`, `notes`

### `ROOT_CAUSE_ASSESSMENT`

Evaluate root-cause hypotheses against codebase and bug evidence without modifying the workspace.

- **Agent:** `explorer`
- **Approval required:** no
- **Expected outputs:** `root_cause_report`, `supported_hypotheses`, `rejected_hypotheses`, `remaining_gaps`
- **Allowed events:** `evidence_sufficient`, `more_evidence_needed`, `user_evidence_needed`, `blocked`, `cancelled`
- **Metadata · raw context:** `source_snapshots`, `agent_outputs`
- **Metadata · additional context:** `repository_rules`, `project_skills`, `user_clarifications`, `constraints`, `notes`

### `COMPLEXITY_ASSESSMENT`

Classify the verified bug by change complexity and operational risk, then select a lightweight or full planning path. Record `planning.mode` (`quick_fix` or `full`) on every exit to planning or `PLAN_REVIEW`, including `provided_plan_ready`, using the same complexity criteria; `escalate_to_full_planning` later sets it to `full`.

- **Agent:** `main`
- **Approval required:** no
- **Expected outputs:** `planning_complexity`, `risk_level`, `planning_mode`, `planning_rationale`, `escalation_triggers`, `execution_profile`, `supplied_plan_validation`
- **Allowed events:** `quick_fix_selected`, `full_planning_selected`, `clarification_needed`, `blocked`, `provided_plan_ready`, `cancelled`
- **Metadata · raw context:** `source_snapshots`, `agent_outputs`
- **Metadata · additional context:** `repository_rules`, `project_skills`, `user_clarifications`, `constraints`, `notes`

### `QUICK_FIX_PLANNING`

Create or revise a concise four-artifact planning set for a deterministic, localized, low-risk bug. Persist separate spec, implementation-plan, tasks, and verification-plan Markdown artifacts; keep the implementation plan compact and exclude verification-plan content. `quick_fix_brief` and `fix_plan` remain aliases to the implementation-plan artifact.

- **Agent:** `planner`
- **Approval required:** no
- **Expected outputs:** `spec`, `implementation_plan`, `tasks`, `verification_plan`, `quick_fix_brief`, `requested_fix_scope`, `expected_code_change`, `validation_strategy`, `risk_check`
- **Allowed events:** `quick_plan_ready`, `plan_revision_ready`, `escalate_to_full_planning`, `clarification_needed`, `blocked`, `cancelled`
- **Metadata · raw context:** `agent_outputs`
- **Metadata · additional context:** `repository_rules`, `project_skills`, `constraints`, `notes`

### `FIX_PLANNING`

Create or revise the smallest safe four-artifact fix plan grounded in the confirmed bug contract, impact map, and root-cause evidence. Preserve supplied-plan decisions while normalizing separate spec, implementation-plan, tasks, and verification-plan Markdown artifacts. Capture solution decisions, affected targets, dependencies, constraints, and risks as a change map; leave statement-level coding choices to `implementer`.

- **Agent:** `planner`
- **Approval required:** no
- **Expected outputs:** `spec`, `implementation_plan`, `tasks`, `verification_plan`, `fix_plan`, `requested_fix_scope`, `validation_strategy`, `plan_questions`
- **Allowed events:** `plan_ready`, `plan_revision_ready`, `clarification_needed`, `blocked`, `cancelled`
- **Metadata · raw context:** `agent_outputs`
- **Metadata · additional context:** `repository_rules`, `project_skills`, `constraints`, `notes`

### `PLAN_REVIEW`

Present the four planning artifacts, expected behavior, risks, validation, and scope for explicit user approval.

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

Create or normalize the minimal spec-first test baseline from the approved `verification_plan` and return `base_spec_test_manifest` plus `pre_test_report`; a bug reproducer is the preferred baseline artifact. Observations (`expected_red`, `passed`, `not_executed`, `blocked`) are readiness data for initial `IMPLEMENTATION`, never final evidence. Zero-obligation scope still runs this state with an empty manifest.

- **Agent:** `tester`
- **Approval required:** no
- **Expected outputs:** `pre_test_report`, `base_spec_test_manifest`, `test_artifacts`
- **Allowed events:** `baseline_ready`, `test_artifact_failure`, `pre_testing_blocked`, `spec_or_scope_change_required`, `cancelled`
- The PRE source is `IMPLEMENTATION` for the initial implementation only. Review remediation proceeds directly to `REMEDIATION`, then final `TESTING`.
- Approved [PRE units](../contracts/RUNTIME_RECOVERY_CORRECTION.md#multi-unit-pre) run as sequential tester attempts; `baseline_ready` reports only the complete fresh aggregate, and `test_artifact_failure` returns to the failing unit.
- **Metadata · raw context:** `agent_outputs`
- **Metadata · additional context:** `repository_rules`, `project_skills`, `constraints`, `notes`

### `IMPLEMENTATION`

Implement the approved fix without expanding scope. Re-running the approved `base_spec_test_manifest` commands is execute-only local feedback recorded as `implementation_feedback`; it is not final evidence.

- **Agent:** `implementer`
- **Approval required:** no
- **Expected outputs:** `changed_files`, `implementation_report`, `documentation_updates`, `comment_coverage`, `compile_validation`
- **Allowed events:** `fix_ready`, `compile_failed`, `blocked`, `cancelled`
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

Review the fix for correctness, regression risk, side effects, compatibility, and compliance with project rules.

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
Address accepted review findings within the approved remediation scope.

- **Agent:** `implementer`
- **Approval required:** no
- **Expected outputs:** `remediated_findings`, `remediation_report`, `documentation_updates`, `comment_coverage`, `compile_validation`
- **Allowed events:** `remediation_ready`, `compile_failed`, `blocked`, `cancelled`
- **Metadata · raw context:** `agent_outputs`
- **Metadata · additional context:** `constraints`, `notes`

### `BLOCKED`

Resolve missing evidence, access, tooling, approval, or scope blockers while preserving current bug context.

- **Agent:** `main`
- **Approval required:** no
- **Expected outputs:** `blocker_resolution`, `resume_target`
- **Allowed events:** `resume_analysis`, `resume_exploration`, `resume_implementation`, `resume_complexity_assessment`, `resume_quick_planning`, `resume_full_planning`, `resume_pre_testing`, `resume_codebase_preparation`, `resume_testing`, `resume_remediation_approval`, `cancelled`
- **Metadata · raw context:** `agent_outputs`
- **Metadata · additional context:** `user_clarifications`, `constraints`, `notes`

### `COMPLETED`

Write and record a concise final report with requirement-by-requirement `completed`, `not completed`, or `open` status and evidence references, alongside the resolved behavior, changed scope, verification, review outcome, and residual risks. When production code changed, completion requires successful compile/build evidence and a passing impact-selected tester report.

- **Agent:** `main`
- **Approval required:** no
- **Expected outputs:** `final_report`
- **Terminal:** yes
- **Metadata · raw context:** `agent_outputs`
- **Metadata · additional context:** `constraints`, `notes`

### `CANCELLED`

Record cancellation or rejection without further modification.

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
| `BUG_ANALYSIS` | `clarification_needed` | `blocking_bug_information_missing` | `CLARIFICATION_REQUIRED` |
| `CLARIFICATION_REQUIRED` | `clarification_received` | `user_response_recorded_and_resume_state_is_bug_analysis` | `BUG_ANALYSIS` |
| `BUG_ANALYSIS` | `bug_brief_ready` | `actual_and_expected_behavior_sufficiently_defined` | `IMPACT_EXPLORATION` |
| `BUG_ANALYSIS` | `quick_fix_candidate` | `deterministic_local_issue_with_verified_location_expected_behavior_and_change_condition` | `COMPLEXITY_ASSESSMENT` |
| `IMPACT_EXPLORATION` | `impact_mapped` | `affected_paths_and_dependencies_identified` | `ROOT_CAUSE_ASSESSMENT` |
| `ROOT_CAUSE_ASSESSMENT` | `more_evidence_needed` | `additional_codebase_evidence_can_resolve_gap` | `IMPACT_EXPLORATION` |
| `ROOT_CAUSE_ASSESSMENT` | `user_evidence_needed` | `missing_external_or_reproduction_evidence` | `CLARIFICATION_REQUIRED` |
| `ROOT_CAUSE_ASSESSMENT` | `evidence_sufficient` | `root_cause_or_fix_condition_supported_by_evidence` | `COMPLEXITY_ASSESSMENT` |
| `COMPLEXITY_ASSESSMENT` | `quick_fix_selected` | `all_quick_fix_eligibility_checks_pass_and_no_escalation_trigger_present` | `QUICK_FIX_PLANNING` |
| `COMPLEXITY_ASSESSMENT` | `full_planning_selected` | `complexity_or_risk_requires_full_planning` | `FIX_PLANNING` |
| `COMPLEXITY_ASSESSMENT` | `provided_plan_ready` | `supplied_plan_review_recommends_reuse_and_verified_scope_root_cause_risk_and_validation_are_covered_and_verification_scope_complete_and_planning_mode_recorded` | `PLAN_REVIEW` |
| `COMPLEXITY_ASSESSMENT` | `clarification_needed` | `planning_classification_depends_on_missing_information_and_resume_state_recorded` | `CLARIFICATION_REQUIRED` |
| `COMPLEXITY_ASSESSMENT` | `blocked` | `blocker_recorded` | `BLOCKED` |
| `QUICK_FIX_PLANNING` | `quick_plan_ready` | `concise_scope_change_and_validation_are_complete_and_no_escalation_trigger_present_and_verification_plan_complete` | `PLAN_REVIEW` |
| `QUICK_FIX_PLANNING` | `plan_revision_ready` | `pre_revision_delta_within_approved_production_and_verification_scope_and_approved_expected_results_and_public_contracts_unchanged_and_no_preparation_or_reconciliation_required` | `PRE_IMPLEMENT_TESTING` |
| `QUICK_FIX_PLANNING` | `escalate_to_full_planning` | `new_cross_cutting_risk_or_scope_uncertainty_discovered` | `FIX_PLANNING` |
| `QUICK_FIX_PLANNING` | `clarification_needed` | `blocking_quick_plan_question_present_and_resume_state_recorded` | `CLARIFICATION_REQUIRED` |
| `QUICK_FIX_PLANNING` | `blocked` | `blocker_recorded` | `BLOCKED` |
| `FIX_PLANNING` | `plan_ready` | `no_blocking_plan_questions_and_verification_plan_complete` | `PLAN_REVIEW` |
| `FIX_PLANNING` | `plan_revision_ready` | `pre_revision_delta_within_approved_production_and_verification_scope_and_approved_expected_results_and_public_contracts_unchanged_and_no_preparation_or_reconciliation_required` | `PRE_IMPLEMENT_TESTING` |
| `PLAN_REVIEW` | `changes_requested` | `user_requested_plan_changes_and_planning_mode_is_quick_fix` | `QUICK_FIX_PLANNING` |
| `PLAN_REVIEW` | `changes_requested` | `user_requested_plan_changes_and_planning_mode_is_full` | `FIX_PLANNING` |
| `PLAN_REVIEW` | `approved` | `explicit_user_plan_approval_and_production_and_verification_scope_recorded_and_knowledge_declaration_valid_and_preparation_targets_declared` | `PREPARE_CODEBASE` |
| `PLAN_REVIEW` | `approved` | `explicit_user_plan_approval_and_production_and_verification_scope_recorded_and_knowledge_declaration_valid_and_no_preparation_targets_declared` | `PRE_IMPLEMENT_TESTING` |
| `PLAN_REVIEW` | `rejected` | `user_rejected_plan` | `CANCELLED` |
| `PRE_IMPLEMENT_TESTING` | `baseline_ready` | `pre_test_report_ready_and_manifest_recorded_and_pre_source_is_implementation` | `IMPLEMENTATION` |
| `PREPARE_CODEBASE` | `codebase_prepared` | `scaffold_manifest_recorded_and_created_surfaces_match_approved_plan_and_all_targets_accounted_for_and_compile_evidence_valid` | `PRE_IMPLEMENT_TESTING` |
| `PREPARE_CODEBASE` | `preparation_blocked` | `preparation_blocker_recorded_with_resume_target` | `BLOCKED` |
| `PRE_IMPLEMENT_TESTING` | `test_artifact_failure` | `approved_test_only_correction_scope_available` | `PRE_IMPLEMENT_TESTING` |
| `PRE_IMPLEMENT_TESTING` | `pre_testing_blocked` | `pre_testing_blocker_recorded_with_resume_target` | `BLOCKED` |
| `PRE_IMPLEMENT_TESTING` | `spec_or_scope_change_required` | `spec_change_recorded_and_pre_source_is_implementation_and_planning_mode_is_quick_fix` | `QUICK_FIX_PLANNING` |
| `PRE_IMPLEMENT_TESTING` | `spec_or_scope_change_required` | `spec_change_recorded_and_pre_source_is_implementation_and_planning_mode_is_full` | `FIX_PLANNING` |
| `IMPLEMENTATION` | `compile_failed` | `compile_failure_within_approved_scope` | `IMPLEMENTATION` |
| `IMPLEMENTATION` | `fix_ready` | `approved_fix_applied_with_required_documentation_complete_and_comment_coverage_assessed_and_compile_evidence_valid` | `TESTING` |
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
| `CODE_REVIEW` | `review_accepted` | `expected_behavior_restored_and_no_blocking_findings_and_knowledge_targets_reconciled` | `COMPLETED` |
| `REMEDIATION` | `compile_failed` | `compile_failure_within_approved_scope` | `REMEDIATION` |
| `REMEDIATION` | `remediation_ready` | `accepted_findings_addressed_with_required_documentation_complete_and_comment_coverage_assessed_and_compile_evidence_valid` | `TESTING` |
| `BUG_ANALYSIS` | `blocked` | `blocker_recorded` | `BLOCKED` |
| `IMPACT_EXPLORATION` | `blocked` | `blocker_recorded` | `BLOCKED` |
| `ROOT_CAUSE_ASSESSMENT` | `blocked` | `blocker_recorded` | `BLOCKED` |
| `FIX_PLANNING` | `blocked` | `blocker_recorded` | `BLOCKED` |
| `IMPLEMENTATION` | `blocked` | `blocker_recorded` | `BLOCKED` |
| `CODE_REVIEW` | `blocked` | `blocker_recorded` | `BLOCKED` |
| `REMEDIATION` | `blocked` | `blocker_recorded` | `BLOCKED` |
| `BLOCKED` | `resume_analysis` | `analysis_blocker_resolved` | `BUG_ANALYSIS` |
| `BLOCKED` | `resume_exploration` | `exploration_blocker_resolved` | `IMPACT_EXPLORATION` |
| `BLOCKED` | `resume_implementation` | `implementation_blocker_resolved_and_scope_approved` | `IMPLEMENTATION` |
| `BLOCKED` | `resume_testing` | `testing_blocker_resolved_and_verification_scope_authoritative` | `TESTING` |
| `BLOCKED` | `resume_pre_testing` | `pre_testing_blocker_resolved_and_resume_target_is_pre_implement_testing_and_verification_scope_authoritative` | `PRE_IMPLEMENT_TESTING` |
| `BLOCKED` | `resume_codebase_preparation` | `preparation_blocker_resolved_and_resume_target_is_prepare_codebase` | `PREPARE_CODEBASE` |
| `BLOCKED` | `resume_remediation_approval` | `scope_expansion_decision_ready_for_user_approval` | `REMEDIATION_APPROVAL` |
| `CLARIFICATION_REQUIRED` | `cancelled` | `user_cancelled` | `CANCELLED` |
| `BUG_ANALYSIS` | `cancelled` | `user_cancelled` | `CANCELLED` |
| `FIX_PLANNING` | `clarification_needed` | `blocking_plan_questions_present_and_resume_state_recorded` | `CLARIFICATION_REQUIRED` |
| `CLARIFICATION_REQUIRED` | `clarification_received` | `user_response_recorded_and_resume_state_is_fix_planning` | `FIX_PLANNING` |
| `PREPARE_CODEBASE` | `cancelled` | `user_cancelled` | `CANCELLED` |
| `PRE_IMPLEMENT_TESTING` | `cancelled` | `user_cancelled` | `CANCELLED` |
| `IMPLEMENTATION` | `cancelled` | `user_cancelled` | `CANCELLED` |
| `TESTING` | `cancelled` | `user_cancelled` | `CANCELLED` |
| `CODE_REVIEW` | `cancelled` | `user_cancelled` | `CANCELLED` |
| `REMEDIATION` | `cancelled` | `user_cancelled` | `CANCELLED` |
| `BLOCKED` | `cancelled` | `user_cancelled` | `CANCELLED` |
| `CLARIFICATION_REQUIRED` | `clarification_received` | `user_response_recorded_and_resume_state_is_complexity_assessment` | `COMPLEXITY_ASSESSMENT` |
| `CLARIFICATION_REQUIRED` | `clarification_received` | `user_response_recorded_and_resume_state_is_quick_fix_planning` | `QUICK_FIX_PLANNING` |
| `BLOCKED` | `resume_complexity_assessment` | `classification_blocker_resolved` | `COMPLEXITY_ASSESSMENT` |
| `BLOCKED` | `resume_quick_planning` | `quick_planning_blocker_resolved` | `QUICK_FIX_PLANNING` |
| `BLOCKED` | `resume_full_planning` | `full_planning_blocker_resolved` | `FIX_PLANNING` |
| `IMPACT_EXPLORATION` | `cancelled` | `user_cancelled` | `CANCELLED` |
| `ROOT_CAUSE_ASSESSMENT` | `cancelled` | `user_cancelled` | `CANCELLED` |
| `COMPLEXITY_ASSESSMENT` | `cancelled` | `user_cancelled` | `CANCELLED` |
| `QUICK_FIX_PLANNING` | `cancelled` | `user_cancelled` | `CANCELLED` |
| `FIX_PLANNING` | `cancelled` | `user_cancelled` | `CANCELLED` |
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
  "workflow_name": "wf_bug_resolving",
  "status": "running",
  "current_state": "BUG_ANALYSIS",
  "previous_state": null,
  "active_agent": "req_analyzer",
  "request": {
    "summary": null,
    "classification": "bug_fix",
    "source_refs": [],
    "bug_id": null,
    "priority": null
  },
  "bug": {
    "reproduction_steps": [],
    "actual_result": null,
    "expected_result": null,
    "environment": null,
    "facts": [],
    "clues": [],
    "hypotheses": [],
    "impact": []
  },
  "artifacts": {
    "bug_brief": null,
    "supplied_fix_plan": null,
    "spec": null,
    "implementation_plan": null,
    "tasks": null,
    "final_report": null,
    "plan_review_report": null,
    "exploration_report": null,
    "root_cause_report": null,
    "quick_fix_brief": null,
    "fix_plan": null,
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
  "history": [],
  "planning": {
    "complexity": "unknown",
    "risk_level": "unknown",
    "mode": "undecided",
    "rationale": [],
    "escalation_triggers": [],
    "execution_profile": {
      "preferred_model": null,
      "preferred_reasoning_effort": null,
      "selected_agent_type": null,
      "fallback_agent_type": "planner"
    }
  }
}
```
