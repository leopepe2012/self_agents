# Flexible guards 3b implementation plan

**Goal:** Run sequential S units without turning order into authority. **Architecture:** Extend the existing Python v6 checked projection, immutable receipt chain and aggregate. Keep the same slot policy, CAS publication, role boundaries and retained readers. No new dependency or ledger. [Spec and review defaults](spec.md) · [Tasks](tasks.md) · [Verification](verification-plan.md) · [Exploration §§1–7](../../../orchestration/runtime/wf-feat-flexguard-s3b-20261214-evidence/handoffs/explorer-s3b.md)

```json
{
  "planning_trace_version":1,
  "change_map":[
    {"id":"CHG-001","action":"modify","paths":[".agents/scripts/knowledge_activation.py",".agents/scripts/check_knowledge_targets.py",".agents/scripts/knowledge_provenance.py"],"requirement_refs":["REQ-001","REQ-003","REQ-005","REQ-007","REQ-010"],"intent":"Bind projection rules to verified profile at plan check, binding, retention and historical source validation. Keep standalone guards. Enforce the checked post-writer pending permission."},
    {"id":"CHG-002","action":"modify","paths":[".agents/scripts/knowledge_execution_units.py"],"requirement_refs":["REQ-001","REQ-002","REQ-003","REQ-005","REQ-006","REQ-007","REQ-010"],"intent":"Admit fresh S units, project ordered transfers, retain edit proofs, enforce active owner, dependency, freshness, repair, carry and aggregate rules."},
    {"id":"CHG-003","action":"modify","paths":[".agents/scripts/knowledge_staging_schedule.py"],"requirement_refs":["REQ-003","REQ-005","REQ-006","REQ-010"],"intent":"Separate S writer dependencies from aggregate completeness. Derive pending authority and later work from the committed prefix."},
    {"id":"CHG-004","action":"modify","paths":[".agents/scripts/knowledge_core.py",".agents/scripts/knowledge_recovery.py"],"requirement_refs":["REQ-001","REQ-002","REQ-003","REQ-005","REQ-006","REQ-007","REQ-010"],"intent":"Integrate checked units, qualified POST retry, debt stop, settlement and editor evidence. Replay the identical prefix, slot and authority in recovery."},
    {"id":"CHG-005","action":"inspect","paths":[],"requirement_refs":["REQ-002","REQ-004","REQ-005","REQ-008","REQ-009"],"intent":"Preserve workflow_definition, knowledge_worktree, knowledge_retry_policy, knowledge_correction_lineage, knowledge_return_correction, knowledge_plan_trace, knowledge_transition and knowledge_transition_history. They consume existing locks, derived slots, exact paths and aggregate."},
    {"id":"CHG-006","action":"modify","paths":[".agents/orchestration/contracts/RUNTIME_CONTRACT.md",".agents/orchestration/contracts/PLANNING_CONTRACT.md"],"requirement_refs":["REQ-001","REQ-002","REQ-003","REQ-005","REQ-006","REQ-007","REQ-010"],"intent":"Extend the S operating table and qualify the planning contract's unprofiled-only, pair and carry restrictions. Preserve legacy rules."},
    {"id":"CHG-007","action":"modify","paths":["docs/domain/harness/core-admission.md","docs/domain/harness/knowledge-intent-binding.md","docs/domain/index.md"],"requirement_refs":["REQ-001","REQ-003","REQ-005","REQ-006","REQ-007","REQ-010"],"intent":"Capture the S admission and binding changes in existing capabilities and map previously unmapped unit, test and planning paths."}
  ]
}
```

## Delivery, not product enrollment

One unprofiled implementer dispatch owns all changes. Projection, accounting, authority and retained evidence must agree on the first published result. Splitting them would create incomplete intermediate readers and unnecessary transfers. Use one required unit to stage the existing knowledge obligations, not S to deliver itself.

```yaml
preparation_targets: []
no_preparation_rationale: Existing activation, dispatch and historical interfaces accept fixture inputs. No production scaffold or prior cleanup is required.
```

```yaml
execution_units:
  - unit_id: TASK-002
    state: IMPLEMENTATION
    role: implementer
    required: true
    dependencies: []
    change_ids: [CHG-001, CHG-002, CHG-003, CHG-004, CHG-005, CHG-006, CHG-007]
    paths: [.agents/scripts/knowledge_activation.py, .agents/scripts/check_knowledge_targets.py, .agents/scripts/knowledge_provenance.py, .agents/scripts/knowledge_execution_units.py, .agents/scripts/knowledge_staging_schedule.py, .agents/scripts/knowledge_core.py, .agents/scripts/knowledge_recovery.py, .agents/orchestration/contracts/RUNTIME_CONTRACT.md, .agents/orchestration/contracts/PLANNING_CONTRACT.md, docs/domain/harness/core-admission.md, docs/domain/harness/knowledge-intent-binding.md, docs/domain/index.md]
```

Submit this v2 schedule as workflow-owned evidence before approval. Only the PRE checkpoint may defer verified obligations. Require accepted PRE, substantive implementation, passed compile, debt-free writer and aggregate before final TESTING.

```json
{"contract":"knowledge-staging-schedule/v2","writer_unit_id":"TASK-002","allowed_before_writer_units":[],"allowed_before_writer_checkpoints":["PRE_IMPLEMENT_TESTING"],"must_reconcile_by":"IMPLEMENTATION_EXIT"}
```

## Decisions and order

**DEC-001 — Admission before allocation.** Carry the verified `s_profile(k)` context through activation's `projection_receipt`, checked `bind_intent`, `retain_source`, live core and historical provenance `verify_retained` → `verify_source`. Default context remains legacy. Recompute from retained bytes, scope and original profile, not caller flags or today's switch. Check the same rules in `require_supported_execution` at review, bind and reopen. Keep the projection shape if possible. No new plan field implies authority.

Admit only fresh S with no previous intent or revision proof. Unstaged units need disabled/no-capture knowledge. Logical staging requires enabled obligations, exact candidate digest, PRE checkpoint coverage and valid dependency graph. Preserve `unit_staging_not_enabled` and `execution_units_not_enabled` elsewhere. H-1: standalone read/bind/reconcile, reapproval, partial-frontier diagnostic and legacy-only checks remain closed. Do not extend migrations or post-allocation revisions. A missing declaration still uses the implicit slot.

**DEC-002 — One path, one ordered chain.** Extend `projection` and the pair-specific `handover_owners` consumers for S. Derive each path's unique order from dependencies, never declaration order or IDs. Require one initial owner, mandatory co-owners, and an explicit `handover_paths` entry plus direct dependency on the immediate predecessor at every hop. Reject branching, ambiguous order, missing edges, cycles, case aliases, reuse-only overlap, reverse staging transfers and any knowledge handover. Retain regular-file identities for transfers. Preserve two-owner behavior outside S.

**DEC-003 — Verified edits, not declared edits.** Pin S unit edit evidence at ordinary settlement with the existing immutable receipt. Derive the ordered list from the intent's closed prefix plus the current verified delta. Store a per-receipt increment bound to the previous history and expose the derived per-path view at aggregate. No mutable second source. For each declared path, `original_unit` is the initial responsible unit, `latest_edit_unit` is absent until a verified edit. Retain unit, dispatch/slot/attempt, entry, repair identity, baseline and before/after identity for each edit. Include private paths and failed reconciled edits. A no-op transfer changes authority, not the editor. Never infer a write from permission, revalidation, missing evidence or a retry alone.

Cross-check exact actual paths against committed diagnostics, original unit scope and snapshots. Rebuild the chain by dispatch identity and path from verified records, not the supplied list. Recompute on `historical_stage`, `satisfied_receipts`, `_handover_frontier` and `aggregate`. Compare every retained increment and aggregate with the exact prefix. Duplicate identity and digest are inert. Refuse conflicts, omissions, reordered or substituted edits. Transition readers already compare the whole aggregate. Preserve their interface.

Require the effective owner's authority, current predecessor proof and exact latest bytes for transfer, repair or existing recovery/undo. A failed successor retains its actual frontier for same-owner retry, never completion. At settlement use the pinned active baseline only for the applicable transfer. Keep all other paths fresh. An unrelated edit or uncertain recovery stops before overwrite. Never restore user bytes from an old owner snapshot. Coverage and reconciliation use the union of verified edits with attribution, not just the last unit's delta. This is not a new undo route.

**DEC-004 — Slot accounting.** Use `dispatch_fields`, v2 `logical_slot` (workflow, originating entry, implementer, unit) and separately pinned intent. Fix the profiled loop in `knowledge_recovery.historical` at 1179–1186 to use `slot_arguments(boundary)` on the original history prefix, like transition history. Preserve implicit derivation and reject partial/forged unit identities. Require exact paths, dependency receipts, idle parent and delegated writer, closed boundary/claim/review and checked baseline before another dispatch. Replay chronological exclusivity, not today's locks as past evidence.

Reuse slice-3 reservations, `allocation_category`, `require_capacity`, S capacity and correction lineage. No new counter. Untargeted first assignment consumes dispatch/execution only. A targeted repair, even at ordinal one, spends one correction in its own slot, one workflow dispatch and one round per distinct root. A correction child inherits its parent's unit slot. Never debit the publication again. Use pinned limits including reserved executions, verified nonexecution, task retries and exact grants. Preserve global root IDs, spend, checkpoint and no-progress window across units and entries. An accepted same-slot return cannot run again. Budget stops use §5.4, not ordinal refusal.

**DEC-005 — Writer frontier and G-1.** For S only, `check_unit_frontier` exempts earlier IMPLEMENTATION units from `writer_seen`, never PRE checkpoints. At prepare, claim, settlement and replay, `require_writer_frontier` requires the writer's declared transitive dependencies, not all mandatory earlier units. Other units still need their own dependencies. Later units also require a current accepted debt-free writer. Preserve schedule feasibility and the single mandatory writer covering all docs and the registry when changed.

Before acceptance, earlier units may carry only recognized, monotone pending obligations, including after a failed writer. A failed writer retains only failed-pending authority. After acceptance derive no-deferral from the verified prefix. Align preflight, `reconcile`/`reconcile_intent` checked context, `unit_debt_checkpoint` and retained debt validation. Never trust a request's pending flag. Reject pending, rollback or failed reconciliation before publishing success. Surface the offending unit, obligations, evidence and safe options in the guard diagnostic and recovery assessment. Preserve the original boundary, actual edits and reservations until existing owner recovery reconciles them. No second writer, automatic grant, fabricated receipt, defer of mandatory evidence or BLOCKED transition. Ask for an applicable grant, authorized redirect/replan or cancellation. A grant changes only capacity. Resume only after verified resolution and fresh admission. If unresolved, retain the fence and use existing detach/isolation or settled cancellation.

At exit `aggregate` still requires every mandatory unit and dependency, fresh editor frontiers, accepted writer and successful debt-free writer and latest receipts. `implementation_exit_aggregate` keeps the live preflight. Do not reconcile knowledge separately per unit.

**DEC-006 — Two POST routes.** In `check_dispatch_schedule` the logical branch returns before the physical-ID exception. For an S same-entry TESTING retry, derive the actual accepted writer dispatch from the designated unit and verified prefix before the failed tester. Apply the existing qualified predecessor and `flex_retry_authority` checks there, including tester-open identity, unchanged intent, approval, plan, scope and verification. No invented `writer_dispatch_id`, ordinal-two limit or exception for rejection, abandonment or recovery-only evidence. Keep ordinary nonexecution recovery distinct. Apply identical checks at claim and replay.

An actual `production_failure` transition starts a new IMPLEMENTATION entry instead. Keep `staged_repair_proof` with exact latest failed reconciled POST, preceding debt-free aggregate, writer and same intent. Preserve opt-in for staged repair and require each shared successor's `allow_dependency_revalidation`. Replace pair-count restrictions for S only. Keep unstaged disjoint repair rules. Repair slots derive from the new entry, never renew deferral or reset root spend. Refuse a repair that supersedes an already allocated dependent or later frontier.

Allow a still-current shared predecessor completion to carry across this proven repair entry. Verify its original slot, transfer chain through the previous aggregate, effective file identity and dependency receipts. Thus B can repair its own latest P without A editing again. No backward transfer without approved authority. A current attempt shadows old success. A changed dependency invalidates downstream receipts. Require fresh substantive delivery or existing opted-in zero-delta revalidation with superseded dependencies, matching predecessor frontier, unchanged other regular files, pinned baseline, passed compile and new reconciliation. Revalidate the writer when invalidated. Later repair needs a current accepted writer. Keep aggregate and ordinary current-entry success mandatory.

## Contracts, capture and rollout

Extend the S operating table with profile, stage/position, evidence/lifecycle, action, charge and replay for DEC-001–006. Include before-arm crash, held reservation, committed duplicate, changed request, concurrent edit, debt stop and recovery. In PLANNING_CONTRACT qualify only the affected projection, handover and POST paragraphs. Keep the unprofiled runtime paragraph intact.

```yaml
knowledge_bootstrap: false
knowledge_targets:
  - capability: harness.core-admission
    doc: docs/domain/harness/core-admission.md
    operation: update
    capture_class: new_behavior
    tasks: [TASK-002]
  - capability: harness.knowledge-intent-binding
    doc: docs/domain/harness/knowledge-intent-binding.md
    operation: update
    capture_class: new_behavior
    tasks: [TASK-002]
knowledge_registry_changes:
  - capability: harness.core-admission
    doc: docs/domain/harness/core-admission.md
    operation: extend_sources
    sources: [.agents/scripts/knowledge_execution_units.py, .agents/tests/test_knowledge_core.py]
    tasks: [TASK-002]
  - capability: harness.knowledge-intent-binding
    doc: docs/domain/harness/knowledge-intent-binding.md
    operation: extend_sources
    sources: [.agents/orchestration/contracts/PLANNING_CONTRACT.md]
    tasks: [TASK-002]
no_knowledge_rationale:
  - capability: harness.core-owner-recovery
    code: docs_still_accurate
    capture_class: new_behavior
    paths: [.agents/scripts/knowledge_core.py, .agents/scripts/knowledge_recovery.py, .agents/scripts/knowledge_provenance.py]
    note: Unit slots and diagnostics preserve the original owner, lock, recovery proof and isolation rules.
```

Update both seven-section documents with the S decisions, entry points, limits and relative history links. Keep existing registry identities. Preserve the F and S holds. No live switch, restart, migration or commit. Require compatible readers, separate installed acceptance, same-revision CI and release authorization before any later rollout. On regression keep creation disabled and preserve pinned readers, evidence, owner locks and user bytes through drain or isolation. No downgrade. Stop for scope revision if another writable path is necessary.
