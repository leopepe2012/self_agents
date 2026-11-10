# Tasks — testing-phase efficiency

Requirements are in the [spec](spec.md), changes in the [implementation plan](implementation-plan.md), and cases in the [verification plan](verification-plan.md). The brief's IDs REQ-TE-001 to REQ-TE-010 map one-to-one to the IDs below.

A dependency orders work. It does not authorize a dispatch or a transition. All production and test tasks are pending approval.

| Status | ID | Owner | Depends on | Work | Requirements | Verification |
|---|---|---|---|---|---|---|
| pending | TASK-001 | orchestrator and user | four artifacts ready | `PLAN_REVIEW`. Approve the production scope, the test-only scope, and the verification scope listed below. Answer PQ-1 to PQ-5. Record the accepted checkpoint criteria. | REQ-001, REQ-002, REQ-003, REQ-004, REQ-005, REQ-006, REQ-007, REQ-008, REQ-009, REQ-010 | approval references recorded |
| pending | TASK-002 | implementer | TASK-001 | `PREPARE_CODEBASE`. Write the current-revision manifest: no entries, one gap each for PRE-S-001, PRE-S-002, PRE-S-003, a no-scaffold rationale, and executed compile evidence for the unchanged scripts. Create no stub. | REQ-001, REQ-003, REQ-004, REQ-005 | manifest accounts for all three surfaces |
| pending | TASK-003 | tester | TASK-002 manifest accepted | PRE, standard tier, single tester. Author the spec-first tests of CHG-013 for PRE-O-001 to PRE-O-007. Script obligations are readiness-only; validator obligations execute. | REQ-001, REQ-002, REQ-003, REQ-004, REQ-005, REQ-006, REQ-007 | VP-001, VP-002, VP-003, VP-004, VP-005, VP-006, VP-007, VP-008, VP-009, VP-010, VP-011, VP-012, VP-013 |
| pending | TASK-004 | implementer | TASK-003 `baseline_ready` | CHG-001, CHG-002, CHG-003. The three scripts, the profile file, and the `planner.md` sentence. Do not edit either checker or the dispatch validator. | REQ-001, REQ-003, REQ-004, REQ-005, REQ-006 | VP-001, VP-002, VP-003, VP-004, VP-005, VP-006, VP-007, VP-008, VP-009, VP-010, VP-011, VP-012 |
| pending | TASK-005 | implementer | TASK-004 | CHG-004, CHG-005, CHG-006, CHG-007, CHG-008, CHG-009, CHG-010 as one change. Contract moves, new contract text, and the validator pins that cover them land together. Run the pin re-inventory first. | REQ-001, REQ-002, REQ-003, REQ-004, REQ-005, REQ-006, REQ-007 | VP-013, VP-014, VP-015, VP-016 |
| pending | TASK-006 | implementer | TASK-005 | CHG-011 and CHG-012. CI steps and backlog entries. Return compile validation for the whole delta and the factual `impact_handoff`. | REQ-001, REQ-003, REQ-004, REQ-005, REQ-010 | VP-017, VP-018 |
| pending | TASK-007 | tester | TASK-006 with valid compile evidence | Final `TESTING`. Fresh-run every direct case, the six validation commands, and the regression cases the orchestrator selects. Report before and after line and byte counts. | REQ-001, REQ-002, REQ-003, REQ-004, REQ-005, REQ-006, REQ-007, REQ-010 | VP-001 to VP-026 by selection; VP-027 only on its trigger |
| pending | TASK-008 | code_reviewer | TASK-007 `tests_passed` | Review the actual delta. Confirm no definition file changed and no gated item was activated. Findings go to the owning role. | REQ-001, REQ-002, REQ-003, REQ-004, REQ-005, REQ-006, REQ-007, REQ-010 | cases selected from the findings |
| pending | TASK-009 | orchestrator | TASK-008 accepted | Final report. Include the line and byte table. Report REQ-008 and REQ-009 as `open`. | all | all accepted evidence |
| blocked | TASK-010 | orchestrator and user | TASK-009, and the checkpoint timing in the spec | **User-decision checkpoint.** Run `tester_stage.py summary`, present the figures named in the spec, and record the user's decision for REQ-008 and for REQ-009 separately. | REQ-008, REQ-009 | VP-006 output as the presentation source |

## Coordination status (orchestrator, 2026-11-10)

The Status column above is the planned state at approval. Actual status, with evidence in `.agents/orchestration/runtime/2026-11-10-testing-efficiency-evidence/`:

| ID | Actual status | Evidence |
|---|---|---|
| TASK-001 | done | runtime `approval`, `user_clarifications` (PLAN_REVIEW entry) |
| TASK-002 | done (run twice; refreshed for plan revision 1) | `codebase-preparation.json` |
| TASK-003 | done (three PRE cycles) | `pre-test-report.md`, `base-spec-manifest.json` |
| TASK-004, TASK-005, TASK-006 | done | `implementation-report.md` |
| TASK-007 | done (four TESTING cycles) | `test-report.json` |
| TASK-008 | done (three review cycles; CR-001 to CR-006 remediated) | `review-report.md`, `remediation-report.md` |
| TASK-009 | done | `final-report.md` in this folder |
| TASK-010 | blocked, as planned | checkpoint timing not reached; no telemetry exists yet |

## Checkpoint rule

TASK-010 blocks every execution of REQ-008 and REQ-009. This package contains no task that activates either. A go decision starts a new workflow with its own plan, approval, and, for REQ-008, a decision on the workflow definition version. Until TASK-010 is recorded, any change to `TESTING_CONTRACT.md` line 182, the four-file tester intake, or `validate_pre_verification_plan.py` is out of scope and must be rejected in review.

## Approval package for TASK-001

**Production (implementer):**

- Create: `.agents/scripts/tester_stage.py`, `.agents/scripts/build_test_execution_plan.py`, `.agents/scripts/contract_fingerprints.py`, `.agents/runner-profiles.json`, `.agents/orchestration/contracts/TESTING_APPENDIX_PRE.md`, `.agents/orchestration/contracts/TESTING_APPENDIX_SCOPED_UNITTEST.md`, `.agents/orchestration/models/test-report.micro.sample.yaml`.
- Modify: `.agents/orchestration/ORCHESTRATOR.md`; in `.agents/orchestration/contracts/`: `TESTING_CONTRACT.md`, `RUNTIME_CONTRACT.md`, `DISPATCH_CONTRACT.md`, `SUBAGENT_DISPATCH_ARTIFACT_GUIDE.md`, `TEST_SCOPE_SELECTOR.md`; in `.agents/agent_instructions/`: `tester.md`, `implementer.md`, `planner.md`, `playbooks/tester/pre_implementation.md`, `playbooks/tester/final_testing.md`; `.agents/scripts/validate_workflow_contracts.py`; `.agents/scripts/validate_agent_contracts.py`; `.github/workflows/agent-contracts.yml`; `.agents/plans/2026-10-24-testing-overhead-backlog.md`.

**Test-only (tester):**

- Create: `.agents/tests/test_tester_stage.py`, `.agents/tests/test_build_test_execution_plan.py`, `.agents/tests/test_contract_fingerprints.py`, `.agents/tests/fixtures/testing_efficiency/`.
- Modify: `.agents/tests/test_contract_validators.py`.

**Not in scope:** every file the implementation plan lists as untouched, and the user's pre-existing change to `.omp/config.yml`.

A target outside these lists is returned to the orchestrator as a scope gap.
