# Workflow Planning Contract

This is a mandatory workflow contract. The orchestrator must read and apply it when the condition in `ORCHESTRATOR.md` requires it. It is canonical active guidance; the backup archive is never a validator input.

## Codebase preparation declaration

An implementation plan may declare `preparation_targets: []` with `no_preparation_rationale`. A nonempty declaration identifies each new approved PRE surface (stable ID, path/symbol, kind, approved shape, task and obligation references), or an existing-scaffold reconciliation target with approved cleanup/replacement scope. Missing legacy and valid empty declarations are no-preparation only when no required reconciliation remains; null, non-list, duplicate, incomplete, or rationale-conflicting declarations are malformed. Revisions must state scaffold retention, cleanup ownership, or replacement and cannot use an empty declaration to bypass required cleanup.

Use constrained single-line scalar/flat list syntax for preparation targets (no folded or literal YAML scalars such as `>-`). For example:

```yaml
preparation_targets:
  - surface_id: payment-refund
    path: src/refund.py
    kind: method
    signature: refund eligibility check
    task_ids: [TASK-001]
    obligation_ids: [VP-001]
```

For B1-profile explicit empty declarations, use `preparation_targets: []` followed by a nonblank single-line `no_preparation_rationale`. Missing declarations remain legacy no-preparation, subject to cleanup guards. A reconciliation target identifies the existing surface/path, nonblank disposition, task IDs and an existing report reference (`report_ref` or `reconciliation_report_ref`); the orchestrator verifies approval, ownership and actual cleanup. The optional new-package planning validator checks declaration shape; `activation-plan` checks exact prospective scope and pins the normalized identity for B1 instances. Parser success is not preparation authority. A generic reconciliation report cannot account for a missing newly requested surface: only an explicit reconciliation disposition may omit a surviving manifest entry/gap, and B1 requires its approved report path (and fragment when declared) to match the manifest. Semantic cleanup/retention and ownership still require the existing ordinary guard and verified boundary evidence.

## Knowledge declaration

For pinned-v5 v1 instances of `wf_feature_development`, `wf_bug_resolving`, and `wf_quick_update`, the presence of `docs/domain/index.md` enables knowledge checks. Match the exact planned production and verification paths to the index's source globs or capability doc paths. Each touched capability needs exactly one decision in a single fenced block in the implementation plan:

```yaml
knowledge_targets:
  - doc: docs/domain/shop/coupon.md
    capability: shop.coupon
    operation: update
    tasks: [TASK-001]
no_knowledge_rationale:
  - capability: shop.order
    code: no_behavior_change
    note: Renames a private helper without changing a rule.
```

Use `create` for a first-touched capability without a doc and `update` for an existing doc. When the target's index row is absent or incomplete, plan to add or complete it in the same approved diff. A path outside `docs/domain/` matching no index row needs either a new capability (row and doc) or a rationale with capability `unmapped` and code `no_capability`. The only codes for indexed capabilities are `no_behavior_change` and `docs_still_accurate`; the latter requires a complete row and an existing doc. Each rationale has a one-sentence note. Use `knowledge_targets: []` when there are no targets; at least one rationale is then required. A revision replaces the block in place.

For `wf_quick_update`, put the same fenced block directly after `quick_execution_brief` in the implementation plan, without an intervening heading or prose.

Before presenting `PLAN_REVIEW`, run `python .agents/scripts/check_knowledge_targets.py plan --root . --implementation-plan <path> --planned-path <path> ...`, passing one `--planned-path` per exact path recorded for that review. Exit 0 passes or means not enabled. Exit 1 is a finding and returns the work to planning; exit 2 is unusable input/evidence and blocks the check. Neither nonzero exit permits approval routing.

Enablement is reevaluated at each checkpoint. A plan that introduces `docs/domain/index.md` includes the declaration. If the index appears after approval and the approved plan has no declaration, the next `result` or `complete` check fails; return through plan revision and user approval.

### Knowledge v2 capture and prospective planning (inactive)

Default definition-6 delivery uses the v2 declaration below and the mandatory [core scope/semantic plan check](./RUNTIME_CONTRACT.md#default-v6-core-lifecycle). V1 and Batch E pilot procedures are pinned-v5 only. Keep this heading anchor for historical links. The raw preview alone is not approval evidence or authorization to write.

Resolve capability identity within normal analysis/exploration from task intent, verified source paths and existing registry/docs. A feature may extend an existing capability; do not invent an ID merely because a file is unmapped. Capture durable new business/system or technical/operational behavior by default. Reuse existing capability IDs; new durable behavior cannot use legacy deferral or no-capability. For legacy-only work capture useful verified evidence already available, or explicitly defer. No additional exploration solely for legacy docs, inventory, or backfill. A known contradiction introduced by the change is never eligible for deferral. Classification is a semantic judgment by the planner, challenged by orchestrator/reviewer; the checker verifies declared classification consistency, not truth.

For default v6 delivery, a pinned-v5 enrolled pilot or explicit v2 preview, use one fenced YAML block starting with `knowledge_bootstrap`. All item fields are flat; use inline flow lists for `tasks`, `sources`, and `paths` (quote scalars when needed). This restricted grammar avoids a new parser dependency. Example:

```yaml
knowledge_bootstrap: true
knowledge_targets:
  - capability: payment.refund
    doc: docs/domain/payment/refund.md
    operation: create
    capture_class: new_capability
    tasks: [TASK-003]
knowledge_registry_changes:
  - capability: payment.refund
    doc: docs/domain/payment/refund.md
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

- `knowledge_targets` is required (use `[]` when empty). Create/update requires exact planned doc path, a complete matching prospective row, and classification `new_capability`, `new_behavior`, or `legacy`. New capability requires create plus a new registry identity. New behavior may create a missing legacy doc or update an existing doc. `mechanical` and `non_capability` are rationale-only classes.
- Registry changes: `register` adds or completes an incomplete row, preserving populated doc and source mappings; `extend_sources` adds only new mappings to a complete row without changing doc identity. One operation per capability. Include the exact index path iff registry changes are declared; bootstrap is true iff a missing registry is being initialized with a nonempty registration. No empty index on no-capture work. Every newly added source glob must match an exact planned source/test path, except explicitly declared index-only legacy registration/extension; retained mappings in an incomplete row need not be surveyed again. New doc paths and globs must round-trip through the three-column Markdown table. Avoid overly broad globs; semantic boundary review remains required. No delete/rename/narrow/merge.
- Rationale fields: capability, code, capture_class, exact paths, and concise evidence-based note. `no_capability` is unmapped-only with mechanical/non_capability; `no_behavior_change` is indexed mechanical-only; `docs_still_accurate` requires an existing nonempty doc and complete prospective row, with new_behavior/legacy/mechanical; `legacy_deferred` is legacy-only, unmapped or not yet documented. No rationale and document target for the same capability. An indexed capability has at most one rationale; unmapped rationales may be distinct, with nonoverlapping exact paths. A registry-only change requires a docs_still_accurate rationale (no fabricated edit); an empty paths list is reserved for legacy registration/extension when the index is the only proposed mutation, not a waiver for any source path.
- The orchestrator passes the exact proposed production, verification, and persistent knowledge mutation paths, not planning/runtime control artifacts already owned by existing artifact contracts. The preview treats every supplied path as eligible except the special index operation and capability-doc checks; it never blanket-exempts tests, scripts or hidden directories. Match the union of baseline and prospective source globs, require decisions for every matching capability, and require exact path rationale for every unmapped path. New files need not exist. Batch C rehearsal reconciles actual deltas against the same scope and hash-pinned intent; see the runtime contract.
- In auto mode a missing registry is an empty in-memory baseline; in disabled or uninitialized opt_in mode the preview returns not_enabled. For an explicit opt-in initialization proposal only, add `--propose-opt-in-bootstrap`; a successful preview reports opt_in_approval_required and does not enable or authorize the workflow. A malformed registry needs bounded repair or a blocker.

Run `python .agents/scripts/check_knowledge_targets.py prospective --root . --contract v2 --implementation-plan <path> --planned-path <path> ...` with one argument per exact path; optional `--policy-snapshot <relative-path>` follows the status preview contract. Exit 0 means a successful preview (including not_enabled or enabled_no_capture_required), not approval. Exit 1 denotes findings, exit 2 unusable inputs. Output includes baseline_registry and prospective_registry (normalized ID/doc/source maps for inspection, not a second persistent registry) and opt_in_approval_required. No files are written. The implementer must not use this preview as authority; the Batch C intent protocol binds decisions and registry baseline to the approved plan revision. The v1 quick-update declaration placement remains unchanged; for v2 preview use the same placement but start the block with knowledge_bootstrap.

For a v2 enforcement rehearsal, run the prospective preview before approval (enrolled pilots instead run the runtime adapter, including its cumulative revision check); after approval bind the exact reviewed plan SHA-256, scope, policy snapshot and pre-first-mutation baseline via the [intent protocol](./RUNTIME_CONTRACT.md#project-knowledge-v2-enforcement-rehearsal-inactive). Revalidate even on `plan_revision_ready` or remediation approval routes. A cumulative revision uses the same plan path and aggregate baseline, carries all previous paths, targets, mappings and rationales (additions allowed), and supplies the previous hash-pinned intent. A new explicit approval may promote a prior rationale to a stronger capture target using `--supersede-rationale <canonical-rationale-sha256>` on both the pilot plan check and intent binding. All prior paths must remain covered; target/registry obligations cannot be erased. Retain the previous intent and latest accepted result by immutable refs and digests. Conflicting or unreconciled mutations block revision. The last accepted registry state is the allowed transition floor, not a replacement for the original aggregate baseline. Reuse approval only when the existing approval and revision guard genuinely cover the new revision; changed knowledge scope requires explicit approval. For v6 use only the core scope-plan, activation-plan and approval-bound activation-intent/bind sequence in the runtime contract. The standalone preview or intent is diagnostic, not permission to advance.

## Clarify Before Selecting a Workflow

Do not select a workflow from the user's first wording alone. First establish a normalized request brief, normally by using `req_analyzer` when the request contains external documents, issue links, incomplete requirements, or mixed intent.

The clarified brief should identify:

- The primary request type and any secondary request types.
- The intended outcome.
- Whether existing behavior is incorrect or a new behavior is requested.
- Whether a Git change set already exists.
- Available requirement, bug, design, or review evidence.
- Blocking questions that must be answered by the user.
- Known scope boundaries, constraints, and acceptance conditions.

Remain in clarification when a missing fact could materially change the workflow choice, implementation scope, or approval boundary.

## Optional Semantic Decision Support

For bounded workflow ambiguity remaining after existing guards, prefer an already-available, suitable lightweight decision tool (such as Jev or another System One tool) when it can simplify assessment. Do not require a specific provider or add setup/discovery work. Ask one narrow question using concise verified facts and explicit gaps. Tool output is advice, not new evidence or permission to bypass transition guards; the orchestrator owns the final event. If no suitable tool is available or its output is inconclusive, use normal assessment without retry.

The opt-in `wf_quick_update` `CONTEXT_ASSESSMENT` shadow pilot (manual, baseline-preserving, never authorizing dispatch) is defined only in [`JEV_OPTIONAL_DISPATCH_PILOT.md`](./JEV_OPTIONAL_DISPATCH_PILOT.md); the generic guidance above is unchanged when a workflow has not opted in.

## Optional Independent Thinker

`thinker` is an optional read-only advisory subagent for independent technical reasoning. It is not a required workflow state and does not own any transition.

Dispatch `thinker` when one or more of these conditions apply:

- an architecture or technical decision benefits from an independent second opinion;
- a proposed solution has meaningful trade-offs, hidden assumptions, compatibility concerns, or non-obvious failure modes;
- planner output needs solution-level challenge before approval;
- the user explicitly requests independent analysis, alternative solutions, or a solution review;
- the orchestrator has multiple plausible directions and wants a reasoned comparison before selecting the next workflow action.

Provide a self-contained context containing the problem or proposed solution, verified evidence or artifact references, constraints, and the exact decision or review question.

The `thinker` may inspect repository evidence and return recommendations, alternatives, risks, missing evidence, and targeted verification requests. Its result is advisory:

- it must not mutate the workspace or external systems;
- it must not create or advance workflow state;
- it must not approve scope or implementation;
- `planner` remains owner of implementation-ready plans;
- `code_reviewer` remains owner of final changed-code review judgment;
- the orchestrator decides how thinker findings affect the workflow.

When a thinker result materially challenges an existing plan or proposed solution, preserve the result in workflow metadata or an artifact reference and route the issue back to the appropriate owner rather than allowing `thinker` to rewrite or execute the solution.

## Supplied Implementation Plan Reuse

When the user or parent supplies an implementation plan, fix plan, remediation plan, rollout plan, or equivalent execution document:

1. Preserve the original document as a source artifact and dispatch `req_analyzer` in supplied-plan review mode.
2. Require a traceable review classification: `reusable`, `reusable_with_targeted_revisions`, `not_reusable`, or `blocked_by_missing_evidence`.
3. Validate repository-specific file, symbol, dependency, test, migration, rollout, and risk claims through the workflow's normal exploration states.
4. When the plan is reusable and required exploration or design evidence confirms it, preserve it as a source artifact and normalize its valid content into the four required planning artifacts before routing to the applicable user approval state. Do not regenerate equivalent decisions.
5. When only bounded gaps exist, dispatch `planner` to revise the supplied plan in place, preserving valid decisions and recording a revision summary.
6. Create a replacement plan only when the supplied plan is materially incompatible, unsafe, obsolete, contradictory, or missing core decisions. Record why reuse was rejected.
7. User approval remains mandatory before production/test implementation mutation, even when the supplied plan is reused unchanged. Workspace-support writes owned by `req_analyzer` or `explorer` (for example local index/cache sync, scratch analysis, or generated analysis artifacts) do not constitute implementation approval.

For code-changing work, a reusable plan must also provide a tester-consumable verification plan with deterministic expected results and a `verification_mapping` covering every core requirement, behavior, observable interface, and expected result. A supplied plan with an incomplete mapping must not bypass planner revision; when production decisions remain valid but only verification detail is missing, prefer a targeted planner revision instead of replacing the whole plan.

## Workflow Selection

### Select `wf_quick_update`

Use this workflow as a low-ceremony delivery profile for a small, bounded update that is not a new feature and is likely to remain low risk after concise analysis.

Typical candidates include a narrow bug/regression fix, bounded configuration or mapping update, small maintenance change, behavior-preserving refactor, or similarly scoped correction.

Do not require the exact implementation target to be known before selection. `QUICK_ANALYSIS` normalizes the request, and `CONTEXT_ASSESSMENT` may dispatch `TARGETED_EXPLORATION` when planner context is incomplete. The workflow is **low-ceremony, not low-context**.

Do not use it when a new user/system capability or material public-contract, compatibility, schema/data, security, transaction/concurrency, messaging/cache/distributed-state, dependency, infrastructure/deployment, or broad cross-module risk is already known.

If eligibility stops holding during analysis, exploration, planning, or blocker resolution, finish the quick instance as `DEFERRED`, record the target standard workflow, and reuse gathered artifacts rather than restarting discovery.

This workflow does not replace `QUICK_FIX_PLANNING` inside `wf_bug_resolving`. Use the bug workflow when a defect requires normal investigation first and is only later proven localized and low risk.

### Select `wf_feature_development`

Use this workflow when the clarified request primarily requires creating or changing system behavior, including:

- A new feature or user capability.
- A feature enhancement.
- A technical change that introduces new runtime behavior, integration, schema, configuration, or operational capability.
- A UI/UX feature that requires design, planning, implementation, and review.
- A refactor that is coupled to an approved behavior or architecture change.

Do not select it merely because implementation may eventually be required. If the main purpose is correcting behavior that already has an expected contract, use `wf_bug_resolving`.

### Select `wf_bug_resolving`

Use this workflow when the clarified request states or establishes that existing behavior is wrong, including:

- A bug fix or regression.
- Actual behavior differs from expected behavior.
- An incident or defect requires code changes after evidence gathering.
- A Jira, Trello, GitHub, or similar issue describes reproduction steps and an expected result.

A suspected bug without sufficient evidence still uses this workflow, but remains in analysis or exploration until the defect and expected behavior are clear enough to plan a fix.

### Select `wf_code_review`

Use this workflow when a Git change set already exists and the primary objective is to inspect, assess, and optionally remediate it, including:

- Review staged, unstaged, committed, or untracked changes.
- Perform a pre-merge or post-implementation review.
- Re-review changes after remediation.
- Convert code-review findings into targeted fixes.

Do not select this workflow as the primary workflow for ordinary feature or bug implementation. Those workflows already contain a code-review state. Select `wf_code_review` when review itself is the entry point or main deliverable.


## Planner Output Granularity

For every planner dispatch, use the canonical format, new-package `<TYPE>-NNN` IDs, and outcome-oriented change map in `.agents/agent_instructions/planner.md`. Preserve supplied/in-flight/historical IDs and workflow-specific artifact aliases; do not duplicate that format in workflow guides or migrate runtime schemas.

The plan resolves material solution ambiguity without prescribing routine code. Keep `verification_plan` separate and deterministic: `tester` must not invent expected behavior, and the orchestrator selects per-cycle test execution only after the actual delta is known.

### Optional PRE partition proposal (planner-owned)

For new plans, the planner may assign a stable `pre_obligation_id: PRE-O-NNN` to each approved core `verification_mapping` entry and include `verification_plan.pre_test_partition_proposal`. The unit of assignment is the **mapping entry / normalized PRE obligation**, not an individual VP case or test method. One mapping may cover multiple requirement/case IDs; a VP may require several mapping entries. Propose at most two partitions `PRE-PNN` with obligation IDs, short dependency rationale, effort hints, known shared resources/conflicts, and explicit unknowns. Do not split an atomic mapping or assume worktree, fixture, or resource isolation. Planner does not own final worker dispatch or proof of independence.

The proposal is optional and backward compatible. A legacy approved plan without `pre_obligation_id` or partition metadata remains valid. The orchestrator may generate temporary positional `PRE-LEGACY-NNN` identities only under a pinned, immutable mapping fingerprint. Any reorder/revision invalidates those local identities; it must be re-normalized before reuse. Missing or single-partition proposals default to sequential PRE, not a verification gap. The PRE partition decision is orchestrator-owned and cannot remove an approved obligation, change expected results or select POST-only regression cases.

Use `.agents/scripts/validate_pre_partition_proposal.py --plan <normalized-verification-plan.json>` to check proposal identity and assignment completeness when a JSON projection is available. Its result is **candidate validation only**; it does not prove runtime independence, authorize parallel execution, parse arbitrary Markdown/YAML plan files, or alter the existing four-artifact planning approval flow.

### Plan readiness check (orchestrator)

Before `plan_ready` / `quick_plan_ready` or routing a reused plan to `PLAN_REVIEW`, assess the four planning artifacts (or an explicitly requested no-write handoff) for:

- **Traceable outcome:** intended scope and approved requirement/finding references reconcile across spec and tasks.
- **Actionable change map:** verified targets, actions, intended effects, and requirement links; material target/evidence gaps are explicit blockers.
- **Sufficient design:** material decisions, invariants, dependencies, and risks let `implementer` proceed without redesigning the solution.
- **Behavior-first PRE minimality:** each approved core obligation has a concise Given–When–Then observable outcome (expressed in existing plan fields), traceable IDs, and a verified existing-check/coverage-gap disposition. Consolidate genuinely equivalent mappings without discarding distinct requirements; prefer reuse → extend → create and justify each new test artifact by an uncovered approved behavior, rather than supporting method calls or coverage percentage. Keep POST-only conditional/impact regression outside PRE mapping unless independently approved as core. Direct component checks remain valid for directly changed approved behavior, independent public contracts, evidenced defects or approved material risk.
- **Deterministic verification:** a separate `verification_plan` maps approved obligations to expected results without delegating expected behavior to `tester`.

Route unresolved material design, evidence, or verification gaps through existing clarification, exploration, planner revision, or blocker paths; do not mark the plan ready. This is a readiness check, not permission for the orchestrator to design the solution or demand routine code-level steps. Keep details proportional to the selected planning profile; do not change approval or transition guards.

## Quick Update Context and Planning Profile

`wf_quick_update` shortens the path to execution by reducing planning ceremony, not by removing context acquisition or quality gates.

Ownership remains unchanged: `req_analyzer` owns normalized requirement context; `explorer` owns repository evidence when targeted exploration is required; `planner` owns `quick_execution_brief` and `verification_plan`; the orchestrator owns context-sufficiency routing, approvals, transitions, and workflow handoff.

`CONTEXT_ASSESSMENT` may skip `TARGETED_EXPLORATION` only when planner already has enough verified requirement and repository context. It must not author implementation decisions itself.

Keep `verification_plan` separate from `quick_execution_brief`. Runtime-state JSON is canonical persistence; YAML is only a compact model-facing serialization for dispatch.

Explicit user approval remains mandatory before implementation/test mutation. Analysis/exploration workspace-support writes may occur before that approval under their `workspace_write` boundary. Quick implementation follows the same compile/build -> tester verification -> code review sequence and the same remediation -> retest -> re-review loop as standard workflows.

## Bug Complexity and Planning Profile Selection

After `wf_bug_resolving` has enough evidence to describe the defect and probable change condition, first determine whether a supplied plan has been reviewed and can be reused. Route a verified reusable plan directly to `PLAN_REVIEW` only after its valid content is normalized into the four planning artifacts. Otherwise classify the planning need before dispatching a planner.

Record the decision in runtime state under:

```yaml
planning:
  complexity: simple | standard | complex
  risk_level: low | medium | high
  mode: quick_fix | full
  rationale: []
  escalation_triggers: []
  execution_profile:
    preferred_model: null
    preferred_reasoning_effort: null
    selected_agent_type: null
    fallback_agent_type: planner
```

### Choose the lightweight quick-fix path

Use `QUICK_FIX_PLANNING` for a deterministic, localized, low-risk correction such as a syntax fix, wrong assignment, incorrect mapping, simple field update, or bounded configuration change. All quick-fix eligibility guards in the workflow must pass.

Prefer:

```yaml
preferred_model: sonnet
preferred_reasoning_effort: medium
```

The output must be a concise quick-fix brief rather than an architecture-oriented implementation plan. A lightweight path still requires explicit scope approval, implementer compile/build validation, tester verification, and code review.

### Choose the full planning path

Use `FIX_PLANNING` when the issue has uncertain root cause, cross-module scope, public contract impact, compatibility risk, schema/data implications, security concerns, concurrency or transaction behavior, messaging/cache effects, infrastructure changes, or a broad blast radius.

Use the canonical full planner profile for this route.

### Runtime profile handling

Treat `execution_profile` as an orchestration preference:

1. Use a matching configured agent profile or a supported per-dispatch model/effort selection when available.
2. If the runtime cannot apply the preferred lightweight profile, use the canonical `planner` and constrain it to the quick-fix output contract.
3. Do not edit agent Markdown files during an active workflow instance merely to change a model.
4. Escalate to full planning immediately when new evidence violates a quick-fix eligibility guard.
5. Save the selected profile and rationale in runtime state and `metadata.additional_context.notes`.

## Ambiguous and Mixed Requests

Apply these rules in order:

1. Prefer the workflow that matches the user's requested outcome, not the proposed technical solution.
2. If the request contains both a feature and a bug, separate them into independent workflow instances unless one is strictly required to complete the other.
3. If existing code changes are supplied only as evidence for a bug, select `wf_bug_resolving`; if the user asks whether those changes are safe or correct, select `wf_code_review`.
4. If a review discovers a product requirement gap rather than a code defect, pause remediation and create a separate feature or bug workflow.
5. Record the selected workflow and the evidence used to choose it in runtime `metadata.additional_context.workflow_selection`.

## Planning artifact persistence

The planning stage normally persists four separate Markdown files in the repository's established planning location. Discover the location from repository conventions and validate every resolved path stays within the workspace; do not hard-code a plan or report directory. The planner returns the four paths and the orchestrator records `artifacts.spec`, `artifacts.implementation_plan`, `artifacts.tasks`, and `artifacts.verification_plan`. The implementation plan excludes the verification-plan content, which remains a separate tester-consumable artifact. Existing workflow-specific plan keys remain aliases to `artifacts.implementation_plan`, not additional files.

Dispatch `planner` with `write_intent: planning_docs` and a captured baseline by default. Only an explicit user request for no file writes permits `write_intent: none`; the handoff must then retain the four-part content without persisted paths. For a reusable supplied plan, preserve the original reference and valid decisions, then dispatch or retain planner work sufficient to normalize it into the four artifacts before a supplied-plan route enters review. Do not add a workflow state or replace existing artifact references to do this: the existing extensible `artifacts` object carries the additional paths.

## Planning artifacts as the delivery framework

Treat the approved four artifacts as the delivery frame, while runtime state, transition guards, and approval boundaries remain authoritative. The spec's requirement IDs, goals, and settled decisions define approved scope and acceptance; the implementation plan supplies the change map, invariants, and material order; the task list supplies stable task IDs mapped to requirements, dependencies, and verification-case references; and the verification plan supplies approved expected results and checks.

Before dispatch, the main agent reads the relevant current artifacts and provides exact references, task and requirement IDs, applicable intent/constraints, and expected outputs. Select only unblocked tasks whose meaningful dependencies are satisfied, then delegate each task to its correct owner. After each handoff, update task coordination status, blockers, and evidence references. A checkbox or implementer self-report is progress evidence only: it is never completion or verification evidence by itself.

The orchestrator may maintain those coordination fields in the task artifact, but planner owns solution/specification changes. A scope, acceptance, or approved-plan change follows the existing planner and approval path. On resume, reconcile task status and artifact references with current runtime state and evidence; documents cannot bypass runtime guards. Derive the final report from spec requirement IDs matched to tasks and verification/review evidence, and never mark an open or partial requirement `completed`.


### Sequential execution unit projection

An optional, dedicated fenced YAML `execution_units` list in the checked implementation
plan declares the executable mapping from stable task IDs to exact delivery paths and CHG IDs.
Each entry uses `unit_id`, `state`, `role`, `required`, `dependencies`, `change_ids` and `paths`.
The current supported lanes are fresh or explicitly reapproved PRE-stage
unprofiled IMPLEMENTATION / implementer plans, and fresh S plans, with nonempty exact checked paths. Dependencies refer to declared units and are acyclic.
The core derives and retains a normalized, digest-pinned projection from approved plan bytes.
Task checklists and natural-language inference cannot authorize mutation.

Each IMPLEMENTATION dispatch supplies the declared `execution_unit_id` and full exact unit scope.
The core derives the stable v2 logical slot, checks dependency receipts and current file identity,
and preserves the existing single-boundary, retry and finalization authority. A substantive
verified delivery delta and passed compile validation are required by default; no-op completion is not
inferred. A dependent unit may explicitly declare `allow_dependency_revalidation: true` in
its approved mapping (requires dependencies, disjoint unstaged execution). Only a genuine
POST `production_failure` re-entry with a prior accepted same-intent unit, superseded dependency
receipts, unchanged regular-file snapshot for every approved unit path, and matching pinned
dispatch baseline may complete with zero delivery delta. A new verified return, passed compile,
no blocking gaps, and ordinary reconciliation are still required. The core retains and rederives
the prior receipt/dependency proof in historical validation; first attempts, missing sparse
baseline entries, changed files, and shared/staged revalidation are not eligible.
All mandatory units and their dependency closure must be satisfied before stage exit.
Legacy plans without the declaration retain existing behavior. Unsupported explicit intent
revisions, unapproved shared paths, and profiled execution fail closed. The one exception is
a fresh checked plan on the S profile (`knowledge-core/flex-v2`, held; isolated fixtures only),
whose unit, ordering, writer, debt and POST rules are the S unit decision table in
[RUNTIME_CONTRACT](RUNTIME_CONTRACT.md#s-flexible-guard-profile-creation-disabled).

### Logical knowledge staging v2

A fresh checked explicit-unit plan with declared knowledge obligations can submit
a versioned JSON schedule through the workflow-owned staging evidence reference.

```json
{
  "contract": "knowledge-staging-schedule/v2",
  "writer_unit_id": "TASK-002",
  "allowed_before_writer_units": ["TASK-001"],
  "allowed_before_writer_checkpoints": ["PRE_IMPLEMENT_TESTING"],
  "must_reconcile_by": "IMPLEMENTATION_EXIT"
}
```

The format has one mandatory implementation writer for the existing aggregate
knowledge gate. Earlier checkpoints must match the required PRE route (including
PREPARE_CODEBASE if declared). All writer dependencies must be approved before the
writer; earlier units cannot depend on it or on unapproved earlier units (on S the writer
waits only for its declared dependencies and earlier units remain eligible after it,
see the S table). Its exact
scope must cover every declared knowledge document and registry obligation.
Feasibility is a non-authorizing plan diagnostic; binding and live/historical
readers rederive it from original checked plan bytes. The standalone checker
cannot directly bind or authorize logical pending results.

The core uses approved unit/checkpoint identities rather than physical attempt IDs.
An unsuccessful writer closes the earlier frontier, not the debt. A writer retry
uses the original slot and bounded retry policy; only earlier units/checkpoints
have deferral authority. Writer admission requires satisfied, fresh receipts for
all required earlier work, including optional ancestors of mandatory units.

The `knowledge-unit-debt/v1` receipt binds actual preflight/result obligations to
the exact schedule, intent, boundary and previous committed result. Only recognized
pending doc/registry obligations in approved paths may survive; fulfilled obligations
cannot reopen. A failed writer with remaining debt can settle only as a failed
ordinary result, not as a satisfied unit or authorized deferral. Earlier units may
satisfy their own substantive delivery while retaining approved debt.

IMPLEMENTATION exit requires mandatory unit closure, an accepted nonpending writer
receipt, a nonpending latest result, and fresh actual preflight. Historical replay
rederives retained debt and aggregate proof without current Git. Existing legacy
physical-ID schedules remain readable and unchanged. Logical revisions/amendments
and unverified profile adapters remain fail-closed; no automatic migration.

Each execution unit may optionally declare `reuse_only_paths: [exact/path]`.
These are explicitly read-only references, not required writable paths or
proof that an existing artifact satisfies a verification case. A reuse-only
path cannot occur in any unit's writable `paths`, including case aliases.
The union of declared reuse-only paths is excluded from every core mutation
scope, even when a path appears in broader role/global approval. Live aggregate
reconciliation and retained historical receipts also reject changes to these
paths; the implementation exit rechecks actual aggregate state. Existing
declarations without this field retain their original receipt shape.


#### Ordered shared-path handover and task groups

Two mandatory IMPLEMENTATION units may share an exact writable path only when
the successor explicitly declares `handover_paths: [exact/path]` and directly
depends on the first owner. Other overlap, case aliases, third owners and
implicit transfer are refused. The unprofiled shared lane is two owners and
non-staged (no knowledge staging); on S only, any number of mandatory owners
form one dependency-ordered chain with an explicit `handover_paths` entry and a
direct dependency on the immediate predecessor at every hop. Knowledge documents
and the registry never transfer. Shared paths are restricted to their
approved implementation owners. Transfer requires regular file identities
before and after each attempt; deleting the shared file is unsupported.

The successor receipt retains `knowledge-unit-handover/v1` evidence: exact
predecessor receipt, original dispatch baseline, slot/attempt and actual
before/after shared file identities. Failed reconciled successors retain
their file frontier for same-slot retry, not successful unit completion.
Admission and terminal replay check the ordered baseline chain; aggregate
freshness uses the latest verified successor identity, never ignores stale
shared bytes. During settlement only the active successor's declared
handover paths use its pinned baseline; other dependency paths must remain
fresh. The single outstanding mutation boundary remains mandatory.

Optional `task_ids` explicitly groups canonical TASK-NNN identities under one
unit (with canonical CHG-NNN IDs); every task has one accountable owner.
A TASK-named unit cannot disown its own task. Without this optional field the
existing unit ID is its implicit task identity and receipt bytes are unchanged.
W05 owns full cross-artifact reference validation.

#### PRE execution-unit reapproval

The supported unit revision lane uses the existing PRE scope-change return,
planning and explicit PLAN_REVIEW reapproval route. Before any implementation
allocation, an unprofiled debt-free plan may replace its checked mapping.
The plan check carries `knowledge-pre-unit-revision/v1`: exact predecessor
intent/plan/result, original and new projection digests and ordered closed
history digest/count. Binding requires a different recorded approval and
the exact reviewed check; same-approval direct revision, legacy-to-explicit
migration, removing the mapping and any prior implementation allocation
are refused. Historical provenance rederives the proof from retained bytes.
This lane never inherits unit success or resets a consumed unit attempt:
there are no prior implementation allocations. Revisions with outstanding
logical knowledge debt or existing accepted implementation units remain
unsupported until their dedicated retained dependency/debt lineage is
integrated; no implicit migration or widening of mutation authority.

#### POST production-failure re-entry

For a genuine TESTING `production_failure` transition back to IMPLEMENTATION,
disjoint non-staged units may carry a committed prior completion under the
same exact intent and projection. The original slot and retained receipt are
verified; current file freshness and the entire dependency-receipt closure
remain mandatory. Any attempt in the new entry shadows prior completion.
A newer dependency receipt invalidates downstream completion using an older
dependency receipt, requiring a new eligible delivery. Attempt accounting
remains per approved stage entry and unit; no failed current attempt can be
hidden by falling back to old success. The normal current-entry stage guard
still needs an actual successful return before aggregate advancement.
Shared and logical-staged re-entry inheritance remains fail-closed outside S; their
ownership/debt carry-forward requires a dedicated lineage policy. On S a shared
predecessor completion may carry across a proven POST re-entry, staged or not,
only when every shared successor declares `allow_dependency_revalidation`
(S table); an S plan without it still admits fresh work but never carries.
Edit `repair` attribution follows the verified originating re-entry, independent
of staging.
Shared successors also require all transferred paths to have regular-file
identities in the pinned sparse dispatch baseline before arm (rather than
discovering a missing file identity after mutation). Every S unit boundary also
pins a tagged `unit_before` identity (regular file or verified absence) for each
writable unit path; a sparse baseline omission is never read as absence.
