# Final report — wf-review-fix-retire-b-f-20261217 (COMPLETED)

Standalone `wf_code_review` remediation of findings RV-001..RV-006 from [review-and-vp007-report.md](../2026-12-16-retire-b-f/review-and-vp007-report.md). Approved package: [spec](spec.md), [plan](implementation-plan.md), [tasks](tasks.md), [verification](verification-plan.md). Approval: `user-approval:wf-review-fix-retire-b-f-20261217/remediation-1`. Runtime: `.agents/orchestration/runtime/wf-review-fix-retire-b-f-20261217.json`; evidence: `…-evidence/`. Nothing is staged or committed.

## Requirements

| Req / finding | Status | Evidence |
|---|---|---|
| REQ-001 / RV-001 S correction publishes under its own pair | completed | `knowledge_worktree.py` (`_pending_correction`, `_native_claim`, `_parent_record`); VP-001 `s_native_correction` 12/12 |
| REQ-002 / RV-002 signed S infrastructure interruption | completed | `test_s_signed_infrastructure_retry_replacement_and_historical_replay` 1/1 (VP-002) |
| REQ-003 / RV-003 real guard publication under contention | completed | VP-003 `s_native_publication` 2/2 + held-guard Python test 1/1 |
| REQ-004 / RV-004 exact unknown-profile refusal before claim | completed | VP-004 `retired_profile` 1/1 |
| REQ-005 / RV-005 contract wording | completed | `RUNTIME_CONTRACT.md` sha `51a4375c…e143f` = expected; reader test 1/1 (VP-005) |
| REQ-006 / RV-006 schema fixtures exclude runtime/ | completed | VP-006 six named selections pass; sentinel checks |

Final test report: `test-report.json` sha `a67896d1f12b5b8b74d070303b8fddd6ad26525b4bcaafeab5040f26c49345f9`, cycle token `post-3-ec382fd397e82fa8`, 24/24 passed, all six cases executed fresh, no reuse. Final review: `re-review-2.raw-return.md` sha `37f67b97429a0f481d26d5224761dedcb28ad820b5a33864ca12446a26428a53`. Its verdict is `review_accepted`: all six findings resolved, no new findings.

## Delivery history

1. **DIFF_REVIEW:** all six findings confirmed (`diff-review-1.raw-return.md`).
2. **Planning and approval:** the planner wrote the four artifacts. The user approved them.
3. **REMEDIATION impl-1:** RV-001 bridge and RV-005 wording. The implementer self-reported that marker cleanup had become stricter than approved. Correction impl-1-c1 restored ordinary and idle-planner cleanup.
4. **TESTING post-1:** VP-002, VP-004, VP-005 and VP-006 passed. VP-001 failed: foreign-identity correction markers were deleted. VP-003 failed: the stored rejection reason lost "Cooperating publication guard is held". The VP-003 run also hung once. The mixed failure classifications sent the workflow to `BLOCKED`, then `resume_remediation`.
5. **impl-2:** correction marker identity checks added. User decision for VP-003: Python-only. Under the guard's `python -c` path, guard-held contention now exits with a 39-character `SystemExit` message. In-process callers keep `FileExistsError`.
6. **TESTING post-2:** 18/18 passed. **RE_REVIEW 1:** RV-004, RV-005 and RV-006 resolved. Still open: RV-001 (cleanup did not check the full marker record or role eligibility), RV-002 (tamper test corrupted the envelope, not the source) and RV-003 (missing targeted negative cases).
7. **impl-3:** shared `_parent_record` constructor. Pending-correction cleanup now requires the complete record, and a tester correction can never clean up a marker. **TESTING post-3** (tester extended the tests): 24/24 passed. **RE_REVIEW 2:** accepted.

Orchestrator checks after the last change:
- `py_compile` on `knowledge_worktree.py`: pass.
- `node --check` on the guard and the guard test: pass.
- `validate_workflow_contracts.py --root .`: pass.
- `validate_runtime_state.py --state` on this workflow: pass.
- Every dispatch's post-run comparison against its baseline showed only approved paths changed.

## Residual risks and deferred items

- `knowledge_worktree.py` takes effect immediately for pinned live S workflows (none exist; S creation stays disabled). The `SystemExit` conversion depends on `sys.argv[0] == "-c"`: any other `python -c` consumer would get `SystemExit` instead of `FileExistsError` (no other consumer found).
- The stale recovery epoch is tested by repinning boundary/claim on a recovery-enrolled fixture, not by a real owner transfer (reviewer judged this sufficient for VP-001).
- Exact pre-remediation bytes of the shared files were not retained; deltas were attributed by content plus the `knowledge_worktree.before-impl-3.py.bin` / `after-impl-1` snapshots.
- Evidence notes:
  - Tester receipts listed few or no repository skills.
  - Cycle 2 briefly ran two test chains at once; its final evidence comes from a clean serial rerun.
  - In cycle 1, `tester_stage.py open` refused `wf_code_review`, so stage-clock fields were recorded manually.
- Out of scope, still open:
  - Cleanup of the retained compatibility interfaces (`publish_flex_native` rename etc.).
  - The OMP restart needed before relying on the changed guard JS from the retirement workflow.
  - Re-running VP-001 step 3 of the cancelled workflow (now feasible after RV-006).
  - Separating this delta from the r4 edits before any commit.

Paused workflow hashes at end (unchanged): `dispatch-limit-five-20261209.json` `17ddab968f0a71479ca9f2b3989ff1a4bb171ec9da93137986eb79901051ba6c`; `WF-CI-OPTIMIZE-20261203-F.json` `1cdeb37416366f206d0027ee6dd600f7b0e638eed895206686297c8d5bb69018`. The `wf-feat-retire-b-f-20261216.json` state is also unchanged (`d0e5734e…`).
