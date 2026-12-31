# Nested slot identity implementation plan

**Goal:** Protect the [two-child limit](spec.md) without changing core settlement. Use the existing JavaScript ledger and native OMP callbacks.

```json
{"planning_trace_version":1,"change_map":[
  {"id":"CHG-001","action":"modify","requirement_refs":["REQ-001","REQ-002","REQ-003","REQ-004"],"paths":[".omp/extensions/nested-delegation-guard.mjs"],"symbols":["createNestedLedger.lifecycle"],"intent":["Ignore contradictory nonproduction frames before any state change or support cleanup."]},
  {"id":"CHG-002","action":"modify","requirement_refs":["REQ-008"],"paths":[".agents/orchestration/contracts/NESTED_DELEGATION_CONTRACT.md"],"symbols":["Admission, lifecycle and acceptance, item 3"],"intent":["Clarify optional identity without changing production rules."]},
  {"id":"CHG-003","action":"modify","requirement_refs":["REQ-007"],"paths":[".agents/domain/harness/core-admission.md"],"symbols":["Policy composition and authority","Change history"],"intent":["Delegate only the exact correction and history link below."]},
  {"id":"CHG-004","action":"modify","requirement_refs":["REQ-001","REQ-002","REQ-003","REQ-004","REQ-007","REQ-008"],"paths":[".omp/extensions/nested-delegation-guard.mjs",".agents/orchestration/contracts/NESTED_DELEGATION_CONTRACT.md",".agents/domain/harness/core-admission.md"],"symbols":["createNestedLedger.lifecycle","item 3","Policy composition and authority"],"intent":["Repair routed findings only within the same behavior and texts."]}
]}
```

## Ledger decision

Keep the existing ID, call and status gate. For nonproduction compare supplied `agent` to `entry.envelope?.child?.role`, `index` to `entry.index` (zero counts), and `sessionFile` to the first session supplied by a matching `started`. Compare only known pairs, by strict equality. Return false on any conflict before marking active, binding a session, finishing support or deleting. Never overwrite a known session. Compare strings, not files: a pre-start terminal may name a file never created. Preserve support integrity errors and `reconcileFailure`.

Skip these extra checks for `write_intent: production`. The bus bypasses direct lifecycle for these slots. `reserveCoreWriter` registers this callback; `releaseCoreWriter` already checks role, index and physical session and sends the terminal only after host settlement. Comparing raw spellings again could strand a settled slot.

## Approved wording

Implementer replaces item 3 with:

> 3. OMP `task:subagent:lifecycle` started marks the slot active; matching completed/failed/aborted with the **same parent task toolCallId** releases the named slot once. Missing or mismatched identity retains the slot. For nonproduction children, `agent`, `index` and `sessionFile` may be absent but must not contradict known values. Unknown/missing events never free it by assumption. Terminal event `id` must match the **parent-prefixed** runtime child ID; runtime integration remains to be verified.

Worker replaces only the last two sentences of the attachment bullet (line 83, starting “An unsettled nested launch”) with:

> For a production worker, a refused reservation frees the parent’s quota slot. A refusal before the core records the child blocks no new ID. If the reservation reply is uncertain, the child ID stays blocked and a durable reservation may exist. Do not retry. After a successful reservation, a confirmed synchronous failure before start frees the quota slot, but a background failure before start keeps it. Both leave the child ID blocked and the durable reservation live. Once the worker starts, only host settlement of its matching terminal frees the slot and ID. Revocation alone frees neither.

Worker inserts this first entry under `## Change history`:

```markdown
- [Nested slot identity and production reservations](../../plans/2026-12-31-nested-slot-identity/).
```

## Delivery

Main issues the current worker dispatch for TASK-002, REQ-007 and its live acceptance REQ-009. After managed start is recorded, implementer uses the [production envelope](../../orchestration/contracts/NESTED_DELEGATION_CONTRACT.md#implementer--worker-omp-only), current four artifacts, runtime and parent baseline, unique child name and one exact allowed path (CHG-003, update). Keep that parent path clean: never edit it directly. Delegate once; perform CHG-001 and CHG-002 personally. Require the integrated handback before returning. On failure report the exact refusal to main; no retry, substitute edit or marker cleanup.

```yaml
preparation_targets: []
no_preparation_rationale: The exported ledger and existing event and support fixtures expose the defect without scaffolding or cleanup.
```

```yaml
knowledge_bootstrap: false
knowledge_targets:
  - capability: harness.core-admission
    doc: .agents/domain/harness/core-admission.md
    operation: update
    capture_class: new_behavior
    tasks: [TASK-002, TASK-004]
knowledge_registry_changes: []
no_knowledge_rationale:
  - capability: unmapped
    code: no_capability
    capture_class: mechanical
    paths: [.agents/orchestration/contracts/NESTED_DELEGATION_CONTRACT.md, .omp/extensions/nested-delegation-guard.test.mjs]
    note: The clarification and tests describe the indexed guard rule and add no independent capability.
```

[Owners](tasks.md) · [Verification](verification-plan.md). Return `node --check .omp/extensions/nested-delegation-guard.mjs` and documentation coverage. Ship together; restart OMP at the repository root after writers settle. To roll back, restore only this delta and restart. No migration or configuration reset.
