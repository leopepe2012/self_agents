# Delivery tasks

Proposed scopes only. [Requirements](spec.md) trace through the [changes](implementation-plan.md) and [verification obligations](verification-plan.md). Parent controls approvals, transitions and evidence. No preparation task.

```json
{
  "planning_trace_version": 1,
  "tasks": [
    {"id":"TASK-001","state":"PRE_IMPLEMENT_TESTING","role":"tester","paths":[".agents/tests/test_knowledge_emergency_status.py"],"change_refs":[],"verification_refs":[],"pre_obligation_refs":["PRE-O-001","PRE-O-002","PRE-O-003"],"requirement_refs":["REQ-001","REQ-002","REQ-003"],"dependencies":[]},
    {"id":"TASK-002","state":"IMPLEMENTATION","role":"implementer","paths":[".agents/scripts/knowledge_emergency_status.py","docs/domain/harness/core-owner-recovery.md","docs/domain/index.md"],"change_refs":["CHG-001","CHG-002"],"verification_refs":[],"pre_obligation_refs":[],"requirement_refs":["REQ-001","REQ-002","REQ-003"],"dependencies":["TASK-001"]},
    {"id":"TASK-003","state":"TESTING","role":"tester","paths":[".agents/tests/test_knowledge_emergency_status.py"],"change_refs":[],"verification_refs":["VP-001","VP-002","VP-003","VP-004"],"pre_obligation_refs":[],"requirement_refs":["REQ-001","REQ-002","REQ-003","REQ-004"],"dependencies":["TASK-002"]}
  ]
}
```

- [ ] **TASK-001** — After approval and admission, create one isolated unittest module, resolve exact executable method IDs and record the real baseline outcomes. Distinguish expected missing entry point from fixture failures. No scaffold or existing test edits.
- [ ] **TASK-002** — After baseline acceptance, deliver the CLI and durable capture together. Review the bounded delta, validate Python compilation without leaving artifacts, report documentation/comment coverage and reconcile knowledge before exit. Do not change the existing rich path or baseline config.
- [ ] **TASK-003** — After accepted implementation and parent selection, execute the scoped final checks with fresh evidence. Existing regression files are read/execute only. Report actual results, limitations and discrepancies for independent review; no production fixes by tester.
