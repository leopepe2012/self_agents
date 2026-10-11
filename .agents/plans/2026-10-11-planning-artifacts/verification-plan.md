# Verification plan

- VP1 (R1, R2): Inspect changed planner and workflow instructions. All planning profiles require four persisted Markdown files; the implementation document only references the separate verification plan. Supplied-plan reuse cannot bypass required artifacts.
- VP2 (R3): Inspect completion instructions. Orchestrator owns a persisted report with one status per requirement, evidence references, and unresolved gaps; partial or unverified work is not completed.
- VP3 (R4): Run existing agent and workflow contract validators and git diff --check. Expect successful exit status and no metadata/permission/schema changes.

All checks execute against this change. Static checks do not prove live agents follow natural-language instructions; live runtime pilot is outside this instruction-only change.

- VP4 (R5): Inspect orchestration/planner guidance. Require current document references and task/requirement IDs in dispatch; dependency-aware task selection; evidence-backed status updates; explicit solution/scope revision routing; resume reconciliation with runtime state; final report mapped from spec requirements through tasks to verification evidence. Checkboxes cannot bypass verification, approvals, or state guards.
