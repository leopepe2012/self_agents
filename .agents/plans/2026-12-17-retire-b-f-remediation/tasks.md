# Remediation checklist

After explicit approval only: `REMEDIATION` → `TESTING` → `RE_REVIEW`. Each `paths` array is the entire writable set for that task; no staging, commits, live runtime changes or unrelated cleanup. Dependencies serialize shared fixture edits. Follow the [change map](implementation-plan.md) and [case instructions](verification-plan.md). Test-only work traces through VP → REQ → finding, not artificial production changes.

```json
{
 "planning_trace_version":1,
 "tasks":[
  {"id":"TASK-001","state":"REMEDIATION","role":"implementer","dependencies":[],"change_refs":["CHG-001"],"verification_refs":[],"pre_obligation_refs":[],"paths":[".agents/scripts/knowledge_worktree.py"]},
  {"id":"TASK-002","state":"REMEDIATION","role":"implementer","dependencies":[],"change_refs":["CHG-002"],"verification_refs":[],"pre_obligation_refs":[],"paths":[".agents/orchestration/contracts/RUNTIME_CONTRACT.md"]},
  {"id":"TASK-003","state":"TESTING","role":"tester","dependencies":["TASK-001","TASK-002"],"change_refs":[],"verification_refs":["VP-001","VP-003"],"pre_obligation_refs":[],"paths":[".agents/tests/test_knowledge_candidate_integration.py",".agents/tests/test_knowledge_core_task_guard.mjs",".agents/tests/test_knowledge_worktree.py"]},
  {"id":"TASK-004","state":"TESTING","role":"tester","dependencies":["TASK-003"],"change_refs":[],"verification_refs":["VP-002"],"pre_obligation_refs":[],"paths":[".agents/tests/test_knowledge_candidate_integration.py",".agents/tests/test_knowledge_default_activation.py"]},
  {"id":"TASK-005","state":"TESTING","role":"tester","dependencies":["TASK-003"],"change_refs":[],"verification_refs":["VP-004"],"pre_obligation_refs":[],"paths":[".agents/tests/test_knowledge_core_task_guard.mjs"]},
  {"id":"TASK-006","state":"TESTING","role":"tester","dependencies":["TASK-001","TASK-002"],"change_refs":[],"verification_refs":["VP-005"],"pre_obligation_refs":[],"paths":[]},
  {"id":"TASK-007","state":"TESTING","role":"tester","dependencies":["TASK-001","TASK-002"],"change_refs":[],"verification_refs":["VP-006"],"pre_obligation_refs":[],"paths":[".agents/tests/test_runtime_state_schema.py"]}
 ]
}
```

- [ ] TASK-001 · RV-001: fix locked selection and marker safety. Supply compile and intent-comment coverage; do not change JS.
- [ ] TASK-002 · RV-005: capture before/expected-after byte digests, apply the one-token correction, and report documentation and contract validation. Preserve r4 bytes.
- [ ] TASK-003 · RV-001/RV-003: install genuine armed S fixture handoffs, replace the direct bridge bypass with guard-driven publication, and add correction detection. Keep the abandonment race distinct.
- [ ] TASK-004 · RV-002: extend the S driver with a separate signed interruption lane and its activation test entry point. Preserve TASK-003 fixture changes.
- [ ] TASK-005 · RV-004: strengthen the existing retired-profile table without changing the shared guard fixture's default behavior.
- [ ] TASK-006 · RV-005: verify the sentence, preserved bytes and current reader behavior without editing tests.
- [ ] TASK-007 · RV-006: separately scope both orchestration copies and temporary sentinel checks before any schema execution. Keep independent capture copies intact.

Run affected cases against the final shared test bytes. Report executable IDs, evidence and any failures to the orchestrator. Production failures return to implementer; test-only corrections stay with tester. Re-review is read-only and covers the two production hunks and all test changes.
