# Harness runtime blockers - final report (workflow stopped at BLOCKED)

Workflow `WF-HARNESS-BLOCKERS-20261201-R3` (wf_bug_resolving) is `BLOCKED` at TESTING by user choice. Code is implemented and accepted as a delivery; **no official `tests_passed` and no code review exist**. Predecessors `WF-HARNESS-BLOCKERS-20261201` and `-R2` are `CANCELLED`.

## Status per requirement

All REQ-001..REQ-012 are **open (implemented, not verified)**. REQ-001/002/004/007/009/011/012 behavior sits behind the pinned harness profile; `HARNESS_ENROLLMENT_ENABLED` is still `False`, so fresh default workflows are unchanged (TASK-017 not done). TASK-013 (installed acceptance) not done.

## Evidence

| Item | Result |
|---|---|
| PRE (`pre-1-1`) | `baseline_ready`: 13 expected_red, 3 passed, 5 not_executed (PRE-O-001/002/003/020/021); PRE-O-010 harness half not covered |
| Implementation (`impl-1-1`) | 30 production paths, delta equals boundary measurement; accepted, committed in core history |
| Static checks after implementation | validate_workflow_contracts / runtime_state / agent_contracts / test_scope_selector exit 0; py_compile and node --check passed |
| TESTING (`test-1-1`) | interrupted by provider 429, no report; retry needs reapproval (TESTING cannot rebind intent) |

## Known limits and decisions

- Reviewer correction excluded from DEC-013 (review boundaries have no baseline): refuses `correction_not_applicable_review_boundary`.
- `test_tester_stage.py` fails at HEAD (42F/1E, default-enrollment refusal) before this change; VP-026 needs TelemetryTests/CloseTests unchanged.
- Orchestrator applied the carried-over PRE test work before arming `pre-1-1`; recorded in R3 evidence.
- Not verified: installed OMP behavior, source/installed parity, CI, VP-009 symlink case (no symlink support on this host), restart/replay on a real session.

## Run outside the harness (from the repo root; bash form)

R3 stays `BLOCKED` and core-bound (BLOCKED is not terminal). Config edits no longer matter unless the workflow is later resumed.

- `PYTHONPATH=.agents/tests python -m unittest test_knowledge_candidate_integration test_knowledge_activation test_check_knowledge_targets test_knowledge_bootstrap test_knowledge_worktree -v`
- `python -m unittest discover -s .agents/tests -p "test_check_result_contract.py" -v` (same for `test_build_test_execution_plan.py`, `test_pre_report_diagnostics.py`, `test_capture_context_observation.py`)
- `node --test .agents/tests/test_knowledge_core_task_guard.mjs .agents/tests/test_advisor_reconciliation_stage3.mjs`
- `python -m unittest discover -s .agents/tests -p "test_tester_stage.py" -v` (expect known HEAD drift)
- VP-025: the canonical commands in `verification-plan.md` (case VP-025).
- A still-failing expected-red test needs triage (production defect vs test artifact). PRE-O-001/002/003/020/021 and the harness half of PRE-O-010 have no executable tests yet, so a green run does not cover REQ-001..REQ-012.

## Advisor sweep before close

- Fixed before acceptance (implementer): checker no longer imports `knowledge_core.pointer` (no Git dependency in `check_result_contract.py`); `retain_exact` writes a temporary file and links it (no partial-write hole); harness resolve and history replay now both require an evidenced context observation (explicit refusal, no KeyError); VP-021 test passes (run after the last edit).
- Do NOT reuse `test-1-1-partial/` from the failed TESTING attempt (evidence dir): it contains a `StageFixture` patch to green VP-026, a removed VP-040 status assertion and a removed VP-014 BOM variant. Those hide real failures; the workspace tests are the PRE state, not that partial work.
- Evidence provenance: PRE evidence logs were not overwritten by implementer feedback runs (timestamps checked). Orchestrator applied carried-over PRE test work before arming `pre-1-1`; a tester agent was revived after its native terminal only to save and restore partial work.
- Not done: TESTING, code review, installed acceptance, activation, CI.
