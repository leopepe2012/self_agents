# Final report — Context Hub Lite v1.2, Phase 1 (`WF-CTXHUB-001`)

Workflow `wf_feature_development`. Outcome: **Phase 1 (P1) delivered, tested and reviewed; a post-completion follow-up fixed the deferred test defect and closed the open test-side items; committed as one commit together with this report.** Phases 2 and 3 were not in this instance and remain not completed. Companions: [spec](spec.md), [implementation plan](implementation-plan.md), [tasks](tasks.md), [verification plan](verification-plan.md). Requirement source: `docs/Context_Hub_Lite_Design_v1_1/08_DECISION_RECORD_v1_2.md`.

Evidence directory (git-ignored, local only): `.agents/orchestration/runtime/WF-CTXHUB-001-evidence/`, called `E/` below. Runtime state: `.agents/orchestration/runtime/WF-CTXHUB-001.json`.

## What was delivered

- `.agents/scripts/accept_context_handoff.py` (new, 166 lines): read-only helper for formal acceptance checks 2–4. It prints a candidate evidence record plus the original handoff bytes (base64) and writes nothing. Exit 0 is not acceptance: the receipt check and root-call provenance stay orchestrator judgments.
- `.agents/scripts/validate_runtime_state.py`: shape and relation checks for `agent_outputs` entries marked `context_hub: "explorer-evidence/v1"`. Any `result_contract` key takes precedence. No schema or version change.
- `.agents/scripts/prune_runtime_artifacts.py`: `context-gaps.jsonl` is always kept, like `dispatch-metrics.jsonl`.
- `.agents/orchestration/contracts/RUNTIME_CONTRACT.md`: record shape, acceptance and storage procedure, validator-triggered withdrawal of an invalid record, context-gap and fallback measurement, retention line.
- `.agents/orchestration/contracts/RESULT_CONTRACT.md`: one compatibility sentence (scope addition S1).
- `.agents/agent_instructions/explorer.md`: optional metadata block for root-dispatched explorers.
- Tests: `.agents/tests/test_accept_context_handoff.py` (new, 461 lines) and extensions to `test_runtime_state_schema.py`, `test_prune_runtime_artifacts.py`, `test_contract_validators.py`, `test_tester_stage.py`.
- CI: `.github/workflows/agent-contracts.yml` registers `test_prune_runtime_artifacts.py` and `test_accept_context_handoff.py` (scope addition S2). No CI run has executed.

Unchanged by design: `tester_stage.py`, `dispatch_assurance.py`, the result-contract registry and envelope, runtime-state schemas and version, state models, `ORCHESTRATOR.md`, `DISPATCH_CONTRACT.md`, agent adapters. No new contract file. The user's own change to `.omp/config.yml` was not touched.

## Verification

- Compile: `python -m py_compile` on the three scripts, executed, passed (`E/results/impl-001.result.json`, `E/results/impl-002.result.json`).
- Both implementer results passed `check_result_contract.py` with exit 0 (`E/results/impl-001.acceptance.json`, `E/results/impl-002.acceptance.json`). Boundaries were checked by baseline and hash comparison.
- Final testing took three cycles (`E/test-report.json`, final `cycle_token` `test-42554fdd28954119987673a7b651c9d8`, status `passed`):
  - Cycle 1 failed VP-004 (`production_code`): the gap type definitions in `RUNTIME_CONTRACT.md` did not match REQ-020. Fixed in `impl-002`; the tester added an assertion that pins the three definitions.
  - Cycle 2 was blocked on GAP-001 (two VP-001 subcases the Windows runner cannot create).
  - Cycle 3 ran all seven selected cases fresh after the user's waiver: VP-001, VP-002, VP-003, VP-004, VP-005, VP-013, VP-014 passed. 147 tests ran, 2 skipped; the four static validators exited 0.
  - About 30 seconds after the orchestrator closed the stage and read the cycle-3 report, the tester rewrote `E/test-report.json` in place under the same token to add a VP-001 procedural replay (`E/vp001-replay.py`, `E/vp001-replay-steps.json`, `E/vp001-replay.log`; 10 of 10 steps passed in a temporary directory). Status and case results are unchanged. The orchestrator re-read the amended report and re-checked file hashes afterwards: no test or production file changed.
- Code review (`E/review-report.json`, `E/review-followup.json`): no production finding; one major test-only finding, CR-001, deferred by the user. The reviewer confirmed CR-001 does not block completion and proposed `review_accepted`. The review was static; it ran no tests.
- Post-completion follow-up (entry mode DIRECT, authorized by the user; no workflow state, no re-review by `code_reviewer`): the tester changed three test files and added evidence files; the planner inserted the gap type definitions into `spec.md` DEC-006. Boundary checked by hash comparison against `E/baseline-followup.txt`: exactly those four files changed. Orchestrator rerun on Windows: `test_accept_context_handoff.py` 18 tests OK (2 skipped), `test_contract_validators.py` 62 OK, `test_runtime_state_schema.py` 32 OK, four static validators exit 0. Tester run in WSL Ubuntu-22.04, Python 3.10.12, on a copy under `/tmp` (`E/followup-run-wsl-test_accept_context_handoff.log`): 18 tests OK, none skipped, including the symlink and unreadable-file tests.

## Status by requirement

Status is `completed`, `not completed` or `open`. Test evidence is cycle 3 of `E/test-report.json` unless stated. `completed` means the mechanism shipped with that evidence; it does not mean an agent has followed the procedure in a live workflow.

| ID | Phase | Status | Evidence and note |
|---|---|---|---|
| REQ-001 | P1 | completed | `explorer.md`; VP-001 (helper parses the block). No live explorer has produced the block yet. |
| REQ-002 | P1 | completed | Checks 2–4 are executable and VP-001 passed. After the follow-up, rejection of a symlink cited path and of an unreadable cited file executed and passed on Linux (WSL log above). Not exercised: the Windows reparse-point branch, and Python 3.12 as used by CI. Check 1 and root-call provenance are manual. |
| REQ-003 | P1 | completed | VP-001 (exact original bytes and SHA-256); VP-005 (referenced handoff survives prune). Decoding and writing the file is an orchestrator procedure. |
| REQ-004 | P1 | completed | VP-002; `RUNTIME_CONTRACT.md` Metadata section; `runtime_schema_version` unchanged. |
| REQ-005 | P1 | completed | VP-001, VP-002. |
| REQ-006 | P1 | completed | VP-002 (supersession relations), VP-003 unit tests, and the VP-003 procedure replay recorded in the follow-up (`E/vp003-replay-steps.json`, 9 of 9 steps). The replay is a tester script in a temporary directory, not a live workflow. Setting `supersedes` is an orchestrator procedure. |
| REQ-007 | P1 | completed | VP-002, VP-013. Legacy `agent_outputs` objects in historical states outside this checkout are unverified. |
| REQ-008 | P1 | completed | VP-001 (failure exits), VP-003 unit tests, and the VP-003 procedure replay (`E/vp003-replay-steps.json`). A stored invalid record can still make stage validation refuse until the orchestrator withdraws it; this is documented, by the user's decision D3. |
| REQ-009 | P1 | completed | VP-001 (non-root origin rejected); contract text. A forged root origin needs the manual provenance judgment. |
| REQ-010 | P2 | not completed | Not in this instance (user decision D1). |
| REQ-011 | P2 | not completed | Not in this instance. |
| REQ-012 | P2 | not completed | Not in this instance. |
| REQ-013 | P2 | not completed | Not in this instance. |
| REQ-014 | P2 | not completed | Not in this instance. |
| REQ-015 | P2 | not completed | Not in this instance. |
| REQ-016 | P2 | not completed | Not in this instance. |
| REQ-017 | P2 | not completed | Not in this instance. |
| REQ-018 | P2 | not completed | Not in this instance; `select_optional_context.py` does not exist. |
| REQ-019 | P2 | not completed | Not in this instance; `DISPATCH_CONTRACT.md` unchanged. |
| REQ-020 | P1 | completed | VP-004; definitions corrected in `impl-002` and pinned by `test_vp004_contract_pins_the_approved_req020_gap_type_definitions`. |
| REQ-021 | P1 | completed | VP-004. No gap log has been written in a live workflow yet. |
| REQ-022 | P1 | completed | VP-005; contract retention line; CI step registered but not yet run. |
| REQ-023 | P3 | not completed | Not in this instance. No historical transcripts exist locally, so the baseline will be collected by alternating workflows. |
| REQ-024 | P3 | not completed | Not in this instance; needs P2 and real samples. |
| REQ-025 | P3 | not completed | Option A chosen (dedicated OMP session per sample workflow; input tokens = `input + cacheRead + cacheWrite`). The procedure is not yet written into a contract and no data exists. |

## Outstanding work and residual risk

- **CR-001: fixed in the follow-up.** The unreadable-file test now snapshots before denying permissions and restores them before comparing. It executed and passed in the WSL run. The fix was not re-reviewed by `code_reviewer`, and no CI run has executed.
- **GAP-001: both subcases executed on Linux in the follow-up.** The WSL log shows the symlink and unreadable-file tests reporting `ok` with no skips. Two limits: the log header contains an `su` usage error, so it does not itself prove which user ran the tests (the unreadable-file test skips when reads cannot be denied, so its execution implies a non-root user); and the Windows reparse-point branch of the helper remains unexercised.
- Receipt verification, root-call provenance, handoff storage, record publication, withdrawal of an invalid record and gap classification are orchestrator procedures. Tests pin the contract text and the scripts; they do not prove an agent follows the procedure.
- Path inspection and the later read are separate operations. The helper is not a sandbox and is not race-free.
- The P1 commit holds the six production paths, the six tester paths, the four plan files and this report. By the user's decision it excludes `docs/Context_Hub_Lite_Design_v1_1/` (untracked, so the requirement source named above is not in the repository history) and the user's own change to `.omp/config.yml`. The commit was not pushed and no CI run has executed.
- After plan approval the planner added literal ID indexes to three plan files so the dispatch preflight could find the IDs. No byte-level diff exists for that edit; the check is recorded in the runtime state notes.

### Items from the subagent advisor review

Found by reading the advisor notes in the tester sessions after completion. None is a production defect.

Closed in the follow-up:

- **VP-003 procedure replay:** recorded (`E/vp003-replay.py`, `E/vp003-replay-steps.json`, `E/vp003-replay.log`).
- **VP-004 procedural tally:** redone against the current contract (`E/vp004-tally.json`: gap numerator 3, fallback count 1).
- **Missing `producer_gaps` omission case:** added to the VP-002 missing-field loop.
- **Spec lacked the gap type definitions:** added to `spec.md` DEC-006 with a note that no decision changed.
- **Brittle source-text check:** the substring loop was replaced by a behavioral assertion. Trade-off: the new assertion exercises `validate_runtime_state.py` only; `tester_stage.py`, `check_dispatch_return.py` and `check_stage_clock.py` no longer have a direct no-reader assertion and are covered only by the inspection in `E/vp004-tally.json`.

Left as recorded, because they concern evidence of a terminal workflow that is not rewritten:

- **PRE manifest mismatch.** In `E/base-spec-manifest.json`, entry PRE-O-005 lists an assertion from `test_contract_validators.py` that its single command (`test_prune_runtime_artifacts.py`) never runs.
- **PRE runner choice not stated.** `E/pre-test-report.md` records whole-file `unittest discover` commands and does not say that the scoped runner was not used. PRE observations are readiness data, not final evidence, so this affects traceability only.
- `E/test-report.json` (cycle 3) still records the two VP-001 subcases as `waived_unverified`; the later evidence is in the follow-up logs, not in that report.

## Next steps

1. Confirm on the first `ubuntu-latest` CI run that `test_accept_context_handoff.py` passes with no skips under Python 3.12.
2. Phase 2 (REQ-010 to REQ-019) as a new workflow instance reusing this plan.
3. Phase 3 baseline collection can start now that the gap procedure exists; pilot samples need Phase 2.
