# Slice two — ordered tasks

Pending approval. Paths are exact writable sets, not permission. Dependencies also require the corresponding runtime gate. [Spec](spec.md) · [changes](implementation-plan.md) · [cases](verification-plan.md).

```json
{
  "planning_trace_version":1,
  "tasks":[
    {"id":"TASK-001","state":"PRE_IMPLEMENT_TESTING","role":"tester","dependencies":[],"requirement_refs":["REQ-001","REQ-002","REQ-003","REQ-004","REQ-005"],"paths":[".agents/tests/test_knowledge_candidate_integration.py"],"change_refs":[],"verification_refs":[],"pre_obligation_refs":["PRE-O-001","PRE-O-002","PRE-O-003","PRE-O-004"],"outcome":"Extend only isolated fixture gaps; run and seal the spec baseline with exact method IDs, assertions, commands and any expected red. No source edits."},
    {"id":"TASK-002","state":"IMPLEMENTATION","role":"implementer","dependencies":["TASK-001"],"requirement_refs":["REQ-001","REQ-002","REQ-003","REQ-004","REQ-005"],"paths":[".agents/scripts/knowledge_core.py","docs/domain/harness/core-admission.md"],"change_refs":["CHG-001","CHG-002","CHG-003","CHG-004"],"verification_refs":[],"pre_obligation_refs":[],"outcome":"After accepted PRE, deliver admission and projection changes together, reconcile capture and actual delta, report preserved independent checks and documentation coverage, and execute python -m py_compile .agents/scripts/knowledge_core.py with passing evidence."},
    {"id":"TASK-003","state":"TESTING","role":"tester","dependencies":["TASK-002"],"requirement_refs":["REQ-001","REQ-002","REQ-003","REQ-004","REQ-005"],"paths":[".agents/tests/test_knowledge_candidate_integration.py"],"change_refs":[],"verification_refs":["VP-001","VP-002","VP-003","VP-004"],"pre_obligation_refs":[],"outcome":"After accepted compile and debt-free implementation, execute all mandatory cases freshly on the delivered delta. Permit only necessary in-scope fixture corrections; invalidate affected evidence and rerun. Seal final evidence separately for independent review."}
  ]
}
```

Keep a single tester lane. The orchestrator selects execution scope from the actual delta; final review follows accepted current testing under the ordinary reviewer boundary. No checkbox, proposed event or PRE result substitutes for a later gate.
