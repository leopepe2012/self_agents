# b0afaed review remediation — verification plan

This plan is tester-consumable. Scope: REQ-001 to REQ-009 in [spec.md](spec.md), the changes in [implementation-plan.md](implementation-plan.md) and the tasks in [tasks.md](tasks.md).

This remediation has **no PRE stage**. Tester creates the detecting checks for RC-003 and PG-002, plus the checks for each fix, in the final TESTING gate after REMEDIATION. Expected results below are fixed by the approved findings and decisions. They must not be derived from the code as implemented.

## Conventions

- Python suites run with `unittest`. Each correction lifecycle class is skipped unless `default_live_enabled()`, so evidence must show **0 skipped** for the selected classes.
- **File-level commands:**
  - `python -m unittest discover -s .agents/tests -p test_knowledge_return_correction.py -v`
  - `python -m unittest discover -s .agents/tests -p test_knowledge_return_correction_lifecycle.py -v`
  - `python -m unittest discover -s .agents/tests -p test_knowledge_recovery.py -v`
  - `python -m unittest discover -s .agents/tests -p test_knowledge_worktree.py -v`
  - `node --test .agents/tests/test_knowledge_core_task_guard.mjs`
- **Single test:** `PYTHONPATH=.agents/tests python -m unittest -v <module>.<Class>.<method>` or `node --test --test-name-pattern "<title>" .agents/tests/test_knowledge_core_task_guard.mjs`. Tester resolves the method names.
- **Not selected:** `test_knowledge_default_activation.py`, which takes about 30 minutes in CI. No finding changes default-activation, profile-matrix or redelivery behaviour, so none requires it.
- **Fixtures:** reuse existing ones. The correction cases use `CorrectionLifecycleTests` (the PRE fixture with real worktree, claim, baselines, immutable store and CAS). The guard cases use the linked-worktree harness fixture used by the existing VP024/D05 guard tests. Python owner-transfer lineage builders are in `test_knowledge_operator_recovery.py` (`BoundWorkflow`, `IdleTransferTests`). No fixture reorganization; if a shared-fixture edit becomes necessary, report it as `verification_plan_gap`.

```yaml
verification_plan:
  objective: Prove the eight accepted b0afaed findings are fixed with fail-closed semantics intact, and the previously undetected behaviours now have deterministic checks.
  source_acceptance_criteria: [REQ-001, REQ-002, REQ-003, REQ-004, REQ-005, REQ-006, REQ-007, REQ-008, REQ-009]
  environment:
    prerequisites:
      - Run from the repository root; git and python on PATH. Correction lifecycle classes must not be skipped (default_live_enabled() is true at HEAD).
      - Guard cases need a real git-initialized linked worktree fixture with the runtime folder excluded, as in the existing linked fixture.
    constraints:
      - Use real pinned reads for correction cases; do not patch `pointer`, `evidence_bytes`, `optional_regular_path` or `validate_tester_delivery` in lifecycle cases.
      - Do not patch `verifiedBindingOwner`/`requireCurrentOwner` in PG-002 cases; the python `current_binding` reader is the system under test.
      - Do not select test_knowledge_default_activation.py.
  cases:
    - id: VP-001
      objective: RC-001. A certainly absent original evidence ref settles through the uncorrectable route.
      level: integration
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [tester correction eligibility classification, uncorrectable settlement of a completed tester parent]
      risk_tags: [state-integrity, fail-closed]
      triggers: []
      setup: [CorrectionLifecycleTests PRE fixture; the original pre-test-report has one observation whose evidence_refs names a workspace-relative POSIX path under the workflow evidence folder that does not exist]
      inputs: prepare request {context_observation: parent observation, dispatch: tester-1-c1}; uncorrectable request {reason: nonblank, context_observation: parent observation}
      steps: [record state bytes, call prepare, call uncorrectable, re-read state bytes, store the resolution and publish uncorrectable]
      expected_result: >-
        prepare raises CheckError with code correction_ineligible. uncorrectable returns a
        resolution with outcome uncorrectable_return and transition_authorized false. The
        state file bytes are identical before and after both calls. Publishing returns
        ordinary_success false, outstanding_boundary becomes null, results stay [],
        boundary_history gains exactly the resolution pointer, and the original report
        snapshot bytes equal the original report.
      evidence_required: [test id, pass output, 0 skipped]
    - id: VP-002
      objective: RC-001/DEC-001. Unit-level policy classification table.
      level: unit
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [tester_failure_policy classification]
      risk_tags: [fail-closed]
      triggers: []
      setup: [temporary directory root, never the repository cwd; final-kind facts]
      inputs: "evidence_refs values: (a) absent POSIX path; (b) non-POSIX raw values: absolute path, backslash path, path with a :line suffix whose prefix is absent; (c) a directory at the referenced path, i.e. non-regular and unsafe; (d) an absent path that appears only under a non-evidence _ref key; (e) mix of (a) and (c)"
      steps: [call tester_failure_policy with empty repairs and evidence and a refusal error]
      expected_result: >-
        (a) and (b) return missing_original_evidence. (c), (d) and (e) return
        invalid_or_stale_evidence. In every case validate_tester_delivery is not called
        when the result comes from the unpinned-ref branch. The existing assertion in
        test_tester_policy_refuses_missing_evidence_before_any_normalization is updated
        from invalid_or_stale_evidence to missing_original_evidence for its absent ref,
        and is moved to a temporary root.
      evidence_required: [test ids, pass output]
    - id: VP-003
      objective: RC-001 and DOC-002. Held classes stay held for both routes, and the refusal names the real exit.
      level: integration
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [held correction refusal, uncorrectable allowlist]
      risk_tags: [fail-closed, state-integrity]
      triggers: []
      setup: [CorrectionLifecycleTests PRE fixture]
      inputs: "(i) the observation evidence_refs names a path occupied by a directory (unsafe pin); (ii) all refs pinned, but the report fails validation for a non-mechanical, non-reason reason (the :346 fall-through)"
      steps: [record state bytes, call prepare, call uncorrectable with reason and context_observation, re-read state]
      expected_result: >-
        For (i) and (ii), prepare raises CheckError code correction_uncertain. Its message
        contains unclassified_or_unproved, contains neither "authorized fresh execution"
        nor "fresh execution", and names partial/interrupted recovery. uncorrectable raises
        CheckError code correction_uncertain. The state bytes are unchanged and
        assert_parent_held holds: outstanding_boundary and dispatch_claim are unchanged,
        results is [], the cycle token is unchanged and agent_outputs is [].
      evidence_required: [test ids, pass output, 0 skipped]
    - id: VP-004
      objective: RC-002. A correction child's edit to the allowed and pinned PRE manifest settles as correction_failed.
      level: integration
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [correction resolve settlement, in-scope correction output vs drift]
      risk_tags: [state-integrity, fail-closed]
      triggers: []
      setup: [prepare_arm_claim(1) in CorrectionLifecycleTests; change the manifest bytes, e.g. append whitespace; completed chain and context observation captured]
      inputs: resolve request {context_observation}
      steps: [call resolve, store the resolution, publish correction-commit]
      expected_result: >-
        resolve returns outcome correction_failed with diagnostic.code
        correction_changes_fact (no exception escapes). attempt_snapshots lists both
        allowed paths, and the manifest snapshot bytes equal the edited bytes. The commit
        publishes correction_committed, correction_boundary and correction_claim are
        removed, the lineage has 1 settled row, and the parent stays held.
      evidence_required: [test id, pass output, 0 skipped]
    - id: VP-005
      objective: RC-002 follow-on. Retained failed-attempt bytes make the parent certainly ineligible, so uncorrectable settles.
      level: integration
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [retry eligibility after correction_failed, uncorrectable after correction_failed]
      risk_tags: [state-integrity]
      triggers: []
      setup: [state after VP-004 with the edited manifest left in the workspace]
      inputs: prepare {context_observation: parent observation, dispatch: tester-1-c2}; uncorrectable {reason, context_observation: parent observation}
      steps: [record state bytes, call prepare, call uncorrectable, re-read state, publish uncorrectable]
      expected_result: >-
        prepare raises CheckError code correction_ineligible and no second lineage row is
        added. uncorrectable returns outcome uncorrectable_return with
        correction_lineage equal to the one-row lineage. The state bytes are unchanged
        before publish. Publishing returns ordinary_success false and
        outstanding_boundary becomes null.
      evidence_required: [test id, pass output, 0 skipped]
    - id: VP-006
      objective: RC-002 negative. Drift that is not the attempt's retained output stays held.
      level: integration
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [retry eligibility after correction_failed]
      risk_tags: [fail-closed]
      triggers: []
      setup: [state after VP-004; then overwrite the manifest with third bytes that differ from both the original and the attempt snapshot]
      inputs: same prepare and uncorrectable requests as VP-005
      steps: [record state bytes, call prepare, call uncorrectable, re-read state]
      expected_result: >-
        Both calls raise CheckError with a code outside {correction_ineligible,
        correction_identity_mismatch, correction_preflight_invalid}. The state bytes are
        unchanged and outstanding_boundary and dispatch_claim are unchanged. The existing
        test_tester_correction_rechecks_cycle_and_input_pins still passes unchanged
        (cycle-token and plan drift during resolve still hold).
      evidence_required: [test id, pass output, 0 skipped]
    - id: VP-007
      objective: RC-003(d). recovery_status refuses an outstanding boundary whose owner epoch or native owner differs from the verified owner.
      level: unit
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [recovery_status owner-epoch refusal]
      risk_tags: [security-boundary]
      triggers: []
      setup: [boundary pointer and lifecycle as in RecoveryTests; owner_status reports owner_epoch 1 and binding_owner X. owner_status may be stubbed at the knowledge_owner_recovery boundary because recovery_status's comparison is under test]
      inputs: "(a) boundary owner_epoch 0, native_owner X; (b) owner_epoch 1, native_owner Y; (c) owner_epoch None from owner_status (not enrolled)"
      steps: [call recovery_status]
      expected_result: >-
        (a) and (b) raise CheckError whose message is exactly "Outstanding boundary
        differs from verified owner epoch". (c) does not raise that refusal, and
        returns a recovery_status outcome with transition_authorized false.
      evidence_required: [test ids, pass output]
    - id: VP-008
      objective: PG-001. One task tool_call event verifies worktree and owner once.
      level: integration
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [guard per-event verification cost]
      risk_tags: [performance, fail-closed]
      triggers: []
      setup: "Bound harness-v1 linked-worktree fixture. Count spawnSync calls made by the guard from event start, e.g. by wrapping node:child_process spawnSync and calling module.syncBuiltinESMExports() before the guard module is imported; the counting technique is tester-owned. For the python count, use the enrolled lineage fixture from VP-011."
      inputs: one marked task event processed as guardWrite(event), before(event,{commit:false}), before(event), all with the same event object and no state change between phases
      steps: [reset counters after bind, run the three phases]
      expected_result: >-
        Exactly 3 git rev-parse spawns for the whole event (not 9). The python spawn count
        is 0 without recovery_authority/owner_transfers, and exactly 1 with the valid
        enrolled lineage. Verdicts are the same as before the change (admitted and
        claimed once).
      evidence_required: [test id, pass output, observed counts]
    - id: VP-009
      objective: PG-001/DEC-003. No cross-event reuse, byte changes invalidate, failures are not cached.
      level: integration
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [guard memo safety]
      risk_tags: [security-boundary, fail-closed]
      triggers: []
      setup: same fixture and counter as VP-008
      inputs: "(a) two distinct bash events with unchanged state; (b) one task event where state file bytes change between guardWrite(E) and before(E,{commit:false}); (c) one event E where guardWrite(E) fails because the occupant is corrupt or mismatched, followed by before(E,{commit:false}) on the same E"
      steps: [run each scenario with fresh counters]
      expected_result: >-
        (a) 3 git spawns per event, 6 in total. (b) before re-verifies (git count
        increases by 3) and returns the verdict for the new bytes. (c) guardWrite blocks
        with a worktree_identity_mismatch reason; before re-runs verification (git count
        increases) and blocks again; no success is recorded.
      evidence_required: [test ids, pass output, observed counts]
    - id: VP-010
      objective: PG-002. An unbound foreign main session in an occupied harness-v1 linked worktree is refused by the occupant pre-check, and its read-only use is not blocked.
      level: integration
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [occupied-worktree refusal of an unbound foreign session, read-only access of an unbound foreign session]
      risk_tags: [security-boundary]
      triggers: []
      setup: harness-v1 linked fixture where session A is bound, so a real retained binding owned by session A and the worktree occupant record exist. Session B is a different main session file that never bound the workflow (no selection). Test-only; no guard production change.
      inputs: "session B, agent kind main: (a) an edit tool event with a string input.path; (b) a marked task event; (c) a read tool event"
      steps: [record state bytes, "(a) guardWrite", "(b) before(event,{commit:false}) and before(event)", "(c) guardWrite and before", re-read state bytes]
      expected_result: >-
        (a) guardWrite and (b) both before calls return block true with the exact
        reason "Knowledge core candidate: occupied worktree; use a separate linked
        worktree" (guard occupant pre-check, guardWrite and before). (c) guardWrite
        and before both return undefined: owner-lineage verification does not block
        the read. No claim callback is invoked and the state bytes are unchanged. The
        exact owner-lineage messages stay covered elsewhere: "foreign or retired owner;
        use a separate linked worktree or authorized recovery" by VP-011 (retired
        session A after transfer) and "current outstanding boundary differs from
        dispatch" by VP-015. VP-010 does not assert either of them.
      evidence_required: [test id, pass output]
    - id: VP-011
      objective: PG-002. Admission after a legitimate owner transfer.
      level: integration
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [owner transfer admission]
      risk_tags: [security-boundary]
      triggers: []
      setup: real enrolled recovery_authority plus one verified owner transfer from A to B (built with the existing Python owner-recovery path); boundary owner_epoch equal to the owner_transfers length
      inputs: marked task and bash from session B; the same from session A
      steps: [run the guard phases for each session]
      expected_result: >-
        Session B is admitted (undefined verdicts; claim invoked exactly once on commit).
        Session A is refused with exactly "foreign or retired owner; use a separate
        linked worktree or authorized recovery".
      evidence_required: [test id, pass output]
    - id: VP-012
      objective: PG-002. An enrolled workflow without a retained binding is refused.
      level: integration
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [original durable binding requirement]
      risk_tags: [security-boundary]
      triggers: []
      setup: workflow state with recovery_authority set and the retained binding file removed
      inputs: guardWrite on bash, before on a marked task, and bind
      steps: [invoke each]
      expected_result: >-
        guardWrite and before block with exactly "original durable binding required".
        bind throws "original durable binding required for enrolled workflow".
      evidence_required: [test id, pass output]
    - id: VP-013
      objective: PG-002. A state change during owner admission is refused.
      level: integration
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [owner admission atomicity]
      risk_tags: [concurrency, security-boundary]
      triggers: []
      setup: enrolled fixture; deterministically make the second read of the state file return different bytes (for example by patching fs.readFileSync on the default fs export for that path only, or by changing the file between the state object and the re-read)
      inputs: a marked task
      steps: [run before]
      expected_result: block true with exactly "owner state changed during admission"; no claim is invoked.
      evidence_required: [test id, pass output]
    - id: VP-014
      objective: PG-002. An armed boundary with a foreign native_owner is refused.
      level: integration
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [armed boundary owner check]
      risk_tags: [security-boundary]
      triggers: []
      setup: harness-v1 or enrolled fixture where the current session is the verified owner, but the outstanding boundary native_owner is another session digest
      inputs: a marked task from the current owner
      steps: [run before]
      expected_result: block true with exactly "armed boundary differs from current authorized owner"; no claim is invoked.
      evidence_required: [test id, pass output]
    - id: VP-015
      objective: PG-002. The owner-epoch test asserts one exact message.
      level: integration
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [boundary owner_epoch vs transfer lineage]
      risk_tags: [security-boundary]
      triggers: []
      setup: rewrite the test at test_knowledge_core_task_guard.mjs:448-458 to use the valid enrolled lineage, with every boundary field matching except owner_epoch, which differs from the owner_transfers length
      inputs: a marked task from the verified owner
      steps: [run before; repeat with a matching owner_epoch as a control]
      expected_result: >-
        The mismatch blocks with exactly "current outstanding boundary differs from
        dispatch" (no regex alternation). The matching control is admitted.
      evidence_required: [test id, pass output]
    - id: VP-016
      objective: PG-003. Python same_directory matches JS sameDirectory.
      level: unit
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [directory identity parity]
      risk_tags: [security-boundary]
      triggers: []
      setup: OS-independent; patch the os reference used by knowledge_worktree (name 'nt' and stat results) rather than global os.name
      inputs: "(a) two distinct absolute directory paths whose stats report st_ino 0 and equal st_dev; (b) the same paths with equal nonzero st_ino and st_dev; (c) right is relative; (d) left is not a str; (e) one path is a regular file; (f) a non-nt OS with different strings"
      steps: [call same_directory]
      expected_result: (a) False, (b) True, (c) False, (d) False, (e) False, (f) False. Identical strings still return True.
      evidence_required: [test ids, pass output]
    - id: VP-017
      objective: Correction regression after CHG-001 to CHG-004.
      level: regression
      mandatory: true
      selection_policy: impact_based
      freshness_policy: fresh_required
      impact_targets: [correction prepare/claim/resolve/commit, uncorrectable, corrected selection]
      impact_paths: [.agents/scripts/knowledge_return_correction.py]
      risk_tags: [state-integrity]
      triggers: []
      setup: []
      inputs: whole files
      steps: [run test_knowledge_return_correction.py and test_knowledge_return_correction_lifecycle.py]
      expected_result: All tests pass with 0 skipped, including the existing VP031, VP032, VP033, VP034 and VP035 cases and test_sr002_uncertain_return_evidence_cannot_settle_parent.
      evidence_required: [command, exit code 0, counts]
    - id: VP-018
      objective: Stage evidence regression after CHG-002, plus tester close and preseal paths.
      level: regression
      mandatory: true
      selection_policy: impact_based
      freshness_policy: fresh_required
      impact_targets: [validate_tester_delivery report_evidence pointers, preseal recovery]
      impact_paths: [.agents/scripts/knowledge_stage_evidence.py, .agents/scripts/knowledge_return_correction.py]
      risk_tags: [public-contract]
      triggers: []
      setup: []
      inputs: whole files
      steps: ["python -m unittest discover -s .agents/tests -p test_pre_report_diagnostics.py -v", "python -m unittest discover -s .agents/tests -p test_tester_stage.py -v"]
      expected_result: All tests pass; validate_tester_delivery outputs are unchanged.
      evidence_required: [commands, exit codes, counts]
    - id: VP-019
      objective: Guard and extension regression after CHG-005.
      level: regression
      mandatory: true
      selection_policy: impact_based
      freshness_policy: fresh_required
      impact_targets: [guard admission, advisor tool_call wiring]
      impact_paths: [.agents/scripts/knowledge-core-task-guard.mjs]
      risk_tags: [security-boundary]
      triggers: []
      setup: []
      inputs: whole files
      steps: ["node --test .agents/tests/test_knowledge_core_task_guard.mjs", "node --test .agents/tests/test_advisor_reconciliation*.mjs (expand the glob in bash)"]
      expected_result: >-
        Both commands exit 0 with 0 failures. Every test in
        test_knowledge_core_task_guard.mjs passes, including the revised VP-010 check,
        and every advisor reconciliation suite passes. No existing guard message
        assertion changes, except the VP-015 rewrite.
      evidence_required: [commands, exit codes, counts]
    - id: VP-020
      objective: Worktree and owner-binding regression after CHG-006.
      level: regression
      mandatory: true
      selection_policy: impact_based
      freshness_policy: fresh_required
      impact_targets: [verified_identity, current_binding workspace check, owner recovery]
      impact_paths: [.agents/scripts/knowledge_worktree.py]
      risk_tags: [security-boundary]
      triggers: []
      setup: []
      inputs: whole files
      steps: ["python -m unittest discover -s .agents/tests -p test_knowledge_worktree.py -v", "python -m unittest discover -s .agents/tests -p test_knowledge_operator_recovery.py -v", "python -m unittest discover -s .agents/tests -p test_knowledge_recovery.py -v"]
      expected_result: All tests pass.
      evidence_required: [commands, exit codes, counts]
    - id: VP-021
      objective: Contract-doc validators after CHG-007.
      level: contract
      mandatory: true
      selection_policy: impact_based
      freshness_policy: fresh_required
      impact_targets: [RUNTIME_CONTRACT validator literals]
      impact_paths: [.agents/orchestration/contracts/RUNTIME_CONTRACT.md]
      risk_tags: [public-contract]
      triggers: []
      setup: []
      inputs: repository root (worktree) and a pristine extraction of b0afaed
      steps:
        - "python .agents/scripts/validate_agent_contracts.py"
        - "python .agents/scripts/validate_workflow_contracts.py"
        - "git diff --quiet b0afaed -- .agents/tests/test_contract_validators.py (precondition: the test file is unchanged from b0afaed; if not, stop and report verification_plan_gap)"
        - |-
          Worktree run, from the repository root (exit code recorded, not asserted):
          python -m unittest discover -s .agents/tests -p test_contract_validators.py -v > <evidence>/vp021-worktree.log 2>&1
        - |-
          Baseline run on a pristine extraction (exit code recorded, not asserted); delete $B afterwards:
          B=$(mktemp -d) && git archive b0afaed | tar -x -C "$B"
          (cd "$B" && python -m unittest discover -s .agents/tests -p test_contract_validators.py -v) > <evidence>/vp021-b0afaed.log 2>&1
        - |-
          Failing-ID sets, for each log L (summary lines only, so subtest parameters are kept and CRLF is ignored):
          grep -E '^(FAIL|ERROR): ' L | sed 's/\r$//' | sort -u > L.ids
          diff <evidence>/vp021-worktree.log.ids <evidence>/vp021-b0afaed.log.ids
          Also compare the "Ran N tests" line of both logs.
      expected_result: >-
        Both validators exit 0, and the precondition git diff exits 0. Both unittest runs
        report the same "Ran N tests" count. The sorted failing-ID sets are identical:
        diff prints nothing and exits 0. A non-zero unittest exit is accepted only under
        that equality. An ID only in the worktree set is a new failure, and an ID only in
        the b0afaed set is an accidental removal. Either one fails VP-021. At this
        revision both sets are the 16 pre-existing stale assertions listed in the
        revision summary. They are out-of-scope debt and are not fixed here.
      evidence_required: [commands, validator exit codes, both unittest logs, both .ids files, diff output and exit code]
    - id: VP-022
      objective: Broad correction/drain integration.
      level: regression
      mandatory: true
      selection_policy: trigger_based
      freshness_policy: fresh_required
      impact_targets: [candidate correction/drain integration]
      risk_tags: [state-integrity]
      triggers: [VP-017 fails, or the actual delta changes the signature or return shape of prepare, resolve, uncorrectable, repair_pins or validate_tester_delivery]
      setup: []
      inputs: whole file
      steps: ["python -m unittest discover -s .agents/tests -p test_knowledge_candidate_integration.py -v"]
      expected_result: All tests pass.
      evidence_required: [command, exit code, counts]
    - id: VP-023
      objective: DOC-002 and DOC-001 text obligations.
      level: contract
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [operator guidance, acceptance claims]
      risk_tags: [public-contract]
      triggers: []
      setup: []
      inputs: the remediated files
      steps:
        - "grep -c 'authorized fresh execution' .agents/orchestration/contracts/RUNTIME_CONTRACT.md .agents/scripts/knowledge_return_correction.py"
        - "grep -n 'core-uncorrectable\\|core-interrupted\\|core-record-partial' .agents/orchestration/contracts/RUNTIME_CONTRACT.md"
        - "grep -n 'b0afaed\\|46902303236' .agents/plans/2026-12-01-harness-runtime-blockers/phase-1-resilience-acceptance.md"
      expected_result: >-
        The first grep reports 0 for both files. The Harness profile admission and
        correction section names core-uncorrectable for certain ineligibility and
        core-record-partial/core-interrupted for the held class. The acceptance doc names
        b0afaed as the evaluated checkpoint, keeps a PARTIAL / CI BLOCKED status, never
        states that 46902303236 passed, lists RC-001, RC-002, PG-001, PG-002, PG-003 and
        DOC-002 as open residual risks on V04/V05/V18/V21/V25, and maps V05/V25 to this
        package's VP-001/VP-003 test file.
      evidence_required: [grep output]
    - id: VP-024
      objective: REQ-009 invariants.
      level: contract
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [release switches, scope boundary]
      risk_tags: [global-runtime]
      triggers: []
      setup: []
      inputs: remediation delta against b0afaed
      steps: ["git diff --name-only b0afaed", "grep -n 'HARNESS_ENROLLMENT_ENABLED = False' .agents/scripts/workflow_definition.py", "grep -n 'HARNESS_CORRECTION_LIMIT = 2' .agents/scripts/knowledge_return_correction.py"]
      expected_result: >-
        Production/doc delta is limited to the six implementer paths, and test delta
        to the five tester paths, in requested_remediation_scope, plus this planning
        package. The baseline entries .omp/config.yml (already modified, so git diff
        lists it) and the untracked .omp/extensions/jev/yarn.lock keep their baseline
        content. workflow_definition.py is unchanged and both greps match.
      evidence_required: [command output]
  execution_order: [VP-024, VP-002, VP-016, VP-007, VP-001, VP-003, VP-004, VP-005, VP-006, VP-008, VP-009, VP-010, VP-011, VP-012, VP-013, VP-014, VP-015, VP-023, VP-017, VP-018, VP-019, VP-020, VP-021, VP-022]
  verification_mapping:
    - pre_obligation_id: PRE-O-001
      requirement_or_case_ids: [REQ-001, RC-001, VP-001, VP-002]
      observable_surface: core-correction-prepare / core-uncorrectable outcomes for a tester parent whose original evidence is certainly unpinnable
      expected_result: prepare refuses correction_ineligible; uncorrectable settles uncorrectable_return; state bytes unchanged until publish
      existing_check: .agents/tests/test_knowledge_return_correction.py test_tester_policy_refuses_missing_evidence_before_any_normalization (pins the old classification only)
      coverage_gap: no end-to-end routing check; unit assertion encodes the defect
      artifact_action: extend
      source_ref: review-report-cycle1.md RC-001; implementation-plan DEC-001
    - pre_obligation_id: PRE-O-002
      requirement_or_case_ids: [REQ-001, REQ-007, RC-001, DOC-002, VP-003]
      observable_surface: held correction refusal code and message on both routes
      expected_result: correction_uncertain from prepare and uncorrectable; message carries unclassified_or_unproved and the real exit, with no fresh-execution guidance; parent held; state unchanged
      existing_check: null
      coverage_gap: no check that held classes stay held after the fix
      artifact_action: extend
      source_ref: RC-001 step 4; DOC-002; DEC-004
    - pre_obligation_id: PRE-O-003
      requirement_or_case_ids: [REQ-002, RC-002, VP-004]
      observable_surface: core-correction-resolve/commit outcome after an in-scope manifest edit
      expected_result: correction_failed (correction_changes_fact) committed; correction boundary cleared; parent held
      existing_check: .agents/tests/test_knowledge_return_correction_lifecycle.py test_tester_correction_rechecks_cycle_and_input_pins (real drift only)
      coverage_gap: allowed-and-pinned edit not covered
      artifact_action: extend
      source_ref: RC-002; DEC-002
    - pre_obligation_id: PRE-O-004
      requirement_or_case_ids: [REQ-002, RC-002, VP-005, VP-006]
      observable_surface: retry prepare and uncorrectable after a correction_failed attempt left pinned bytes changed
      expected_result: attempt-retained bytes give correction_ineligible and uncorrectable settles; third-party bytes stay held
      existing_check: null
      coverage_gap: follow-on path untested
      artifact_action: extend
      source_ref: RC-002 side effect and fix step 4; DEC-002
    - pre_obligation_id: PRE-O-005
      requirement_or_case_ids: [REQ-003, RC-003, VP-007]
      observable_surface: recovery_status refusal for owner-epoch or native-owner mismatch
      expected_result: exact "Outstanding boundary differs from verified owner epoch"; not raised when not enrolled
      existing_check: null
      coverage_gap: refusal new in b0afaed, untested
      artifact_action: extend
      source_ref: RC-003(d)
    - pre_obligation_id: PRE-O-006
      requirement_or_case_ids: [REQ-004, PG-001, VP-008, VP-009]
      observable_surface: guard spawn counts and verdicts per tool_call event
      expected_result: 3 git and at most 1 python per task event; no cross-event reuse; byte change and failure both recompute
      existing_check: null
      coverage_gap: no spawn-count check
      artifact_action: extend
      source_ref: PG-001; DEC-003
    - pre_obligation_id: PRE-O-007
      requirement_or_case_ids: [REQ-005, PG-002, VP-010, VP-011, VP-012, VP-013, VP-014, VP-015]
      observable_surface: guard owner-lineage refusals and transfer admission
      expected_result: each refusal blocks with its single exact message; the transferred owner is admitted
      existing_check: .agents/tests/test_knowledge_core_task_guard.mjs owner_epoch test at :448-458 (regex alternation)
      coverage_gap: none of the refusal messages is asserted; transfer admission untested
      artifact_action: extend
      source_ref: PG-002
    - pre_obligation_id: PRE-O-008
      requirement_or_case_ids: [REQ-006, PG-003, VP-016]
      observable_surface: knowledge_worktree.same_directory result
      expected_result: identity requires absolute strings, directories, nonzero equal inode and equal device
      existing_check: null
      coverage_gap: no same_directory test
      artifact_action: extend
      source_ref: PG-003; DEC-005
    - pre_obligation_id: PRE-O-009
      requirement_or_case_ids: [REQ-007, REQ-008, DOC-002, DOC-001, VP-023]
      observable_surface: contract and acceptance doc text
      expected_result: no fresh-execution guidance; real exits named; acceptance doc names b0afaed, no CI pass claim, residual risks listed
      existing_check: null
      coverage_gap: documentation; text checks only
      artifact_action: create
      source_ref: DOC-002; DOC-001
    - pre_obligation_id: PRE-O-010
      requirement_or_case_ids: [REQ-009, VP-024]
      observable_surface: release switches and remediation delta
      expected_result: switches unchanged; delta limited to requested scope
      existing_check: null
      coverage_gap: none (command check)
      artifact_action: create
      source_ref: spec REQ-009
  non_goals:
    - test_knowledge_default_activation.py (about 30 min; no finding requires it)
    - CI sharding/concurrency, ignored_runtime_ref batching, fixture reorganization
    - latency measurement for PG-001 (spawn counts only)
    - reviewer side-effect warnings (recovery_status raising, combined PRE errors, manifest-edit contradiction)
  zero_obligation_rationale: null
```

`pre_test_partition_proposal` is omitted because this flow has no PRE stage. For TESTING, a sequencing hint only:
- the Python cases (TASK-008, VP-016) and the guard cases (TASK-009, TASK-010) touch disjoint files;
- the guard cases share one test file, so run them sequentially.

Estimated design effort: medium for RC-001 and RC-002, which need the lifecycle fixture extensions, and high for VP-011, which needs a real owner-transfer lineage.

## Revision summary (gap resolution 1)

Decision reference: `.agents/orchestration/runtime/wf-cr-b0afaed-20261202-evidence/user-decision-gap-resolution-1.json` (vp010 `assert_occupant_refusal`, vp021 `baseline_diff`). Gap evidence: `test-report.json` GAP-VP-010 and GAP-VP-021, runner logs `vp019-guard.log`, `vp021-contracts.log` and `vp021-b0afaed-baseline.log`.

- **VP-010**: changed from an owner-lineage refusal to an occupant pre-check refusal, with a read-only control. The guard does not reach the approved input, an unbound foreign main session, through the owner lineage. It has no selection, and the occupant pre-check refuses edit (`guardWrite`) and the marked task (`before`) first. A read returns early in `guardWrite`, and `before` handles only tasks. The exact owner-lineage messages remain with VP-011 and VP-015. Test-only, with no guard production change. PRE-O-007 is unchanged and still holds.
- **VP-019**: the expected result now states that both suites pass with 0 failures, including the revised VP-010. It failed only because of the old VP-010.
- **VP-021**: changed to a baseline diff. `test_contract_validators.py` has 16 stale failures that reproduce at pristine `b0afaed` and are unrelated to CHG-007. The case now requires the validators to exit 0 and the failing-ID sets to match b0afaed exactly.
- **Out-of-scope debt** (not fixed here; `test_contract_validators.py` is outside this package's tester paths). The 16 failing IDs at `b0afaed`, from `test_contract_validators`:
  - `ContextHubProcedureContractTests.test_vp004_no_runtime_state_definition_or_decision_script_consumes_the_log`
  - `ContextHubPhase2ContractTests.test_vp015_a_prompt_edit_reruns_selection_so_no_row_is_duplicated`
  - `ContextHubPhase2ContractTests.test_vp015_composition_replay_appends_only_conditional_rows_after_the_mandatory_references`
  - `ContextHubPhase2ContractTests.test_vp015_composition_replay_keeps_conditional_rows_one_contiguous_table_when_gaps_follow`
  - `ContextHubPhase2ContractTests.test_vp015_references_helpers_ignore_pipe_lines_inside_a_fenced_gap_block`
  - `ContextHubPhase2ContractTests.test_vp015_selector_exit_two_keeps_the_mandatory_only_dispatch_with_one_fallback_and_no_redispatch`
  - `ContextHubPhase2ContractTests.test_vp016_plain_received_text_keeps_its_exact_bytes`
  - `ContextHubPhase2ContractTests.test_vp016_published_fixture_state_yields_exactly_one_optional_row`
  - `ContextHubPhase2ContractTests.test_vp016_single_string_transport_decodes_once_and_the_unchanged_helper_returns_matching_bytes` (ensure_ascii=True) and (ensure_ascii=False)
  - `ContractValidatorTests.test_vp014_knowledge_contract_and_role_text_literals` (file='.agents/orchestration/ORCHESTRATOR.md', literal='check_knowledge_targets.py')
  - `ContractValidatorTests.test_vp014_testing_contract_documents_version_5_migration_without_micro_tier_exemption` (section='migration', literal='current version is `5`')
  - `ContractValidatorTests.test_workflow_validator_rejects_missing_reuse_contract_declarations` (marker='freshness_policy')
  - `ContractValidatorTests.test_workflow_validator_rejects_schema_version_other_than_definition_version` (workflow='wf_feature_development'), (workflow='wf_bug_resolving') and (workflow='wf_quick_update')
- No other case, ID, mapping, requirement or approved scope changed. `spec.md` and `tasks.md` are unchanged.
