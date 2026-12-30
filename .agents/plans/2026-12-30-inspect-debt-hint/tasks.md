# Delivery order

```json
{"planning_trace_version":1,"tasks":[
  {"id":"TASK-001","state":"PRE_IMPLEMENT_TESTING","role":"tester","dependencies":[],"requirement_refs":["REQ-001"],"paths":[".agents/tests/test_knowledge_recovery.py"],"change_refs":[],"pre_obligation_refs":["PRE-O-001","PRE-O-002"],"verification_refs":[]},
  {"id":"TASK-002","state":"IMPLEMENTATION","role":"implementer","dependencies":["TASK-001"],"requirement_refs":["REQ-001"],"paths":[".agents/scripts/knowledge_operations.py",".agents/orchestration/contracts/RUNTIME_CONTRACT.md",".agents/orchestration/contracts/RUNTIME_RECOVERY_CORRECTION.md",".agents/domain/harness/core-owner-recovery.md"],"change_refs":["CHG-001"],"pre_obligation_refs":[],"verification_refs":[]},
  {"id":"TASK-003","state":"TESTING","role":"tester","dependencies":["TASK-002"],"requirement_refs":["REQ-001"],"paths":[".agents/tests/test_knowledge_recovery.py"],"change_refs":[],"pre_obligation_refs":[],"verification_refs":["VP-001","VP-002"]}
]}
```

- [ ] TASK-001: Extend existing assertions only; run the [single PRE selector](verification-plan.md) and record the baseline.
- [ ] TASK-002: Deliver [CHG-001](implementation-plan.md) including the history link, review the delta and provide compile evidence.
- [ ] TASK-003: Run the selected checks fresh after compile; report outcomes and any gaps, not PRE or implementer results.
