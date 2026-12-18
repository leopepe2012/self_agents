# Runtime — Advanced recovery

**Loading condition:** Before optional enrollment (even before bind), status/history investigation, interruption, no-start, partial work, unresolved claim, ambiguous publication, parent/lock repair, transfer, abnormal hold, quarantine or exceptional release.

Orchestrator only. Apply with [RUNTIME](./RUNTIME_CONTRACT.md). No automatic retry, release or transfer.
Never infer cessation.

## Interrupted work and retained evidence

`--phase core-recovery-status` classifies an outstanding claim as unclaimed, unknown, admitted, started or
terminal; missing events never imply no-start. `--phase core-interrupted` proposes a diagnostic (empty request
object), then a resolution when supplied its exact immutable diagnostic pointer. `--phase activation-publish --publish-operation interrupted`
accepts the exact diagnostic and resolution pointers under shared CAS, only for observed started/failed-or-aborted
child with no indexed result, no live delegation, unchanged workspace or review readiness, and no independently
enrolled unresolved reviewer checkpoint.

A crash after native terminal publication but before deleting the matching parent marker can be recovered
with `core-recover-parent` (empty request proposes diagnostic), then `activation-publish --publish-operation recover-parent`
with the exact persisted diagnostic pointer. The operation checks the active claim and the marker
against the immutable native admission/start/terminal chain, refuses a retained delegated writer, and removes
only the matching parent marker under the state lock. It does not consume the claim.
Observed lifecycle rejection diagnostics remain unlinked retained evidence, never authority. Other retained-marker/lock
recovery still requires explicit evidence and review.

Historical F03 validation compares immutable dispatch role/ownership and approved scope, ordinary return
identity, verified acceptance event, unique persisted result index, preflight/result/readiness identities
and predecessor digest, actual mutation scope, pending deadline and current completion snapshot/report
lineage. Reject semantic inconsistency even with matching hashes. Do not replay Git, current sources or
today's schema registry. This neither authenticates user approval nor creates an ordinary decision.

`core-no-start` accepts a claimed boundary only when the cooperating main task guard
itself recorded a durable exact synchronous pre-start veto before returning a blocked admission (no admission/start/terminal
receipt); absence or a later external veto is not evidence. Use empty request to propose the native diagnostic,
persist it, propose resolution, then CAS publish `no-start`. `core-recover-writer` proposes exact recovery
diagnostic only when the parent is terminal and an independent matching writer-terminal receipt supersedes
the retained reservation; publish `recover-writer` under the state lock with the persisted diagnostic. This
clears only the reservation, never the claim. Recovery status includes unreconciled paths for mutation
boundaries. Publication rejection diagnostics are observations only. Unknown execution, partial mutations,
orphan locks and foreign live sessions remain fail-closed; no force release or automated rollback.

For ordinary interruption, `core-record-partial` proposes an immutable terminal mutation capture;
`activation-publish record-partial` pins it to the exact claim. Preserve content separately and restore
the original baseline before `core-interrupted`. This restoration rule does not apply to confirmed takeover.
`core-recover-lock` and `activation-publish recover-lock` require an acquirable OS guard and exact structured
state/lock diagnostic. Orphan-arm reconciliation requires an unchanged pre-CAS state, unclaimed boundary,
no native or indexed execution and recomputed baseline/readiness. `core-recover-binding` / `recover-binding`
verify terminal history, idle markers, publication controls and exact binding/owner/state digest under guard.
Only that binding is removed. Never prune persistent guards or consult legacy checkout files.

### Confirmed main session takeover

Call `knowledge_core_bind` with only `workflow_id` from the replacement interactive main. Fresh and
same-owner binds do not prompt. For an eligible foreign live v6 owner, confirm once that the old session
and **all its children have stopped**. Partial edits will be kept. Decline, dismissal, cancellation,
missing UI, subagents and checkpoint/enforce refuse without takeover writes. The advisor ledger has no
corresponding transfer. Neither exec approval nor a model-supplied flag is confirmation. This is local
testimony, not independent attestation, process termination, restart prevention or a sandbox.

Recheck actual session-file realpath digest, selection, policy, original binding, state, effective owner,
epoch and observed evidence after the prompt. Stop fences, correction or planner work, indexed returns,
prepared finalization, changed HEAD, changed review readiness and contradictory provenance still block.
The same yes may recover only this workflow's exact `-core-update.lock` and `-bootstrap.lock` under its
existing OS publication guard. Validate both before removal: ignored regular untracked paths, structured
operation, state name and digest, guard token and unchanged bytes. The bootstrap name requires
`bootstrap-publish`. Retain diagnostics. Never infer safety from age/PID or force held, foreign, malformed
or replaced controls. Reacquire the normal state lock; removal alone does not change ownership.

Keep original binding bytes, including any key pin. If no authority exists, pin the original binding and
owner as `knowledge-core-recovery-authority/bind-v1` in the same CAS. Preserve enrolled authority and
verify each signed, console or `knowledge-core-bind-takeover/v1` record by its own contract. Only the
original owner's exact pre-pin prefix can omit epoch zero. Append one transfer; never reuse a retired
identity. Idle transfer adds no boundary history. Close an ordinary arm as `interrupted` with matching
`takeover_cessation`, actual claim (null only for proven unclaimed work), lifecycle and sealed tester
revision if present. S records `not_delivered`. Do not fabricate a terminal, result, acceptance or refund.

Retain the observed baseline-relative additions, changes and removals as `partial_mutation` on diagnostic
and resolution when nonempty. Earlier matching partial evidence survives in the pre-CAS snapshot. No
restore hold or rollback. The orchestrator reconciles drift and chooses the next authorized action.
`core-prepare` snapshots current bytes, not a replacement aggregate intent baseline. Include retained edits
in impact and compile freshness, not the next child's authored delta. PRE stays spec-first; verify the
post-takeover tree in final TESTING. No stage, scope or retry permission is implied.

Before CAS the old owner remains authoritative. After CAS only the new owner can proceed. Remove exact
observed singular writer then parent markers; keep immutable child receipts. On lost acknowledgment or
pending cleanup re-read the committed lineage and repeat bind as the new owner at the unchanged frontier.
Never transfer or charge again. Replaced controls block attachment. Quiesce older sessions and reload
matching Python and JS readers together; retain compatible readers and all evidence on rollback.

### F03 signed and local cooperative owner recovery

Keyless startup is the supported default, requiring no provisioning or enrollment. Signed recovery is optional:
before original bind, the operator may supply `KNOWLEDGE_CORE_RECOVERY_PUBLIC_KEY` (base64 Ed25519 DER SPKI);
the binding pins its SHA-256. Before any transition, intent, boundary history or output, publish `enroll-recovery-authority`
with `{"public_key":"<same public key>"}`. No private key or signing service belongs in the workspace. A
key pin excludes console enrollment; interactive cessation does not use the key or count as a signature.

Fresh keyless bindings can instead explicitly enroll with `{"mode":"local_operator_cooperative","trust_choice":<immutable evidence pointer>}`
under normal CAS with the parent idle and original binding present. The per-workflow recorded
choice must have `answer.recovery_mode: local_operator_cooperative` and nonblank `accepted_assurance_limit`;
its pointer is audit provenance, not authentication. No mixed, repeated, late or retroactive enrollment.
Confirmed bind is a separate route, not retroactive signed or console enrollment.

For signed mode, independently stop and prevent restart of the original main, children and detached writers
and retain independent source evidence. Compute the new actual main identity as SHA-256 of its session-file
UTF-8 realpath. `core-observe-owner-recovery` with `{"new_owner":"<sha256>"}` returns the exact state/owner/claim/lease/native/marker/history/workspace
observation. Preserve partial mutation before restoring the exact baseline. The independent authority appends
`reason`, nonempty immutable `cessation_evidence`, `all_execution_stopped: true`, `restart_prevented: true`
and signs the exact JSON bytes outside the harness with Ed25519. Persist `{"statement":"<base64 bytes>","signature":"<base64 signature>"}`;
publish `recover-owner` with its `retirement` pointer. Never ask an agent to sign or invent cessation evidence.
Signature verification authenticates that declaration, not the process tree or user identity.

For console mode, compute the replacement main session digest as above.
In the operator's own terminal run `python .agents/scripts/knowledge_operator_recovery.py status --root . --workflow <id> [--new-owner <digest>]`,
then `recover --root . --workflow <id> --new-owner <digest> [--evidence <path> ...]`. Console input comes
only from `/dev/tty` or Windows `CONIN$`/`CONOUT$`, never stdin, argv, environment, JSON or tool grants.
Type `<workflow> <observation-sha-prefix-12>`, `STOPPED`, `NO-RESTART`, a nonblank reason and `declared_by`;
commit confirmation is `<workflow> <declaration-sha-prefix-12>`. The audit retains OS user, host, PID, UTC
times and transcript. A delta captures the declaration and exits 3 without changing state: preserve content,
restore the exact baseline, then `commit --root . --workflow <id> --declaration <ref>`. Wrong confirmations/refusals
before writes leave no records; no console exits 2, other refusals 1, committed recovery 0. An agent-facing
API, `confirm`/`approval` fields or exec approval never commits a local transfer; cooperating executor guards
refuse recover/commit invocations, not reads or compilation.

Local records use `assurance: local_operator_cooperative` and `independently_attested: false`. It does not
protect against a same-OS agent or process that deliberately forges declarations, drives the console, or
bypasses guards. The user accepted this limit. It is not external attestation, host fencing or native proof
of cessation. [S infrastructure evidence](./RUNTIME_APPENDIX_S.md#capacity-and-corrections) stays signed-only via `authority()`
and signature verification; local authority and `operator_cessation` are ineligible.

Both modes verify the original binding, exact observation, absence of indexed ordinary return and restored
baseline. One state CAS appends `owner_transfers`; claimed work records only `interrupted`, consuming one
slot attempt (S `not_delivered`), never success/no-start/native terminal or transition authority. Idle transfer
changes no workflow history. Signed lineage uses the signed envelope and `external_cessation`; local lineage
uses `knowledge-core-operator-commit/v1` pinning `knowledge-core-operator-retirement/v1` and `operator_cessation`.
Local authority has distinct contract `knowledge-core-recovery-authority/local-operator-v1`; signed and
console proofs are not interchangeable. Retired owners and children lose their former authority.
New boundaries carry `owner_epoch = len(owner_transfers)`.

Records are no-clobber and precede CAS; only the state-published pointer grants authority. A pre-CAS refusal/conflict
leaves unreferenced orphans, unchanged effective owner and surviving-process output listing orphan paths.
Never automatically remove orphans. After CAS the transfer is committed, never reported unchanged or rolled
back. Cleanup removes only exact retained markers; re-read state and replay `recover-owner-cleanup`
with the latest committed pointer and current SHA after a crash or cleanup failure. Ambiguous publication
is reported unknown: reconcile durable `owner_transfers` and state SHA before retry or cleanup. No cross-file
atomicity is promised. Retain original `core-owner-binding-<sha>.bin`, `core-owner-state-<sha>.bin` and operator
records as immutable evidence; historical validation checks exact authority, observation, history and boundary
prefixes without rewriting bytes.

#### Legacy and historical disposition

Classify read-only using `core-recovery-status`, `core-history` and operator `status`. Use `core-no-start`
for a known veto and ordinary reconciliation for indexed returns. A retained planner window has no recovery
operation. Never bypass foreign markers, unverifiable locks or the independent advisor protocol.
For unrecoverable indexed-return deadlocks (archive A) and invalid immutable historical decisions (archive
B), use **quarantine-and-successor**: preserve binding, state, evidence and workspace bytes; separately
approve a successor, isolating it when necessary, and record a `legacy-disposition` note. Never
rehash history, synthesize a transition or label the original repaired/completed. Archive A's moved-aside
binding was a historical non-canonical operator action, not a supported recovery.
