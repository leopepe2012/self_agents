# Delivery order

```json
{"planning_trace_version":1,"tasks":[
  {"id":"TASK-001","state":"PRE_IMPLEMENT_TESTING","role":"tester","dependencies":[],"requirement_refs":["REQ-001","REQ-002","REQ-003"],"paths":[".agents/tests/test_knowledge_core_task_guard.mjs"],"change_refs":[],"pre_obligation_refs":["PRE-O-001","PRE-O-002","PRE-O-003"],"verification_refs":[]},
  {"id":"TASK-002","state":"IMPLEMENTATION","role":"implementer","dependencies":["TASK-001"],"requirement_refs":["REQ-001","REQ-002","REQ-003"],"paths":[".agents/scripts/knowledge-scope-guard.mjs",".agents/orchestration/contracts/RUNTIME_CONTRACT.md"],"change_refs":["CHG-001","CHG-002","CHG-003"],"pre_obligation_refs":[],"verification_refs":[]},
  {"id":"TASK-003","state":"TESTING","role":"tester","dependencies":["TASK-002"],"requirement_refs":["REQ-001","REQ-002","REQ-003"],"paths":[".agents/tests/test_knowledge_core_task_guard.mjs"],"change_refs":[],"pre_obligation_refs":[],"verification_refs":["VP-001","VP-002","VP-003","VP-004"]}
]}
```

- [ ] TASK-001: After approval, extend the p2-v016 fixture, admission cases and refusal table. Run [PRE-001](verification-plan.md) and record failures and controls separately.
- [ ] TASK-002: Apply the [change map](implementation-plan.md) in one unit. Report syntax and documentation evidence.
- [ ] TASK-003: Run the [final checks](verification-plan.md) fresh. Record actual cases, command results and gaps.
