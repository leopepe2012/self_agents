# Slice 3b review — repair the held S reader and guards

Approval candidate for `wf-review-flexguard-s3b-20261214`. [Brief](../../../orchestration/runtime/wf-review-flexguard-s3b-20261214-evidence/001-review-brief.md) · [Findings](../../../orchestration/runtime/wf-review-flexguard-s3b-20261214-evidence/002-diff-review-report.md) · [Triage](../../../orchestration/runtime/wf-review-flexguard-s3b-20261214-evidence/003-triage-decision.json) · [Change map](implementation-plan.md) · [Tasks](tasks.md) · [Verification](verification-plan.md)

Retain and reconcile the uncommitted delta on `0cf97798bf24f0e132287157567f65ee72d81f01` (004-planner-baseline.json). No revert, migration, live enrollment, release, config edit or new retry authority. `S_PROFILE_WRITER_ENABLED` stays False. Preserve unprofiled, v5/v6, B1–B4, F and Harness behavior, messages and codes. Leave `.omp/config.yml`, prior plans, `pinned_policy` and its snapshot verification alone.

IDs below are local; `3b:` refers to the [approved spec](../slice-3b/spec.md) and [decisions](../slice-3b/implementation-plan.md). Retain A-1 (same S), A-2 (explicit revalidation opt-in), A-3 (later units still need an accepted writer), G-1 (stop and ask), G-2 (runtime table authoritative). No relaxation of single-writer exclusion, exact scope, monotone debt, root/slot budgets, actual-delta attribution, dependency freshness or exit proofs.

```json
{
  "planning_trace_version":1,
  "requirements":[
    {"id":"REQ-001","disposition":"change_required","acceptance":"CR-001 / 3b:REQ-002: retained S correction children with extensions and confirmations replay with or without Git, preserving policy integrity, charges, grant limits and live admission."},
    {"id":"REQ-002","disposition":"change_required","acceptance":"CR-002 / 3b:REQ-003/005/009: S-only debt processing never runs for unprofiled reservations, settlement or retained checkpoints. Preserve legacy first failure, including reconciliation before the deadline where applicable."},
    {"id":"REQ-003","disposition":"change_required","acceptance":"CR-003 / 3b:REQ-003/005/010, DEC-005: after writer acceptance, pending, rollback and failed observation for an approved earlier unit including its POST repair produce post_writer_knowledge_debt with unit, obligations, evidence and safe_options at every applicable refusal and recovery surface. Preserve edits, authority, locks and reservations; no automatic action."},
    {"id":"REQ-004","disposition":"change_required","acceptance":"CR-004 / 3b:REQ-006/007, DEC-003: distinguish exact regular-file identity from absence for every writable S unit path independent of sparse omission. Settlement and Git-free replay verify each before against immutable dispatch evidence, including failed reconciled edits."},
    {"id":"REQ-005","disposition":"verification_only","acceptance":"CR-005 / 3b:REQ-002/009/010: obtain fresh final-byte lifecycle, compatibility and same-revision CI evidence. Unavailable CI stays an explicit unresolved gate, never a local pass."},
    {"id":"REQ-006","disposition":"verification_only","acceptance":"CR-006 / 3b:REQ-003/005/006/007/009: detect the specific refusal and invariant on real sparse, immutable pointer, production prepare, authority and committed conflict paths. No generic-exception substitutes."},
    {"id":"REQ-007","disposition":"change_required","acceptance":"CR-007 / 3b:REQ-006/010: refuse stale ownership or bytes before returning a prepare proposal, recompute at arm and recheck before claim. An existing reservation stays fenced."},
    {"id":"REQ-008","disposition":"change_required","acceptance":"CR-008 / 3b:REQ-002/009/010: historical S allocation mismatch names S, not B3, with core_recovery_invalid; other profiles unchanged."},
    {"id":"REQ-009","disposition":"change_required","acceptance":"CR-009 / 3b:REQ-003/006/007, DEC-006: shared S carry requires genuine proven POST re-entry, every successor opted in and a current predecessor closure, staged or not. Preserve disjoint unstaged rules and current attempt shadowing."},
    {"id":"REQ-010","disposition":"change_required","acceptance":"CR-010 / 3b:REQ-006/007/010, DEC-003/006: derive repair attribution from the original verified entry even without staging. A → B → B repair retains original A, latest B, only final edit marked repair, unchanged after duplicate and reopen."}
  ]
}
```

## Scope additions requiring approval

`.agents/scripts/knowledge_return_correction.py` (CR-001) is already accepted in triage, included in the remediation approval request because `verify_lineage` drops historical mode. No further reader/schema or test files requested. The scoped pin fits the existing immutable boundary; see DEC-002. No ownership for unrelated inherited edits.

## Questions and limits

No blocking or non-blocking design questions. Explicit remediation approval still precedes work. Availability of exact-revision CI is an evidence dependency, not permission to publish. Ownerless native-binding fallback and out-of-unit remediation touching private paths are unproven reachability risks, not new accepted routes. Preserve uncertainty rather than infer ownership, overwrite or silently restore bytes.
