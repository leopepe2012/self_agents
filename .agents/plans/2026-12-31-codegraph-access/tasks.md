# CodeGraph access delivery order

```json
{"planning_trace_version":1,"tasks":[
  {"id":"TASK-001","state":"PRE_IMPLEMENT_TESTING","role":"tester","dependencies":[],"requirement_refs":["REQ-001","REQ-002","REQ-003","REQ-004","REQ-005","REQ-006","REQ-007"],"paths":[".agents/tests/test_knowledge_core_task_guard.mjs",".omp/extensions/enforce-agent-boundaries.test.mjs"],"change_refs":[],"pre_obligation_refs":["PRE-O-001","PRE-O-002","PRE-O-003","PRE-O-004","PRE-O-005","PRE-O-006","PRE-O-007"],"verification_refs":[]},
  {"id":"TASK-002","state":"IMPLEMENTATION","role":"implementer","dependencies":["TASK-001"],"requirement_refs":["REQ-001","REQ-002","REQ-003","REQ-004","REQ-005","REQ-006","REQ-007"],"paths":[".agents/scripts/knowledge-scope-guard.mjs",".agents/scripts/knowledge-core-task-guard.mjs",".omp/extensions/enforce-agent-boundaries.mjs",".agents/orchestration/contracts/RUNTIME_CONTRACT.md",".agents/agent_instructions/implementer.md",".agents/domain/harness/core-admission.md",".agents/domain/index.md"],"change_refs":["CHG-001","CHG-002","CHG-003","CHG-004"],"pre_obligation_refs":[],"verification_refs":[]},
  {"id":"TASK-003","state":"TESTING","role":"tester","dependencies":["TASK-002"],"requirement_refs":["REQ-001","REQ-002","REQ-003","REQ-004","REQ-005","REQ-006","REQ-007"],"paths":[".agents/tests/test_knowledge_core_task_guard.mjs",".omp/extensions/enforce-agent-boundaries.test.mjs"],"change_refs":[],"pre_obligation_refs":[],"verification_refs":["VP-001","VP-002","VP-003","VP-004","VP-005","VP-006","VP-007","VP-008"]}
]}
```

- [ ] TASK-001: After approval extend the existing tests and run only [PRE-001](verification-plan.md). Report missing behavior separately from passing controls.
- [ ] TASK-002: Apply the [change map](implementation-plan.md) as one unit. Reconcile both hooks, inspect preserved policies, align the contract, implementer sync instructions and knowledge, and return syntax and documentation evidence.
- [ ] TASK-003: Run the [final checks](verification-plan.md) fresh. Compare contract and knowledge to the spec. Record commands, verdicts and gaps. The nested guard suite is execute-only.
