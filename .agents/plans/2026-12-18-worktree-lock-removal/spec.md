# Shared checkout and confirmed session takeover — spec

Goal: let independent workflows use the same checkout and let a new OMP main resume a stopped session's workflow without erasing unfinished edits. Sources: user-approved checkout, takeover, continuation and lock decisions; `knowledge_bootstrap.py:161-222`, `knowledge-core-task-guard.mjs:993-1055`, `knowledge_owner_recovery.py:482-709`, `knowledge_recovery_control.py:51-104` under `.agents/scripts/`. This is a shadow plan, not a runtime instance or permission to execute.

```json
{
 "planning_trace_version":1,
 "requirements":[
  {"id":"REQ-001","disposition":"change_required","acceptance":"Two distinct workflows can bootstrap and run in one primary or linked Git checkout under distinct sessions. No linked-worktree check, occupancy scan, occupant publication or retained-cancellation quarantine. Preserve the cancelled workflow's evidence and edits."},
  {"id":"REQ-002","disposition":"change_required","acceptance":"Stale, foreign, missing or malformed checkout occupant, lease or legacy identity files cannot veto replay, bind, task admission, writes, idle stop, recovery, release or advisor settlement. Leave those bytes alone. Route correction children by exact selected workflow and dispatch evidence, preserving write scope and nested-task denial. Retain per-workflow locks, marker guards, binding identity, terminal audit and historical digest checks."},
  {"id":"REQ-003","disposition":"change_required","acceptance":"On explicit knowledge_core_bind of an eligible live v6 workflow owned by another session, the actual interactive main gets exactly one confirmation naming the workflow and affirming the old session and all its children have stopped. Decline, cancellation, missing UI, subagent or checkpoint/enforce takeover refusal writes nothing. Fresh and same-owner binds remain prompt-free."},
  {"id":"REQ-004","disposition":"change_required","acceptance":"On yes, use the real requesting session identity, pin local authority from the immutable original binding if absent, retain one confirmed retirement and append one transfer. Verify signed/local history, original and effective owner and epoch on restart. Retired owners and children cannot use old authority. Close any active ordinary boundary/claim as interrupted, never success, then clean only exact stale parent and delegated-writer markers before selecting the new owner. Replays do not double-charge or transfer."},
  {"id":"REQ-005","disposition":"change_required","acceptance":"An interrupted mutation preserves the observed tree and records the exact baseline-relative delta without requiring restoration. The next authorized dispatch takes its own baseline from the current tree. Preserve aggregate approval, retry accounting and evidence history; the orchestrator chooses the next action. PRE remains spec-first only; final TESTING must verify the post-takeover tree."},
  {"id":"REQ-006","disposition":"change_required","acceptance":"The same confirmation recovers attributable stale workflow core-update and bootstrap locks using publication-guard and exact diagnostic checks. No force deletion of held, replaced, malformed, foreign or unverifiable controls. Never touch another workflow's locks."},
  {"id":"REQ-007","disposition":"change_required","acceptance":"Runtime, Harness, recovery and advisor contracts, capability guidance and the bind tool describe the same limits. Replace obsolete blocking tests and their Windows CI selectors without losing unrelated coverage or changing rollout policy."}
 ]
}
```

## Decisions and limits

- **DEC-001** Remove checkout ownership, not Git safety or one selected workflow per session. `HARNESS_ENROLLMENT_ENABLED` is already false; changing the flag would not remove cancellation and stale-file checks. Existing profile pins remain interpretable. Concurrent workflows can still edit the same file; no merge, isolation or attribution guarantee.
- **DEC-002** Extend bind rather than replace the binding or require prior console enrollment. Human confirmation is cooperative cessation evidence, not a signature, process kill or proof of liveness. Preserve separate signed and operator-console protocols. Refuse checkpoint/enforce takeover: the independent advisor ledger has no matching transfer under this decision.
- **DEC-003** Keep partial work rather than restore or accept it as delivery. No automatic dispatch, retry credit, scope expansion, approval, stage advance, release or test pass. Unrelated unresolved correction, stop, indexed-return, malformed-lineage and finalization holds keep their existing reconciliation rules.
- **DEC-004** Recover both exact lock names, not arbitrary files. Current bootstrap publishes via `state_lock` (the core-update path); the separate bootstrap filename is a legacy blocker, not evidence by itself. An unattributable legacy file stays in place and is reported, even after yes.

No open product decision. Operational risks: a falsely confirmed live child can still write, another workflow can invalidate evidence, and old binaries may not understand a new transfer. See [implementation plan](implementation-plan.md), [tasks](tasks.md) and [verification plan](verification-plan.md).
