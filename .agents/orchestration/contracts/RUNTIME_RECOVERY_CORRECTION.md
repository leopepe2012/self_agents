# Runtime — Recovery and correction

**Loading condition:** Before acting on an interruption; no-start; partial mutation or partial recovery (not an accepted first unit that waits for the second); uncertain or abandoned claim (not one that is executing normally); attempt exhaustion or grant; further attempt for a work that already has one; request for or interpretation of the partial-unit frontier diagnostic `knowledge-partial-unit-frontier/v1` (not ordinary progress between accepted units); actual admission refusal; operational `BLOCKED`; launched attempt without acceptable delivery; lost terminal callback or recovery from a retained terminal snapshot; open integration debt (not the ordinary waiting debt between integration and valid finalization); any route that withdraws an existing accepted head, including `production_failure` and `findings_found` (see the [route table](#effective-work)) but not a first forward transition that has no earlier head, before the route is published; successor correction; recording of the user's stop intent; cancellation; stop fence; recovery-lease check; damaged ref; marker repair; quarantine; ambiguous publication or one that stays pending after a crash; confirmed post-commit failure; lost finalization acknowledgment; investigation of an abnormal status or history; replay of a pre-cutover record; more than one declared PRE unit; stale, skipped or failed PRE unit; PRE revision; PRE debt migration; POST repair, also of an unstaged shared path; or post-unit remediation reapproval.

Orchestrator only. Apply with [RUNTIME](./RUNTIME_CONTRACT.md), which owns every rule of an ordinary successful delivery. Never infer cessation. A missing or bad return permits the same-work replacement below, not an automatic replay of a launch. No correction or maintenance action launches work, accepts an unevidenced delivery or skips PRE, TESTING or review.

## Attempt state and work identity

Each attempt has three independent axes:

| Axis | Values |
|---|---|
| lifecycle | `unclaimed`, `vetoed`, `open`, `terminal`, `interrupted` |
| git | `no_delta`, `retained`, `rejected`, `integrated`, `reverted`, `kept_as_is` |
| delivery | `pending`, `accepted`, `failed`, `not_started`, `not_delivered`, `cancelled` |

Neither `git=rejected` nor `git=integrated` means that the delivery was accepted.

### Work and occurrence identity

RUNTIME defines `work_id`, `occurrence_id` and when `generation` increases under [attempt accounting](./RUNTIME_CONTRACT.md#attempt-accounting-and-admission).

- An ordinary new occurrence opens in two cases only. [Debt remediation](#integration-debt-and-remediation) is a special occurrence.
  - The workflow re-enters a phase (failure route, `BLOCKED` resume or `successor-rewind`), and the work's head is invalidated or stale, or the work has no result.
  - A head becomes stale within the phase (see [multi-unit PRE](#multi-unit-pre)).
- Work with an effective fresh head is kept, not rerun. TESTING `production_failure` invalidates the implementation heads within the [failure scope](#direct-failure-scope), so those works open new occurrences.
- `entry_sequence` orders evidence and proves stage entry. It never decides eligibility or resets spend.

### Effective work

Arm, claim, implementation carry and historical replay read one view of the current accepted heads. A fresh head refuses another attempt with `retry_predecessor_invalid`, also after BLOCKED or under a changed intent. A failed newer attempt shadows the older success; it never restores it.

A verified route withdraws only heads older than the result it cites:

| Route | Work whose basis changed |
|---|---|
| TESTING `production_failure` → IMPLEMENTATION | Units in the declared failure scope, or the one default work |
| TESTING `production_failure` → REMEDIATION | Default remediation |
| CODE_REVIEW `findings_found` → TESTING | Final testing (test-only findings) |
| CODE_REVIEW `findings_found` → REMEDIATION, or through an approved REMEDIATION_APPROVAL | The approved target: remediation, or testing when test-only |
| Accepted IMPLEMENTATION or REMEDIATION return → TESTING | Final testing |
| `tests_passed` → CODE_REVIEW | Review, including an accepted advisor-only review |

- An advisor-only findings route counts only with its pinned checkpoint. A new execution plan or approval alone opens nothing, and no route reopens PREPARE_CODEBASE. A replaced dependency receipt makes the dependent unit stale. Successor invalidation, stale cutoffs and rewind withdraw heads per [correction](#stale-cutoff-and-rewind).
- A retry across intents needs every step between them: the committed `bind`, then its own `plan_revision_ready` or `approved` transition, in order and all published before the arm. A missing, undated, reordered or later publication at any step refuses. Same-intent retries need none of this.
- Replay judges each attempt at its arm publication. It uses only preceding results, routes, grants and corrections, never later evidence or today's files. A route without its own transition publication and provenance proves nothing, so history from before the log keeps its original restrictions.

### Direct failure scope

With explicit execution units, `production_failure` → IMPLEMENTATION requires `failure_scope` in the ordinary decision:

```json
{"resolution": "EvidencePointer", "intent": "EvidencePointer", "projection_digest": "sha256", "unit_ids": ["TASK-001"]}
```

- Name exactly the units that the verified failed report directly affects, sorted and distinct, and explain why in `rationale`. Ask before publishing when the set is unknown. Dependents follow through their receipts.
- Cite both pointers in `evidence`: the latest failed TESTING resolution and the current intent.
- Take the units from the implementation aggregate that entered this test. Before CAS the host refuses missing, empty, stale, foreign or extra scope, and scope on any other route or on a default plan. It proves identity and membership, not your causal judgment.
- Only named heads leave carry and exit until replaced. Units that cannot carry still need their own replacement: the owners of a shared path, or units of a staged plan without `allow_dependency_revalidation`. Name them when the failure touches them.
- Older decisions without scope stay readable. They reopen no explicit unit.

### Attempt budget and no-start

RUNTIME owns the ordinary [accounting and admission](./RUNTIME_CONTRACT.md#attempt-accounting-and-admission): which attempts count, the budget and the admission conditions. This section covers the exceptions.

- An evidenced `not_started` is a genuine synchronous veto and costs no attempt. An unchanged retry is admitted without a changed prompt, `reason_ref`, new intent or user decision, subject to the normal approval, schedule and reservation checks.
- Exhaustion reports only `slot_attempts_exhausted`. The exits are a grant, cancellation, or a successor when a head or receipt exists.
- A grant needs every attempt of the `work_id` retired and binds `work_id`, `user_decision_ref` and `operation_id`. Replay adds nothing, and a grant never legitimizes over-budget history.

### Shared retirement

For a missing, invalid or unacceptable return while an attempt holds the claim, main runs `core-prepare` or `core-review-prepare` for the same work with a new dispatch ID. Store the new boundary and its `knowledge-core-dispatch-claim/v1` record. Submit `claim` with exactly `{boundary,claim}` directly. No arm, terminal, non-delivery or recovery command is required. Without a held claim, use normal arm then claim.

Same work means the same slot, phase, role, intent, unit, scope and tester cycle. Prepare is read-only. It refuses a different slot while a claim is held and computes `prior` as if the old attempt had closed without delivery. Claim checks the full same-work rule. A refused claim leaves the old claim, boundary and attempt intact; the host may record the refusal.

One state CAS closes the old attempt and claims the new one: one operation, one fresh reservation and `publication_seq + 1`. The old boundary-history resolution has outcome `not_delivered` and delivery `not_delivered`, with no return, acceptance or delivery receipt. An unintegrated attempt becomes `rejected`; its snapshot is not imported. An integrated attempt stays `integrated` with its Git receipt, OID and bytes. The new attempt starts at current HEAD with a fresh baseline and its own workspace. It still needs real compile, test and review evidence; retained code is no pass and closes no unit.

Under the state lock remove only parent and delegated markers whose recorded identity matches the replaced attempt. Other markers stay; never delete the workspace. The held attempt's own live markers do not block its replacement. The old child may still run, so inspect its workspace and `git diff`. Start, terminal and handback callbacks matched to that original attempt and claim return `{"late": true}` and write nothing: no state, snapshot, markers, `late_events` or evidence files. Never redirect them by slot. Admission with a replaced or wrong reservation still refuses.

| Path | Condition | Specific effect |
|---|---|---|
| Replacement `claim` | Held claim, same work, new dispatch ID | Closes the old attempt and claims the new one atomically, without delivery |
| `non-delivery` | Terminal attempt; return missing, invalid or unacceptable | Optional closure without an immediate rerun; same `not_delivered` outcome and Git rules as replacement |
| `interrupted` | No terminal; [interruption procedure](#interrupted-work-and-retained-evidence) passed | Retires without delivery, without an immediate replacement |

A replaced claimed attempt still consumes its attempt. Only a genuine `not_started` veto is exempt. Limits, grants, approvals, schedules and real integration debt remain in force. Reconcile any pending `reconcile-snapshot`, plan or revert Git CAS first; never guess its outcome.

A terminal attempt with a valid return and a reconciled snapshot is an ordinary delivery and goes through RUNTIME [finalization](./RUNTIME_CONTRACT.md#core-return-finalization).

### Integration debt and remediation

- Open integration debt comes from a real integrated failure or withdrawal of an accepted delivery. Missing or bad returns closed as `not_delivered` are neither failure, debt nor pending work. Their retained Git receipts need no delivery settlement and never prove success.
- Every effective debt receipt (not `reverted` or `kept_as_is`) needs exactly one settlement:
  - `delivered`: that attempt's delivery is accepted and effective;
  - `remediated`: an accepted remediation bound by `debt_ref`;
  - `reverted` or `kept_as_is`; or
  - `empty`: a replay-verifiable equal snapshot and equal before/after tree OIDs.
- Invalidating a settling delivery reopens the debt. An active integrated snapshot that still awaits finalization is waiting debt under RUNTIME, not open debt. Replacement or terminal non-delivery ends that wait without creating debt.
- Open debt (`integrated_debt`) blocks forward transition, completion, admission of later work and ordinary admission of the same `work_id`.
- Debts of one `work_id` form a lineage. Debts of another lineage are never bypassed.
- Remediation is a special occurrence of the same `work_id`. It inherits the budget, the role and the path kind. The role follows the receipt: PRE ⇒ tester, implementation ⇒ implementer; a mixed receipt is invalid.
- Its authority scope is the union of the checked paths of its `debt_ref` receipts in one lineage, not the full unit scope.
- It dispatches only in the original work's phase (rewind first). It needs a user decision, and a fresh approval when the original is stale. It keeps lifecycle, fence, PRE, TESTING and review.
- Only one remediation may be open per lineage. A failed remediation leaves the debt open, and the next needs another user decision. A real integrated remediation failure joins the same lineage. Missing delivery adds no debt and does not settle existing debt.

### Effective projection

Physical history is immutable. Replay verifies each record's provenance at its original time, except quarantined payloads. The projection folds that history in CAS order. Each publication has a per-workflow monotonic `publication_seq`, and the facts written by one CAS form one atomic group, ordered by request position.

It yields effective heads, occurrences, consumed attempts, budgets, debt, stop controls, the stale set and the permitted maintenance. Managed admission, transition, PRE aggregation, completion and `inspect` read it. Evidence sealed outside a publication binds to the first publication that recognizes it. Each later reference is a use.

## Successor correction

A successor is a user-decided, append-only correction. Delivery after a successor always comes from an ordinary attempt that becomes the next head. There is no `replace`, and the head chain keeps its root identity.

### Head invalidation

- The target is an effective head in the same workflow: an accepted occurrence delivery, sealed evidence or an integration receipt. CAS covers revision and head. Forks, cycles, stale targets and other workflows refuse.
- Lifecycle, claim, consent and operation-receipt evidence cannot be invalidated. Approval is never a direct target; it becomes stale when its basis does.
- Record: `kind ∈ {invalidate, revert, accept-as-is}`, `target`, `reason`, `user_decision_ref`, `operation_id`, `publication_seq`, `stale[]`, `rewind_to?`, `git?`.

### Receipt and delivery linkage

- An accepted delivery with an integration receipt is linked both ways: `delivery.receipt_ref` ↔ `receipt.delivery_ref`. Invalidating the delivery opens debt for the receipt.
- `revert` invalidates the linked delivery in the same CAS, with the same cutoff and rewind.
- `accept-as-is` invalidates no delivery. It settles debt only when no accepted delivery is linked to the receipt.
- A Git disposition makes stale only results that depend on that receipt or delivery.

### Revert through Git publication

The host reserves a pending receipt, runs the marker-guarded Git transaction (`update-ref` CAS on the checked baseline) in the host worktree, settles, and then commits the receipt. The receipt pins target ref, snapshot OID, baseline, revert OID and paths. Replay returns the recorded outcome and never reverts twice.

Conflict or drift before the Git CAS refuses without effect. The user then approves remediation on the current baseline using the original budget. After a crash inspect the original operation and follow [pending publication](#pending-publication). Cancellation only reports the pending effect; it does not record a revert or its settlement.

### Stale cutoff and rewind

**What a correction withdraws**

- `target_seq` is the earliest CAS that created, sealed or accepted the target. `correction_seq` is the CAS of the successor.
- The `target_seq` of a delivery is the finalization CAS that carries its boundary, return and resolution. A later citation never dates it. `0` means older than the log. A delivery that the log armed but never accepted refuses with `successor_target_undated`.
- Invalidated: the target, business results bound to it (its atomic group included) and the linked delivery or receipt. A delivery is bound when one of its own publications, from arm through acceptance, sealed the target or used it stale; when it pins the withdrawn evidence; or when it is a later delivery of the corrected receipt's own work.
- Stale: every use with `target_seq < seq < correction_seq` along the execution line, loops included. This applies to evidence, returns, approvals and aggregates only. Controls, provenance, grants, user decisions, budgets and facts in the correction's own atomic group never go stale.
- Withdrawal covers unsuccessful returns too: a withdrawn failure or finding authorizes no transition. A fresh attempt in that phase follows under the normal retry and budget rules, and its result can exit.
- Publication order alone withdraws nothing. Independent deliveries stay fresh, whichever came first, and refuse a retry with unchanged spend. A dependent of withdrawn work cannot satisfy an exit until it is delivered on the replacement.

**The correction-log check**

- Before live authorization and in replay, the publication groups that carry a correction or settlement must equal those in the postimage of the newest operation that is not marked `log_unpinned`. Each `invalidate` or `revert` is recomputed from the publications before it. A missing, altered or added group refuses.
- `cancel` bypasses this check and preserves the old groups without validating or repairing them. Its new operation records only the user decision, observations and cancellation result.
- The host trusts the runtime state file and operation chain that it writes. The guard, not this check, keeps agents from editing them. The check catches accidental or partial damage. It is no defence against deliberate edits.
- Other publication groups are not compared, although they help decide what a correction withdraws. A cancellation does not certify the preceding log.

**Rewind**

- The host transition `successor-rewind` returns to the earliest of: the phase that created the target, phases with a stale use, and approval when its basis is stale. It needs a closed frontier: no open attempt, unrecorded pending effect or conflicting fence. Otherwise the successor refuses and lists the prerequisite work. It opens occurrences only for invalidated or stale work and runs nothing.
- A re-entered phase exits only on a delivery accepted since the rewind. A withdrawn delivery exits nothing, also without a rewind. If no result of the target phase is bound to the target, its latest accepted one is delivered again; otherwise the phase could neither dispatch nor exit.
- A rewind to CODE_REVIEW still needs an accepted final test as the latest result. After a later remediation or unsuccessful test only `cancel` leaves it.
- Rewind into IMPLEMENTATION: [survivors that may carry](./PLANNING_CONTRACT.md#successor-rewind-re-entry) keep their receipt and spend. The default work and units that cannot carry are delivered again.
- Rewind to an earlier phase: nothing downstream is withdrawn yet. The next accepted exit replaces the basis and withdraws the results built on the old one, phase by phase. A new approval reopens PREPARE_CODEBASE and PRE, `codebase_prepared` reopens PRE, and `baseline_ready` reopens IMPLEMENTATION. The routes above then reopen testing and review. Without a published rewind before them these exits reopen nothing.
- A plan with execution units, staged or not, cannot be approved again once the closed history holds an IMPLEMENTATION boundary, even one that never started. The plan check refuses with `execution_unit_revision_unsupported`, also when the new plan drops the units. After a rewind to plan approval use `cancel`. Before that boundary the [PRE reapproval](./PLANNING_CONTRACT.md#pre-execution-unit-reapproval) conditions apply. Post-unit remediation reapproval is no way out: it needs a REMEDIATION_APPROVAL entered by review `findings_found`, not by a rewind.
- A rebind must name the original aggregate baseline unchanged, so a withdrawn baseline has no replacement. The host refuses to bind it again or to approve over it. Use `cancel`. Replay of retained history does not refuse it.

## Cancellation and maintenance

### Host cancel action

`submit(..., action="cancel", payload={"user_decision_ref": ...})` is an authenticated main-only host action from every nonterminal state in all four definition-6 workflows, including `BLOCKED`, a null policy and before bootstrap. Keep request shape, workflow and operation identity, the actual `core.user_decision`, the short-lived OS state lock and `expected_revision`. A regular transition-publish cannot cancel. A missing or forged decision, unreadable state, wrong identity, stale revision or terminal source still refuses.

Cancellation takes its own path before deep operation/history lookup, pending integration, interruption recovery, phase classification, native journals, correction checks and debt. Damaged control or evidence is not a damaged user decision. Collect each observation independently; a missing ref, invalid JSON/type/hash or broken or cyclic history never vetoes an otherwise authorized cancellation. Unknown identifiers and paths are `null`, not guesses. Never expose tokens or private payloads.

The result always contains `outcome: "cancelled"`, `delivered: false`, `cancel` and these arrays, even when empty:

| Array | Fields in each observation |
|---|---|
| `open_attempts` | `attempt_id`, `workspace`, `allowed_paths` |
| `unterminated_children` | `attempt_id`, `child_id`, `tool_call_id` |
| `pending_publications` | `operation_id`, `effect`, `target_ref`, `oid` |
| `unreadable` | Field name or ref and a short error |

Observe armed boundaries as well as attempts, unmatched claims, parent/delegated markers and lifecycle records. Include children of replaced work if no terminal is known. An admission with no known child is identified by its call; vetoed or unspawned work is not a child. Report pending plan/integrate/revert reservations, excluding reservations with a corresponding committed receipt. A pending reservation is not proof that Git ran.

One state CAS sets `CANCELLED`, terminal status, active agent, approval requirement, timestamp and final edge. Preserve prior attempts, claims, markers, workspace, returns, indexes, receipts and history as-is for inspection. Write the new operation's decision, observations and result using the existing operation/postimage format; keep `previous` as an opaque pointer without reading its old head or repairing a damaged publication log. Cancellation is not shared attempt retirement, cleanup, Git settlement, a new recovery anchor or certification of earlier history.

After acknowledgment loss, `operation`, `inspect` and exact replay read the cancel operation's own facts. Exact replay returns the recorded result without a second CAS; known reuse of the ID with different content conflicts. Do not scan history for previously used consent. Verification checks the new cancel record, not the damaged earlier chain. Audit may report open attempts on `CANCELLED`; it does not relax `COMPLETED` or `DEFERRED` checks.

Cancellation asserts no delivery or success, rolls back nothing, stops no writer and leaves no writer-path protection. A child may keep writing after cancellation. The user must inspect `git diff`, the reported workspaces and refs before restarting.

### Races

The OS state lock and CAS order cancellation against other state writes:

- Cancel before admission prevents the reservation from spawning.
- Admission before cancel is reported, not waited on or cleaned up.
- A terminal or publication committed before cancel is observed where readable; cancellation does not settle a pending Git effect.
- A callback after `CANCELLED` cannot publish state or resume work.
- Terminal `inspect` offers no publication or child continuation actions.

### Inventory and grants

RUNTIME defines [checkout admission](./RUNTIME_CONTRACT.md#inventory-classification-and-admission) by `current_state`. `CANCELLED` is settled even when attempts, children or Git reservations remain. These observations do not block external writers or a new workflow and do not prove that the old writer stopped.

### Terminal maintenance

A terminal workflow never resumes business work. Cancellation preserves outstanding data for user inspection, not a cancel-specific cleanup or Git-settlement procedure. `revert` and `invalidate` are refused after terminal.

Receipt-specific `accept-as-is` remains a successor only for open receipt debt with no linked accepted delivery, prior advisory and a separate user decision bound to that receipt. It moves the receipt to `kept_as_is` on the checked baseline under workflow CAS, without delivery, staleness, rewind, Git or reopened business actions.

## Damaged data

For non-cancel operations, classify a ref by its role, not file type. Damaged control (attempt, boundary, claim, operation chain or marker) refuses dependent actions; never integrate or revert by a caller-supplied OID. A damaged sealed return, report, manifest or evidence payload requires a quarantine record with pointer, recorded and observed SHA and user decision. Replay verifies that record and provenance, never reuses its payload.

Host cancellation remains available if the state itself, workflow identity and user decision can be read and the state can be written. It reports independent faults rather than requiring a complete control chain, known paths, a recovery anchor or a repaired operation head. An unreadable or truncated state JSON is outside this guarantee. `inspect` may return a degraded view; such a view grants no authority for other writes.

## Multi-unit PRE

RUNTIME owns the declaration, dispatch, observation and aggregate rules for [ordered PRE units](./RUNTIME_CONTRACT.md#ordered-pre-units), which also apply to every unit here.

- **Several units.** Run them one at a time in the approved order. After each accepted result select again: an earlier unit that became stale comes before a later one.
- **Stale unit.** A later write to a unit's `inputs`, by a later unit or a remediation, makes its result stale and opens a new occurrence in the phase. Verified write history decides this for a unit without `inputs`. Staleness creates no debt and reverts no integrated test. The unit reruns on the new baseline and the new result becomes head. Only a user successor creates debt.
- **Failed unit.** `test_artifact_failure` returns to that unit with the same `work_id` and occurrence.
- **Skipped unit.** An optional unit may be `skipped` by a recorded orchestrator decision. That is an effective result, not a pass, and the unit is never redispatched.
  - Under an unchanged declaration the skip survives later stages and a rewind to PRE, read from the retained PRE exit. Withdrawing its decision ends it.
  - The earlier exit still verifies, without opening the withdrawn decision, whose bytes may be damaged.
  - A skip pointer does not prove which unit it skipped.
- **Narrowed scope.** Only a verified [remediation](#integration-debt-and-remediation) narrows a unit's write scope, to exactly its bound receipt paths.
- **Changed declaration.** It needs an approved plan revision. Unchanged declarations keep their results across that revision.

## Staged revisions and repair

These are bounded exceptions beside PLANNING's unstaged rules; RUNTIME records that open conflict and owns the ordinary [staged handover](./RUNTIME_CONTRACT.md#ordered-staged-handover). They apply to unprofiled logical staging v2 unless stated otherwise. Anything outside them refuses.

### PRE debt migration

An explicit PRE scope-change reapproval may migrate actual outstanding logical debt, before any implementation allocation.

- It requires the same approved schedule and declaration, the exact closed predecessor prefix, retained pending and fulfilled obligations, and registry and snapshot identity.
- The intent blocks of the prefix are contiguous. They cannot revisit a superseded intent or include any implementation allocation.
- The first migration keeps its original proof shape. A repeated migration also pins the digest of the immediately preceding migration. Readers rederive every earlier proof from the retained plan, approval, exact PRE prefix and actual result, and rederive the old receipt and the new authority.
- The new intent's first preflight must match that frontier. Its first result pins the migration proof digest.
- The new approval can revise the mapping of unallocated units. It cannot reset a consumed unit attempt.
- Migration after an allocation, or with a changed declaration or schedule, is unsupported.

### Partial-unit frontier diagnostic

Read-only `core-recovery-status` may report `knowledge-partial-unit-frontier/v1`. It covers only an idle, unfenced, original disjoint logical implementation with accepted units, unfinished mandatory work and actual pending debt. No-start or interrupted, shared, repair-entry and profiled combinations are excluded and follow ordinary recovery.

The diagnostic derives consumed attempts from the original slots and reconciled receipts. It rechecks the bound plan, dependencies, pending and fulfilled documents, registry and current aggregate snapshot, and pins the state and closed prefix. It is not revision, retry, approval or transition authority.

### POST repair

**Disjoint staged units.** A fresh or checked PRE-migrated logical staging plan with approved `allow_dependency_revalidation` may enter POST production repair. The units are disjoint or form the ordered pair below. The only entry is the actual failed TESTING transition with a retained debt-free implementation aggregate.

- The versioned `unit_post_repair` proof pins both transitions, the accepted writer receipt and the failed test receipt. For a PRE-migrated intent it also pins the exact current migration digest after all PRE ancestors were rederived. Live and historical readers rederive the proof.
- The repair stays in the latest implementation intent. It is not a cross-intent repair and does not renew the writer deadline. Its allocations use distinct repair staging slots, may not defer knowledge and have no failed-writer pending authority.
- Prior completions carry only while the exact snapshot and dependency receipts remain valid. A superseded dependency requires a fresh substantive delivery or an approved zero-delta revalidation.
- Repair cannot supersede a dependent or later frontier that is already allocated in that entry. Work after the writer requires the current accepted writer and the required earlier units.

**Shared pair, staged or not.** A fresh production plan with two required owners of a shared path and an opted-in successor may rerun both owners on actual POST repair. This also covers fresh or checked PRE-migrated logical staging when the designated writer is one of the two owners.

- A zero-delta successor revalidation must match the current accepted predecessor's exact shared snapshot and the unchanged prior nonshared bytes. It keeps the normal handover proof and, when staged, the debt-free repair authority.
- No shared completion carries silently between entries. Cross-intent repair and larger shared repair graphs are unsupported.

### Post-unit remediation reapproval

On the first debt-free disjoint remediation reapproval after units, only new remediation CHG and TASK rows may be appended, with exact newly approved production paths. Existing graph rows and the spec and verification identities stay unchanged. Completed implementation ownership is never reassigned.

- It accepts disabled knowledge, or an enabled no-capture intent with unchanged enablement and no capture obligations.
- It also accepts a first settled logical capture revision with an unchanged knowledge declaration and the exact fulfilled documents and registry transition. The original aggregate and accepted writer receipt stay. The new intent has no staging schedule or deferral authority.
- After an implementation that used a verified PRE migration chain, this route may keep the final writer and aggregate. Prior PRE receipts stay in the immutable prefix and no implementation attempt is renewed.
- If prior units used ordered shared ownership, the live snapshot is checked at the final verified handover frontier, not at the obsolete predecessor file identity.
- It authorizes only disjoint new production scope. It migrates no outstanding staging debt and permits no new capture, repeated or profiled revision or implementation rerun. Historical readers enforce the same restrictions against both retained projections.

## Admission refusal and operational BLOCKED

For both routes first submit `ordinary-publish` with `execution.blocker` and its original resume target. Publish only the original edge of that stage to BLOCKED, with its own event:

| Stage | Event |
|---|---|
| PREPARE_CODEBASE | `preparation_blocked` |
| PRE_IMPLEMENT_TESTING | `pre_testing_blocked` |
| IMPLEMENTATION | `blocked` |
| TESTING | `testing_blocked` |

### Admission refusal

`core-admission-refusal` proposes an observation-bound refusal, not a synthetic result. Only these stage and code pairs qualify:

| Stage | Eligible refusal codes |
|---|---|
| PREPARE_CODEBASE, PRE_IMPLEMENT_TESTING, TESTING | `pending_schedule_missing` |
| IMPLEMENTATION | `pending_writer_scope_incomplete`, and at an idle frontier a reproducible `retry_predecessor_invalid` or `slot_attempts_exhausted` |

1. After the blocker is recorded persist the refusal.
2. Put its exact pointer in the transition decision's `admission_refusal` and `evidence`.
3. Under the OS state lock and CAS, publication recomputes state, history and its tail, intent, dispatch records, markers and workspace digest. Records are classified by contract and exact pointers, not by filename alone. Any mismatch or uncertainty keeps the boundary and names the no-start, interrupted or partial recovery that applies. Publication-lock files, guard metadata and unpublished arm artifacts are not observation or refusal inputs.

Exhaustion ends only as [attempt budget](#attempt-budget-and-no-start) says. Historical validation checks immutable hashes, the exact history index and no dispatch reuse, without replaying current Git. Writers that do not cooperate stay outside the CAS guarantee.

### Operational blocker

This route covers an observed environment or tooling failure outside the ordinary return and admission-refusal paths. It exists only at an idle frontier of PREPARE_CODEBASE, PRE_IMPLEMENT_TESTING, IMPLEMENTATION and TESTING, never in CODE_REVIEW or REMEDIATION.

1. The blocker also has a nonblank reason.
2. Keep the actual diagnostic bytes, not a synthetic agent result.
3. After the blocker publication store an immutable `knowledge-core-operational-blocker/v1` record with exactly these fields:
   - `contract`, `workflow_id`, `from_state` and `classification: "environment_or_tooling"`;
   - `reason`, equal to the blocker's reason;
   - `state_sha256`, the current raw runtime digest;
   - `history_digest`, the canonical digest of the current history;
   - `intent`, the current pointer;
   - `boundary_history_digest`, the canonical digest of the ordered resolution pointers;
   - `diagnostic`, an immutable nonempty evidence pointer.
4. The ordinary decision has `operational_blocker` and both pointers in `evidence`. It may not mix with an admission refusal, recovery resolution, cancellation or advisor override.

Core rechecks the settled frontier under the normal transition CAS and pins the resolution prefix. The record is your observation, not an independent attestation of the failure. It authorizes no dispatch, reset or rollback. Resume uses the original BLOCKED resume edge and the existing retry and return checks.

## Ambiguous publication

- **Confirmed commit.** `publication_status: committed` with `committed_state_sha256` appears only after the shared replacement returned successfully. A later failure does not undo the commit. The exit is still a failure and proves no acceptance, transition or external success. Reread and validate the durable state.
- **Unknown attribution.** A stale precheck before publisher entry excludes only a commit by this invocation. After entry an unconfirmed failure needs durable reconciliation. Observed bytes, a changed SHA, a missing process observation or an orphan prove neither commit, cleanup, cessation nor a safe retry.
- **Compare durable identities** together with the current stage and cycle, approved scope, intent and attempt. A candidate pointer alone proves no inclusion.

| Publication | Identity |
|---|---|
| Transition | Workflow ID, history sequence and prefix, ordinary decision and provenance |
| Core execution | Workflow, derived stage slot and intent, dispatch ID, boundary, claim and resolution pointers |
| Result | Indexed candidate and delivery revision pointers |
| Tester | Cycle token and stage or dispatch envelope |
| Host | Original operation ID, request, attempt, native chain, snapshot and disposition |

- **Without equivalence hold.** Never delete orphan evidence, repeat external work or repin immutable pointers. Accepted returns need original evidence, never automatic reindexing or redispatch. Inspect the original operation and resolution, or use historical audit.

## Committed return lookup

After a lost acknowledgment settle the reply through the original operation record: look up the original operation ID or resubmit the same request with that ID. Both return the recorded operation without a state write, review-cycle increment or launch. A verified state-linked resolution, its original index row and the matching attempt remain required for acceptance.

- Finalization has no separate replay path. A `finalize-return` with another operation ID after the boundary closes is an ordinary refusal: `Finalization requires the exact outstanding boundary`. It returns no finalization result, changes no resolution and advances no review cycle. The host may record that refusal like any other one.
- Changed request content cannot reuse the original operation ID.
- Evidence files without the state CAS are not a result. Use the original raw return, ordinary evidence and required review report with `finalize-return`; never insert a core index separately or reuse caller-supplied acceptance.
- Missing, changed or contradictory originals grant no rollback, retry, transition or successor authority. Preserve evidence for diagnosis. No old-format reader is retained; old cancellation records may be partly unreadable as described under [historical disposition](#historical-disposition).

## Interrupted work and retained evidence

From any actual main, `inspect(workflow_id)` and look up the original `operation(operation_id)`. For diagnostics use read-only `knowledge_runtime.py --phase core-recovery-status` with the canonical state. Compare boundary, claim, attempt, host, lifecycle, original result index, snapshot and blockers.

Inspection, planning and read-only reconciliation remain possible while an attempt is unresolved. A missing reply, missing event or restarted UI says nothing about whether a launch ran.

- **Missing or bad return:** use [same-work replacement](#shared-retirement), even without a terminal or while the old host lives. Terminal `non-delivery` is optional when no immediate rerun is wanted.
- **Terminal recorded with a usable return:** follow [snapshot reconciliation](./RUNTIME_CONTRACT.md#attempts-and-writer-routing) even if the host is alive. An open terminal writer cannot be interrupted. A rejected snapshot is not a delivered result. A valid return needs its original evidence and [finalization checks](./RUNTIME_CONTRACT.md#core-return-finalization); existing evidence alone grants no acceptance.
- **Positive pre-start veto:** only the exact durable synchronous veto from the cooperating guard proves that a claimed invocation did not start. Use `core-no-start` to propose the diagnostic and then the resolution. Retain both and submit `no-start` where eligible. Neither external denial nor silence qualifies.
- **Open, no terminal or veto:** same-work replacement needs no interruption. To retire without an immediate replacement, the explicit `interrupted` procedure below remains available. Do not fabricate a diagnostic, result, acceptance, veto or terminal. An unclaimed arm is not an attempt.

### Host liveness and one-way descendant scan

At claim, `attempt.host` records `{pid,start_utc_ticks,domain}` for the process hosting the agents, not the Python server or a separate agent PID. Compare starts only within the original process table. The domain contains `provider`, `boot_id` and `pid_namespace`:

| Platform | Start value | Observation domain | Descendant scan |
|---|---|---|---|
| Windows | Creation date as UTC .NET ticks in whole microseconds | Boot GUID and SHA-256 of the canonical `MachineGuid` | Visible chronological ancestry |
| Linux | Boot-relative start ticks. Despite its name `start_utc_ticks` is **not UTC** here. | Kernel `boot_id` and PID namespace inode | Visible chronological ancestry. Only vanished rows are skipped; malformed, truncated or otherwise unreadable rows make the scan `unknown`. |
| macOS (`darwin`) | UTC start with one-second resolution | `kern.boottime` and hostname | Always `unknown`; interruption is unavailable even after observed exit. Not verified natively. |

Different or unverifiable domains (for example WSL and Windows sharing a checkout) make liveness and descendant observation `unknown`, never evidence of exit. The timestamped probe reports `scan: null` when liveness is not `exited`, and interruption is refused. Inspect from the original observation domain.

1. **Liveness.** The same PID and creation time means **alive**. Wait for native settlement or have the user stop the original host. A missing PID in a complete snapshot or a later start at that PID means **exited**; PID reuse alone is not clearance. Unavailable or contradictory observation is **unknown**. Consent can override neither `host_alive` nor `process_unknown`.
2. **Descendants.** Only after exit, chronologically attributable parent links are followed, respecting PID reuse, and every match is shown. On Windows and Linux each probe uses one process enumeration for both liveness and ancestry. A failed scan blocks. A successful empty result means **not detected**, never proven stopped.
   - A vanished shell can break the chain to a still-running grandchild. Detached services and scheduled jobs can escape the scan. On Linux, host exit normally reparents even direct children, so a surviving writer can disappear from the ancestry before the scan and trigger no consent prompt.
   - A native terminal does not prove that all shell jobs stopped either. The host never kills processes.
   - Check for surviving jobs independently before interruption, even when the scan reports `not_detected`.
3. **Submit** `interrupted` with the inspected revision, a fresh workflow-qualified operation ID and only `{attempt_id}`.
   - If descendants match, stop them manually and inspect again, or explicitly accept the risk for exactly that list. The adapter first checks for a previous operation, then inspects the attempt and shows workflow, attempt and matches in `ctx.ui.confirm`. Only after an affirmative interactive answer does it call the private `record-decision` and submit with the returned consent pointer. No headless, dismissed, model-supplied or generic approval substitutes.
   - The host checks the current list when it records the decision and again under publication exclusion. On `descendants_detected` inspect the changed matches and obtain a new decision with a fresh revision and ID. Consent is not cessation evidence.
4. **Verify** the committed outcome, not merely a prompt or proposal. The host retains the probe, any decision, original evidence and marker identities. It retires only this attempt and claim as non-delivery and preserves the worktree and delta for inspection. This leaves no writer-path protection.
   - It brings no integration, ordinary success, no-start, refund, stage transition or automatic retry. No stage, scope or retry permission is implied.
   - Late callbacks stay attributed to that original attempt. After replacement they return `{"late": true}` without any write. If a terminal won the interruption race, inspect the original outcome.
   - If cleanup was interrupted, inspect `interruption_cleanup_pending`. Exact replay or replacement admission can finish matching retirement. Changed markers stay held.
5. **Run again.** After interruption has cleared the claim, prepare, arm and claim a new dispatch, attempt and workspace under ordinary [admission](./RUNTIME_CONTRACT.md#attempt-accounting-and-admission). Never reuse a reservation. With a claim still held, use [direct replacement](#shared-retirement) instead. Remaining budget, approval, schedule, stop controls, pending Git reconciliation and real integration debt still apply. All independent transition and review gates remain.

### Snapshot and marker repair

**Open attempt with a retained terminal.** Inspect `settlement` before acting.

- `snapshot_retained`: use the displayed immutable snapshot and original base, even if the writer now differs.
- `snapshot_unavailable`: submit the displayed `recovery` payload to `reconcile-snapshot` for explicit rejection only.
- The `terminal:<sha256>` selector identifies evidence, not a commit. Never capture the directory again.
- `no_delta` recovery projects the retained read-only terminal only.

### Pending publication

**Pending `plan-publication`.** Check the original operation's `plan_publication` receipt. While nonterminal, submit the same action and payload with a fresh ID and the current revision. Only the recorded proposal, original target baseline, approved manifest, marker, OID and matching index can settle it. The new receipt identifies the original operation, and replay of the original ID still reports its recorded result. An intervening edit or ref mismatch stays pending; do not prepare a replacement approval.

**Pending Git integration.** Check `operation` first after acknowledgment loss. Inspect the exact target ref, index, files, frozen OID and original request. While nonterminal, reconcile only the same `reconcile-snapshot` payload with a fresh operation ID and the current revision; replay of the original ID reports its recorded outcome. Never substitute rejection, re-stage the live directory, repeat an unverified effect or overwrite intervening edits. A moved ref, ambiguous checkout or unprovable effect stays pending for inspection. User-consented cancellation reports it without settlement or further Git effects.

### Marker repair

**Parent marker.** Use read-only `core-recover-parent` with an empty request to propose the exact diagnostic after a terminal left its parent marker. Submit `recover-parent` with the retained diagnostic only for the matching native chain and no live delegation.

**Writer marker.** `core-recover-writer` needs a terminal parent and the exact writer-terminal receipt superseding the reservation. Submit `recover-writer` with that exact diagnostic. Neither marker cleanup consumes the claim. Never remove a writer marker merely because its parent disappeared.

The short-lived OS state lock releases when its process dies. Legacy lock files have no authority and remain untouched. An unpublished arm artifact authorizes nothing; prepare again normally.

Preserve partial bytes and current baseline evidence separately; a partial record is not rollback authority. Process scans and UI choices never qualify as infrastructure-failure evidence.

### Historical disposition

RUNTIME owns the ordinary [retained history verification](./RUNTIME_CONTRACT.md#retained-history-verification). It applies here too.

- For pre-cutover terminal records without attempt identity replay the retained native owner, original workflow, claim, lifecycle and provenance against their pinned evidence. This is read-only compatibility. Never infer a live owner, substitute a session for the original workflow and attempt, or rewrite history.
- Historical v5 validation needs the pinned harness. Staged v6 fixtures from that harness are not production history.
- **Old cancellation records.** Earlier cancellation formats are retained data, not a migration or recovery mechanism. Inventory reads only `current_state`. Deep inspection or audit may return partial information or refuse unsupported old history; that is not deletion authority. For a full historical read use the old code separately, never add a compatibility reader to current runtime.
- Preserve uncertain or unrecoverable state, evidence and workspaces under quarantine. Isolate any separately approved successor from them. Never relabel the original as repaired, cancelled or complete. No legacy runtime is migrated.

## Retained operations

| Operation | Use |
|---|---|
| `no-start` | Exact durable pre-start veto; consumes no attempt. |
| `interrupted` | Retire an open attempt without terminal after the interruption procedure. |
| `reconcile-snapshot` | Exact retained or unavailable snapshot settlement; never recaptures. |
| `recover-parent`, `recover-writer` | Remove a terminal parent or superseded writer marker with its diagnostic. |
| `request-stop` | Record the user's stop intent for the exact live boundary as a stop fence; proves no cessation and authorizes no release or successor. |
| `record-partial` | Persist the exact partial-mutation diagnostic once; it is never replaced and is not rollback authority. |
| `recover-lease` | Read-only check that the latest committed resolution matches the boundary; publishes nothing. |
| `cancel` | User-consented host cancellation from any nonterminal state. |

`redeliver` and `index-result` are not retained. Delivery comes only from ordinary finalization of a new attempt, and no recovery action indexes a result.
