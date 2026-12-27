# Core attempt recovery

## Purpose

Resume by workflow ID without treating a missing callback as delivery or proof that a child stopped.
Use [same-work replacement](../../orchestration/contracts/RUNTIME_RECOVERY_CORRECTION.md#shared-retirement) for a missing or bad return. The [recovery procedure](../../orchestration/contracts/RUNTIME_RECOVERY_CORRECTION.md#interrupted-work-and-retained-evidence) remains available for closure without an immediate replacement.

## Business rules and invariants

- Any main can inspect. Look up a lost reply by operation ID and check the original attempt, claim, lifecycle and state-linked resolution. Exact finalization replay returns the same resolution, receipt and acceptance pointers without a state write; altered replay refuses. A recorded claim is not proof of execution. Only a durable synchronous pre-start veto proves claimed nonexecution.
- For a missing or bad return, main prepares the same work with a new dispatch ID using `core-prepare` or `core-review-prepare`, stores its boundary and claim record, then submits `claim` with `{boundary,claim}` directly. No arm, terminal or non-delivery is required while the old claim is held. Without a held claim, arm then claim normally. Same work means the same slot, phase, role, intent, unit, scope and tester cycle. Different work still refuses.
- Read-only prepare computes `prior` as if the held attempt had closed without delivery. Claim checks the full same-work rule. A refusal preserves the old claim, boundary and attempt; the host may record the refusal. Reconcile pending snapshot, plan or revert Git CAS first.
- One CAS closes the old attempt as `not_delivered` and claims the new one, with one operation, one new reservation and `publication_seq + 1`. The old resolution has no return, acceptance or delivery receipt. Unintegrated snapshots are rejected, not imported. Integrated attempts keep their status, Git receipt, OID and bytes. Missing delivery is neither failure, debt nor pending work; retained code is no pass and closes no unit. Real integrated failures and withdrawal of accepted delivery still create debt.
- Start the replacement at current HEAD with a fresh baseline and its own workspace. Remove only matching old parent/delegated markers under the lock; its own markers do not block replacement. Keep other markers and the old workspace. The old child may still run; inspect its workspace and `git diff`. Old start, terminal and handback callbacks return `{"late": true}` without writing state, snapshot, markers, `late_events` or evidence files. Match the original attempt and claim, never the slot; a replaced or wrong launch reservation still refuses.
- With a usable return and terminal evidence, reconcile the frozen snapshot or no-delta disposition even if the host lives. Optional `non-delivery` needs a terminal and closes without an immediate rerun under the same no-debt rules. Alive or unknown host liveness blocks interruption, not same-work replacement.
- Match `attempt.host.domain` before interpreting PID or start. Windows uses `NtQuerySystemInformation`, boot GUID and hashed `MachineGuid`; Linux uses `/proc`, kernel boot ID and PID namespace inode. Linux `start_utc_ticks` is boot-relative, not UTC. macOS uses `ps` with one-second precision, `kern.boottime` and hostname. See [platform limits](../../orchestration/contracts/RUNTIME_RECOVERY_CORRECTION.md#host-liveness-and-one-way-descendant-scan).
- A shared checkout does not imply the same process table. Cross-domain observations (including WSL versus Windows) are unknown. On macOS the descendant scan is always unknown. Neither permits interruption.
- After exit Windows and Linux scans follow only chronologically possible parent links. Matches block unless the operator stops them or explicitly accepts risk for exactly that list through the adapter UI. An empty scan means not detected, never proof of cessation.
- Optional `interrupted` still closes without delivery under its existing liveness procedure. Submit with the observed revision and unique operation ID. Keep workspace, delta and evidence, clean only exact matching markers and keep the consumed attempt in the work's [attempt budget](../../orchestration/contracts/RUNTIME_RECOVERY_CORRECTION.md#attempt-budget-and-no-start). After it clears the claim, a later dispatch needs normal arm, claim and its own workspace. Replacement also consumes an attempt; only a genuine veto does not, and an unchanged veto retry needs no changed prompt or `reason_ref`. Grants, successors and attempt limits remain.
- No approval, retry credit, transition, integration or execution-charge exemption follows from interruption.
- Historical audit judges each attempt with what its arm publication knew: earlier results, routes, grants and corrections. A later grant, invalidation or file change never alters an earlier verdict. A route that lacks its own provenance and publication reopens nothing.
- A user correction withdraws only results that rest on its target, not everything published later. Its [rewind](../../orchestration/contracts/RUNTIME_RECOVERY_CORRECTION.md#stale-cutoff-and-rewind) re-enters one phase, which exits only on a new delivery; downstream results fall when that phase's replacement is accepted. Eligible independent units keep receipt and spend.
- A delivery is dated by the single finalization CAS that accepts its boundary, return and resolution. Evidence written before that CAS is not a result. A later citation of a resolution never dates acceptance.
- A completed review is retained by the host as an exact, content-addressed input and [published to its slot](../../orchestration/contracts/RUNTIME_CONTRACT.md#review-report-persistence) before finalization. Resolution and replay compare its bytes to the actual return; the file and its name carry no authority.
- Cancellation is the user-consented host [`cancel` action](../../orchestration/contracts/RUNTIME_RECOVERY_CORRECTION.md#host-cancel-action) from every nonterminal state in all four workflows, including `BLOCKED` and before bootstrap. It retains authentication, workflow identity, readable/writable state, the actual user decision and revision CAS, not deep control/history checks. A regular transition-publish cannot cancel.
- Cancellation writes `CANCELLED` once and reports `outcome: cancelled`, `delivered: false`, `cancel` and always-present `open_attempts`, `unterminated_children`, `pending_publications`, `unreadable` arrays. Sources are observed independently; unknown IDs/paths are null. Preserve old controls, evidence, markers, workspaces and Git; no attempt cleanup or pending-effect settlement follows. Lookup and exact replay read the new cancellation facts without rewriting state or certifying earlier history.
- The OS publication lock releases when its owner dies. Legacy state-update and bootstrap lock files remain untouched and inert; no manual unlock or unpublished-arm recovery is needed.
- [Checkout admission](../../orchestration/contracts/RUNTIME_RECOVERY_CORRECTION.md#inventory-and-grants) treats `CANCELLED` as settled even with open attempts or pending Git. Cancellation is not completion and does not stop a child or protect its paths. The user must inspect `git diff`, reported workspaces and refs before restarting. Late callbacks cannot write cancelled state.

### Emergency snapshot inspection

If normal recovery cannot start, run `python -I -B .agents/scripts/knowledge_emergency_status.py --workflow-id ID` from the trusted checkout root. Supply the exact workflow ID. No original session, Git or runtime imports are needed. The script reads only `.agents/orchestration/runtime/<ID>.json`; it rejects links and reparse points below the root and assumes cooperative local publication, not hostile path replacement.

- Exit 0 (`recorded_snapshot`): `state_sha256` identifies inspected bytes, not the latest state or a publication token. Stage, status and pointers are observations. Even `completed` proves no success. No marker or referenced file is checked.
- `null` means unknown, not idle. Conflicting digests for one ref suppress all affected pointers. `active_boundary` names a safe slot only when its sibling is absent or null. A claim alone proves no matching dispatch; `dispatch_id` stays null.
- Exit 2 (`refused`): the JSON code distinguishes usage, unsafe ID or path, unavailable state, invalid JSON/object or identity mismatch. No partial observations are returned.

Neither outcome assesses the writer or grants authority. Reconcile with `inspect` and `core-recovery-status`.

## Reasons and decisions

Withdrawing later work by publication order was simpler, but reran independent results and spent their budget. Removing it alone would strand a rewound phase, so carry and basis replacement are part of the same rule.

OMP children may run inside their host. A host exit can leave independent shell jobs alive. A vanished intermediary or detached service can evade a parent scan. The host never kills processes; UI consent accepts residual risk, not a claim that all writers stopped.

## Known pitfalls

- An interrupted publication can leave marker cleanup pending. Use exact replay or guarded admission, not manual deletion. Uncertain controls require independent reconciliation; a missing or bad return permits same-work replacement. Never insert a core index separately.
- A correction may name evidence that no result of its phase used. That phase then redelivers its latest result; without this it could neither dispatch nor exit.
- Limits of a rewind: staged plans keep their writer deadline, a dependent needs a real change because zero-delta revalidation belongs to failed tests, and CODE_REVIEW needs an accepted final test as latest result. Where these leave no route, cancel.
- A launcher can establish its own channel. Server capability checks protect channel integrity, not host authenticity or files from deliberate same-user writes.

## Entry points

- `.agents/scripts/knowledge_operations.py`: `inspect`, `operation`, `submit`, `_cancel`, interruption and marker retirement.
- `.agents/scripts/runtime_state_publication.py`: `publication_guard`, `state_lock`, `replace_locked`; `.agents/scripts/knowledge_transition.py`: `host_cancel`.
- `.agents/scripts/knowledge_recovery.py`: `historical`, `historical_stage`; `.agents/scripts/knowledge_core.py`: `reopened_work`, `current_delivery`.
- `.agents/scripts/knowledge_projection.py`: `cutoff`, `corrected_records`, `effective_works`; `.agents/scripts/knowledge_stage_evidence.py`: `verify_review_report`.
- `.agents/scripts/knowledge_process.py`: `host_identity`, `liveness`, `scan_descendants`.
- `.agents/scripts/knowledge_emergency_status.py`: read-only snapshot diagnostics.
- `.omp/extensions/advisor-reconciliation-gate.mjs`: private decision channel and UI consent.

## Not yet surveyed

Installed host acceptance, native macOS verification and protection against non-cooperating processes.

## Change history

- [Direct same-work claim replacement and no-write late callbacks](../../plans/2026-12-26-guard-simplification-s2/).
- [Committed return lookup without a separate acceptance path](../../plans/2026-12-26-guard-simplification-s2/).

- [Immediate cancellation observations and automatic OS-lock release](../../plans/2026-12-26-guard-simplification-s2/).

- [Workflow-local recovery obligations after cancellation](../../plans/2026-12-26-guard-simplification-s1/).

- [Correction by dependency, rewind carry, delivery dating and host review reports](../../plans/2026-12-22-review-remediation/).

- [Replay cutoffs for effective work](../../plans/2026-12-22-host-python-phase2-ci/).

- [Moved the recovery procedure into the recovery and correction owner](../../plans/2026-12-20-sessionless-phase2/).

- [Retired signed S nonexecution evidence and owner recovery](../../plans/2026-12-20-sessionless-phase2/).

- [Workflow-addressed recovery and exact attempt retirement](../../plans/2026-12-19-sessionless-workflow-authority/).

- [Confirmed session takeover and retained workspace baseline](../../../.agents/plans/2026-12-18-worktree-lock-removal/).

- [Emergency snapshot inspection](../../../.agents/plans/2026-12-17-core-emergency-status/).

- [Separated S nonexecution from owner retirement and removed planner recovery](../../../.agents/plans/2026-12-16-retire-b-f/).

- Documented S verified nonexecution and dormant-parent ownership while S stays disabled: [approved slice-3 plan](../../../.agents/plans/2026-12-12-flexible-guards/slice-3/implementation-plan.md).

- Corrected S nonexecution accounting (original D and purpose spend retained, replacement adds no C/root round): [review remediation 1 plan](../../../.agents/plans/2026-12-12-flexible-guards/slice-3/review-remediation-1/implementation-plan.md).

- Separated session escape from retained ownership/recovery authority: [approved slice-2 plan](../../../.agents/plans/2026-12-12-flexible-guards/slice-2/implementation-plan.md).

- Added local cooperative recovery and signed isolation: [approved remediation plan](https://github.com/chiendao1808/self_agents/blob/6ad38713aa0227d74fcfd3bbcfd22d4c380c5841/.agents/plans/2026-11-29-local-owner-recovery-r3/implementation-plan.md).
