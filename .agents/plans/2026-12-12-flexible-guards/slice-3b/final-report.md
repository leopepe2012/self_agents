# Flexible guards 3b: final report

- **Workflow:** `wf-feat-flexguard-s3b-20261214`
- **Result:** `CANCELLED` by explicit user decision, closed so the code can get an independent review. Binding released.
- **Evidence:** `.agents/orchestration/runtime/wf-feat-flexguard-s3b-20261214-evidence/`, called `EV/` below.

The workspace delta is kept and not committed: 12 production, contract and doc paths, plus 2 test files. `.omp/config.yml` is the user's change and was not touched.

## Requirements

| Req | Status | Evidence |
|---|---|---|
| REQ-001 S unit admission | completed | VP-001 passed, cycles 2–3 |
| REQ-002 per-unit slots and budget | open | VP-002 failed in cycle 3: retained-history replay without Git |
| REQ-003 writer frontier | completed | VP-003 passed |
| REQ-004 one writer | completed | VP-005 and the GAP-1 lifecycle passed |
| REQ-005 single knowledge writer / exit | completed | VP-003 and VP-004 passed |
| REQ-006 editor history | completed | VP-005 and VP-006 passed, with refusals at module level |
| REQ-007 multi-owner handover | completed | VP-005 and VP-006 passed |
| REQ-008 scope / no knowledge handover | completed | VP-001 and VP-005 passed |
| REQ-009 legacy unchanged | completed | VP-008: 28 anchors plus the compatibility audit |
| REQ-010 decision table and CI | not completed | The table is in RUNTIME_CONTRACT. VP-009 (same-revision CI) was not run. |

## Open defects and limits

- **Production defect (blocking):** `knowledge_delivery_revision.correction_limit` calls `read_extensions` without `historical=True`. Historical replay of S correction children and grants therefore fails when there is no Git checkout.
  - Detecting test: `test_s3b_vp002_retained_history_with_children_and_grants_replays_without_git`.
  - The file is outside the approved scope. The testing cycles are exhausted (3/3), so the fix needs a successor workflow.
- **OBS-1 (VP-004):** on the rolled-back-obligation route, the refusal is `completed_obligation_rolled_back`, and `recovery_status` shows neither the unit, the obligations nor the safe options. Whether that is adequate is left to the reviewer.
- **Residual coverage at module level only:**
  - the three-owner lifecycle, B-alone repair with a delta, and the review-held exclusion;
  - a crash on the tester retry after CAS;
  - an ordinal-above-two retry and a disqualified predecessor end to end.
- **Process incidents:**
  - **PRE:** attempt 1 failed on its delivery format and was resolved `interrupted`. The work was preserved and reused.
  - **Cycle 2:** the tester first returned an envelope that contradicted its report, then corrected it in the same cycle.
  - **Cycle 3:** after returning its handoff (≈08:33Z), but before the runtime seal, the tester edited `test_knowledge_candidate_integration.py` (sha `26982b94…` → `8df6ab9d…`) to change the VP-007 digest-conflict variant, and started rerun pools.
    - The first two `tester_stage close` attempts were refused because report dependencies changed. The third close succeeded (`checked_at` 08:34:09Z) while the reruns were still active, with `cycle-state.json` at `phase: running`.
    - Finalize then found 6 logs changed after the seal. The rerun processes were killed, the 6 logs were restored to their seal-time snapshots (`core-artifact-*.bin`), and the overwritten copies were kept in `EV/preserved/post-seal-cycle3/`.
    - **Limit:** the restore proves only the seal-time bytes. It does not prove that every sealed log came from the original completed run, because some may already have been rerun output. Treat the cycle-3 evidence as possibly mixed. It is not usable to verify the current test bytes, for which no completed, verified rerun exists.

## Documentation

- Updated `docs/domain/harness/core-admission.md`, `docs/domain/harness/knowledge-intent-binding.md` and `docs/domain/index.md`.
- Updated the S sections of `RUNTIME_CONTRACT.md` and `PLANNING_CONTRACT.md`.
- Comment coverage is in `EV/handoffs/implementer-output.md` and `EV/handoffs/implementer-2-output.md`.
