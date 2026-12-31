# Nested slot delivery order

```json
{"planning_trace_version":1,"tasks":[
  {"id":"TASK-001","state":"PRE_IMPLEMENT_TESTING","role":"tester","dependencies":[],"requirement_refs":["REQ-001","REQ-002","REQ-003","REQ-004","REQ-006","REQ-007","REQ-008"],"paths":[".omp/extensions/nested-delegation-guard.test.mjs"],"change_refs":[],"pre_obligation_refs":["PRE-O-001","PRE-O-002","PRE-O-003","PRE-O-004"],"verification_refs":[]},
  {"id":"TASK-002","state":"IMPLEMENTATION","role":"implementer","dependencies":["TASK-001"],"requirement_refs":["REQ-001","REQ-002","REQ-003","REQ-004","REQ-005","REQ-006","REQ-007","REQ-008","REQ-009"],"paths":[".omp/extensions/nested-delegation-guard.mjs",".agents/orchestration/contracts/NESTED_DELEGATION_CONTRACT.md",".agents/domain/harness/core-admission.md"],"change_refs":["CHG-001","CHG-002","CHG-003"],"pre_obligation_refs":[],"verification_refs":[]},
  {"id":"TASK-003","state":"TESTING","role":"tester","dependencies":["TASK-002"],"requirement_refs":["REQ-001","REQ-002","REQ-003","REQ-004","REQ-005","REQ-006","REQ-007","REQ-008","REQ-009"],"paths":[".omp/extensions/nested-delegation-guard.test.mjs"],"change_refs":[],"pre_obligation_refs":[],"verification_refs":["VP-001","VP-002","VP-003","VP-004","VP-005","VP-006"]},
  {"id":"TASK-004","state":"REMEDIATION","role":"implementer","dependencies":["TASK-002"],"requirement_refs":["REQ-001","REQ-002","REQ-003","REQ-004","REQ-005","REQ-006","REQ-007","REQ-008","REQ-009"],"paths":[".omp/extensions/nested-delegation-guard.mjs",".agents/orchestration/contracts/NESTED_DELEGATION_CONTRACT.md",".agents/domain/harness/core-admission.md"],"change_refs":["CHG-004"],"pre_obligation_refs":[],"verification_refs":[]}
]}
```

- [ ] TASK-001: Extend only the nested suite; record [PRE-001](verification-plan.md) outcomes separately.
- [ ] TASK-002: Deliver the [three changes](implementation-plan.md), including one managed production worker, receipt, syntax and documentation evidence. Main decides any live failure.
- [ ] TASK-003: Run fresh final checks; reconcile live evidence with the candidate. All other suites are execute-only.
- [ ] TASK-004: Only for routed findings, dispatch the same three paths, repair affected production content only, repeat compile and documentation handoff, then fresh TASK-003 and review. No automatic repeat delegation. Tester owns test repairs.
