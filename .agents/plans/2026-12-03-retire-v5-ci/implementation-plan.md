# Retire the pinned-v5 CI fixture and rebalance default-activation shards — implementation plan

Status: proposal pending user approval. Requirements: [spec.md](spec.md). Tasks: [tasks.md](tasks.md). Verification: [verification-plan.md](verification-plan.md).

## Verified current state

- CI run #96 (`0bceda5`): wall 4m47s. Jobs: `v5-compatibility-fixtures` 283 s (critical path), `default-activation` shards 54 / 233 / 171 / 59 s, `windows-knowledge-publication` 121 s, `harness-profile-validation` 79 s (51 s = 10 candidate methods), `validate` 65 s (31 s = 6 candidate methods).
- `prepare_v5_compatibility_fixture.py` overwrites 17 contract/model/role/skill files with commit `91c3c81` bytes and sets `CURRENT_DEFINITION_VERSION = 5`; nothing else references it (repo grep; historical plans/handoffs only mention the job name).
- Local run of every v5-only suite on the v6 tree, then the failing ones on a local pinned-v5 clone (same `0bceda5`):
  - Green on v6: all node suites except `nested-delegation-guard.test.mjs` (1 symlink `EPERM`, Windows); Python: advisor_reconciliation_runtime, validate_subagent_dispatch, planning_artifacts, pre_verification_plan, pre_efficiency_pilot, pre_partition_proposal/policy/aggregation, stage_clock, check_dispatch_return, run_cached_check, workflow_lifecycle_smoke, test_scope_selector_contract, scoped*, runtime_compatibility_audit, tester_stage (legacy classes skipped), build_test_execution_plan, contract_fingerprints, check_result_contract, prune_runtime_artifacts, resolve_knowledge_context, check_knowledge_targets, knowledge_activation, knowledge_worktree, audit_knowledge.
  - Fail on v6 **and** on local v5 → **ENV** (Windows absolute-path rule): `test_pre_partition_pilot.py` (2), `test_pre_partition_dispatch.py` (1). Green in CI run #96 on Linux.
  - Fail on v6, green on local v5 → fixture-dependent: contract_validators (16 instances), runtime_state_schema (17), candidate_integration (17 / 15 methods), knowledge_runtime (11), accept_context_handoff (4), select_optional_context (1), knowledge_delivery (1).
  - `test_knowledge_plan_controls.py` `test_b4_*` (3, `PermissionError` deleting `.git/objects`) are Windows-only and already run green in `validate`.
- Root causes (Expl-A/B/C, file:line in their reports):
  - **P** — template-derived delivery states carry a null policy placeholder; the v6 full validator requires a canonical `<wf>-evidence/knowledge-policy.json` pointer (`RUNTIME_CONTRACT.md:40-44`). Working construction: `test_runtime_state_schema.py` `FullValidatorKnowledgeEvidenceTests.setUp` (`status_preview` → saved policy evidence → `knowledge_bootstrap.fragment(pointer)`, ~`:875-908`). Hits contract_validators `HubWorkspace` (vp004/vp015/vp016), runtime_state_schema `materialize_valid_state` and hub/result builders, accept `assert_shape_valid_in_real_validator`, select vp006.
  - **V** — literal/mutation/expectation pinned to definition 5 or a v4→v5 migration.
  - **R** — mutation removes only the first `freshness_policy` occurrence; a second one remains (`TESTING_CONTRACT.md:116,302`).
  - **O** — `ORCHESTRATOR.md` no longer names `check_knowledge_targets.py` (v6 streamlined entrypoint); other rows already pin it in the operational contracts.
  - **C1** — candidate fixtures enter `PLAN_REVIEW` without the checked transition `bind_checked` requires (`knowledge_activation.py:207-224`); the existing `run_stages(active_v6=True)` branch already does it right (`test_knowledge_candidate_integration.py:1020-1035,1132-1158`).
  - **R1** — `test_knowledge_runtime.py` `enroll()` builds v2-pilot records; v6 delivery rejects the marker and core phases never call the pilot adapter (`workflow_definition.py:179-213`, `knowledge_runtime.py:98-110,476-487`).
  - **L** — `test_tester_stage.py` `OpenTests`/`CloseTests`/`TelemetryTests` (`skipIf(default_live_enabled())`) build legacy states, but the code they prove (open/close/telemetry/plan checks, `tester_stage.py:571-919`) is also reached by v6 core states after `verify_candidate_stage` returns `True`; `SummaryTests` and the whole file ran only in the v5 job.

## Decisions

**DEC-001 — Disposition rule.** DELETE when the proved path is reachable only under definition 5 (v5 contract bytes, v2-pilot enrollment, staged `--candidate-v6` mode, v4→v5 migration) or the test duplicates a CI-run v6 test; REWRITE when the behavior is shared with v6 production paths and lacks v6 coverage; ENV when it fails only on Windows. Historical-reader tests (REQ-004) are not touched.

**DEC-002 — One shared v6 policy fixture (fixes group P once).** Promote the policy materialization in `FullValidatorKnowledgeEvidenceTests.setUp` to one module-level helper in `test_runtime_state_schema.py` (that class then uses it too). It installs canonical policy evidence for the state's actual workflow ID inside the given root and sets `execution.project_knowledge` from `knowledge_bootstrap.fragment`. Callers whose validator root is not a Git workspace with ignored runtime must get one the same way `setUp` does (`test_check_knowledge_targets.Workspace(index=False)` + runtime exclude), because runtime evidence must be ignored and untracked. Every group-P rewrite calls this helper; none assigns a pointer by hand. Existing cross-test import pattern: tests already import helpers from `test_check_knowledge_targets` and `test_check_result_contract`.

**DEC-003 — Core-state tester fixture (group L).** CLI-level legacy tester tests are rewritten on a `StageFixture` variant whose state is a real active-v6 core state at tester open, produced with the candidate-integration lifecycle path that already opens/closes the real tester (`run_stages(lifecycle=True, active_v6=True)`, actual open/close at `test_knowledge_candidate_integration.py:~1411-1430`). Build it **once per class** and copy the workspace per test (`shutil.copytree`), so the class costs one lifecycle run, not one per test. Behavior that is a pure function (`plan_errors`, `pre_micro_reasons` reasons, `parse_usage`, `parse_interruptions`, `attempt_record`) is asserted by direct calls instead. A rewritten test never asserts pilot-only success (e.g. micro knowledge-path exclusion); for a core record it asserts `knowledge_scope_unverified`.

**DEC-004 — CI layout.**
- Delete job `v5-compatibility-fixtures`.
- New job `unit` (ubuntu-latest, `actions/checkout@v4` with `fetch-depth: 0`, Python 3.12, default working directory): every *move* row of §Inventory except candidate integration, one step per suite, in the v5 job's order, keeping each step's current name minus "staged …"/"(fixture)" wording where it describes the v5 lane. Node suites first (fast fail), then Python. The four `CI_ENROLLED` suites (`test_prune_runtime_artifacts.py`, `test_accept_context_handoff.py`, `test_select_optional_context.py`, `test_check_knowledge_targets.py`) keep their existing one-file `discover -p "<name>"` form (REQ-007).
- New job `candidate-integration` (same setup): one step `python -m unittest discover -s .agents/tests -p "test_knowledge_candidate_integration.py" -v`.
- `validate`: remove step "Test active v6 core lifecycle integration" (6 candidate methods). Everything else unchanged.
- `harness-profile-validation`: remove step "Test harness lifecycle and candidate regression paths" (10 candidate methods). Everything else unchanged.
- `default-activation`, `windows-knowledge-publication`, `on:` triggers: unchanged.
- Expected job times [INFERENCE from run #96 step times on Linux; v6 rewrites may shift them]: `unit` ≈ 150-170 s steps, `candidate-integration` ≈ 82 s (16 v6 methods today) + ≈ 50-60 s (10 rewritten) ≈ 140 s, shards ≈ 125 s, Windows 121 s. Expected wall ≈ 3 min (≤ 3m30s target, spec Q2).

**DEC-005 — WEIGHTS.** Replace every value with run-#96 seconds rounded to integers and update the comment to cite run #96 / `0bceda5`. Same 31 keys (verified equal to discovery):

| method (`test_` prefix omitted) | s | method | s |
|---|---|---|---|
| b4_explicit_static_reuse_across_completed_instances | 105 | b2_profile_explicit_rejected_review | 9 |
| b4_authoritative_production_and_test_remediation_sources | 102 | b3_signed_infrastructure_retry_extension_and_historical_replay | 9 |
| b3_delivery_redelivery_and_review_lifecycle | 62 | b2_profile_sealed_interruption_and_recovery | 9 |
| b4_actual_bind_pre_revision_and_supplied_plan | 47 | b2_profile_sealed_owner_retirement | 8 |
| active_direct_pre_revision | 11 | b2_profile_rejects_indexed_dependency_mismatch | 8 |
| active_scope_expanding_remediation | 11 | b1_profile_absent_lifecycle | 7 |
| b1_profile_preparation_lifecycle | 10 | active_greenfield_capture | 7 |
| b2_profile_protected_index_lifecycle | 10 | active_bug | 6 |
| b2_profile_rejects_indexed_artifact_mismatch | 10 | active_supplied_bug_plan | 6 |
| active_feature_with_preparation | 10 | current_templates_and_default_bootstrap_all_delivery_routes | 6 |
| b2_profile_rejects_indexed_review_report_mismatch | 9 | b2_profile_rejects_wrong_tester_projection | 6 |
| active_quick | 6 | b2_profile_rejects_invalid_context_evidence | 4 |
| b2_profile_rejected_mutation_requires_reconciliation | 4 | b2_profile_no_start_disposition | 4 |
| legacy_active_blocked_terminal_readable_and_code_review_excluded | 1 | v5_pilot_and_native_terminal_shape_without_git | 1 |
| active_early_cancellation_has_real_transition_lineage | 1 | active_legacy_tester_refuses_before_writing_evidence | 0 |
| staged_release_boundary_and_profile_reader_compatibility | 0 | | |

Planning check (run here with the real `partition`): run-#96 seconds per shard = 121.8 / 124.4 / 121.0 / 122.3 (current weights: 47.4 / 225.1 / 163.7 / 53.4). Floor is 104.8 s (one test), so 4 shards stay; 5 shards would only reach ≈ 105 s.

## Inventory of the v5 job (every step)

| v5 step (suite) | Action | Where after |
|---|---|---|
| Prepare pinned-v5 fixture | remove | — (script deleted) |
| `test_knowledge_candidate_routing.py`, `test_knowledge_documentation.py`, `test_knowledge_bootstrap.py`, `test_knowledge_scope.py`, `test_knowledge_plan_controls.py`, `test_knowledge_core.py`, `test_knowledge_native_enrollment.py`, `test_knowledge_recovery.py`, `test_runtime_state_publication.py`, `test_knowledge_core_task_guard.mjs`, `test_knowledge_native_guard.mjs` | drop (duplicate) | already whole-file in `validate` |
| 6 validator commands | drop (duplicate) | `validate` first step |
| Node: `.claude/hooks/enforce-agent-boundaries.test.js`, `.omp/extensions/enforce-agent-boundaries.test.mjs`, `jev/browser-decision-gate`, `jev/response-integrity`, `jev/bun-fetch.loopback`, `nested-delegation-guard`, `test_advisor_reconciliation*.mjs` + `test_advisor_review_lifecycle.mjs`, project-gate-bootstrap (both), `.omp/advisor-contract/tests/*.test.mjs` | move | `unit` |
| Python whole files: advisor_reconciliation_runtime, contract_validators, validate_subagent_dispatch, planning_artifacts, pre_verification_plan, pre_efficiency_pilot, pre_partition_{proposal,policy,dispatch,aggregation,pilot}, runtime_state_schema, stage_clock, check_dispatch_return, run_cached_check, workflow_lifecycle_smoke, test_scope_selector_contract, `test_scoped*.py`, runtime_compatibility_audit, tester_stage, build_test_execution_plan, contract_fingerprints, check_result_contract, prune_runtime_artifacts, accept_context_handoff, select_optional_context, check_knowledge_targets, resolve_knowledge_context, knowledge_delivery, knowledge_runtime, knowledge_activation, knowledge_worktree, audit_knowledge | move | `unit` |
| `test_knowledge_candidate_integration.py` | move | `candidate-integration` (whole file) |

Partial runs that stay where they are (harness-profile `-k vp` subsets, `test_tester_stage.ActiveV6OwnershipTests`, `test_knowledge_worktree.HarnessOccupantTests`, `validate`'s two `test_runtime_state_schema` classes, Windows steps) become small duplicates of `unit` whole-file runs; kept to leave those jobs' purpose unchanged.

## Disposition (tests that fail or never run on the v6 tree)

Method names omit `test_`. Everything not listed in a moved file is *move unchanged*.

**`test_contract_validators.py`** (Expl-B)
| Method | Group | Disposition / required outcome |
|---|---|---|
| vp004_no_runtime_state_definition_or_decision_script_consumes_the_log | P | REWRITE: good fixture via DEC-002 helper; valid/invalid verdicts unchanged by malformed log. |
| vp015_a_prompt_edit_reruns_selection_so_no_row_is_duplicated; vp015_composition_replay_appends_only_conditional_rows_after_the_mandatory_references; vp015_composition_replay_keeps_conditional_rows_one_contiguous_table_when_gaps_follow; vp015_references_helpers_ignore_pipe_lines_inside_a_fenced_gap_block; vp015_selector_exit_two_keeps_the_mandatory_only_dispatch_with_one_fallback_and_no_redispatch; vp016_plain_received_text_keeps_its_exact_bytes; vp016_published_fixture_state_yields_exactly_one_optional_row; vp016_single_string_transport_decodes_once_and_the_unchanged_helper_returns_matching_bytes | P/F | REWRITE `HubWorkspace` staged state with DEC-002 helper; additionally assert the preliminary intake publishes (so the exit-two case logs exactly one fallback). Assertions themselves unchanged. |
| vp014_knowledge_contract_and_role_text_literals | O | REWRITE: drop only the `ORCHESTRATOR.md` / `check_knowledge_targets.py` row; keep all other rows. |
| vp014_testing_contract_documents_version_5_migration_without_micro_tier_exemption | V | REWRITE: current-version literal built from `workflow_definition.CURRENT_DEFINITION_VERSION`; keep the historical-v5 wording and no-micro-exemption checks; rename (drop "version_5_migration"). |
| workflow_validator_rejects_missing_reuse_contract_declarations (freshness_policy) | R | REWRITE: mutation removes every occurrence of the marker; validator exits nonzero naming it. |
| workflow_validator_rejects_schema_version_other_than_definition_version | V | REWRITE: anchor and expected diagnostic derived from `CURRENT_DEFINITION_VERSION`; mutate to a different version; keep anchor-count assertion. |

**`test_runtime_state_schema.py`** (Expl-B)
| Method | Group | Disposition |
|---|---|---|
| persisted_state_accepts_approval_state_when_flag_matches; runtime_schema_validator_accepts_valid_persisted_state; vp002_hub_records_and_legacy_markers_validate_together_without_schema_bump; vp002_hub_shape_ignores_live_source_freshness; vp002_nonmatching_marker_values_stay_legacy_unchecked; vp002_result_contract_key_takes_precedence_over_hub_marker; vp010_agent_outputs_accepts_mixed_string_legacy_and_index_entries | P | REWRITE: `materialize_valid_state` (and hub/result builders) use the DEC-002 helper. |
| vp001_all_templates_have_workflow_definition_version_5 | V | REWRITE: all four templates and state-model headers equal `CURRENT_DEFINITION_VERSION`; rename. |
| preparation_schema_and_all_workflow_v4_migration | V | REWRITE: version expectation = current; rename to the topology it checks; no migration claim. |
| vp009d_migrated_record_validates_and_preserves_fields | V | DELETE (retired active v4→v5 migration; relabeling to 6 is forbidden). |
| cr004_migrated_record_reentering_pre_with_not_started_and_plan_validates | V | REWRITE as a freshly initialized policy-valid v6 PRE state with the same status/source/plan; the negative consumer of `_migrated_pre_entry_state` must still fail for its intended reason only. |
| `skipUnless(V6_ACTIVE)` on `FullValidatorKnowledgeEvidenceTests`; `not V6_ACTIVE` skip branch (~`:830`) | — | remove (dead under v6-only CI). |

**`test_accept_context_handoff.py`** — 4 × vp001 (`matching_tuple…`, `empty_cited_paths…`, `producer_gaps_stay_literal…`, `producer_supplied_acceptance_fields…`): REWRITE `assert_shape_valid_in_real_validator` with DEC-002 (P).
**`test_select_optional_context.py`** — vp006_fixture_state_is_valid_under_the_real_runtime_validator: REWRITE with DEC-002 in `validator_root` (P).
**`test_knowledge_delivery.py`** — mutation_epoch_changes_without_git: REWRITE on a valid active-v6 delivery record (DEC-002 policy + valid closed-boundary/result evidence); epoch changes after an accepted mutation. Adding only the version field is insufficient (Expl-A D1).

**`test_knowledge_candidate_integration.py`** (Expl-A, C1)
| Method | Disposition |
|---|---|
| candidate_preparation_to_atomic_completion; candidate_bug_lifecycle; candidate_quick_lifecycle; candidate_pre_revision_and_rebind; candidate_scope_expanding_remediation_approval | DELETE (duplicated by default-activation `active_feature_with_preparation`, `active_bug`, `active_quick`, `active_direct_pre_revision`, `active_scope_expanding_remediation`) |
| all_six_core_stages_accept_verified_success_and_failure | REWRITE via `run_stages(lifecycle=True, active_v6=True)`, keeping the distinct failure cases |
| candidate_review_findings_and_production_remediation; candidate_review_findings_and_test_only_remediation; candidate_advisor_only_findings_route; candidate_blocked_implementation_resume; recovered_no_start_can_block_and_cancel_without_fabricated_return | REWRITE: pass `active_v6=True`, keep the route flags/assertions |
| disabled_checked_intent_all_delivery_names; interrupted_native_execution_recovery_and_retry; claimed_native_veto_recovery_and_retry; v20_initial_registry_conflict_survives_activation_adapter | REWRITE `exercise_disabled_intent` to publish the real checked transition and ordinary approval before binding (as `run_stages(active_v6=True)`); keep method-specific assertions |
| `default_live_enabled()` skip branches (~`:563`, `:888`, `:1023`) | remove |

**`test_knowledge_runtime.py`** (Expl-A/C, R1): DELETE greenfield_bootstrap_and_cross_workflow_consume, pending_and_post_review_drift, missing_and_tampered_evidence_and_scope, terminal_missing_receipt_and_historical_stability, legacy_deferral_without_empty_index, legacy_v1_and_code_review_excluded, pending_not_allowed_in_final_testing, native_boundary_rejects_wrong_baseline_and_unreconciled_dispatch, native_multi_dispatch_staging_remediation_and_review, revision_candidate_and_rebind (pilot-only adapter; v6 core has its own checks, e.g. `test_knowledge_core.py` pending/findings). REWRITE native_testing_tier_uses_only_verified_production_scope as a direct `pre_micro_reasons` call on a core record asserting `knowledge_scope_unverified` (the core-reachable part). Keep marker_without_state_blocks unchanged (green on v6; stale-marker refusal). Remove pilot-only helpers left unused.

**`test_tester_stage.py`** (Expl-C, L; DEC-003)
| Method | Disposition |
|---|---|
| OpenTests: vp001_open_testing_fixture_o1, vp001_omitted_report_uses_state_implementation_report, vp001_report_path_rule_and_missing_report, vp002_open_refuses_invalid_state_without_side_effects, vp003_* (4), cr004_non_json_or_non_object_plan_is_not_dispatchable, cr003_failed_state_replace_commits_nothing, pre_open_fixture_o2, pre_open_refuses_testing_only_arguments | REWRITE on the DEC-003 core fixture |
| vp007_draft_and_unresolved_plans_are_not_dispatchable | REWRITE as direct `plan_errors` calls (+ one open-level refusal on the core fixture) |
| vp008_micro_claim_is_accepted_only_under_dec005 | REWRITE: individual reasons via direct `pre_micro_reasons`; core record yields `knowledge_scope_unverified`; no pilot acceptance claim |
| CloseTests: vp003_vp004_close_matches_checker_verdicts_and_never_claims_acceptance, close_without_a_recorded_attempt_is_refused | REWRITE on the core fixture (the second only if the token guard is reachable after core validation; otherwise DELETE with that evidence) |
| CloseTests: pre_report_with_matching_token_delivers, cr001_repeated_close_does_not_restamp_a_delivered_return | DELETE (covered by candidate-integration actual PRE delivery and harness repeat-close, `:2605-2648`) |
| TelemetryTests: vp005_one_record_per_attempt_with_unknowns_null, vp005_usage_json_records_only_supplied_values, interruption_flags | REWRITE as direct `attempt_record` / `parse_usage` / `parse_interruptions` calls (conflicting-flag close on the core fixture) |
| TelemetryTests: vp005_unwritable_metrics_path_does_not_change_the_verdict, vp006_redispatch_appends_and_marks_superseded_attempt | REWRITE on the core fixture (redispatch = reopen before claim, then claim and deliver) |
| `skipIf(default_live_enabled())` decorators; `skipUnless` on ActiveV6OwnershipTests | remove |

**`test_knowledge_bootstrap.py`** — DELETE `vp024_v5_switch_does_not_enroll_harness` (`skipIf(default_live_enabled())`, ~`:360`); remove the v5 skip branch in `pinned_profile_fresh_bootstrap_and_no_downgrade` (~`:83`).

**ENV, unchanged:** `test_pre_partition_pilot.py` (schema_complete_but_never_runtime_certified, workspace_collision), `test_pre_partition_dispatch.py` (missing_worktree_root_rejected), `nested-delegation-guard.test.mjs` (pre-spawn refuses symlinked support directory), `test_knowledge_plan_controls.py` b4_* — Windows path/symlink/permission behavior; Linux CI green in run #96.

## Change map

| ID | Target | Action | Intent | REQ |
|---|---|---|---|---|
| CHG-001 | `.agents/tests/test_runtime_state_schema.py` (+ callers in `test_contract_validators.py`, `test_accept_context_handoff.py`, `test_select_optional_context.py`, `test_knowledge_delivery.py`) | modify | DEC-002 helper and every group-P rewrite; schema V rewrites/deletion. | REQ-003 |
| CHG-002 | `.agents/tests/test_contract_validators.py` | modify | O, V, R rewrites per §Disposition. CI-shape tests untouched. | REQ-003, REQ-007 |
| CHG-003 | `.agents/tests/test_knowledge_candidate_integration.py` | modify | C1: 5 deletions, 10 rewrites, dead skip branches. | REQ-003, REQ-005 |
| CHG-004 | `.agents/tests/test_knowledge_runtime.py`, `test_knowledge_bootstrap.py` | modify | R1 deletions + one rewrite; bootstrap v5-only test/branch removal. | REQ-003, REQ-004 |
| CHG-005 | `.agents/tests/test_tester_stage.py` | modify | DEC-003 fixture; L rewrites/deletions; decorators removed. | REQ-003 |
| CHG-006 | `.github/workflows/agent-contracts.yml` | modify | DEC-004 layout. | REQ-001, REQ-002, REQ-005, REQ-007, REQ-008 |
| CHG-007 | `.agents/tests/prepare_v5_compatibility_fixture.py` | remove | REQ-001. | REQ-001 |
| CHG-008 | `.agents/scripts/unittest_shard.py` `WEIGHTS` | modify | DEC-005. | REQ-006 |

CHG-001..005 are test artifacts (tester, TASK-002); CHG-006..008 are CI/script changes (implementer, TASK-003).

## Material constraints / handoff

- **Order:** TASK-002 (tests green on the v6 tree) before TASK-003 removes the v5 lane, so no test loses its only CI home while still red. CHG-008 is independent.
- **Preserve:** REQ-004 historical-reader tests byte-unchanged; the four `CI_ENROLLED` one-file steps; `default-activation` matrix/`--of 4`; Windows job; harness `if: ${{ !cancelled() }}` on remaining steps; production scripts and contract text (REQ-009).
- **No weakening:** a rewrite keeps the original assertions except where §Disposition names the change; negative cases must fail for their intended diagnostic (assert the message, not only nonzero exit).
- **Rollback:** revert the commit; nothing persisted changes.
- **Completion:** all `always` VPs green; VP-013 needs a PR run (spec Q2).

## Knowledge declaration

```yaml
knowledge_bootstrap: false
knowledge_targets: []
knowledge_registry_changes: []
no_knowledge_rationale:
  - capability: unmapped
    code: no_capability
    capture_class: non_capability
    paths: [.github/workflows/agent-contracts.yml, .agents/scripts/unittest_shard.py, .agents/tests/]
    note: CI layout, shard weights and test fixtures only; no production behavior or contract change.
```
