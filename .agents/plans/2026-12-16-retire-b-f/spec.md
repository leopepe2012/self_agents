# Retire B and F without enabling S

Workflow 1 of 2. Source: the orchestrator's R1–R7 requirement brief and [supplied inventory](inventory.md). Numbers below preserve that order. The goal is to remove five runtime identities, not the capabilities that happen to bear their names. Approval of this package is not release authorization.

```json
{
  "planning_trace_version": 1,
  "requirements": [
    {"id":"REQ-001","disposition":"change_required","acceptance":"Preserve S protected indexing, immutable delivery/rejection, v2 retry reservations, pins, grants and replay, open/abandonment with publication fencing, signed recovery, corrections and effective gates. Use one S predicate. Preserve Harness and unprofiled definition-6 behavior."},
    {"id":"REQ-002","disposition":"change_required","acceptance":"Remove knowledge-core/b1-v1, knowledge-core/b2-v1, knowledge-core/b3-v1, knowledge-core/b4-v1 and knowledge-core/flex-v1 as supported identities in Python, JS, schema and tests. Their explicit values follow ordinary unsupported-profile refusal. No B writers, planner-window authority, B retry v1 or F ordinal rule remain."},
    {"id":"REQ-003","disposition":"change_required","acceptance":"One required S runtime appendix replaces B and FLEX. Guide, contracts, all three delivery models, validator, cold-read scenario and affected capability knowledge agree. No dead links or lost shared rules."},
    {"id":"REQ-004","disposition":"unchanged","acceptance":"S_PROFILE_WRITER_ENABLED remains False. Only the exact pristine S fragment before first bind with isolated writer on and active v6 can select S. No implicit S selection, retrofit, switch conflict, migration, downgrade or repin."},
    {"id":"REQ-005","disposition":"change_required","acceptance":"Record the OMP restart prerequisite for native reliance on the changed guard in rollout guidance and final reporting. No restart or activation here."},
    {"id":"REQ-006","disposition":"verification_only","acceptance":"Three separately reversible groups: tester fixture migration, implementer runtime cutover, implementer contracts/knowledge. Green surviving behavior at each boundary; only identified new acceptance assertions may be expected-red before their owning change."},
    {"id":"REQ-007","disposition":"verification_only","acceptance":"Four trace-v1 artifacts, classified mixed branches, exact ownership, runnable verification, preparation and knowledge decisions, and both PRE reservations before the writer. Stop for PLAN_REVIEW before delivery changes."}
  ]
}
```

The only explicit surviving pins are S (`knowledge-core/flex-v2`) and Harness (`knowledge-core/harness-v1`); omitted profile means default, not an unknown value. Archived retired pins become unsupported: preserve their evidence, never convert them. Existing v5/pilot and native exclusions, advisor policy, workflow topology, budgets and config values are not redesign targets. No automatic reader migration or installed-runtime acceptance claim.

Use current workspace bytes, including prior edited and untracked contracts, tests and registry, as the rollback baseline. Do not disturb other workflow state, correct the unrelated planning/runtime contradiction, commit, or start workflow 2. The orchestrator alone checks scope/activation and asks for approval. No unresolved design questions. See [plan](implementation-plan.md), [owners](tasks.md) and [proof](verification-plan.md).
