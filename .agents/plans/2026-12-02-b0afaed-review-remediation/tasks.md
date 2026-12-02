# b0afaed review remediation — tasks

All tasks are pending until the user approves. Owners follow their canonical roles. The CHG and DEC entries are in [implementation-plan.md](implementation-plan.md), and the VP cases are in [verification-plan.md](verification-plan.md). The flow is REMEDIATION → TESTING → RE_REVIEW, with no PRE stage.

## REMEDIATION (implementer)

- [ ] **TASK-001 — RC-001: certain-missing original evidence settles as ineligible.**
  - Requirements: REQ-001, REQ-009. Changes: CHG-001 and CHG-002 (DEC-001).
  - Files: `.agents/scripts/knowledge_return_correction.py` and `.agents/scripts/knowledge_stage_evidence.py`.
  - Verified by VP-001, VP-002, VP-003, VP-017 and VP-018.
  - Depends on: approval.
- [ ] **TASK-002 — RC-002: an in-scope child edit settles `correction_failed`; retained attempt bytes count as certain ineligibility.**
  - Requirements: REQ-002, REQ-009. Changes: CHG-003 and CHG-004 (DEC-002).
  - File: `.agents/scripts/knowledge_return_correction.py`.
  - Verified by VP-004, VP-005, VP-006 and VP-017.
  - Depends on: TASK-001 (same file and functions).
- [ ] **TASK-003 — DOC-002: name the real exit and remove "authorized fresh execution".**
  - Requirements: REQ-007, REQ-002. Change: CHG-007 (DEC-004), plus the CHG-001 refusal-message text.
  - Files: `.agents/orchestration/contracts/RUNTIME_CONTRACT.md` and the message in `knowledge_return_correction.py`.
  - Verified by VP-003, VP-021 and VP-023.
  - Depends on: TASK-001, TASK-002.
- [ ] **TASK-004 — PG-001: event-scoped verification memo.**
  - Requirements: REQ-004, REQ-009. Change: CHG-005 (DEC-003).
  - File: `.agents/scripts/knowledge-core-task-guard.mjs`.
  - Verified by VP-008, VP-009 and VP-019.
  - Depends on: approval.
- [ ] **TASK-005 — PG-003: Python/JS directory-identity parity.**
  - Requirements: REQ-006. Change: CHG-006 (DEC-005).
  - File: `.agents/scripts/knowledge_worktree.py`.
  - Verified by VP-016 and VP-020.
  - Depends on: approval.
- [ ] **TASK-006 — DOC-001: acceptance doc checkpoint and residual risks.**
  - Requirements: REQ-008. Change: CHG-008.
  - File: `.agents/plans/2026-12-01-harness-runtime-blockers/phase-1-resilience-acceptance.md`.
  - Verified by VP-023.
  - Depends on: TASK-001 to TASK-005.
- [ ] **TASK-007 — Compile/build validation and diff self-review.**
  - Covers REQ-009. Runs `python -m py_compile` on the three changed Python files and `node --check .agents/scripts/knowledge-core-task-guard.mjs`.
  - Confirms there is no diff in `workflow_definition.py`, `.omp/config.yml`, `.omp/extensions/jev/yarn.lock` or the CHG-009 inspect-only files (VP-024).
  - Depends on: TASK-001 to TASK-006.

## TESTING (tester)

- [ ] **TASK-008 — RC-003 detecting checks plus the RC-001 and RC-002 fix checks.**
  - Requirement: REQ-003.
  - Files:
    - extend `.agents/tests/test_knowledge_return_correction_lifecycle.py` (`CorrectionLifecycleTests`, real pinned reads) for VP-001, VP-003, VP-004, VP-005 and VP-006;
    - extend or update `.agents/tests/test_knowledge_return_correction.py` for VP-002, replacing the pinned-classification assertion in `test_tester_policy_refuses_missing_evidence_before_any_normalization`;
    - extend `.agents/tests/test_knowledge_recovery.py` for VP-007.
  - Depends on: TASK-007.
- [ ] **TASK-009 — PG-002 owner-lineage checks.**
  - Requirement: REQ-005.
  - File: extend `.agents/tests/test_knowledge_core_task_guard.mjs` for VP-010 to VP-015, replacing the :456 alternation.
  - Depends on: TASK-007. Can run in parallel with TASK-008 (different files).
- [ ] **TASK-010 — PG-001 spawn-count checks and PG-003 parity check.**
  - Requirements: REQ-004, REQ-006.
  - Files: extend `.agents/tests/test_knowledge_core_task_guard.mjs` (VP-008, VP-009) and `.agents/tests/test_knowledge_worktree.py` (VP-016).
  - Depends on: TASK-007. Runs after TASK-009, because both edit the same guard test file.
- [ ] **TASK-011 — Impact/trigger regression and invariant checks.**
  - Covers VP-017 to VP-022 and VP-024, as selected by the orchestrator for the actual delta.
  - Depends on: TASK-008 to TASK-010.

## RE_REVIEW (code_reviewer)

- [ ] **TASK-012 — Re-review RC-001, RC-002, RC-003, PG-001, PG-002, PG-003, DOC-001 and DOC-002 against the remediation delta and TESTING evidence.**
  - Covers REQ-001 to REQ-009.
  - Depends on: TASK-011.
