# Flexible guards 3b tasks

[Spec](spec.md) · [Decisions and schedule](implementation-plan.md) · [Verification](verification-plan.md)

Requirement links follow the referenced change, obligation and case declarations. Runtime evidence controls readiness, not checkbox state.

```json
{
  "planning_trace_version":1,
  "tasks":[
    {"id":"TASK-001","state":"PRE_IMPLEMENT_TESTING","role":"tester","dependencies":[],"paths":[".agents/tests/test_knowledge_core.py",".agents/tests/test_knowledge_candidate_integration.py"],"change_refs":[],"verification_refs":[],"pre_obligation_refs":["PRE-O-001","PRE-O-002","PRE-O-003","PRE-O-004"]},
    {"id":"TASK-002","state":"IMPLEMENTATION","role":"implementer","dependencies":["TASK-001"],"paths":[".agents/scripts/knowledge_activation.py",".agents/scripts/check_knowledge_targets.py",".agents/scripts/knowledge_provenance.py",".agents/scripts/knowledge_execution_units.py",".agents/scripts/knowledge_staging_schedule.py",".agents/scripts/knowledge_core.py",".agents/scripts/knowledge_recovery.py",".agents/orchestration/contracts/RUNTIME_CONTRACT.md",".agents/orchestration/contracts/PLANNING_CONTRACT.md","docs/domain/harness/core-admission.md","docs/domain/harness/knowledge-intent-binding.md","docs/domain/index.md"],"change_refs":["CHG-001","CHG-002","CHG-003","CHG-004","CHG-005","CHG-006","CHG-007"],"verification_refs":[],"pre_obligation_refs":[]},
    {"id":"TASK-003","state":"TESTING","role":"tester","dependencies":["TASK-002"],"paths":[".agents/tests/test_knowledge_core.py",".agents/tests/test_knowledge_candidate_integration.py"],"change_refs":[],"verification_refs":["VP-001","VP-002","VP-003","VP-004","VP-005","VP-006","VP-007","VP-008","VP-009"],"pre_obligation_refs":[]}
  ]
}
```

- [ ] **TASK-001 — baseline.** After review, approval and binding, extend existing isolated fixtures for the four PRE representatives. Preserve every old assertion. Run exact methods and report observed mismatches, passes, blockers and manifest identities. Return baseline evidence to Main. No production edits.
- [ ] **TASK-002 — one required dispatch and sole knowledge writer.** After accepted PRE, bind S projection and transfer authority, then integrate edit history, slot, debt and POST decisions across live and retained readers. Finish the contracts, registry and both docs in that boundary. Check the actual delta and compile changed Python with scoped `python -m py_compile` plus the repository import check for `validate_runtime_state` with `.agents/scripts` on `PYTHONPATH`. Report compile evidence, exact paths, documentation and comment coverage. Require successful reconciliation and aggregate exit. Implementation feedback is not final evidence.
- [ ] **TASK-003 — final gate.** After aggregate exit, complete the selected variants and run fresh scoped checks on final bytes. Keep existing regression files read-only outside the two listed paths. Record commands, evidence, actual outcomes, artifact changes, failures and unavailable external checks separately. Do not infer acceptance from PRE or compile.
- [ ] **Review boundary.** Main reconciles requirements and evidence, then routes eligible work to independent `code_reviewer`. No task authorizes live S, external CI dispatch, installation, commit or release.
