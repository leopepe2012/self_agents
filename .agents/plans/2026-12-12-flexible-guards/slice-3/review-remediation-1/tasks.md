# Review remediation 1 tasks

[Findings and acceptance](spec.md) · [Change owners](implementation-plan.md) · [Verification obligations](verification-plan.md)

Require explicit scope approval first. Requirement links follow the change and VP references below. TASK-001 is retired, not dispatched: PRE is legacy-resume only for standalone review. Each row is one accountable stage owner, not a new execution unit. Dependencies require accepted evidence, not a checkbox.

```json
{
  "planning_trace_version":1,
  "tasks":[
    {"id":"TASK-002","state":"REMEDIATION","role":"implementer","dependencies":[],"paths":[".agents/scripts/knowledge_correction_lineage.py",".agents/scripts/knowledge_transition_history.py",".agents/scripts/advisor_reconciliation_runtime.py",".agents/scripts/knowledge_transition.py",".agents/scripts/knowledge_activation.py",".agents/scripts/knowledge_candidate_validation.py",".agents/scripts/knowledge_core.py",".agents/scripts/knowledge_retry_extension.py",".agents/scripts/knowledge_retry_policy.py",".agents/scripts/knowledge_runtime.py",".agents/scripts/knowledge_return_correction.py",".agents/scripts/knowledge_delivery_revision.py",".agents/orchestration/wf_feature_development/state-model.md",".agents/orchestration/wf_bug_resolving/state-model.md",".agents/orchestration/wf_quick_update/state-model.md",".agents/orchestration/contracts/RUNTIME_CONTRACT.md","docs/domain/harness/core-owner-recovery.md"],"change_refs":["CHG-001","CHG-002","CHG-003","CHG-004","CHG-005","CHG-006","CHG-007","CHG-008","CHG-009","CHG-010"],"verification_refs":[],"pre_obligation_refs":[]},
    {"id":"TASK-003","state":"TESTING","role":"tester","dependencies":["TASK-002"],"paths":[".agents/tests/test_knowledge_activation.py",".agents/tests/test_knowledge_candidate_integration.py",".agents/tests/test_knowledge_return_correction_lifecycle.py"],"change_refs":[],"verification_refs":["VP-001","VP-002","VP-003","VP-004","VP-005","VP-006","VP-007","VP-008","VP-009","VP-010"],"pre_obligation_refs":[]}
  ]
}
```

- [ ] **TASK-002 — implementer, REM-001..009.** One writer: proof and debt (001/005), dormant chronology and grants (002/003/007), snapshot and sealed charging (004/006), then model and recovery prose (008/009). Return actual paths, scoped compile result and documentation assessment. No test edits.
- [ ] **TASK-003 — tester, REM-001..009 and compatibility.** After accepted compile and actual-delta selection, build the shared isolated lifecycle fixtures, create or extend all nine detecting checks and execute them plus selected neighbors in one final TESTING dispatch. Preserve existing test intent. Return exact method IDs, fresh evidence, document observations, residual gaps and failure classification. Do not change production or accept upstream debt as passed.

Independent re-review follows the testing gate. No planner approval or implementation permission is implied.
