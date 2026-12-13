# Slice 1 tasks

[Spec](spec.md) · [Change map and decisions](implementation-plan.md) · [Verification](verification-plan.md)

The owner rows below are authoritative. Follow change and case references to their requirement IDs; PRE owns obligations, not POST verdicts. Dependencies are sequential and require accepted runtime evidence, not a checked box.

```json
{
  "planning_trace_version":1,
  "tasks":[
    {"id":"TASK-001","state":"PRE_IMPLEMENT_TESTING","role":"tester","dependencies":[],"paths":[".agents/tests/test_knowledge_bootstrap.py",".agents/tests/test_knowledge_default_activation.py",".agents/tests/test_knowledge_core_task_guard.mjs",".agents/tests/test_tester_stage.py",".agents/tests/test_knowledge_worktree.py",".agents/tests/test_harness_admission.py",".agents/tests/test_knowledge_candidate_integration.py"],"change_refs":[],"verification_refs":[],"pre_obligation_refs":["PRE-O-001","PRE-O-002","PRE-O-003","PRE-O-004","PRE-O-005","PRE-O-006"]},
    {"id":"TASK-002","state":"IMPLEMENTATION","role":"implementer","dependencies":["TASK-001"],"paths":[".agents/scripts/workflow_definition.py",".agents/scripts/knowledge_bootstrap.py",".agents/scripts/knowledge_finalization.py",".agents/scripts/knowledge-core-task-guard.mjs",".agents/scripts/knowledge_worktree.py",".agents/scripts/tester_stage.py",".agents/scripts/knowledge_candidate_validation.py",".agents/scripts/knowledge_transition.py",".agents/scripts/knowledge_core.py",".agents/scripts/knowledge_recovery.py",".agents/orchestration/contracts/RUNTIME_CONTRACT.md",".agents/orchestration/contracts/TESTING_CONTRACT.md",".agents/orchestration/ORCHESTRATOR.md","docs/domain/harness/core-admission.md","docs/domain/index.md"],"change_refs":["CHG-001","CHG-002","CHG-003","CHG-004","CHG-005"],"verification_refs":[],"pre_obligation_refs":[]},
    {"id":"TASK-003","state":"TESTING","role":"tester","dependencies":["TASK-002"],"paths":[".agents/tests/test_knowledge_bootstrap.py",".agents/tests/test_knowledge_default_activation.py",".agents/tests/test_knowledge_core_task_guard.mjs",".agents/tests/test_tester_stage.py",".agents/tests/test_knowledge_worktree.py",".agents/tests/test_harness_admission.py",".agents/tests/test_knowledge_candidate_integration.py"],"change_refs":[],"verification_refs":["VP-001","VP-002","VP-003","VP-004","VP-005","VP-006","VP-007","VP-008"],"pre_obligation_refs":[]}
  ]
}
```

- [ ] TASK-001 — After scope, approval and intent binding, extend the named fixtures in isolation. Record exact detecting checks, readiness and expected-red versus existing behavior in the canonical baseline manifest and PRE report. No product edits. Use the reserved retry only if eligible.
- [ ] TASK-002 — After baseline readiness, deliver one integrated writer change: profile readers → native fence → protected abandonment and historical proof → bounded schedule exception → operating contracts and knowledge. Keep fresh creation disabled operationally until the coordinated rollout. Reconcile both knowledge paths, report compile validation, actual delta and impact, documentation and invariant coverage. Do not edit test files or approval controls.
- [ ] TASK-003 — After accepted writer and compile evidence, use the approved cycle selection. Reconcile PRE coverage, execute direct obligations fresh, and report per-case evidence and gaps. Only repair/extend tests within approved expectations. A missing platform result is not a pass. Independent read-only review follows the normal workflow gate.
