# Knowledge guard follow-ups — tasks

Proposed, not executable approval. IDs are package-local; historical TASK-008 remains the prior plan's installed acceptance task. Dependencies do not bypass runtime gates.

| ID | Owner / actionable deliverable | Requirements | Depends on | Verification |
|---|---|---|---|---|
| TASK-001 | Main validates exact scope/knowledge declaration, obtains approval and binds PRE IDs `s-pre-tester-001`, reserved `s-pre-tester-002`, before `s-impl-001`; preparation is no-work. | REQ-001–004 | Approval | Staging receipt |
| TASK-002 | Tester PRE extends the candidate integration module with two focused historical rejection scenarios, and the harness VP-008 method with amendment publication through pending resolution; records exact method IDs and red/green observations. Single sequential tester; retry only under existing budgets. | REQ-001, REQ-002 | TASK-001 | VP-001, VP-002; PRE-O-001/002 |
| TASK-003 | Implementer guards only the two historical lookups, preserves valid replay, and reports scoped compile evidence. No tests/docs/runtime mutations. | REQ-001 | TASK-002 baseline accepted | VP-001, VP-003 |
| TASK-004 | Main derives final scope; tester runs fresh direct and selected regression cases, emits canonical case_results including preserved prior VP-009/012/013 IDs. PRE success is not final evidence. | REQ-001–003 | TASK-003 | VP-001–003, VP-006; VP-009/012/013 |
| TASK-005 | Main collects this workflow's restarted installed bind/prepare/arm/claim/resolve chain; tester reads and judges it without core operations. Receipts may come from settled PRE/writer dispatches, avoiding dependence on the tester's own unresolved dispatch. | REQ-004 | At least one settled post-restart core dispatch; final judgment with TASK-004 | VP-004 |
| TASK-006 | Main reconciles prior final-report rows and limitations to canonical results and receipt pointers, leaving unevidenced items open; retain historical process facts. Independent review and ordinary completion gates still apply. | REQ-005 | TASK-004, TASK-005 outcomes and review | VP-005 |

Design effort: low for F-1 checks; bounded medium for completing the existing F-2 fixture. No helper-only tests or new test file. Remaining work after PRE is production hardening, fresh POST execution, installed receipt judgment and main-owned report reconciliation—not deferred test design.
