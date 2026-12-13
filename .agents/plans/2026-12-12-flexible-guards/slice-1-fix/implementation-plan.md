# Flexible guards slice 1 fix implementation plan

**Goal:** close the F idle-proof hole and repair retry identity only if reproduced. **Architecture:** retain the shared locked frontier and existing retirement chain. **Stack:** Python stdlib; existing Node publication guard unchanged. [Spec](spec.md) · [Source decisions](../slice-1/implementation-plan.md) · [Tasks](tasks.md) · [Verification](verification-plan.md)

## Change map

```json
{
  "planning_trace_version":1,
  "change_map":[
    {"id":"CHG-001","action":"modify","requirement_refs":["REQ-002","REQ-003","REQ-007"],"paths":[".agents/scripts/knowledge_recovery.py"],"intent":"Repair flex_idle_evidence classification at the shared settled frontier; refuse unlinked arm authority while admitting proposals and exact closed history."},
    {"id":"CHG-002","action":"modify","requirement_refs":["REQ-004","REQ-007"],"paths":[".agents/scripts/tester_stage.py"],"intent":"Conditional only: if retained PRE proves a production retirement identity defect here, align abandon_candidate publication and validate_abandonments replay without relaxing integrity. Otherwise leave this file unchanged and report why."}
  ]
}
```

The supplied feature construction is already present. These changes narrow source CHG-003/004; do not repeat CHG-001/002/005. Preserve DEC-001 creation identity and the full DEC-002/003/004 contract, including its first-refusal ordering. No other writable production surface: `knowledge_delivery_revision.py`, `knowledge_core.py`, `knowledge_transition.py`, candidate readers, native writers, contracts, configuration and domain docs are consumers or context only. Escalate evidence requiring broader scope for revision before mutation.

### Shared idle safety (source DEC-002/004)

`flex_idle_evidence` (1312–1424) already scans the workflow's checked evidence tree and validates closed resolutions. Its contract branches miss `knowledge-core-boundary/v1` under arbitrary names. Fix that scan, not individual CLI or cancellation callers. `knowledge_core.prepare` returns a bare mutation boundary with separate preflight/baseline values; `arm` attaches retained `preflight` and `baseline` pointers to the boundary. Treat embedded arm pins as authority, not a read-only proposal. Partial, malformed or contradictory arm pins are uncertainty, not a proposal. Standalone proposal inputs are not dispatch evidence.

Use the exact resolution boundary ref and SHA from verified `closed` history to account for historical arms, including valid closed no-start records. Require unique matching immutable bytes and existing workflow, profile, claim and lifecycle checks as applicable. An alias, duplicate, mismatch or unaccounted arm blocks even without a current pointer, claim, journal or reserved filename. Keep the independent canonical `journal_ref` and `verify_committed` checks: only uniquely matched committed historical journals are exempt; preserve valid non-journal history. Do not infer settlement from a digest alone, a report, telemetry or a missing file.

Keep this under existing publication fencing and locked revalidation, excluding only the exact own lock. `settled_frontier` must give the same refusal to fresh or repeated abandon, cancellation and operational stop. No replacement, cleanup, success metric, synthetic result or charge on refusal. Retain the existing finalize, lock reconciliation, no-start, interruption, partial recovery or isolation exits. An idle unused token still retires once in one CAS, lost acknowledgment is idempotent, and stale authority cannot consume its replacement.

### Conditional identity repair (source DEC-002/003/004)

Use the retained PRE comparison at publication, reload and the next context/arm. Short normal and reversed-order probes reached context; they did not exercise failed-T1 replay. A green complete path means **no tester_stage.py edit**. Fixture defects belong to tester. Incomplete evidence or a different failure requires classification and routing before implementation, not a speculative fix.

`abandon_candidate` (731–736) and `validate_abandonments` (682–688) flatten plan and inputs into an ordered original/snapshot list. If proven that nested mapping serialization alone breaks equality, derive the same deterministic traversal at both ends locally, preserving plan/input separation, sequence order, multiplicity and exact pair association. Preserve verifiable existing rows at their authentic retained order; do not rewrite history, accept arbitrary permutations, use unordered set equality or suppress an exception. If a different local defect is established, correct only its demonstrated publication/validation divergence under these same invariants; return for revision if supporting it needs a new format or wider surface.

Require exact original and derived snapshot refs, digests and retained bytes, token uniqueness, prior-row digest, history/boundary prefix, chain head and original authority at every live and historical reader. Retain candidate, core context and recovery parity. No broad changes to shared flattening. Only a genuine failed ordinary tester after the accepted designated writer with unchanged approved identity may use unused unreserved attempt 2 in the same slot/cycle. A waiting abandonment neither grants eligibility nor consumes an attempt. No pending POST, third attempt, PRE exception or changed old-lane semantics.

## Delivery controls

```yaml
preparation_targets: []
no_preparation_rationale: Existing F lifecycle fixtures and production CLI and replay entry points are executable before repair; no scaffold or prior reconciliation is needed.
```

```yaml
knowledge_bootstrap: false
knowledge_targets: []
knowledge_registry_changes: []
no_knowledge_rationale:
  - capability: harness.core-admission
    code: docs_still_accurate
    capture_class: legacy
    paths: [.agents/scripts/knowledge_recovery.py, .agents/scripts/tester_stage.py, .agents/tests/test_knowledge_candidate_integration.py]
    note: Core admission already refuses uncertain work and orphan arms and preserves verified closed journals, exact retirement snapshots and approval-stable failed POST retry without reset. This restores and exercises those rules.
  - capability: harness.core-owner-recovery
    code: docs_still_accurate
    capture_class: legacy
    paths: [.agents/scripts/knowledge_recovery.py]
    note: Owner recovery already requires original binding, retained lineage and exact cleanup after committed transfer. The shared file changes F idle classification only, not owner audit or transfer authority.
```

The [registry](../../../../docs/domain/index.md), [admission](../../../../docs/domain/harness/core-admission.md) and [owner recovery](../../../../docs/domain/harness/core-owner-recovery.md) cover the exact scope. No new durable rule, registry operation, knowledge writer schedule or unit split. Bind this successor's four Markdown files as separate worktree plan controls, never delivery paths. Use the unprofiled v6 workflow with fresh approval and aggregate baseline, not predecessor receipts or F self-enrollment.

**Rollout and rollback.** Keep fresh F creation on hold pending coordinated reader/fence deployment, writer quiescence and OMP restart at a settled frontier. Local verification cannot certify installed behavior. On regression stop new creation, preserve all bytes and retain compatible readers and writers through drain and release or quarantine. Never strip identity or delete orphan evidence.
