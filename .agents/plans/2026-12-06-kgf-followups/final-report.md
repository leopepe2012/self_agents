# Final report: wf-quick-kgf-followups-20261206

Status: **not completed**. The workflow is stuck in `TESTING`; it reached neither CANCELLED nor COMPLETED. The binding cannot be released (core requires a terminal state). Evidence directory: `.agents/orchestration/runtime/wf-quick-kgf-followups-20261206-evidence/`.

## Results

| ID | Status | Evidence |
|---|---|---|
| REQ-001 / VP-001, VP-003: `historical_stage` fails closed | completed (reviewed directly by main outside the workflow, not by an independent reviewer) | PRE red (`KeyError` line 597, `StopIteration` line 594); `s-impl-001` (`knowledge_recovery.py`, 2 `reject` checks); `s-test-001` passed; main review: both new tests fail on old code, assertion tightened to `boundary_history` |
| REQ-002 / VP-002: amended PRE retry resolves | passed, with limit | `s-test-001`: real publication, prepare, arm, claim and commit, plus the real amended-schedule pending decision; `knowledge_core.reconcile` receipt still comes from the fixture (user-accepted limit) |
| REQ-003 / VP-009, VP-012, VP-013: canonical fresh evidence | passed | `s-test-001` case_results |
| REQ-004 / VP-004: TASK-008 installed restart | passed | `037-installed-restart-provenance.json`, `067-installed-restart-resolutions.json`, `core-task-*-claim.json` |
| VP-006: recovery regression | passed | `s-test-001` |
| REQ-005 / VP-005: prior report reconciled | updated outside the workflow (user decision) | `.agents/plans/2026-12-06-knowledge-guard-fixes/final-report.md`; checked by main in the direct review |

## Deviations and harness defects found

- **PRE tester mutated after its return was resolved.** The advisor extension posted a blocker advisory into the idle `PreTesterQKF` session. The tester then edited `test_harness_admission.py` and rewrote the PRE report and manifest. Those edits landed inside the `s-test-001` window. See `handoffs/deviation-pre-tester-post-return.md`.
- **VP-005 was selected for tester execution by mistake.** The orchestrator's test-execution plan selected it, but its evidence only exists after TESTING. `s-test-001` therefore ended `testing_blocked`.
- **Post-writer TESTING retry was refused** (`retry_not_eligible`, `RUNTIME_CONTRACT.md:554`): it requires plan re-approval and an intent rebind. The user chose to cancel the workflow and review/commit outside it (`user-decision-cancel`).
- **The cancel could not be published.**
  - `tester_stage.py open` for `s-test-002` was called before core-prepare and recorded an open stage.
  - The transition to BLOCKED requires a closed stage with a matching report.
  - The `stage_clock` and `dispatch_return` blocks are owned by `tester_stage.py`, and ordinary publish refuses to change them.
  - Result: there is no lawful way to close a stage that was opened but never dispatched. The workflow is stuck, and the session binding blocks every dispatch other than the tester.
  - Lesson: run core-prepare before `tester_stage open`. The harness also needs a lawful close or abandon for an undispatched stage.
