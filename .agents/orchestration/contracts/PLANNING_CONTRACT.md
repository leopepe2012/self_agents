# Workflow Planning Contract

Archived copies are never active guidance or validator input.

## Clarify Before Selecting a Workflow

Normalize the request, normally with `req_analyzer` for external documents, issue links, mixed intent or incomplete requirements. Establish primary and secondary types, outcome, defect versus new behavior, existing changes, evidence, user questions, constraints, scope and acceptance. Clarify any gap that could change routing, scope or approval.

## Workflow Selection

Follow the requested outcome, not the proposed technical solution. Record the choice and its evidence in `metadata.additional_context.workflow_selection`.

| Workflow | Select for |
|---|---|
| `wf_quick_update` | A small, bounded, non-feature update likely to stay low risk: narrow bug or regression fix, configuration or mapping update, small maintenance, behavior-preserving refactor. |
| `wf_feature_development` | Creating or changing behavior: feature, enhancement, UI/UX, new runtime behavior, integration, schema, configuration or operational capability, or a refactor tied to an approved behavior or architecture change. |
| `wf_bug_resolving` | Correcting behavior that has an expected contract: bug, regression, incident needing code changes, or an issue with reproduction steps and an expected result. |
| `wf_code_review` | An existing Git change set (staged, unstaged, committed or untracked) where review, re-review or turning findings into fixes is the entry point or main deliverable. Feature and bug workflows already contain review. |

- **Quick update** is excluded when a new user/system capability or material public-contract, compatibility, schema/data, security, transaction/concurrency, messaging/cache/distributed-state, dependency, infrastructure/deployment or broad cross-module risk is already known. An unknown exact target is no obstacle.
- **Bug** includes suspected bugs, which stay in analysis or exploration until defect and expected behavior are clear. A defect needing normal investigation belongs here, not in quick update.
- **Mixed:** split a feature and a bug into independent instances unless one is strictly required to complete the other. Changes supplied only as bug evidence select `wf_bug_resolving`; asking whether they are safe or correct selects `wf_code_review`. If review finds a requirement gap rather than a code defect, pause remediation and create a separate feature or bug workflow.
- The selected `WORKFLOW.md` owns context sufficiency, bug complexity, planning profile and later escalation. No light path removes a gate.

## Optional Semantic Decision Support

After existing guards, prefer available lightweight advice (e.g. Jev) that simplifies a bounded ambiguity: one narrow question, verified facts, explicit gaps. No provider, setup or discovery is required; if unavailable or inconclusive assess normally without retry. Advice is neither evidence nor authorization.

## Optional Independent Thinker

Dispatch read-only `thinker` for requested independent analysis, solution review or alternatives, an architecture second opinion, material trade-offs, hidden assumptions, compatibility or failure modes, a preapproval design challenge, or competing workflow directions. Give a self-contained problem, verified evidence, constraints and the exact question. It only recommends: no state change, approval, execution or plan/review ownership. Retain material challenges and return them to the owner.

## Supplied Implementation Plan Reuse

- Keep the supplied plan as source. `req_analyzer` classifies it `reusable`, `reusable_with_targeted_revisions`, `not_reusable` or `blocked_by_missing_evidence`; exploration verifies its file, symbol, dependency, test, migration, rollout and risk claims.
- After required exploration and design confirmation, normalize reusable decisions into the four artifacts before approval, without regenerating them. Planner revises bounded gaps in place and summarizes them. Replace only a materially incompatible, unsafe, obsolete, contradictory or decision-incomplete plan and record why.
- Code changes need separate deterministic tester-ready verification whose `verification_mapping` covers every core requirement, behavior, observable interface and expected result. Planner revises an incomplete mapping, repairing only verification if production decisions stand.
- Even unchanged reuse needs user approval before production/test mutation. Support writes never confer approval.

## Planning artifacts

- Dispatch planner with `write_intent: planning_docs` and a captured baseline, in the project's planning location inside the workspace. It persists four Markdown files; record `artifacts.{spec,implementation_plan,tasks,verification_plan}`. Existing plan keys alias the implementation plan, which excludes tester verification. Only an explicit user no-write request permits `write_intent: none` and a four-part pathless handoff.
- Extend existing artifacts; never replace references or add states. `planner.md` owns format, new-package `<TYPE>-NNN` IDs and change map. Preserve supplied, in-flight and historical IDs and aliases; do not migrate runtime schemas.
- Before dispatch read the current artifacts; send exact refs, task/requirement IDs, intent, constraints and outputs for dependency-ready, unblocked work only. Afterwards update status, blockers and evidence.
- Neither a checkbox nor a self-report proves completion. Route scope, acceptance or plan changes through planner and approval. On resume reconcile references and tasks with runtime evidence. Report spec IDs against tasks, verification and review; never mark partial or open requirements completed.

### Plan readiness check

Before `plan_ready`, `quick_plan_ready` or routing a reused plan to `PLAN_REVIEW`, the orchestrator checks the four artifacts (or the requested no-write handoff):

- **Traceable:** scope and approved requirement/finding refs agree across spec and tasks.
- **Actionable:** the change map has verified targets, actions, effects and requirement links.
- **Sufficient:** decisions, invariants, dependencies and risks let `implementer` proceed without redesign or prescribed routine code.
- **Minimal behavior-first PRE:** each approved core obligation has a Given–When–Then observable outcome, traceable IDs and a verified existing-check/coverage-gap disposition. Merge only genuinely equivalent mappings. Reuse → extend → create; an uncovered approved behavior, not method calls or coverage percentage, justifies a new test artifact. Direct component checks stay valid for directly changed approved behavior, public contracts, evidenced defects or approved material risk. Keep POST-only regression out unless approved as core.
- **Deterministic:** a separate `verification_plan` gives every expected result, so `tester` invents none.

A material gap means not ready: use clarification, exploration, planner revision or a blocker, never an orchestrator-made design. Keep detail proportional to the profile.

### Ordered PRE units and partition proposal

`verification_plan` declares ordered units; execution follows [multi-unit PRE](./RUNTIME_RECOVERY_CORRECTION.md#multi-unit-pre). For each delivery PRE unit give `unit_id`, vector/check IDs, selector, `inputs`, `test_write_scope` and `required`/`optional`. Prefer existing tests run by selector; add tests only for new behavior or named edge cases. Keep units small and bounded. Each approved PRE vector is in exactly one unit, together covering every PRE obligation. No units means one default unit.

`verification_plan.pre_test_partition_proposal` (format in `planner.md`) is an optional, dormant hint; sequential PRE without it is no gap. The orchestrator decides under `PRE_TEST_PARTITIONER.md`. Neither it nor a passing `.agents/scripts/validate_pre_partition_proposal.py --plan <normalized-verification-plan.json>` proves independence or authorizes parallel runs. Units and proposals never change obligations, expected results or POST selection.

## Codebase preparation declaration

A nonempty `preparation_targets` lists each new approved PRE surface, or an existing scaffold to reconcile with approved cleanup/replacement scope. Use single-line scalars and flat lists, never folded or literal YAML such as `>-`:

```yaml
preparation_targets:
  - surface_id: payment-refund
    path: src/refund.py
    kind: method
    signature: refund eligibility check
    task_ids: [TASK-001]
    obligation_ids: [VP-001]
```

- No work: `preparation_targets: []` plus a nonblank single-line `no_preparation_rationale`. A missing legacy or valid empty declaration means no preparation only when no required reconciliation or cleanup remains.
- Null, non-list, duplicate, incomplete or rationale-conflicting declarations are malformed. Revisions state scaffold retention, cleanup ownership or replacement.
- A reconciliation target names the surface/path, nonblank disposition, task IDs and existing report (`report_ref` or `reconciliation_report_ref`). The orchestrator verifies approval, ownership and actual cleanup by the ordinary guard and boundary evidence. Only an explicit disposition may omit a surviving manifest entry or gap; a generic report never accounts for a missing new surface.
- The optional planning validator checks shape, `activation-plan` exact scope; neither gives authority.

## Knowledge declaration

Only for pinned-v5 v1 delivery instances; v6 uses the next section. An existing `.agents/domain/index.md` enables it, reevaluated at each checkpoint. Match exact planned production and verification paths to index source globs or doc paths. Give each touched capability exactly one decision, in one fenced block of the implementation plan:

```yaml
knowledge_targets:
  - doc: .agents/domain/shop/coupon.md
    capability: shop.coupon
    operation: update
    tasks: [TASK-001]
no_knowledge_rationale:
  - capability: shop.order
    code: no_behavior_change
    note: Renames a private helper without changing a rule.
```

- `create` a first doc, `update` an existing one; complete a missing or incomplete row in the same diff. A path outside `.agents/domain/` matching no row needs a new capability (row and doc) or `unmapped` / `no_capability`. Indexed capabilities allow only `no_behavior_change` or, with complete row and existing doc, `docs_still_accurate`. Each rationale has a one-sentence note; empty targets need at least one. Revisions replace the block in place.
- For `wf_quick_update` the block directly follows `quick_execution_brief`, no heading or prose between.
- Before `PLAN_REVIEW` run `python .agents/scripts/check_knowledge_targets.py plan --root . --implementation-plan <path> --planned-path <path> ...`, one `--planned-path` per exact path. Exit 0 passes or is not enabled; 1 returns to planning; 2 is unusable input and blocks; nonzero never permits approval routing.
- A plan introducing the index includes the declaration. If the index appears after approval without one, the next `result` or `complete` check fails: revise and reapprove.

<a id="knowledge-v2-capture-and-prospective-planning-inactive"></a>

### Knowledge v2 capture and prospective planning

- Resolve capability identity in normal analysis and reuse existing IDs; never invent one because a file is unmapped.
- Capture durable new business/system or technical/operational behavior, never by legacy deferral or no-capability. For legacy-only work capture verified evidence at hand or explicitly defer; never explore solely for legacy docs or backfill. Never defer a contradiction the change introduces. Planner classifies, orchestrator/reviewer challenge; the checker verifies consistency, not truth.

Use one fenced YAML block starting with `knowledge_bootstrap`, flat fields and inline flow lists (quote scalars when needed), placed as in v1 for quick update:

```yaml
knowledge_bootstrap: true
knowledge_targets:
  - capability: payment.refund
    doc: .agents/domain/payment/refund.md
    operation: create
    capture_class: new_capability
    tasks: [TASK-003]
knowledge_registry_changes:
  - capability: payment.refund
    doc: .agents/domain/payment/refund.md
    operation: register
    sources: [src/payment/refund/**, tests/payment/refund/**]
    tasks: [TASK-003]
no_knowledge_rationale:
  - capability: unmapped
    code: no_capability
    capture_class: non_capability
    paths: [scripts/build-helper.sh]
    note: Build-only change without durable capability impact.
```

- **Targets** (required, `[]` if empty): exact planned doc path, complete matching prospective row, class `new_capability` (create plus new registry identity), `new_behavior` (create a missing legacy doc or update) or `legacy`. `mechanical` and `non_capability` are rationale-only.
- **Registry**, one operation per capability: `register` adds or completes a row and keeps populated mappings; `extend_sources` only adds mappings to a complete row. No delete, rename, narrow or merge. Include the exact index path iff changes are declared; bootstrap is true iff a missing registry gets a nonempty registration, never an empty index.
- **Globs:** a new glob must match an exact planned source/test path, except declared index-only legacy registration/extension; retained mappings need no new survey. New doc paths and globs must round-trip through the three-column Markdown index table (`Capability | Doc | Sources`). Avoid broad globs; semantic review applies.
- **Rationales** (capability, code, capture_class, exact paths, evidence-based note): `no_capability` is unmapped mechanical/non_capability; `no_behavior_change` indexed mechanical; `docs_still_accurate` needs a nonempty doc and complete prospective row, with new_behavior/legacy/mechanical; `legacy_deferred` is legacy, unmapped or undocumented.
- Never give a capability both rationale and target. One rationale per indexed capability; several unmapped ones need nonoverlapping exact paths. A registry-only change needs `docs_still_accurate`, not a fabricated edit. An empty paths list is only for legacy registration/extension with the index as sole mutation and waives no source path.
- **Paths:** pass exact production, verification and persistent knowledge paths, not planning/runtime controls; tests, scripts and hidden directories are not exempt. Decide every capability matching baseline or prospective globs and give every unmapped path an exact rationale. New files need not exist.
- **Modes:** in auto a missing registry is an empty baseline; disabled or uninitialized opt_in returns not_enabled. Only an explicit opt-in initialization proposal adds `--propose-opt-in-bootstrap`; its `opt_in_approval_required` enables nothing. Repair a malformed registry within bounds or block.

Preview: `python .agents/scripts/check_knowledge_targets.py prospective --root . --contract v2 --implementation-plan <path> --planned-path <path> ...` (optional `--policy-snapshot <relative-path>`). Exit 0 is a successful preview, also when not enabled or without capture; 1 findings; 2 unusable input. Output shows `baseline_registry` and `prospective_registry`. It writes nothing and is neither approval evidence nor authority.

Before approval, also for supplied plans, the [core scope/semantic plan check](./RUNTIME_CONTRACT.md#default-v6-core-lifecycle) (scope-plan, activation-plan) is mandatory; keep the exact receipt. After approval bind the exact reviewed plan SHA-256, scope, policy snapshot and pre-first-mutation baseline with activation-intent/bind; v6 uses no other sequence. Revalidate even on `plan_revision_ready` or remediation approval routes. A cumulative revision:

- keeps plan path, aggregate baseline and all previous paths, targets, mappings and rationales (additions allowed), and supplies the previous hash-pinned intent;
- promotes a rationale to a stronger target only by new explicit approval, with `--supersede-rationale <canonical-rationale-sha256>` on plan check and bind; erases nothing covered or obliged;
- retains previous intent and latest accepted result by immutable refs and digests; the last accepted registry is the transition floor, not a new baseline;
- is blocked by conflicting or unreconciled mutations, needs explicit approval for changed knowledge scope, and reuses approval only when it genuinely covers the revision.

## Sequential execution unit projection

An optional dedicated fenced YAML `execution_units` list in the checked plan maps task IDs to exact paths and CHG IDs. Entries have `unit_id`, `state`, `role`, `required`, `dependencies`, `change_ids`, `paths`. Supported: fresh or explicitly reapproved PRE-stage unprofiled IMPLEMENTATION / implementer plans with nonempty exact paths and acyclic declared dependencies.

- Only the digest-pinned projection of approved plan bytes counts; checklists and natural-language inference never authorize mutation. Each dispatch supplies its `execution_unit_id` and full exact unit scope; the core derives the stable v2 logical slot and verifies dependency receipts and current file identity.
- Completion needs a substantive verified delta and passed compile; no-op completion is not inferred.
- Exception: a dependent unit with approved `allow_dependency_revalidation: true` (disjoint unstaged execution, never shared or staged) may finish with zero delta on a genuine POST `production_failure` re-entry, given a prior accepted same-intent unit, superseded dependency receipts, unchanged regular files on every unit path and a matching pinned dispatch baseline without missing sparse entries. It needs a new verified return, passed compile, no blocking gaps and reconciliation; historical validation rederives the retained prior receipt/dependency proof.
- Stage exit needs all mandatory units and their dependency closure. Plans without the list keep existing behavior. Unsupported intent revisions, unapproved shared paths and profiled execution fail closed.
- `reuse_only_paths: [exact/path]` (optional) are read-only references, no proof of a case. They appear in no unit's `paths`, case aliases included, and no broader approval makes them writable; reconciliation and exit refuse changes.
- `task_ids` (optional) groups canonical TASK-NNN identities (with CHG-NNN IDs) under one unit; every task has one owner and a TASK-named unit keeps its own. Default: the unit ID is the task.
- A declaration without one of these optional fields keeps its original receipt shape and bytes; never serialize the inferred default.

### Logical knowledge staging v2

A fresh checked explicit-unit plan with knowledge obligations may submit this as workflow staging evidence:

```json
{"contract":"knowledge-staging-schedule/v2","writer_unit_id":"TASK-002","allowed_before_writer_units":["TASK-001"],
 "allowed_before_writer_checkpoints":["PRE_IMPLEMENT_TESTING"],"must_reconcile_by":"IMPLEMENTATION_EXIT"}
```

- One mandatory implementation writer covers every declared knowledge doc and registry obligation. Checkpoints match the required PRE route, including a declared PREPARE_CODEBASE. All writer dependencies are approved before it; earlier units cannot depend on it or on unapproved earlier units.
- Feasibility authorizes nothing; binding and live/historical readers rederive it from the original checked plan bytes. The standalone checker cannot bind or authorize logical pending results.
- Identities are units and checkpoints, not attempts; only earlier ones may defer. A failed writer closes that frontier, not the debt, and retries in its original slot under bounded retry policy. Admission needs satisfied, fresh receipts for all required earlier work, including optional ancestors of mandatory units.
- `knowledge-unit-debt/v1` binds actual preflight/result obligations to the exact schedule, intent, boundary and previous committed result. Only recognized pending doc/registry obligations in approved paths survive; fulfilled ones never reopen. A failed writer with debt settles only as a failed result. Earlier units may complete while retaining approved debt.
- IMPLEMENTATION exit needs mandatory unit closure, an accepted nonpending writer receipt, a nonpending latest result and fresh actual preflight. Historical replay rederives retained debt and aggregate proof without current Git.
- Legacy physical-ID schedules stay readable. Logical revisions/amendments and unverified profile adapters fail closed; nothing migrates automatically.

### Ordered shared-path handover

Two mandatory IMPLEMENTATION units may share an exact writable path only if the successor declares `handover_paths: [exact/path]` and directly depends on the first owner. Other overlap, case aliases, third owners and implicit transfer are refused. This lane is non-staged (no knowledge staging); knowledge docs and the registry never transfer.

- Every transferred path needs a regular-file identity in the pinned sparse dispatch baseline before arm and before and after each attempt; deletion is unsupported.
- The successor receipt's `knowledge-unit-handover/v1` binds the exact predecessor receipt, original dispatch baseline, slot/attempt and actual before/after shared-file identities. Admission and terminal replay verify the ordered baseline chain.
- Aggregate freshness uses the latest verified successor identity and never ignores stale shared bytes. During settlement only the active successor's declared handover paths use its pinned baseline; all other dependency paths must stay fresh.
- A failed reconciled successor keeps its file frontier for same-slot retry, not completion. Only one mutation boundary may be outstanding.

### PRE execution-unit reapproval

Before any implementation allocation, an unprofiled debt-free plan may replace its checked unit mapping through the PRE scope-change return, planning and explicit `PLAN_REVIEW` reapproval. The plan check's `knowledge-pre-unit-revision/v1` binds the exact predecessor intent, plan and result, original and new projection digests and the ordered closed-history digest/count; historical provenance rederives it from retained bytes. Binding needs a different recorded approval and that exact reviewed check. Refused: same-approval direct revision, legacy-to-explicit migration, removing the mapping, any prior implementation allocation or accepted unit, and outstanding logical knowledge debt. It inherits no unit success, resets no consumed attempt and widens no authority.

### POST production-failure re-entry

On a genuine TESTING `production_failure` back to IMPLEMENTATION, only disjoint non-staged units may carry a committed completion under the same exact intent and projection, if its original slot and retained receipt verify and files and the whole dependency-receipt closure are fresh. Units named in the [failure scope](./RUNTIME_RECOVERY_CORRECTION.md#direct-failure-scope) never carry and need a replacement. Any attempt in the new entry shadows the old completion, so old success never hides a failed attempt. A newer dependency receipt invalidates downstream completion and requires new eligible delivery. Spent attempts stay cumulative across entries. [Ceilings warn](./RUNTIME_CONTRACT.md#ceiling-warnings), not refuse work. Exit needs a successful return in the current entry.

### Successor rewind re-entry

After a published `successor-rewind` into IMPLEMENTATION a unit keeps its completion only as the current accepted head, with paths disjoint from every other owner, an unstaged plan, unchanged intent, projection and dependency receipts, and fresh files. Other completions never carry; deliver those units again where admission permits. A staged plan keeps its writer deadline: after a writer attempt an earlier unit cannot run again, so cancel or start separately approved work. No zero-delta revalidation, staged repair or migration follows.

Exit needs a current accepted return from a required unit, or from the optional unit the correction withdrew; carried results alone never exit. See [stale cutoff and rewind](./RUNTIME_RECOVERY_CORRECTION.md#stale-cutoff-and-rewind).
