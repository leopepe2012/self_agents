# Slice 3 tasks

[Requirements](spec.md) · [Change map and decisions](implementation-plan.md) · [Verification](verification-plan.md)

Requirement links follow the referenced changes, PRE mappings and VP cases. One unprofiled workflow and one active mutation boundary. No implementation dispatch per checklist line. Dependencies require accepted evidence, not task status.

```json
{
  "planning_trace_version":1,
  "tasks":[
    {"id":"TASK-001","state":"PRE_IMPLEMENT_TESTING","role":"tester","dependencies":[],"paths":[".agents/tests/test_knowledge_bootstrap.py",".agents/tests/test_knowledge_activation.py",".agents/tests/test_knowledge_candidate_integration.py"],"change_refs":[],"verification_refs":[],"pre_obligation_refs":["PRE-O-001","PRE-O-002","PRE-O-003","PRE-O-004","PRE-O-005","PRE-O-006","PRE-O-007","PRE-O-008","PRE-O-009","PRE-O-010"]},
    {"id":"TASK-002","state":"IMPLEMENTATION","role":"implementer","dependencies":["TASK-001"],"paths":[".agents/scripts/knowledge_correction_lineage.py",".agents/scripts/knowledge_retry_policy.py",".agents/scripts/knowledge_core.py",".agents/scripts/knowledge_recovery.py"],"change_refs":["CHG-001","CHG-002","CHG-003","CHG-004"],"verification_refs":[],"pre_obligation_refs":[]},
    {"id":"TASK-004","state":"IMPLEMENTATION","role":"implementer","dependencies":["TASK-002"],"paths":[".agents/scripts/knowledge_activation.py",".agents/scripts/knowledge_runtime.py",".agents/scripts/knowledge_transition_history.py"],"change_refs":["CHG-005","CHG-006"],"verification_refs":[],"pre_obligation_refs":[]},
    {"id":"TASK-005","state":"IMPLEMENTATION","role":"implementer","dependencies":["TASK-004"],"paths":[".agents/scripts/knowledge_return_correction.py",".agents/orchestration/contracts/RUNTIME_CONTRACT.md","docs/domain/harness/core-admission.md","docs/domain/harness/advisor-reconciliation.md"],"change_refs":["CHG-007","CHG-008","CHG-009"],"verification_refs":[],"pre_obligation_refs":[]},
    {"id":"TASK-003","state":"TESTING","role":"tester","dependencies":["TASK-005"],"paths":[".agents/tests/test_knowledge_bootstrap.py",".agents/tests/test_knowledge_activation.py",".agents/tests/test_harness_admission.py",".agents/tests/test_knowledge_candidate_integration.py",".agents/tests/test_advisor_reconciliation_runtime.py",".agents/tests/test_knowledge_return_correction.py",".agents/tests/test_knowledge_return_correction_lifecycle.py",".agents/tests/test_knowledge_core_task_guard.mjs"],"change_refs":[],"verification_refs":["VP-001","VP-002","VP-003","VP-004","VP-005","VP-006","VP-007","VP-008","VP-009","VP-010","VP-011","VP-012","VP-013","VP-014","VP-015"],"pre_obligation_refs":[]}
  ]
}
```

- [ ] **TASK-001 — baseline.** After approval and binding, tester takes over the retained `test_knowledge_bootstrap.py` and `test_knowledge_activation.py` edits without reverting them. Run exactly one [PRE representative](verification-plan.md#pre-representatives) per mapping, all ten in the first dispatch, including scoped 001 and detecting 002. Record actual passes or assertion mismatches and exact evidence. Return canonical `pre-test-report.md`, `base-spec-manifest.json` and `cycle-state.json` content inline for orchestrator persistence. No production edits.
- [ ] **TASK-002 — fold and readers** (DEC-002–006, VP-001–008/010/012). After accepted PRE, reconcile retained config and profile without editing. Enforce causal separation, derive nested and logical charges, close S live and historical gates and verify corrected selection.
- [ ] **TASK-004 — decisions** (DEC-004–007, VP-005–009/012). Use that fold in status and publication, atomically retain either replacement disposition and independently replay the effective chain.
- [ ] **TASK-005 — correction integration and knowledge** (DEC-004/006–008, VP-001–015). Remove extra child accounting, reconcile sealed successors and update the S contract and both capability docs. Sole writer; settle all approved knowledge debt.
- [ ] **TASK-003 — final gate.** After writer acceptance and aggregate exit, run [four sequential batches](verification-plan.md#final-testing) in **one** tester dispatch (50/55/65/70 design minutes, `max_batches: 4`). Collect all runnable selected outcomes before remediation; reserve slot attempt two for genuine repair, including across BLOCKED/resume. Record corrected test artifacts in `artifact_changes`, only unresolved failures in `failures[]`. VP-014/015 excluded, not run. No production edits.

TASK-002 → TASK-004 → TASK-005 are ordered work in one mandatory TASK-005 dispatch, not separate units. Require substantive verified delta and passed compile; after every edit run scoped `py_compile` on affected Python and import `validate_runtime_state` with `.agents/scripts` on the import path. Supply compile report, actual paths, documentation/comment coverage and nonpending receipt. No intermediate tester or implementation self-acceptance.
- [ ] **Independent review and release boundary.** Main routes eligible evidence to `code_reviewer` under existing guards. Reconcile each requirement, unresolved issue and external dependency before reporting. No checklist line authorizes completion, installation, commit or release.
