# Knowledge guard fixes — tasks

Status: all pending; user plan approval is required before test/production mutation. Solution authority: [spec.md](spec.md). Exact path scopes and CHG IDs: [implementation-plan.md](implementation-plan.md). Cases, core obligation IDs and commands: [verification-plan.md](verification-plan.md). Runtime remains authoritative; orchestrator may update only status, blockers and evidence links here.

| ID | Owner | Depends on | Requirements | Deliverable / acceptance | Verification refs | Status |
|---|---|---|---|---|---|---|
| TASK-001 | tester, PRE_IMPLEMENT_TESTING | Approved four-artifact package and exact scopes; approved reserved schedule | REQ-001–010 | Reuse/extend the nine approved existing test files for PRE-O-001–016. Record baseline observations and detecting checks at existing CLI/consumer seams. No production scaffolding or new contract engine. Missing new CLI operation is an expected behavioral failure, not authority to write implementation. | VP-001–016, VP-018 | pending |
| TASK-002 | implementer | TASK-001 baseline ready | REQ-001–003 | CHG-001/002: compatible worktree-control readers/writers, pre-existing declaration-time adoption, filtered non-control index provenance, supplied no-write path and complete trusted-boundary caller propagation. Preserve old open windows and all genuine content/HEAD/non-control mutations. | VP-001–006, VP-018 | pending |
| TASK-003 | implementer | TASK-002 | REQ-004, REQ-008 | CHG-003: universal schedule-present pending refusal before baseline/allocation, unchanged no-schedule/stage exceptions, and key-only boundary mismatch diagnostics. | VP-007, VP-014 | pending |
| TASK-004 | implementer | TASK-002, TASK-003 | REQ-005 | CHG-004: separate exact-approved schedule amendment via request preflight and CAS publisher; effective schedule shared by prepare/arm/claim/result/replay. Immutable prefix-bound provenance, writer deadline, unused IDs, no retroactive authority or intent repin. | VP-008–010 | pending |
| TASK-005 | implementer | TASK-002, TASK-004 | REQ-006, REQ-007, REQ-009 | CHG-005/006: approved VP revision diff/snapshots and semantic case/mapping protection; failed PRE alone stays revisable; both transition receipt consumers validate before dereference; both revision-delta sites identify available paths. | VP-011–013, VP-015 | pending |
| TASK-006 | implementer | TASK-003, TASK-004, TASK-005 | REQ-001–010 | CHG-007: update normative lifecycle/checklist and two capability docs; extend existing registry rows exactly as declared, including relative planning-folder links. Produce compile evidence and documentation/comment coverage, maintaining compatible readers throughout this self-hosted writer delivery. | VP-006, VP-016, VP-017 | pending |
| TASK-007 | tester, TESTING | TASK-006 and implementer compile evidence; orchestrator-selected current cycle scope | REQ-001–010 | Execute selected core checks and compatible-history regression using the actual delta, not predicted scope. Verify pending never reaches final TESTING/review/completion, state remains unchanged on refusals, and staged controls work through downstream consumers. Record fresh receipts, logs, command/exit codes and failures by owner. No production fixes by tester. | VP-001–018, selected by declared policy | pending |
| TASK-008 | orchestrator with code_reviewer | TASK-007 accepted evidence | REQ-001–010, C-1/C-2 | Obtain independent review, reconcile all requirement/task evidence, coordinate quiescent in-place OMP restart and compatible current-instance validation under existing lifecycle rules. Complete/release only through existing runtime guards. If restart/installed evidence is unavailable, disclose it and do not claim installed acceptance. | VP-016–018 and review evidence | pending |

TASK-002–006 are logical dependency units within **one coordinated implementer dispatch** (`s-impl-001`), not permission to run mixed-version live operations between tasks. PRE reservations `s-pre-tester-001`, `s-pre-tester-002`, `s-pre-tester-003` do not waive normal retry limits. Any material change to DEC-003–006, path scope, acceptance or evidence-protection behavior returns to planner/user approval; routine implementation choices remain implementer-owned.

## Completion mapping

- REQ-001/002: TASK-002 + VP-001–003/018.
- REQ-003: TASK-002/006 + VP-004–006/018.
- REQ-004: TASK-003 + VP-007.
- REQ-005: TASK-004 + VP-008–010.
- REQ-006: TASK-005 + VP-011/012.
- REQ-007: TASK-005 + VP-013.
- REQ-008: TASK-003 + VP-014.
- REQ-009: TASK-005 + VP-015.
- REQ-010: TASK-006 + VP-016.
- Cross-cutting compatibility and in-place safety: TASK-002–008 + VP-017/018.

No task is completed by this planning handoff. No scope or evidence reuse is inferred from task status alone.
