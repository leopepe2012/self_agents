# Portable skill validation tasks

Use [spec](2026-10-23-portable-skill-validation-spec.md), [change map](2026-10-23-portable-skill-validation-implementation-plan.md), and [verification contract](2026-10-23-portable-skill-validation-verification-plan.md). Checkboxes track coordination, not completion proof.

| Status / ID | Owner and outcome | Requirements / changes | Dependencies | Verification |
| --- | --- | --- | --- | --- |
| [x] TASK-001 | Tester: author minimal baseline fixtures in CHG-004; record exact executable method IDs, bounded PRE scope and expected-red missing-script contract. | REQ-001, REQ-002, REQ-003, REQ-004; CHG-004 | Approved package; isolated dependency environment | VP-001, VP-002, VP-003, VP-004 |
| [x] TASK-002 | Implementer: create portable script, dependency file and entrypoint; supply compile evidence and scoped diff. | REQ-001, REQ-002, REQ-003, REQ-004; CHG-001, CHG-002, CHG-003 | TASK-001 accepted baseline | VP-001, VP-002, VP-003, VP-004 |
| [x] TASK-003 | Tester: execute orchestrator-selected exact method IDs with fresh paired scope/evidence snapshots; classify and route failures. | REQ-001, REQ-002, REQ-003, REQ-004; CHG-004 | TASK-002 | VP-001, VP-002, VP-003, VP-004 |
| [x] TASK-004 | Tester then reviewer: validate both actual skills with local and actual upstream scripts in isolated env; review scoped runtime/test changes and remediate through owners before final evidence-backed report. | REQ-004; CHG-001, CHG-002, CHG-003, CHG-004 | TASK-003 | VP-005 |

Only the implementer owns runtime files; tester owns tests/evidence; orchestrator owns runtime transitions, scope selection and coordination. Preserve concise-documentation artifacts and all pre-existing dirty files. No broad test discovery or commits in this package.

Coordination: TASK-001 baseline accepted; runtime `.agents/orchestration/runtime/2026-10-23-portable-skill-validation.json` is IMPLEMENTATION. Four exact methods ran expected-red; isolated Python3.12.14/PyYAML6.0.3 ready. TASK-002 in progress; no final pass claimed.

TASK-002 implementation ready: three-file bundle compile/static checks passed. Runtime TESTING; TASK-003/004 final verification pending.

TASK-003 passed: exact4 methods + paired evidence/snapshot, VP001..005 satisfied. TASK-004 tester checks completed; source review pending.

TASK-004 completed: source-review accepted zero findings;runtime COMPLETED;final report `.agents/plans/2026-10-23-portable-skill-validation-final-report.md`. No staging/commit.
