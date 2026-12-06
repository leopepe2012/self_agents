# Knowledge guard follow-ups — spec

Workflow: `wf-quick-kgf-followups-20261206`; proposed for PLAN_REVIEW, not implementation approval.

Source: [normalized brief](../../orchestration/runtime/wf-quick-kgf-followups-20261206-evidence/handoffs/quick-update-brief.md), [context assessment](../../orchestration/runtime/wf-quick-kgf-followups-20261206-evidence/handoffs/context-assessment.md), [request](../../orchestration/runtime/wf-quick-kgf-followups-20261206-evidence/handoffs/orchestrator-request-source.md). Preserve the prior knowledge-guard-fixes DEC-001–010; this package closes F-1–F-5, not a replacement design.

| Requirement | Outcome / acceptance |
|---|---|
| REQ-001 / F-1 | Historical replay rejects a retained boundary missing `intent_provenance` (AC-001) or absent from `boundary_history` (AC-002) through existing `reject(...)`, not KeyError/StopIteration. Valid history remains unchanged (AC-003). |
| REQ-002 / F-2 | Extend prior VP-008 to publish an approved amendment, prepare, arm and resolve its added PRE retry while knowledge remains pending outside TESTING (AC-004). |
| REQ-003 / F-3 | Fresh canonical case_results for prior VP-009/012/013 against current source/tests; historical log-only results are not evidence reuse (AC-005). |
| REQ-004 / F-4 | Tester judges explicit installed-restart acceptance from this workflow's own bind/prepare/arm/claim/resolve receipts after the user's OMP restart (AC-006); no tester core operations. |
| REQ-005 / F-5 | Main updates the prior final-report REQ-005 limit, REQ-006/VP-012 and REQ-007/VP-013 notes, TASK-008 row, process deviations and residual risks only as supported by fresh evidence; unresolved items remain explicit (AC-007). |

## Settled boundaries

- Production change: only the two historical lookups in `.agents/scripts/knowledge_recovery.py::historical_stage`; use local fail-closed diagnostics, not a broad exception handler or fallback schedule.
- Tester owns the two existing test modules declared in the implementation plan. No new dependency, public contract, schema, retry budget, enrollment or approval change.
- Main alone owns runtime receipts and the post-evidence prior final-report update; neither is an implementer mutation path.
- No incident workflow, credentials, `.omp/config.yml` or lockfile edits. No Git operations by planner.
- Reserve `s-pre-tester-001` and `s-pre-tester-002` before writer `s-impl-001`; reserve does not grant extra attempts. No preparation work.

No blocking questions. F-4 evidence availability is a completion dependency, not permission to infer installed acceptance from unit tests. See [tasks](tasks.md) and [verification](verification-plan.md).
