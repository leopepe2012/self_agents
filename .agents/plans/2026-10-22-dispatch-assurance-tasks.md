# Dispatch assurance patch — tasks

Sources: [Spec](./2026-10-22-dispatch-assurance-spec.md), [Implementation plan](./2026-10-22-dispatch-assurance-implementation-plan.md), [Verification plan](./2026-10-22-dispatch-assurance-verification-plan.md).

The user authorized this bounded patch. Checkboxes are coordination state, never completion evidence. Parent owns workflow, approval, dispatch, scope selection and transitions. Owners preserve all unrelated concurrent work.

| Status / ID | Owner and outcome | Depends on | Requirements / changes / verification |
| --- | --- | --- | --- |
| [ ] TASK-001 | Orchestrator: pin these four docs, approval and per-role exact file scope; retain captured pre-write baseline; select one serialized write window and task-specific evidence directory. | None | REQ-004–REQ-007; CHG-001–CHG-004; VP-004, VP-006 |
| [ ] TASK-002 | Tester PRE: freeze bounded fixtures/assertions for new public CLI behavior; reuse nine existing methods; report usable manifest and classified missing surface before production coding. | TASK-001 | REQ-001–REQ-007; CHG-003; VP-001–VP-006 |
| [ ] TASK-003 | Implementer: archive active docs/actually modified existing code, create narrow assurance module and compact guide changes, inspect scoped diff and return compile/static validation plus impact/doc assessments. | TASK-002 baseline_ready | REQ-001–REQ-006; CHG-001, CHG-002, CHG-004; VP-001–VP-006 |
| [ ] TASK-004 | Orchestrator/tester: select current-delta exact method groups, execute fresh final checks and local CLI round trip, validate matching pre/post snapshots and record errors/gaps. | TASK-003 compile passed | REQ-001–REQ-007; CHG-003; VP-001–VP-006 |
| [ ] TASK-005 | Orchestrator: optionally use generated exact prompt with one already-authorized supported child; retain independent submitted payload/tool trace and distinguish observed delivery from checked bytes. Defer explicitly if no suitable observable route. | TASK-004 | REQ-007; VP-007 |
| [ ] TASK-006 | Reviewer/orchestrator: review actual delta, route fixes to proper owner, reconcile requirements → tasks → final evidence; report scope and remaining provider limits. | TASK-004, TASK-005 disposition | REQ-001–REQ-007; VP-006, VP-007 |

Stop and route a gap for new provider interception, broader runtime/schema rewrite, unavailable required controls, concurrent writer ambiguity, expanded scope or unapproved expected behavior. Do not reset budgets, amend historical V1 records, stage or commit.
