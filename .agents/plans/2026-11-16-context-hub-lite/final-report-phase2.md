# Final report — Context Hub Lite v1.2, Phase 2 (`WF-CTXHUB-002`)

Workflow `wf_feature_development`. Outcome: **Phase 2 (REQ-010 to REQ-019) is implemented, tested on native Windows and WSL, accepted by code review after one remediation cycle, and committed (commit `0b0a29e`, plus one later commit with test coverage additions and this revision of the report). It is not pushed and no CI run has executed. No real explorer handoff has been accepted and delivered end to end yet; the behavior is verified with fixtures only.** Phase 3 (REQ-023, REQ-024, REQ-025) was not in this instance and remains open. Phase 1 is reported separately in [final-report.md](final-report.md) (commit `55ac407`).

Companions: [spec](spec.md), [implementation plan](implementation-plan.md), [tasks](tasks.md), [verification plan](verification-plan.md); each carries an additive "Revision 3 — WF-CTXHUB-002 (Phase 2)" section and leaves the Phase 1 text unchanged.

Evidence directory (git-ignored, local only): `.agents/orchestration/runtime/WF-CTXHUB-002-evidence/`, called `E/` below. Runtime state: `.agents/orchestration/runtime/WF-CTXHUB-002.json`.

## Approved decisions

The user approved the Revision 3 plan on 2026-11-16 with these choices:

- **S4-A:** the selector checks record relations itself and reuses the shipped shape helper; `validate_runtime_state.py` is unchanged.
- **S5-B:** wording-only change to `RUNTIME_CONTRACT.md` separating Phase 1 storage from Phase 2 delivery.
- **S6-A:** `RUNTIME_CONTRACT.md` defines exactly-once decoding of a transport value that is exactly one JSON string; `accept_context_handoff.py` is unchanged.

## What was delivered

- `.agents/scripts/select_optional_context.py` (new, 218 lines, standard library only, read-only). CLI: `--root`, `--runtime`, `--runtime-kind`, `--consumer-role`, repeated `--mandatory-ref`. For an eligible, explicitly opted-in OMP planner dispatch it prints conditional References rows for every usable, accepted, same-workflow, non-superseded root-explorer record that is not already mandatory, followed by the producer gaps verbatim. Exit 0 covers normal selection, including no rows; exit 2 means unusable CLI or state. It writes no file and grants no approval, access or transition authority.
- `.agents/orchestration/contracts/DISPATCH_CONTRACT.md` (+24 lines): new subsection "Context Hub Lite optional planner delivery" with eligibility, the mandatory-reference input, invocation, output layout, budget warnings and the fallback rule.
- `.agents/orchestration/contracts/RUNTIME_CONTRACT.md` (+4, −2 lines): Phase 1 versus Phase 2 wording (S5-B) and the received-text procedure for a single-string transport (S6-A).
- Tests: `.agents/tests/test_select_optional_context.py` (new, 1088 lines, 52 tests, real subprocesses) and `ContextHubPhase2ContractTests` in `.agents/tests/test_contract_validators.py` (the file now has 83 tests). Both counts include the two follow-ups.
- CI: `.github/workflows/agent-contracts.yml` registers `test_select_optional_context.py` (+2 lines).

Unchanged by design: `validate_runtime_state.py`, `accept_context_handoff.py`, `tester_stage.py`, `dispatch_assurance.py`, the result-contract registry and envelope, runtime-state schemas and version, state models, `ORCHESTRATOR.md`, `explorer.md`, agent adapters. No new contract file. The user's own change to `.omp/config.yml` and the untracked `docs/` directory were not touched.

## Requirements

| Requirement | Status | Evidence |
|---|---|---|
| REQ-010 explicit per-workflow opt-in, disabled by default | completed | VP-006 passed, cycle 2 (`E/test-report.json`); baseline-note fix CR-002 |
| REQ-011 OMP; feature, bug, or quick-update through `TARGETED_EXPLORATION`; no Jev-opted workflow | completed | VP-006 passed |
| REQ-012 planner-only delivery | completed | VP-006 passed |
| REQ-013 all accepted same-workflow non-superseded records, less mandatory duplicates | completed | VP-007 passed |
| REQ-014 budget warning never truncates | completed | VP-009 passed |
| REQ-015 only declared exclusions | completed | VP-007 and VP-008 passed |
| REQ-016 changed or deleted sources stay delivered as `stale_source` | completed | VP-008 passed, platform subcases on both runners |
| REQ-017 conditional References rows, fixed purpose, verbatim gaps, no summary | completed | VP-009 passed; layout fix CR-001 |
| REQ-018 one read-only stdlib selector script | completed | VP-007 and VP-009 passed. CI enrollment is asserted by a test added in the second follow-up; the CI step itself has not run |
| REQ-019 selection and delivery procedure in `DISPATCH_CONTRACT.md` | completed | VP-015 and VP-016 passed |
| REQ-023, REQ-024, REQ-025 (Phase 3) | open | not in this instance |

"Completed" here means the script and contract text exist and their tests pass. It does not mean the orchestrator procedure has been exercised on a live workflow; see Limits.

## Verification

- Both implementer results passed `check_result_contract.py` with exit 0, with boundaries checked by hash comparison against a baseline: `E/results/impl-001.acceptance.json` (implementation) and `E/results/impl-002.acceptance.json` (remediation). Compile evidence is an AST parse and `--help` run without bytecode, re-run by the orchestrator, exit 0.
- PRE (`E/pre-test-report.md`): readiness only for the selector cases; the Phase 2 contract assertions were red before implementation, as expected.
- Testing cycle 1 (source `IMPLEMENTATION`): all eight selected cases passed.
- Code review cycle 1 (`E/review-report.json`): three findings, no blocker.
  - CR-001 (major): gap blocks were printed between rows, which ended the Markdown table. Fixed: all rows first, one empty line when a gap exists, then the gap blocks.
  - CR-002 (minor): a baseline sample note carrying attribution fields was not excluded. Fixed: the first `; `-separated field, trimmed, must equal `context_hub_sample=baseline`.
  - CR-003 (minor, test-only): a missing selector turned into skips. Fixed: both suites now fail without it.
- Testing cycle 2 (source `REMEDIATION`, `E/test-report.json`, `cycle_token` `test-c93758816c814e86bda30c0da1d257fa`, status `passed`): VP-006, VP-007, VP-008, VP-009, VP-015, VP-016, VP-013, VP-014 passed on fresh execution.
  - Native Windows, Python 3.14.7: selector suite 49 tests OK, 8 skipped (POSIX-only); contract suite 78 OK; `test_runtime_state_schema.py` 32 OK; `test_tester_stage.py` 25 OK; `test_validate_subagent_dispatch.py` 25 OK; the four static validators passed.
  - WSL Ubuntu-22.04, Python 3.10.12, uid 65534, on a copy under `/tmp`: selector suite 49 tests OK, 3 skipped (Windows-only). The SHA-256 comparison with the working tree covered four files (the selector, the two test files and `DISPATCH_CONTRACT.md`); the other copied files, including the two scripts the selector imports, were not hash-checked.
  - Every platform subcase executed and passed on one runner: five symlink cases, the unreadable-file case, POSIX case sensitivity and Linux entity encoding on WSL; two junction cases and Windows case/separator identity on Windows.
  - A run against a copy without the selector failed both suites (`E/final2-run-11-*.log`, `E/final2-run-12-*.log`).
- Code review cycle 2 (`E/review-followup.json`): CR-001, CR-002 and CR-003 resolved; no new finding; `review_accepted`. Both reviews were static and ran no tests.
- Post-completion follow-up (entry mode DIRECT, authorized by the user on 2026-11-17; no workflow state; not reviewed at the time, covered later by the final review below). A review of the subagent transcripts showed that neither final tester cycle had opened the plan files (cycle 1 opened none of the four; cycle 2 saw `verification-plan.md` only through one 40-line `grep`), although the dispatch required it. A tester then:
  - Read all four plan files, the manifest and both implementer reports in full and traced 74 approved expectations of VP-006, VP-007, VP-008, VP-009, VP-015, VP-016, VP-013 and VP-014 to test methods and cycle-2 log results (`E/followup-traceability.json`): 64 adequately asserted, 8 asserted more weakly than the plan states, 2 with no asserting test. No production defect was found. The non-adequate rows are listed under Limits.
  - Tightened `test_vp015_dispatch_procedure_never_inserts_into_assured_implementer_or_tester_binding` so that only a sentence inside the optional-delivery subsection that forbids inserting optional selector output into assured implementer and tester dispatches satisfies it, and added a test proving it fails without that sentence. The old check accepted an unrelated negated sentence (`E/followup-run-02-negative-proof.log`).
  - Made `references_block` and `mandatory_paths` table-aware and added a test on a composed prompt whose gap block contains lines starting with `|`; the old helpers returned two gap lines as paths and placed the insertion point inside the gap block.
  - Runs on native Windows: `test_contract_validators.py` 80 tests OK (`E/followup-run-01-contract.log`); `test_select_optional_context.py` 49 OK, 8 platform skips, file unchanged (`E/followup-run-03-select.log`). WSL was not rerun because the selector and its test file did not change.
  - Boundary checked by hash comparison against `E/baseline-followup.txt`: only `.agents/tests/test_contract_validators.py` changed (CRLF kept, no deletions); no new bytecode; `E/test-report.json` untouched.
- Second post-completion follow-up (entry mode DIRECT, 2026-11-17, same conditions): a tester added tests for five of the coverage gaps found by the traceability check. Test-only; production files, the CI workflow and plan files unchanged.
  - VP-014: new tests assert that `agent-contracts.yml` runs the selector, prune and accept-helper suites as separate per-file steps, and fail when a step is removed, commented out or replaced by a glob. They also fail when a step is merged into another command or loses its name line; per FR-001 below those two cases are formatting pins, because CI would still run the suite.
  - VP-015: the checks for repeated `--mandatory-ref`, base file paths and "not dispatch authorization" are now scoped to the optional-delivery subsection, with a new check for the "not section/line selectors" clause. Each fails when its sentence is removed from the subsection, including when the sentence is re-added elsewhere. The three replaced assertions were the unscoped patterns.
  - VP-007: new tests where a shape-valid successor cites a source that escapes the root (symlink on POSIX, junction ancestor on Windows): the successor is skipped with a diagnostic and the predecessor is still emitted.
  - VP-016: for all nine refusal cases the mandatory-only dispatch is now composed afterwards and must come back unchanged.
  - VP-006: new test where the state claims OMP but the caller passes `claude` or `codex` as `--runtime-kind`: no rows.
  - For the VP-007, VP-016 and VP-006 additions the tester ran each new test against a mutated temporary copy of the selector and recorded the expected failures (`E/followup2-run-03-negative-proof-mutation.log`, `E/followup2-run-04-wsl-select.log`); the real selector was not modified.
  - Runs: native Windows `test_contract_validators.py` 83 tests OK; `test_select_optional_context.py` 52 OK, 9 skipped (six symlink tests and three POSIX-only tests). WSL Ubuntu-22.04, Python 3.10.12, uid 65534: 52 OK, 4 skipped (three junction tests and the Windows case test); all 110 copied files matched the working tree by SHA-256. Every platform test passed on one of the two runners. No production finding.
  - Boundary checked by hash comparison against `E/baseline-followup-2.txt`: only the two test files changed (line endings kept); no new bytecode.
  - This tester did not open `spec.md`, `implementation-plan.md` or `tasks.md`, although the dispatch listed `spec.md` as required; it took the expectations from `verification-plan.md` and the traceability rows.
- Final review (entry mode DIRECT, 2026-11-17, `E/final-review.json`): a `code_reviewer` reviewed the whole committed Phase 2 change set on top of `55ac407` (commit `0b0a29e` and the test follow-up commit as it stood before this report revision was amended into it), with a full review of both follow-ups' test changes and a fresh read of the selector and the two contracts. Static review; it ran no tests. Result: no blocker and no major finding; no production, path-safety, authority or scope defect; CR-001, CR-002 and CR-003 remain resolved; the three assertions replaced in the second follow-up were strengthened, not weakened. Assessment: "fit to close with listed follow-ups". Two minor findings:
  - FR-001 (test, open): some new checks pin incidental syntax. Two contract-clause patterns require exact wording and punctuation, so a harmless rewording of `DISPATCH_CONTRACT.md` would fail them. The CI check requires the exact command form with the step name on the line directly above; its "merged into another command" and "step name removed" cases treat a suite as missing although CI would still run it.
  - FR-002 (report): this report misclassified three residual limits. Corrected in the Limits section below.

## Finding F1: first real intake failed

In this workflow the orchestrator requested the Phase 1 metadata block from the root explorer. `accept_context_handoff.py` exited 1 with `missing complete metadata marker block`, because the OMP task transport returned the handoff as one JSON-encoded string. No record was published and one `fallback` line was written to `E/context-gaps.jsonl`. S6-A adds the procedure that handles this transport. The failed intake was not retried or accepted afterwards.

## Limits and residual risks

- Not pushed, no CI run. On the first `ubuntu-latest` run with Python 3.12 the selector suite should report exactly 4 skips (three junction tests and the Windows case test); any other skip means a platform subcase did not run. Nothing enforces that count: an unexpected skip still exits 0 and needs a person to read the log.
- The CI enrollment test reads the workflow as text. It shows the three steps are written in the file; it does not evaluate step or job conditions and does not show that CI executed them.
- No live end-to-end use: no real handoff has been accepted under the S6-A procedure, and the selector has only run against fixtures. VP-015 and VP-016 replay a test-local model of the orchestrator procedure; they do not prove a live orchestrator places the pasted block correctly, records a single fallback, or avoids redispatch.
- Receipt verification, root-call provenance, transport decoding, handoff storage, record publication and gap classification remain manual orchestrator procedures.
- The "would fail before the fix" evidence for CR-001 and CR-002 was produced on reconstructions of the old behavior, because the pre-fix files were never committed and were not preserved.
- No Markdown renderer was run; table contiguity rests on the rule that a fenced block or blank line ends a table, plus structural parser tests.
- Baseline exclusion recognises only the documented form (the assignment as the first field, `; ` as the delimiter). A note written `context_hub_sample=baseline;session_id=x` is not excluded. Phase 3 procedure text should require the `; ` form.
- Not changed, recorded from review: a FIFO passed as `--runtime` on POSIX could block instead of exiting 2; a producer gap containing an unpaired surrogate makes the whole selection exit 2.
- `DISPATCH_CONTRACT.md` says to append the output inside the References section but does not state that it must directly follow the last mandatory table row; pasting it after prose or a blank line would break the table.
- Path inspection and the later read are separate operations; the selector is not a sandbox and is not race-free.
- The PRE stage clock shows about 950 minutes against a 60-minute budget because the orchestrator session was down overnight; the tester's own work was a few minutes. The user chose to continue.
- The tester design budget is fully used (30 of 30 minutes).
- Tester intake: the two final tester cycles did not read the plan files, so the cycle-2 "passed" in `E/test-report.json` means the selected suites ran green. The independent check of tests against the plan text was done afterwards in the follow-up, not inside the workflow's testing gate.
- `E/test-report.json` (cycle 2) says "CI-enrollment assertions in test_contract_validators.py OK" for VP-014. No such assertion existed at that time; it was added in the second follow-up. The report file was left as written.
- Still without an executable assertion: "no production helper modification" (VP-016), checked through Git status.
- Still asserted more weakly than the plan states, VP-015: the Jev and `TARGETED_EXPLORATION` rules are checked for presence in the contract text only (their behavior is covered by the selector tests); "no redispatch" is a call-count proxy in a test-local model.
- Not a gap: no test passes a `path:line` value to the selector. The plan makes the caller responsible for passing base file paths and defines no selector behavior for section selectors; the contract clause stating this is checked.
- Test pins that go beyond the plan text and constrain future changes more tightly than the spec does: exact one-space row padding; each budget warning as its own stderr line; the stale annotation kept on the row; whitespace-padded and later-field baseline notes; skip diagnostics naming the record ID; and the wording and CI-syntax pins of FR-001. LF-only output is not in this list: DEC-011 requires it.
- The mutation proofs for the second follow-up were run with temporary drivers that were not kept, and some lines of the stored native log are shortened, so those proofs cannot be reproduced from the evidence directory alone.

## Next steps

1. Push and confirm the CI run.
2. Run one real intake under the S6-A procedure and one real selection in an opted-in workflow, to replace fixture-only evidence.
3. Phase 3 (REQ-023, REQ-024, REQ-025): write the sampling and token procedure into `DISPATCH_CONTRACT.md`, then start baseline and pilot collection.
