# b0afaed review remediation — spec

Workflow `wf-cr-b0afaed-20261202` (`wf_code_review`). The commit under review is `b0afaed` (scope `0cd3e3c..b0afaed`). The authoritative findings are in `.agents/orchestration/runtime/wf-cr-b0afaed-20261202-evidence/review-report-cycle1.md`, with context from `review-intake-brief.md` in the same folder. Both are evidence-plane sources; I checked their code claims against HEAD `b0afaed` before writing this plan.

Flow: REMEDIATION (implementer) → TESTING (tester) → RE_REVIEW. There is no PRE stage in this remediation.

Related artifacts: [implementation-plan.md](implementation-plan.md), [tasks.md](tasks.md), [verification-plan.md](verification-plan.md).

## Requirements

| ID | Finding | Requirement |
|---|---|---|
| REQ-001 | RC-001 | Settle certain-ineligible original tester evidence through `correction_ineligible`, so `core-uncorrectable` can settle the parent. This is DEC-001 in the implementation plan. Every other `invalid_or_stale_evidence` case stays held as `correction_uncertain`: the fall-through at `knowledge_return_correction.py:346`, unsafe or unreadable pins, and refs outside evidence-bearing fields. |
| REQ-002 | RC-002 | When a correction child edits a pinned file it is allowed to edit, the result settles as a charged `correction_failed` and never stays held. Afterwards, if the pinned evidence still holds exactly the bytes that attempt left behind, that is certain ineligibility, so `core-uncorrectable` settles and a retry is refused as `correction_ineligible`. Any other drift stays held. |
| REQ-003 | RC-003 | Deterministic regression checks that use real pinned reads (not a patched `pointer`) cover REQ-001, REQ-002 and the `recovery_status` refusal "Outstanding boundary differs from verified owner epoch". The existing policy unit test is updated to the new classification. |
| REQ-004 | PG-001 | One `tool_call` event performs the guard's worktree and owner verification at most once per distinct input byte set: one task call costs 3 git spawns and at most 1 python spawn, not 9 and 3. Checks stay fail-closed. No result is reused across events, and failures are never cached. |
| REQ-005 | PG-002 | Owner-lineage refusals and admission after an owner transfer have tests that each assert one exact message. The weakened alternation at `test_knowledge_core_task_guard.mjs:456` is replaced. |
| REQ-006 | PG-003 | Python `same_directory` uses the same identity rule as JS `sameDirectory`: both paths are absolute strings, both are directories, `st_ino != 0`, and `st_ino` and `st_dev` are equal. Non-Windows behaviour (exact string equality) is unchanged. |
| REQ-007 | DOC-002 | Remove the unreachable "authorized fresh execution" guidance from `RUNTIME_CONTRACT.md` (Harness profile admission and correction section) and from the `prepare` refusal. Document the certain-ineligible → `core-uncorrectable` route, and name the real exit for the held class. |
| REQ-008 | DOC-001 | `phase-1-resilience-acceptance.md` names `b0afaed` as the evaluated tree and claims no CI pass. It lists the findings as open residual risks against V04, V05, V18, V21 and V25, and maps V05 and V25 to this package's correction checks. |
| REQ-009 | all | Invariants. Fail-closed semantics are kept. `HARNESS_ENROLLMENT_ENABLED` and every B-family switch stay `False`/unchanged. No automatic retry is added. History stays immutable, with no commit rewriting. The persisted correction boundary, resolution and uncorrectable schemas do not change. `HARNESS_CORRECTION_LIMIT` stays 2. |

## Settled decisions (detail in implementation-plan DEC entries)

- **DEC-001 (RC-001).** "Certain" means an unpinned original ref that sits in an evidence-bearing field, which the delivery validator always requires to exist. Such a ref is certain-ineligible when either:
  - its raw value is not a workspace-relative POSIX path. **Decision:** a non-POSIX ref is certain, because the decision depends only on the immutable original bytes.
  - its raw value is POSIX and the path is certainly absent.

  Unsafe, unreadable or unclassified refs stay held.
- **DEC-002 (RC-002).** Classify drift as certain ineligibility. Snapshot restore is rejected: it would need harness-authored workspace writes.
- **DEC-003 (PG-001).** Cache results only within a single `tool_call` event, keyed on exact raw bytes, and never cache failures. Two alternatives are rejected: a cross-event cache, and narrowing which tool classes get verified.
- **DEC-004 (DOC-002).** The real exit for the held class is the existing parent `core-record-partial` (needed only when the delta is nonempty) → exact baseline restoration → `core-interrupted`. Quarantine-successor applies when ownership cannot be verified.
- **DEC-005 (PG-003).** Mirror JS exactly, including the requirement that `right` is absolute.

## Acceptance conditions

1. REQ-001 to REQ-008 each pass their mapped `always` verification cases, VP-001 to VP-016 and VP-023 (see the verification plan).
2. The `impact_based` regression cases chosen by the orchestrator for the actual delta pass. No previously passing test in the touched suites regresses.
3. The REQ-009 invariants hold (VP-024).
4. RE_REVIEW finds no unresolved RC, PG or DOC finding.

## Out of scope

- CI sharding and concurrency.
- Batching the git calls in `ignored_runtime_ref`.
- Reorganizing test fixtures.
- Rewriting commit messages.
- `.omp/config.yml` and `.omp/extensions/jev/yarn.lock`.
- The reviewer's side-effect warnings: `recovery_status` can raise, combined PRE report errors are held too broadly, manifest edits always fail `same_facts`, the duplicate `owner_status`, the unused `_retry_preimage`, and `retryable` vs `retry_safe`. See the next section for why they are not widened into this plan.
- A correction child that *deletes* an allowed artifact stays held. This was already true before `b0afaed`. Changing it would require nullable entries in `attempt_snapshots`, which is a persisted schema change.

## Questions and assumptions

- **No blocking questions.**
- **`recovery_status` dependency check** (required by the dispatch). The new RC-001 and RC-002 exits go `prepare` → `correction_ineligible` → `uncorrectable` → `commit_uncorrectable`. `knowledge_return_correction.uncorrectable` never calls `knowledge_recovery.recovery_status`, so these exits do not depend on `recovery_status` raising.
  - Only the residual held-class exit named in DEC-004 goes through `recovery_status`, via `partial_mutation`/`interrupted`. It raises only after an owner-epoch mismatch, when an enrolled owner transfer has happened.
  - That is a known gap, recorded in the implementation plan. It is not a plan question.
- **Non-blocking assumption: tester evidence.** Tester evidence normally lives in the git-ignored `.agents/orchestration/runtime/` tree, so `capture_v2_baseline` cannot prove who deleted it. DEC-001 does not depend on who deleted it:
  - Absence is observed at settlement and recomputed again at `commit_uncorrectable`.
  - An uncorrectable settlement is a non-success outcome that keeps the original bytes immutable.
  - A correction can never supply missing evidence.
- **Knowledge declaration.** `wf_code_review` is excluded from v6 knowledge binding, so no `knowledge_bootstrap` or `knowledge_targets` block is required, and no prospective check is run.
  - Advisory only: `docs/domain/harness/core-admission.md:18-19` still describes the post-fix behaviour accurately ("correction_failed" for completed bounded output; "certain ineligibility" → `uncorrectable_return`). No domain doc edit is planned.
