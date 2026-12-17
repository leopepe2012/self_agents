# Retire B/F implementation plan

**Goal:** satisfy [the spec](spec.md) with one Python/Node/schema cutover, not a compatibility layer. [Inventory](inventory.md) establishes group order. [Tasks](tasks.md) owns dispatch scope; [verification](verification-plan.md) owns assertions and commands. No delivery work before approval.

## Branch decisions before deletion

Paths below are relative to `.agents/scripts/` unless indicated. D = default unprofiled v6, H = Harness. Names after a semicolon identify callers or observed consumers. A negative guard against foreign fields is not a reader for the retired profile. Keep unrelated versions such as result-contract/v1, correction event v1, tester-abandonment/v1 and scope-check/v1. Never remove a module on name alone.

| Source: symbol or branch | Classification and reachability |
|---|---|
| workflow_definition.py:82–129 | **delete-B** constants, switches, b_family_profile and b4_profile; **delete-F** FLEX_CONTRACT_PROFILE (no separate F writer switch exists); **rewrite-to-S** every b2_profile, b3_profile and flex_profile use to existing s_profile. All three residual sets are exactly S; remove predicates, not aliases. **keep-H** harness_profile. |
| workflow_definition.py:core_contract_profile, lifecycle_kind | **keep-D/H/S**. Check explicit allowlist before profile-specific field checks so populated retired pins (even with a window or open token) hit the existing unsupported-explicit exception just like arbitrary unknowns. Distinguish absence from explicit null. Reject planner fields on every survivor, retry/open/correction fields off S, malformed S pointers, deferred rows and mixed native/occupant identities. Bare S inspection is not pin proof. Keep native/pilot exclusions. |
| workflow_definition.py:plan_check_contract, profile_history_required, require_profile_writer, s_fresh_eligible, fresh_core_profile | **delete-B** v3/v4, forced strict history, writer branches and conflicts. **keep-D/H/S** profile validation before v2/default-history selection; S writer off, active-v6 and H exclusion, H opt-in, otherwise no pin. Callers: activation, transition history, bootstrap and context. |
| knowledge_bootstrap.py:verify_default_policy, initial_profile, propose, _publish_checked | **delete-F** pristine bypass; **delete-B** policy selection. **rewrite-to-S** pin_from_config only on fresh exact S; validate explicit identities before replay or falling back to ordinary policy checks. **keep-D/H/S** initialized-policy verification, retained-retry-file veto, H worktree/occupant, raw state CAS and exact replay. No implicit selection via config. |
| knowledge_candidate_validation.py:_candidate_errors | **delete-B** registration_history/recovery_observation. **rewrite-to-S** writer, verified policy/reservation and correction projection. **keep-D/H** foreign reservation rejection and common plan/state checks. Called for publication and retained validation. |
| ../orchestration/runtime-state.common.schema.json:282–287 | **delete-B/F** only the five enum members. Search of all contract_profile/profile literals found no second conditional enum. **keep-D/H/S** optional pin, S fields, current templates. validate_runtime_state.py:604–608 already checks S-specific shapes via core_contract_profile; no duplicate selector. |
| knowledge_core.py:context, _closed:135–470 | **delete-B** bound planner snapshot checks and positive mutation_delta acceptance (continue rejecting such pins), untyped B2 correction fallback. **rewrite-to-S** protected resolution shape, claims, interrupted evidence, retained return/index checks, successor counts, prefix-adjusted limits, dormant grants, pending reservation, correction fold and drift equivalence. **keep-D/H** ordinary v1, dependencies, lease/window veto, owner epochs; replay must still reject mixed shapes. |
| knowledge_core.py:post_retry_eligible, s_post_retry_eligible, check_retry_predecessor, flex_retry_authority, check_dispatch_schedule | **delete-F** only ordinal-2 alternative; **keep-H** qualified attempt 2, **keep-D** reservation and two-attempt rules. **rewrite-to-S** s_retry_authority for physical and logical schedules, including historical checks: genuine failed accepted delivery after writer, same authority and verification, no eligibility derived from retirement; S ordinal bounded by capacity, not two. |
| knowledge_core.py:require_flex_tester, prepare:929–1036, claim_dispatch, actual_return | **rewrite-to-S** require_s_tester, exact unique token, envelope, retirement head, pins and typed reservation. Collapse b3-or-flex and remove unreachable token fallback and b2-and-not-b3 rejection counter. **keep-D/H** old predecessor, no-open handling, H correction and shared scheduling checks. Verify at prepare and claim. |
| knowledge_core.py:indexed_acceptance, finalization_normalizes, resolve, _resolve, finalize_return | **rewrite-to-S** protected provisional index and sealed return routing; **delete-B** capture_mutation_delta, not actual reconciliation. **keep-D/H** nonprotected normalization, legacy index and claim checks. knowledge_finalization.py:normalized_nonprotected_v3, verify_committed:302–303 remove B1/F from ordinary shapes, retain D/H and separate S journal. |
| knowledge_delivery_revision.py:active_boundary, chain, current_revision, make_record, seal, redeliver, correction_count, correction_limit | **rewrite-to-S** preserve tester-delivery/v2, cycle equality, immutable snapshots, claim, dependency and fact equivalence, verify_s_successor/s_sealed_correction and typed counts/limits. **delete-B** untyped history count and fixed CORRECTION_LIMIT fallback only. Called from close, recovery, core and rejection; keep shared snapshot_ref for plan identities. |
| knowledge_result_lineage.py:ingest, committed_payload, s_supersession; knowledge_return_rejection.py:proposal; knowledge_artifact_history.py:resolve_explicit_report; knowledge_return_correction.py:retain_preseal_failure | **rewrite-to-S** positive protected gates, provisional selection, rejection and indexed evidence. **keep-D/H** ordinary report refusal/diagnostics and H correction. **keep-S** preseal POST retention, reviewer findings, sealed child and exactly-once lineage. knowledge_correction_lineage.py:project/verify_state and remaining correction lifecycle unchanged; core and recovery rederive, never synthesize success. |
| knowledge_retry_policy.py:14–159, pin_from_config, pinned_policy | **delete-B** v1 CONTRACT, DEFAULTS, SLOT_LIMITS, checked_overrides, pin and v1 config/verify alternatives. **keep-S** s_pin, identity/coherence, complete defaults, validate all workflow and role overrides, verify v2 profile/digest/bytes only, never reread config on replay. Config is S input, not retired. |
| knowledge_retry_policy.py:empty_counts, settlement, allocation_category, require_capacity, reservation, replay, verified_revision_count, replay_verified_lineage, prepare_reservation, verified_state_view, s_slot_capacity, tester_telemetry | **rewrite-to-S** v2 reservation with roots, T/C/I/N and D/E, signed nonexecution releases E only, effective successor and pending counts, telemetry. **delete-B** v1 reservation, counter and projection alternatives. Preserve contract validation at untrusted inputs; tester_stage falls back only for valid D/H. |
| knowledge_retry_extension.py:effective_policy, validate_at, read_extensions | **delete-B** v1 map, confirmation, counters and legacy predecessor; reject non-v2 instead of interpreting it as a vector. **keep-S** _confirmed_v2, _s_rows, _s_slot_vector, _s_owner, validate_s_at, _frame_fields, validate_s_extension. Preserve recorded user approval and dormant parent frontier. require_current_slot and publish_extension: **delete-B** sole legacy publisher and helper; knowledge_activation.extend_retry_budget keeps only guarded publish_s_extension, refuses non-S. |
| knowledge_infrastructure_evidence.py:verify; knowledge_owner_recovery.py:publish:681–682; knowledge_operator_recovery.py:classify:106 | **rewrite-to-S** signed-only interrupted exemption and protected not_delivered. **keep-D/H/S** signed/local distinction, cessation, baseline restoration, foreign-lock veto; **delete-B** planner-specific recovery instruction, never treat a stale window as idle. |
| knowledge_recovery.py:no_start, indexed_return_status, recovery_status, interrupted, historical_stage, historical | **rewrite-to-S** current seal veto, verified indexed route, typed view, signed-only evidence, cycle tokens and ordinal-independent replay. **delete-B** planner observation/status workflow and B3 fallback label. **keep-D/H** ordinary recovery, H retry and historical exclusions, unresolved-window veto. admission_codes_for_stage and flex_idle_evidence → **rewrite-to-S** s_idle_evidence; retain D refusal path, H codes and exact locks/journals. |
| knowledge_transition.py:delivered_report, final_test, proposal, ordinary_update, idle proof:278; knowledge_transition_history.py:verify_entry:390,426 | **rewrite-to-S** seal/ordinary distinction and s_idle_evidence call. **keep-D/H** delivery_dependencies alternative, plan checks and default strictness; **delete-B** forced new-write and family-only preparation replay. Preserve raw/effective event distinction and approval/entry checks. |
| tester_stage.py:attempt_record, summarize, flex_open_frontier, validate_abandonments, abandon_candidate, open_stage, close_stage, abandon CLI | **rewrite-to-S** s_open_frontier, telemetry, envelope-after-CAS, retirement and seal; preserve frontiers, old-token denial, idle idempotence, atomic removal and no invented spend. **delete-B** typed planner-only open branch at 928. **keep-D/H** ordinary envelope ordering, counts, validation and H close barrier. |
| knowledge_worktree.py:publish_flex_native; knowledge-core-task-guard.mjs:23–26, pinnedPolicy, flexNative, lifecycle/parent/writer publications:487–502,622,644,912,956 | **rewrite-to-S** publish_s_native and sNative together including embedded Python import. S-only v2 and immutable snapshot, open/head and mixed-field protections. **delete-B/F** raw allowlist entries and v1 selection; keep existing JS unsupported-profile error. **keep-D/H** ordinary publication and owner/lease paths. Do not bypass the S guard on publication failure. |
| knowledge-core-task-guard.mjs:458–480,784–800,836–848,886–898,924–941,1281,1323–1343 | **delete-B** planner admission probe, PLAN_STATES, planLifecycleRef/planLifecycle, planWindow reconstruction, admission/start/terminal and planner-only task routing. **keep-D/H/S** PARENT_ROLES, ordinary planner support, generic parent correlation, claim, held-work checks, nested writer and correction guards (686,1027,1082,1132–1157,1252+). Keep fail-closed handling of unexpected window fields; no delegated bypass. Both OMP extensions import this guard; no adapter edit. |
| knowledge_plan_controls.py:28–64,203–234 | **keep-D/H/S** reject, validate_path_name, path_identity, validate_control, verify_control and content_only for path/content/mode and control validation. Reuse applicable checks on surviving scope pins without making planner ownership mandatory for ordinary controls. check_knowledge_targets:1386,1562,1723,1952; knowledge_plan_contract:54,72,224,380; knowledge_plan_trace:342,427. Preserve case, ignored-path and protected-root checks. |
| knowledge_plan_controls.py:65–202,235–1006 | **delete-B** planner-only identity/index_digest/declaration_index_digest/same_frontier/planner_slots/declare/register; snapshot/verify_snapshot; native_ref/native_chain, require_window_context, publish_declaration/registration, read/current_registration, pointer_for_window, registration_history, changed_controls, snapshot_for_binding, verify_bound_snapshot/current_bound, verify_supplied_review/publish_supplied, observed_lifecycle, verify_observed/prewrite, recovery_observation, verify_cessation, publish_recovery/recovery_history and exclusive constants. Reachability: B4 registration/window/snapshot and cessation chain below, not ordinary supplied-plan review. |
| check_knowledge_targets.py:scope_controls, make_scope_check, read_scope_check, verify_scope_controls, direct_plan_content_only | **delete-B** registration argument/aliases, registered membership, SCOPE_CHECK_V2 and typed owner-only cases. **keep-D/H/S** exact v1 tracked/worktree control shapes, revision exceptions, retained mode/hash, ignored runtime rules and content-only direct route. Keep validation helpers used for equivalent shapes, not acceptance of v2. knowledge_diagnostics.py:18 retain path error code, remove window recovery advice. |
| knowledge_activation.py:plan_check, bind checks:379–454, bind_fragment:501–531, _publish_update:831–888; knowledge_runtime.py:main:486,739–751; knowledge_request_validation.py:32–38,109 | **delete-B** current_registration plumbing, v3/v4 preparation, verification and snapshot extras, four publish choices/handlers and request shapes (declare/register/recover-plan-controls and register-supplied-plan), cessation exception. **keep-D/H/S** v2 preparation parsing, approved VP revision, single ordinary capture, trace, unit binding, reapproval and idle checks. No window recovery admission on survivors. |
| knowledge_plan_contract.py:successful_plan_receipt, preparation_identity, verify_verification_identity, verify_bound_verification, verify_retained_verification, verify_plan_contract, verify_live_plan, original_verification_identity, successful_case_ids | **delete-B** v3/v4 acceptance, normalized B1 payload, exclusive v4 helpers/snapshot fallback. **keep-D/H/S** v2 refusals for foreign shapes, verification_identity feeding revision_identity, retained_revision_identity, dependency fallback, VP mode/diff and protected cases; **rewrite-to-S** successful protected lineage branch. knowledge_provenance.py:capture, check_live, verify:157–161,251–256,314: remove plan_snapshot argument, registration chain and v4 comparison, still refuse foreign snapshots; keep current and historical scope/approval/units. |
| knowledge_stage_evidence.py:report_evidence_ref, tester_cycle_bindings, approved_plan_pointer, tester_plan, verify_final_report, verify_pre_report, validate_tester_delivery, tester_inputs | **delete-B** B4 approved-revision binding, typed-only local/origin checks, explicit cross-instance reuse and its proof path. **keep-D/H/S** phase pins, ordinary evidence, same-instance reuse validation, restricted grammar and trace. **rewrite-to-S** protected delivery at 844. preparation_targets, verify_preparation_accounting, verify_preparation: remove B-family projection/strict-only parameter, preserve normal accounting and declaration parser. effective_gate unchanged. |
| knowledge_stage_evidence.py:logical_requirements, verify_requirement_projection, row_requirements, local_legacy_ref; knowledge_reuse_freshness.py:81–end | **delete-B** B4-only runtime traversal and freshness proof (no_change_lineage, retained_dependency, production_source, first_post_base_case, validate_explicit_reuse and _validate). **keep-D/H/S** standalone approved_evidence_requirements/logical_reference used by build_test_execution_plan and artifact history, tester_output_target where shared; strict_static_fingerprint/static_snapshot/witness_ref used by run_cached_check. Standalone declaration parsing never confers runtime reuse. |
| impact_handoff_normalization.py:committed_delta, capture_mutation_delta, testing_entry, authoritative_source, normalize | **delete-B** window-bound receipt pin production, typed approved_plan_pointer, B4 tester/TEST_REMEDIATION and proof branches. **keep-D/H/S** actual settled implementer delta, state SHA, unknown-source fallback, generic exact-path and supplied impact normalization consumed by build_test_execution_plan. No promotion of historical hints to execution evidence. |
| knowledge_staging_schedule.py:803, knowledge_worktree.py:222, knowledge_owner_recovery.py:505, knowledge_transition.py:270,314,604, advisor-session.mjs:300 | **keep-D/H/S** negative busy/foreign-window checks only, never grant registration. knowledge_recovery_control.py:177,208 is H occupancy; knowledge_execution_units.py:686+ S/default projection and replay; no change to these independent rules. |

### Fixture branches (relative to `.agents/tests/`)

- `test_knowledge_candidate_integration.py`: **keep-D/H** run_stages ordinary path and exercise_disabled_intent. **rewrite-to-S** 5185–5221,5396–5444 genuine bootstrap and 5758,7240,8071–8099,8295–8462,8652–8702,8842,8979–8992,9849–9917 protected normalization, seals, rejection and replay. Use existing s_writer_enabled and private config, including child CLI isolation. Split setup from common driver; s_profile alone selects S, not synthetic B/F flags. **delete-B** B1 approval/projection, B4 registration/static_reuse and B3 legacy grant branches; retain actual signed recovery and use matching S corrected child, not unguarded redelivery. **delete-F** 3233 and flex_retry ordinal branches 6565–9729; preserve abandonment, authority-change negatives and S logical retry. Migrate 4729/4736 and core_lifecycle_captures:10039–10082 to keyed S captures with s_limits={}, preserving default cache isolation.
- `test_knowledge_default_activation.py`: **keep-D/H** 56–289 and ordinary lifecycles, **rewrite-to-S** 292–304,328–359,369–393 signed evidence, protected refusal/normalization, trace and recovery; **delete-B** B4 matrix 306–326, B1-only 361,399,407–411. `../scripts/unittest_shard.py:WEIGHTS` is test-only CI data: remove retired keys, retain valid timings only and default new methods; `test_unittest_shard.py:71` preserve exhaustive partition, replace retired prefix expectation. Change together in G1; stale keys raise.
- `test_knowledge_bootstrap.py:97–120,266–396,673–746`, `test_knowledge_activation.py:16–410,467–604,619–632,721–740,2088`: **delete-B/F** selection, v1 pin/extension, strict-only preparation and obsolete matrix positives. **rewrite-to-S** shared limits, settlement, authority, tamper, config drift and explicit switch tests; retain v1 only as invalid input. **keep-D/H** ordinary mixed refusal, failed receipt and replay. `test_knowledge_core.py:16–65,350–462,1653–1662,2520–2568`: S normalization, standalone logical parser and genuine retry outcomes, not B4-only binding/typed reuse or patches of renamed private functions. `test_knowledge_plan_controls.py:53–472`: preserve actual control path/mode/alias protections via default scope APIs; remove B4 windows, registration, signed cessation and recovery-only assertions. `test_knowledge_operator_recovery.py:311–363,489–517`, `test_knowledge_recovery.py:43`: S infrastructure/protected pins, no B4 fixtures; preserve local refusal.
- `test_tester_stage.py:161–177,765–853,1200–1246`, `test_knowledge_worktree.py:362–573`, `test_harness_admission.py:783+`: **rewrite-to-S** genuine open, idle/stale/race/cancel assertions and typed telemetry; **delete-F** attempt ceiling, preserve H limit independently. Exercise publication via native guard entry rather than binding tests to renamed internal Python bridge. `test_knowledge_core_task_guard.mjs:577–646,1168+`: replace B/F acceptance and planner markers with unsupported identities and S v2/fence cases. `test_advisor_reconciliation_f2.mjs:255` and `../scripts/advisor-reconciliation-core.mjs:431`: name provisional-index exclusion for S, retain independent native inventory. Unrelated B-numbered batch tests, findings and unit labels are not profiles.
- `test_contract_validators.py:load_paths, test_default_load_path_keeps_pre_action_rules_and_pinned_owner_text, missing appendix and cold-read cases`: **rewrite-to-S** unique owner and byte union, H distinctness and hold. Stage new assertions in G1 against the intended contract; absent S file is a measured contract mismatch, not an import/file error. Keep surviving behavior checks independently runnable. No conditional skips or old/new acceptance shim.

No unresolved mixed branch identified. When separating an exclusive chain, remove only its imports, callers and now-private dead helpers; a newly found surviving caller stops that deletion for scope review. Do not generalize B4-only privileges to surviving profiles.

## Change map

```json
{
 "planning_trace_version":1,
 "change_map":[
  {"id":"CHG-001","action":"modify","requirement_refs":["REQ-001","REQ-002"],"intent":"Cut over raw selection, bootstrap, validation, native fence and schema together","paths":[".agents/scripts/workflow_definition.py",".agents/scripts/knowledge_bootstrap.py",".agents/scripts/knowledge_candidate_validation.py",".agents/scripts/knowledge-core-task-guard.mjs",".agents/scripts/knowledge_worktree.py",".agents/orchestration/runtime-state.common.schema.json"]},
  {"id":"CHG-002","action":"modify","requirement_refs":["REQ-001","REQ-002"],"intent":"Preserve S settlement, retirement, correction and recovery without B/F alternatives","paths":[".agents/scripts/knowledge_core.py",".agents/scripts/knowledge_delivery_revision.py",".agents/scripts/knowledge_result_lineage.py",".agents/scripts/knowledge_finalization.py",".agents/scripts/knowledge_return_rejection.py",".agents/scripts/knowledge_return_correction.py",".agents/scripts/knowledge_artifact_history.py",".agents/scripts/knowledge_retry_policy.py",".agents/scripts/knowledge_retry_extension.py",".agents/scripts/knowledge_infrastructure_evidence.py",".agents/scripts/knowledge_owner_recovery.py",".agents/scripts/knowledge_operator_recovery.py",".agents/scripts/knowledge_recovery.py",".agents/scripts/knowledge_transition.py",".agents/scripts/knowledge_transition_history.py",".agents/scripts/tester_stage.py",".agents/scripts/advisor-reconciliation-core.mjs"]},
  {"id":"CHG-003","action":"modify","requirement_refs":["REQ-001","REQ-002"],"intent":"Remove B4 authority and B preparation pins without weakening ordinary controls","paths":[".agents/scripts/knowledge_plan_controls.py",".agents/scripts/check_knowledge_targets.py",".agents/scripts/knowledge_diagnostics.py",".agents/scripts/knowledge_activation.py",".agents/scripts/knowledge_runtime.py",".agents/scripts/knowledge_request_validation.py",".agents/scripts/knowledge_plan_contract.py",".agents/scripts/knowledge_provenance.py",".agents/scripts/knowledge_stage_evidence.py",".agents/scripts/knowledge_reuse_freshness.py",".agents/scripts/impact_handoff_normalization.py"]},
  {"id":"CHG-004","action":"create","requirement_refs":["REQ-003","REQ-005"],"intent":"Consolidate held S operating rules and rollout","paths":[".agents/orchestration/contracts/RUNTIME_APPENDIX_S.md"]},
  {"id":"CHG-005","action":"remove","requirement_refs":["REQ-003"],"intent":"Retire superseded appendices after transplant","paths":[".agents/orchestration/contracts/RUNTIME_APPENDIX_B.md",".agents/orchestration/contracts/RUNTIME_APPENDIX_FLEX.md"]},
  {"id":"CHG-006","action":"modify","requirement_refs":["REQ-003","REQ-005"],"intent":"Change loading, checks, links and operating guidance atomically","paths":[".agents/scripts/validate_workflow_contracts.py",".agents/orchestration/ORCHESTRATOR.md",".agents/orchestration/contracts/RUNTIME_CONTRACT.md",".agents/orchestration/contracts/TESTING_CONTRACT.md",".agents/orchestration/contracts/RESULT_CONTRACT.md",".agents/orchestration/contracts/DISPATCH_CONTRACT.md",".agents/orchestration/contracts/PLANNING_CONTRACT.md",".agents/orchestration/contracts/RUNTIME_APPENDIX_LEGACY.md",".agents/orchestration/contracts/RUNTIME_APPENDIX_HARNESS.md",".agents/orchestration/contracts/RUNTIME_APPENDIX_RECOVERY.md",".agents/orchestration/contracts/TEST_SCOPE_SELECTOR.md",".agents/orchestration/contracts/ADVISOR_RECONCILIATION.md",".agents/orchestration/wf_feature_development/state-model.md",".agents/orchestration/wf_bug_resolving/state-model.md",".agents/orchestration/wf_quick_update/state-model.md"]},
  {"id":"CHG-007","action":"modify","requirement_refs":["REQ-003"],"intent":"Align durable capability rules, source mappings and task history","paths":["docs/domain/index.md","docs/domain/harness/core-admission.md","docs/domain/harness/core-owner-recovery.md","docs/domain/harness/contract-loading.md","docs/domain/harness/knowledge-intent-binding.md","docs/domain/harness/tester-report-validation.md","docs/domain/harness/advisor-reconciliation.md","docs/domain/harness/result-contract-evidence.md"]}
 ]
}
```

## Contract cutover and rollout

Preserve the S heading/anchor `s-flexible-guard-profile-creation-disabled`. B:22–46 supplies protected disposition, rejected-return BLOCKED limits, sealed interruption, cessation and lease rules, not B ceilings. FLEX:8–59 supplies exact abandonment command, CAS/idle and lock proofs, writer fsync fence, envelope failure, cancellation and quarantine, not F creation or ordinal 2. Retain FLEX:61–193 including every operating-table row, correction fold, vector limits, raw/effective gates, unit ownership, post-writer debt and rollback. State S policy source, telemetry and replay; H alone keeps its ordinal exception. One loading condition, one guide row, one runtime owner link; other citations use section links. Replace F hold with S hold and restart rule. Update APPENDICES and report_contract_costs s_validation to guide + runtime + S once; preserve comparison baselines.

Retarget testing, result and model links; distinguish ordinary H/D journal, S index/rejection, H correction, and S effective gates. Remove B4-only mutation-source/reuse authorization from selector/testing and B1 wording from planning; retain shared declaration parsing, ordinary same-instance freshness and default PRE reservation rules. DISPATCH and LEGACY have no direct retired filename: add S section cross-references at the H correction/v5-v6 boundary without changing their authority. Remove stale qualifiers in H, recovery and advisor text. Preserve existing topology, historical records, unrelated anchor IDs and the excluded planning/runtime discrepancy. Capability docs: retain seven sections and history; add relative link `../../../.agents/plans/2026-12-16-retire-b-f/` to each. Record surviving protections, removed routes and scope limits, not installed acceptance.

Use separately restorable group deltas against pre-group bytes (including untracked appendices); undo in reverse dependency order, never reset unrelated work or rewrite pins. Before deployment quiesce incompatible writers and isolate any external archived B/F evidence with compatible historical readers. Ship matching JS/Python readers and fence together. **Changing knowledge-core-task-guard.mjs requires restarting all OMP sessions at an authorized settled frontier before native reliance.** Include that prerequisite in final reporting; no restart task or hot swap here. Stop if deployment needs old pins or live native authority cannot be reconciled. Keep S disabled pending separate installed/CI proof, authorization and workflow-2 opt-in.

## Preparation, units and staging

```yaml
preparation_targets: []
no_preparation_rationale: Existing profile, bootstrap, guard, scope and validator entry points support every PRE assertion; no new callable surface or scaffold reconciliation is needed.
```

```yaml
execution_units:
  - unit_id: TASK-002
    state: IMPLEMENTATION
    role: implementer
    required: true
    dependencies: []
    change_ids: [CHG-001, CHG-002, CHG-003]
    paths: [.agents/scripts/workflow_definition.py, .agents/scripts/knowledge_bootstrap.py, .agents/scripts/knowledge_candidate_validation.py, .agents/scripts/knowledge-core-task-guard.mjs, .agents/scripts/knowledge_worktree.py, .agents/orchestration/runtime-state.common.schema.json, .agents/scripts/knowledge_core.py, .agents/scripts/knowledge_delivery_revision.py, .agents/scripts/knowledge_result_lineage.py, .agents/scripts/knowledge_finalization.py, .agents/scripts/knowledge_return_rejection.py, .agents/scripts/knowledge_return_correction.py, .agents/scripts/knowledge_artifact_history.py, .agents/scripts/knowledge_retry_policy.py, .agents/scripts/knowledge_retry_extension.py, .agents/scripts/knowledge_infrastructure_evidence.py, .agents/scripts/knowledge_owner_recovery.py, .agents/scripts/knowledge_operator_recovery.py, .agents/scripts/knowledge_recovery.py, .agents/scripts/knowledge_transition.py, .agents/scripts/knowledge_transition_history.py, .agents/scripts/tester_stage.py, .agents/scripts/advisor-reconciliation-core.mjs, .agents/scripts/knowledge_plan_controls.py, .agents/scripts/check_knowledge_targets.py, .agents/scripts/knowledge_diagnostics.py, .agents/scripts/knowledge_activation.py, .agents/scripts/knowledge_runtime.py, .agents/scripts/knowledge_request_validation.py, .agents/scripts/knowledge_plan_contract.py, .agents/scripts/knowledge_provenance.py, .agents/scripts/knowledge_stage_evidence.py, .agents/scripts/knowledge_reuse_freshness.py, .agents/scripts/impact_handoff_normalization.py]
  - unit_id: TASK-003
    state: IMPLEMENTATION
    role: implementer
    required: true
    dependencies: [TASK-002]
    change_ids: [CHG-004, CHG-005, CHG-006, CHG-007]
    paths: [.agents/orchestration/contracts/RUNTIME_APPENDIX_S.md, .agents/orchestration/contracts/RUNTIME_APPENDIX_B.md, .agents/orchestration/contracts/RUNTIME_APPENDIX_FLEX.md, .agents/scripts/validate_workflow_contracts.py, .agents/orchestration/ORCHESTRATOR.md, .agents/orchestration/contracts/RUNTIME_CONTRACT.md, .agents/orchestration/contracts/TESTING_CONTRACT.md, .agents/orchestration/contracts/RESULT_CONTRACT.md, .agents/orchestration/contracts/DISPATCH_CONTRACT.md, .agents/orchestration/contracts/PLANNING_CONTRACT.md, .agents/orchestration/contracts/RUNTIME_APPENDIX_LEGACY.md, .agents/orchestration/contracts/RUNTIME_APPENDIX_HARNESS.md, .agents/orchestration/contracts/RUNTIME_APPENDIX_RECOVERY.md, .agents/orchestration/contracts/TEST_SCOPE_SELECTOR.md, .agents/orchestration/contracts/ADVISOR_RECONCILIATION.md, .agents/orchestration/wf_feature_development/state-model.md, .agents/orchestration/wf_bug_resolving/state-model.md, .agents/orchestration/wf_quick_update/state-model.md, docs/domain/index.md, docs/domain/harness/core-admission.md, docs/domain/harness/core-owner-recovery.md, docs/domain/harness/contract-loading.md, docs/domain/harness/knowledge-intent-binding.md, docs/domain/harness/tester-report-validation.md, docs/domain/harness/advisor-reconciliation.md, docs/domain/harness/result-contract-evidence.md]
```

Reserve physical dispatch IDs in this order before approval: `pre-1`, `pre-2` (one PRE retry), `impl-1`, `impl-2` (G2 retry), then `writer-1` (G3, TASK-003). Hold `writer-2` for separately authorized retry only. POST `post-1`, `post-2` only when admissible. At most two attempts per stage slot/unit; a successful slot never renews. Record these reservations in dispatch coordination, not extra schedule fields. Persist exactly this JSON as workflow-owned staging evidence before scope-plan:

`{"contract":"knowledge-staging-schedule/v2","writer_unit_id":"TASK-003","allowed_before_writer_units":["TASK-002"],"allowed_before_writer_checkpoints":["PRE_IMPLEMENT_TESTING"],"must_reconcile_by":"IMPLEMENTATION_EXIT"}`

`read_staging_schedule(..., planning_only=True)` and `validate_unit_schedule` accept these exact keys. A physical-ID schedule with explicit units is refused by require_supported_execution. Logical authority comes from the checked PRE checkpoint (both reserved IDs) and earlier unit TASK-002 (both physical IDs), not dispatch names alone. They may defer only recognized monotone debt. TASK-003 depends on the sole earlier unit, covers all seven documents and index, must settle debt before exit and closes earlier work on allocation. No grafted ID fields, synthetic legacy schedule, overlapping writes or renewal on failure. Recheck authority and actual preflight at bind/claim, require fresh receipts and debt-free aggregate before TESTING.

## Knowledge v2

Reuse existing identities. Extend only missing live source mappings. The retired files and test-runner weights are mechanical cleanup, not new durable capabilities.

```yaml
knowledge_bootstrap: false
knowledge_targets:
  - capability: harness.core-admission
    doc: docs/domain/harness/core-admission.md
    operation: update
    capture_class: new_behavior
    tasks: [TASK-003]
  - capability: harness.core-owner-recovery
    doc: docs/domain/harness/core-owner-recovery.md
    operation: update
    capture_class: new_behavior
    tasks: [TASK-003]
  - capability: harness.contract-loading
    doc: docs/domain/harness/contract-loading.md
    operation: update
    capture_class: new_behavior
    tasks: [TASK-003]
  - capability: harness.knowledge-intent-binding
    doc: docs/domain/harness/knowledge-intent-binding.md
    operation: update
    capture_class: new_behavior
    tasks: [TASK-003]
  - capability: harness.tester-report-validation
    doc: docs/domain/harness/tester-report-validation.md
    operation: update
    capture_class: new_behavior
    tasks: [TASK-003]
  - capability: harness.advisor-reconciliation
    doc: docs/domain/harness/advisor-reconciliation.md
    operation: update
    capture_class: new_behavior
    tasks: [TASK-003]
  - capability: harness.result-contract-evidence
    doc: docs/domain/harness/result-contract-evidence.md
    operation: update
    capture_class: new_behavior
    tasks: [TASK-003]
knowledge_registry_changes:
  - capability: harness.core-admission
    doc: docs/domain/harness/core-admission.md
    operation: extend_sources
    sources: [.agents/orchestration/contracts/RUNTIME_APPENDIX_S.md, .agents/orchestration/contracts/RUNTIME_APPENDIX_HARNESS.md, .agents/orchestration/contracts/DISPATCH_CONTRACT.md, .agents/orchestration/contracts/RUNTIME_APPENDIX_LEGACY.md, .agents/tests/test_knowledge_recovery.py]
    tasks: [TASK-003]
  - capability: harness.core-owner-recovery
    doc: docs/domain/harness/core-owner-recovery.md
    operation: extend_sources
    sources: [.agents/orchestration/contracts/RUNTIME_APPENDIX_RECOVERY.md]
    tasks: [TASK-003]
  - capability: harness.knowledge-intent-binding
    doc: docs/domain/harness/knowledge-intent-binding.md
    operation: extend_sources
    sources: [.agents/scripts/knowledge_diagnostics.py]
    tasks: [TASK-003]
  - capability: harness.result-contract-evidence
    doc: docs/domain/harness/result-contract-evidence.md
    operation: extend_sources
    sources: [.agents/orchestration/contracts/RESULT_CONTRACT.md, .agents/orchestration/contracts/TEST_SCOPE_SELECTOR.md, .agents/scripts/knowledge_reuse_freshness.py]
    tasks: [TASK-003]
  - capability: harness.advisor-reconciliation
    doc: docs/domain/harness/advisor-reconciliation.md
    operation: extend_sources
    sources: [.agents/tests/test_advisor_reconciliation_f2.mjs]
    tasks: [TASK-003]
no_knowledge_rationale:
  - capability: unmapped
    code: no_capability
    capture_class: mechanical
    paths: [.agents/orchestration/contracts/RUNTIME_APPENDIX_B.md, .agents/orchestration/contracts/RUNTIME_APPENDIX_FLEX.md]
    note: Superseded files removed after transplant to the indexed S appendix; no independent capability remains.
  - capability: unmapped
    code: no_capability
    capture_class: mechanical
    paths: [.agents/scripts/unittest_shard.py, .agents/tests/test_unittest_shard.py]
    note: Synchronize test method names and stale weights without changing partition behavior.
```
