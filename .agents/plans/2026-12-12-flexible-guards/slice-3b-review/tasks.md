# Slice 3b review — dispatch order

[Requirements](spec.md) · [Change ownership](implementation-plan.md) · [Final cases](verification-plan.md). Requirement links follow CHG and VP owner declarations. Checkboxes do not grant authority. The shared core, recovery and execution-unit files require one coordinated production owner; the two shared fixtures require one final tester and one final byte set.

```json
{
  "planning_trace_version":1,
  "tasks":[
    {"id":"TASK-001","state":"REMEDIATION","role":"implementer","dependencies":[],"paths":[".agents/scripts/knowledge_core.py",".agents/scripts/knowledge_staging_schedule.py",".agents/scripts/knowledge_execution_units.py",".agents/scripts/knowledge_recovery.py",".agents/scripts/knowledge_delivery_revision.py",".agents/scripts/knowledge_return_correction.py",".agents/orchestration/contracts/RUNTIME_CONTRACT.md",".agents/orchestration/contracts/PLANNING_CONTRACT.md","docs/domain/harness/core-admission.md"],"change_refs":["CHG-001","CHG-002","CHG-003","CHG-004","CHG-005","CHG-006","CHG-007","CHG-008"],"verification_refs":[],"pre_obligation_refs":[]},
    {"id":"TASK-002","state":"TESTING","role":"tester","dependencies":["TASK-001"],"paths":[".agents/tests/test_knowledge_core.py",".agents/tests/test_knowledge_candidate_integration.py"],"change_refs":[],"verification_refs":["VP-001","VP-002","VP-003","VP-004","VP-005","VP-006","VP-007","VP-008","VP-009"],"pre_obligation_refs":[]}
  ]
}
```

## TASK-001 — after explicit remediation approval

- [ ] Isolate S debt from legacy first (CR-002), then restore historical correction replay (CR-001). Preserve live pointer admission and pinned policy.
- [ ] Carry observations through every refusal and assessment (CR-003); bind scoped before images and enforce early and retained checks together (CR-004/007).
- [ ] Separate shared carry from edit attribution (CR-009/010); correct the S-only historical slot label (CR-008). Align contracts and capability guidance, preserving unaffected inherited bytes.
- [ ] Reconcile actual paths with approval. Compile changed Python via `python -m py_compile` with those exact files and import `validate_runtime_state` with `.agents/scripts` on `PYTHONPATH`. Report commands, exit codes, scope, documentation updates and comment coverage. Failure stays in remediation. No test writes or tester evidence.

## TASK-002 — final TESTING only, after compile and Main's scope handoff

- [ ] CR-006: extend detecting assertions in the two files only, including real adverse-path fixtures for every fix. Preserve old compatibility assertions; replace only erroneous S expectations. Resolve exact method IDs and finish all test edits before evidence collection.
- [ ] CR-005: execute the approved final obligations on frozen bytes, including no-Git replay, interrupted retry and exact digest conflict. Inspect same-revision CI or record the explicit gap per VP-009. Never reuse predecessor results.
- [ ] Stop and join every run before handoff. Return canonical report and matching envelope, exact non-ignored changed paths, logs, case evidence and any unresolved failures. No edits, reruns or report changes after handoff. Main reconciles the evidence and controls re-review; no commit, CI dispatch or release authorized.
