# Final report — wf-feat-knowledge-guard-fixes-20261206

Plan: `.agents/plans/2026-12-06-knowledge-guard-fixes/` (commit `49ee2f79fc`), DEC-001..010 approved; DEC-006 projection addition approved (`127-user-decision-dec006-projection.json`). Production change: 24 paths (`.agents/scripts/**` incl. new `knowledge_staging_schedule.py`, `RUNTIME_CONTRACT.md`, `ORCHESTRATOR.md`, `docs/domain/harness/{core-admission,knowledge-intent-binding}.md`, `docs/domain/index.md`); tests: 7 approved test files. Delivered in commit `1c28a4405e`.

Follow-up evidence (2026-12-06, workflow `wf-quick-kgf-followups-20261206`, plan `.agents/plans/2026-12-06-kgf-followups/`; that workflow did not complete — see its `final-report.md`): fresh canonical case results in its `test-report.json` (cycle `s-test-001`, 14/14 selectors passed; the report status is `blocked` only because VP-005 was wrongly selected for the tester).

## Requirements

| ID | Status | Evidence |
|---|---|---|
| REQ-001 worktree control identity (Q1) | completed | test-report s-test-001 VP-001..003; review s-review-001/002 |
| REQ-002 staged non-control still refused (Q2) | completed | VP-003, VP-018 (s-test-001) |
| REQ-003 registration + DEC-007 link rule (Q3) | completed | VP-004..006 (s-test-001) |
| REQ-004 unscheduled pre-writer ID refused at prepare/arm, all scheduled profiles (Q4/B1) | completed | VP-007 (s-test-001) |
| REQ-005 approval-bound schedule amendment (Q5) | completed, with limit | VP-008..010; follow-up VP-002 extends VP-008 through real amendment publication, prepare, arm, claim, commit and the real amended-schedule pending decision; the `knowledge_core.reconcile` receipt is still supplied by the fixture (limit accepted by user) |
| REQ-006 VP revision with approval + evidence protection (Q6) | completed, with limit | VP-011 (s-test-002, CR-001 red/green), VP-012 (s-test-001; storage accessors mocked) |
| REQ-007 transition receipt validation (B3) | completed | VP-013; fresh canonical result in follow-up `s-test-001` |
| REQ-008 arm mismatch key diagnostics (B4) | completed | VP-014 |
| REQ-009 revision delta path diagnostics (B2) | completed | VP-015 |
| REQ-010 contracts/checklist/knowledge capture | completed | VP-016; validators exit 0 |
| Installed OMP restart acceptance (TASK-008, DEC-010) | completed | follow-up VP-004 (`s-test-001`): after the restart (OMP started 16:17:01+07:00), the installed hook claimed and settled `s-pre-tester-001` and `s-impl-001`; receipts `037-installed-restart-provenance.json`, `067-installed-restart-resolutions.json` |
| Quarantined `wf-feat-scheduled-report-20261205` (Q8), db35 credentials (Q9) | not completed (out of scope by decision) | — |

## Process deviations (recorded)

- `s-impl-001` stalled and was interrupted; `s-impl-002` return was unverifiable (orchestrator-authorized ignored evidence write listed in changed_paths); delta preserved byte-exact and reapplied by `s-impl-003`. Two schedule re-approvals (r2, r3) and PRE re-runs resulted.
- Two user-approved post-terminal report-only corrections outside the official correction protocol (unprofiled): `s-test-001` (`failures[]` cleared of in-cycle-resolved entries) and `s-test-002` (case_results trimmed to the 4 selected cases due to orchestrator plan defect). For VP-009/012/013 the cycle-1 reuse is invalid (their module changed in cycle 2); their cycle-2 results exist only as logs (`kgf-rem-*`). Fresh canonical results now exist in the follow-up workflow's `s-test-001` (VP-009 and VP-012 passed; VP-013 passed).
- CRLF: host `core.autocrlf=true`; original checkout files are CRLF, changed scripts are LF (content-equal for Git).

## Review

Cycle 1: CR-001 (High) — `--verification-revision` string not converted to EvidencePointer; fixed in `s-rem-001`. Cycle 2: review_accepted, no findings.

## Residual risks

Mocked lifecycle/storage dependencies in some new tests; Windows symlink branch skipped; amended-ID `reconcile` receipt fixture-supplied (VP-002 follow-up). The `historical_stage` crash on missing `intent_provenance` / boundary_history entry is fixed in the follow-up (fail-closed `reject`; reviewed directly by main, no independent reviewer).
