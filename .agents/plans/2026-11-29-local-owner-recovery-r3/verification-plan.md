# Verification plan: local operator cooperative owner recovery and remaining blockers

Spec: [spec.md](./spec.md) · Tasks: [tasks.md](./tasks.md). The expected results below are approved behavior. Tester must not derive them from the current code.

```yaml
verification_plan:
  objective: >-
    Prove keyless startup, exact-owner restriction, fresh keyless local-mode enrollment, the operator-console-only commit route with
    complete audit, the transfer semantics of each recovery case, signed/B3 isolation, old-reader fail-closed compatibility,
    PRE field/line diagnostics with the incident regression, and schedule/retry compatibility, without regressing the R0 fixes or release flags.
  source_acceptance_criteria: [REQ-001, REQ-002, REQ-003, REQ-004, REQ-005, REQ-006, REQ-007, REQ-008, REQ-009, REQ-010, REQ-011, REQ-012, REQ-013, REQ-014]
  environment:
    prerequisites:
      - Run from the repository root with Python 3 and Node available. Integration fixtures need Git and create isolated temporary workspaces.
      - Python test selection uses PYTHONPATH=.agents/tests.
      - The incident fixture is extracted by tester from C:/Users/leope/Downloads/harness-blockers-evidence-wf-dayup-coupon-total-bill.zip (archive A) into .agents/tests/fixtures/pre_incident_n4/pre-test-report.md. Its SHA-256 must be 3b31b18fcdcf1cb6c351c3cb4a12047be408357640eee7086c208d1582129cd6. The only allowed difference is a CRLF<->LF conversion of the whole file. The archive is read-only.
      - The old-reader baseline is commit 0a99a9030e07185c5054046093cd5ace3df98072, extracted test-locally (for example `git archive 0a99a90 .agents/scripts | tar -x -C <tmp>`), never checked out over the worktree.
    constraints:
      - Never touch the live r3 binding, lease, locks or state except the read-only validation in VP-015. Never touch the cancelled r2 runtime state, binding or evidence. Never touch .omp/config.yml or .omp/extensions/jev/yarn.lock.
      - Test-only Ed25519 keys are generated in temporary fixtures, following the existing pattern at test_knowledge_core_task_guard.mjs:277.
      - Operator input is scripted only through the approved in-process `main(argv, console=...)` seam. The negative cases spawn the real CLI without a console device.
      - Fixture runs are not installed-host evidence. Installed acceptance is the separate ledger scope (REQ-013).
  cases:
    - id: VP-001
      objective: Keyless startup is the default, and keyed enrollment refusal is unchanged (R1)
      level: unit
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [core bind key pin, first-task admission without recovery authority]
      risk_tags: [security-boundary]
      triggers: []
      setup: [guard fixture with no binding/lease and KNOWLEDGE_CORE_RECOVERY_PUBLIC_KEY unset; a second fixture with the variable set to a test Ed25519 SPKI]
      inputs: bind(workflow), then a support-role task, in each fixture
      steps: [bind keyless, read the binding JSON, admit req_analyzer; bind keyed, attempt a task without enrollment]
      expected_result: >-
        Keyless: status bound, the binding has no recovery_public_key_sha256, and the support task is admitted (undefined verdict) with no recovery_authority.
        Keyed: the binding pins the key SHA-256, and the task is blocked with reason 'operator-provisioned recovery authority must be enrolled before first task'.
      evidence_required: [node test output]
    - id: VP-002
      objective: Exact-owner restriction and disposition of an unenrolled instance (R2)
      level: integration
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [foreign-session bind refusal, unenrolled lost-owner disposition]
      risk_tags: [security-boundary]
      triggers: []
      setup: [bound keyless workflow, not enrolled, with nonempty history; a second session file]
      inputs: bind from the second session; operator CLI `status` and `recover` with that session's digest
      steps: [attempt bind, run status, run recover with a scripted console that supplies otherwise-correct confirmations]
      expected_result: >-
        Bind throws a message containing 'never silently transfer ownership' and 'requesting_session_sha256=<second digest>'.
        status reports classification not_enrolled_quarantine with a resume-or-quarantine hint. recover exits 1 and writes no core-operator-* file.
        State bytes and binding bytes are unchanged. No path releases on timeout or PID absence.
      evidence_required: [node and unittest output, before/after SHA-256 of state and binding]
    - id: VP-003
      objective: Only fresh keyless instances can enroll local mode (R3/DEC-002)
      level: integration
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [enroll-recovery-authority local mode, retroactive enrollment refusal]
      risk_tags: [security-boundary, public-contract]
      triggers: []
      setup: [fresh bound keyless workflow (empty history and outputs) with an immutable trust-choice evidence record whose answer.recovery_mode is local_operator_cooperative and whose accepted_assurance_limit is nonblank; variants with nonempty history, an existing intent, a nonempty agent_outputs, an already-enrolled authority, a key-pinned binding, a missing trust_choice, a trust_choice whose recovery_mode differs, and a trust_choice pointer with a mismatched SHA-256]
      inputs: activation-publish --publish-operation enroll-recovery-authority with {"mode":"local_operator_cooperative","trust_choice":<pointer>}; also {"mode":"local_operator_cooperative"} without trust_choice, {"mode":"local_operator_cooperative","trust_choice":<pointer>,"public_key":"..."} and {"public_key":...} on the keyless binding
      steps: [publish in each variant and compare state bytes]
      expected_result: >-
        Fresh keyless with a valid trust choice: success. recovery_authority points to a record with contract knowledge-core-recovery-authority/local-operator-v1, initial_owner = binding session,
        binding_sha256 = retained core-owner-binding-<sha>.bin, mode local_operator_cooperative, and the pinned trust_choice pointer. Every other variant (any key pin, a missing or mismatched trust choice, the mixed request, history present) is refused
        with state bytes unchanged. Signed enrollment on a keyed fresh binding behaves exactly as before.
      evidence_required: [unittest output, state SHA-256 before/after]
    - id: VP-004
      objective: An ordinary agent session or API cannot commit local recovery (R3/DEC-004)
      level: functional
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [operator console commit route, agent API refusal, cooperative guard refusal]
      risk_tags: [security-boundary]
      triggers: []
      setup: [local-enrolled idle workflow with a valid new-owner digest]
      inputs:
        - CLI subprocess `recover` with stdin piped and no console device (POSIX start_new_session; Windows CREATE_NO_WINDOW/DETACHED_PROCESS)
        - in-process run with a scripted console giving a wrong digest prefix, then a missing STOPPED
        - knowledge_runtime activation-publish recover-owner with a pointer to a hand-written declaration or commit record, with and without extra "confirm":true / "approval":"exec" request fields
        - guard tool_call {toolName:'bash', input:{command:'python .agents/scripts/knowledge_operator_recovery.py recover ...'}} and the same command with 'commit'
      steps: [run each input; list evidence files; hash state]
      expected_result: >-
        No console: exit 2 with a console-unavailable message. Wrong confirmations: exit 1. Runtime API: refused (local mode needs the operator console command), and requests with extra fields are rejected by request validation.
        In every case no core-operator-* record is written and the state, binding and lease bytes are unchanged. The guard blocks both bash invocations (block true).
        A bash call that only runs `python -m py_compile` on the module is not blocked.
      evidence_required: [exit codes and messages, directory listing, SHA-256 before/after, node output]
    - id: VP-005
      objective: Idle local transfer, audit records and old-owner revocation (R3/REQ-005, REQ-006)
      level: integration
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [idle owner transfer, operator audit records, retired-owner revocation, owner epoch]
      risk_tags: [security-boundary, transaction/concurrency]
      triggers: []
      setup: [local-enrolled workflow with no boundary, claim, lease or markers; a new session file]
      inputs: scripted console with the correct token, STOPPED, NO-RESTART, a reason and declared_by; then a second run in which the state is changed by an ordinary publish after the commit confirmation but before the CAS
      steps: [recover; inspect state and records; run guard admission/write/bind for the old and new sessions; arm the next boundary]
      expected_result: >-
        Exit 0. One state CAS appends exactly one owner_transfers pointer to a knowledge-core-operator-commit/v1 record. That record pins a knowledge-core-operator-retirement/v1 declaration containing the
        exact observation, assurance local_operator_cooperative, independently_attested false, all_execution_stopped and restart_prevented true, reason, operator
        {declared_by, os_user, host, pid, timestamps} and the confirmation transcript. Workflow history is unchanged and core-owner-state-<sha>.bin is retained. The old session is
        refused task admission ('not the bound core owner'), mutating tools and bind. The new session's bind returns already_bound and its task is admitted. The next boundary has
        owner_epoch 1. Second run (a pre-CAS failure): exit 1. The output lists the already-written commit (and declaration) record paths as orphans. State bytes equal the externally changed state (recovery added nothing).
        owner_transfers does not reference the orphans, and the guard and Python readers still return the pre-run effective owner.
      evidence_required: [unittest and node output, record JSON, state diff]
    - id: VP-006
      objective: Claimed-work recovery, and refusal classes (R3/REQ-006, R6)
      level: integration
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [interrupted resolution via operator cessation, indexed-return refusal, retained marker/lock refusal]
      risk_tags: [transaction/concurrency, security-boundary]
      triggers: []
      setup: [run_stages-style staged workflow, local-enrolled, with an armed and claimed boundary whose native status is started (and, separately, unknown) and an unchanged baseline; variants with an indexed agent_outputs return, a native veto, a retained bootstrap lock, a plan_control_window, a partial_recovery, and a foreign marker]
      inputs: operator recover with a scripted console
      steps: [recover; inspect boundary_history, lease, markers and slot accounting; repeat per variant]
      expected_result: >-
        started/unknown: exit 0. A resolution with outcome interrupted, operator_cessation = the commit pointer, no external_cessation, no return/acceptance, and claim cleared. Only the recorded parent and writer markers and the lease are removed.
        The slot attempt is consumed and the transition is not authorized. Variants: exit 1 with typed blockers indexed_return_requires_ordinary_reconciliation, use core-no-start,
        bootstrap lock, planner window, partial recovery, and foreign marker respectively. State unchanged.
      evidence_required: [unittest output, resolution JSON, listing of remaining markers]
    - id: VP-007
      objective: Partial-workspace capture, restoration and crash-replayable cleanup (R3/R6)
      level: integration
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [delta capture before restoration, exact baseline restoration, post-CAS cleanup replay]
      risk_tags: [transaction/concurrency]
      triggers: []
      setup: [claimed mutation boundary with an unknown native status and a modified tracked file]
      inputs: recover; commit before restoration; restore the baseline; commit; simulate a crash between CAS and cleanup, then recover-owner-cleanup
      steps: [run in order]
      expected_result: >-
        recover exits 3: the declaration records the observed delta snapshot, no state change. Commit before restoration exits 1. Commit after exact restoration exits 0, and the declaration still retains the delta.
        After a simulated crash that happens after the commit CAS succeeded and before cleanup, the state already shows the committed transfer, and nothing reports it as unchanged or rolls it back. activation-publish recover-owner-cleanup, run after re-reading the state with the latest transfer pointer, removes only the recorded controls. Repeating it is a state-byte no-op.
      evidence_required: [unittest output, snapshots]
    - id: VP-008
      objective: Signed, local, B3 and planner-window isolation (REQ-007)
      level: contract
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [signed-only authority consumers, mixed lineage refusal]
      risk_tags: [security-boundary]
      triggers: []
      setup: [local-enrolled state with a committed claimed transfer; a key-pinned binding paired with a local authority; a signed lineage containing a local commit record; a local lineage containing a signed envelope]
      inputs: knowledge_infrastructure_evidence.verify called directly with a minimal B3-profiled project_knowledge, a mutation boundary, and an interrupted not_delivered resolution whose native chain failed, carrying operator_cessation; the planner-window verify_cessation with a local authority; the guard binding() and Python current_binding() for the mixed fixtures
      steps: [invoke each consumer]
      expected_result: >-
        Every consumer refuses (CheckError / thrown guard error). None is admitted. B3 verify refuses with exactly 'Infrastructure exemption requires failed native execution without task result or mutation', before any retained-evidence lookup. The existing signed-transfer tests stay unchanged and passing (see VP-014).
      evidence_required: [unittest and node output]
    - id: VP-009
      objective: Old readers fail closed on local-enrolled state (REQ-008)
      level: contract
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [pre-change guard and Python readers versus local-mode state]
      risk_tags: [public-contract, security-boundary]
      triggers: []
      setup: [state produced by the new code through a committed idle local transfer; baseline .agents/scripts from commit 0a99a90 extracted to a temporary folder]
      inputs: baseline guard createCoreTaskGuard().before() for the retired owner and for the new owner; baseline knowledge_lifecycle.current_binding in a subprocess with the baseline sys.path
      steps: [evaluate both readers]
      expected_result: >-
        The baseline guard blocks both the retired owner and the new owner. The baseline Python reader raises CheckError. No baseline reader returns the original session as the effective owner.
      evidence_required: [node and python subprocess output]
    - id: VP-010
      objective: Historical audit of local lineage (REQ-006, REQ-008, REQ-011)
      level: integration
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [terminal historical audit, provenance owner epoch]
      risk_tags: [public-contract]
      triggers: []
      setup: [workflow with a committed local transfer driven to a terminal state; tampered copies of the declaration bytes, the commit bytes and a boundary owner_epoch]
      inputs: core-history / terminal audit (knowledge_recovery) and the provenance check
      steps: [audit the original, then each tamper]
      expected_result: The original passes. Each tamper is refused. Retained bytes are never rewritten or rehashed.
      evidence_required: [unittest output]
    - id: VP-011
      objective: PRE grammar field and document-line diagnostics (R4)
      level: unit
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [PRE report restricted grammar diagnostics]
      risk_tags: [public-contract]
      triggers: []
      setup: [synthetic Markdown reports with leading prose and a context_preflight fence before the PRE fence, a BOM, and CRLF variants]
      inputs: >-
        One valid report, plus one report per rejected construct: a flow-map observation row, a nested execution_summary mapping, a block scalar, plain null outside manifest_ref, a duplicate key, two PRE blocks, an unclosed fence
      steps: [call the PRE projection used by tester close on each document's bytes]
      expected_result: >-
        The valid report parses. Each invalid report raises a message 'PRE report <field_path> at line <N>: <reason>', where field_path follows CHG-009 (for example pre_test_report.observations[0].execution_summary)
        and N is the 1-based line of the first offending line in the original document. N is identical for the LF, CRLF and BOM variants. Document-level errors (two blocks, unclosed fence) name pre_test_report and the line of the offending fence.
      evidence_required: [unittest output]
    - id: VP-012
      objective: Incident regression with the original pre-n4 bytes at the preseal parse step (R5)
      level: unit
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [PRE report preseal validation used by tester close]
      risk_tags: [public-contract]
      triggers: []
      setup: [shares the single extended negative-close method with VP-016 (see PRE-O-014); no separate lifecycle or parser-only incident test]
      inputs: the exact fixture bytes in the canonical PRE slot. tester_stage close parses them before any seal or state write (tester_stage.py:808 -> knowledge_stage_evidence.validate_tester_delivery:650), and the diagnostic is observed in close errors[0].
      steps: [hash the fixture; close; read errors[0] (same execution as VP-016)]
      expected_result: >-
        The fixture hash is satisfied (line-ending equivalence only). The projection raises the VP-011-format diagnostic naming the field path and the 1-based original-document line of the first offending line,
        computed from the fixture by the documented grammar.
      evidence_required: [unittest output, fixture SHA-256]
    - id: VP-013
      objective: Early staging with ordered retry reservation (R7)
      level: integration
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [staging schedule versus same-slot retry admission]
      risk_tags: [transaction/concurrency]
      triggers: []
      setup: [unprofiled (B3 off) staged workflow with the schedule {"writer_dispatch_id":"W","before_writer_dispatch_ids":["E","E-retry"]}; E resolved unsuccessfully]
      inputs: core-prepare for E-retry; separately for an unreserved retry ID; for a W retry after W fails; for E after W has a record
      steps: [prepare each]
      expected_result: >-
        E-retry is admitted as attempt 2 with pending knowledge allowed only for named earlier IDs. The unreserved retry and the W retry are refused with 'Scheduled retry requires reserved earlier ID or explicit reapproval'.
        E after W is refused ('Earlier dispatch after writer deadline'). No retry_reservation field appears when B3 is off.
      evidence_required: [unittest output]
    - id: VP-014
      objective: POST regression of the reused fixes, signed recovery, B3 retry and release flags (R0, R7, R8)
      level: regression
      mandatory: true
      selection_policy: impact_based
      freshness_policy: reuse_if_valid
      impact_targets: [signed owner transfer, B3 infrastructure retry category, staging pending readiness, preseal/decision validation]
      impact_paths: [.agents/scripts/knowledge_owner_recovery.py, .agents/scripts/knowledge-core-task-guard.mjs, .agents/scripts/knowledge_core.py, .agents/scripts/knowledge_infrastructure_evidence.py, .agents/scripts/knowledge_stage_evidence.py, .agents/scripts/check_knowledge_targets.py, .agents/scripts/knowledge_provenance.py, .agents/scripts/knowledge_recovery.py]
      risk_tags: [security-boundary]
      triggers: []
      setup: []
      inputs: existing checks listed under existing_checks
      steps: [run the selected existing commands]
      expected_result: All existing assertions pass unchanged. The four _PROFILE_WRITER_ENABLED flags remain False (S-02).
      evidence_required: [command outputs]
    - id: VP-015
      objective: The live r3 instance stays valid under the new readers (REQ-008 invariant 3)
      level: contract
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [unprofiled keyless in-flight compatibility]
      risk_tags: [global-runtime]
      triggers: []
      setup: [current worktree after implementation]
      inputs: python .agents/scripts/validate_runtime_state.py --root . --state .agents/orchestration/runtime/wf-harness-remediation-20261129-r3.json (use the same flags the parent used at setup)
      steps: [run read-only]
      expected_result: Exit 0. No new field is required for an unenrolled keyless instance.
      evidence_required: [validator output]
    - id: VP-016
      objective: Incident close refusal with no runtime publication (R5 core, consumer-visible tester_stage close)
      level: integration
      mandatory: true
      selection_policy: always
      freshness_policy: fresh_required
      impact_targets: [tester close preseal refusal, no runtime publication]
      impact_paths: []
      risk_tags: [transaction/concurrency]
      triggers: []
      setup: [the existing negative close in test_candidate_approval_to_atomic_completion_with_actual_tester_open_close (test_knowledge_candidate_integration.py:1683-1699), extended to place the fixture bytes in the canonical PRE slot. No narrower real-state surface reaches the candidate close branch.]
      inputs: tester_stage close
      steps: [snapshot state bytes, history, metadata.raw_context.agent_outputs, artifacts and the evidence directory listing; close; compare; restore the fixture report as the existing test does]
      expected_result: >-
        Close exits 1 with runtime_updated false, and errors[0] equals the VP-012 diagnostic. State bytes, history, agent_outputs and artifacts are unchanged. No new delivery revision, retained artifact snapshot or seal file appears.
      evidence_required: [close JSON, before/after hashes and listing]
  existing_checks:
    - node --test --test-name-pattern="fresh explicit bind|externally signed owner transfer" .agents/tests/test_knowledge_core_task_guard.mjs   # :148-165, :274-308
    - PYTHONPATH=.agents/tests python -m unittest test_knowledge_candidate_integration.CandidateIntegrationTests.test_candidate_approval_to_atomic_completion_with_actual_tester_open_close   # negative close :1683-1699
    - PYTHONPATH=.agents/tests python -m unittest test_knowledge_candidate_integration.CandidateIntegrationTests.test_external_owner_retirement_partial_mutation_and_crash_cleanup test_knowledge_candidate_integration.CandidateIntegrationTests.test_external_unknown_execution_and_idle_owner_transfer
    - PYTHONPATH=.agents/tests python -m unittest test_check_knowledge_targets.KnowledgeV2EnforcementTests.test_pending_is_explicit_and_never_review_ready test_check_knowledge_targets.KnowledgeV2EnforcementTests.test_staging_rejects_writer_and_unknown_dispatch
    - PYTHONPATH=.agents/tests python -m unittest test_knowledge_activation.RetryPolicyTests.test_verified_infrastructure_has_independent_bounded_category test_knowledge_activation.RetryPolicyTests.test_forged_reservation_and_repeated_identity_fail
  execution_order: [VP-001, VP-002, VP-003, VP-004, VP-005, VP-008, VP-009, VP-011, VP-012, VP-006, VP-007, VP-010, VP-013, VP-015, VP-016, VP-014]
  verification_mapping:
    - pre_obligation_id: PRE-O-001
      requirement_or_case_ids: [REQ-002, VP-001]
      observable_surface: guard bind() and before() (test_knowledge_core_task_guard.mjs)
      expected_result: VP-001 expected_result
      existing_check: test_knowledge_core_task_guard.mjs 'fresh explicit bind calls bootstrap and admits only current support role' (:148-165)
      coverage_gap: No assertion that the key pin is absent, and no keyed-without-enrollment refusal case
      artifact_action: extend
      source_ref: spec REQ-002
    - pre_obligation_id: PRE-O-002
      requirement_or_case_ids: [REQ-003, VP-002]
      observable_surface: guard bind() refusal from a foreign main session
      expected_result: VP-002 expected_result (bind refusal phrase plus requesting_session_sha256, unchanged binding)
      existing_check: test_knowledge_core_task_guard.mjs 'different actual main session cannot consume another workflow lease' (:141)
      coverage_gap: No foreign-bind digest diagnostic
      artifact_action: extend
      source_ref: spec REQ-003
    - pre_obligation_id: PRE-O-003
      requirement_or_case_ids: [REQ-004, VP-003]
      observable_surface: knowledge_runtime activation-publish enroll-recovery-authority
      expected_result: VP-003 expected_result
      existing_check: null
      coverage_gap: Local mode and trust-choice enrollment do not exist; retroactive and keyed refusals for local mode are unasserted
      artifact_action: create
      source_ref: spec REQ-004, DEC-002
    - pre_obligation_id: PRE-O-004
      requirement_or_case_ids: [REQ-005, VP-004]
      observable_surface: knowledge_runtime activation-publish recover-owner and request validation on a local-enrolled workflow (enrolled through the real enrollment API)
      expected_result: VP-004 expected_result (runtime API and request-validation portion)
      existing_check: null
      coverage_gap: No refusal of the agent API for local authority
      artifact_action: create
      source_ref: spec REQ-005, DEC-004
    - pre_obligation_id: PRE-O-005
      requirement_or_case_ids: [REQ-005, VP-004]
      observable_surface: guard guardWrite tool_call verdict
      expected_result: VP-004 expected_result (guard portion)
      existing_check: test_knowledge_core_task_guard.mjs 'bound ordinary direct writes are refused…' (:198)
      coverage_gap: No refusal of the operator command and no core-operator-* protection
      artifact_action: extend
      source_ref: spec DEC-004
    - pre_obligation_id: PRE-O-006
      requirement_or_case_ids: [REQ-005, REQ-006, VP-005]
      observable_surface: operator CLI recover (idle); state and evidence records
      expected_result: VP-005 expected_result (records, CAS, epoch)
      existing_check: null
      coverage_gap: New
      artifact_action: create
      source_ref: spec REQ-006 outcome table
    - pre_obligation_id: PRE-O-007
      requirement_or_case_ids: [REQ-006, VP-005]
      observable_surface: guard before()/guardWrite()/bind() under a local lineage
      expected_result: VP-005 expected_result (revocation and admission)
      existing_check: test_knowledge_core_task_guard.mjs 'externally signed owner transfer revokes original task admission' (:274-308)
      coverage_gap: The signed variant only; no local lineage
      artifact_action: extend
      source_ref: spec DEC-003
    - pre_obligation_id: PRE-O-008
      requirement_or_case_ids: [REQ-006, REQ-011, VP-006]
      observable_surface: operator CLI recover on a staged claimed workflow
      expected_result: VP-006 expected_result
      existing_check: test_knowledge_candidate_integration.py run_stages(owner_recovery=...) (:438-442)
      coverage_gap: Signed modes only; no local claimed resolution or typed refusals
      artifact_action: extend
      source_ref: spec REQ-006 outcome table
    - pre_obligation_id: PRE-O-009
      requirement_or_case_ids: [REQ-006, REQ-011, VP-007]
      observable_surface: operator CLI recover/commit; activation-publish recover-owner-cleanup
      expected_result: VP-007 expected_result
      existing_check: test_external_owner_retirement_partial_mutation_and_crash_cleanup (:438)
      coverage_gap: Signed only
      artifact_action: extend
      source_ref: spec REQ-006
    - pre_obligation_id: PRE-O-010
      requirement_or_case_ids: [REQ-007, VP-008]
      observable_surface: B3 verify, planner-window verify_cessation, guard and Python binding readers
      expected_result: VP-008 expected_result
      existing_check: null
      coverage_gap: No local-mode isolation cases
      artifact_action: create
      source_ref: spec DEC-006
    - pre_obligation_id: PRE-O-011
      requirement_or_case_ids: [REQ-008, VP-009]
      observable_surface: baseline-commit guard and Python readers
      expected_result: VP-009 expected_result
      existing_check: null
      coverage_gap: New compatibility obligation
      artifact_action: create
      source_ref: spec DEC-003, REQ-008
    - pre_obligation_id: PRE-O-012
      requirement_or_case_ids: [REQ-006, REQ-008, VP-010]
      observable_surface: historical audit and provenance
      expected_result: VP-010 expected_result
      existing_check: null
      coverage_gap: No local-lineage historical verification
      artifact_action: create
      source_ref: spec REQ-011
    - pre_obligation_id: PRE-O-013
      requirement_or_case_ids: [REQ-009, VP-011]
      observable_surface: PRE projection consumed by tester close
      expected_result: VP-011 expected_result
      existing_check: null
      coverage_gap: Only generic messages exist; no line or field assertions
      artifact_action: create
      source_ref: spec REQ-009
    - pre_obligation_id: PRE-O-014
      requirement_or_case_ids: [REQ-010, VP-012, VP-016]
      observable_surface: tester_stage close at the existing candidate close seam (test_knowledge_candidate_integration.py:1683-1699), using the exact incident fixture bytes in the canonical PRE slot
      expected_result: VP-012 and VP-016 expected_result (fixture hash; errors[0] diagnostic; exit 1, runtime_updated false; state bytes, history, agent_outputs and artifacts unchanged; no new delivery revision, artifact snapshot or seal)
      existing_check: test_knowledge_candidate_integration.CandidateIntegrationTests.test_candidate_approval_to_atomic_completion_with_actual_tester_open_close (negative close :1683-1699)
      coverage_gap: The test uses a structurally valid blocker report, not the incident bytes, and asserts only state SHA; it has no diagnostic, history, index or seal assertions
      artifact_action: extend
      source_ref: spec REQ-010
    - pre_obligation_id: PRE-O-015
      requirement_or_case_ids: [REQ-012, VP-013]
      observable_surface: core-prepare with a staging schedule
      expected_result: VP-013 expected_result
      existing_check: test_check_knowledge_targets.py staging tests (:1257-1267, :1421-1428); test_knowledge_candidate_integration.py schedule (:505)
      coverage_gap: Same-slot retry reservation combined with schedule order is unasserted
      artifact_action: extend
      source_ref: spec REQ-012
    - pre_obligation_id: PRE-O-016
      requirement_or_case_ids: [REQ-003, REQ-011, VP-002]
      observable_surface: operator CLI status/recover on an unenrolled instance
      expected_result: VP-002 expected_result (not_enrolled_quarantine, recover exit 1, no record, unchanged state/binding)
      existing_check: null
      coverage_gap: No disposition surface exists
      artifact_action: create
      source_ref: spec REQ-003, DEC-007
    - pre_obligation_id: PRE-O-017
      requirement_or_case_ids: [REQ-005, VP-004]
      observable_surface: operator CLI subprocess without a console device; main(argv, console) with wrong or missing confirmations
      expected_result: VP-004 expected_result (console portion: exit 2 / exit 1, no record, unchanged state)
      existing_check: null
      coverage_gap: New operator-only route
      artifact_action: create
      source_ref: spec REQ-005, DEC-004, DEC-005
  non_goals:
    - Installed-host certification, host fencing and independent attestation of local mode
    - Re-auditing R0 fixes beyond VP-014 regression
    - Activating B1-B4, migrating legacy instances, or reading other workflows' runtime
  zero_obligation_rationale: null
  pre_test_partition_proposal:
    strategy: dependency_aware
    max_partitions: 1
    partitions:
      - id: PRE-P01
        obligation_ids: [PRE-O-001, PRE-O-002, PRE-O-003, PRE-O-004, PRE-O-005, PRE-O-006, PRE-O-007, PRE-O-008, PRE-O-009, PRE-O-010, PRE-O-011, PRE-O-012, PRE-O-013, PRE-O-014, PRE-O-015, PRE-O-016, PRE-O-017]
        rationale: One core PRE dispatch per state entry (logical slot). The obligations share the minimal bound-workflow fixture and two local run_stages variants.
        effort_hint: high
        assumptions: [run_stages can host local-mode variants analogous to owner_recovery modes]
        evidence_refs: [test_knowledge_candidate_integration.py:438-457]
    cross_partition:
      known_shared_resources: [test_knowledge_candidate_integration.py, test_knowledge_core_task_guard.mjs]
      known_conflicts: []
      unresolved_dependencies: []
    fallback: sequential
```

## PRE readiness per obligation (no runtime/import error is ever expected_red)

Test modules must stay collection-safe. `test_knowledge_operator_recovery.py` imports only modules that already exist at module level, and resolves `knowledge_operator_recovery` lazily inside each test (in-process import, or the CLI path for subprocess runs). Every other test in the file then still runs and collects.

`expected_red planned_missing_contract` is readiness only, not executed assertion evidence. It is valid only when the diagnostic names the exact approved surface: module `knowledge_operator_recovery`, its entry point `main(argv, *, console)`, or its CLI path. Any other import, runner, harness or fixture error is a blocker, not red.

| PRE-O | PRE readiness | What is red / missing |
|---|---|---|
| PRE-O-001 | `passed` | Keyless bind and keyed refusal already behave as approved; recorded honestly. |
| PRE-O-002 | `expected_red behavioral_mismatch` | The bind refusal lacks `requesting_session_sha256`. |
| PRE-O-003 | `expected_red behavioral_mismatch` | Enrollment with mode and trust_choice is refused by request validation, where success is asserted. Refusal variants may already pass. |
| PRE-O-004 | `expected_red behavioral_mismatch` | Setup asserts that real local enrollment succeeds, and it fails at that assertion. No local refusal path exists yet. |
| PRE-O-005 | `expected_red behavioral_mismatch` | The guard does not block the operator-command bash call or a `core-operator-*` write. |
| PRE-O-006, PRE-O-008, PRE-O-009, PRE-O-011, PRE-O-012, PRE-O-016, PRE-O-017 | `expected_red planned_missing_contract` | The approved surface `knowledge_operator_recovery` / `main(argv, *, console)` / `.agents/scripts/knowledge_operator_recovery.py` does not exist. Each diagnostic must name it. |
| PRE-O-007 | `expected_red behavioral_mismatch` | Using hand-built records per the approved local contracts, the current guard rejects the unknown authority contract, so the new owner is not admitted. |
| PRE-O-010 | `expected_red behavioral_mismatch` | B3 verify accepts a resolution that carries `operator_cessation`. The mixed-lineage and planner-window sub-assertions may already pass. |
| PRE-O-013 | `expected_red behavioral_mismatch` | The projection message lacks the field path and the original document line. |
| PRE-O-014 | `expected_red behavioral_mismatch` | The close `errors[0]` lacks the field/line diagnostic. The fixture-hash and no-publication assertions may already pass, because preseal validation (R0) already refuses before writing. |
| PRE-O-015 | `passed` | The schedule/retry logic exists. This pins REQ-012. |

VP-014 and VP-015 are POST/final only.

## Fixture and command scope

Every check is a scoped method or group on the changed code and its callers. Minimal real-state fixtures are the primary evidence for enrollment, idle transfer, the operator CLI, isolation, compatibility and diagnostics. A lifecycle driver (`run_stages`) is used only where no narrower real-state surface reaches the required state, and then only as one exact method.

**Seconds-scale minimal fixtures (no lifecycle driver)**
- Guard `fixture(t)` in `test_knowledge_core_task_guard.mjs`: PRE-O-001, PRE-O-002, PRE-O-005, PRE-O-007.
- A minimal bound workflow (Workspace + checked bootstrap + keyless binding, stopped before the first transition), built per test in `setUp` of `test_knowledge_operator_recovery.py`: PRE-O-003, PRE-O-004, PRE-O-006, PRE-O-011, PRE-O-016, PRE-O-017. The same file holds the PRE-O-010 direct B3 verify call and the mixed-lineage/planner-window checks, which use hand-built records per the approved contracts.
- Synthetic documents in `test_pre_report_diagnostics.py`: PRE-O-013.

**Lifecycle-driver methods**
- These are justified because only staged boundaries reach the required state. No duration is committed; actual `runner_seconds` are recorded.
- **One new method,** `test_local_operator_claimed_recovery_refusals_partial_cleanup_and_audit`, covers PRE-O-008, PRE-O-009 and PRE-O-012. It makes one `run_stages` local-mode invocation:
  1. Reach a claimed mutation boundary.
  2. Inject each refusal precondition and remove it again, asserting refusal with unchanged state each time.
  3. Recover with a delta (exit 3), commit before restoration (refused), restore, then commit.
  4. Simulate a crash before cleanup and replay `recover-owner-cleanup`.
  5. Continue to terminal and run the audit and tamper checks.
- **PRE-O-015:** the existing `:505` schedule run, extended with the retry assertions. Its readiness in PRE is `passed`.
- **PRE-O-014 (VP-012 + VP-016, always):** one execution of the existing negative-close method, extended to use the exact incident fixture bytes. It asserts the fixture hash, the VP-012 diagnostic and the VP-016 no-publication outcome. No separate parser-only incident test runs; nothing narrower reaches close.

**Commands** (proposed names; tester may rename and must record the actual IDs)
- `node --test --test-name-pattern="fresh explicit bind|foreign bind refusal reports requesting session digest|operator recovery command and records are agent-refused|local operator owner transfer revokes original task admission" .agents/tests/test_knowledge_core_task_guard.mjs`
- `PYTHONPATH=.agents/tests python -m unittest test_knowledge_operator_recovery.LocalEnrollmentTests test_knowledge_operator_recovery.OperatorConsoleTests test_knowledge_operator_recovery.IdleTransferTests test_knowledge_operator_recovery.IsolationTests test_knowledge_operator_recovery.OldReaderCompatibilityTests`
- `PYTHONPATH=.agents/tests python -m unittest test_pre_report_diagnostics.PreReportDiagnosticsTests`
- `PYTHONPATH=.agents/tests python -m unittest test_knowledge_candidate_integration.CandidateIntegrationTests.test_local_operator_claimed_recovery_refusals_partial_cleanup_and_audit`
- PRE-O-014 (VP-012 + VP-016): `PYTHONPATH=.agents/tests python -m unittest test_knowledge_candidate_integration.CandidateIntegrationTests.test_candidate_approval_to_atomic_completion_with_actual_tester_open_close`.
- PRE-O-015: the exact existing `:505` schedule method ID, which the tester resolves.
- No file-level, discover or full-suite fallback.

## Static and contract checks (later owners; planner did not run them)

- **S-01 (implementer).**
  - `python -m py_compile` on every modified or new `.py` in the planned paths.
  - `node --check .agents/scripts/knowledge-core-task-guard.mjs`.
  - Read-only VP-015 validator.
- **S-02 (tester/reviewer).** `grep -n "_PROFILE_WRITER_ENABLED = False" .agents/scripts/workflow_definition.py` must show 4 lines.
- **S-03 (reviewer).** RUNTIME_CONTRACT F03 and recovery prose is consistent:
  - No remaining statement makes the signed protocol the only transfer route.
  - Keyless startup is the default.
  - Local enrollment requires an explicit trust choice and is never automatic.
  - Local mode carries the verbatim assurance limit.
  - No doc or output claims attestation, fencing or a sandbox for local mode.
  - Orphan records are described as non-authoritative.
- **S-04 (reviewer).** Confirmation input comes only from the console abstraction. There is no argv, stdin, environment or request path. `publish()` refuses a local authority outside the operator entry.
- **S-05 (parent).**
  - Before PLAN_REVIEW: run the real core `knowledge_runtime.py --phase scope-plan` with the exact planned paths in tasks.md, then `activation-plan`. Retain the plan receipt and use it as `decision.plan_check`. A standalone prospective preview is neither an alternative nor approval.
  - After the writer returns: run the core reconcile.
- **S-06 (implementer, TASK-013; static validators only).** Canonical contracts change (CHG-010, CHG-011, CHG-012), so ORCHESTRATOR §Validation requires each of these to exit 0:
  - `python .agents/scripts/validate_workflow_contracts.py`
  - `python .agents/scripts/validate_runtime_state.py`
  - `python .agents/scripts/validate_agent_contracts.py`
  - `python .agents/scripts/validate_test_scope_selector.py`
- **S-07 (tester, final TESTING).** Focused behavioral suites required after canonical-contract and resume/persistence changes. Each must exit 0. Final only, `fresh_required`; not PRE and not implementer work.
  - `python -m unittest discover -s .agents/tests -p test_validate_subagent_dispatch.py` (ORCHESTRATOR §Validation)
  - `python -m unittest discover -s .agents/tests -p test_check_dispatch_return.py` (ORCHESTRATOR §Validation)
  - `python -m unittest discover -s .agents/tests -p "test_workflow_lifecycle_smoke.py" -v` (RUNTIME_CONTRACT §Workflow and Runtime Contract Validation)
  - Each `-p` names exactly one focused file. These are not full-suite runs.

## Design budget estimate

Design effort only. Runner duration is tracked separately as actual `runner_seconds`, with no batch-duration commitment.
- **PRE (`RecoveryPre`): `design_budget {estimate_minutes: 180, max_batches: 1}`.**
  - Fixture extraction and hash: 10 min.
  - Guard extensions (PRE-O-001, PRE-O-002, PRE-O-005, PRE-O-007): 30 min.
  - Minimal-fixture Python cases (PRE-O-003, PRE-O-004, PRE-O-006, PRE-O-010, PRE-O-011, PRE-O-016, PRE-O-017): 70 min.
  - The single claimed-family driver method (PRE-O-008, PRE-O-009, PRE-O-012): 35 min.
  - Diagnostics and incident (PRE-O-013, PRE-O-014): 25 min.
  - Schedule retry extension (PRE-O-015): 10 min.
- **Final TESTING: `design_budget {estimate_minutes: 60, max_batches: 1}`.** This covers completing assertions against the implemented surfaces, extending VP-016, and S-07. It is not re-design.
- **Stop rules.**
  - Use one consolidated batch.
  - Stop expanding once every assigned obligation has a traceable artifact and a valid readiness from the table above.
  - If the cumulative design time would exceed 225 minutes (125%), or a fixture or harness cannot be built (for example, baseline-reader extraction fails), return a gap or blocker with the partial evidence.
  - Never drop an obligation, weaken an expected result, replace a consumer assertion with a source-text or wiring check, add POST permutations, or fall back to full suites. Reruns of selected checks are not new batches.
