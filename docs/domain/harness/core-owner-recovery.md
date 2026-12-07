# Core owner recovery

## Purpose

Recover an explicitly enrolled workflow owner without rebinding silently or rewriting history. Keyless startup remains supported without enrollment. The normative operating procedure is [F03 recovery](../../../.agents/orchestration/contracts/RUNTIME_CONTRACT.md#f03-signed-and-local-cooperative-owner-recovery).

## Business rules and invariants

- Enroll once, immediately after original bind: empty history, intent, boundaries and outputs, free worktree, idle parent. Signed mode needs the original public-key pin; local mode forbids any pin and requires an immutable per-workflow user trust-choice pointer. Never retrofit existing workflows.
- `authority()` and signature verification stay signed-only for external retirement, B3 infrastructure exemption and B4 planner-window cessation. Shared lineage readers use `lineage_authority()`; mixed authority/record modes fail closed.
- Local records always carry `assurance: local_operator_cooperative`, `independently_attested: false`. The declaration retains the exact observation, original/current workspace snapshot, stop/no-restart assertions, reason, operator identity, timestamps, transcript and optional evidence. The commit pins that declaration.
- Only a state-CAS-published `owner_transfers` pointer grants authority. No-clobber records written before a failed CAS are non-authoritative orphans, retained without automatic cleanup. Publication after CAS is committed even if cleanup fails; ambiguous outcomes require durable-state reconciliation.
- Transfer order forbids reusing retired identities. Retained original binding and pre-retirement state snapshots anchor history, claim, intent, previous transfers and boundary prefix. Boundary `owner_epoch` equals the applicable transfer count.
- Claimed recovery records only interrupted, consuming an attempt (B2 not_delivered), never success/no-start/native terminal or transition authority. Indexed ordinary returns require ordinary reconciliation. Mutation baselines must be restored exactly after preserving any observed delta; reviewer readiness must be unchanged.
- Cleanup removes only recorded markers/lease after CAS and is exactly replayable through recover-owner-cleanup. Retired main sessions and children lose cooperating ownership rights.

## Reasons and decisions

The user explicitly accepted local cooperative trust rather than requiring key provisioning. It does not protect against a same-OS agent or process deliberately forging declarations, driving the console or bypassing guards. It is not independent attestation, process fencing or a sandbox. The distinct local authority contract makes older readers reject the entire enrolled instance rather than admit its retired owner.

The console command uses `/dev/tty` or `CONIN$`/`CONOUT$`; stdin, argv, environment, request confirmation fields and exec approval cannot supply confirmations. The in-process `main(argv, *, console=None)` seam supports fixture verification, not independent authentication.

## Known pitfalls

- Do not retry an ambiguous publication before reading owner_transfers and the state SHA. Do not roll back a committed transfer or delete orphan evidence.
- No timeout/PID-based takeover. Retained publication locks, bootstrap locks, foreign markers, native-terminal markers, planner windows, partial recovery and advisor ownership require their exact separate routes.
- Unenrolled loss, invalid immutable history and indexed-return deadlocks use quarantine-and-successor in a separate Git worktree, preserving original bytes. Moving a binding aside is non-canonical.
- Restart all OMP sessions and quiesce incompatible writers before local enrollment. Enrollment is never automatic; until separate installed acceptance PASS and release approval, offer it only on explicit user request with NOT RUN disclosed. B1–B4 writers stay disabled. Fixture checks do not certify installed consoles.

## Entry points

- `.agents/scripts/knowledge_owner_recovery.py`: lineage_authority, authority, local_declaration, retirement, transfers, effective_owner, owner_for_boundary, enroll, observe, verify_abandoned, publish, cleanup.
- `.agents/scripts/knowledge_operator_recovery.py`: main, Console, classify; status/recover/commit operator interface.
- `.agents/scripts/knowledge-core-task-guard.mjs`: binding, bind, guardWrite, before; native admission and cooperative executor refusal.
- `.agents/scripts/knowledge_core.py`: closed historical cessation validation and prepare owner_epoch.
- `.agents/scripts/knowledge_provenance.py` and `knowledge_recovery.py`: retained intent/terminal owner audit.
- `.agents/scripts/knowledge_request_validation.py` and `knowledge_infrastructure_evidence.py`: closed enrollment requests and signed-only B3 exclusion.

## Not yet surveyed

Installed operator-console acceptance, independent supervisor provisioning, other projects' legacy archives, native-v6 adoption and advisor recovery are outside this change. Existing signed/B3/B4 behavior requires separate final regression evidence.

## Change history

- Added local cooperative recovery and signed isolation: [approved remediation plan](https://github.com/chiendao1808/self_agents/blob/6ad38713aa0227d74fcfd3bbcfd22d4c380c5841/.agents/plans/2026-11-29-local-owner-recovery-r3/implementation-plan.md).
