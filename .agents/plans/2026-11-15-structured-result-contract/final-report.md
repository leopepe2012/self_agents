# Final report — structured result contract (`structured-result-contract-20261115`)

Workflow `wf_feature_development`. Outcome: **Block A (Increment 1) delivered, tested and reviewed; nothing committed.** Block B (advisory write for `thinker` and `code_reviewer`) was not approved and is open. Companion artifacts: [spec](spec.md), [implementation plan](implementation-plan.md), [tasks](tasks.md), [verification plan](verification-plan.md).

Evidence directory (git-ignored, local only): `.agents/orchestration/runtime/structured-result-contract-20261115-evidence/`, called `E/` below. Runtime state: `.agents/orchestration/runtime/structured-result-contract-20261115.json`.

## What was delivered

- `result-contract/v1`: one normative text, `.agents/orchestration/contracts/RESULT_CONTRACT.md`, with data files `.agents/orchestration/result-contract/registry.json`, `envelope.schema.json`, `implementer-change.schema.json`.
- `.agents/scripts/check_result_contract.py`: local acceptance check with three separate outcomes (`schema`, `dispatch_boundary`, `transition`), no aggregate flag, exit codes 0/1/2/3. It reads boundary evidence written by the orchestrator and runs no Git command.
- Variant `implementer.change`, reused by delegated worker production.
- `agent_outputs` items typed `string | object` in `runtime-state.common.schema.json`; `validate_runtime_state.py` checks entries that carry the `result_contract` marker. No version constant changed.
- Pointer paragraphs in `ORCHESTRATOR.md`, `DISPATCH_CONTRACT.md`, `RUNTIME_CONTRACT.md`, `SUBAGENT_TASK_PROMPT_TEMPLATE.md`, `SUBAGENT_DISPATCH_ARTIFACT_GUIDE.md`; two optional `impact_handoff` keys and a result-contract paragraph in `implementer.md`; one sentence in `worker.md`; two CI steps in `.github/workflows/agent-contracts.yml`.
- Tests: `.agents/tests/test_check_result_contract.py` (new, 10 methods), three methods net of one removal in `test_runtime_state_schema.py`, one variant in `test_build_test_execution_plan.py`.

Unchanged by design: every adapter, guard and hook, every `wf_*` file, `dispatch_assurance.py`, the tester scripts and contract, `.omp/config.yml`.

## Status by requirement

Status is `completed`, `not completed` or `open`. Test evidence is cycle 2 of `E/test-report.json` (status `passed`, VP-001 to VP-012 executed fresh) unless stated.

| ID | Source | Status | Evidence and note |
|---|---|---|---|
| REQ-001 | RC-01 | completed | VP-001. The check is runtime-independent by construction; no dispatch on Claude Code or Codex exercised it. |
| REQ-002 | RC-02 | open | Partial: `implementer.change` for implementer and delegated worker only (VP-002, VP-004). Other roles and profiles are roadmap. |
| REQ-003 | RC-03 | completed | VP-003. |
| REQ-004 | RC-04 | completed | VP-004. |
| REQ-005 | RC-05 | completed | VP-004; data directory holds exactly three files. |
| REQ-006 | RC-06 | completed | VP-005. |
| REQ-007 | RC-07 | completed | VP-001; CI steps checked in VP-012. |
| REQ-008 | RC-08 | completed | VP-006, VP-007 (incl. the CR-004 check). |
| REQ-009 | RC-09 | completed | VP-007; `dispatch_assurance.py` unchanged (VP-011). |
| REQ-010 | RC-10 | completed | VP-008. |
| REQ-011 | RC-11 revised | open | Block A part verified (no adapter permission changed, VP-011; orchestrator persistence defined in the contract). The `thinker`/`code_reviewer` write part is Block B, not approved. |
| REQ-012 | RC-12 | open | Roadmap. Block A changed no tester surface (VP-011). |
| REQ-013 | RC-13 | completed | VP-009. The orchestrator call site for `--impact-handoff` is still manual, as before. |
| REQ-014 | RC-14 | open | Roadmap. |
| REQ-015 | RC-15 | completed | VP-010, VP-001. |
| REQ-016 | RC-16 | open | Constraint part verified: no `structured` key in `.omp/config.yml` (VP-011). Optional per-agent transport is roadmap. |
| REQ-017 to REQ-022 | RC-17 to RC-22 | open | Block B, not approved. Needs a planner revision first: the user asked for OMP `edit` with a trace log, which differs from DEC-012. |
| REQ-023 | NF-01 | completed | For the delivered scope: no PRE or TESTING dispatch/return surface changed (VP-011). No cost saving is claimed. |
| REQ-024 | NF-02 | completed | For the delivered scope: every test maps to a VP case; three detecting checks were added with user approval. |
| REQ-025 | NF-03 | completed | VP-005: `transition.outcome` is always `not_evaluated`. |

## Gates

- **Compile validation:** executed and passed in `PREPARE_CODEBASE`, `IMPLEMENTATION` and `REMEDIATION` (`E/compile-validation.json`, `E/implementation-report.md`, `E/remediation-report.md`).
- **Testing:** PRE baseline ready (`E/pre-test-report.md`, 14 manifest entries). Cycle 1 passed after one permitted test-artifact repair (VP-009). Cycle 2, after remediation, passed 12/12 with 17 commands at exit 0. Stage clocks: PRE 52.4 min of 60 (child run about 4 min), cycle 1 6.2 min of 20, cycle 2 7.0 min of 20.
- **Review:** cycle 1 `E/review-report.md`: 2 Medium, 5 Low (CR-001 to CR-007), all accepted, remediated with user approval. Cycle 2 `E/re-review-report.md`: all seven resolved, one new Low finding (CR-008), verdict acceptable with warnings.
- **Documentation and comments:** assessments in the implementation and remediation reports, accepted by both reviews.
- **Mutation boundary:** verified against a pre-dispatch baseline for every writing dispatch (`E/planning-baseline.json`, `E/pre-preparation-baseline.json`, `E/baseline-pre-testing.json`, `E/baseline-implementation.json`, `E/baseline-testing.json`, `E/baseline-remediation.json`, `E/baseline-testing-2.json`).

## Open items and residual risks

- **CR-008 (Low, fixed after the workflow):** `RESULT_CONTRACT.md:123` said a list with "any other element" is unusable evidence, while the check rejects only non-string elements. Fixed by a separate DIRECT wording edit (worker, one clause: "a list with a non-string element"). Verified: reverting the clause reproduces the pre-edit file hash, line endings unchanged, the five static validators, `--validate-registry`, `test_check_result_contract.py` and `test_contract_fingerprints.py` pass. A non-POSIX string path in evidence is still reported as `violated`; that behaviour is unchanged and now consistent with the text.
- **Not verified on CI Python:** all runs used Python 3.14.3; CI uses 3.12. The first CI run is the confirmation.
- **No live use:** no dispatch has declared `result-contract/v1`. This instance stayed on legacy results by design (DEC-008).
- **Untested behaviours (reviewer, cycle 1):** path containment under `--root`, `input_unreadable`, `dispatch_record_invalid`, `registry_invalid`, `payload_not_object`, `proposed_event_missing`.
- **Reviewer side-effect warnings, not fixed:** a file may remain when `--emit-impact-handoff` fails after `--output`; outputs may overwrite an input inside `--root`; `CANONICAL_ROLES` and the schema keyword subset are copies; a stale emit file survives a non-zero run; a marker separated only by U+2028/U+0085 is not recognised.
- **Plan gap GAP-001:** `dispatch_boundary.outcome` for `boundary_evidence_method_mismatch` is undefined in the plan; the implementation returns `not_verified`; no test asserts it.
- **Prune gap:** `.dispatch.json` and `.boundary.json` are not referenced by the index entry, so `prune_runtime_artifacts.py` treats them as candidates after a terminal state.
- **Weak spots in the added checks (tester):** the CR-001 path assertion is a substring match; CR-005 covers U+2028 only; CR-004 covers `actual_changed_paths` only.
- **Separate defect, untouched:** `dispatch_assurance.py` hard-codes the OMP `authoritative_gate` and rejects a correctly model-resolved gate.
- **Side findings from the pilots:** the worker shell guard blocks `sha256sum`; the file-edit tool can normalise line endings.

## Process deviations recorded in runtime state

- **Receipts did not reflect gate reading, twice.** The cycle 1 tester claimed a complete receipt naming a nonexistent gate file and had not opened three of the four plan files; the cycle 2 tester opened the gate but not `spec.md`, `implementation-plan.md` or `tasks.md`. Both completed the intake late in a read-only turn and reported no change. In cycle 2 the orchestrator recorded `tests_passed` before making this check.
- **Late edits by a closed agent.** The PRE tester, revived by advisory notes after `baseline_ready`, edited the new test file and its report. The edits were inside the approved test scope and were carried into `TESTING`.
- **One evidence log lost.** The cycle 2 tester overwrote cycle 1's post-repair VP-009 log (`final-run-2-check-result-contract.log`) and then renamed its own logs. The original failure log and the cycle 2 fresh run remain.
- **`.omp/config.yml` changed twice during the workflow** (model-role lines), outside any child's tool history. `E/config-hash-ledger.json` holds six dispatches: five measured equal before and after; for the PRE dispatch equality at child return is inferred from file time.
- **Contract reload by diff.** After implementation and remediation the orchestrator reloaded the edited contracts from their diffs, not by a second full read.

## Not done by this workflow

Nothing is staged or committed. The working tree holds the delivered files, the planning package and the user's own `.omp/config.yml` change.
