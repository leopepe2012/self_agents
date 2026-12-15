# CR-003 — approved-path checklist for review

[Requirements](spec.md) · [Changes](implementation-plan.md) · [Cases](verification-plan.md). Requirement links follow the CHG and VP references. The checklist does not confer approval. [Review workflow](../../../orchestration/wf_code_review/WORKFLOW.md) routes mixed remediation directly to REMEDIATION, then TESTING and RE_REVIEW; no PRE dispatch.

```json
{
  "planning_trace_version":1,
  "tasks":[
    {"id":"TASK-001","state":"REMEDIATION","role":"implementer","dependencies":[],"paths":[".agents/scripts/check_knowledge_targets.py",".agents/scripts/knowledge_core.py",".agents/scripts/knowledge_staging_schedule.py",".agents/scripts/knowledge_recovery.py",".agents/orchestration/contracts/RUNTIME_CONTRACT.md","docs/domain/harness/core-admission.md"],"change_refs":["CHG-001","CHG-002","CHG-003","CHG-004"],"verification_refs":[],"pre_obligation_refs":[]},
    {"id":"TASK-002","state":"TESTING","role":"tester","dependencies":["TASK-001"],"paths":[".agents/tests/test_knowledge_candidate_integration.py",".agents/tests/test_knowledge_core.py"],"change_refs":[],"verification_refs":["VP-001","VP-002","VP-003","VP-004","VP-005","VP-006"],"pre_obligation_refs":[]}
  ]
}
```

## TASK-001 — after explicit remediation approval

- [ ] Apply DEC-001–003 at the designated checker origins and thread verified S context from core. Remove stack inspection. Preserve ordinary admission, returned facts and non-S behavior.
- [ ] Handle the early settlement read before later reconciliation. Keep a single stop and recovery interpretation. Align comments, contract and capability history. Do not write tester files.
- [ ] Reconcile actual paths against approval and retain inherited edits. Compile the changed Python paths with `python -m py_compile` and import `validate_runtime_state` with `.agents/scripts` on `PYTHONPATH`. Report exact commands, exits, delta, `documentation_updates` and `comment_coverage`. Failure remains in remediation. Behavioral verification belongs to TASK-002.

## TASK-002 — after compile evidence and Main's execution scope

- [ ] Extend the armed recovery and settlement fixture, negative controls and core test commentary in the two named files. Preserve registry, rollback, isolation and clean controls. Finish edits and resolve exact selectors before freezing inputs.
- [ ] Execute the scoped groups fresh, validate evidence, compare contract text with behavior and account separately for matching CI. No previous-cycle, PRE or implementation result is final evidence.
- [ ] Join all runs. Return matching canonical report and envelope with evidence references, non-ignored changed paths, actual outcomes, classified failures and explicit CI disposition. No activity after handoff. Main reconciles and routes re-review; neither task authorizes staging, publication or release.
