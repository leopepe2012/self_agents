# Delivery order

```json
{"planning_trace_version":1,"tasks":[
  {"id":"TASK-001","state":"PRE_IMPLEMENT_TESTING","role":"tester","dependencies":[],"requirement_refs":["REQ-001","REQ-002","REQ-003","REQ-004"],"paths":[".agents/tests/test_knowledge_core_task_guard.mjs",".omp/extensions/enforce-agent-boundaries.test.mjs"],"change_refs":[],"pre_obligation_refs":["PRE-O-001","PRE-O-002","PRE-O-003","PRE-O-004"],"verification_refs":[]},
  {"id":"TASK-002","state":"IMPLEMENTATION","role":"implementer","dependencies":["TASK-001"],"requirement_refs":["REQ-001","REQ-002","REQ-003","REQ-004"],"paths":[".omp/bash-policy.json",".agents/scripts/omp-bash-policy.mjs",".agents/scripts/knowledge-scope-guard.mjs",".agents/scripts/knowledge-core-task-guard.mjs",".omp/extensions/enforce-agent-boundaries.mjs",".omp/extensions/advisor-reconciliation-gate.mjs",".omp/README.md",".omp/AGENTS.md",".omp/agents/code_reviewer.md",".agents/agent_instructions/README.md",".agents/agent_instructions/implementer.md",".agents/orchestration/contracts/RUNTIME_CONTRACT.md",".agents/domain/harness/core-admission.md",".agents/domain/index.md"],"change_refs":["CHG-001","CHG-002","CHG-003"],"pre_obligation_refs":[],"verification_refs":[]},
  {"id":"TASK-003","state":"TESTING","role":"tester","dependencies":["TASK-002"],"requirement_refs":["REQ-001","REQ-002","REQ-003","REQ-004"],"paths":[".agents/tests/test_knowledge_core_task_guard.mjs",".omp/extensions/enforce-agent-boundaries.test.mjs"],"change_refs":[],"pre_obligation_refs":[],"verification_refs":["VP-001","VP-002","VP-003","VP-004","VP-005"]}
]}
```

- [ ] TASK-001: After approval extend both suites, run [PRE-001](verification-plan.md) and distinguish missing behavior from passing controls.
- [ ] TASK-002: Apply [the change map](implementation-plan.md); return documentation evidence and successful JSON parse and `node --check` for each changed production module.
- [ ] TASK-003: Run fresh final verification, report verdicts and gaps, and disclose the retained reviewer exceptions.
