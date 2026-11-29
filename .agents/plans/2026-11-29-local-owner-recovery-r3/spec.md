# Spec: local operator cooperative owner recovery and remaining harness blockers

Workflow `wf-harness-remediation-20261129-r3` (`wf_bug_resolving`, full planning, high risk). It is the successor of the cancelled `wf-harness-remediation-20261129-r2` with the same approved scope:
[user cancel-and-restart approval](../../orchestration/runtime/wf-harness-remediation-20261129-r2-evidence/user-cancel-and-restart-corrected.json),
[analysis reuse evidence](../../orchestration/runtime/wf-harness-remediation-20261129-r3-evidence/analysis-reuse-evidence.json).
Sources (historical r2 evidence, reused unchanged):
[intake](../../orchestration/runtime/wf-harness-remediation-20261129-r2-evidence/intake-context.md),
[requirements R0–R8](../../orchestration/runtime/wf-harness-remediation-20261129-r2-evidence/req-analyzer-return.md),
[impact map](../../orchestration/runtime/wf-harness-remediation-20261129-r2-evidence/impact-exploration-return.md),
[root cause](../../orchestration/runtime/wf-harness-remediation-20261129-r2-evidence/root-cause-assessment-return.md),
[user trust choice](../../orchestration/runtime/wf-harness-remediation-20261129-r2-evidence/user-local-operator-trust-choice.json)
and its [r3 successor record](../../orchestration/runtime/wf-harness-remediation-20261129-r3-evidence/user-local-operator-trust-choice.json).
(Runtime evidence paths are Git-ignored and local to this worktree.)

Source trace: this package normalizes the r2 package in [`../2026-11-29-local-owner-recovery/`](../2026-11-29-local-owner-recovery/spec.md) (spec, tasks, verification plan) and the corrected implementation plan `wf-harness-remediation-20261129-r2-evidence/implementation-plan.corrected-unbound.md` (SHA-256 `5d810e51361c25fea3213d428a7ef0abcbaead6b92654c655cafb511813df174`). Only references to the current workflow instance and the spelling of planning IDs changed. Requirements, decisions, tasks, verification cases and expected results are unchanged.

## Goal

- Keyless startup is a supported default.
- An owner that is lost can be recovered through a local, operator-run command that is explicitly cooperative. Signed external recovery is kept unchanged as a separate, stronger path.
- The other original blockers are closed: PRE diagnostics, the incident regression, legacy disposition, staging/retry guidance and rollout boundaries. No history is rewritten and no release profile is activated.

## Settled decisions

- **DEC-001 Trust mode.** The user selected `local_operator_cooperative`. Every record, document and output labels it `assurance: local_operator_cooperative` with `independently_attested: false`.
  - It does not protect against a same-OS agent or process that deliberately forges declarations, drives the console, or bypasses guards. The user accepted this limit.
  - It is not external attestation, host fencing or native proof of cessation. Console and process checks are not described as a security sandbox anywhere.
- **DEC-002 Fresh keyless enrollment only.**
  - Local mode is selected by an explicit `enroll-recovery-authority` request `{"mode":"local_operator_cooperative","trust_choice":<immutable evidence pointer>}`. The pointer must resolve to a recorded per-workflow user decision whose `answer.recovery_mode` is `local_operator_cooperative` and whose `accepted_assurance_limit` is nonblank. This repository's own r2 choice record, and the r3 successor record that retains it, have exactly that shape. The pointer is audit provenance only; it does not authenticate anyone.
  - Enrollment is accepted under the same freshness rules as signed enrollment: empty history, no intent or boundary history, empty output index, free worktree, idle parent, and the original native binding present.
  - Enrollment is never automatic. The orchestrator never auto-enrolls: it enrolls only after the user explicitly chooses local mode for that workflow, and it discloses the uncertified installed status recorded in the release ledger. Until the installed-acceptance row is PASS and the release is explicitly approved, the orchestrator offers local mode only when the user asks for it, never as a default. Startup stays unblocked: an instance that is not enrolled, or whose enrollment was refused, continues keyless as quarantine-only.
  - Enrollment never downgrades signed policy silently. A key-pinned binding can only enroll the signed authority.
  - Enrollment is refused when the binding carries any `recovery_public_key_sha256` pin. Key-pinned bindings stay signed-only.
  - Unenrolled instances and instances with history (including this r3 instance and its cancelled r2 predecessor) cannot enroll retroactively. The binding file schema (`knowledge-core-session-binding/v1`) is unchanged.
- **DEC-003 Lineage reuse with a distinct authority contract.**
  - Local transfers reuse `project_knowledge.owner_transfers` ordering, boundary `owner_epoch`, retained `core-owner-binding-*`/`core-owner-state-*` snapshots and the effective-owner computation.
  - The authority record uses the new contract `knowledge-core-recovery-authority/local-operator-v1`. Readers released before this change reject that contract, so they cannot admit a retired owner (they fail closed on the whole instance).
- **DEC-004 Operator-only commit route.**
  - A local transfer is committed only by `.agents/scripts/knowledge_operator_recovery.py`. That command reads typed confirmations from the platform console device: POSIX `/dev/tty`, Windows `CONIN$`/`CONOUT$`. It never reads them from argv, stdin, environment variables, request JSON or tool parameters.
  - The following never commit a local transfer: the agent-facing runtime API (`knowledge_runtime.py activation-publish recover-owner`), a request carrying `confirm`/`approval` fields, or an `approval: 'exec'` tool grant.
  - The cooperating guard refuses agent tool calls that run the operator `recover`/`commit` subcommands.
- **DEC-005 Audit records.**
  - Each operator decision persists two no-clobber, content-addressed records. The declaration is `knowledge-core-operator-retirement/v1`: the exact observation, reason, cessation and restart-prevention declarations, optional operator evidence, operator label, OS user, host, process id, timestamps, and the confirmation transcript. The commit record is `knowledge-core-operator-commit/v1`.
  - Claimed work is resolved `interrupted` with `operator_cessation`. It never uses `external_cessation`, a native terminal, no-start or success.
  - Only the `owner_transfers` pointer that the state CAS publishes establishes a transfer. The records are written before the CAS, so a declaration or commit record that the state does not reference is an orphan. An orphan is evidence only, never authority: every reader ignores it and is never cleaned automatically.
  - The implementation cannot make multiple files commit atomically, so the plan does not promise that. Refusals detected before any write (no console, wrong or missing confirmation, agent runtime API, request validation, a blocker found at observation) leave no record.
  - **Before the CAS succeeds** (CAS conflict or refusal after records were written): the records are unreferenced orphans, and the state and effective owner are unchanged. A surviving process reports the orphan paths. A real crash may print nothing.
  - **After the CAS succeeds:** the transfer is committed. It is never reported as unchanged and never rolled back. A later failure or crash during marker/lease cleanup is resolved by re-reading the state and running the exact, replayable `recover-owner-cleanup`.
  - **Unexpected or ambiguous failure,** where it is unknown whether the CAS happened: report the publication status as unknown. Reconcile from durable state, by re-reading `owner_transfers` and the state SHA, before any retry or cleanup.
- **DEC-006 Signed path isolation.**
  - Signed enrollment, signatures, signed-path readers and messages are unchanged.
  - The `authority()` and `verify_signature()` consumers stay signed-only: owner retirement, B3 infrastructure evidence and B4 planner-window cessation. A local authority or `operator_cessation` is never eligible for them.
- **DEC-007 Legacy disposition.** An unrecoverable instance (unenrolled, indexed-return deadlock, invalid immutable history, or a retained bootstrap lock) gets an explicit **quarantine-and-successor** disposition:
  - Leave the legacy binding, state, evidence and worktree bytes untouched.
  - Start a successor workflow in a separate Git worktree and record a `legacy-disposition` evidence note.
  - Never report the legacy instance as repaired or completed. Moving a binding aside by hand remains non-canonical.

## Requirements

| ID | Source | Requirement | Acceptance (observable) |
|---|---|---|---|
| REQ-001 | R0 | Reuse the existing fixes: preseal validation (`tester_stage.py:795–827`), shared decision validation, the shared preparation parser and current-cycle `failures[]`. Do not reimplement them. | POST regression only. A B4 approval carrying `decision.plan_check` is refused at write time, the same way the reader refuses it. |
| REQ-002 | R1 | Startup without `KNOWLEDGE_CORE_RECOVERY_PUBLIC_KEY` is a supported default with no setup step. Guidance never requires provisioning. | Keyless bind returns `bound` and the binding has no key pin. A support task is admitted with no `recovery_authority`. A keyed bind without enrollment still refuses with the unchanged message. |
| REQ-003 | R2 | Ownership stays restricted to the exact owner. There is no rebind, timeout or PID-based release, and no transfer, except a committed REQ-006 transfer. | A foreign-session bind is refused with "never silently transfer ownership", and the message reports the requesting session SHA-256. An unenrolled instance reports `not_enrolled_quarantine` and cannot be recovered. |
| REQ-004 | R3 | Fresh keyless local-mode enrollment, per DEC-002, with an explicit recorded trust choice. | A local authority record is pinned with the original binding snapshot and the trust-choice pointer. Each of these is refused with the state bytes unchanged: retroactive, keyed, repeated or late enrollment; a missing or mismatched trust choice; a request that mixes a key and a mode. |
| REQ-005 | R3 | Local recovery is committed only through the operator console route, with a complete audit trail (DEC-004, DEC-005). | No console device, a wrong typed token, or the agent runtime API cannot commit: they are refused before any record is written, and the state bytes are unchanged. A successful commit retains both records with the operator fields. A commit-time CAS failure leaves only reported, unreferenced orphan records and the original effective owner. |
| REQ-006 | R3 | Transfer semantics are the same as the signed protocol except for the trust source. | See the outcome table below. |
| REQ-007 | R3 | Local and signed authority stay isolated, and B3/B4 stay unchanged (DEC-006). | A local authority, a local record or `operator_cessation` is refused by B3 infrastructure verification, planner-window cessation and the signed lineage. A key-pinned binding paired with a local authority is refused by every reader. |
| REQ-008 | R3, R8 | Version compatibility. New readers accept unprofiled, keyless, signed and local instances. Old readers fail closed on local-enrolled instances. Instances that are not enrolled see no new required field. | The baseline-commit readers (`0a99a90`) refuse a local-enrolled, transferred state: both the retired owner and the new owner are refused. The current r3 state still validates. |
| REQ-009 | R4 | The restricted PRE report grammar is documented. A refusal names the field path and the 1-based line in the original document, counting fence offsets, BOM, CRLF and preceding blocks. | The message is `PRE report <field_path> at line <N>: <reason>` for the first offending line in document order. |
| REQ-010 | R5 | Incident regression using the original pre-n4 bytes (SHA-256 `3b31b18fcdcf1cb6c351c3cb4a12047be408357640eee7086c208d1582129cd6`; line-ending equivalence only). | Close exits 1 with `runtime_updated: false`. The diagnostic follows REQ-009. State bytes, history, `agent_outputs` and artifact slots are unchanged, and no new seal or artifact snapshot is written. |
| REQ-011 | R6 | An evidence-preserving legacy and historical recovery protocol (DEC-007). Archived hashes are never silently repaired. | The runtime contract documents a disposition for each case: idle, claimed, indexed return, retained markers/locks, partial workspace, invalid historical decision, and unenrolled legacy. No tool rewrites or rehashes history. |
| REQ-012 | R7 | Concrete early-staging readiness: ordered retry-ID reservation or reapproval, with the existing retry policy and B3 budget unchanged. | A reserved retry ID is admitted in order. An unreserved retry, a writer retry, or any post-writer retry is refused with the reapproval message. B3 reservation behavior is unchanged. |
| REQ-013 | R8 | Rollout: readers ship first in the same change. Incompatible writers and sessions must be quiescent before local enrollment is used. Installed verification is a separate scope, and nothing activates automatically before that gate (DEC-002). B1–B4 flags stay `False`. | Release flags are unchanged. The release ledger lists local owner transfer as a separate scope with status NOT RUN. Guidance requires restarting sessions before enrollment and forbids automatic enrollment. |
| REQ-014 | policy | Capture the new durable behavior in v2 knowledge (pinned `auto`, missing registry → bootstrap). | Capability docs and the index are created as declared in the implementation plan. |

### REQ-006 outcome table (local mode)

| Observed condition | Outcome |
|---|---|
| Idle: no boundary, claim, lease or markers | Commit appends a transfer only. Workflow history is unchanged. The new owner is admitted. |
| Claimed, native status `unknown/admitted/started/completed/failed/aborted`, no indexed return, workspace equals the baseline (or a review boundary whose readiness is unchanged) | One CAS records the transfer plus an `interrupted` resolution (`operator_cessation`, B2 `not_delivered` where profiled). Exactly the recorded markers and lease are cleaned after the CAS. One slot attempt is consumed. No transition authority is granted. |
| Claimed mutation with a workspace delta | `recover` persists the declaration with the observed delta and exits 3 without a state change. The operator preserves the content, restores the exact baseline, then runs `commit`. Commit before restoration is refused. |
| Indexed ordinary return | Refused (`indexed_return_requires_ordinary_reconciliation`). The original session reconciles, or DEC-007 applies. |
| Known no-start (veto), retained publication lock, native-terminal parent/writer marker | Refused, with a hint to the existing `core-no-start`, `core-recover-lock`, `core-recover-parent` or `core-recover-writer` path. |
| Retained bootstrap lock, `plan_control_window`, `partial_recovery`, advisor checkpoint/enforce | Refused with a typed blocker. Planner-window cessation stays signed-only. |
| State changed between observation and commit, foreign marker, or retired identity reused as new owner | Refused. The state is not modified by recovery. Any record already written is reported as an unreferenced orphan, and the effective owner is unchanged. |
| After commit | The retired main session is refused task admission, mutating tools and bind. Its children lose their live parent. New boundaries carry `owner_epoch = len(owner_transfers)`. A crash during cleanup is replayable with `recover-owner-cleanup`. |

## Constraints and non-goals

- No random, ephemeral or agent-held keys, no signing service, no automatic takeover, and no cessation inferred from a timeout or a missing PID.
- No B1–B4 activation, no workflow topology change, no history rewrite, no synthetic completion, and no change to other-project or original archive instances.
- Do not reopen R0 fixes. Do not change the retry policy or B3 budgets.
- Do not change the binding, lease or lock of the current r3 instance. It stays keyless and unenrolled, and a lost owner there resumes the exact session or uses DEC-007. The cancelled r2 instance and its released binding stay untouched.
- Preserve `.omp/config.yml` and `.omp/extensions/jev/yarn.lock`.

## Operator action (honest minimum)

0. Local recovery is available only if the workflow was enrolled at its start with your recorded local-mode choice (DEC-002). Otherwise, resume the exact original session or use DEC-007.
1. Start a new OMP session in the worktree and call `knowledge_core_bind`. The refusal reports the session digest.
2. Stop the original main session, its children and any detached writers, and make sure they will not restart. The harness cannot verify this.
3. In your own terminal, run `python .agents/scripts/knowledge_operator_recovery.py recover --root . --workflow <id> --new-owner <digest>`. Review the summary and type the confirmations.
4. If the command reports a delta: preserve the content, restore the baseline, then run `commit`.
5. In the new session, `knowledge_core_bind` returns `already_bound`. Resume through the ordinary routes.

## Open questions

None blocking. The trust choice is settled (DEC-001). Host-enforced fencing is out of scope and not claimed.
