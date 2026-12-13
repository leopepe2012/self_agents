# Slice 1 fix — refuse retained arms and prove bounded redispatch

[Implementation](implementation-plan.md) · [Tasks](tasks.md) · [Verification](verification-plan.md) · [Source spec](../slice-1/spec.md) · [Design §§5.7, 6.1, 7, 9](../design.md)

Targeted revision (`reusable_with_targeted_revisions`) for `wf-bug-flexguard-s1r4-20261212`. Start from the **current worktree**, including accepted `s-impl-001` and all retained tester/user changes, not clean HEAD. Anchor: [planner baseline](../../../orchestration/runtime/wf-bug-flexguard-s1r4-20261212-evidence/planner-baseline.json), HEAD `3796c812bde44083a0408ff9379be29b3920eef1`. Preserve the cancelled predecessor, incident and supplied package read-only. See the [brief](../../../orchestration/runtime/wf-bug-flexguard-s1r4-20261212-evidence/handoffs/bug-brief.md), [impact report](../../../orchestration/runtime/wf-bug-flexguard-s1r4-20261212-evidence/handoffs/impact-root-cause.md), [predecessor results](../../../orchestration/runtime/wf-feat-flexguard-s1r-20261212-evidence/test-report.json) and [handoff](../../../orchestration/runtime/wf-feat-flexguard-s1r-20261212-evidence/handoffs/successor-handoff.md).

These are package-local IDs. Each REQ/AC and VP numbered 001–008 retains the same-numbered slice-1 outcome; dispositions describe **this repair**, not original feature construction. VP-009 supplies the missing retained branch of source VP-004.

```json
{
  "planning_trace_version":1,
  "requirements":[
    {"id":"REQ-001","disposition":"regression_only","acceptance":"AC-001: An eligible unused waiting F PRE or TESTING token proven idle under lock may be abandoned and reopened with a fresh token in the same stage without BLOCKED or reapproval."},
    {"id":"REQ-002","disposition":"change_required","acceptance":"AC-002: Preserve armed, claimed, executing, prepared-journal and uncertain authority. Refuse orphan arm-shaped evidence regardless of name or current pointer, without blocking a bare read-only proposal or uniquely verified closed history."},
    {"id":"REQ-003","disposition":"change_required","acceptance":"AC-003: Preserve identity, refuse late evidence and unsafe idle stop; allow confirmed idle cancellation. Abandonment is not delivery, transition, acceptance, release or resolution."},
    {"id":"REQ-004","disposition":"change_required","acceptance":"AC-004: Conditional repair only on demonstrated production failure. With unchanged scope, plan, approval and verification identity, dispatch F POST after safe abandonment or genuine qualified failure, including both together. Success, rejection, recovery-only history and drift never qualify."},
    {"id":"REQ-005","disposition":"unchanged","acceptance":"AC-005: Abandon, reopen, restart and replay never add or reset attempts, reservations, testing or review cycles or corrections. T2 stays attempt 2 and T3 refuses."},
    {"id":"REQ-006","disposition":"regression_only","acceptance":"AC-006: Only newly created explicitly eligible v6 deliveries gain F. Unprofiled v6, Harness, B-family and pinned v5 keep their semantics without migration."},
    {"id":"REQ-007","disposition":"change_required","acceptance":"AC-007: Preserve the slice-1 decision table for cost, refusal and replay under crashes and races. Shared idle proof and historical validation must not admit uncertain authority."},
    {"id":"REQ-008","disposition":"unchanged","acceptance":"AC-008: Preserve schemas, role returns, handoffs, tester-only verification writes, implementer-only production writes and read-only review."}
  ]
}
```

**Defect dispositions.** VP-003 (AC-002/003/007) is confirmed: shared idle evaluation admitted a retained unclaimed mutation boundary and abandon changed state. Unsafe cancellation itself was not observed. VP-004 (AC-004/005/007) reported `Retired input snapshot identity differs`; the lost experiment was not reproduced by two shorter POST probes. Ordering is a hypothesis, not authorization to edit. Require a retained full lifecycle before deciding whether production needs the second change.

**Limits.** Restore [source decisions](../slice-1/implementation-plan.md) only. No profile retrofit, writer retry, budget, reservation, correction, defer, detach, same-checkout reuse, advisor change, owner remediation, routing workaround, validator consolidation or installed certification. Do not bypass approval, independent verification, release or isolation. No blocking plan questions.
