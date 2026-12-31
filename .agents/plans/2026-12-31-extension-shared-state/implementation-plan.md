# Shared guard state implementation plan

**Goal:** Restore [both worker paths](spec.md) with one authority per host, using the existing OMP factories, ESM and Python adapter. Do not change configuration or policy.

## Decision

**A: compose core → boundary → nested in the gate.** [OMP v19.9.1](https://github.com/can1357/oh-my-pi/blob/v19.9.1/docs/extension-loading.md#L301-L379) tags transitive imports separately per entry/load but rebinds prepared factories in-process. This shares `children`, `hosts` and `delegates` privately, unlike a process registry (B) or bus RPC (C). Keep claims, tasks, envelopes, slots, ledger and support allocations per binding.

```json
{"planning_trace_version":1,"change_map":[
  {"id":"CHG-001","action":"modify","requirement_refs":["REQ-001","REQ-004","REQ-005","REQ-006","REQ-007"],"paths":[".omp/extensions/advisor-reconciliation-gate.mjs",".omp/extensions/enforce-agent-boundaries.mjs",".omp/extensions/nested-delegation-guard.mjs"],"symbols":["advisorReconciliationGate","enforceAgentBoundaries","nestedDelegationGuard"],"intent":["Install both existing policies in the gate graph, preserve independent fail-closed entrypoints, correct the revised-input comment and bind lifecycle handling to its host."]},
  {"id":"CHG-002","action":"modify","requirement_refs":["REQ-001","REQ-004","REQ-005","REQ-006","REQ-007"],"paths":[".agents/scripts/knowledge-core-task-guard.mjs"],"symbols":["createCoreTaskGuard","attach","shutdown","reserveCoreWriter","releaseCoreWriter","nestedActor","delegatedWorkspace"],"intent":["Keep the channel private. Fence authority, in-flight replies and cleanup by owner, and require exact live identity before using a delegated workspace."]},
  {"id":"CHG-003","action":"modify","requirement_refs":["REQ-001","REQ-006","REQ-007"],"paths":[".agents/domain/harness/core-admission.md",".agents/domain/index.md"],"symbols":["harness.core-admission"],"intent":["Document the loader boundary, private composition, revocation, unsupported partial startup and restart rule. Link this plan in history and append only the source mappings below."]},
  {"id":"CHG-004","action":"inspect","requirement_refs":["REQ-002","REQ-008","REQ-009"],"paths":[],"symbols":["pinnedQuery","createScopeGuard","isAllowedWorkerBash","evaluateNestedWorkerTool","evaluateNestedExplorerTool"],"intent":["Keep the existing scope module, configuration, static checks, read-only and support behavior unchanged."]},
  {"id":"CHG-005","action":"modify","requirement_refs":["REQ-001","REQ-004","REQ-005","REQ-006","REQ-007"],"paths":[".omp/extensions/advisor-reconciliation-gate.mjs",".omp/extensions/enforce-agent-boundaries.mjs",".omp/extensions/nested-delegation-guard.mjs",".agents/scripts/knowledge-core-task-guard.mjs"],"symbols":["guard installation and host lifetime"],"intent":["Only on routed findings, repair the same admission, isolation or lifecycle behavior without new authority or paths."]},
  {"id":"CHG-006","action":"modify","requirement_refs":["REQ-001","REQ-006","REQ-007"],"paths":[".agents/domain/harness/core-admission.md",".agents/domain/index.md"],"symbols":["harness.core-admission"],"intent":["Only on routed findings, reconcile the same knowledge and registry decisions with the corrected implementation."]}
]}
```

## Integration constraints

### Dispatch

Expose the existing boundary decision and a per-factory nested handler set to the gate. Register **one callback per event**, including the lifecycle bus topic, so `Map.set` consumers keep working. Retain synchronous results for synchronous policies (the boundary body needs no await); continue a pending core decision only after it resolves. Follow [runner.ts:2941–2975,3368–3400](https://github.com/can1357/oh-my-pi/blob/v19.9.1/packages/coding-agent/src/extensibility/extensions/runner.ts#L2941-L2975): same original input, first block unchanged, retain core revision through later allows. Core checks bridges first, alone revalidates inventory and routes paths. Only then run static checks and nested authorization; never reserve after refusal. Keep the hidden root message: a model-less spawn note is lost. Start both lifecycle consumers synchronously before awaiting either. Keep support cleanup independent of channel close.

### Installation is not authority

Each sibling default retains its current policy. Abstain only for its own installed suite, including prompt, result and lifecycle effects. Capture the actual `session_start` event object and `ctx.sessionManager` per binding. At dispatch require the identical manager (use the captured pair for contextless callbacks). Probe a dedicated local bus topic synchronously with a fresh WeakSet: each fully installed gate adds **only its own start event**; the sibling checks membership of its captured event. No manager, event, callable, state or decision in the payload. No pair, bus or match → original policy. Register the responder from `session_start` before awaiting readiness, remove synchronously on shutdown and rely on scoped disposal. Never cache presence. A foreign session with identical paths/IDs has a different event. No gate means no core tools or advisor capture; stop and repair outside OMP, then restart.

Source basis (v19.9.1, not live proof): [runner](https://github.com/can1357/oh-my-pi/blob/v19.9.1/packages/coding-agent/src/extensibility/extensions/runner.ts#L2552-L2619) forwards the same event through scoped contexts inheriting its manager (370–382, 2287, 2497); late additions replay that object (1397–1440). [SDK](https://github.com/can1357/oh-my-pi/blob/v19.9.1/packages/coding-agent/src/sdk.ts#L968-L977) awaits deferred loading. [Initialization](https://github.com/can1357/oh-my-pi/blob/v19.9.1/packages/coding-agent/src/modes/runtime-init.ts#L218) emits a fresh literal and awaits dispatch; [executor](https://github.com/can1357/oh-my-pi/blob/v19.9.1/packages/coding-agent/src/task/executor.ts#L6534-L6572) does this before child/grandchild turns and before warm revive replay (5469–5475). [Emit](https://github.com/can1357/oh-my-pi/blob/v19.9.1/packages/coding-agent/src/utils/event-bus.ts) enters listeners synchronously. Reload reuses the event but disposes old subscriptions before rebinding (runner 1509–1536; [loader](https://github.com/can1357/oh-my-pi/blob/v19.9.1/packages/coding-agent/src/extensibility/extensions/loader.ts#L693-L705) may reuse the old factory).

Limit: runner 1463–1488 can suspend an installed guard without shutdown or disposal. No start witness proves active participation under live disabling. Keep all guards enabled; if live suspension must work, require a runner-provided active-binding check before abstention, otherwise retain standalone enforcement. No guarantee for a disabled guard set.

Interactive main [awaits a fresh start](https://github.com/can1357/oh-my-pi/blob/v19.9.1/packages/coding-agent/src/modes/controllers/extension-ui-controller.ts#L512); [cold revival](https://github.com/can1357/oh-my-pi/blob/v19.9.1/packages/coding-agent/src/task/persisted-revive.ts#L630-L637) also initializes before replay. Neither revival restores a grant.
### Authority

Use one private attachment identity per physical root; refuse a second live attach. Grant only after handshake. Pin child bindings to the then-current owner at start, never a later replacement. No attachment means no protected grant, not loss of read-only behavior. On failed readiness, disconnect or main shutdown synchronously invalidate that owner, request, scoped rows, pending starts and delegates before asynchronous close. Child shutdown never revokes main. No reconnect, counter or public channel access.

Reuse parent, scope, call/index, child and duplicate checks. Recheck owner and row after awaits before publishing or deleting. Bind the started session synchronously; require `nestedActor` and live marker for every production workspace use including root disclosure, not mere `delegatedWorkspace` lookup. Distinguish absent production authority from read-only intent. Set closing before handback; settle once on exact terminal despite multiple observers. Keep uncertain launches closed against retry and retain durable evidence. Old bindings cannot act on replacement rows.

```yaml
preparation_targets: []
no_preparation_rationale: Existing extension factories, native hooks and host fixtures expose both failures without a scaffold or cleanup.
```

```yaml
knowledge_bootstrap: false
knowledge_targets:
  - capability: harness.core-admission
    doc: .agents/domain/harness/core-admission.md
    operation: update
    capture_class: new_behavior
    tasks: [TASK-002, TASK-004]
knowledge_registry_changes:
  - capability: harness.core-admission
    doc: .agents/domain/harness/core-admission.md
    operation: extend_sources
    sources: [.omp/extensions/advisor-reconciliation-gate.mjs, .omp/extensions/nested-delegation-guard.mjs]
    tasks: [TASK-002, TASK-004]
no_knowledge_rationale:
  - capability: harness.core-owner-recovery
    code: docs_still_accurate
    capture_class: mechanical
    paths: [.agents/scripts/knowledge-core-task-guard.mjs]
    note: Local attachment fencing does not change durable owner recovery, replacement or replay.
  - capability: harness.advisor-reconciliation
    code: docs_still_accurate
    capture_class: mechanical
    paths: [.omp/extensions/advisor-reconciliation-gate.mjs]
    note: Factory wiring does not change advisor enrollment, evidence, ledger or checkpoint semantics.
```

The existing admission row already covers the boundary, core guard and sole writable core test. No other verification file changes. [Owners and order](tasks.md) · [Verification](verification-plan.md). Implementer returns `node --check` for each changed production module and documentation coverage. Ship together; quiesce writers and restart OMP from the checkout root. On failure stop protected work, inspect unsettled operations and restore just this coordinated delta, then restart. No migration, marker deletion, config reset or replay.
