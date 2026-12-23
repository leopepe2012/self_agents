# Remaining CI failures — proposed fix

Baseline `a4aaec8`; keep the cancelled predecessor's commits. The bug brief, exploration, scratch proof, main assessment and local red list identify stale tests, not grounds to weaken production. Approve the nine-file scope in [tasks](tasks.md), including CR-015, cache and both context suites beyond the original five, and the delivery split below before work starts.

```json
{"planning_trace_version":1,"requirements":[
  {"id":"REQ-001","disposition":"verification_only","acceptance":"Bootstrap publishes from ignored Git evidence, pending plans reject unrelated legal transitions, and host cancellation survives terminal-lock recovery with all negative controls intact."},
  {"id":"REQ-002","disposition":"verification_only","acceptance":"Valid Phase 2 inventory distinguishes each live control from historical warnings in CR-010/015. Tester open appends exactly one publication without unrelated changes."},
  {"id":"REQ-003","disposition":"verification_only","acceptance":"The Windows real-orphan probe preserves immutable claim evidence and matches the exited host's child in at least five independent p1-v004 runs."},
  {"id":"REQ-004","disposition":"verification_only","acceptance":"The real cache and context validators run in complete temporary fixtures, retaining failure, invalidation and malformed-input checks."},
  {"id":"REQ-005","disposition":"verification_only","acceptance":"Every changed suite and in-scope red CI command passes locally on the final revision; no production delta, suppressed failures or lost controls."}
]}
```

Independent whole-branch review is a separate completion gate. Full remote CI remains required for delivery, not local workflow completion. No CI/profile, production, contract, retry, `.omp/config.yml`, old handoff or Windows-only pre_partition fixes (three failures; Ubuntu-only CI steps).

**Separate user decisions, not changes here:** OQ-1 retain specific reasons on malformed attempts in addition to failing closed? OQ-2 align v6 missing `projection_version` with legacy envelope/control-only treatment (`RUNTIME_RECOVERY_CORRECTION.md:233–235` vs `knowledge_runtime.py:164–169`), or revise the contract? False settlement is unproven. OQ-3 document Git as a bootstrap publication prerequisite? OQ-4 require degraded `inspect` rather than error for damage pinned only by older publications? Any expansion needs new approval.
