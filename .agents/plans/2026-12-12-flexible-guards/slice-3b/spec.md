# Flexible guards 3b — sequential implementation units

[Design §§4, 5.3–5.4, 5.9, 6–8](../design.md) · [Brief](../../../orchestration/runtime/wf-feat-flexguard-s3b-20261214-evidence/handoffs/req-analyzer-s3b.md) · [Exploration](../../../orchestration/runtime/wf-feat-flexguard-s3b-20261214-evidence/handoffs/explorer-s3b.md) · [Implementation](implementation-plan.md) · [Tasks](tasks.md) · [Verification](verification-plan.md)

The user selected 3b now and deferred design §10. Design SHA-256: `4fe28ee896d410940415cdd9dc346487189dc68c2e96c4abeba54d509fdb1e3e`. The product change lets one IMPLEMENTATION entry dispatch several approved units in sequence. It relaxes order, not write authority. This delivery itself remains unprofiled definition 6.

```json
{
  "planning_trace_version":1,
  "requirements":[
    {"id":"REQ-001","disposition":"change_required","acceptance":"AC-001: Admit fresh checked S IMPLEMENTATION/implementer units with logical staging v2 or without staging when no capture is due. No other profiled lane gains units. Keep S_PROFILE_WRITER_ENABLED false and use isolated S fixtures only. No migration."},
    {"id":"REQ-002","disposition":"change_required","acceptance":"AC-002: After accepted A, untargeted B starts its own slot at attempt 1, initial, without correction, root or workflow spend. B corrections including correction children consume only B's slot and the applicable shared budgets. Root spend, checkpoint, no-progress window and workflow total (default 15) survive unit changes."},
    {"id":"REQ-003","disposition":"change_required","acceptance":"AC-003: A failed or accepted writer does not bar eligible earlier units. Require declared dependencies, exact scope, resolved claims and locks. Permit approved repair after genuine failed POST. Distinguish same-entry tester retry from production repair."},
    {"id":"REQ-004","disposition":"unchanged","acceptance":"AC-004: One writer at a time per checkout. Parent and delegated-writer locks, outstanding boundary, claim or review exclude a second writer. Retained history cannot legitimize overlap."},
    {"id":"REQ-005","disposition":"change_required","acceptance":"AC-005: One designated knowledge writer covers every target document and required registry path. No separate capture per unit. Exit requires all mandatory and dependency receipts, accepted writer, successful debt-free writer and latest result, fresh files and clean live preflight. With all gates met allow exit."},
    {"id":"REQ-006","disposition":"change_required","acceptance":"AC-006: Record original_unit, latest_edit_unit and ordered edits for every unit path from verified evidence. Use these for coverage, undo and repair authority, reconciliation and freshness. A edits P, transfers to B, B edits then repairs P after POST: A → B → B (repair), original A, latest B, including after reopen."},
    {"id":"REQ-007","disposition":"change_required","acceptance":"AC-007: Allow more than two mandatory owners. Each transfer needs an explicit dependency-ordered handover. Append each verified edit once, including repeat edits by the same unit. Duplicate delivery and replay are inert. Refuse altered, reordered or truncated history."},
    {"id":"REQ-008","disposition":"unchanged","acceptance":"AC-008: Dispatch paths equal the approved unit paths. Editor history grants no rights. Never hand over knowledge documents or registry paths."},
    {"id":"REQ-009","disposition":"regression_only","acceptance":"AC-009: Preserve existing assertions and readers: implicit-slot second-success refusal, unprofiled deadlines, transfer and repair bounds, F attempt-two ceiling, Harness and B1–B4 exclusions, pinned v5 and existing v6. Keep the unprofiled contract intact."},
    {"id":"REQ-010","disposition":"change_required","acceptance":"AC-010: Publish the deterministic S unit decision table in RUNTIME_CONTRACT, including authority, budget and replay for crashes, concurrent edits and duplicate requests. Demonstrate live and retained behavior in isolation and require relevant same-revision CI before release."}
  ]
}
```

## Confirm at plan review

These are proposed defaults, not prior approvals. A different answer changes the affected gates and their verification before implementation.

- **A-1:** Extend `knowledge-core/flex-v2` (S), not a third identity. S already has slot budgets and remains held.
- **A-2:** Keep explicit `allow_dependency_revalidation` for staged/shared POST repair. Generalize the transfer chain, not the conditions for a zero-delta return.
- **A-3:** Later units still need an accepted writer, even without a dependency on it. Only earlier implementation units lose the deadline.
- **G-1:** After writer acceptance, earlier work must leave no knowledge debt. Stop and ask on violation, never BLOCKED. Offer an applicable grant, redirect, replan or cancellation. None waives evidence or unlocks the accepted slot.
- **G-2:** Extend the S operating table in RUNTIME_CONTRACT. Cross-reference it from the planning rules.

**A-4:** The implementer chooses wire names and versions per §8. The observable identities, evidence and decisions above are fixed. No other product question remains.

**Limits:** No §10 fixes, slices 4/4b/5, automatic undo, new harness, role/return schema changes, review-limit change, parallel writing, retrofit, installation or rollout. Preserve user bytes including `.omp/config.yml`. Never invent evidence, reset spend or accept stale provenance.
