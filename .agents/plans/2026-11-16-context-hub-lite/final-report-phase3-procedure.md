# Final report — Context Hub Lite v1.2, Phase 3 procedure text (`WF-CTXHUB-003`)

Workflow `wf_quick_update`, predecessor `WF-CTXHUB-002`. Outcome: **the Phase 3 measurement procedure (TASK-010) is written into `DISPATCH_CONTRACT.md`, the FR-001 test pins are relaxed, and the change set passed three testing cycles and three review cycles. REQ-023, REQ-024 and REQ-025 stay `open`: procedure documented; no cohort collected.** Nothing is committed or pushed, and no CI run has executed on this change set. `final-report.md` (Phase 1) and `final-report-phase2.md` (Phase 2) are unchanged.

Companions: [spec](spec.md), [implementation plan](implementation-plan.md), [tasks](tasks.md), [verification plan](verification-plan.md); each carries an additive "Revision 4 — WF-CTXHUB-003 (Phase 3, TASK-010)" section and leaves earlier text unchanged. Evidence directory (git-ignored, local only): `.agents/orchestration/runtime/WF-CTXHUB-003-evidence/`, called `E/` below. Runtime state: `.agents/orchestration/runtime/WF-CTXHUB-003.json`.

## Approved decisions

The user approved the Revision 4 plan through the plan-review form with every recommended option:

- **A1 scope:** only TASK-010 executes. TASK-011 (sample collection), TASK-012 (cohort report), CHG-013 and the live intake and delivery smoke run are later operational work.
- **A2:** the sample note uses the required `; ` form with the fixed keys `session_id` and `planner_id` (DEC-013, CHG-017).
- **A3:** one new paragraph states where the selector block is pasted (CHG-018).
- **A4:** only the three FR-001 pin groups are relaxed.
- **A5a:** a sampled workflow with a null or ambiguous token value is excluded, reported and replaced.
- **A5b:** baseline first; alternation within each workflow type.
- **A5c:** a run without a sample note is never counted.
- **A6:** tester replay plus meaning-level assertions in the existing test file (CHG-020); no new test file.

## What was delivered

- `.agents/orchestration/contracts/DISPATCH_CONTRACT.md`: +22 lines, 0 deleted against `cf9267f`, CRLF kept.
  - One new paragraph in "Context Hub Lite optional planner delivery": the selector block directly follows the last mandatory References row.
  - One new subsection "Context Hub Lite pilot sampling and evaluation" (sampling, sample note, option-A token attribution, evaluation). It links to `RUNTIME_CONTRACT.md#context-gap-measurement` for gap and fallback recording and creates no gate, transition, approval or dispatch authorization.
  - After review finding CR-001, one sentence records that whether `Stop` applies at a zero baseline gap rate is undecided and left to the user.
- `.agents/tests/test_contract_validators.py` (class `ContextHubPhase2ContractTests` only): +871 / −54 against `cf9267f`, CRLF kept; the file now has 101 tests.
  - CHG-019 (FR-001): repetition and base-path obligations checked by meaning; CI enrollment read per step block with a shared reader for scanner and mutation harness; the two formatting decoys became passing cases; the CI test now accepts single or double YAML quoting, comments between lines, unnamed steps, folded and literal blocks.
  - CHG-020: meaning-level anchors for 18 "auto" clauses with deletion, rewording, scoping and inversion proofs, including direction-bearing anchors for the decided bounds (`30%`, `15%`), the guard-regression condition and the non-null token value.
- Unchanged by design: `RUNTIME_CONTRACT.md`, `.github/workflows/agent-contracts.yml`, every script, schema, state model, adapter and `ORCHESTRATOR.md`; no new contract, test or fixture file. The user's `.omp/config.yml` change and untracked `docs/` were not touched.
- The four plan files gained Revision 4 sections (+147, +143, +46, +202 lines, 0 deleted; LF).

## Requirements

| Requirement | Status | Evidence |
|---|---|---|
| REQ-023 sampling procedure | **open**: procedure documented; no cohort collected | Clauses P3-S01 to P3-S11 pass (`E/clause-checklist.json`); contract lines 90-94 |
| REQ-024 evaluation rules | **open**: procedure documented; no cohort collected | Clauses P3-E01 to P3-E07 pass; replay rows R-01 to R-06 pass (`E/replay-worksheet.md`); contract lines 100-104 |
| REQ-025 option-A token attribution | **open**: procedure documented; no cohort or token data collected | Clauses P3-T01 to P3-T08 pass; replay rows R-07 to R-10 pass; contract lines 96-98 |
| REQ-017, REQ-019 (completed earlier, clarified) | completed, not reopened | Clause P2-D01 passes; the "On exit 0" paragraph is byte-identical to `cf9267f` ignoring CR |
| Finding FR-001 (Phase 2 final review) | addressed within the declared limits below | VP-017 cases F-01 to F-11 pass; reviewers' cycle-3 verdict "resolved against the closed target" |

## Verification and review

- Entry mode WORKFLOW; `wf_quick_update` was kept after an advisor questioned its eligibility: the capability and its rules were approved earlier (DEC-006, DEC-007, DEC-008) and this instance writes them into one existing contract with no runtime mechanism, schema, hook or machine-read interface. The rationale is in `quick_update.rationale` of the runtime state.
- PRE (`pre-01c72ff7...`, 16.0 min): 83 tests green before the edits; 96 tests after with 17 expected-red subtest failures in five methods (all assertion failures), 91 passing.
- Implementation `impl-001` and remediation `impl-002`: `check_result_contract.py` exit 0, boundary verified by baseline comparison (only `DISPATCH_CONTRACT.md` changed); validators exit 0.
- TESTING cycle 1 (`test-844097eb...`): nine cases passed after two anchor repairs (P3-S03 and P3-S05 rejected text that did state the clause; classified `test_artifact`, first-run log kept).
- CODE_REVIEW cycle 1: CR-001 (production, major), CR-002 and CR-003 (test, major), CR-004 and CR-005 (test, minor). The orchestrator reproduced CR-003, CR-004 and CR-005 on the committed helpers before accepting them. CR-001 went to REMEDIATION; the others to TESTING.
- TESTING cycle 2 (`test-f0e5f407...`) and CODE_REVIEW cycle 2: CR-001, CR-002, CR-005 resolved; CR-003 and CR-004 partially resolved; new CR-006 (the inversion proof required the exact current phrases). The orchestrator reproduced the remaining counterexamples before accepting them.
- TESTING cycle 3 (`test-ee0bee50...`) and CODE_REVIEW cycle 3: CR-003, CR-004, CR-006 resolved against a closed target list; no blocking finding; `review_accepted`. This used the last allowed testing and review cycles (3 of 3).
- Final fresh run: `test_contract_validators.py` 101 OK; `test_runtime_state_schema.py` 32 OK; `test_tester_stage.py` 25 OK; `test_validate_subagent_dispatch.py` 25 OK; `validate_agent_contracts.py`, `validate_workflow_contracts.py`, `validate_test_scope_selector.py`, `validate_runtime_state.py` exit 0; no skips. Native Windows, Python 3.14.7. 34 of 34 clauses and 10 of 10 replay rows pass against the contract (sha256 `840b4f6df3aaaf8b43b26715449d8355c276af02d3a35550fb2169e112a0700f`).
- Design budget used 105 of a revised 110 minutes (the estimate was raised from 45 to 80 and then 110 by recorded orchestrator decisions after accepted findings).

## Limits and residual risks

**Decisions the user still owes (not written into the contract):**

- Which workflows are pooled when one group passes 10 measurable workflows before the other. Needed before TASK-011 collects.
- Whether `Stop` applies when the baseline pooled gap rate is zero. Contract line 102 says it is undecided and left to the user. Needed before TASK-011.
- What counts as a guard regression and which evidence shows there is none. Needed before TASK-012. The contract names the criterion only.

**Not verified:**

- Not committed, not pushed, no CI run. Tests ran on Python 3.14.7 only; the test file was checked for Python 3.10 and 3.12 syntax with `ast.parse`, not executed.
- No live cohort, token capture, intake plus delivery or orchestrator adherence. The procedure was checked as text and by replaying numbers; REQ-023, REQ-024 and REQ-025 are open. The Phase 2 intake failure (finding F1 in `final-report-phase2.md`) has still not been retried in a live run.
- The zero-baseline sentence at line 102 is judged by reading, not by a test method.
- The contract fingerprint changed: any evidence cached before this change, and any assurance bundle prepared before it, is not fresh.

**Declared limits of the bounded test recognizers.** Two review cycles showed that further counterexamples can always be built; the cycle-3 reviewer classified these as residual limits, not defects:

- Negation handling covers the two bounds only. A directly negated guard-regression or non-null-token predicate ("not a non-null token value") still passes. A negation not directly before a bound ("cannot be at least `30%`", "does not reach at least `30%`", typographic `n’t`, markdown-wrapped `**not** at least`) passes. A bound stated twice, once negated and once not, passes on the un-negated one. A `not` that ends one paragraph and a bound at the start of the next is read as negated (false red).
- The finite bound vocabulary rejects harmless rewordings outside it ("is not below `30%`", "does not exceed `15%`", "`30%` or above", markdown emphasis): these fail red.
- CI reader: multi-line quoted or plain scalars, YAML escapes beyond `\"`, `\\`, `\/`, `\n`, `\t`, anchors and aliases, malformed YAML, step or job `if:` conditions, direct file-path invocation (F-12), shell expansion and escapes, a `run:` line inside another key's block scalar in the same step, and a block header written `|2-`. The CI test reads the workflow as text; it does not show that CI ran the suites.
- Non-blocking review notes left as they are: the rewritten bound fixtures leave a stray closing backtick (no assertion depends on it); one harness docstring lists three of six workflow forms; two negation entries in the inversion helper are redundant with the all-wordings negation test.

**Process limits:**

- The cycle-1 tester concluded "no production failure" and that FR-001 was complete; review disproved both. The earlier statements are superseded by this report.
- The cycle-3 reviewer was dispatched as `openai-codex/gpt-6-astra` but the run switched to the fallback model `claude-opus-5-5` after a usage-limit error (`E/` transcript `CtxHub3FinalReReview.jsonl`). Its receipt names `gpt-6-astra` and the gate `.codex/AGENTS.md`; a Claude model resolves `.claude/CLAUDE.md`. The review content is static and was accepted on its evidence, but the receipt does not match the model that ran.
- The implementer's first result quoted an earlier wording of contract line 102 (it re-edited that line just before returning). The orchestrator re-read the file; the final wording is the one reported here.
- Several runtime-history timestamps (`baseline_ready` through `findings_found`, and the plan approval) are approximate, as recorded in the state notes.
- The planner ran `validate_planning_artifacts.py`, a read-only check outside its permitted-command list. Spec and plan carry a small inconsistency ("two" versus "three" undecided points); the explicit list of three governs.
- Preflight receipts of the four tester dispatches (PRE and the three final cycles) report `status: complete` and `skills_loaded: []`, but their transcripts show no read of `.agents/agent_instructions/SOURCE_TRUST.md` and no skill discovery, although the testers consumed reports, logs and review output (`CONTEXT_GATE.md` steps 7 and 8). The receipts overstate the preflight. The testers' results were accepted on their executed evidence, which the orchestrator re-ran on counterexamples.
- The PRE report records the replay clauses and rows R-01 to R-10 as `not_executed` only inside the diagnostics of the `expected_red` observations, not as separate observations. They were executed and judged in final testing.
- The unittest `-v` log names a subtest only when it fails, so F-01 to F-11 are mapped to test methods from source, not from per-subtest log lines. The cycle-2 per-cycle diff size was derived by subtraction; the cycle-3 size was measured against a saved snapshot; the cumulative sizes are measured.
- Advisor scan of all `CtxHub3*` sessions (18 notes) was checked by the orchestrator: the real-contract deletion and decoy-heading proofs for P3-S03 and P3-S05 report the right clauses; `ci_step_span` raises for a workflow whose only selector step is a folded block with a swallowed `-p`; the receipt hash for `.omp/AGENTS.md` matches `sha256sum`. One known limit stays: `cannot be at least `30%`` passes P3-E03; a one-token pattern change would catch it and is left to an optional follow-up.

## Next steps

1. The user decides whether to commit this change set (production contract, test file, four plan files, this report) and whether to push. A commit needs the private-index method used for Phase 1 and Phase 2 because of the `core.autocrlf` and harness commit-helper issues; `.omp/config.yml` and `docs/` stay out.
2. The user settles the three open decisions above.
3. One live intake and delivery smoke run, not counted as a sample, then TASK-011 collection (10 baseline and 10 pilot workflows) and TASK-012 report.
