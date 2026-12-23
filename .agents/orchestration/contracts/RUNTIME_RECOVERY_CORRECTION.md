# Runtime — Recovery and correction

**Loading condition:** Before status/history investigation, interruption, no-start, partial work, unresolved claim, attempt budget or grant, non-delivery, integration debt, successor correction, cancellation, fence, damaged ref, multi-unit PRE, ambiguous publication, marker/lock repair, abnormal hold or quarantine.

Orchestrator only. Apply with [RUNTIME](./RUNTIME_CONTRACT.md). Never infer cessation or retry automatically.
No correction or maintenance action launches work, accepts an unevidenced delivery or skips PRE, TESTING or review.

## Attempt state and work identity

Each attempt has three independent axes:

| Axis | Values |
|---|---|
| lifecycle | `unclaimed`, `vetoed`, `open`, `terminal`, `interrupted` |
| git | `no_delta`, `retained`, `rejected`, `integrated`, `reverted`, `kept_as_is` |
| delivery | `pending`, `accepted`, `failed`, `not_started`, `not_delivered`, `cancelled` |

Neither `git=rejected` nor `git=integrated` means the delivery was accepted.

### Work and occurrence identity

- `work_id = (workflow, role, phase, unit_id|default, generation)` is immutable and issued by approval.
  Implementation and PRE units are one work each; a phase without units has one default work per role/phase.
  `generation` increases only when a new approval declares genuinely new work for the same key with
  `new_generation: true`; a changed intent digest alone does not.
- `occurrence_id = (work_id, ordinal)`; the ordinal increases monotonically per work. A new occurrence opens when
  the workflow re-enters a phase (failure route, `BLOCKED` resume, `successor-rewind`) only for work whose head
  is invalidated or stale or that has no result, or when a head becomes stale within the phase (PRE units below).
  Work with an effective fresh head is kept, not rerun. TESTING `production_failure` invalidates the implementation
  heads within the [failure scope](#direct-failure-scope), so those works open new occurrences.
- An occurrence has at most one effective head.
- `entry_sequence` orders evidence and proves stage entry. It never decides eligibility or resets spend.

### Effective work

Arm, claim, implementation carry and historical replay read one view of current accepted heads. A fresh head
refuses another attempt with `retry_predecessor_invalid`, also after BLOCKED or under a changed intent. A failed
newer attempt shadows the older success; it never restores it.

A verified route withdraws only heads older than the result it cites:

| Route | Work whose basis changed |
|---|---|
| TESTING `production_failure` → IMPLEMENTATION | Units in the declared failure scope, or the one default work |
| TESTING `production_failure` → REMEDIATION | Default remediation |
| CODE_REVIEW `findings_found` → TESTING | Final testing (test-only findings) |
| CODE_REVIEW `findings_found` → REMEDIATION, or through an approved REMEDIATION_APPROVAL | The approved target: remediation, or testing when test-only |
| Accepted IMPLEMENTATION or REMEDIATION return → TESTING | Final testing |
| `tests_passed` → CODE_REVIEW | Review, including an accepted advisor-only review |

An advisor-only findings route counts only with its pinned checkpoint. A new execution plan or approval alone
opens nothing, and no route reopens PREPARE_CODEBASE. A replaced dependency receipt makes the dependent unit
stale. Successor invalidation, stale cutoffs and rewind withdraw heads per [correction](#stale-cutoff-and-rewind).
A retry across intents needs every step between them: the committed `bind`, then its own `plan_revision_ready` or
`approved` transition, in order and all published before the arm. A missing, undated, reordered or later
publication at any step refuses. Same-intent retries need none of this.

Replay judges each attempt at its arm publication: preceding results, routes, grants and corrections only, never
later evidence or today's files. A route without its own transition publication and provenance proves nothing, so
history from before the log keeps its original restrictions.

### Direct failure scope

With explicit execution units, `production_failure` → IMPLEMENTATION requires `failure_scope` in the ordinary
decision:

```json
{"resolution": "EvidencePointer", "intent": "EvidencePointer", "projection_digest": "sha256", "unit_ids": ["TASK-001"]}
```

- Name exactly the units the verified failed report directly affects, sorted and distinct, and explain why in
  `rationale`. Ask before publishing when the set is unknown. Dependents follow through their receipts.
- Cite both pointers in `evidence`: the latest failed TESTING resolution and the current intent.
- The host derives the works from the implementation aggregate that entered this test. It refuses missing, empty,
  stale, foreign or extra scope before CAS, and scope on any other route or on a default plan. It proves identity
  and membership, not the causal judgment.
- Only named heads leave carry and exit until replaced. Units that cannot carry (a shared path's owners, or a
  staged plan without `allow_dependency_revalidation`) still need their own replacement, so name them when the
  failure touches them.
- Older decisions without scope stay readable. They reopen no explicit unit.

### Attempt budget and no-start

- Consumed attempts have lifecycle `open`, `terminal` or `interrupted`. An evidenced `not_started` attempt
  consumes nothing.
- Budget = `slot_attempts` (5) + one per user grant for that `work_id`. A new occurrence never resets it, and only
  different work with a new approval gets a new budget. There is no root, workflow or category ceiling.
- Admission of an occurrence requires: consumed attempts below budget; no effective head; the nearest predecessor
  retired; no conflicting pending effect or fence; no blocking debt.
- After an evidenced `not_started`, never auto-retry that work. Admit it again only on a changed relevant input
  (role, scope, prompt digest, baseline), recorded evidence that the cause was handled (decision with
  `reason_ref`), or a user decision. No new intent or work is needed.
- Exhaustion reports only `slot_attempts_exhausted`. Exits are a grant, cancellation, or a successor when a head
  or receipt exists. A grant needs every attempt of the `work_id` retired and binds `work_id`,
  `user_decision_ref` and `operation_id`; replay adds nothing, and a grant never legitimizes over-budget history.

### Shared retirement

`interrupted`, `not_delivered` and `cancelled` share one retirement: identify the exact attempt, claim and
boundary; record the resolution; retire claim, boundary and `expected_review`; forbid delivery; replay cleanup by
hash and by attempt.

| Path | Condition | Caller | Specific effect |
|---|---|---|---|
| Ordinary delivery | `terminal`, valid return, reconciled snapshot | Orchestrator | Ordinary finalization |
| `interrupted` | No terminal; [interruption procedure](#interrupted-work-and-retained-evidence) passed | Orchestrator | Retires as non-delivery |
| `non-delivery` | `terminal` or interruption passed; return missing, invalid or unacceptable | Orchestrator | Unintegrated snapshot ⇒ `git=rejected`; integrated snapshot keeps `git=integrated` and opens debt. No Git effect. |
| `cancelled` | [Host cancellation](#cancellation-and-maintenance) | User | Below |

### Integration debt and remediation

- Debt is a Git effect without an effective settlement. Every effective receipt (not `reverted` or `kept_as_is`)
  needs exactly one: `delivered` (that attempt's delivery is accepted and effective), `remediated` (an accepted
  remediation bound by `debt_ref`), `reverted`, `kept_as_is`, or `empty` (replay-verifiable equal snapshot and
  before/after tree OIDs). Invalidating a settling delivery reopens the debt.
- `integrated` with `delivery=pending` is waiting debt: it blocks only clean-baseline actions (forward transition,
  completion) until valid finalization settles it as `delivered`.
- Open debt (`integrated_debt`) blocks forward transition, completion, admission of later work and ordinary
  admission of the same `work_id`.
- Debts of one `work_id` form a lineage; debts of another lineage are never bypassed.
- Remediation is a special occurrence of the same `work_id`. It inherits budget, role (receipt role: PRE ⇒ tester,
  implementation ⇒ implementer; a mixed receipt is invalid) and path kind. Its authority scope is the union of
  the checked paths of its `debt_ref` receipts in one lineage, not the full unit scope. It dispatches only in the
  original work's phase (rewind first), needs a user decision and a fresh approval when the original is stale,
  and keeps lifecycle, fence, PRE, TESTING and review. One open remediation per lineage; a failed remediation
  leaves the debt open and the next needs another user decision. A remediation that integrates and is not
  delivered joins the same lineage.

### Effective projection

Physical history is immutable; replay verifies each record's provenance at its original time, except quarantined
payloads. The projection is a pure fold in CAS order: each publication has a per-workflow monotonic
`publication_seq`, and facts written by one CAS are one atomic group ordered by request position. It yields
effective heads, occurrences, consumed attempts, budgets, debt, fences, resource conflicts, the stale set,
`cancel_plan` and permitted maintenance. Admission, transition, PRE aggregation, completion, `inspect`, inventory
and the scope guard all read it. Evidence sealed outside a publication binds to the first publication that
recognizes it; each later reference is a use.

## Successor correction

A successor is a user-decided, append-only correction. Delivery after a successor always comes from an ordinary
attempt that becomes the next head; there is no `replace`, and the head chain keeps its root identity.

### Head invalidation

- Target: an effective head in the same workflow, either an accepted occurrence delivery, sealed evidence or an
  integration receipt. CAS covers revision and head; forks, cycles, stale targets and other workflows refuse.
- Lifecycle, claim, consent and operation-receipt evidence cannot be invalidated. Approval is never a direct
  target; it becomes stale when its basis does.
- Record: `kind ∈ {invalidate, revert, accept-as-is}`, `target`, `reason`, `user_decision_ref`,
  `operation_id`, `publication_seq`, `stale[]`, `rewind_to?`, `git?`.

### Receipt and delivery linkage

- An accepted delivery with an integration receipt is linked both ways: `delivery.receipt_ref` ↔
  `receipt.delivery_ref`. Invalidating the delivery opens debt for the receipt.
- `revert` invalidates the linked delivery in the same CAS, with the same cutoff and rewind.
- `accept-as-is` invalidates no delivery; it settles debt only when no accepted delivery is linked to the receipt.
- A Git disposition makes stale only results that depend on that receipt or delivery.

### Revert through Git publication

Reserve a pending receipt, run the marker-guarded Git transaction (`update-ref` CAS on the checked baseline) in the
host worktree, settle, then commit the receipt. Pin target ref, snapshot OID, baseline, revert OID and paths.
Replay returns the recorded outcome and never reverts twice. Conflict or drift before the Git CAS refuses without
effect; the user then approves remediation on the current baseline using the original budget. A crash after the
Git CAS follows [effect recording](#blocking-controls): the receipt and its settlement become `reverted`.

### Stale cutoff and rewind

- `target_seq` is the earliest CAS that created, sealed or accepted the target; `correction_seq` is the
  successor's CAS.
- Host finalization publishes no resolution pointer. A delivery's `target_seq` is the CAS that carries its boundary
  and return, or its resolution; a later citation never dates it. `0` means older than the log. A delivery the log
  armed but never accepted refuses with `successor_target_undated`.
- Invalidated: the target, business results bound to it (including its atomic group) and the linked
  delivery or receipt. A delivery is bound when one of its own publications (arm through acceptance) sealed the
  target or used it stale, when it pins the withdrawn evidence, or when it is a later delivery of the corrected
  receipt's own work.
- Stale: every use with `target_seq < seq < correction_seq` along the execution line, loops included, for
  evidence, returns, approvals and aggregates only. Controls, provenance, grants, user decisions, budgets and
  facts in the correction's atomic group never go stale.
- Before live authorization and in replay, the publication groups that carry a correction or settlement must equal those
  in the postimage of the newest operation not marked `log_unpinned`, and each `invalidate` or `revert` is recomputed
  from the publications before it. A missing, altered or added group refuses. `cancel` and `recover-lock` do not need
  this check to pass; an operation committed over groups that differ from a readable postimage is marked `log_unpinned`
  and never becomes the reference. A revert recorded by `cancel` counts only with a pending effect recorded as `happened`.
- Trust boundary: the host trusts the runtime state file and operation chain it writes. The guard, not this check, keeps
  agents from editing them. The comparison catches accidental or partial damage; it is no defence against deliberate edits.
- Known limits of this check:
  - Other publication groups are not compared, although they help decide what a correction withdraws.
  - A `cancel` over an unreadable postimage makes the log it commits the new reference.
  - The inventory, which admits external writers, reads settlements without this check.
  - Recording a `happened` revert during `cancel` reads the live log and can fail on an unreadable fact.
- Withdrawal covers unsuccessful returns too: a withdrawn failure or finding authorizes no transition. A fresh attempt
  in that phase follows under the normal retry and budget rules, and its result can exit.
- Publication order alone withdraws nothing. Independent deliveries stay fresh, whichever came first, and refuse a
  retry with unchanged spend. A dependent of withdrawn work cannot satisfy an exit until it is delivered on the
  replacement.
- Host transition `successor-rewind` returns to the earliest of: the phase that created the target, phases with a
  stale use, and approval when its basis is stale. It needs a closed frontier (no open attempt, unrecorded pending
  effect, hold or conflicting fence); otherwise the successor refuses and lists the prerequisite work. It opens
  occurrences only for invalidated or stale work and runs nothing.
- A re-entered phase exits only on a delivery accepted since the rewind; a withdrawn delivery exits nothing, also
  without a rewind. If no result of the target phase is bound to the target, its latest accepted one is delivered
  again; otherwise the phase could neither dispatch nor exit. A rewind to CODE_REVIEW still needs an accepted final
  test as the latest result: after a later remediation or unsuccessful test only `cancel` leaves it.
- Rewind into IMPLEMENTATION: [survivors that may carry](./PLANNING_CONTRACT.md#successor-rewind-re-entry) keep their
  receipt and spend. The default work and units that cannot carry are delivered again.
- Rewind to an earlier phase: nothing downstream is withdrawn yet. The next accepted exit replaces the basis and
  withdraws the results built on the old one, phase by phase: a new approval reopens PREPARE_CODEBASE and PRE,
  `codebase_prepared` reopens PRE and `baseline_ready` reopens IMPLEMENTATION. The routes above then reopen testing
  and review. Without a published rewind before them these exits reopen nothing.
  - A plan with execution units, staged or not, cannot be approved again once the closed history holds an
    IMPLEMENTATION boundary, even one that never started: the plan check refuses with
    `execution_unit_revision_unsupported`, also when the new plan drops the units. After a rewind to plan approval
    use `cancel`. Before that boundary the
    [PRE reapproval](./PLANNING_CONTRACT.md#pre-execution-unit-reapproval) conditions apply. Post-unit remediation
    reapproval is no way out: it needs a REMEDIATION_APPROVAL entered by review `findings_found`, not by a rewind.
  - A rebind must name the original aggregate baseline unchanged, so a withdrawn baseline has no replacement: the
    host refuses to bind it again or to approve over it. Use `cancel`. Replay of retained history does not refuse it.

## Cancellation and maintenance

### Host cancel action

`cancel` is a user-consented host action from every nonterminal state, including a null `policy` (no policy, intent
or approval needed). It shares publication exclusion and CAS with other actions, records `cancelled → CANCELLED`
with audit, and replays from its own facts. A regular `transition-publish` cannot cancel; missing or forged consent
and tampered cancellation history refuse. `cancel_plan` is a read of the same control classifier `submit` uses;
it is never persisted and carries no authority.

### Blocking controls

| Control without effect | Handling |
|---|---|
| Lock held by a live publisher | Wait and reload; never steal it. |
| Orphan lock with attributable source, including bootstrap | `recover-lock`, then cancel. |
| Orphan lock without attributable source | Outside U5: report; the operator quarantines and records it. |
| Pending integrate, revert or plan publication proven not to have happened by marker/ref | Cancel records the reservation disposition in the same CAS. |
| Indexed hold, prepared finalization | Settlement with provenance; no delivery is published. |
| Partial recovery, planner window, parent writer, delegated writer | Retire the logical control; live write capability becomes a writer fence. |
| Open attempt, claim, boundary, `expected_review` | Shared retirement as `cancelled`. |
| Stop fence | Append-only settlement bound to workflow, fence hash and cancellation receipt. |

When a marker proves a pending effect happened but the host died before the state CAS, record the receipt for
the actual effect (integrated, reverted, plan committed) at the marker's OID and never run Git again. If checkout,
index or target files differ from the postimage, add a `checkout_drift` diagnostic with paths and fence those
paths; never overwrite newer changes or auto-approve a publication proposal. An integrated effect without
accepted delivery becomes debt that stays with the CANCELLED workflow, is reported to the user and blocks
[external writers](#inventory-and-grants) until settled. Cancel then proceeds normally.

### Writer fences

- Retiring an attempt whose writer has not passed the [interruption procedure](#interrupted-work-and-retained-evidence),
  or with `checkout_drift`, fences what the writer could write: allowed paths, worktree, `knowledge-attempt/*`
  branch, delegated-writer paths and drifted paths. Host-only target refs are checked against fenced paths under
  exclusion before each Git publication.
- Each fence records its cause, `writer_alive_or_unknown` or `checkout_drift`, and each cause has its own
  release obligation.
- A fence blocks admission, grants and host publication of every workflow whose requested resources intersect it.
  Main is never blocked; `inspect` and the main hook warn when main writes a fenced path.

### Races

CAS under publication exclusion decides: cancel before admission voids the reservation and spawns nothing;
admission before cancel retires the claim, fenced if the writer is not safe; a terminal or integration before
cancel is reloaded and recorded from actual Git first. A callback after retirement is authenticated against the
exact attempt, claim and child and only appends late evidence; it never reopens lifecycle or integrates. A crash
during cleanup replays for the same attempt.

### Inventory and grants

- Classify the envelope before validation from `definition`, `workflow_id`, `current_state`, profile marker and
  `projection_version`. Pre-Phase-2 v6 records without `projection_version` and S/Harness/v5 records are `legacy`:
  read envelope and control files only.
- A nonterminal workflow in the checkout blocks child grants (DIRECT, planning, verify) for the whole checkout;
  its own `coordination`/`planning` grants are unchanged. A terminal workflow (`COMPLETED`, `CANCELLED`,
  `DEFERRED`) blocks managed claims only on resource conflicts with remaining live controls (unreleased writer
  fence, unrecorded pending effect, delegated writer, lock).
- External writer batches (`TARGETS:` items, planner included) are stricter: any such control or open integration
  debt (`integrated_debt:<attempt>`) leaves a terminal workflow unsettled and refuses the whole batch, whatever its
  paths and in every linked checkout. A settled terminal workflow blocks nothing.
- A control whose resources cannot be determined conflicts with everything as `unsupported_live_control` until
  the operator quarantines it. Inventory, resource admission, the scope guard and `inspect` share one classifier.

### Terminal maintenance

A terminal workflow allows only maintenance, never business actions: `recover-lock` (including bootstrap), replay
of retirement cleanup, recording a pending effect, `settle-uncertain-effect`, `release-fence`, and receipt-specific
`accept-as-is`. `accept-as-is` is the only successor after terminal: it needs open debt on the receipt (including
`uncertain`), no linked accepted delivery, prior advisory and a separate user decision bound to that receipt. It
moves the receipt to `kept_as_is` on the checked baseline under CAS and exclusion, without delivery, staleness,
rewind, Git or reopened business actions. `revert` and `invalidate` are refused after terminal. Until every open debt
of a terminal workflow is settled this way, it keeps blocking [external writers](#inventory-and-grants).

`release-fence` settles one cause; a resource is free only when every obligation on it is settled.

| Cause | Release condition |
|---|---|
| `writer_alive_or_unknown` | The attempt host has exited (same PID and start time) and either the descendant scan finds nothing or the user decides on the list scanned after that exit. A decision never replaces host exit. |
| `checkout_drift` | Paths are back at the postimage, or the user accepts the current state as baseline with path list and hashes. |

A settled stop fence and an unreleased writer fence can coexist; the projection reports each.

### Uncertain effects

`settle-uncertain-effect` applies to a pending integrate, revert or plan publication that can be proven neither
to have happened nor not (for example a damaged marker or moved ref) while reservation, target ref and paths are
known.

1. It requires the publisher host to have exited (PID and start time), every `writer_alive_or_unknown` obligation
   on those paths settled, and a user decision.
2. Under CAS and exclusion the user confirms the current baseline on the checked ref and paths, recording ref OID,
   per-path hashes and `user_decision_ref`. The reservation becomes immutable `settled_uncertain`, keeping its
   history. It assumes no outcome, creates no delivery, runs no Git and releases no other fence obligation.
3. A related integrate/revert receipt becomes `uncertain`; its debt closes only by a later user-chosen settlement
   (any settlement before terminal, only `accept-as-is` after).
4. If target ref or paths are unknown, essential control is lost (outside U5): report
   `unsupported_live_control` for operator quarantine. Never silently treat the effect as not having happened.

## Damaged data and recovery anchor

Classify by the ref's role in its record, not by file type:

| Ref | Role | When damaged |
|---|---|---|
| Attempt, boundary, claim record | control | Dependent actions refuse (`corrupt_control`); cancel uses the recovery anchor. |
| Operation chain, journal, marker | control | As above. Never integrate or revert by a caller-supplied OID. An undeterminable pending effect may have happened: keep the reservation and fence known paths. |
| Stop fence | control | Treated as present; cancel can settle it by user decision because the identity is in its filename. |
| Sealed return, report, manifest, evidence payload | business | Quarantine record: pointer, recorded and observed SHA, user decision. Replay verifies the record and provenance, never the payload, which is never reused. `invalidate` or `cancel` remain available. |

When some control is damaged but identity and current preimage remain (within U5), cancel writes an immutable
`recovery_anchor`: current state preimage SHA, still-verifiable controls with hashes, damaged control refs with
observed SHA, the cancel `operation_id` and the user decision. Replay then starts at the anchor; earlier chain is
historical evidence only, and cancel idempotency uses the anchored `operation_id`. Protections derived from damaged
controls stay conservative: a possible writer fences every known allowed path as `writer_alive_or_unknown`, and a
possible effect is recorded, never voided. Unknown allowed or touched paths are outside U5 and report
`unsupported_live_control` until quarantined. `inspect` offers a degraded view collecting independent faults as
`corrupt_refs` with roles; an unreadable state JSON is out of scope.

The anchor does not guarantee cancellation. Among other cases, `cancel` still refuses when:

- the newest operation record is damaged; or
- a claim is recorded at or behind the damaged operation record and the correction check above passes, because the
  claim can no longer be matched to its attempt.

## Multi-unit PRE

- The approved verification plan pins an ordered list of PRE units: `unit_id` (also the `work_id`), vector/check
  IDs, selector, `inputs` (files/globs read), `test_write_scope` (may be empty) and `required` or `optional`.
  Approval publication refuses a vector in more than one unit. Execution units accept
  `(PRE_IMPLEMENT_TESTING, tester)`.
- Dispatch only the next valid unit: the first without an effective fresh result or `skipped`.
  `test_artifact_failure` returns to that unit with the same `work_id` and occurrence.
- Each result records the baseline observed at run time: checkout OID plus the `inputs` fingerprint after the unit's
  own integrated delta. It is fresh while the fingerprint matches; its own delta never makes it stale. A later write
  to its `inputs` (later unit or remediation) makes it stale and opens a new occurrence in the phase. A unit without
  `inputs` becomes stale on any later PRE write. Input staleness creates no debt and reverts no integrated test; the
  unit reruns on the new baseline and the new result becomes head. Only a user successor creates debt.
- An optional unit may be `skipped` by a recorded orchestrator decision: an effective result, not a pass, never
  redispatched. Under an unchanged declaration the skip survives later stages and a rewind to PRE, read from the
  retained PRE exit; withdrawing its decision ends it. The earlier exit still verifies, without opening the withdrawn
  decision, whose bytes may be damaged.
- The aggregate holds the vector IDs of required units plus selected optional units, each with exactly one fresh
  result; `baseline_ready` depends only on it. A zero-obligation PRE still needs one tester attempt with an empty
  report and manifest; an empty aggregate is not a delivery by itself.
- A named unit is its own core work: the boundary carries `pre_unit` with the declaration and its digest, the
  occurrence and the pre-arm observations of the ordered prefix through the selected unit (prior result or skip
  pointer and current `inputs` fingerprint). Claim observes them again; replay reads only the retained values.
- Tester close seals the first observation as `knowledge-pre-unit-observation/v1`. It becomes a head only when the
  accepted delivery pins it. Without `inputs`, verified write history stales the unit even if the bytes came back.
- The dispatch names exactly the unit's `test_write_scope`; `[]` permits no write. A declaration outside the approved
  tester scope refuses whole, never reduced to its approved part. Only a verified
  [remediation](#integration-debt-and-remediation) narrows it, to exactly its bound receipt paths.
- Changing the declaration needs an approved plan revision. Unchanged declarations keep their results across it.
- `baseline_ready` retains the complete aggregate in the transition provenance. Replay requires the ordered
  declaration and digest of the closing boundary, not a self-consistent substitute. A skip pointer does not prove
  which unit it skipped. A default PRE needs none of these records, and a named ledger without them proves no result.
- Planner rule: reuse tests and run them by selector; add tests only for new behavior or named edge cases; keep
  each unit to about 8 vectors or 3 files. TESTING stays a single unit.

## Interrupted work and retained evidence

From any actual main, `inspect(workflow_id)` and look up the original `operation(operation_id)`.
Use read-only `knowledge_runtime.py --phase core-recovery-status` with the canonical state, or
`python .agents/scripts/knowledge_operator_recovery.py --root . --workflow-id <id>` for diagnostics.
Compare boundary, claim, attempt, host, lifecycle, original result index, snapshot and blockers. Inspection,
planning and read-only reconciliation remain possible while conflicting writes are fenced. A missing reply,
missing event or restarted UI says nothing about whether a launch ran.

- **Terminal recorded:** follow [snapshot reconciliation](./RUNTIME_CONTRACT.md#attempts-and-writer-routing)
  even if the host is alive. An open terminal writer cannot be interrupted. A rejected snapshot is not a
  delivered result. Missing ordinary return, existing index or prepared journal requires original evidence
  and [finalization checks](./RUNTIME_CONTRACT.md#finalization-and-indexed-holds), not another launch; an
  unacceptable return retires through `non-delivery`.
- **Positive pre-start veto:** only the exact durable synchronous veto from the cooperating guard proves
  a claimed invocation did not start. Use `core-no-start` to propose the diagnostic and then resolution;
  retain both and submit `no-start` where eligible. Neither external denial nor silence qualifies.
- **Open, no terminal or veto:** only the explicit `interrupted` CAS below can retire uncertain execution.
  Do not fabricate a diagnostic, result, acceptance, veto or terminal. An unclaimed arm is not an attempt.

### Host liveness and one-way descendant scan

At claim, `attempt.host` records `{pid,start_utc_ticks,domain}` for the process hosting the agents,
not the Python server or a separate agent PID. Compare starts only within the original process table.
The domain contains `provider`, `boot_id` and `pid_namespace`:

| Platform | Process rows and start value | Observation domain | Descendant scan |
|---|---|---|---|
| Windows | `NtQuerySystemInformation`: `ProcessId`, `ParentProcessId`, `CreationDate` as UTC .NET ticks in whole microseconds | Boot GUID and SHA-256 of the canonical `MachineGuid` | Visible chronological ancestry |
| Linux | `/proc/<pid>/stat`: PID, parent PID and boot-relative start ticks. Despite its name `start_utc_ticks` is **not UTC** here. | Kernel `boot_id` and PID namespace inode (`/proc/self/ns/pid`) | Visible chronological ancestry. Skip only vanished rows (`ENOENT`/`ESRCH`); malformed, truncated or otherwise unreadable rows make the scan `unknown`. |
| macOS (`darwin`) | `/bin/ps` with UTC `lstart`, one-second resolution | `kern.boottime` and hostname | Always `unknown`; interruption is unavailable even after observed exit. Not verified natively. |

Different or unverifiable domains (for example WSL and Windows sharing a checkout) make liveness and
descendant observation `unknown`, never evidence of exit. The timestamped probe reports `scan: null`
when liveness is not `exited`; interruption is refused. Inspect from the original observation domain.

1. The same PID and creation time means **alive**. Wait for native settlement or have the user stop the
   original host. A missing PID in a complete snapshot or a later start at that PID means **exited**;
   PID reuse alone is not clearance. Unavailable or contradictory observation is **unknown**. Neither
   `host_alive` nor `process_unknown` can be overridden by consent.
2. Only after exit, follow chronologically attributable parent links, respecting PID reuse. Show every
   match. A failed scan blocks. A successful empty result means **not detected**, never proven stopped.
   A vanished shell can break the chain to a still-running grandchild; detached services and scheduled
   jobs can escape the scan. A native terminal also does not prove all shell jobs stopped. The host never
   kills processes. On Windows and Linux liveness and ancestry use the same enumeration for each probe.
   On Linux, host exit normally reparents even direct children. A surviving writer can disappear from
   the host's ancestry before the scan and trigger no consent prompt. Check for surviving jobs
   independently before interruption, even when the scan reports `not_detected`.
3. Submit `interrupted` with the inspected revision, a fresh workflow-qualified operation ID and only
   `{attempt_id}`. If descendants match, stop them manually and inspect again, or explicitly accept the
   risk for that list. The OMP adapter checks for a previous operation first, inspects the attempt and
   displays workflow, attempt and matches in `ctx.ui.confirm`. Only an affirmative interactive answer
   permits private `record-decision` and submission with the returned consent pointer. No headless,
   dismissed, model-supplied or generic approval substitutes. The server checks the current list when
   recording and probes again under publication exclusion. On `descendants_detected` inspect changed
   matches and obtain a new decision with a fresh revision and ID. Consent is not cessation evidence.
4. Verify the committed outcome, not merely a prompt or proposal. The host retains probe, decision if
   needed, original evidence and marker identities. It retires only this attempt and claim as non-delivery,
   preserving the worktree and delta for inspection, and fences a writer not proven stopped.
   No integration, ordinary success, no-start, refund, stage transition or automatic retry.
   No stage, scope or retry permission is implied.
   Late callbacks remain evidence on that original attempt. If a terminal won the race, reconcile normally.
   If cleanup was interrupted, inspect `interruption_cleanup_pending`; exact replay or replacement admission
   can finish matching retirement. Changed markers stay held.
5. A replacement is a new attempt in the same occurrence and needs ordinary [admission](#attempt-budget-and-no-start):
   remaining budget, approval, schedule, stops and no conflicting fence or debt. Arm and claim it with a new
   dispatch, attempt and workspace; never reuse a reservation. After valid replacement delivery the retired
   attempt is not outstanding; all independent transition and review gates still apply.

### Publication and marker repair

For an open attempt with a retained terminal, inspect `settlement` before acting. `snapshot_retained`
means use the displayed immutable snapshot and original base, even if the writer now differs.
`snapshot_unavailable` means submit the displayed `recovery` payload to `reconcile-snapshot` for
explicit rejection only. The `terminal:<sha256>` selector identifies evidence, not a commit. Never
capture the directory again. `no_delta` recovery projects the retained read-only terminal only.

For pending `plan-publication`, check the original operation's `plan_publication` receipt. After lock
repair submit the same action and payload with a fresh ID and current revision. Only the recorded
proposal, original target baseline, approved manifest, marker, OID and matching index can settle it.
An intervening edit or ref mismatch stays pending; do not prepare a replacement approval.

Check `operation` before acting after acknowledgment loss. Pending Git integration can outlive lock
repair. Inspect the exact target ref, index, files, frozen OID and original request. Reconcile only the
same `reconcile-snapshot` payload with a fresh operation ID and current revision; replay of the original
ID reports its recorded outcome. Never substitute rejection, re-stage the live directory, repeat an
unverified effect or overwrite intervening edits. A moved ref or ambiguous checkout requires investigation;
an effect that cannot be proven either way follows [uncertain effects](#uncertain-effects).

Historical replay checks retained host operation and reservation evidence by digest, not Git membership.
Missing or changed evidence still fails verification. Live validation is unchanged.

Use read-only `core-recover-parent` with an empty request to propose the exact diagnostic after a terminal
left its parent marker. Submit `recover-parent` with the retained diagnostic only for the matching native
chain and no live delegation. `core-recover-writer` needs a terminal parent and exact writer-terminal
receipt superseding the reservation; submit `recover-writer` with that diagnostic. Neither cleanup consumes
the claim. Never remove a writer marker merely because its parent disappeared.

`core-recover-lock` and `recover-lock` require the exact structured state/lock diagnostic and acquirable
OS guard. This includes `delegated-writer` locks. After a terminal CAS, run `core-recover-lock`
without `--core-request`, then use `put_evidence` with the exact current diagnostic as JSON.
The host rederives it under exclusion and accepts no other evidence.
Orphan-arm repair requires an unchanged pre-publication state, no claim, native execution or
indexed result, and recomputed baseline/readiness. Never force-unlink a control by age or PID. Preserve
partial bytes and current baseline evidence separately; a partial record is not rollback authority.
Process scans and UI choices never qualify as infrastructure-failure evidence.

### Historical disposition

Use `core-history` to verify retained workflow, role, phase, scope, attempt, child, ordinary result,
acceptance, predecessor and completion evidence. Reject semantic inconsistency even with matching hashes.
Do not reconstruct old facts from current Git, aliases or a new schema. Preserve uncertain or unrecoverable
state, evidence and workspaces under quarantine; isolate any separately approved successor. Never relabel
the original as repaired, cancelled or complete. No legacy runtime migration is part of this cutover.

## Retained operations

| Operation | Use |
|---|---|
| `no-start` | Exact durable pre-start veto; consumes no attempt. |
| `interrupted` | Retire an open attempt without terminal after the interruption procedure. |
| `reconcile-snapshot` | Exact retained or unavailable snapshot settlement; never recaptures. |
| `recover-parent`, `recover-writer` | Remove a terminal parent or superseded writer marker with its diagnostic. |
| `recover-lock`, `recover-orphan-arm` | Repair an attributable lock or unclaimed orphan arm with its diagnostic. |
| `request-stop` | Record the user's stop intent for the exact live boundary as a stop fence; proves no cessation and authorizes no release or successor. |
| `record-partial` | Persist the exact partial-mutation diagnostic once; it is never replaced and is not rollback authority. |
| `recover-lease` | Read-only check that the latest committed resolution matches the boundary; publishes nothing. |
| `cancel` | User-consented host cancellation from any nonterminal state. |
| `release-fence` | Settle one fence cause by its release condition. |
| `settle-uncertain-effect` | User-confirmed baseline for an effect that can be proven neither way. |

`redeliver` and `index-result` are not retained: delivery comes only from ordinary finalization of a new
attempt, and no recovery action indexes a result.
