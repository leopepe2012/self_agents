# Knowledge intent binding

## Purpose

Bind approved capability obligations to the registry snapshot actually pinned at initialization, without silently accepting a registry that appeared later.

## Business rules and invariants

- Initial bind compares current registry bytes with `initial_registry_digest`, including null when the pinned registry was missing.
- A mismatch returns exit 1 and `registry_conflict`, with `expected_registry_digest`, `expected_registry_status`, `observed_registry_digest`, `observed_registry_status`, the exact `policy_snapshot` ref/digest, `path: docs/domain/index.md` and `recovery: successor_reapproval`.
- The failure writes no intent and never rewrites, re-pins or deletes the policy snapshot.
- For pinned harness plans, enabled v2 capability targets require an approved staging schedule. `activation-plan` reports `staging_schedule_required` when the targets are nonempty and scope-plan supplied no staging ref.
- Before harness arm, a pending preflight outside IMPLEMENTATION/REMEDIATION must name the designated writer or a reserved earlier dispatch; otherwise it refuses `pending_schedule_missing`. Unprofiled behavior is unchanged.

## Reasons and decisions

A newly appearing registry changes the approval input, even if the resulting rows look useful. Recovery needs a new workflow ID in an authorized linked worktree, fresh bootstrap, plan check and approval; the old pin is evidence, not mutable configuration. See DEC-004 and DEC-010 in the approved plan.

## Known pitfalls

Do not retry by changing the snapshot or treating a conflict as permission to register content. A diagnostic is not approval, a transition authorization or a no-start receipt.

## Entry points

- `.agents/scripts/check_knowledge_targets.py`: `bind_intent`, structured finding serialization.
- `.agents/scripts/knowledge_activation.py`: `plan_check` and binding publication.
- `.agents/scripts/knowledge_core.py`: pending admission preflight.
- `.agents/tests/test_check_knowledge_targets.py`: initial-bind conflict assertions.

## Not yet surveyed

Unrelated registry revisions, capability migrations and general knowledge capture semantics are not changed here. Harness schedule enforcement is staged while enrollment is off.

## Change history

- Added actionable immutable-pin conflict diagnostics and harness schedule prerequisites: [approved implementation plan](../../../.agents/plans/2026-12-01-harness-runtime-blockers/implementation-plan.md).
