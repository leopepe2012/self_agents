# Final report — Context Hub Lite v1.2, Phase 2 (`WF-CTXHUB-002`)

Workflow `wf_feature_development`. Outcome: **Phase 2 (REQ-010 to REQ-019) is implemented, tested on native Windows and WSL, accepted by code review after one remediation cycle, and committed as one commit together with this report after a post-completion follow-up. It is not pushed and no CI run has executed. No real explorer handoff has been accepted and delivered end to end yet; the behavior is verified with fixtures only.** Phase 3 (REQ-023, REQ-024, REQ-025) was not in this instance and remains open. Phase 1 is reported separately in [final-report.md](final-report.md) (commit `55ac407`).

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
- Tests: `.agents/tests/test_select_optional_context.py` (new, 1040 lines, 49 tests, real subprocesses) and `ContextHubPhase2ContractTests` in `.agents/tests/test_contract_validators.py` (+550 lines including the follow-up; the file now has 80 tests).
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
| REQ-018 one read-only stdlib selector script | completed | VP-007 and VP-009 passed. CI enrollment is not asserted by any test: the step was confirmed by reading `agent-contracts.yml` (diff of +2 lines), and it has not run |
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
- Post-completion follow-up (entry mode DIRECT, authorized by the user on 2026-11-17; no workflow state, no re-review by `code_reviewer`). A review of the subagent transcripts showed that neither final tester cycle had opened the plan files (cycle 1 opened none of the four; cycle 2 saw `verification-plan.md` only through one 40-line `grep`), although the dispatch required it. A tester then:
  - Read all four plan files, the manifest and both implementer reports in full and traced 74 approved expectations of VP-006, VP-007, VP-008, VP-009, VP-015, VP-016, VP-013 and VP-014 to test methods and cycle-2 log results (`E/followup-traceability.json`): 64 adequately asserted, 8 asserted more weakly than the plan states, 2 with no asserting test. No production defect was found. The non-adequate rows are listed under Limits.
  - Tightened `test_vp015_dispatch_procedure_never_inserts_into_assured_implementer_or_tester_binding` so that only a sentence inside the optional-delivery subsection that forbids inserting optional selector output into assured implementer and tester dispatches satisfies it, and added a test proving it fails without that sentence. The old check accepted an unrelated negated sentence (`E/followup-run-02-negative-proof.log`).
  - Made `references_block` and `mandatory_paths` table-aware and added a test on a composed prompt whose gap block contains lines starting with `|`; the old helpers returned two gap lines as paths and placed the insertion point inside the gap block.
  - Runs on native Windows: `test_contract_validators.py` 80 tests OK (`E/followup-run-01-contract.log`); `test_select_optional_context.py` 49 OK, 8 platform skips, file unchanged (`E/followup-run-03-select.log`). WSL was not rerun because the selector and its test file did not change.
  - Boundary checked by hash comparison against `E/baseline-followup.txt`: only `.agents/tests/test_contract_validators.py` changed (CRLF kept, no deletions); no new bytecode; `E/test-report.json` untouched.

## Finding F1: first real intake failed

In this workflow the orchestrator requested the Phase 1 metadata block from the root explorer. `accept_context_handoff.py` exited 1 with `missing complete metadata marker block`, because the OMP task transport returned the handoff as one JSON-encoded string. No record was published and one `fallback` line was written to `E/context-gaps.jsonl`. S6-A adds the procedure that handles this transport. The failed intake was not retried or accepted afterwards.

## Limits and residual risks

- Not pushed, no CI run. On the first `ubuntu-latest` run with Python 3.12 the selector suite should report exactly 3 skips (two junction tests and the Windows case test); any other skip means a platform subcase did not run.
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
- `E/test-report.json` says "CI-enrollment assertions in test_contract_validators.py OK" for VP-014. No such assertion exists; no test or validator reads `agent-contracts.yml`. The report file was left as written.
- Expectations with no asserting test (from `E/followup-traceability.json`): explicit CI enrollment of `test_select_optional_context.py` (VP-014); "no production helper modification" (VP-016), which is not executable and was checked through Git status.
- Expectations asserted more weakly than the plan states:
  - VP-006: no case passes a non-OMP `--runtime-kind` while the state hints OMP; only the consumer side is tested that way.
  - VP-007: the "base file paths, not section selectors" rule is checked only by a text pattern; no test passes a `path:line` value.
  - VP-007: the unusable-successor case with an unsafe source uses a shape-invalid path; a shape-valid successor whose source escapes through a symlink or junction is not driven for non-suppression.
  - VP-015: the text checks for repeated `--mandatory-ref` and for "no authorization" use patterns that also match outside the subsection; the Jev and `TARGETED_EXPLORATION` rules are checked for presence only (their behavior is covered by the selector tests); "no redispatch" is a call-count proxy in a test-local model.
  - VP-016: no test composes the mandatory dispatch after a refused intake; one fallback line and no selection call are asserted.
- Five test pins go beyond the plan text (exact one-space row padding with LF only; each budget warning as its own stderr line; the stale annotation kept on the row; whitespace-padded and later-field baseline notes; skip diagnostics naming the record ID). They constrain future output changes more tightly than the spec does.
- The follow-up test changes were not re-reviewed by `code_reviewer` and were run on native Windows only.

## Next steps

1. Push and confirm the CI run.
2. Run one real intake under the S6-A procedure and one real selection in an opted-in workflow, to replace fixture-only evidence.
3. Phase 3 (REQ-023, REQ-024, REQ-025): write the sampling and token procedure into `DISPATCH_CONTRACT.md`, then start baseline and pilot collection.
