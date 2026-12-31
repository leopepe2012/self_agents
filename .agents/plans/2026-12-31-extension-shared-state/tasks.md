# Guard delivery order

```json
{"planning_trace_version":1,"tasks":[
  {"id":"TASK-001","state":"PRE_IMPLEMENT_TESTING","role":"tester","dependencies":[],"requirement_refs":["REQ-001","REQ-002","REQ-003","REQ-004","REQ-005","REQ-006","REQ-007","REQ-008"],"paths":[".agents/tests/test_knowledge_core_task_guard.mjs"],"change_refs":[],"pre_obligation_refs":["PRE-O-001","PRE-O-002","PRE-O-003","PRE-O-004","PRE-O-005","PRE-O-006","PRE-O-007","PRE-O-008"],"verification_refs":[]},
  {"id":"TASK-002","state":"IMPLEMENTATION","role":"implementer","dependencies":["TASK-001"],"requirement_refs":["REQ-001","REQ-002","REQ-004","REQ-005","REQ-006","REQ-007","REQ-008","REQ-009"],"paths":[".omp/extensions/advisor-reconciliation-gate.mjs",".omp/extensions/enforce-agent-boundaries.mjs",".omp/extensions/nested-delegation-guard.mjs",".agents/scripts/knowledge-core-task-guard.mjs",".agents/domain/harness/core-admission.md",".agents/domain/index.md"],"change_refs":["CHG-001","CHG-002","CHG-003","CHG-004"],"pre_obligation_refs":[],"verification_refs":[]},
  {"id":"TASK-003","state":"TESTING","role":"tester","dependencies":["TASK-002"],"requirement_refs":["REQ-001","REQ-002","REQ-003","REQ-004","REQ-005","REQ-006","REQ-007","REQ-008","REQ-009","REQ-010"],"paths":[".agents/tests/test_knowledge_core_task_guard.mjs"],"change_refs":[],"pre_obligation_refs":[],"verification_refs":["VP-001","VP-002","VP-003","VP-004","VP-005","VP-006","VP-007","VP-008","VP-009"]},
  {"id":"TASK-004","state":"REMEDIATION","role":"implementer","dependencies":["TASK-002"],"requirement_refs":["REQ-001","REQ-004","REQ-005","REQ-006","REQ-007"],"paths":[".omp/extensions/advisor-reconciliation-gate.mjs",".omp/extensions/enforce-agent-boundaries.mjs",".omp/extensions/nested-delegation-guard.mjs",".agents/scripts/knowledge-core-task-guard.mjs",".agents/domain/harness/core-admission.md",".agents/domain/index.md"],"change_refs":["CHG-005","CHG-006"],"pre_obligation_refs":[],"verification_refs":[]}
]}
```

- [ ] TASK-001: After approval extend the core fixture. Run [PRE-001](verification-plan.md); retain both attributed reds. Stop on harness error.
- [ ] TASK-002: Deliver the [change map](implementation-plan.md) together with syntax and documentation evidence.
- [ ] TASK-003: Run selected cases fresh after implementation and each repair. Other suites are execute-only.
- [ ] TASK-004: For routed production findings, dispatch **all six listed paths**, edit only affected files, repeat TASK-002 evidence and return to fresh TASK-003 and review. Only runtime-validated debt or knowledge exceptions permit narrower dispatch. Tester owns test repairs.

Main owns routing and [installed acceptance](verification-plan.md#installed-acceptance-main-only).
