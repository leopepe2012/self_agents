# Delivery order

```json
{"planning_trace_version":1,"tasks":[
  {"id":"TASK-001","state":"PRE_IMPLEMENT_TESTING","role":"tester","dependencies":[],"requirement_refs":["REQ-001","REQ-006"],"paths":[".agents/tests/test_knowledge_scope.py",".agents/tests/test_planning_artifacts.py",".agents/tests/test_knowledge_core.py"],"change_refs":[],"pre_obligation_refs":["PRE-O-001"],"verification_refs":[]},
  {"id":"TASK-002","state":"PRE_IMPLEMENT_TESTING","role":"tester","dependencies":["TASK-001"],"requirement_refs":["REQ-002","REQ-003","REQ-006"],"paths":[".agents/tests/test_knowledge_core_task_guard.mjs",".agents/tests/test_knowledge_worktree.py"],"change_refs":[],"pre_obligation_refs":["PRE-O-002","PRE-O-003"],"verification_refs":[]},
  {"id":"TASK-003","state":"PRE_IMPLEMENT_TESTING","role":"tester","dependencies":["TASK-002"],"requirement_refs":["REQ-001","REQ-004","REQ-005","REQ-006","REQ-007"],"paths":[".agents/tests/test_build_test_execution_plan.py",".agents/tests/test_tester_stage.py"],"change_refs":[],"pre_obligation_refs":["PRE-O-004","PRE-O-005","PRE-O-006"],"verification_refs":[]},
  {"id":"TASK-004","state":"IMPLEMENTATION","role":"implementer","dependencies":["TASK-003"],"requirement_refs":["REQ-001","REQ-002","REQ-003","REQ-004","REQ-005","REQ-007"],"paths":[".agents/scripts/check_knowledge_targets.py",".agents/scripts/impact_handoff_normalization.py",".agents/scripts/knowledge_plan_trace.py",".agents/scripts/knowledge_execution_units.py",".agents/scripts/knowledge-scope-guard.mjs",".agents/scripts/build_test_execution_plan.py",".agents/scripts/tester_stage.py",".agents/orchestration/contracts/RUNTIME_CONTRACT.md",".agents/orchestration/contracts/PLANNING_CONTRACT.md"],"change_refs":["CHG-001","CHG-002","CHG-003","CHG-004","CHG-005","CHG-006"],"pre_obligation_refs":[],"verification_refs":[]},
  {"id":"TASK-005","state":"TESTING","role":"tester","dependencies":["TASK-004"],"requirement_refs":["REQ-001","REQ-002","REQ-003","REQ-004","REQ-005","REQ-006","REQ-007"],"paths":[".agents/tests/test_knowledge_scope.py",".agents/tests/test_planning_artifacts.py",".agents/tests/test_knowledge_core.py",".agents/tests/test_knowledge_core_task_guard.mjs",".agents/tests/test_knowledge_worktree.py",".agents/tests/test_build_test_execution_plan.py",".agents/tests/test_tester_stage.py"],"change_refs":[],"pre_obligation_refs":[],"verification_refs":["VP-001","VP-002","VP-003","VP-004","VP-005","VP-006","VP-007"]}
]}
```

After explicit approval, follow the [selectors and baseline expectations](verification-plan.md) in order. Dependencies between PRE tasks are scheduling order only.

- [ ] TASK-001: PRE-001 — extend scope, trace and unit projections.
- [ ] TASK-002: PRE-002 — extend native admission and temporary Git integration.
- [ ] TASK-003: PRE-003 — extend selection, input freshness and tier checks.
- [ ] TASK-004: Apply the [change map](implementation-plan.md) in one unit and supply compile and documentation evidence.
- [ ] TASK-005: Run selected cases fresh, including the contract checks. Record actual method IDs, results and gaps.