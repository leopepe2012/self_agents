# Final report — wf-feat-retire-b-f-20261216 (CANCELLED)

Workflow 1/2: retire knowledge-core B (b1-v1..b4-v1) and F (flex-v1), keep S/Harness/default v6. Planning history: [spec](spec.md), [plan](implementation-plan.md), [tasks](tasks.md), [verification](verification-plan.md).
Runtime: `.agents/orchestration/runtime/wf-feat-retire-b-f-20261216.json` (CANCELLED); evidence in `…-evidence/`.

## Outcome

Cancelled by the user at an idle TESTING frontier after the last TESTING attempt (`post-2`) was stopped because full serial verification was judged too time-risky (`decisions/user-cancellation.json`). All G1–G3 changes remain **uncommitted in the worktree** (no rollback). No `tests_passed`, no code review.

| Requirement | Status | Evidence |
|---|---|---|
| REQ-001 keep S capabilities as S-only | not completed (implemented, final gate not passed) | impl-2 receipt; post-1 VP-002..005, VP-008 passed |
| REQ-002 retire B/F identities | not completed (implemented, VP-001 step 3 unverified) | post-1 VP-001 steps 1–2 passed; step 3 hung |
| REQ-003 one S appendix, links, validator, docs | not completed (implemented) | writer-1 receipt; post-1 VP-006 passed |
| REQ-004 S writer stays disabled | not completed (implemented, `S_PROFILE_WRITER_ENABLED = False`) | post-1 VP-002 passed |
| REQ-005 restart note | open | see Rollout below |
| REQ-006 revertible groups, green boundaries | not completed | G2 boundary not tester-proven before G3; see gaps |
| REQ-007 planning package | not completed (package approved; VP-007 receipt audit unconfirmed) | plan-check-2.json, approved `user-approval:…/plan-review-2` |

## Delivery

- G1 `pre-1` (tester, 16 test files): baseline_ready; survivors green, expected-red only retired-profile rejection and S appendix.
- G2 `impl-1` interrupted: in-place cutover broke the live native guard (it shells to this worktree's Python); operator preserved partial bytes (`dispatch-64cea72d…/partial-impl-1/`) and restored 4 files. `impl-2` accepted (34 files) with a compatibility-preserving edit order.
- G3 `writer-1` accepted (26 files): `RUNTIME_APPENDIX_S.md` created, `RUNTIME_APPENDIX_B.md`/`RUNTIME_APPENDIX_FLEX.md` deleted (pre-group bytes in `dispatch/pre-group-g3/`), validators green, knowledge receipt passed.
- POST `post-1`: VP-002..VP-006 and VP-008 passed; VP-007 only its planning-artifact CLI step passed — the tester did not audit trace/activation records, dispatch timestamps or aggregate/unit-receipt settlement (gap `GAP-VP007-ORCH-RECEIPTS`, preserved in `results/post-1.late-superseded-test-report.json`), so VP-007 coverage is unconfirmed. Six ORCHESTRATOR validators passed, 621/624 runner tests passed, 0 failed; VP-001 step 3 (`test_runtime_state_schema.py`) hung (also in PRE) → BLOCKED. `post-2` (all cases fresh, step 3 without OMP touch-hook `PYTHONPATH`) stopped by user → interrupted.

## Residual risks and follow-ups (workflow 2 or a new verification workflow)

- **Restart OMP** at a settled frontier before relying on the edited `.agents/scripts/knowledge-core-task-guard.mjs`. Not done.
- Final verification incomplete: VP-001 step 3 never finished. Its fixture copies the whole `.agents/orchestration/` including `runtime/` (all workflows' evidence, incl. r4) into temp dirs — likely cause of the hang and an incidental read of other workflows' evidence during pre-1/post-1.
- Retained compatibility interfaces to clean up (G2 report `retained_interfaces`): `publish_flex_native` bridge name (rename after restart), G1-asserted `'Protected indexing requires pinned B2 profile'` literal, `make_scope_check(registration=None)`, `verify_preparation_accounting(profiled=)`, `tester_cycle_bindings`, `local_legacy_ref`.
- Plan gaps: final TESTING had zero writable test paths; G2 boundary proof not pinned in the PRE manifest.
- Evidence deviations recorded: pre-1/impl-2 raw-return transport (`decisions/pre-1-orchestrator-assessment.md`, `decisions/impl-2-transport-note.md`); post-1 report edited after delivery, canonical slot restored to pinned bytes by the orchestrator (`decisions/post-1-late-report-note.md`).
- Pre-existing uncommitted r4 edits remain mixed into the same files (contracts, validator, tests, docs index). Nothing committed.

Isolation check at end: `dispatch-limit-five-20261209.json` 17ddab96…ba6c and `WF-CI-OPTIMIZE-20261203-F.json` 1cdeb374…9018 unchanged. r4 state/evidence not opened by any agent.
