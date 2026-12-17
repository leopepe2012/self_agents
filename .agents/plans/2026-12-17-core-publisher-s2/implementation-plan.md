# Publisher consolidation — implementation plan

[Spec](spec.md) · [ordered tasks](tasks.md) · [verification contract](verification-plan.md). Proposal for one implementer, not mutation authority.

```json
{
  "planning_trace_version":1,
  "change_map":[
    {"id":"CHG-001","action":"modify","paths":[".agents/scripts/knowledge_core.py"],"requirement_refs":["REQ-001"],"symbols":["prepare","arm","claim_dispatch","dispatch_identity"],"intent":"Use one admission policy at derivation and claim; enforce the effective binding and exact role authority in the publisher, not just in the native caller."},
    {"id":"CHG-002","action":"modify","paths":[".agents/scripts/knowledge_core.py"],"requirement_refs":["REQ-002"],"symbols":["resolve","commit_resolution","finalize_return","verify_finalization_before_cas"],"intent":"Separate private projection assembly from fresh resolution; use the same current owner comparison at finalization fences without sharing their observations."},
    {"id":"CHG-003","action":"modify","paths":["docs/domain/harness/core-admission.md"],"requirement_refs":["REQ-001","REQ-002"],"intent":"Record the publisher authority boundary, binding drift refusal, provisional versus committed result and independent late fences; add relative plan history link. Leave unrelated detached text untouched."},
    {"id":"CHG-004","action":"inspect","paths":[],"requirement_refs":["REQ-003","REQ-004","REQ-005"],"targets":[".agents/scripts/knowledge_activation.py:_publish_update",".agents/scripts/knowledge_finalization.py:prepare/verify_committed/committed_status",".agents/scripts/knowledge_worktree.py:verify_identity/require_parent_idle",".agents/scripts/knowledge-core-task-guard.mjs:before/coreNestedReason/reserveCoreWriter/liveTester/guardWrite",".omp/extensions/nested-delegation-guard.mjs:tool_call/before_subagent_spawn",".agents/scripts/knowledge_stage_evidence.py:validate_tester_delivery/verify_review_report"],"intent":"Confirm unchanged integration points and independent actor/time checks; no new calls from hooks, no relaxation of native or settlement checks."}
  ]
}
```

## Decision: consolidate inside the existing operation handlers

`knowledge_activation._publish_update` already owns the state lock, expected raw digest, operation table, replay no-op and sole `replace_locked`. Keep that interface. Do not move authority to a preview, native marker, request field or new preflight receipt. The scope below is ordinary unprofiled v6; preserve profiled behavior, including correction, normalization and protected ingestion, and legacy direct commit semantics.

**Admission.** `prepare` and `claim_dispatch` independently reconstruct overlapping admission rules today; `check_live` compares provenance but only resolves the live binding itself for enrolled recovery. Share the role-scope predicate (tester verification lists only, implementer production lists only, including corresponding remediation lists, no duplicates or expansion; review has no mutation scope), provenance/owner comparison and common preflight/reservation, predecessor, schedule and writer-frontier rules. Keep stage-specific ordering, refusal classifications and evidence refs. Use `current_binding` for the actual effective owner, including unenrolled bound workflows; compare with `check_live` and, when armed, the pinned owner/provenance and applicable epoch. Missing or foreign binding cannot satisfy a bound owner; preserve existing null/null unbound fixture semantics, never create a binding.

Preview grants nothing. Under lock arm still re-prepares, checks fresh context, retained baseline/preflight or readiness, and exact boundary. Claim independently re-reads current context, stop fence, armed pointer, role/state/entry, dispatch and allocation, approval snapshot, slot/attempt history, unit and stage evidence, baseline or review readiness, tester token/plan and exact claim. Check effective authority against the armed record before returning the claim proposal. Do not rerun preparation on an outstanding boundary or grant parent-idle exemptions outside the existing claim path. The publisher rechecks the state preimage before replacement. Native selection, occupant, single task and marker, durable read-back before admission, actual start/terminal, delegated reservation and per-tool/session/path checks remain separate. A lost launch acknowledgement never releases the claim.

**Acceptance.** Today `finalize_return` resolves against a private candidate index, then `commit_resolution` resolves that same candidate again just to construct a fragment, before the independent post-staging resolve. Extract the fragment assembly from `commit_resolution`; for unprofiled journaled finalization only, feed it the same invocation’s already resolved proposal and same candidate, not a caller-supplied proof. Preserve the pre-index ordinary checker and the indexed resolve. Eliminate only the middle resolution (three full resolves become two on this path). Keep direct commit/review-commit fresh, including prepared-journal bypass refusal; do not expose a public skip flag. No reuse across requests, retries, profiles, locks or before-CAS checks. Keep the proposal immutable during assembly: derive receipt/journal-linked resolution separately. Retain context, receipt comparison, journal and resolution pointer verification, content-addressed snapshot reads, updated closed-lineage validation and post-assembly owner/lifecycle fence. Never cache `closed`, Git observations or file liveness.

After staging, `verify_finalization_before_cas` must still start from the freshly read original preimage, require exact claim, request, journal, original index cardinality and pinned evidence, reconstruct the candidate and **resolve anew**. Compare current return/ordinary evidence, actual Git delta, role scope, dependencies, tester delivery or review snapshot/report/cycle, receipt, resolution and journal/index projection. Recheck current provenance/binding/epoch, worktree identity, idle parent/delegated writer and terminal lifecycle. Keep the final expected-digest CAS. Rejection leaves canonical state untouched; immutable orphans are not authority. Only `committed_status` on exact verified linked lineage may acknowledge an already committed request. No transition, relaunch or second cycle increment.

## Preparation and capture

```yaml
preparation_targets: []
no_preparation_rationale: Existing publisher operations and disposable integration fixtures expose every PRE outcome without a scaffold or cleanup.
```

```yaml
knowledge_bootstrap: false
knowledge_targets:
  - capability: harness.core-admission
    doc: docs/domain/harness/core-admission.md
    operation: update
    capture_class: new_behavior
    tasks: [TASK-002]
knowledge_registry_changes: []
no_knowledge_rationale:
  - capability: harness.core-owner-recovery
    code: docs_still_accurate
    capture_class: legacy
    paths: [.agents/scripts/knowledge_core.py]
    note: The admission check consumes existing effective ownership without changing enrollment, transfer evidence, retirement or recovery.
```

Both source and verification paths already map to core admission. Use the ordered physical PRE reservations supplied to the orchestrator; only the designated implementation dispatch may discharge capture. No execution-unit projection. Keep intent comments at the safety seams. Roll out only at a settled, quiescent frontier; coordinate restart before installed reliance, never hot reload. Rollback only the approved delta after settling writers, preserving compatible readers, original baseline, records and evidence. Installed acceptance: **NOT RUN**.
