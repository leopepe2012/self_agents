# Slice 1 fix tasks

[Spec](spec.md) · [Change map](implementation-plan.md) · [Verification](verification-plan.md)

The three local owners replace the predecessor dispatch sequence, not its role boundaries. Follow CHG and VP/PRE references to local requirements and their same-numbered source outcomes. Dependencies require accepted runtime evidence.

```json
{
  "planning_trace_version":1,
  "tasks":[
    {"id":"TASK-001","state":"PRE_IMPLEMENT_TESTING","role":"tester","dependencies":[],"paths":[".agents/tests/test_knowledge_candidate_integration.py"],"change_refs":[],"verification_refs":[],"pre_obligation_refs":["PRE-O-001","PRE-O-002"]},
    {"id":"TASK-002","state":"IMPLEMENTATION","role":"implementer","dependencies":["TASK-001"],"paths":[".agents/scripts/knowledge_recovery.py",".agents/scripts/tester_stage.py"],"change_refs":["CHG-001","CHG-002"],"verification_refs":[],"pre_obligation_refs":[]},
    {"id":"TASK-003","state":"TESTING","role":"tester","dependencies":["TASK-002"],"paths":[".agents/tests/test_knowledge_candidate_integration.py"],"change_refs":[],"verification_refs":["VP-001","VP-002","VP-003","VP-004","VP-005","VP-006","VP-007","VP-008","VP-009"],"pre_obligation_refs":[]}
  ]
}
```

- [ ] **TASK-001 — `s4-pre-001`** after scope, approval and intent binding. Reuse the orphan-arm pair unchanged. Retain the genuine F retry reproducer in the existing lifecycle fixture, resolve the exact method identity, record both observations and the baseline manifest. Distinguish expected production red from invalid setup. Resolve all fixture, command and platform prerequisites before writer handoff. Reserve `s4-pre-002` only for an eligible PRE retry, not extra budget. Do not proceed on an inconclusive VP-004 probe.
- [ ] **TASK-002 — `s4-impl-001`** after accepted baseline. Repair the shared idle proof. Apply the second change only for a proven local production failure; otherwise explicitly record no change. Preserve all pre-existing work. Return actual delta, behavior impact, documentation/comment coverage and compile evidence (`python -m py_compile` on the changed Python paths with a temporary cache prefix). No planned test edits or final verdicts.
- [ ] **TASK-003 — `s4-test-001`** after accepted implementation and compile evidence. Reconcile the approved selection and PRE manifest. Execute all nine cases fresh in one final cycle with distinct outcomes, logs and classifications. Only the named fixture may be amended for an uncovered approved variant; consolidate before execution. Do not assume a second final dispatch.

Independent read-only `code_reviewer` **`s4-review-001`** follows the normal successful testing gate. Review authority classification, historical exceptions, conditional edit justification, lifecycle evidence, changed paths and role isolation. These IDs are coordination reservations, not a staging schedule, old workflow authority or approval to dispatch.
