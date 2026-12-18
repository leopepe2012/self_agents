# Runtime — S operations

**Loading condition:** Before any attempt with an S pin, explicit S request or local `.s-rollout.local` control (including implicit default).

Orchestrator only. Apply with [RUNTIME](./RUNTIME_CONTRACT.md).

### S flexible-guard profile (creation disabled)

`knowledge-core/flex-v2` (S) is a separate raw identity. Creation is disabled as shipped.
`S_PROFILE_WRITER_ENABLED` stays false. Without a local control the writer is off and mode is `opt_in`.
Only pristine v6 feature, bug and quick delivery can select S, with active v6, writer on and Harness off.
Unmarked means absent `execution.project_knowledge` or exactly `fragment(None)`; explicit S means
exactly `fragment(None, profile=S_CONTRACT_PROFILE)`. Never mix writers or relax a raw identity check.

| Local mode | Writer | Fresh unmarked | Fresh explicit S |
|---|---|---|---|
| `opt_in` | off | ordinary | refuse |
| `opt_in` | on | ordinary | S |
| `default` | on | S | S |
| `closed` | on | ordinary | refuse |

With Harness off, incompatible `default` refuses both requests, never ordinary fallback. Harness
enrollment also conflicts with an enabled S writer. Live S checks writer permission and active v6,
not fresh eligibility. Existing ordinary and Harness pins do not adopt local selection.
Initialized S instances replay their pinned bytes; no migration, relabelling or downgrade exists.
Keep plan-check v2 and default history. S grants neither Harness occupancy nor native-pilot enrollment.
Retired profiles are unsupported explicit identities, not aliases.

#### Local trial and drain

The operator control is `.agents/orchestration/runtime/.s-rollout.local` in the selected Git worktree,
not workflow evidence, a CLI or environment override, or shared Git configuration. Require an ignored,
untracked, single-link regular file, no links or reparse points in the path, at most 1024 bytes of
strict JSON with exactly boolean `writer_enabled` and case-sensitive `mode` as above. Reject unreadable,
unsafe, duplicate, unknown or invalid settings. Only absence selects the shipped hold.

Preview grants no authority. Under the state lock, checked bootstrap admits storage for the selected
profile, rechecks control presence and byte digest before enrollment effects and again before state CAS.
Observed drift refuses; do not change settings concurrently. Retain partial policy, retry and advisor
files. Retry bytes without a committed S pin prevent ordinary enrollment on that ID even after closing.
Never delete, transfer or repin them. A different clean ID can bootstrap independently.

1. Ship compatible Python readers and the native publication fence together, held. Obtain separate
   authorization for isolated installed acceptance and a settled OMP restart. Require installed
   **interactive and headless** evidence (real bind, stop, one authorized dispatch, renewed stop,
   detach, competing-writer denial, closure and pinned continuation) and passing required CI jobs
   and shards at the **exact candidate SHA**. Then obtain explicit authorization for this worktree.
   Plan approval, fixtures, restart or green CI alone never activate a trial.
2. Inventory and quiesce **every nonterminal workflow and launcher sharing the checkout**, all writers
   and incompatible sessions. Account for pins, partial evidence, edits, controls and pending takeover
   cleanup per workflow. Reconcile edits and finish cleanup through authorized workflow-specific routes.
   Require no outstanding operation, unresolved lock, claim, publication or competing writer authority.
   Confirmed takeover, detach and restart neither settle work nor change rollout. Old readers may
   ignore `closed`; never mix versions. Hold on uncertain settlement, unreadable settings or pin mismatch.
3. Verify root, approved candidate bytes, ignored untracked destination and prior bytes or absence.
   Only the operator may install `{"writer_enabled":true,"mode":"default"}` by atomic replacement
   from a new same-directory regular temporary file. Record root, candidate, approval and before/after
   digests, verify readback and unchanged candidate bytes, and restart compatible OMP sessions at the
   authorized settled frontier. In a separate eligible main session without competing core or advisor
   selection, bind one new unmarked ID here and inspect its S profile and retry pin. Never repurpose
   the delivery session; one actual main session selects one workflow.
4. For separately authorized rollback repeat the entire inventory, quiescence and settled replacement
   procedure changing only `mode` to `closed`. Verify live pinned continuation, fresh explicit refusal
   and ordinary clean bootstrap. Keep writer, compatible readers, evidence and locks through drain or
   quarantine. Never remove the file, use `opt_in`, disable the writer or retry an uncertain ID during
   drain. BLOCKED never changes rollout. Removal or downgrade needs separate authorization after drain.

### Waiting tester retirement

For a running S tester phase, an unchecked waiting open is not proof of a child dispatch.
To stop that open explicitly, the orchestrator uses:

```text
python .agents/scripts/tester_stage.py abandon --root . --workflow-id <id> --cycle-token <token> --expected-state-sha256 <raw-sha>
```

The command proves the exact entry, token, open plan/input pins, intent and approval frontier
idle under the state publication guard. Outstanding work, live markers, retained locks,
orphan claims/native evidence, unterminated delegated reservations and unlinked/prepared/
conflicting journals refuse; verified closed historical journals do not. Native lifecycle,
parent and delegated-writer publication share that guard through exclusive write and fsync.
Abandonment and removal of the two optional open blocks commit in one state replacement;
the protected chained `tester_abandonments` rows retain the original identity and input
snapshots. No report, boundary, resolution, transition, attempt or counter is manufactured.

Only an interactive main may [confirm takeover](./RUNTIME_APPENDIX_RECOVERY.md#confirmed-main-session-takeover)
after the old owner and all children stop. Recheck authority, finish cleanup and bind explicitly.
An armed S boundary retains partial edits and closes interrupted (`takeover_cessation`, `not_delivered`),
not accepted, terminal or credited for retry. For S idle proof only, verified cessation can stand in
for the missing native terminal on that boundary and its matching retained delegation. It creates
no writer terminal. Other unresolved evidence and retained locks still veto idle.

A second S open cannot silently supersede an unused token: abandon first, then open a new
cycle. Old envelopes and late results cannot arm, claim or deliver the new token. An envelope
publication failure after state commit requires rereading state and exact lock reconciliation,
then abandonment of that waiting token before reopening. Exact latest idle abandonment replay
acknowledges without mutation; stale/conflicting tokens refuse. Telemetry remains best effort.

The S unreserved POST exception is independent of ordinal. It requires a genuine failed ordinary
tester return with claim/return/acceptance/receipt, after the accepted designated IMPLEMENTATION
writer and under unchanged intent, approval, role scopes, checked plan/controls and original
verification identity. A blocked tester report resolving as failed qualifies. Success,
rejection, recovery-only history, changed authority, reused IDs/tokens or exhaustion do not.
Abandonment has no boundary and grants no retry credit. Replacement remains attempt 1
unless the real predecessor qualifies for retry within capacity. PRE reservations, pending deadlines,
testing/review cycles, correction limits and no-schedule behavior remain unchanged.
Historical replay derives the original slot and effective schedule at each retained prefix.

Abandonment can leave an idle frontier even when redispatch is illegal. Only actual fresh
explicit user confirmation permits the existing `cancelled → CANCELLED` publication; create
confirmation from the post-abandonment SHA/history/intent/tail. A genuine independent tooling
failure may use the existing operational BLOCKED route, never a retry refusal or fabricated
tester result. Release and quarantine remain independent. Never strip the profile or delete evidence.

### Protected returns and interruption

S uses protected indexing, immutable tester delivery revisions and resolution v2.
Record the ordinary return disposition as `accepted`, `rejected` or `not_delivered`.
Use [protected indexing](./RESULT_CONTRACT.md#protected-indexing-s) and
[rejection](./RESULT_CONTRACT.md#explicit-rejected-return-resolution-s).
Rejection requires the stage-specific BLOCKED event, exact latest resolution and logical slot,
and explicit blocker. Never fabricate an ordinary payload. CODE_REVIEW and REMEDIATION
have no matching direct BLOCKED resume. Keep schedule and review limits.
Account for sealed successors and retry after rejection through the verified S fold.

For a sealed tester boundary without an indexed ordinary return, `core-interrupted` and
`activation-publish --publish-operation interrupted` require:

- Positive native terminal evidence and explicit `return_unavailable_reason`.
- Idle delegation and exact original baseline restoration. Retain recorded partial-mutation evidence.
- The same delivery revision and claim in the diagnostic and resolution.

`not_delivered` refers only to the ordinary return, not the report seal. Resolve valid ordinary
returns normally. Use exact rejection for invalid returns. Never bypass an indexed result with interruption.
A seal cannot prove native cessation. The separate [confirmed bind](./RUNTIME_APPENDIX_RECOVERY.md#confirmed-main-session-takeover)
retains the revision, reason and observed delta without restoration, result acceptance or retry credit.
Otherwise, without native terminal, owner retirement requires either:

- Pre-provisioned signed authority with independent cessation and restart-prevention assertion.
- A committed, explicitly enrolled local operator declaration.

Both require exact retained pre-retirement state, no indexed result and restored baseline.
The state SHA binds the revision without changing the signed retirement format. Outside committed
recovery routes, keep the no-start veto and refuse unknown lifecycle. `recover-lease` checks the
exact latest committed boundary in history; it neither reads nor removes a checkout lease.
Owner cleanup remains replayable at the exact unchanged frontier.
Foreign identity, missing retained bytes, unresolved mutation, integrity or advisor obligations
gain no automatic recovery.

### Capacity and corrections

Capacity has one source: `retry_policy` in `.agents/orchestration/orchestration.config.json`,
pinned as `knowledge-core-retry-policy/v2` (`core-retry-policy.json`) and rederived from the pin
only. S requires complete defaults. Roots, checkpoint, no-progress window, minimum open roots and
the single workflow recovery total are workflow-wide; roles tighten slot bounds only.
`tester_telemetry` derives attempts and summaries from verified v2 reservations and lineage,
including pending spend. Metrics never grant capacity. Replay verifies pinned bytes and approved
extensions, not current configuration. T counts task retries, C corrections, I infrastructure
replacements and N no-start replacements. Only signed infrastructure absence qualifies for I.

S receipts share one frontier frame (workflow, request ID, policy digest, prior correction head,
settled-prefix digest, stage entry, intent, slot, role, dispatch, open roots, stop reasons); a
mismatch is `correction_frontier_stale`, live or uncertain work is `correction_held`. Routes, all
through `knowledge_runtime.py --phase activation-publish` with `--expected-state-sha256` and
`transition_authorized=false`:

| Route | Request | Effect |
|---|---|---|
| `record-correction-decision` | `{decision:P}` classification, continuation, defer or redirect | One appended event and new `correction_head`; defer yields validated debt |
| `extend-retry-budget` | `{extension:P}` v2 vector approved verbatim | Opens one window; E/D headroom is part of the same vector |
| `replace-decision` | `{replacement:P}` | Independently replayed replacement of a published decision; settles `applied` or `validated_failed` |
| `core-correction-prepare` | `{dispatch,context_observation,correction}` + role inputs | `knowledge-core-correction-boundary/v1` for default, indexed, sealed or reviewer mode |
| `correction-arm` / `correction-claim` / `core-correction-resolve` / `correction-commit` | boundary, claim, `{context_observation[,successor]}`, resolution | One physical correction; commit once |

Read-only `core-recovery-status`, and every stop refusal, shows `correction_assessment` (roots, spend,
remaining counts, options). The Harness correction rules (two corrections, mutation boundaries
only, no indexed/sealed result) do not apply to S.

One ordered fold (`knowledge_correction_lineage.project`) derives every S stop. Reserve/settle
chronology comes from the verified closed boundary records plus the one armed boundary; each
`correction_lineage` child folds right after its parent's reservation, at the correction head it
was armed against, and is charged exactly once (one workflow total, one round per targeted root,
one slot correction, one dispatch and execution; a verified no-start releases only the execution
reservation and keeps the original dispatch and corrective-purpose spend). Ordinary
admission, correction admission, `correction_assessment`, publication, stops and retained replay all
read that projection; there is no second child tally. Closed-record, resolution and selection
readers verify the S lineage (`verify_lineage(..., k=...)`, `verified_selection`) and a corrupted
child linkage is refused. A new `independent` root must differ from every live root by diagnosis
and by the content digest of its delta, rule-region and before/after evidence; otherwise it joins
the prior root.

A `replace-decision` is one logical correction against the original decision's slot (one workflow
total, one root round, one slot correction, one progress observation; no dispatch or execution).
Malformed, unauthorized, stale or over-capacity requests are refused uncharged. Once admitted, the
dependent replay settles it as `applied` (the replacement becomes the effective decision) or
`validated_failed` (the charge is retained with the failure reason as a settlement receipt, the
original stays effective and the request is refused); both are replayed independently and an exact
replay returns the same disposition.

Debt is never success: raw role result and receipt stay in state; the effective gate is derived
afterwards and recorded beside the raw event. `baseline_ready` still needs the real PRE report
and manifest; `tests_passed` as an effective edge needs a current real POST run;
`review_accepted` needs a completed independent review and no blocking finding. Review preparation,
completion and retained completion replay accept a raw failed gate only when its exact verified defer
decisions cover it (`knowledge_core.s_deferred_gate`).

**S sequential units** (S only). A fresh checked S plan may declare IMPLEMENTATION/implementer units, unstaged (no-capture
knowledge) or with logical staging v2; revisions, migrations and post-allocation reapproval stay closed.
The verified profile, never a caller flag, selects the rules at plan check, binding, retention and
historical replay (`projection(..., chain=)`). Order grants no authority: dispatch scope still equals the
approved unit paths, one writer runs per checkout, and the parent and delegated-writer locks, boundary,
claim and review exclusions are unchanged. Each unit slot is its own derived slot (attempt 1, `initial`,
no correction, root or workflow spend at first assignment); root spend, checkpoint, no-progress window and
the workflow total survive unit changes, and retained replay rederives every unit slot from its own
boundary. A shared path is one dependency-ordered chain of mandatory owners; each hop needs an explicit
`handover_paths` entry and a direct dependency, and branching, missing edges, case aliases, reuse-only
overlap and knowledge or registry transfers are refused. Every S unit boundary pins `unit_before`: for each
approved writable unit path exactly `{"kind":"file","sha256":…,"mode":…}` (the regular file) or
`{"kind":"absent"}` (verified absence), captured live at prepare and never inferred from a sparse baseline,
whose omission proves neither. Arm recomputes the candidate and compares the whole boundary; claim recomputes
the live identities against the armed map; settlement and Git-free replay verify the retained map, its
explicit baseline entries and the prior editor, never today's already edited file. Each settled S unit
receipt carries `unit_edits` (`knowledge-unit-edits/v2`; earlier S edit histories are not upgraded):
verified edits, each once, with the pinned tagged `before`, bound to the previous history digest
(failed reconciled attempts, private paths and repairs included, a no-op transfer adds none). An edit's
`repair` is the originating POST re-entry sequence derived from verified history at the boundary's entry,
with or without logical staging (a staged proof must agree), otherwise null. The aggregate
derives `unit_editors`: per path `original_unit`, `latest_edit_unit` and the ordered edits, so A edits P,
B edits and repairs P after POST gives A → B → B (repair), original A, latest B, also after reopen; a
truncated, reordered or altered history is refused. The same view drives authority: `unit_editors.coverage`
is the attributed union of verified edits; prepare, claim, settlement and replay refuse a unit earlier in a
path's chain than its latest verified editor (`unit_edit_stale_owner`) and a unit path whose scoped identity
(live at prepare and claim, the pin at settlement and replay) differs from that editor's latest verified edit,
including a restoration to clean HEAD (`unit_edit_stale_bytes`), before anything is overwritten; exit
refuses live bytes that differ from the latest verified edit (`unit_edit_stale_bytes`); and recovery status
shows `unit_editor_attribution` for unreconciled paths. Exit still needs every mandatory unit, an accepted
writer and debt-free writer and latest receipts; the writer itself waits only for its declared
dependencies and the single designated writer covers every knowledge document and registry path.

**S operating table** (S only; other profiles keep their existing path):

| Stage / evidence | Allowed action | Charge | Replay / recovery |
|---|---|---|---|
| Fresh bootstrap, isolated enabled pristine fragment | Publish immutable pin | None | Same bytes; no config reread |
| Initial assignment or genuine non-correction task retry | Ordinary dispatch | D/E; retry uses T | Recompute slot and eligibility |
| TESTING after earlier accepted writer and qualified failed tester return (same plan, scope, verification, approval, intent) | Schedule exception independent of ordinal (`s_post_retry_eligible`) | T or C | Later writer, abandonment, rejected or recovery-only predecessor never qualify |
| Failed tests, authorized owner repair or rerun | Repair dispatch in owner scope | C + D/E | New execution evidence required |
| Signed infrastructure absence or exact claimed veto/no-start, unchanged workspace | Settle nonexecution once; replacement uses I or N | Releases E only; original D and purpose/root/slot/total spend kept; replacement adds dispatch/execution and one workflow total, no new C/root round | Match proof once |
| Real rejected return or unverified absence | Reconcile actual return | D/E, applicable C | Uncertain pending stays reserved |
| Checkpoint, no progress or insufficient capacity | Ask once: grant/continue, eligible defer, redirect or confirmed cancel | None until authorized | Stale decision refused; spent preserved |
| Eligible item with current independent proof | Record defer; evaluate remaining set | None | Raw results and mandatory gates unchanged |
| Published orchestrator decision found wrong | Validated replacement (`applied` or `validated_failed`) | C once in either case, no role run | Full suffix replayed; exact replay returns the same disposition |
| PRE, POST, implementation or remediation, completed parent, in-scope delta, unsealed format defect | Original-role correction (retained preseal evidence) | C + D/E | Same parent claim and token; settle child once |
| Indexed or sealed delivery, provable drift of intact index/seal, equivalent successor | Immutable successor through correction | C once; no second charge on publication | Successor chain matches; divergent bytes refused |
| CODE_REVIEW, completed read-only parent, pinned findings, malformed return | Reviewer return-only correction | C + D/E; no cycle increment | One review commit; duplicate inert |
| Unit plan: fresh checked S, with or without logical staging | Admit units; any unit order the dependencies allow | None | Recompute from retained bytes and original profile; revision or migration refused |
| First dispatch of an untargeted later unit after accepted A | Own slot, attempt 1, `initial` | D/E only; no C, root or workflow total | Slot rederived from the unit boundary |
| Correction of B (targeted root, or a correction child) | Own slot C; the child inherits B's slot | C once in B's slot; shared budgets unchanged | Never debit the publication again; root spend, checkpoint, window and total persist across units |
| Earlier unit after the writer, failed or accepted | Allowed with dependencies, exact scope and locks; before acceptance only recognized monotone debt | As any unit | Later unit still needs an accepted debt-free writer |
| Unit leaves or reopens knowledge debt after the accepted writer (pending, rollback or failed reconciliation of an approved earlier unit, including its POST repair; a failed live read of a verified S preflight/result (candidate delta, registry, accuracy or target document, snapshot, including settlement's first candidate read) is an observation: checker errors keep their code, a raw decode or I/O failure becomes `input_unreadable` with the original detail, and the findings and pending rows collected before it are kept, else it is `unavailable`, never `clean`; request, authority, control, Git and immutable-evidence admission errors stay plain refusals; verified S only, never an unprofiled dispatch) | Stop and ask (`post_writer_knowledge_debt`, never BLOCKED): prepare/arm refusal (nothing allocated or saved), claim and settlement refusal, each carrying the JSON assessment in its detail (unit, original findings and pending rows, writer/boundary/preflight evidence, observation phase and status `clean`/`pending`/`failed`/`unavailable`, `safe_options` grant, redirect, replan, cancel); an outstanding boundary shows the same facts under `recovery_status.post_writer_knowledge_debt` and `stop_recovery_assessment`, observed with settlement's pending authority from the verified schedule and boundary (a POST repair or unstaged unit may leave none), while an authority or evidence-admission error stays a plain `current_result_observation_issue` and the assessment reports the actual preflight status; a standalone query with no boundary cannot rebuild it | None new | Boundary, edits, claim and reservations kept until owner recovery; no second writer, waiver, automatic grant or unlock of the accepted slot; replay uses retained facts only |
| TESTING retry after the accepted writer (same entry), genuine failed tester | Qualified POST retry; writer dispatch derived from the verified prefix | T or C | Same predecessor and authority checks at prepare, claim and replay; rejected, abandoned or recovery-only predecessor refused |
| Real `production_failure` re-entry | New IMPLEMENTATION entry; a still-current shared predecessor completion carries only when every shared successor opted in (`allow_dependency_revalidation`), staged or not, and the re-entry is proven (aggregate, failed tester and transition pointers; an unstaged plan adds no writer or debt proof); without opt-in a shared owner reruns fresh and nothing carries, but once a successor has edited the shared path that owner can neither rerun nor reclaim it (no backward transfer), so recovery needs an authorized alternative | C + D/E in the new entry slot | Debt-free aggregate and writer pinned when staged; repair that supersedes an allocated dependent or later frontier refused; edit `repair` follows the verified entry, not the carry |
| Crash before arm / armed without settlement / prepared journal / after CAS | Reprepare / recover exact reservation and lifecycle / journal only / return committed result | None new | Never redispatch on uncertainty |
| Concurrent edit, duplicate or changed claim, pin, seal or approval | Stop; reload and reconcile | Keep reservation | Same ID and digest replays; conflict refuses |
| Concurrent unit edit, duplicate request or changed request | Stop; an unrelated edit or uncertain recovery never overwritten | Keep reservation | Committed duplicate inert; changed request or history refuses |
| Unknown lifecycle, unprovable provenance or irreplayable replacement | No correction, defer or advancement; safe recovery, cancel when settled, detach/isolate | No refund | Preserve bytes and owner |

C = one workflow dispatch, one slot correction and one round per targeted root; D/E = dispatch
and execution capacity. Admission blocked by a root, slot or workflow limit returns
`correction_grant_required`; a checkpoint or no-progress latch returns
`correction_decision_required`. Wrong owner is `correction_ineligible`, unprovable originals or
findings `correction_uncertain`, unsafe delta `correction_baseline_mismatch`, unresolved
lifecycle `correction_held`. A correction never mints a successor by rerunning work, changes a
result, status, command, finding, scope or approval, or creates a review cycle. Rollback stops new S
creation and keeps compatible readers, snapshots, locks, owner recovery and debt through drain
or quarantine.
