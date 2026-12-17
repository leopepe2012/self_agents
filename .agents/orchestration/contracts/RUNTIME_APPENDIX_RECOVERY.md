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
with the exact persisted diagnostic pointer. The operation checks current active claim/lease and the marker
against the immutable native admission/start/terminal chain, refuses a retained delegated writer, and removes
only the matching parent marker under the state lock. It does not release the lease or consume the claim.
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
clears only the reservation, never the lease or claim. Recovery status includes unreconciled paths for mutation
boundaries. Publication rejection diagnostics are observations only. Unknown execution, partial mutations,
orphan locks and foreign live sessions remain fail-closed; no force release or automated rollback.

Staged F03 explicit recovery: `core-record-partial` proposes immutable terminal failed/aborted mutation capture (original baseline, current path/mode/hash snapshot, delta, claim/native chain); `activation-publish record-partial` pins it under the exact lease without changing workflow state. Operator preserves needed content separately and explicitly restores the original workspace baseline; `core-interrupted` then verifies exact original capture before resolution and retains the partial diagnostic in history. No automatic rollback, no success or retry reset. `core-recover-lock` proposes exact structured publication-record/state/lease observation only when the same OS advisory guard is acquirable; `activation-publish recover-lock` rechecks and deletes only the original lock. `core-recover-orphan-arm` and `recover-orphan-arm` require that diagnostic, unchanged pre-CAS state, exact unclaimed lease/boundary, no indexed/native execution and recomputed baseline/readiness; release that unpublished lease only. `core-recover-binding` / `recover-binding` require verified terminal historical state, free lease, idle markers, and exact binding/owner/state digest, and remove only that binding under shared guard. Normal bound-owner release uses the same publisher. Live stale sessions must resume the original session or obtain a committed signed retirement or local operator recovery; do not silently rebind. Legacy empty/unsafe guards and missing/contradictory execution evidence remain fail-closed. Persistent guard files are not pruning residue. This is cooperating runtime integrity, not installed or cryptographic attestation.

### F03 signed and local cooperative owner recovery

Keyless startup is the supported default, requiring no provisioning or enrollment. Signed recovery is optional:
before original bind, the operator may supply `KNOWLEDGE_CORE_RECOVERY_PUBLIC_KEY` (base64 Ed25519 DER SPKI);
the binding pins its SHA-256. Before any transition, intent, boundary history or output, publish `enroll-recovery-authority`
with `{"public_key":"<same public key>"}`. No private key or signing service belongs in the workspace. A
key pin always means signed-only.

Fresh keyless bindings can instead explicitly enroll with `{"mode":"local_operator_cooperative","trust_choice":<immutable evidence pointer>}`
under normal CAS while the worktree is free, parent idle and original binding present. The per-workflow recorded
choice must have `answer.recovery_mode: local_operator_cooperative` and nonblank `accepted_assurance_limit`;
its pointer is audit provenance, not authentication. No mixed, repeated, late or retroactive enrollment.
Unenrolled instances remain quarantine-only without blocking startup.

For signed mode, independently stop and prevent restart of the original main, children and detached writers
and retain independent source evidence. Compute the new actual main identity as SHA-256 of its session-file
UTF-8 realpath. `core-observe-owner-recovery` with `{"new_owner":"<sha256>"}` returns the exact state/owner/claim/lease/native/marker/history/workspace
observation. Preserve partial mutation before restoring the exact baseline. The independent authority appends
`reason`, nonempty immutable `cessation_evidence`, `all_execution_stopped: true`, `restart_prevented: true`
and signs the exact JSON bytes outside the harness with Ed25519. Persist `{"statement":"<base64 bytes>","signature":"<base64 signature>"}`;
publish `recover-owner` with its `retirement` pointer. Never ask an agent to sign or invent cessation evidence.
Signature verification authenticates that declaration, not the process tree or user identity.

For local mode, start the replacement OMP session and attempt bind; its refusal reports `requesting_session_sha256=<digest>`.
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
Local authority has distinct contract `knowledge-core-recovery-authority/local-operator-v1`; mixed lineages
fail closed. Retired owners lose admission, mutation and bind; their children lose live-parent ownership.
New boundaries carry `owner_epoch = len(owner_transfers)`.

Records are no-clobber and precede CAS; only the state-published pointer grants authority. A pre-CAS refusal/conflict
leaves unreferenced orphans, unchanged effective owner and surviving-process output listing orphan paths.
Never automatically remove orphans. After CAS the transfer is committed, never reported unchanged or rolled
back. Cleanup removes only the exact retained markers/lease; re-read state and replay `recover-owner-cleanup`
with the latest committed pointer and current SHA after a crash or cleanup failure. Ambiguous publication
is reported unknown: reconcile durable `owner_transfers` and state SHA before retry or cleanup. No cross-file
atomicity is promised. Retain original `core-owner-binding-<sha>.bin`, `core-owner-state-<sha>.bin` and operator
records as immutable evidence; historical validation checks exact authority, observation, history and boundary
prefixes without rewriting bytes.

#### Legacy and historical disposition

Classify read-only using `core-recovery-status`, `core-history` and operator `status`. Idle enrolled workflows
may transfer. Claimed enrolled work without an indexed return may transfer after exact baseline restoration
(review readiness unchanged), retaining any observed delta first. Indexed ordinary returns require ordinary
reconciliation by the original session, otherwise quarantine-and-successor. Known native veto uses `core-no-start`;
retained publication locks use `core-recover-lock`; exact native-terminal parent/writer markers use `core-recover-parent`/`core-recover-writer`.
Foreign markers remain blockers. Retained bootstrap lock, planner window, partial_recovery and advisor checkpoint/enforce
are typed blockers. A retained planner window has no recovery operation. Use only established routes for the others.

Unenrolled legacy, indexed-return deadlocks (archive A), invalid immutable historical decisions (archive
B) and retained bootstrap locks use **quarantine-and-successor**: leave binding, state, evidence and worktree
bytes untouched; start a successor in a separate Git worktree and record a `legacy-disposition` note. Never
rehash history, synthesize a transition or label the original repaired/completed. Archive A's moved-aside
binding was a historical non-canonical operator action, not a supported recovery.
