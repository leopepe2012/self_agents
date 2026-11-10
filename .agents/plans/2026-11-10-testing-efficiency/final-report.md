# Final report — testing-phase efficiency (`2026-11-10-testing-efficiency`)

Workflow `wf_feature_development`. Baseline Git `118a496b`. The delta is committed on `main` as one commit on top of that baseline; the user's own `.omp/config.yml` edits are left out of it.

Evidence directory (gitignored): `.agents/orchestration/runtime/2026-11-10-testing-efficiency-evidence/`, called `<evidence>` below.

## Outcome

Eight requirements are completed and two are open by design. The change set passed final testing (27 of 27 selected cases satisfied) and code review (accepted in cycle 3, no open findings).

No saving in time or tokens has been measured. The only measured result is the size of the testing contract. The telemetry that would show a saving has not recorded anything yet, because this workflow kept manual stage bookkeeping for its own tester dispatches.

## Requirements

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| REQ-001 | Per-dispatch telemetry | completed | `tester_stage.py` (`close`, `open`, `summary`); VP-005, VP-006 in `<evidence>/exec-stage-evidence-c4.json` |
| REQ-002 | Testing contract core plus appendices | completed | VP-013, VP-014, VP-015; sizes below |
| REQ-003 | No reload of an unchanged contract | completed | `ORCHESTRATOR.md` reload rule; `contract_fingerprints.py`; VP-012, VP-013 |
| REQ-004 | Tester stage open and close commands | completed | VP-001 to VP-004, VP-007; review findings CR-001, CR-003 fixed |
| REQ-005 | Stack-agnostic execution-plan draft builder | completed | VP-009 to VP-011; `.agents/runner-profiles.json` |
| REQ-006 | PRE micro tier | completed | VP-008; `TESTING_CONTRACT.md` PRE tier rule; `TESTING_APPENDIX_PRE.md` |
| REQ-007 | Selective implementer feedback guidance | completed | VP-013 (markers); `implementer.md`, `TESTING_CONTRACT.md` |
| REQ-008 | Script-generated zero-obligation PRE | open | Plan only. Gated by TASK-010. |
| REQ-009 | Reduced tester intake on retests | open | Plan only. Gated by TASK-010. |
| REQ-010 | Backlog entries | completed | VP-018; backlog Items F, G, H and the checkpoint entry |

## Reading surface (measured with `contract_fingerprints.py`)

| File | Before (lines / bytes) | After (lines / bytes) | Target |
|---|---|---|---|
| `TESTING_CONTRACT.md` | 330 / 43,962 | 263 / 38,132 | ≤ 270 / ≤ 38,500 |
| `TESTING_APPENDIX_PRE.md` | — | 31 / 5,487 | ≤ 40 lines |
| `TESTING_APPENDIX_SCOPED_UNITTEST.md` | — | 26 / 4,079 | ≤ 30 lines |
| `ORCHESTRATOR.md` | 65 / 8,870 | 69 / 11,132 | ≤ 75 lines |
| `RUNTIME_CONTRACT.md` | 237 / 21,899 | 246 / 24,323 | ≤ 250 lines |
| `DISPATCH_CONTRACT.md` | 213 / 26,459 | 215 / 27,045 | ≤ 216 lines |

The core shrank by 67 lines. `ORCHESTRATOR.md` and `RUNTIME_CONTRACT.md` grew, and entering PRE now loads the core plus the PRE appendix (294 lines against 330). The split alone is a small gain; the reload rule is the larger expected one and is unmeasured.

## Verification

Final `test_report`: `<evidence>/test-report.json`, cycle token `test-c0933955ce8a4db989e9d1371e0c3b6a`, status `passed`.

- 27 cases selected (VP-001 to VP-026 and the CR-005 check). VP-027 (full suite) excluded: no trigger active.
- Final cycle: 13 cases executed, 14 reused from earlier cycles of this workflow.
- Reuse rests on a user-decided freshness override (selective retest), which departs from the plan's `fresh_required` policy. Each reused case was validated against persisted origin evidence and unchanged input hashes.
- Every case was executed fresh at least once after the code it covers last changed in an executable way. The last change to `tester_stage.py` was a docstring; its test group was still re-run.

Review: `<evidence>/review-report.md`. Six Low findings (CR-001 to CR-006), all remediated and re-reviewed. No Critical, High, or Medium finding.

## What did not go to plan

- **PRE needed three cycles.** The plan left script interfaces underspecified, so the first PRE returned five plan gaps. After plan revision 1 the orchestrator sent the workflow back to PRE without refreshing the preparation manifest, which pins the plan hash; the tester caught it. The user chose the route through `BLOCKED` and `PREPARE_CODEBASE`.
- **TESTING needed four cycles.** Cycle 1 ran the full suite on an uncertain trigger and was blocked by environment failures unrelated to this change. Cycles 3 and 4 followed review findings.
- **The selective retest saved less than intended.** In cycle 2, 21 of 26 cases were still executed: 12 had already been re-run before the instruction reached the tester, and 8 had no persisted origin evidence because cycle 1 kept those results only inside a report that was later overwritten.
- **Boundary checks compared `git status` lines, not content hashes,** until the implementation baseline. A content change to `.omp/config.yml` during the workflow was therefore not detected when it happened. The user confirmed the edits are theirs. A second edit to the same file (the `review` role) appeared later.
- **Tester receipts were unreliable.** In cycles 3 and 4 the tester first reported a complete context preflight without having read the gate or all four planning artifacts. The orchestrator rejected both and the tester completed the reads. In cycle 1 the tester wrote sidecar timestamps that did not match the clock, which made the stage-return checker report `unknown`.
- **Cycle 3 ran with a reduced intake that was never authorized.** The tester executed that cycle's tests having read only the verification plan, the execution plan, and the remediation report. That is in effect the gated REQ-009 behavior. It read the gate and the other three planning artifacts afterwards and reported no contradiction; cycle 4 then re-ran VP-001 to VP-008.
  The user accepted the cycle 3 results with this known (2026-11-11).
- **Two evidence records carry wrong or weak references.** `pre-test-report.md` labels the PRE-O-007 observation as carried forward from the second PRE cycle, which executed nothing; the run belongs to the first (token `pre-f4502e4a…`). `test-report.json` cites a session-only `artifact://133` for the superseded full-suite run; that log is now persisted at `<evidence>/c1-logs/vp027-full-suite.log`. Neither report was edited after completion.
- **Plan revision 1 added one reason code** (`risk_tags_unverifiable`) beyond the approved text. The user accepted it afterwards.
- **The user judged the new tests too long and sprawling** (about 1,180 added test lines for 1,376 script lines). Trimming them to the approved cases (VP-001 to VP-013) and the five review detecting checks is a separate follow-up change, not part of this commit.

## Stage time in this workflow (from runtime history)

| Stage | Entries | Minutes |
|---|---|---|
| `PRE_IMPLEMENT_TESTING` | 3 | 21.1 |
| `TESTING` | 4 | 41.8 |
| `IMPLEMENTATION` and `REMEDIATION` | 3 | 43.4 |
| `PLANNING` | 2 | 35.1 |
| Whole workflow, first to last transition | — | 168.4 |

Tester stages took about 37% of the elapsed time. This is one run under manual bookkeeping and is not a before-and-after comparison.

## Residual risks

1. If the envelope move fails after the state commit, `tester_stage.py open` exits 1 with the new `cycle_token` already stored. Documented, fails closed, not tested.
2. The Windows state-replace failure is simulated in the test, not produced by a real file lock.
3. A delivered close, then a non-delivered close, then a delivered close would re-stamp `returned_at`.
4. `open` starts both stage blocks fresh; earlier `triage` and `escalations` survive only if the orchestrator records the decision in `history` or `metadata` first.
5. `implementation-plan.md` still says "A failed run writes nothing" for `open`; it is stale against the code.
6. The new tests ran on Python 3.14 locally. CI uses 3.12 and has not run them.
7. No runtime has been shown to report per-dispatch token usage to the orchestrator; usage is recorded only when passed with `--usage-json`.
8. The reload rule is operated by the agent; nothing enforces that the fingerprint command is run.
9. `tester_stage.py` has not been used on a live workflow. Its first `open` after manual bookkeeping would record a misleading `superseded_unclosed` line.

## Pre-existing issues, not handled here

- 27 `test_validate_skill` tests fail on this machine because PyYAML is not installed.
- 3 `test_pre_partition_dispatch` / `test_pre_partition_pilot` tests fail with "worker workspace must be absolute". The tester reproduced them on a clean archive of `118a496b`.
- Full log of that run: `<evidence>/c1-logs/vp027-full-suite.log` (503 tests, 30 failures, 2 skipped, exit 1).

## Deferred

- **TASK-010, user-decision checkpoint for REQ-008 and REQ-009.** Timing accepted at plan review: 3 terminal workflows with telemetry, or 30 days. Go rules are in `spec.md` and the backlog. A go decision starts a new workflow.
- Backlog Items F, G, H: `resumed_turn` for retests, lower Claude tester effort, tester advisor cost.

## References

- Planning: `spec.md`, `implementation-plan.md` (revision 1), `tasks.md`, `verification-plan.md` (revision 1) in this folder.
- Runtime state: `.agents/orchestration/runtime/2026-11-10-testing-efficiency.json`.
- Evidence: `<evidence>/implementation-report.md`, `remediation-report.md`, `test-report.json`, `review-report.md`, `pre-test-report.md`, `base-spec-manifest.json`, `codebase-preparation.json`.
