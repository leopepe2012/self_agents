# Core owner recovery

## Purpose

Recover a stopped workflow owner without silent reassignment or rewritten history. See [confirmed bind and F03 recovery](../../../.agents/orchestration/contracts/RUNTIME_APPENDIX_RECOVERY.md#confirmed-main-session-takeover).

## Business rules and invariants

- `knowledge_core_bind` assesses a foreign live owner without writes. Only an interactive main may confirm once that the old session and all children stopped. Decline, cancellation, missing UI, subagents and independent checkpoint/enforce refuse without takeover writes. Recheck the actual session, selection, state, owner, epoch, binding, observations and locks after confirmation.
- Recover only exact attributable `-core-update.lock` and `-bootstrap.lock` records under the existing OS guard. Validate both before removal, retain diagnostics, compare bytes and reacquire the workflow lock. Never use age or PID. A stale control alone grants no authority.
- Preserve original binding and key pins. Without authority, pin `knowledge-core-recovery-authority/bind-v1` at first confirmed transfer. Only the exact original-owner prefix from the retained pre-transfer state may lack epoch zero. Verify each `knowledge-core-bind-takeover/v1` confirmation independently in mixed histories. It is local testimony, never a signature, console declaration or proof of process termination.
- Optional signed or console enrollment still requires pristine state immediately after bind. Signed mode requires a key pin; console mode forbids it and requires immutable per-workflow trust choice. `authority()` and the S infrastructure exemption remain signed-only.
- Local records always carry `assurance: local_operator_cooperative`, `independently_attested: false`. The declaration retains the exact observation, original/current workspace snapshot, stop/no-restart assertions, reason, operator identity, timestamps, transcript and optional evidence. The commit pins that declaration.
- Only a state-CAS-published `owner_transfers` pointer grants authority. No-clobber records written before a failed CAS are non-authoritative orphans, retained without automatic cleanup. Publication after CAS is committed even if cleanup fails; ambiguous outcomes require durable-state reconciliation.
- Transfer order forbids reusing retired identities. Retained original binding and pre-retirement state snapshots anchor history, claim, intent, previous transfers and boundary prefix. Boundary `owner_epoch` equals the applicable transfer count.
- Idle takeover adds no resolution. Close an armed mutation or review as `interrupted` (S `not_delivered`), consuming the attempt. Keep the actual claim or proven unclaimed state, native chain and sealed revision; link `takeover_cessation` on diagnostic and resolution. Never synthesize success, no-start or terminal. Indexed returns, unresolved correction, changed HEAD or review readiness and conflicting holds still block.
- Only confirmed bind keeps partial edits in place. Retain the exact nonempty `partial_mutation` on both records. Preserve prior evidence and aggregate intent baseline; reconcile drift before continuing. The next authorized prepare snapshots current bytes. Include retained edits in impact and compile freshness, not the new child's authored delta. PRE does not replace final TESTING. Signed and console recovery still require restoration.
- Cleanup removes only exact recorded writer then parent markers after CAS. Keep immutable reservations and terminals. Reopen as the new owner to finish interrupted cleanup or selection without another charge. `recover-owner-cleanup` requires the latest committed retirement and unchanged history/boundary frontier without active work. Retired sessions and children lose cooperating ownership rights.
- Finish a committed takeover's cleanup and explicit bind before taking over another workflow. A prior detach or advisor-only selection does not clear unpublished core ownership. Recheck effective associations before confirmation and publication; a previously selected and deliberately detached workflow is not an unfinished bind.

- The normal `core-recovery-status` owner view verifies original binding, authority and transfer chain; it distinguishes unenrolled, signed and local modes and reports effective owner/epoch, retired owners and latest retirement for enrolled workflows. Availability is not cessation proof or permission to transfer; the diagnostic is not retry-safe. A retained planner window blocks work. No planner registration or recovery route remains.
- If publication outcome is ambiguous, `reconcile_retirement` verifies the exact state-published pointer against the retained chain and closed records. An absent pointer is not published; a committed pointer is not replayable. Cleanup eligibility is separate from publication status. The operator command may report committed with unknown cleanup state; if the workflow advanced, do not clean its current controls or roll back.
- Historical audit verifies authority bytes, transfer order, retained history prefixes and boundary ordinals, epochs and owners. Live admission independently verifies the effective owner against the original binding, never checkout identity. See [core admission](./core-admission.md).

- `workflow_session_detach` changes selection only. It preserves the binding, effective owner, transfers, claims, partial recovery, reviewer and callback provenance. Only an explicit validated reselect restores the association. A corrupt advisor source proves no side. Other workflows may share the checkout.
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
- Foreign markers, uncertain controls, invalid history and indexed-return deadlocks cannot be fixed by moving a binding aside. Preserve original bytes; use the specific recovery route or separately approved succession.
- Restart all OMP sessions and quiesce incompatible writers before local enrollment. Enrollment is never automatic; until separate installed acceptance PASS and release approval, offer it only on explicit user request with NOT RUN disclosed. Retired profiles cannot use these routes. Fixture checks do not certify installed consoles.

## Entry points

- `.agents/scripts/knowledge_emergency_status.py`: standalone recorded snapshot inspection only.

- `.agents/scripts/knowledge_owner_recovery.py`: lineage_authority, authority, local_declaration, retirement, transfers, effective_owner, owner_for_boundary, owner_status, reconcile_retirement, verify_historical_owner_epochs, enroll, observe, verify_abandoned, publish, cleanup.
- `.agents/scripts/knowledge_operator_recovery.py`: main, Console, classify; status/recover/commit operator interface.
- `.agents/scripts/knowledge-core-task-guard.mjs`: binding, bind, guardWrite, before; native admission and cooperative executor refusal.
- `.agents/scripts/knowledge_core.py`: closed historical cessation validation and prepare owner_epoch.
- `.agents/scripts/knowledge_provenance.py` and `knowledge_recovery.py`: retained intent/terminal owner audit.
- `.agents/scripts/knowledge_request_validation.py` and `knowledge_infrastructure_evidence.py`: closed enrollment requests and signed-only S exemption.
- `knowledge_correction_lineage.py` replays S corrections. `knowledge_return_correction.py` handles dormant-parent correction. In `knowledge-core-task-guard.mjs`, `correctionFor` checks the exact correction boundary, claim, admission, child ID and started session against the effective owner. Discovery alone restricts the child after restart; even a canonical artifact write requires the exact registered dispatch or the matching selected parent.

## Not yet surveyed

Installed operator-console acceptance, independent supervisor provisioning, other projects' legacy archives, native-v6 adoption and advisor recovery are outside this change. Signed recovery requires separate final regression evidence.

Source-delta review at [`3d12569`](https://github.com/chiendao1808/self_agents/blob/3d12569c9918861fec68c4692475c36cda099a18/docs/domain/index.md): static review of changes to the indexed sources since the previous substantive document commit; no installed acceptance, test pass or release approval is inferred.

## Change history

- [Confirmed session takeover and retained workspace baseline](../../../.agents/plans/2026-12-18-worktree-lock-removal/).

- [Emergency snapshot inspection](../../../.agents/plans/2026-12-17-core-emergency-status/).

- [Separated S nonexecution from owner retirement and removed planner recovery](../../../.agents/plans/2026-12-16-retire-b-f/).

- Documented S verified nonexecution and dormant-parent ownership while S stays disabled: [approved slice-3 plan](../../../.agents/plans/2026-12-12-flexible-guards/slice-3/implementation-plan.md).

- Corrected S nonexecution accounting (original D and purpose spend retained, replacement adds no C/root round): [review remediation 1 plan](../../../.agents/plans/2026-12-12-flexible-guards/slice-3/review-remediation-1/implementation-plan.md).

- Separated session escape from retained ownership/recovery authority: [approved slice-2 plan](../../../.agents/plans/2026-12-12-flexible-guards/slice-2/implementation-plan.md).

- Added local cooperative recovery and signed isolation: [approved remediation plan](https://github.com/chiendao1808/self_agents/blob/6ad38713aa0227d74fcfd3bbcfd22d4c380c5841/.agents/plans/2026-11-29-local-owner-recovery-r3/implementation-plan.md).
