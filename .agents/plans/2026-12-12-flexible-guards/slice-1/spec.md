# Slice 1 — Recover an undispatched tester cycle

[Approved design](../design.md), §§5.7, 6.1, 7 and 9 · [Implementation](implementation-plan.md) · [Tasks](tasks.md) · [Verification](verification-plan.md)

An open tester stage is a waiting token, not a dispatched child. On 06/12 a real blocked tester return resolved as failed; opening another cycle could not overcome an unreserved POST retry refusal. Supersession alone is not permission to dispatch. This slice separates stopping from proceeding. The historical incident is read-only; use disposable reproductions. Source: the requirement brief and exploration handoffs for `wf-feat-flexguard-s1-20261212`.

```json
{
  "planning_trace_version":1,
  "requirements":[
    {"id":"REQ-001","disposition":"change_required","acceptance":"AC-001: A newly eligible waiting PRE_IMPLEMENT_TESTING or TESTING cycle proven undispatched under lock can be abandoned and opened again with a fresh token in the same stage without BLOCKED or plan reapproval."},
    {"id":"REQ-002","disposition":"change_required","acceptance":"AC-002: Preserve prepared, armed, claimed, executing and uncertain work. Active or orphan execution evidence, a writer or a conflicting/prepared journal refuses abandonment and retains recovery authority."},
    {"id":"REQ-003","disposition":"change_required","acceptance":"AC-003: Preserve prior identity through supersession, reject late evidence, and permit explicit idle cancellation. No abandonment is a delivery, transition, acceptance, release or synthetic resolution."},
    {"id":"REQ-004","disposition":"change_required","acceptance":"AC-004: With unchanged plan, scope and verification plan, the new profile can actually dispatch POST after safe abandonment or a genuine failed tester return without reapproval. Changed inputs, success, rejection or recovery-only history cannot acquire the exception."},
    {"id":"REQ-005","disposition":"unchanged","acceptance":"AC-005: Neither abandonment, reopen, restart nor replay resets or adds attempts, reservations, testing cycles, review cycles or correction allowance."},
    {"id":"REQ-006","disposition":"change_required","acceptance":"AC-006: Only newly created explicitly eligible v6 deliveries gain this behavior. Existing unprofiled v6, Harness, B-family and pinned v5 retain their own semantics and remain readable without migration."},
    {"id":"REQ-007","disposition":"change_required","acceptance":"AC-007: The implementation decision table determines action, cost and replay from profile, stage, lifecycle and evidence, including crashes and races. Concurrent publications cannot invalidate a successful idle proof."},
    {"id":"REQ-008","disposition":"unchanged","acceptance":"AC-008: Result schemas, role return and handoff shapes, tester-only verification writes, implementer-only production writes and read-only review remain intact."}
  ]
}
```

**Chosen behavior.** An explicit `abandon` retires exactly one unconsumed open token. It leaves an idle frontier even if another open would fail. A new open never launders a disqualified predecessor into another attempt. Confirmed cancellation remains available at a settled frontier without a tester report; ordinary BLOCKED still requires its existing evidence. Unsafe or indeterminate states retain their existing recovery or isolation path, not an override.

**Excluded:** old-instance repair or reenrollment, advisor enforcement/certification, session detach, same-checkout reuse, new correction budgets, defer, ownership remediation, general writer retries and validator consolidation. No bypass of approval, independent testing, release or quarantine. No blocking plan questions.
