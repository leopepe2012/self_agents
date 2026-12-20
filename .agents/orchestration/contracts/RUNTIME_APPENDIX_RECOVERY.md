# Runtime — Advanced recovery

**Loading condition:** Before status/history investigation, interruption, no-start, partial work, unresolved claim, ambiguous publication, marker/lock repair, abnormal hold or quarantine.

Orchestrator only. Apply with [RUNTIME](./RUNTIME_CONTRACT.md). Never infer cessation or retry automatically.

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
  and [finalization checks](./RUNTIME_CONTRACT.md#finalization-and-indexed-holds), not another launch.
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
| Windows | CIM `Win32_Process`: `ProcessId`, `ParentProcessId`, `CreationDate` as UTC .NET ticks | Boot GUID and SHA-256 of the canonical `MachineGuid` | Visible chronological ancestry |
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
   preserving the worktree and delta for inspection. No integration, ordinary success, no-start, refund,
   stage transition or automatic retry. No stage, scope or retry permission is implied.
   Late callbacks remain evidence on that original attempt. If a
   terminal won the race, reconcile normally. If cleanup was interrupted, inspect `interruption_cleanup_pending`;
   exact replay or replacement admission can finish matching retirement. Changed markers stay held.
5. Check `replacement_allowed`, ordinary approval, schedule, stops and remaining slot capacity. Where
   eligible, explicitly arm and claim one replacement for the same work with a new dispatch, attempt and
   workspace. Never reuse a reservation. After valid replacement delivery, the retired attempt is not
   outstanding; all independent transition and review gates still apply.

### Sealed S delivery recovery

If a sealed writer's ordinary return is unavailable, verify the native terminal, current claim and
sealed report, and restore the exact original baseline. An indexed return requires ordinary
reconciliation. Without a terminal, snapshot rejection is refused; a seal is not terminal evidence.

Submit host `reconcile-snapshot` with `attempt_id`, `decision:"reject"`, the exact frozen `oid`,
`expected_old_oid` equal to the frozen `base_oid`, and a nonblank `return_unavailable_reason`.
Supply the reason only for a sealed rejection. The resolution records `return_disposition:"not_delivered"`
and retains `delivery_revision` and the report. It neither integrates the snapshot nor accepts a return.
Do not substitute this rejection for pending integration or use host-exit `interrupted` for a terminal.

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
unverified effect or overwrite intervening edits. A moved ref or ambiguous checkout requires investigation.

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
[S infrastructure exemptions](./RUNTIME_APPENDIX_S.md#capacity-and-corrections) still require verified
signed evidence for the original attempt and unchanged baseline; process scans and UI choices do not qualify.

### Historical disposition

Use `core-history` to verify retained workflow, role, phase, scope, attempt, child, ordinary result,
acceptance, predecessor and completion evidence. Reject semantic inconsistency even with matching hashes.
Do not reconstruct old facts from current Git, aliases or a new schema. Preserve uncertain or unrecoverable
state, evidence and workspaces under quarantine; isolate any separately approved successor. Never relabel
the original as repaired, cancelled or complete. No legacy runtime migration is part of this cutover.
