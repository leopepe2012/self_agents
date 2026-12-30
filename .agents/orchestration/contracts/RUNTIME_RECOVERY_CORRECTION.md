# Runtime — Recovery and correction

**Loading condition:** Before replacing or closing unresolved work, repeating an unclaimed arm, handling a veto, admission refusal, operational `BLOCKED`, retained terminal reconciliation, open integration debt, successor correction or cancellation. Also load before publishing a route that withdraws an accepted head, handling damaged evidence or ambiguous publication, investigating history, managing multiple or revised PRE units, POST repair, post-unit remediation reapproval or a missing-knowledge repair. Ordinary execution, progress between accepted units and waiting debt before valid finalization are not exceptions.

Orchestrator only. Apply with [RUNTIME](./RUNTIME_CONTRACT.md), which owns every rule of an ordinary successful delivery. Never infer cessation. A missing or bad return permits the same-work replacement below, not an automatic replay of a launch. No correction or maintenance action launches work, accepts an unevidenced delivery or skips PRE, TESTING or review.

## Attempt state and work identity

Each attempt has three independent axes:

| Axis | Values |
|---|---|
| lifecycle | `unclaimed`, `vetoed`, `open`, `terminal` |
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

Arm, claim and implementation carry read one view of the current accepted heads. A fresh head refuses another attempt with `retry_predecessor_invalid`, also after BLOCKED or under a changed intent. A failed newer attempt shadows the older success; it never restores it.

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
- A route counts only through the resolution that its history entry cites and through its own transition publication. An undated route opens nothing, so history from before the log keeps its original restrictions.

### Direct failure scope

With explicit execution units, `production_failure` → IMPLEMENTATION requires `failure_scope` in the ordinary decision:

```json
{"resolution": "EvidencePointer", "intent": "EvidencePointer", "projection_digest": "sha256", "unit_ids": ["TASK-001"]}
```

- Name exactly the units that the verified failed report directly affects, sorted and distinct, and explain why in `rationale`. Ask before publishing when the set is unknown. Dependents follow through their receipts.
- Cite both pointers in `evidence`: the latest failed TESTING resolution and the current intent.
- Take the units from the implementation aggregate that entered this test. Before CAS the host refuses missing, empty, stale, foreign or extra scope, and scope on any other route or on a default plan. It proves identity and membership, not your causal judgment.
- Only named heads leave carry and exit until replaced. Units of a plan with a shared path never carry and still need their own replacement. Name them when the failure touches them.
- Older decisions without scope stay readable. They reopen no explicit unit.

### Attempt accounting

RUNTIME owns ordinary [accounting and admission](./RUNTIME_CONTRACT.md#attempt-accounting-and-admission) and [ceiling warnings](./RUNTIME_CONTRACT.md#ceiling-warnings). Exceeding an attempt or review ceiling does not block replacement or require user permission.

- Only a vetoed native chain of the exact claim yields `not_started`; every other retirement yields `not_delivered`. The host callback records the veto and closes the attempt as `rejected/not_started`, writes its boundary-history resolution and clears claim and boundary in the same CAS. It costs no attempt. If the host dies after retaining the veto but before CAS, replacement claim or `non-delivery` applies the same rule. An unchanged retry needs no changed prompt, `reason_ref`, new intent or user decision, subject to the normal approval checks.

### Shared retirement

For a missing, invalid or unacceptable return while an attempt holds the claim, main runs `core-prepare` or `core-review-prepare` for the same work with a new dispatch ID. Store the new boundary and its `knowledge-core-dispatch-claim/v1` record. Submit `claim` with exactly `{boundary,claim}` directly. No arm, terminal, non-delivery or recovery command is required. Without a held claim, use normal arm then claim.

Same work means the same slot, phase, role, intent, unit, scope and tester cycle. Prepare is read-only. It refuses a different slot while a claim is held and computes `prior` as if the old attempt had closed without delivery. Claim checks the full same-work rule. A refused claim leaves the old claim, boundary and attempt intact; the host may record the refusal.

One state CAS closes the old attempt and claims the new one: one operation, one fresh reservation and `publication_seq + 1`. The old boundary-history resolution has outcome and delivery `not_delivered`, or `not_started` only for the exact claim's vetoed native chain, with no return, acceptance or delivery receipt. An unintegrated attempt becomes `rejected`; its snapshot is not imported. An integrated attempt stays `integrated` with its Git receipt, OID and bytes. The new attempt starts at current HEAD with a fresh baseline and its own workspace. It still needs real compile, test and review evidence; retained code is no pass and closes no unit.

Under the state lock remove only parent and delegated markers whose recorded identity matches the replaced attempt. Other markers stay; never delete the workspace. The held attempt's own live markers do not block its replacement. The old child may still run, so inspect its workspace and `git diff`. Start, terminal and handback callbacks matched to that original attempt and claim return `{"late": true}` and write nothing: no state, snapshot, markers or evidence files. Never redirect them by slot. Admission with a replaced or wrong reservation still refuses.

| Path | Condition | Specific effect |
|---|---|---|
| Replacement `claim` | Held claim, same work, new dispatch ID | Closes the old attempt and claims the new one atomically, without delivery |
| `non-delivery` | Exact claim with `attempt_id` and `reason_ref`; no terminal required | Optional closure without an immediate rerun; uses the shared retirement and Git rules |

A replaced claimed attempt still consumes its attempt. Only a genuine `not_started` veto is exempt. Approval and real integration debt remain in force. Reconcile any pending `reconcile-snapshot`, plan or revert Git CAS first; never guess its outcome.

A terminal attempt with a valid return and a reconciled snapshot is an ordinary delivery and goes through RUNTIME [finalization](./RUNTIME_CONTRACT.md#core-return-finalization).

An unclaimed boundary is not an attempt. Prepare fresh baseline/preflight or readiness evidence for the same slot, phase, role, intent, unit, scope and tester cycle, then repeat `arm` or `review-arm`. One CAS replaces the boundary without creating or charging an attempt. Different work, stale revision or an already claimed boundary refuses without replacing the old boundary. A debt remediation repeats exactly its `debt_refs`.

After `not_started` or `not_delivered`, a legal BLOCKED transition may cite the latest exact resolution through the decision's `recovery_resolution`, with its original resume target and evidence. This remains available for review; it invents no return or new resume edge.

### Integration debt and remediation

- Open integration debt comes from a real integrated failure or withdrawal of a settling delivery. Missing or bad returns closed as `not_delivered` are neither failure, debt nor pending work. Their retained Git receipts need no delivery settlement and never prove success.
- Every effective debt receipt (not `reverted` or `kept_as_is`) needs exactly one settlement:
  - `delivered`: that attempt's own settling delivery;
  - `remediated`: the settling delivery of a remediation bound by `debt_refs`;
  - `reverted` or `kept_as_is`; or
  - `empty`: the receipt shows equal before/after tree OIDs.
- A settling delivery is an accepted one, or a completed TESTING return whose sealed `failed` report has only `production_code` failures and the event `production_failure`, [stopped early](./TESTING_CONTRACT.md#failure-isolation-and-repair-rounds) or not. The latter settles only the tester's Git part: the result stays `failed` and gives no pass, effective head or right to review. A mixed or test failure, a blocked or missing return, and an unsuccessful PRE return settle nothing.
- Withdrawing a settling delivery, or evidence that such a failed return pins, reopens every debt it settled. Withdrawing evidence never reopens debt that an accepted delivery settled; only withdrawing that delivery itself or a receipt it settled does. A reverted receipt stays `reverted`; the others reopen. An active integrated snapshot that still awaits finalization is waiting debt under RUNTIME, not open debt. Replacement or non-delivery ends that wait without creating debt.
- Open debt (`integrated_debt`) blocks forward transition, completion, admission of later work and ordinary admission of the same `work_id`.
- Debts of one `work_id` form a lineage. Debts of another lineage are never bypassed.
- Remediation is a special occurrence of the same `work_id`. It keeps spent attempts, the role and the path kind. The role follows the receipt: PRE ⇒ tester, implementation ⇒ implementer; a mixed receipt is invalid.
- Its authority scope is the union of the checked paths of its `debt_ref` receipts in one lineage, not the full unit scope.
- **The orchestrator decides it** while the approval is live. Record the reason and the receipts with the operation, outside the plan package, and list each repair in the final report. A stale approval, changed approved content, `successor` and `cancel` still need the user.
- It dispatches only in the original work's phase and keeps lifecycle, PRE, TESTING and review. Reconcile pending Git first, then repair before any other move. Do not enter `BLOCKED` with debt: that phase cannot be armed there. If the workflow has already left that phase, or the debt belongs to other work, ask the user.
- Only one remediation may be open per lineage. A real integrated remediation failure joins the same lineage, and the next remediation binds every open receipt. Missing delivery adds no debt and does not settle existing debt.
- For an initial remediation run `core-prepare` with `{dispatch,allowed_paths,debt_refs}`. Then submit `arm` directly with the same `debt_refs`, even when `inspect` offers no arm action for unbound debt. When one arm can bind all open debt, `inspect` lists those `debt_refs` in `remediation_hint` as advice, not approval. Both `core-prepare` and `arm` refuse a `consent` field. Other debt still blocks admission.
- A held-claim replacement inherits the binding: prepare and `claim` need no `debt_refs`.

### Effective projection

Physical history is immutable. The projection folds it in CAS order from the facts recorded then; it [proves no closed work again](./RUNTIME_CONTRACT.md#evidence-is-judged-once). Each publication has a per-workflow monotonic `publication_seq`, and the facts written by one CAS form one atomic group, ordered by request position.

It yields effective heads, occurrences, consumed attempts, debt, the stale set and the permitted maintenance. Managed admission, transition, PRE aggregation, completion and `inspect` read it. Evidence sealed outside a publication binds to the first publication that recognizes it. Each later reference is a use.

## Successor correction

A successor is a user-decided, append-only correction. Delivery after a successor always comes from an ordinary attempt that becomes the next head. There is no `replace`, and the head chain keeps its root identity.

### Head invalidation

- The target is an effective head in the same workflow: an accepted occurrence delivery, sealed evidence or an integration receipt. CAS covers revision and head. Forks, cycles, stale targets and other workflows refuse.
- Lifecycle, claim and operation-receipt evidence cannot be invalidated. Approval is never a direct target; it becomes stale when its basis does.
- Record: `kind ∈ {invalidate, revert, accept-as-is}`, `target`, `reason`, `user_decision_ref`, `operation_id`, `publication_seq`, `stale[]`, `rewind_to?`, `git?`.

### Receipt and delivery linkage

- A [settling delivery](#integration-debt-and-remediation) with an integration receipt is linked both ways: `delivery.receipt_ref` ↔ `receipt.delivery_ref`. Invalidating the delivery opens debt for the receipt.
- `revert` invalidates the linked delivery in the same CAS, with the same cutoff and rewind.
- `accept-as-is` invalidates no delivery. It settles debt only when no accepted delivery is linked to the receipt.
- A Git disposition makes stale only results that depend on that receipt or delivery.

### Revert through Git publication

The host reserves a pending receipt, runs the marker-guarded Git transaction (`update-ref` CAS on the checked baseline) in the host worktree, settles, and then commits the receipt. The receipt pins target ref, snapshot OID, baseline, revert OID and paths. Replay returns the recorded outcome and never reverts twice.

Conflict or drift before the Git CAS refuses without effect. The user then approves remediation on the current baseline, keeping spent attempts. After a crash inspect the original operation and follow [pending publication](#pending-publication). Cancellation only reports the pending effect; it does not record a revert or its settlement.

### Stale cutoff and rewind

**What a correction withdraws**

- `target_seq` is the earliest CAS that created, sealed or accepted the target. `correction_seq` is the CAS of the successor.
- The `target_seq` of a delivery is the finalization CAS that carries its boundary, return and resolution. A later citation never dates it. `0` means older than the log. A delivery that the log armed but never accepted refuses with `successor_target_undated`.
- Invalidated: the target, business results bound to it (its atomic group included) and the linked delivery or receipt. A delivery is bound when one of its own publications, from arm through acceptance, sealed the target or used it stale; when it pins the withdrawn evidence; or when it is a later delivery of the corrected receipt's own work.
- Stale: every use with `target_seq < seq < correction_seq` along the execution line, loops included. This applies to evidence, returns, approvals and aggregates only. Controls, provenance, user decisions and facts in the correction's own atomic group never go stale.
- Withdrawal covers unsuccessful returns too: a withdrawn failure or finding authorizes no transition. A fresh attempt in that phase follows under the normal retry rules, and its result can exit.
- Publication order alone withdraws nothing. Independent deliveries stay fresh, whichever came first, and refuse a retry with unchanged spend. A dependent of withdrawn work cannot satisfy an exit until it is delivered on the replacement.

**Trust in the log**

- The fold refuses a malformed or incomplete publication sequence. It does not compare the log with earlier operations or recompute a recorded correction. The host trusts the state file that it writes; the guard keeps agents from editing it.
- `cancel` needs no readable log. It preserves the old groups without repairing or certifying them and records only the user decision, observations and cancellation result.

**Rewind**

- The host transition `successor-rewind` returns to the earliest of: the phase that created the target, phases with a stale use, and approval when its basis is stale. It needs a closed frontier: no open attempt or unrecorded pending effect. Otherwise the successor refuses and lists the prerequisite work. It opens occurrences only for invalidated or stale work and runs nothing.
- A re-entered phase exits only on a delivery accepted since the rewind. A withdrawn delivery exits nothing, also without a rewind. If no result of the target phase is bound to the target, its latest accepted one is delivered again; otherwise the phase could neither dispatch nor exit.
- A rewind to CODE_REVIEW still needs an accepted final test as the latest result. After a later remediation or unsuccessful test only `cancel` leaves it.
- Rewind into IMPLEMENTATION: [survivors that may carry](./PLANNING_CONTRACT.md#successor-rewind-re-entry) keep their receipt and spend. The default work and units that cannot carry are delivered again.
- Rewind to an earlier phase: nothing downstream is withdrawn yet. The next accepted exit replaces the basis and withdraws the results built on the old one, phase by phase. A new approval reopens PREPARE_CODEBASE and PRE, `codebase_prepared` reopens PRE, and `baseline_ready` reopens IMPLEMENTATION. The routes above then reopen testing and review. Without a published rewind before them these exits reopen nothing.
- A plan with execution units cannot be approved again once the closed history holds an IMPLEMENTATION boundary, even one that never started. The plan check refuses with `execution_unit_revision_unsupported`, also when the new plan drops the units. After a rewind to plan approval use `cancel`. Before that boundary the [PRE reapproval](./PLANNING_CONTRACT.md#pre-execution-unit-reapproval) conditions apply. Post-unit remediation reapproval is no way out: it needs a REMEDIATION_APPROVAL entered by review `findings_found`, not by a rewind.
- A rebind must name the original aggregate baseline unchanged, so a withdrawn baseline has no replacement. The host refuses to bind it again or to approve over it. Use `cancel`.

## Cancellation and maintenance

### Host cancel action

`submit(..., action="cancel", payload={"user_decision_ref": ...})` is an authenticated main-only host action from every nonterminal state in all four definition-6 workflows, including `BLOCKED`, a null policy and before bootstrap. Keep request shape, workflow and operation identity, the actual `core.user_decision`, the short-lived OS state lock and `expected_revision`. A regular transition-publish cannot cancel. A missing or forged decision, unreadable state, wrong identity, stale revision or terminal source still refuses.

Cancellation takes its own path before deep operation/history lookup, pending integration, phase classification, native journals, correction checks and debt. Damaged control or evidence is not a damaged user decision. Collect each observation independently; a missing ref, invalid JSON/type/hash or broken or cyclic history never vetoes an otherwise authorized cancellation. Unknown identifiers and paths are `null`, not guesses. Never expose tokens or private payloads.

The result always contains `outcome: "cancelled"`, `delivered: false`, `cancel` and these arrays, even when empty:

| Array | Fields in each observation |
|---|---|
| `open_attempts` | `attempt_id`, `workspace`, `allowed_paths` |
| `unterminated_children` | `attempt_id`, `child_id`, `tool_call_id` |
| `pending_publications` | `operation_id`, `effect`, `target_ref`, `oid` |
| `unreadable` | Field name or ref and a short error |

Observe armed boundaries as well as attempts, unmatched claims, parent/delegated markers and lifecycle records. Include children of replaced work if no terminal is known. An admission with no known child is identified by its call; vetoed or unspawned work is not a child. Report pending plan/integrate/revert reservations, excluding reservations with a corresponding committed receipt. A pending reservation is not proof that Git ran.

One state CAS sets `CANCELLED`, terminal status, active agent, approval requirement, timestamp and final edge. Preserve prior attempts, claims, markers, workspace, returns, indexes, receipts and history as-is for inspection. Write the new operation's decision, observations and result using the existing operation/postimage format; keep `previous` as an opaque pointer without reading its old head or repairing a damaged publication log. Cancellation is not shared attempt retirement, cleanup, Git settlement, a new recovery anchor or certification of earlier history.

After acknowledgment loss, `operation`, `inspect` and exact replay read the cancel operation's own facts. Exact replay returns the recorded result without a second CAS; known reuse of the ID with different content conflicts. Do not scan history for previously used consent. Verification checks the new cancel record, not the damaged earlier chain. Only `CANCELLED` may keep open work; `COMPLETED` and `DEFERRED` may not.

Cancellation asserts no delivery or success, rolls back nothing, stops no writer and leaves no writer-path protection. A child may keep writing after cancellation. The user must inspect `git diff`, the reported workspaces and refs before restarting.

### Races

The OS state lock and CAS order cancellation against other state writes:

- Cancel before admission prevents the reservation from spawning.
- Admission before cancel is reported, not waited on or cleaned up.
- A terminal or publication committed before cancel is observed where readable; cancellation does not settle a pending Git effect.
- A callback after `CANCELLED` cannot publish state or resume work.
- Terminal `inspect` offers no publication or child continuation actions.

### Inventory

RUNTIME defines [checkout admission](./RUNTIME_CONTRACT.md#inventory-classification-and-admission) by `current_state`. `CANCELLED` is settled even when attempts, children or Git reservations remain. These observations do not block external writers or a new workflow and do not prove that the old writer stopped.

### Terminal maintenance

A terminal workflow never resumes business work. Cancellation preserves outstanding data for user inspection, not a cancel-specific cleanup or Git-settlement procedure. `revert` and `invalidate` are refused after terminal.

Receipt-specific `accept-as-is` remains a successor only for open receipt debt with no linked accepted delivery, prior advisory and a separate user decision bound to that receipt. It moves the receipt to `kept_as_is` on the checked baseline under workflow CAS, without delivery, staleness, rewind, Git or reopened business actions.

## Damaged data

Nothing scans for damaged files or keeps a list of them. An action reads what it needs and refuses when that is missing or changed. Never infer success from a missing file.

- **Control records** (attempt, boundary, claim, resolution, receipt, operation chain or marker): dependent actions refuse. Never integrate or revert by a caller-supplied OID.
- **Sealed evidence** (for example a report, manifest, plan check or skip decision): the user may withdraw its head with [`invalidate`](#successor-correction), even if the file is damaged. The host finds the head in the publication log and needs a new user decision; it does not open the withdrawn file. The records that the log itself reads must be readable. `revert` and a live `accept-as-is` also need the full current context.
- **Withdrawn does not mean resumable.** The rewind checks only schema and state model. The next operation needs its own sources: deliver the work again, or present the plan again while the originals it is compared with are readable. If the head cannot be identified, or the original plan or aggregate baseline is lost, only `cancel` is left. Inspect the unfinished work, then start again.

Host cancellation remains available if the state itself, workflow identity and user decision can be read and the state can be written. It reports independent faults rather than requiring a complete control chain, known paths, a recovery anchor or a repaired operation head. An unreadable or truncated state JSON is outside this guarantee. `inspect` may return a [degraded view](./RUNTIME_CONTRACT.md#main-operations); such a view grants no authority for other writes.

## Multi-unit PRE

RUNTIME owns the declaration, dispatch, observation and aggregate rules for [ordered PRE units](./RUNTIME_CONTRACT.md#ordered-pre-units), which also apply to every unit here.

- **Several units.** Run them one at a time in the approved order. After each accepted result select again: an earlier unit that became stale comes before a later one.
- **Stale unit.** A unit becomes stale when its current `test_write_scope` plus `inputs` fingerprint differs from its sealed observation. This opens a new occurrence in the phase. Staleness creates no debt and reverts no integrated test. The unit reruns on the new baseline and the new result becomes head. Only a user successor creates debt.
- **Failed unit.** `test_artifact_failure` returns to that unit with the same `work_id` and occurrence.
- **Skipped unit.** An optional unit may be `skipped` by a recorded orchestrator decision. That is an effective result, not a pass, and the unit is never redispatched.
  - Under an unchanged declaration the skip survives later stages and a rewind to PRE, read from the retained PRE exit. Withdrawing its decision ends it.
  - Later reads never open a withdrawn decision, whose bytes may be damaged.
  - A skip pointer does not prove which unit it skipped.
- **Narrowed scope.** Only a verified [remediation](#integration-debt-and-remediation) narrows a unit's write scope, to exactly its bound receipt paths.
- **Changed declaration.** It needs an approved plan revision. Unchanged declarations keep their results across that revision.

## Unit repair and reapproval

These are bounded exceptions beside PLANNING's [unit rules](./PLANNING_CONTRACT.md#sequential-execution-unit-projection). Anything outside them refuses.

### POST repair

A fresh unit plan, or one reapproved during PRE, may repair its units after an actual failed TESTING returns to IMPLEMENTATION. The repair stays under the same intent.

- **Disjoint units.** Prior completions [carry](./PLANNING_CONTRACT.md#post-production-failure-re-entry) only while their exact snapshot and dependency receipts stay valid. A superseded dependency requires a fresh substantive delivery or an approved zero-delta revalidation.
- **Shared path.** No completion of such a plan carries, so its required units need new deliveries. The successor may finish with zero delta only if the plan consists of exactly these two required units and the successor has `allow_dependency_revalidation`. It must match the predecessor's current accepted shared snapshot and its own unchanged nonshared bytes, and it keeps the normal handover proof.

### Post-unit remediation reapproval

The first remediation reapproval after completed units may only append remediation CHG and TASK rows with exact newly approved production paths. It needs a successful final test and then a completed review that returned `findings_found` to REMEDIATION_APPROVAL.

- Unit mapping, existing graph rows, and the spec and verification identities stay unchanged. The approval keeps the original role scopes and adds only the new production paths.
- The knowledge decision stays unchanged. With capture, the declaration, prospective registry and accuracy documents stay, and the registry continues from the last actual result. The extension adds no document or index path.
- It refuses plans with optional units, `reuse_only_paths` or `allow_dependency_revalidation`, and a second or profiled revision. Earlier PRE reapprovals stay in the retained history and no attempt is renewed.
- With an ordered shared path the live snapshot is checked at the final verified handover owner.
- Completed units never run again under the new intent, and no later remediation may change their code.

## Missing-knowledge repair

This repair opens when main publishes a failed final receipt as [Knowledge completeness](./RUNTIME_CONTRACT.md#knowledge-completeness) says. The finding is main's: the review stays accepted and its return unchanged. It needs no REMEDIATION_APPROVAL, because the plan already approved the files. A test-only approval cannot replace it.

**Implementer scope.** The latest TESTING departure since the repair opened decides:

| Latest TESTING departure | Scope of each dispatch |
|---|---|
| `production_failure` to REMEDIATION with a delivered report whose status is `failed` | Exactly the missing documents, optionally with approved production code |
| None, or any other, including a `blocked` or undelivered report | Exactly the missing documents |

- The missing documents are the document and index paths in the receipt. Name all of them and no other document. One attempt need not change them all.
- **Code, plan without a trace:** any part of the approved production scope. **Plan with a [versioned trace](./RUNTIME_CONTRACT.md#versioned-planning-trace):** all code paths of its REMEDIATION implementer tasks or none. An IMPLEMENTATION task opens no code.
- Tester-owned, reuse-only and handover paths stay closed, and the dispatch claims no unit. After a post-unit reapproval, code of the retained units stays closed too; only their missing documents may be written.
- The host reads the status that the resolution recorded when the report was received, not a report file or `testing.last_result`.
- `compile_failed` and a retry change nothing.
- **Integration debt is the only narrower scope.** A [debt remediation](#integration-debt-and-remediation) writes exactly the paths of its bound receipts, and these must lie inside the scope above. A replacement claim keeps the binding.

**End.** The repair passes TESTING and a new review. The next review verdict, `review_accepted` or `findings_found`, ends it. A blocked review gives no verdict. If knowledge is still missing at the next completion, the new receipt replaces the old set.

**Defect in code that the repair may not write.** If the tests pass, a reviewer can report it as an ordinary finding with the normal routes. If the test fails, no route widens this repair. The user may decide a [successor correction](#successor-correction) of the implementation delivery that rewinds to IMPLEMENTATION, where that is eligible. Otherwise, and always for retained units after a post-unit reapproval, use [`cancel`](#host-cancel-action) and start separately approved work.

## Admission refusal and operational BLOCKED

For both routes first submit `ordinary-publish` with `execution.blocker` and its original resume target. Publish only the original edge of that stage to BLOCKED, with its own event:

| Stage | Event |
|---|---|
| PREPARE_CODEBASE | `preparation_blocked` |
| PRE_IMPLEMENT_TESTING | `pre_testing_blocked` |
| IMPLEMENTATION | `blocked` |
| TESTING | `testing_blocked` |

### Admission refusal

`core-admission-refusal` proposes an observation-bound refusal, not a synthetic result. Only a reproducible `retry_predecessor_invalid` at an idle IMPLEMENTATION frontier qualifies.

1. After the blocker is recorded persist the refusal.
2. Put its exact pointer in the transition decision's `admission_refusal` and `evidence`.
3. Under the OS state lock and CAS, publication recomputes state, history and its tail, intent, dispatch records, markers and the digest of the approved files. Records are classified by contract and exact pointers, not by filename alone. Any mismatch or uncertainty keeps the boundary. Inspect the exact attempt, replace the same work or close it without delivery; use user-consented cancellation when no continuation is legal. Publication-lock files, guard metadata and unpublished arm artifacts are not observation or refusal inputs.

A ceiling warning is not an admission refusal or a BLOCKED reason. Writers that do not cooperate stay outside the CAS guarantee.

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
| Transition | Workflow ID, history sequence and prefix, and ordinary decision |
| Core execution | Workflow, derived stage slot and intent, dispatch ID, boundary, claim and resolution pointers |
| Result | Indexed candidate and delivery revision pointers |
| Tester | Cycle token and stage or dispatch envelope |
| Host | Original operation ID, request, attempt, native chain, snapshot and disposition |

- **Without equivalence hold.** Never delete orphan evidence, repeat external work or repin immutable pointers. Accepted returns need original evidence, never automatic reindexing or redispatch. Inspect the original operation and resolution.

## Committed return lookup

After a lost acknowledgment settle the reply through the original operation record: call `operation(original_id)` first. It returns the recorded operation without a state write, review-cycle increment or launch. Resubmitting the same request with that ID does the same only when the operation is already recorded; otherwise it is an ordinary submission under the usual revision checks. A verified state-linked resolution, its original index row and the matching attempt remain required for acceptance.

- Finalization has no separate replay path. A `finalize-return` with another operation ID after the boundary closes is an ordinary refusal: `Finalization requires the exact outstanding boundary`. It returns no finalization result, changes no resolution and advances no review cycle. The host may record that refusal like any other one.
- Changed request content cannot reuse the original operation ID.
- Evidence files without the state CAS are not a result. Use the original raw return, ordinary evidence and required review report with `finalize-return`; never insert a core index separately or reuse caller-supplied acceptance.
- Missing, changed or contradictory originals grant no rollback, retry, transition or successor authority. Preserve evidence for diagnosis. No old-format reader is retained; old cancellation records may be partly unreadable as described under [historical disposition](#historical-disposition).

## Unresolved work

From any actual main, `inspect(workflow_id)` and look up the original `operation(operation_id)`. A missing reply or event proves neither delivery nor cessation.

- A veto closes itself under the exact-claim rule in [attempt accounting](#attempt-accounting).
- For a missing or bad return, use [same-work replacement](#shared-retirement), or submit `non-delivery` with `attempt_id` and `reason_ref` without a terminal.
- Repeat an unclaimed arm for the same work with freshly prepared evidence; no attempt is created or charged.
- With a usable return and exact retained terminal, reconcile the frozen snapshot and then finalize. Existing evidence alone grants no acceptance.
- For everything else, preserve the evidence and use user-consented [cancel](#host-cancel-action). The old child may still write; main must inspect its workspace and `git diff`.

### Host identity and liveness

At claim, `attempt.host` records `{pid,start_utc_ticks,domain}` for the agent host, not the Python server or a separate child PID. Compare PID/start only within the original process observation domain.

| Platform | Start value | Observation domain |
|---|---|---|
| Windows | Creation date as UTC .NET ticks in whole microseconds | Boot GUID and SHA-256 of canonical `MachineGuid` |
| Linux | Boot-relative start ticks, not UTC despite the field name | Kernel `boot_id` and PID namespace inode |
| macOS (`darwin`) | UTC start with one-second resolution | `kern.boottime` and hostname; not verified natively |

The same PID and start means alive; a missing PID in a complete observation or a later start at that PID means exited. Unavailable, contradictory or cross-domain observations, including WSL versus Windows, are unknown. These observations preserve host authentication and parent-liveness checks; they do not prove that independent jobs stopped. The host never kills processes.

### Snapshot reconciliation

**Open attempt with a retained terminal.** Inspect `settlement` before acting.

- `snapshot_retained`: use the displayed immutable snapshot and original base, even if the writer now differs.
- `snapshot_unavailable`: submit the displayed `recovery` payload to `reconcile-snapshot` for explicit rejection only.
- The `terminal:<sha256>` selector identifies evidence, not a commit. Never capture the directory again.
- `no_delta` recovery projects the retained read-only terminal only.
- After a crash behind the terminal CAS, `reconcile-snapshot` collects the exact markers of its own attempt even when native lifecycle evidence is present. Pin recovery still requires its existing native-lifecycle checks. Live delegated writers, foreign markers and wrong OIDs refuse.
- For `code_reviewer`, the host releases the exact parent marker under the lock after retaining the terminal and before the `integrated/no_delta` CAS. After that CAS finalize directly; a crash before it leaves the attempt open for exact terminal reconciliation.

### Pending publication

**Pending `plan-publication`.** Check the original operation's `plan_publication` receipt. While nonterminal, submit the same action and payload with a fresh ID and the current revision. Only the recorded proposal, original target baseline, approved manifest, marker, OID and matching index can settle it. The new receipt identifies the original operation, and replay of the original ID still reports its recorded result. An intervening edit or ref mismatch stays pending; do not prepare a replacement approval.

**Pending Git integration.** Check `operation` first after acknowledgment loss. Inspect the exact target ref, index, files, frozen OID and original request. While nonterminal, reconcile only the same `reconcile-snapshot` payload with a fresh operation ID and the current revision; replay of the original ID reports its recorded outcome. Never substitute rejection, re-stage the live directory, repeat an unverified effect or overwrite intervening edits. A moved ref, ambiguous checkout or unprovable effect stays pending for inspection. User-consented cancellation reports it without settlement or further Git effects.

### Historical disposition

Finished and old records are read-only. No command [certifies them again](./RUNTIME_CONTRACT.md#evidence-is-judged-once), and none is migrated.

- Read an unsupported old format with the old code separately; never add a compatibility reader to the current runtime, infer a live owner or rewrite history.
- **Records with retired knowledge scheduling.** Live operations refuse scopes and intents that carry its fields, even null ones, so such a workflow cannot continue: cancel it and start fresh. A finished record is not rewritten.
- Historical v5 validation needs the pinned harness. Staged v6 fixtures from that harness are not production history.
- **Old cancellation records.** Earlier cancellation formats are retained data, not a migration or recovery mechanism. Inventory reads only `current_state`. `inspect` may return partial information for them; that is not deletion authority.
- Preserve uncertain or unrecoverable state, evidence and workspaces unchanged. Isolate any separately approved successor from them. Never relabel the original as repaired, cancelled or complete.

## Retained operations

| Operation | Use |
|---|---|
| `claim` | Atomically replace unresolved work with a newly prepared claim for the same work. |
| `arm`, `review-arm` | Repeat an unclaimed boundary for the same work with fresh evidence, without charging an attempt. |
| `non-delivery` | Close the exact attempt without a terminal or immediate rerun; needs `attempt_id` and `reason_ref`. |
| `reconcile-snapshot` | Exact retained or unavailable snapshot settlement; never recaptures. |
| `cancel` | User-consented host cancellation from any nonterminal state. |

`redeliver` and `index-result` are not retained. Delivery comes only from ordinary finalization of a new attempt, and no recovery action indexes a result.
