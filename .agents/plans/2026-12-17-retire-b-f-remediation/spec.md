# Retire B/F review remediation — approval scope

Resolve the six [confirmed findings](../../orchestration/runtime/wf-review-fix-retire-b-f-20261217-evidence/diff-review-1.raw-return.md) without releasing S. Preserve the [retirement design](../2026-12-16-retire-b-f/implementation-plan.md). As [attributed in sections B–C](../2026-12-16-retire-b-f/review-and-vp007-report.md), the native correction defect predates retirement, findings 2–5 concern the retirement delta, and fixture isolation is separate infrastructure work. The copying is established; its contribution to the hang is not.

```json
{
 "planning_trace_version":1,
 "requirements":[
  {"id":"REQ-001","finding":"RV-001","disposition":"change_required","acceptance":"A genuinely claimed live S correction publishes against its own immutable pair through terminal and applicable parent cleanup. Validate the original completed parent, frontier and lineage without consuming or overwriting them. Reject incomplete, mixed, stale, contradictory or foreign authority without ordinary fallback or correction delegation. Preserve ordinary S and idle planner behavior."},
  {"id":"REQ-002","finding":"RV-002","disposition":"verification_only","acceptance":"Real S signed infrastructure interruption releases only the execution reservation, retains dispatch spend and charges the replacement correctly. Prove negative cases, ordinary interruption accounting, historical replay and tamper refusal."},
  {"id":"REQ-003","finding":"RV-003","disposition":"verification_only","acceptance":"Exercise the real Node-to-Python S guard with durable claims, deterministic contention specifically at native publication, exact lifecycle and delegated writer receipts, replay and foreign rejection. Preserve independent unused-PRE retirement coverage."},
  {"id":"REQ-004","finding":"RV-004","disposition":"verification_only","acceptance":"Commit-enabled bare and populated retired pins block exactly like an unknown explicit profile before claim invocation, state change or evidence creation."},
  {"id":"REQ-005","finding":"RV-005","disposition":"change_required","acceptance":"Correct only the serialized plan-control sentence to tracked_plan/worktree_plan. Preserve every other byte, including the ignored-runtime exception and paused r4 work. Readers remain unchanged."},
  {"id":"REQ-006","finding":"RV-006","disposition":"verification_only","acceptance":"Both schema setups exclude source runtime evidence but retain definitions, generated policy/state/binding evidence and independent lifecycle captures. Demonstrate isolation with a temporary source-only sentinel."}
 ]
}
```

`verification_only` permits only the named tester edits, not production changes. Keep `S_PROFILE_WRITER_ENABLED` false outside isolated tests, B1–B4 and FLEX-v1 unsupported, Harness and unprofiled default unchanged. No retained-interface cleanup, `publish_flex_native` rename, JS protocol or production guard edits, schema or migration changes, OMP restart, S activation, old workflow VP-001 step 3 rerun, or edits to prior plans, local runtime evidence or unrelated work. No knowledge update unless a specific sentence becomes inaccurate; none identified. This standalone review has no knowledge enrollment or binding.

No blocking questions. Explicit remediation approval is still required before implementation or test changes.
