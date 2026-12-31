# Shared guard state in OMP

Restore the two approved worker paths without broadening access. REQ-001 through REQ-010 correspond in order to R1–R10 in the [bug brief](../../orchestration/runtime/wf_bug_resolving-9b44b2f3818669ef4f9a689c08659706-evidence/core-input-bug-brief-29f960c064a3bb79bff28c4b9b5846c39341ac8e52672513ea20345d2786f116.md). The [diagnosis](../../orchestration/runtime/wf_bug_resolving-9b44b2f3818669ef4f9a689c08659706-evidence/core-input-main-diagnosis-161057fb26b936e6b542c808c128203a02ec945c1e805c200a6d76d044fb56f6.md) records a live external refusal; the production delegation failure was reproduced in Node, not observed live.

```json
{"planning_trace_version":1,"requirements":[
  {"id":"REQ-001","disposition":"change_required","acceptance":"A started, live, pinned depth-one external worker passes the approved literal CodeGraph bash forms, including help, unchanged through all configured hooks regardless of entry order."},
  {"id":"REQ-002","disposition":"regression_only","acceptance":"Keep the entire scoped admission contract and refusal meanings. Reject pipes, compounds, other executables and invalid arguments, and deny the bash exception to unpinned, nested and completed workers. Preserve bridge priority, direct MCP policy, messages, target checks and core-only inventory revalidation."},
  {"id":"REQ-003","disposition":"verification_only","acceptance":"Separate, transitively tagged entry graphs reproduce both original failures on 7f50cfa: static worker bash refusal after core allow and nested spawn refusal at unavailable host lookup. No fixture or loader failure counts."},
  {"id":"REQ-004","disposition":"change_required","acceptance":"An approved managed implementer's production worker reserves exactly once, sees its own root at prompt start, runs permitted bash there, edits the approved path there and returns an integrated handback to the parent."},
  {"id":"REQ-005","disposition":"change_required","acceptance":"Both core and nested checks independently refuse production bash outside the dispatched workspace and edits outside the workspace or exact approved paths. Keep worker inspection and compile limits."},
  {"id":"REQ-006","disposition":"change_required","acceptance":"Match live attachment, physical root, role, depth, parent, child, native session, call and index as applicable. No grant before start, while closing, after terminal, channel loss, shutdown or reload, or without shared authority. Foreign events cannot grant or settle. Without a local suite each remaining entry enforces its original policy."},
  {"id":"REQ-007","disposition":"change_required","acceptance":"The authenticated request, capability, general proxy, private maps and mutable authority never cross the gate graph. Keep the host protocol and native evidence requirements unchanged."},
  {"id":"REQ-008","disposition":"regression_only","acceptance":"Read-only nested worker and explorer still spawn, inspect, use existing direct read-only tools and complete; writes remain blocked. Preserve allocated explorer support rules."},
  {"id":"REQ-009","disposition":"unchanged","acceptance":"Leave .omp/config.yml byte-for-byte as found, including local edits. No changed extension list, dependency, host server, workflow schema or access rule."},
  {"id":"REQ-010","disposition":"verification_only","acceptance":"A separate implementer REMEDIATION owner covers the whole production scope. Do not claim installed success until main records a real external worker's successful lookup and refusal controls after restart."}
]}
```

Keep [scoped admission](../../orchestration/contracts/RUNTIME_CONTRACT.md#omp-scoped-admission) and the [host contract](../../orchestration/contracts/RUNTIME_CONTRACT.md#host-adapter-contract). Preserve uncertain work for inspection; never retry a lost launch. No new permissions, cross-thread transport or native extension sandbox.

No blocking questions. [Design](implementation-plan.md) · [Owners](tasks.md) · [Verification](verification-plan.md)
