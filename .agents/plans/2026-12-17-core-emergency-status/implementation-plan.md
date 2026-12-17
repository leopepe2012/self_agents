# Emergency workflow status implementation plan

**Goal:** inspect a single named, recorded revision even when normal recovery cannot start. [Spec](spec.md) defines the full interface. Use a standalone Python standard-library script; no registration, shared runtime changes or deployment dependencies.

```json
{
  "planning_trace_version": 1,
  "change_map": [
    {"id":"CHG-001","action":"create","paths":[".agents/scripts/knowledge_emergency_status.py"],"requirement_refs":["REQ-001","REQ-002","REQ-003"],"intent":"Provide a standalone CLI with one canonical byte read, structural projection and bounded, non-authorizing output."},
    {"id":"CHG-002","action":"modify","paths":["docs/domain/harness/core-owner-recovery.md","docs/domain/index.md"],"requirement_refs":["REQ-002"],"intent":"Document when and how to inspect a snapshot, limits and safe human actions, and extend the existing capability row only for the new script and test."}
  ]
}
```

## Decisions and constraints

- `knowledge_runtime.py` loads dependencies before its `core-recovery-status` dispatch; `knowledge_recovery.recovery_status` calls `context`, owner verification and lifecycle readers. A conditional inside that flow would still fail during imports. Keep both and every parsed consumer byte-identical. No fallback from rich status or automatic action from inspection.
- Use the safety patterns of `check_knowledge_targets.py:724–772,1335` without importing the checker. Inspect each component with non-following metadata, including Windows reparse attributes, before descent. Avoid resolve-through-link checks and argument parsers that echo untrusted data. Map anticipated filesystem and parser failures to fixed codes. No scanning. An ordinary atomic publication can change which revision opens, never mix the parsed bytes and digest.
- `knowledge_core.py:35–48,1048,1066–1072,1145` establishes pointer shape and competing slots. Project only allowlisted values. Preserve safe recorded fields independently of the derived active-slot observation. Do not duplicate owner/lifecycle rules, treat a marker as proof or expose unrelated fields. A short script-level contract should explain the deliberate isolation and lack of authority.
- Implementer delivers both changes together, retaining seven capability sections and all prior mappings. Add the invocation, recorded-vs-verified distinction, refusal/unknown semantics, operational limits and entry point, with Change history link `[Emergency snapshot inspection](../../../.agents/plans/2026-12-17-core-emergency-status/)`. This plan is not ignored. The registry already has `harness.core-owner-recovery`; neither new path is covered. This is new operator behavior within that capability, not admission logic or legacy backfill.

```yaml
preparation_targets: []
no_preparation_rationale: The tester launches a standalone script by path and can establish expected red when absent; no imports or scaffold reconciliation are needed.
```

```yaml
knowledge_bootstrap: false
knowledge_targets:
  - capability: harness.core-owner-recovery
    doc: docs/domain/harness/core-owner-recovery.md
    operation: update
    capture_class: new_behavior
    tasks: [TASK-002]
knowledge_registry_changes:
  - capability: harness.core-owner-recovery
    doc: docs/domain/harness/core-owner-recovery.md
    operation: extend_sources
    sources: [.agents/scripts/knowledge_emergency_status.py, .agents/tests/test_knowledge_emergency_status.py]
    tasks: [TASK-002]
no_knowledge_rationale: []
```

## Delivery boundary

Follow [tasks](tasks.md) and the separate [verification plan](verification-plan.md). Proposed physical schedule, for parent publication outside this package: `before_writer_dispatch_ids` in order `pre-core-status-1`, `pre-core-status-2` (reserve only); `writer_dispatch_id` `implement-core-status-1`. No logical execution units. No reservation grants retry rights; both knowledge paths must reconcile by the writer. Parent checks exact scope and activation before review. Explicit approval and applicable runtime guards precede delivery.

Expose only by direct invocation after compile, testing and review. Roll back by withdrawing the standalone script, its focused test and only their documentation/registry additions together; no migrations, restart, binding changes or runtime cleanup.
