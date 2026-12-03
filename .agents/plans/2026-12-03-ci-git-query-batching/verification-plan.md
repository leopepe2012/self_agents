# CI git-query batching and default-activation sharding — verification plan

Requirements: [spec.md](spec.md). Decisions/changes: [implementation-plan.md](implementation-plan.md). Tasks: [tasks.md](tasks.md). Case IDs here (VP-001 onward) are package-local; the pre-existing `test_vp014_*`/`test_vp017_*` methods in `test_contract_validators.py` are referred to by method-name prefix.

Shared fixture notes: `test_knowledge_scope.py` `ScopeEvidenceTests` already builds a private Git `Workspace` with `.agents/orchestration/runtime/` in `.git/info/exclude` and helpers `git`, `save`, `check`. Subprocess counting means wrapping `check_knowledge_targets.subprocess.run` with a counter of argv lists whose first element is `git` (no production hook). All Git mutations happen in test code between calls, never inside a production call.

```yaml
verification_plan:
  objective: Prove the bounded membership pass removes repeated Git subprocesses without changing any admission decision, and that the sharded CI layout runs every previously run PR test exactly once per shard set with only the two true duplicates removed.
  source_acceptance_criteria: [EB-1, EB-2, EB-3, EB-4, AC-1, AC-2, AC-3, AC-4, AC-5, AC-6]
  environment:
    prerequisites: [Python 3.12+ on PATH, Git 2.x on PATH, Node for unchanged node suites, repository root as cwd]
    constraints: [stdlib only, no new dependency, never edit .github/workflows/agent-contracts.yml from a test (read as text, mutate in-memory copies only), no process-global state left behind by tests]
  cases:
    - id: VP-001
      objective: Tracked runtime ref is refused with the exact code, message and path, inside and outside a pass.
      level: unit
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [runtime-evidence admission refusal, tracked membership rejection]
      risk_tags: [security-boundary, shared/core utility]
      triggers: []
      setup: [ScopeEvidenceTests workspace; save ref .agents/orchestration/runtime/<WORKFLOW_ID>-evidence/diagnostic.json; git add -f and commit it]
      inputs: ignored_runtime_ref(root, WORKFLOW_ID, ref) called once with no pass and once inside evidence_membership_pass()
      steps: [call outside pass, call inside pass]
      expected_result: Both calls raise CheckError with code == "scope_evidence_invalid", str(exc) == "Runtime evidence must be ignored and untracked", exc.path == ref.
      evidence_required: [unittest output naming the test]
    - id: VP-002
      objective: Untracked but not-ignored runtime ref is refused identically inside and outside a pass.
      level: unit
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [runtime-evidence admission refusal, ignore-rule membership]
      risk_tags: [security-boundary]
      triggers: []
      setup: [fresh Workspace(index=False) whose ignore sources do not match the runtime prefix; write the ref as a regular untracked file]
      inputs: same calls as VP-001
      steps: [call outside pass, call inside pass]
      expected_result: Both raise CheckError code "scope_evidence_invalid", message "Runtime evidence must be ignored and untracked", path == ref.
      evidence_required: [unittest output]
    - id: VP-003
      objective: Check order and live filesystem check are preserved inside a pass.
      level: unit
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [ignored_runtime_ref check order, optional_regular_path liveness]
      risk_tags: [security-boundary]
      triggers: []
      setup: [ScopeEvidenceTests workspace; ignored untracked ref R accepted once inside an open pass]
      inputs: inside the same pass (a) replace R on disk by a directory of the same name; (b) call with a ref of another workflow; (c) call with a non-canonical ref (e.g. containing "..")
      steps: [run (a), (b), (c) inside the pass; run each again with no pass active on an identically prepared workspace]
      expected_result: Each in-pass call raises a CheckError whose code, message and path equal the no-pass call for the same input; (a) does not return accepted; (b) and (c) issue zero git subprocesses.
      evidence_required: [unittest output]
    - id: VP-004
      objective: Index or ignore-rule changes between two independent passes are observed (EB-4); no answer carries over.
      level: unit
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [membership pass lifetime, cross-pass invalidation]
      risk_tags: [shared/core utility, cache]
      triggers: []
      setup: [ScopeEvidenceTests workspace; ignored untracked ref R]
      inputs: "case 1: pass A accepts R; then git add -f R and commit; pass B checks R. case 2: pass A refuses tracked R; then git rm --cached R and commit; pass B checks R. case 3: same two-step sequences with no pass active."
      steps: [run each case; passes are separate `with evidence_membership_pass()` blocks; also a nested `with` inside A is exited before mutation]
      expected_result: "case 1: pass B raises CheckError scope_evidence_invalid / \"Runtime evidence must be ignored and untracked\" / path R. case 2: pass B accepts (returns None). case 3: identical outcomes to cases 1 and 2. After the outermost block exits, no pass is active (a following no-pass call issues a live git query)."
      evidence_required: [unittest output]
    - id: VP-005
      objective: Inside one pass, membership checks for existing refs cost a constant number of git subprocesses with answers equal to the no-pass answers.
      level: unit
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [ignored_runtime_ref subprocess cost, batched priming equivalence]
      risk_tags: [performance, security-boundary]
      triggers: []
      setup: [ScopeEvidenceTests workspace; 20 ignored untracked refs under the workflow evidence dir including names with a space, a non-ASCII character and a nested subdirectory; plus one tracked ref (git add -f, commit) and one absent ref]
      inputs: "every ref checked twice inside one pass; same set checked once with no pass; then inside a new pass: absent ref A checked, A written as a regular file, A checked again"
      steps: [count git subprocesses per phase]
      expected_result: "In-pass phase over existing refs: at most 2 git subprocesses in total; per-ref outcome (accepted, or CheckError code/message/path) equal to the no-pass outcome. No-pass phase: at least one git subprocess per call (no reuse). Absent-then-written ref: first check adds at most 1 git subprocess and is accepted; recheck after writing adds 0 and is accepted."
      evidence_required: [unittest output with asserted counts]
    - id: VP-006
      objective: partition() is a deterministic, complete, disjoint assignment that picks up new IDs and rejects stale weights.
      level: unit
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [shard assignment completeness]
      risk_tags: [ci-coverage]
      triggers: []
      setup: [synthetic IDs "m.C.test_a".."m.C.test_j" plus "m.C.test_new_unknown"; weights for a subset of method names]
      inputs: 'partition(ids, 4, weights); partition(reversed(ids), 4, weights); partition(ids, 4, weights plus {"test_gone": 5}); partition(ids[:2], 4, weights)'
      steps: [compare results]
      expected_result: "Union of shards == set(ids), shards pairwise disjoint, no duplicates, test_new_unknown present in exactly one shard, identical output for both input orders; stale weight key raises ValueError; more shards than IDs raises ValueError (empty shard)."
      evidence_required: [unittest output]
    - id: VP-007
      objective: The real default-activation file partitions to exactly its discovered IDs, B3/B4 included.
      level: contract
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [default-activation shard coverage, B3/B4 on PR]
      risk_tags: [ci-coverage]
      triggers: []
      setup: [repository checkout]
      inputs: "IDs from unittest.TestLoader().discover('.agents/tests', pattern='test_knowledge_default_activation.py'); partition(ids, 4) with the module WEIGHTS; CLI `python .agents/scripts/unittest_shard.py --shard K --of 4 --list` for K=1..4"
      steps: [load without running tests, compute partition, run --list four times]
      expected_result: "Union == discovered IDs exactly (31 today; asserted as set equality, not a count), disjoint, every ID whose method starts with test_b3_ or test_b4_ is present, no stale-weight error, every shard nonempty; the four --list outputs together equal the discovered set with no repeats and each exits 0."
      evidence_required: [unittest output; --list outputs]
    - id: VP-008
      objective: CI file contract for the shard matrix and enrollment.
      level: contract
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [CI shard job, PR trigger coverage]
      risk_tags: [ci-coverage]
      triggers: []
      setup: [read .github/workflows/agent-contracts.yml as text with the existing ci_step_* helpers]
      inputs: 'workflow text; in-memory copies with (a) one shard value removed from the matrix, (b) `--of` changed to 3, (c) `fail-fast: false` removed'
      steps: [parse real file, parse each copy]
      expected_result: "Real file: exactly one job runs unittest_shard.py with `--shard ${{ matrix.shard }} --of N`, its matrix shard list equals [1..N], it sets fail-fast: false, no non-commented step runs unittest with -p test_knowledge_default_activation.py, test_unittest_shard.py has exactly one per-file discover step, and on: still lists pull_request. Copies (a), (b), (c) each fail the contract check."
      evidence_required: [unittest output]
    - id: VP-009
      objective: Existing VP-014/VP-017 CI enrollment tests still pass unchanged.
      level: regression
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [CI enrollment contract]
      risk_tags: [ci-coverage]
      triggers: []
      setup: []
      inputs: python -m unittest discover -s .agents/tests -p "test_contract_validators.py" -v
      steps: [run]
      expected_result: Exit 0; all test_vp014_* and test_vp017_* methods pass; the methods themselves are unmodified versus HEAD.
      evidence_required: [command output, git diff of those methods is empty]
    - id: VP-010
      objective: Invocation inventory proves no PR test was dropped and only the two true duplicates were removed.
      level: contract
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [PR CI test inventory, failure visibility]
      risk_tags: [ci-coverage]
      triggers: []
      setup: [git show HEAD:.github/workflows/agent-contracts.yml vs worktree file]
      inputs: every non-comment `unittest`, `node --test`/`node <file>` and validator command line per job, before and after
      steps: [diff the two inventories; list `if:` conditions of harness steps before and after]
      expected_result: "Exact differences only: (1) validate whole-file test_knowledge_default_activation.py discover removed and replaced by the default-activation job running unittest_shard.py for shards 1..4; (2) harness line `test_knowledge_bootstrap.py' -k vp` removed while validate's full test_knowledge_bootstrap.py remains; (3) harness native step lists only test_advisor_reconciliation_stage3.mjs with the same ^VP- pattern while validate's full test_knowledge_core_task_guard.mjs remains; (4) validate gains the test_unittest_shard.py step. v5-compatibility-fixtures and windows jobs are byte-identical; every harness step that had `if: ${{ !cancelled() }}` still has it."
      evidence_required: [inventory diff in tester report]
    - id: VP-011
      objective: Neighbor admission/publication suites stay green.
      level: regression
      mandatory: true
      selection_policy: impact_based
      freshness_policy: fresh_required
      impact_targets: [runtime-evidence admission callers, state publication, closed() lineage verification]
      impact_paths: [.agents/scripts/check_knowledge_targets.py, .agents/scripts/runtime_state_publication.py, .agents/scripts/knowledge_candidate_validation.py, .agents/scripts/knowledge_core.py]
      risk_tags: [shared/core utility]
      triggers: []
      setup: []
      inputs: "discover -p for test_knowledge_scope.py, test_check_knowledge_targets.py, test_knowledge_core.py, test_knowledge_plan_controls.py, test_knowledge_recovery.py, test_runtime_state_publication.py, test_knowledge_bootstrap.py, test_knowledge_worktree.py; plus the six validate candidate-integration methods (agent-contracts.yml validate step)"
      steps: [run each]
      expected_result: Every command exits 0 with no new skips.
      evidence_required: [command outputs]
    - id: VP-012
      objective: Full default-activation file passes through the shard runner.
      level: integration
      mandatory: true
      selection_policy: trigger_based
      freshness_policy: fresh_required
      impact_targets: [default-activation lifecycle regression]
      risk_tags: [shared/core utility]
      triggers: [VP-014 PR run is unavailable before TESTING closes, any VP-011 failure in candidate integration]
      setup: []
      inputs: python .agents/scripts/unittest_shard.py --shard K --of 4 for K=1..4 (may run as parallel local processes)
      steps: [run all four]
      expected_result: All four exit 0; the union of executed IDs equals the VP-007 discovered set.
      evidence_required: [four command outputs with durations]
    - id: VP-013
      objective: AC-6 measured reduction of git subprocesses on test_active_bug.
      level: functional
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [admission subprocess cost]
      risk_tags: [performance]
      triggers: []
      setup: [PYTHONPATH=.agents/tests and .agents/scripts]
      inputs: python -m cProfile -o <evidence-dir>/prof_active_bug.out -m unittest test_knowledge_default_activation.DefaultActivationTests.test_active_bug
      steps: [run; read ncalls/cumtime of check_knowledge_targets.py:git and ignored_runtime_ref with pstats]
      expected_result: "Test passes; check_knowledge_targets git ncalls <= 2500 (derived threshold pending user confirmation, spec Q1) versus baseline 7208; report total wall time and git cumtime versus baseline 167 s / 143 s."
      evidence_required: [pstats excerpt, wall time]
    - id: VP-014
      objective: AC-1 PR wall time on GitHub.
      level: functional
      mandatory: true
      selection_policy: trigger_based
      freshness_policy: fresh_required
      impact_targets: [PR CI wall time]
      risk_tags: [ci-coverage, performance]
      triggers: [a pull_request run of agent-contracts.yml exists for the implementation commit]
      setup: [user-authorized push and PR (spec Q2)]
      inputs: the PR run's job timings and shard logs
      steps: [read job start/end times; read per-test durations from shard logs]
      expected_result: "All jobs succeed; wall time (first job start to last job end) <= 15 min (derived, spec Q1); slowest default-activation shard < 820 s; each shard log lists per-test durations; union of IDs run by the four shards equals the VP-007 set."
      evidence_required: [run URL, job timing table, per-test durations vs ci-timing-and-profile.md baseline]
  execution_order: [VP-001, VP-002, VP-003, VP-004, VP-005, VP-006, VP-007, VP-008, VP-009, VP-010, VP-011, VP-013, VP-012, VP-014]
  verification_mapping:
    - pre_obligation_id: PRE-O-001
      requirement_or_case_ids: [REQ-001, VP-001, VP-002]
      observable_surface: ignored_runtime_ref refusal (CheckError code/message/path) for tracked and not-ignored runtime refs
      expected_result: "Given a tracked (or untracked non-ignored) runtime ref, When ignored_runtime_ref runs with or without a pass, Then CheckError scope_evidence_invalid / \"Runtime evidence must be ignored and untracked\" / path=ref."
      existing_check: .agents/tests/test_knowledge_scope.py ScopeEvidenceTests.test_runtime_control_must_be_ignored_untracked (tracked case via make_scope_check; no exact message, no non-ignored case)
      coverage_gap: exact code/message/path; non-ignored case; in-pass variant
      artifact_action: extend
      source_ref: spec REQ-001; exploration §2
    - pre_obligation_id: PRE-O-002
      requirement_or_case_ids: [REQ-002, VP-003]
      observable_surface: ignored_runtime_ref check order and live filesystem check
      expected_result: "Given a pass that already accepted R, When R becomes a directory or a foreign/non-canonical ref is passed, Then the same CheckError as without a pass, and foreign/non-canonical inputs issue no git call."
      existing_check: null
      coverage_gap: no test pins order or filesystem liveness
      artifact_action: extend
      source_ref: spec REQ-002; implementation-plan DEC-002
    - pre_obligation_id: PRE-O-003
      requirement_or_case_ids: [REQ-003, VP-004]
      observable_surface: evidence_membership_pass lifetime
      expected_result: "Given R accepted (or refused) in pass A, When index membership of R changes before pass B, Then pass B reflects the new state; nested exit leaves no active pass."
      existing_check: test_knowledge_scope.py:104-111 (between-call change, no pass API)
      coverage_gap: explicit pass boundary and reverse (refused→accepted) direction
      artifact_action: extend
      source_ref: spec REQ-003; implementation-plan DEC-001
    - pre_obligation_id: PRE-O-004
      requirement_or_case_ids: [REQ-004, VP-005]
      observable_surface: git subprocess count and per-ref outcome equivalence inside one pass
      expected_result: "Given 20+ existing refs of mixed membership, When checked twice in one pass, Then at most 2 git subprocesses and outcomes equal to no-pass outcomes; an absent ref later written is accepted with no extra call on recheck."
      existing_check: null
      coverage_gap: no subprocess-count or equivalence test
      artifact_action: extend
      source_ref: spec REQ-004; implementation-plan DEC-002
    - pre_obligation_id: PRE-O-005
      requirement_or_case_ids: [REQ-006, VP-006]
      observable_surface: unittest_shard.partition
      expected_result: "Given IDs incl. an unknown one, When partitioned into 4, Then complete, disjoint, order-independent; stale weights and empty shards raise ValueError."
      existing_check: null
      coverage_gap: new surface
      artifact_action: create
      source_ref: spec REQ-006; implementation-plan DEC-004
    - pre_obligation_id: PRE-O-006
      requirement_or_case_ids: [REQ-005, REQ-006, VP-007]
      observable_surface: shard runner over the real test file (load and --list only)
      expected_result: "Given the current file, When partitioned into 4, Then union == discovered IDs incl. all test_b3_*/test_b4_*, every shard nonempty, --list outputs reconcile."
      existing_check: null
      coverage_gap: new surface
      artifact_action: create
      source_ref: spec REQ-005, REQ-006
    - pre_obligation_id: PRE-O-007
      requirement_or_case_ids: [REQ-005, REQ-007, VP-008, VP-009]
      observable_surface: .github/workflows/agent-contracts.yml text contract
      expected_result: "Given the workflow text, When parsed, Then one fail-fast:false matrix job covers shards 1..N matching --of N on pull_request, no whole-file default-activation step, test_unittest_shard.py enrolled once; existing test_vp014_*/test_vp017_* pass unchanged."
      existing_check: .agents/tests/test_contract_validators.py test_vp014_*, test_vp017_* (ci_step_* helpers)
      coverage_gap: shard job contract
      artifact_action: extend
      source_ref: spec REQ-005, REQ-007; implementation-plan DEC-005
    - pre_obligation_id: PRE-O-008
      requirement_or_case_ids: [REQ-005, REQ-008, VP-010]
      observable_surface: per-job invocation inventory HEAD vs change
      expected_result: "Given HEAD and changed workflow, When inventories are diffed, Then only the four listed differences exist and !cancelled() conditions are retained."
      existing_check: null
      coverage_gap: one-time evidence; no permanent test (would pin a mutable inventory)
      artifact_action: create
      source_ref: spec REQ-005, REQ-008
  non_goals: [timing-based assertions in unit tests, testing git() or tracked_index_entry directly, testing inline checks in knowledge_lifecycle/knowledge_recovery_control (unchanged by DEC-003), permanent pinning of the full CI step inventory, measuring runner concurrency]
  zero_obligation_rationale: null
  pre_test_partition_proposal:
    strategy: dependency_aware
    max_partitions: 2
    partitions:
      - id: PRE-P01
        obligation_ids: [PRE-O-001, PRE-O-002, PRE-O-003, PRE-O-004]
        rationale: All extend test_knowledge_scope.py and share the ScopeEvidenceTests Git fixture and the evidence_membership_pass seam.
        effort_hint: medium
        assumptions: [TASK-001 scaffold present]
        evidence_refs: [implementation-plan DEC-001, DEC-002]
      - id: PRE-P02
        obligation_ids: [PRE-O-005, PRE-O-006, PRE-O-007, PRE-O-008]
        rationale: Shard runner and CI-file contract; touches test_unittest_shard.py and test_contract_validators.py only.
        effort_hint: medium
        assumptions: [TASK-001 scaffold present]
        evidence_refs: [implementation-plan DEC-004, DEC-005]
    cross_partition:
      known_shared_resources: [.agents/tests/test_check_knowledge_targets.py Workspace helper (read-only import)]
      known_conflicts: []
      unresolved_dependencies: []
    fallback: sequential
```

Known gaps and estimates: PRE design effort medium (8 obligations, two new seams). VP-014 depends on an authorized PR run (spec Q2); VP-013/VP-014 thresholds are derived (spec Q1). Shard order independence is structurally supported (private workspaces, context-managed B3/B4 flag patches) but only VP-012/VP-014 exercise it empirically.
