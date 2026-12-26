# Shadow delivery checklist

[Spec](spec.md) · [Implementation](implementation-plan.md) · [Verification](verification-plan.md)

```json
{"planning_trace_version":1,"tasks":[
{"id":"TASK-001","state":"PRE_IMPLEMENT_TESTING","role":"tester","dependencies":[],"requirement_refs":["REQ-001","REQ-002","REQ-004","REQ-005","REQ-006","REQ-007","REQ-008","REQ-009","REQ-010","REQ-011","REQ-012","REQ-013","REQ-014","REQ-015"],"paths":[".agents/tests/test_test_scope_shadow.py"],"change_refs":[],"verification_refs":[],"pre_obligation_refs":["PRE-O-001","PRE-O-002","PRE-O-003","PRE-O-004"]},
{"id":"TASK-002","state":"IMPLEMENTATION","role":"implementer","dependencies":["TASK-001"],"requirement_refs":["REQ-001","REQ-002","REQ-004","REQ-005","REQ-006","REQ-007","REQ-008","REQ-009","REQ-010","REQ-011","REQ-012","REQ-013","REQ-014","REQ-015"],"paths":[".agents/scripts/test_scope_shadow.py",".agents/agent_instructions/planner.md",".agents/agent_instructions/playbooks/tester/final_testing.md",".github/workflows/agent-contracts.yml",".agents/domain/index.md",".agents/domain/harness/test-scope-shadow.md"],"change_refs":["CHG-001","CHG-002","CHG-003","CHG-004"],"verification_refs":[],"pre_obligation_refs":[]},
{"id":"TASK-003","state":"TESTING","role":"tester","dependencies":["TASK-002"],"requirement_refs":["REQ-001","REQ-002","REQ-003","REQ-004","REQ-005","REQ-006","REQ-007","REQ-008","REQ-009","REQ-010","REQ-011","REQ-012","REQ-013","REQ-014","REQ-015","REQ-016"],"paths":[".agents/tests/test_test_scope_shadow.py"],"change_refs":[],"verification_refs":["VP-001","VP-002","VP-003","VP-004","VP-005","VP-006","VP-007","VP-008"],"pre_obligation_refs":[]}
]}
```

- [ ] Main checks scope and activation, obtains approval and binds staged intent before edits.
- [ ] TASK-001: create focused baseline, document missing entry point and capture current guidance. Require baseline_ready.
- [ ] TASK-002: implement reader, predictions then scoring; integrate advice, CI and knowledge together. Supply compile and nonpending reconciliation evidence before exit.
- [ ] TASK-003: tester verifies the actual delta, runs the VP-008 checkout smoke and main guard check, retains fresh evidence and resolves gaps before independent review.
