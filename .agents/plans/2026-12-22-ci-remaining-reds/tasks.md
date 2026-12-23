# Remaining CI failures — checklist

Paths are write permissions, not read scope. [Plan](implementation-plan.md) · [Verification](verification-plan.md)

```json
{"planning_trace_version":1,"tasks":[
  {"id":"TASK-001","state":"PRE_IMPLEMENT_TESTING","role":"tester","dependencies":[],"requirement_refs":["REQ-001","REQ-002","REQ-003","REQ-004"],"change_refs":[],"verification_refs":[],"pre_obligation_refs":["PRE-O-001","PRE-O-002","PRE-O-003","PRE-O-004","PRE-O-005","PRE-O-006","PRE-O-007","PRE-O-008"],"paths":[".agents/tests/inventory_cr010_vectors.py",".agents/tests/test_accept_context_handoff.py",".agents/tests/test_knowledge_bootstrap.py",".agents/tests/test_knowledge_core_task_guard.mjs",".agents/tests/test_knowledge_crash_recovery.py",".agents/tests/test_knowledge_round2.py",".agents/tests/test_run_cached_check.py",".agents/tests/test_select_optional_context.py",".agents/tests/test_tester_stage.py"],"outcome":"Extend only mapped checks and return classified baseline."},
  {"id":"TASK-002","state":"IMPLEMENTATION","role":"implementer","dependencies":["TASK-001"],"requirement_refs":["REQ-001","REQ-002","REQ-003","REQ-004","REQ-005"],"change_refs":["CHG-001"],"verification_refs":[],"pre_obligation_refs":[],"paths":[],"outcome":"Inspect the integrated correction and provide executed static validation with empty production delta."},
  {"id":"TASK-003","state":"TESTING","role":"tester","dependencies":["TASK-002"],"requirement_refs":["REQ-001","REQ-002","REQ-003","REQ-004","REQ-005"],"change_refs":[],"verification_refs":["VP-001","VP-002","VP-003"],"pre_obligation_refs":[],"paths":[],"outcome":"Fresh local final evidence without edits; classify failures and record remote CI open."}
]}
```

- [ ] TASK-001 — after approval, integrate the corrections and close only with a ready report, complete manifest and `baseline_ready`.
- [ ] TASK-002 — reconcile the empty implementation receipt and `fix_ready` evidence.
- [ ] TASK-003 — record `tests_passed` only on full local acceptance. No failed or blocked integrated delta may bypass debt settlement (`RUNTIME_RECOVERY_CORRECTION.md:108–120`).
- [ ] Independent `CODE_REVIEW`: main pins **`aff7a55..<final SHA>`**, including all predecessor commits and this fix, not just working changes. Reviewer examines post-`target_seq` invalidation breadth versus approved plan, possible pre-target rewind carry/rerun gap, `failure_scope` replay depth (GAP-REPLAY-DEPTH), host Python and negative controls. Record range and findings; route by ownership, require approval for expansion, retest and re-review any new SHA (bug state-model:281–291).
- [ ] **Post-completion delivery only:** after user fixes billing and separately permits push and remote operations, obtain normal path-matching push to main or PR to main **and** `workflow_dispatch` on the same candidate (feature push alone is insufficient). Record run IDs, event, head/tested SHAs including PR merge identity, all jobs/steps and skips; manual runs full Windows worktree and guard (`agent-contracts.yml:4–22,246–277`). No jobs is not a pass. At `COMPLETED`, hosted Linux, Python 3.12 and full CI remain unproven. Hold delivery until green; classify later reds in a new workflow, never reopen or relabel completed evidence.
