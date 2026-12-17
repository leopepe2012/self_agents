# Slice two — one publisher for dispatch and return

**Proposed, not approved.** Fresh unprofiled definition-6 delivery, `wf-feature-core-publisher-s2-20261217`. A workflow ID selects a record; it is not authority. Make the publisher's claim independently reject drift from the armed authority, and construct one provisional acceptance from the original dispatch without repeating settlement to assemble it. Only the existing state CAS makes either effective.

```json
{
  "planning_trace_version": 1,
  "requirements": [
    {"id":"REQ-001","disposition":"change_required","outcome":"Derive arm and claim authority from the same current approval, role paths, dispatch identity, intent provenance and effective workflow binding. Recalculate at claim; reject changed binding, authority, stage, scope, evidence or an already claimed boundary. Claim is one attempted dispatch, not proof of start."},
    {"id":"REQ-002","disposition":"change_required","outcome":"Resolve the exact claimed return once for provisional journal/index assembly, then independently revalidate after staging. Publish only the verified original index, resolution, receipt or review and boundary closure together. Reject wrong, stale or conflicting results; exact committed replay at the current revision acknowledges without writing or dispatching again."},
    {"id":"REQ-003","disposition":"regression_only","outcome":"Preserve existing native admission, nested worker containment, tester per-write checks, occupant exclusion and unresolved-writer holds. Neither a detached binding alone nor absence of a marker proves liveness or cessation."},
    {"id":"REQ-004","disposition":"regression_only","outcome":"Keep separate current PRE, final test and reviewer evidence, lifecycle, actual delta, scope and compile checks. Failed or stale evidence cannot authorize success or transition; prepared evidence is not acceptance."},
    {"id":"REQ-005","disposition":"unchanged","outcome":"Keep schema, commands, journal and retained readers, per-workflow arbitration, attempt limits and stage ownership. No operational full-history audit, optional diagnostics dependency, new cache, profile or publisher."}
  ]
}
```

## Limits and authority

Use the current runtime’s `artifacts.requirement_brief` and `artifacts.exploration_report` (retained JSON `text`), and its evidence directory’s `cooperative-design-source.md` §§2–3 and §5 consolidation only, subject to `design-provenance.json`. No approval, execution evidence or recovery rights from `wf-feature-core-publisher-20261217`; leave it untouched. Preserve the three existing dirty files at `planner-workspace-baseline.json` / `initial-baseline-identities.json` identities. Do not restore detached vetoes or change stale detached tests/documentation without separate prior scope approval.

No binding removal, takeover, recovery, new cross-workflow reservation, retry change, S activation, migration, direct state edits, live error workflows or hot reload. Dual-session replacement, missing-session handoff, unknown-writer recovery and launch-crash cutover are later work. No unresolved product questions. The [plan](implementation-plan.md), [tasks](tasks.md) and [verification](verification-plan.md) require separate user approval after plan checks.
