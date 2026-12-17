# Core owner recovery

## Purpose

Recover an explicitly enrolled workflow owner without rebinding silently or rewriting history. Keyless startup remains supported without enrollment. The normative operating procedure is [F03 recovery](../../../.agents/orchestration/contracts/RUNTIME_CONTRACT.md#f03-signed-and-local-cooperative-owner-recovery).

## Business rules and invariants

- Enroll once, immediately after original bind: empty history, intent, boundaries and outputs, idle parent. Use the original per-workflow durable binding; current linked-worktree admission is governed by core admission, not a worktree-wide writer reservation. Signed mode needs the original public-key pin; local mode forbids any pin and requires an immutable per-workflow user trust-choice pointer. Never retrofit existing workflows.
- `authority()` and signature verification stay signed-only for external retirement and the S infrastructure exemption. Shared lineage readers use `lineage_authority()`; mixed authority/record modes fail closed.
- Local records always carry `assurance: local_operator_cooperative`, `independently_attested: false`. The declaration retains the exact observation, original/current workspace snapshot, stop/no-restart assertions, reason, operator identity, timestamps, transcript and optional evidence. The commit pins that declaration.
- Only a state-CAS-published `owner_transfers` pointer grants authority. No-clobber records written before a failed CAS are non-authoritative orphans, retained without automatic cleanup. Publication after CAS is committed even if cleanup fails; ambiguous outcomes require durable-state reconciliation.
- Transfer order forbids reusing retired identities. Retained original binding and pre-retirement state snapshots anchor history, claim, intent, previous transfers and boundary prefix. Boundary `owner_epoch` equals the applicable transfer count.
- Claimed recovery records only interrupted, consuming an attempt (S `not_delivered`), never success/no-start/native terminal or transition authority. Indexed ordinary returns require ordinary reconciliation. Mutation baselines must be restored exactly after preserving any observed delta; reviewer readiness must be unchanged.
- Cleanup removes only exact recorded markers (and a retained lease if present) after CAS. `recover-owner-cleanup` requires the latest committed retirement and the unchanged history/boundary frontier, with no outstanding boundary, expected review or claim. A historical committed transfer does not authorize cleanup of current controls. Retired main sessions and children lose cooperating ownership rights.

- The normal `core-recovery-status` owner view verifies original binding, authority and transfer chain; it distinguishes unenrolled, signed and local modes and reports effective owner/epoch, retired owners and latest retirement for enrolled workflows. Availability is not cessation proof or permission to transfer; the diagnostic is not retry-safe. A retained planner window blocks work. No planner registration or recovery route remains.
- If publication outcome is ambiguous, `reconcile_retirement` verifies the exact state-published pointer against the retained chain and closed records. An absent pointer is not published; a committed pointer is not replayable. Cleanup eligibility is separate from publication status. The operator command may report committed with unknown cleanup state; if the workflow advanced, do not clean its current controls or roll back.
- Historical owner audit verifies the actual authority and transfer bytes once per audit, checks each retained ordinary history prefix and boundary ordinal/epoch/owner, and never reuses this proof for live mutation. Native admission verifies the effective owner against the retained binding; a foreign/retired owner cannot reuse stale session selection. Worktree identity, current boundary owner/epoch, and unresolved correction/claim state are checked before transfer. Mutation recovery uses trusted controls at the original baseline frontier; review recovery requires equivalent retained reconciliation. See [core admission](./core-admission.md) for the shared guards.

- `workflow_session_detach` changes session selection only. Original durable binding, effective owner/epoch, owner-transfer chain, claims, leases, partial recovery, pending reviewer and callback provenance remain authoritative. It never calls terminal release or signed/local recovery.
- A committed external selection head prevents automatic resurrection after runtime writes/reopen; only an explicitly validated reselect can restore the original association. A corrupt advisor source proves no side. Unresolved detached work remains writer-excluded in this checkout, including old profiles without an occupant.
- Original admitted core/native lifecycle may finish against its exact call and authority after detach; late advisor association must not target a successor or replace pending review. Leaving a session does not prove cessation, authorize an attempt, repair history or grant a new owner.

- S settles verified nonexecution (signed infrastructure absence, or an exact claimed veto/no-start with unchanged workspace) once: only the execution reservation is released; the original dispatch and corrective-purpose charges (D, root/slot, workflow total) stay spent, and the replacement uses the infrastructure or no-start allowance, adding dispatch/execution and one workflow total but no new C/root correction round. A real rejected return or unverified absence is reconciled as an actual return; uncertain work stays reserved and never redispatches.
- A settled child leaves its completed parent dormant: a scoped correction decision may name that parent while no writer or child is live. Only one correction child is live; the parent keeps its claim, cycle and intent. A prepared journal or armed correction takes precedence on crash: recover the exact reservation/lifecycle, never commit twice.
- S has no worktree occupant. Correction children are selected by the guard from the started native record of the armed, claimed correction (one workflow, one agent); owner recovery stays on the original binding lineage.

### Emergency snapshot inspection

If normal recovery cannot start, run `python -I -B .agents/scripts/knowledge_emergency_status.py --workflow-id ID` from the trusted checkout root. Supply the exact workflow ID. No original session, Git or runtime imports are needed. The script reads only `.agents/orchestration/runtime/<ID>.json`; it rejects links and reparse points below the root and assumes cooperative local publication, not hostile path replacement.

- Exit 0 (`recorded_snapshot`): `state_sha256` identifies the exact bytes inspected, not the latest state or a publication token. Stage, status and evidence pointers are recorded, not verified. Even `completed` proves no success. No marker, binding or referenced file is checked.
- `null` means unknown, not idle. Conflicting digests for one ref suppress all affected pointers. `active_boundary` names a safe slot only when its sibling is absent or null. A claim alone proves no matching dispatch; `dispatch_id` stays null.
- Exit 2 (`refused`): the JSON code distinguishes usage, unsafe ID or path, unavailable state, invalid JSON/object or identity mismatch. No partial observations are returned.

Neither outcome assesses the writer or grants authority. Inspect and reconcile with `core-recovery-status` if available. Involve an operator to establish cessation or isolate; do not dispatch, retry, release, transition or bypass bindings on this evidence.

## Reasons and decisions

The user explicitly accepted local cooperative trust rather than requiring key provisioning. It does not protect against a same-OS agent or process deliberately forging declarations, driving the console or bypassing guards. It is not independent attestation, process fencing or a sandbox. The distinct local authority contract makes older readers reject the entire enrolled instance rather than admit its retired owner.

The console command uses `/dev/tty` or `CONIN$`/`CONOUT$`; stdin, argv, environment, request confirmation fields and exec approval cannot supply confirmations. The in-process `main(argv, *, console=None)` seam supports fixture verification, not independent authentication.

## Known pitfalls

- Do not retry an ambiguous publication before reading owner_transfers and the state SHA. Do not roll back a committed transfer or delete orphan evidence.
- No timeout/PID-based takeover. Retained publication locks, bootstrap locks, foreign markers, native-terminal markers, partial recovery and advisor ownership require their exact separate routes.
- Unenrolled loss, invalid immutable history and indexed-return deadlocks use quarantine-and-successor in a separate Git worktree, preserving original bytes. Moving a binding aside is non-canonical.
- Restart all OMP sessions and quiesce incompatible writers before local enrollment. Enrollment is never automatic; until separate installed acceptance PASS and release approval, offer it only on explicit user request with NOT RUN disclosed. Retired profiles cannot use these routes. Fixture checks do not certify installed consoles.

## Entry points

- `.agents/scripts/knowledge_emergency_status.py`: standalone recorded snapshot inspection only.

- `.agents/scripts/knowledge_owner_recovery.py`: lineage_authority, authority, local_declaration, retirement, transfers, effective_owner, owner_for_boundary, owner_status, reconcile_retirement, verify_historical_owner_epochs, enroll, observe, verify_abandoned, publish, cleanup.
- `.agents/scripts/knowledge_operator_recovery.py`: main, Console, classify; status/recover/commit operator interface.
- `.agents/scripts/knowledge-core-task-guard.mjs`: binding, bind, guardWrite, before; native admission and cooperative executor refusal.
- `.agents/scripts/knowledge_core.py`: closed historical cessation validation and prepare owner_epoch.
- `.agents/scripts/knowledge_provenance.py` and `knowledge_recovery.py`: retained intent/terminal owner audit.
- `.agents/scripts/knowledge_request_validation.py` and `knowledge_infrastructure_evidence.py`: closed enrollment requests and signed-only S exemption.
- S: `knowledge_correction_lineage.py` (replay), `knowledge_return_correction.py` (dormant-parent correction lifecycle) and `knowledge-core-task-guard.mjs` (`selectedCorrectionFor`).

## Not yet surveyed

Installed operator-console acceptance, independent supervisor provisioning, other projects' legacy archives, native-v6 adoption and advisor recovery are outside this change. Signed recovery requires separate final regression evidence.

Source-delta review at [`3d12569`](https://github.com/chiendao1808/self_agents/blob/3d12569c9918861fec68c4692475c36cda099a18/docs/domain/index.md): static review of changes to the indexed sources since the previous substantive document commit; no installed acceptance, test pass or release approval is inferred.

## Change history

- [Emergency snapshot inspection](../../../.agents/plans/2026-12-17-core-emergency-status/).

- [Separated S nonexecution from owner retirement and removed planner recovery](../../../.agents/plans/2026-12-16-retire-b-f/).

- Documented S verified nonexecution and dormant-parent ownership while S stays disabled: [approved slice-3 plan](../../../.agents/plans/2026-12-12-flexible-guards/slice-3/implementation-plan.md).

- Corrected S nonexecution accounting (original D and purpose spend retained, replacement adds no C/root round): [review remediation 1 plan](../../../.agents/plans/2026-12-12-flexible-guards/slice-3/review-remediation-1/implementation-plan.md).

- Separated session escape from retained ownership/recovery authority: [approved slice-2 plan](../../../.agents/plans/2026-12-12-flexible-guards/slice-2/implementation-plan.md).

- Added local cooperative recovery and signed isolation: [approved remediation plan](https://github.com/chiendao1808/self_agents/blob/6ad38713aa0227d74fcfd3bbcfd22d4c380c5841/.agents/plans/2026-11-29-local-owner-recovery-r3/implementation-plan.md).
