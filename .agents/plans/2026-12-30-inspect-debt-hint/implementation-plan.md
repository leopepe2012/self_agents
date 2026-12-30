# Inspect debt hint implementation plan

```yaml
quick_execution_brief:
  objective: Show the initial remediation step without advertising an ordinary arm.
  source_context_refs: [spec.md, .agents/scripts/knowledge_operations.py, .agents/scripts/knowledge_projection.py]
  expected_behavior: [REQ-001]
  change_map: CHG-001 below
  preserve: [allowed_actions, blockers, debt, publisher guards, degraded fallback]
  constraints: [Read only, no schema or admission change, no new module]
  risk_check:
    level: low
    escalation_triggers: [Required host schema change, change to admission authority]
```
```yaml
knowledge_bootstrap: false
knowledge_targets:
  - capability: harness.core-owner-recovery
    doc: .agents/domain/harness/core-owner-recovery.md
    operation: update
    capture_class: new_behavior
    tasks: [TASK-002]
knowledge_registry_changes: []
no_knowledge_rationale:
  - capability: harness.core-admission
    code: docs_still_accurate
    capture_class: new_behavior
    paths: [.agents/scripts/knowledge_operations.py, .agents/orchestration/contracts/RUNTIME_CONTRACT.md, .agents/tests/test_knowledge_recovery.py]
    note: The admission doc already separates inspection from guarded submit and links the remediation rules; the new advice changes no authority.
```

```json
{"planning_trace_version":1,"change_map":[
  {"id":"CHG-001","action":"modify","requirement_refs":["REQ-001"],"paths":[".agents/scripts/knowledge_operations.py",".agents/orchestration/contracts/RUNTIME_CONTRACT.md",".agents/orchestration/contracts/RUNTIME_RECOVERY_CORRECTION.md",".agents/domain/harness/core-owner-recovery.md"],"symbols":["_inspect_view","_effective"],"intent":["Expose the all-receipt hint and document its limits."]}
]}
```

```yaml
preparation_targets: []
no_preparation_rationale: Existing inspect and recovery fixtures accept optional response fields without scaffolding.
```

- In `_inspect_view` reuse `core.publication_view` once for both effective settlement and logged receipts in place of the sole `_effective` call; remove that private wrapper. Preserve `None` without a log and the settled-ID set otherwise. Use `open_debt` order, existing `debt_view` and original boundaries in `rows`: `work` is only the slot, not the whole identity. Match each logged receipt to its attempt. Apply [all conditions](spec.md) after pending integration is known; leave `_bound_attempts` and action filtering alone. Never probe `_remediation` or submit: the publisher rejects any unbound remainder.
- Add one short sentence each to Main operations → `inspect` and Integration debt and remediation → initial `core-prepare`: the optional hint advises `arm` with all `debt_refs`, not approval. Retain prepare first, identical refs, no consent and no bare arm. In recovery knowledge explain when the hint disappears and add `[Inspect debt hint](../../plans/2026-12-30-inspect-debt-hint/)` under Change history.
- Ship together; removing the additive field and its documentation requires no data rollback. See [tasks](tasks.md) and [verification](verification-plan.md).
