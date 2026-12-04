# Retire the pinned-v5 CI fixture and rebalance default-activation shards — verification plan

Requirements: [spec.md](spec.md). Decisions/dispositions: [implementation-plan.md](implementation-plan.md). Tasks: [tasks.md](tasks.md). Pre-existing methods are cited by name (`test_` prefix may be omitted); package VP IDs start at VP-001.

Baseline evidence gathered during planning (Windows, Python 3.14, `0bceda5`; raw logs were scratch output, not committed): v6-tree whole-file runs of every v5-only suite; failing ones rerun on a local pinned-v5 clone; skip baseline on the v6 tree = 23 `test_tester_stage.py` skips with reason "Legacy tester transport is exercised in the pinned-v5 CI lane", plus platform skips (symlink/POSIX permission/case-sensitivity/Windows file-name) in accept_context_handoff (2), select_optional_context (9), pre_partition_dispatch (2), check_knowledge_targets (1), resolve_knowledge_context (1), build_test_execution_plan (1). Authoritative pass/fail is Linux/Python 3.12 (CI); local Windows runs must show only the ENV failures listed in VP-004.

```yaml
verification_plan:
  objective: Prove the v5 lane is gone, every formerly v5-only suite is green and runs exactly once on the v6 tree with no v5-only skip, rewritten tests keep their behavior, historical-reader tests are untouched, shard weights are rebalanced, and PR wall time drops.
  source_acceptance_criteria: [REQ-001, REQ-002, REQ-003, REQ-004, REQ-005, REQ-006, REQ-007, REQ-008, REQ-009]
  environment:
    prerequisites: [Python 3.12 (CI) or 3.12+ locally, Node 22, Git 2.x, repository root as cwd, Linux for authoritative full-file runs (CI job logs or a Linux/WSL checkout)]
    constraints: [never edit .github/workflows/agent-contracts.yml from a test, no new dependency, no runtime state under .agents/orchestration/runtime]
  cases:
    - id: VP-001
      objective: The v5 lane and its fixture script are gone.
      level: contract
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [agent-contracts.yml jobs, prepare_v5_compatibility_fixture.py]
      risk_tags: [ci-coverage]
      triggers: []
      setup: []
      inputs: worktree .github/workflows/agent-contracts.yml; path .agents/tests/prepare_v5_compatibility_fixture.py
      steps: [search the workflow for `v5-compatibility`, `prepare_v5_compatibility_fixture`, `CURRENT_DEFINITION_VERSION`; check the script path]
      expected_result: No match in the workflow; the script does not exist; `git grep -n prepare_v5_compatibility_fixture -- ':!.agents/plans' ':!.agents/orchestration/contracts/B*_HANDOFF.md'` returns nothing.
      evidence_required: [command output]
    - id: VP-002
      objective: Group-P rewrites validate a real v6 policy-bearing state (no hand-set pointer).
      level: integration
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [DEC-002 helper, HubWorkspace, materialize_valid_state, assert_shape_valid_in_real_validator, select vp006]
      risk_tags: [fixture-validity]
      triggers: []
      setup: []
      inputs: "PYTHONPATH=.agents/tests python -m unittest -v for: test_contract_validators vp004_no_runtime_state…, all vp015_*/vp016_* methods of ContextHubPhase2ContractTests; test_runtime_state_schema persisted_state_accepts_approval_state_when_flag_matches, runtime_schema_validator_accepts_valid_persisted_state, vp002_* (4), vp010_agent_outputs_accepts_mixed_string_legacy_and_index_entries, FullValidatorKnowledgeEvidenceTests; test_accept_context_handoff AcceptHandoffSuccessTests vp001_* (4); test_select_optional_context vp006_fixture_state_is_valid_under_the_real_runtime_validator"
      steps: [run]
      expected_result: "All pass. vp015_selector_exit_two… logs exactly one fallback and its preliminary intake publishes. FullValidatorKnowledgeEvidenceTests (incl. missing_or_null_policy_pointer_is_rejected, corrupt_policy_alone_causes_rejection) still pass, proving the helper is what makes states valid. No group-P test sets execution.project_knowledge except through the helper (code review check)."
      evidence_required: [unittest output, reviewer note]
    - id: VP-003
      objective: Version/marker/literal rewrites assert the current definition without implying migration.
      level: contract
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [contract_validators V/R/O rows, runtime_state_schema V rows]
      risk_tags: [contract-drift]
      triggers: []
      setup: []
      inputs: "test_contract_validators: the renamed vp014 testing-contract version test, vp014_knowledge_contract_and_role_text_literals, workflow_validator_rejects_missing_reuse_contract_declarations, workflow_validator_rejects_schema_version_other_than_definition_version; test_runtime_state_schema: renamed vp001 template-version test, renamed preparation/topology test, rewritten cr004 PRE test and its negative counterpart"
      steps: [run each; read the asserted literals]
      expected_result: "All pass. Testing-contract check asserts 'current version is `6`' built from CURRENT_DEFINITION_VERSION and still checks the historical-v5 and no-micro-exemption wording. freshness_policy subtest: every occurrence removed, validator exits nonzero naming freshness_policy. Schema-version subtests (3 workflows): mutated header to a different version → nonzero with the definition-version diagnostic; anchor count == 1. All four templates and headers == CURRENT_DEFINITION_VERSION (incl. wf_code_review). vp009d_migrated_record_validates_and_preserves_fields no longer exists. No test sets workflow_definition_version from 5 to 6 on a migrated record. cr004 negative case fails for its intended reason, not stale version/policy."
      evidence_required: [unittest output]
    - id: VP-004
      objective: Every moved Python suite is green on the v6 tree with no v5-lane skip.
      level: regression
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [all moved suites]
      risk_tags: [ci-coverage]
      triggers: []
      setup: [Linux checkout of the change (or the `unit` job log of a CI run on it)]
      inputs: "python -m unittest discover -s .agents/tests -p <file> -v for each Python file in implementation-plan §Inventory rows 'move' (incl. `test_scoped*.py`)"
      steps: [run each file whole; grep output for skip reasons]
      expected_result: "Every command exits 0 on Linux. No skip reason contains 'v5', 'pinned', 'staged v5', 'compatibility fixture' or 'Legacy tester transport'. Platform skips listed in the baseline may disappear on Linux. On local Windows the only failures are ENV: test_pre_partition_pilot (schema_complete_but_never_runtime_certified, workspace_collision), test_pre_partition_dispatch (missing_worktree_root_rejected)."
      evidence_required: [per-file Ran/OK lines, skip-reason grep]
    - id: VP-005
      objective: Candidate integration runs whole-file on v6 with C1 dispositions applied.
      level: integration
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [test_knowledge_candidate_integration.py, exercise_disabled_intent, run_stages]
      risk_tags: [lifecycle]
      triggers: []
      setup: []
      inputs: python -m unittest discover -s .agents/tests -p "test_knowledge_candidate_integration.py" -v
      steps: [run; list discovered IDs]
      expected_result: "Exit 0; 28 methods discovered (33 − 5 deleted), 0 skipped; the five DELETE methods are absent; the ten REWRITE methods run and pass; the 16 methods formerly listed in validate/harness are present unchanged."
      evidence_required: [unittest output, ID list]
    - id: VP-006
      objective: Runtime, bootstrap and delivery dispositions.
      level: unit
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [test_knowledge_runtime.py, test_knowledge_bootstrap.py, test_knowledge_delivery.py]
      risk_tags: [fixture-validity]
      triggers: []
      setup: []
      inputs: whole-file discover runs of the three files
      steps: [run; list IDs]
      expected_result: "All exit 0, 0 skipped. test_knowledge_runtime contains exactly marker_without_state_blocks (unchanged) and the rewritten tier test, which asserts pre_micro_reasons on a core record includes knowledge_scope_unverified. test_knowledge_bootstrap has no vp024_v5_switch_does_not_enroll_harness and no v5 skip branch. test_knowledge_delivery mutation_epoch_changes_without_git: epoch before != epoch after an accepted mutation on a valid v6 record."
      evidence_required: [unittest output]
    - id: VP-007
      objective: tester_stage legacy classes are replaced by v6 core-fixture / direct-call tests.
      level: integration
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [test_tester_stage.py, DEC-003 fixture, tester_stage open/close/telemetry]
      risk_tags: [shared/core utility]
      triggers: []
      setup: []
      inputs: python -m unittest discover -s .agents/tests -p "test_tester_stage.py" -v
      steps: [run; list IDs; time the file]
      expected_result: "Exit 0, 0 skipped; no skipIf/skipUnless on default_live_enabled remains; pre_report_with_matching_token_delivers and cr001_repeated_close… are absent; every other legacy method (or its renamed successor) exists and passes per implementation-plan §Disposition; the micro test never asserts acceptance for a core record and asserts knowledge_scope_unverified; the core fixture is built once per class (file wall time on Linux ≤ 60 s)."
      evidence_required: [unittest output with time]
    - id: VP-008
      objective: Historical-v5 reader coverage is untouched and green (REQ-004).
      level: regression
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [historical readers]
      risk_tags: [compatibility]
      triggers: []
      setup: []
      inputs: "git diff HEAD for methods: default_activation v5_pilot_and_native_terminal_shape_without_git, legacy_active_blocked_terminal_readable_and_code_review_excluded, active_legacy_tester_refuses_before_writing_evidence; candidate_routing patch-based version tests; knowledge_activation profile_history test (CURRENT_DEFINITION_VERSION=5 patch); plan_controls CURRENT_DEFINITION_VERSION patches. Run: those three default-activation methods via PYTHONPATH=.agents/tests python -m unittest -v, plus whole-file test_knowledge_candidate_routing.py and test_knowledge_activation.py"
      steps: [diff, run]
      expected_result: Diffs of those methods are empty; all runs exit 0.
      evidence_required: [diff output, unittest output]
    - id: VP-009
      objective: Existing CI-shape contract tests pass unchanged against the new workflow (REQ-007).
      level: contract
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [CI enrollment contract, shard matrix contract]
      risk_tags: [ci-coverage]
      triggers: []
      setup: []
      inputs: PYTHONPATH=.agents/tests python -m unittest -v test_contract_validators -k ci_ (or the test_vp014_ci_*, test_vp017_ci_*, test_vp008_ci_* IDs)
      steps: [run; git diff of those methods]
      expected_result: All pass; those methods and CI_ENROLLED are unmodified versus HEAD.
      evidence_required: [unittest output, empty diff]
    - id: VP-010
      objective: WEIGHTS rebalance (REQ-006).
      level: unit
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [unittest_shard.WEIGHTS]
      risk_tags: [ci-coverage, performance]
      triggers: []
      setup: []
      inputs: "python -m unittest discover -s .agents/tests -p test_unittest_shard.py -v; python .agents/scripts/unittest_shard.py --shard K --of 4 --list for K=1..4; partition(discovered IDs, 4) summed with the run-#96 seconds table in implementation-plan DEC-005"
      steps: [run tests, list shards, compute sums]
      expected_result: "test_unittest_shard passes (no stale-weight error); WEIGHTS equals the DEC-005 table exactly; the four --list outputs are a disjoint cover of the 31 discovered IDs; run-#96 seconds per shard are each <= 125 (expected 121.8 / 124.4 / 121.0 / 122.3 in some order)."
      evidence_required: [outputs, computed sums]
    - id: VP-011
      objective: Node suites moved to `unit` pass.
      level: regression
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [moved node suites]
      risk_tags: [ci-coverage]
      triggers: []
      setup: []
      inputs: each node command of the `unit` job, run from the repository root (no fixture working directory)
      steps: [run]
      expected_result: "All exit 0 on Linux. Local Windows: only nested-delegation-guard 'pre-spawn refuses symlinked support directory' fails (EPERM symlink, ENV)."
      evidence_required: [command outputs]
    - id: VP-012
      objective: Invocation inventory and change scope (REQ-002, REQ-005, REQ-009).
      level: contract
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [PR CI test inventory]
      risk_tags: [ci-coverage]
      triggers: []
      setup: [git show HEAD:.github/workflows/agent-contracts.yml vs worktree]
      inputs: every non-comment unittest / node / validator command per job, before and after; git diff --name-status HEAD
      steps: [diff inventories; list changed paths]
      expected_result: "Exact differences: v5 job removed; `unit` contains every §Inventory 'move' suite except candidate integration, each once, whole-file, run from the repo root; `candidate-integration` runs test_knowledge_candidate_integration.py whole-file once; validate lost only the 6-method candidate step; harness lost only the 10-method candidate step; default-activation and windows jobs byte-identical; each of the four CI_ENROLLED files appears in exactly one discover step workflow-wide; every 'drop (duplicate)' suite still appears in validate. Changed paths ⊆ {.github/workflows/agent-contracts.yml, .agents/scripts/unittest_shard.py, .agents/tests/**, .agents/plans/2026-12-03-retire-v5-ci/**}; unittest_shard.py diff touches only WEIGHTS and its comment."
      evidence_required: [inventory diff, name-status list]
    - id: VP-013
      objective: PR wall time (REQ-008).
      level: functional
      mandatory: true
      selection_policy: trigger_based
      freshness_policy: fresh_required
      impact_targets: [PR CI wall time]
      risk_tags: [performance]
      triggers: [a pull_request run of agent-contracts.yml exists for the change commit]
      setup: [user-authorized push and PR (spec Q2)]
      inputs: gh run view <id> --json jobs
      steps: [read job start/end; read shard 'Slowest test durations']
      expected_result: "All jobs succeed; no v5-compatibility-fixtures job; wall (first job start → last job end) <= 3m30s (derived, spec Q2) and < 4m47s; each default-activation shard job <= 150 s."
      evidence_required: [run URL, job timing table]
    - id: VP-014
      objective: Full default-activation run through the shard runner after the WEIGHTS change.
      level: integration
      mandatory: true
      selection_policy: trigger_based
      freshness_policy: fresh_required
      impact_targets: [default-activation shards]
      risk_tags: [ci-coverage]
      triggers: [VP-013 unavailable before TESTING closes, VP-010 failure]
      setup: []
      inputs: python .agents/scripts/unittest_shard.py --shard K --of 4 for K=1..4 (Linux)
      steps: [run all four]
      expected_result: All four exit 0; union of executed IDs equals the 31 discovered IDs.
      evidence_required: [four outputs with durations]
  execution_order: [VP-002, VP-003, VP-005, VP-006, VP-007, VP-008, VP-004, VP-011, VP-010, VP-001, VP-009, VP-012, VP-014, VP-013]
  verification_mapping:
    - pre_obligation_id: PRE-O-001
      requirement_or_case_ids: [REQ-003, VP-002]
      observable_surface: full runtime validator verdict on fixture states built by the DEC-002 helper
      expected_result: "Given a template-derived delivery state materialized with the shared v6 policy helper, When validated by validate_runtime_state.py, Then it passes, and the group-P tests that depend on it pass with their original assertions."
      existing_check: test_runtime_state_schema.py FullValidatorKnowledgeEvidenceTests (positive + negative policy cases)
      coverage_gap: affected fixtures build v5-valid states only
      artifact_action: extend
      source_ref: implementation-plan DEC-002, §Disposition group P
    - pre_obligation_id: PRE-O-002
      requirement_or_case_ids: [REQ-003, VP-003]
      observable_surface: contract/template version literals and validator negative diagnostics
      expected_result: "Given the v6 tree, When the rewritten V/R/O tests run, Then they assert the current definition version from CURRENT_DEFINITION_VERSION, every removed reuse marker is reported, and no test relabels a migrated record."
      existing_check: test_contract_validators.py and test_runtime_state_schema.py V/R/O methods (v5-pinned)
      coverage_gap: expectations pinned to definition 5
      artifact_action: extend
      source_ref: implementation-plan §Disposition
    - pre_obligation_id: PRE-O-003
      requirement_or_case_ids: [REQ-003, REQ-005, VP-005]
      observable_surface: candidate-integration lifecycles under active v6
      expected_result: "Given the whole candidate-integration file, When run on v6, Then 28 methods pass with none skipped; five duplicate methods are gone; rewritten ones pass through the checked transition."
      existing_check: test_knowledge_candidate_integration.py run_stages(active_v6=True) methods
      coverage_gap: 15 methods use the staged-candidate path
      artifact_action: extend
      source_ref: implementation-plan §Disposition C1
    - pre_obligation_id: PRE-O-004
      requirement_or_case_ids: [REQ-003, REQ-004, VP-006, VP-008]
      observable_surface: knowledge_runtime / bootstrap / delivery tests and historical-reader tests
      expected_result: "Given v6-only CI, When these files run, Then pilot-only and v5-switch tests are gone, the core tier test reports knowledge_scope_unverified, the epoch test passes on a valid v6 record, and historical-reader tests are unchanged and green."
      existing_check: listed methods
      coverage_gap: pilot/v5 fixtures
      artifact_action: extend
      source_ref: implementation-plan §Disposition R1, bootstrap, delivery; spec REQ-004
    - pre_obligation_id: PRE-O-005
      requirement_or_case_ids: [REQ-003, VP-007]
      observable_surface: tester_stage open/close/telemetry CLI and pure helpers on a v6 core state
      expected_result: "Given a real v6 core state at tester open (built once per class), When the rewritten open/close/telemetry tests run, Then they pass with the original behavioral assertions, with no skip."
      existing_check: test_tester_stage.py OpenTests/CloseTests/TelemetryTests (legacy, skipped on v6)
      coverage_gap: shared v6 code has no running assertions
      artifact_action: extend
      source_ref: implementation-plan DEC-003, §Disposition L
    - pre_obligation_id: PRE-O-006
      requirement_or_case_ids: [REQ-003, VP-004, VP-011]
      observable_surface: whole-file runs of every moved suite on the v6 tree
      expected_result: "Given the v6 tree, When each moved suite runs whole-file, Then it exits 0 on Linux with no v5-lane skip."
      existing_check: v5 job steps (run on the v5 fixture)
      coverage_gap: never run on the v6 tree in CI
      artifact_action: reuse
      source_ref: spec REQ-002, REQ-003
  non_goals: [timing assertions in unit tests, a permanent test pinning the full CI inventory, new v6 coverage beyond §Disposition REWRITE rows, Windows parity for moved suites]
  zero_obligation_rationale: null
  pre_test_partition_proposal:
    strategy: dependency_aware
    max_partitions: 2
    partitions:
      - id: PRE-P01
        obligation_ids: [PRE-O-001, PRE-O-002, PRE-O-006]
        rationale: DEC-002 helper and its four consumer files plus version/marker rewrites share test_runtime_state_schema.py and test_contract_validators.py; the whole-file sweep follows them.
        effort_hint: medium
        assumptions: []
        evidence_refs: [implementation-plan DEC-002]
      - id: PRE-P02
        obligation_ids: [PRE-O-003, PRE-O-004, PRE-O-005]
        rationale: Lifecycle fixtures (candidate integration run_stages/exercise_disabled_intent, DEC-003 core tester fixture built from it) and runtime/bootstrap/delivery; test_knowledge_delivery uses the PRE-P01 helper.
        effort_hint: high
        assumptions: [PRE-P01 helper lands first or is shared by import]
        evidence_refs: [implementation-plan DEC-003]
    cross_partition:
      known_shared_resources: [DEC-002 helper in test_runtime_state_schema.py (PRE-P02 imports it for test_knowledge_delivery)]
      known_conflicts: []
      unresolved_dependencies: [test_knowledge_delivery waits for the helper]
    fallback: sequential
```

Known gaps and estimates: PRE design effort high (≈ 60 test methods touched; DEC-003 fixture is new). Job-time estimates are [INFERENCE] from run-#96 v5-lane times; VP-013 confirms. `close_without_a_recorded_attempt_is_refused` may turn into DELETE if the token guard is unreachable after core validation (record the evidence).
