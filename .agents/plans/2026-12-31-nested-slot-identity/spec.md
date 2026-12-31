# Nested slot identity and production reservations

[Bug brief](../../orchestration/runtime/wf_bug_resolving-65fa784706e5e2a0b91d1609e40548a2-evidence/core-input-bug-brief-18f676b35b0c668c99eb95d4d0ef13e871af71628d45bf9cb1243afe3f9eb2d1.md), a2285d7. CR-004: a foreign event can activate a reservation, admit a third child or revoke support writes. CR-005: a free quota slot does not prove that a production reservation is gone. The live acceptance is additional to the brief.

```json
{"planning_trace_version":1,"requirements":[
  {"id":"REQ-001","disposition":"change_required","acceptance":"For explorers, read-only workers and support explorers, ignore a start or any recognized terminal that contradicts the known role, index or first matching start session. Preserve state, two-slot limit, active support bytes and write access."},
  {"id":"REQ-002","disposition":"change_required","acceptance":"After contradictions the true terminal finishes support if present and releases exactly one slot. Replay releases none."},
  {"id":"REQ-003","disposition":"change_required","acceptance":"Both parent-prefixed id and parentToolCallId must match. Omitted agent, index or sessionFile is not a contradiction for nonproduction children."},
  {"id":"REQ-004","disposition":"change_required","acceptance":"A matching nonproduction terminal without a start frees the reservation even if its session file does not exist. No exception."},
  {"id":"REQ-005","disposition":"regression_only","acceptance":"Keep existing synchronous failure reconciliation, including support cleanup and async and ambiguous result exclusions."},
  {"id":"REQ-006","disposition":"regression_only","acceptance":"Production remains core-controlled: retain unsettled started writers and release once on host settlement, including equivalent physical session paths."},
  {"id":"REQ-007","disposition":"change_required","acceptance":"Correct core-admission.md to distinguish quota, blocked child ID and durable reservation before and after start, including background failure and no retry after uncertainty."},
  {"id":"REQ-008","disposition":"change_required","acceptance":"Clarify item 3 of the nested contract: optional nonproduction fields may be absent but must not contradict known values."},
  {"id":"REQ-009","disposition":"verification_only","acceptance":"One real production worker under the managed implementer starts in its own root, passes a bash inspection, is denied an out-of-scope write and delivers only the approved admission text with integrated handback and matching parent bytes."}
]}
```

No change to production reservation or background failure policy, host, registry, dependencies or `.omp/config.yml` (preserve local edits). No open questions. [Design](implementation-plan.md) · [Tasks](tasks.md) · [Verification](verification-plan.md)
