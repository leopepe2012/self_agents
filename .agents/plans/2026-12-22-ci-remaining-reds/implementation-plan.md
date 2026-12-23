# Remaining CI failures — implementation plan

Restore the existing Python/Node checks, not change what the host allows. [Spec](spec.md) · [Tasks](tasks.md) · [Verification](verification-plan.md). Scratch diff at `a4aaec8` is evidence only. Use one standard PRE tester, default implementation and final tester; no explicit units, staging schedule or pending knowledge writes.

```json
{"planning_trace_version":1,"change_map":[
  {"id":"CHG-001","action":"inspect","paths":[],"requirement_refs":["REQ-001","REQ-002","REQ-003","REQ-004","REQ-005"],"intent":"Inspect TASK-001 against publication, inventory, host and validator contracts, confirm no remaining production change, and statically validate the integrated test sources."}
]}
```

## Tester corrections in PRE

- `BootstrapTests.setUp`: move Git initialization, ignored runtime and committed anchor from `linked_worktree` before publication; keep detached worktrees usable.
- `PlanPublicationRecoveryTests`: require exactly `cancel, ordinary-publish` at all three pending views. **Unlike the prototype**, build a genuine decision from the review state and a distinct operation for `PLAN_REVIEW --changes_requested--> QUICK_PLANNING` (`wf_quick_update/state-model.md:258`), not `rejected`, `PLANNING`, cancellation or a plan-check pointer masquerading as a decision. Preserve `plan_publication_pending`, unchanged snapshots and drift refusal. `LockRecoveryTests`: host `cancel` with `_b_decision` as `user_decision_ref`; crash just after `knowledge_operations.replace_locked`, expect lock operation `cancel`; keep terminal, diagnostic, Git and recovery checks.
- Share a valid boundary/claim/attempt builder from `inventory_cr010_vectors.py` with `InventoryAuditBoundaryTests`. Pin Phase 2 `envelope(5)` in both templates, matching identities, digests, lifecycle and status-specific operation records; deliberately omit only the targeted control. Preserve delegated-writer and malformed vectors. O1: assert sequence +1, length +1 and exact prefix before comparing all remaining state except the already allowed clock, return and timestamp fields. Keep envelope checks.
- `injectExitedHost`: retain the real domain and original attempt bytes, write canonical changed bytes to a distinct digest-derived path and repoint only the current fixture. Keep real Windows and synthetic consent controls.
- Add `.agents/domain` to `COPY_TREES`; allow only the existing `.agents` parent in `AcceptHandoffFixture` and `SelectorActivationTests`, not a pre-existing copy destination. Keep real validators.

## Activation and closeout

Use all nine TASK-001 paths for scope-plan and `approved_verification_scope`, `approved_scope: []`. The union must be nonempty and exact (`knowledge_runtime.py:589–603`, `knowledge_activation.py:395–399`, `knowledge_core.py:80–91`). An inspect change has no writable paths (`knowledge_plan_trace.py:107–109,270–280`). Empty dispatch lists are legal (`knowledge_request_validation.py:161–162`, `knowledge_core.py:822–829`); do not opt into legacy optional assurance requiring nonempty lists (`DISPATCH_CONTRACT.md:10–13`, `dispatch_assurance.py:258–260`).

After ready PRE, dispatch normal `implementer.change`, `approved_production/production`, baseline required, `allowed_paths: []`. Inspect integrated diff; execute in-memory Python `compile` on the eight files and `node --check` on the guard. Record commands, snapshot, tools, exits, passed executed compile evidence, implementation report, seven-array impact handoff with empty changed files/symbols and justified documentation/comment non-applicability. No status, synthetic edit or empty commit. Require verified completed return, no blocking gaps, settled equal-tree receipt and approved fix present before `fix_ready` (`RESULT_CONTRACT.md:90–99`, `knowledge_core.py:1373–1386`, `knowledge_operations.py:1528–1537`, bug state-model:280). If a production gap appears, stop for approval. Roll back only the approved fixture delta through normal settlement.

```yaml
preparation_targets: []
no_preparation_rationale: Existing checks and public surfaces need neither scaffold nor cleanup.
```

```yaml
knowledge_bootstrap: false
knowledge_targets: []
knowledge_registry_changes: []
no_knowledge_rationale:
  - capability: harness.core-admission
    code: no_behavior_change
    capture_class: mechanical
    paths: [.agents/tests/test_knowledge_bootstrap.py, .agents/tests/test_knowledge_core_task_guard.mjs, .agents/tests/test_run_cached_check.py, .agents/tests/test_tester_stage.py]
    note: Fixture and publication expectations follow existing admission rules.
  - capability: unmapped
    code: no_capability
    capture_class: non_capability
    paths: [.agents/tests/inventory_cr010_vectors.py, .agents/tests/test_accept_context_handoff.py, .agents/tests/test_knowledge_crash_recovery.py, .agents/tests/test_knowledge_round2.py, .agents/tests/test_select_optional_context.py]
    note: Test data and setup only; no new durable behavior.
```
