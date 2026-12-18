# Shared checkout and confirmed session takeover — implementation plan

Implements [spec](spec.md); writable scope in [tasks](tasks.md); checks in [verification plan](verification-plan.md). One coordinated Python/Node cutover: stop consulting checkout ownership, retain workflow authorization, and extend the existing retirement transaction rather than replacing binding bytes.

```json
{
 "planning_trace_version":1,
 "change_map":[
  {"id":"CHG-001","action":"modify","requirement_refs":["REQ-001","REQ-002"],"paths":[".agents/scripts/knowledge_worktree.py",".agents/scripts/knowledge_bootstrap.py",".agents/scripts/knowledge_activation.py",".agents/scripts/knowledge_runtime.py",".agents/scripts/knowledge_request_validation.py",".agents/scripts/workflow_definition.py",".agents/scripts/knowledge_indexed_hold.py",".agents/scripts/knowledge_return_correction.py",".agents/scripts/knowledge_transition.py"],"symbols":["fragment","propose","publish","verify_identity","recover_occupant"],"intent":"Retire checkout enrollment, scans, live identity gates, idle-stop lease checks and occupant cleanup including operation/phase registration; retain profile and workflow safety."},
  {"id":"CHG-002","action":"modify","requirement_refs":["REQ-002","REQ-003","REQ-004","REQ-007"],"paths":[".agents/scripts/knowledge-core-task-guard.mjs",".agents/scripts/advisor-session.mjs",".omp/extensions/advisor-reconciliation-gate.mjs"],"symbols":["correctionFor","selectedCorrectionFor","before","guardWrite","releaseSettled","release","authoritativeSettlement","bind","knowledge_core_bind"],"intent":"Use selected workflow and actual dispatch provenance, remove occupancy vetoes, and offer one main-only UI takeover before selection writes."},
  {"id":"CHG-003","action":"modify","requirement_refs":["REQ-002","REQ-003","REQ-004","REQ-005","REQ-006"],"paths":[".agents/scripts/knowledge_owner_recovery.py",".agents/scripts/knowledge_recovery_control.py",".agents/scripts/knowledge_recovery.py",".agents/scripts/knowledge_core.py",".agents/scripts/knowledge_provenance.py",".agents/scripts/knowledge_staging_schedule.py",".agents/scripts/knowledge_infrastructure_evidence.py",".agents/scripts/knowledge_return_rejection.py"],"symbols":["observe","publish","retirement","transfers","verify_abandoned","effective_owner","cleanup","recover_lock","retained_binding","recover_binding","closed","validate_partial","verify_historical_owner_epochs"],"intent":"Publish confirmed retirement with exact control recovery, late authority, interrupted delta and historical validation; separate live and retained evidence."},
  {"id":"CHG-004","action":"modify","requirement_refs":["REQ-001","REQ-002","REQ-003","REQ-004","REQ-005","REQ-006","REQ-007"],"paths":[".agents/orchestration/contracts/RUNTIME_APPENDIX_HARNESS.md",".agents/orchestration/contracts/RUNTIME_APPENDIX_RECOVERY.md",".agents/orchestration/contracts/ADVISOR_RECONCILIATION.md",".agents/orchestration/contracts/RUNTIME_CONTRACT.md",".agents/orchestration/contracts/RUNTIME_APPENDIX_S.md","docs/domain/harness/core-admission.md","docs/domain/harness/core-owner-recovery.md","docs/domain/harness/advisor-reconciliation.md","docs/domain/index.md"],"symbols":["Worktree and tool admission","Owner/session reconciliation","F03","admission refusal"],"intent":"Align contracts and indexed knowledge with shared checkout, confirmation, safety failures, historical replay and post-takeover evidence."},
  {"id":"CHG-005","action":"modify","requirement_refs":["REQ-007"],"paths":[".github/workflows/agent-contracts.yml"],"symbols":["windows-knowledge-publication"],"intent":"Replace removed occupant and identity canary names in commands and exact pass guards only; keep event split, pass counts, directory parity and native publication coverage."}
 ]
}
```

```yaml
preparation_targets: []
no_preparation_rationale: Existing bootstrap, bind, recovery and admission surfaces support behavior-first PRE without a new public entry point or scaffold.
```

```yaml
knowledge_bootstrap: false
knowledge_targets:
  - capability: harness.core-admission
    doc: docs/domain/harness/core-admission.md
    operation: update
    capture_class: new_behavior
    tasks: [TASK-002]
  - capability: harness.core-owner-recovery
    doc: docs/domain/harness/core-owner-recovery.md
    operation: update
    capture_class: new_behavior
    tasks: [TASK-002]
  - capability: harness.advisor-reconciliation
    doc: docs/domain/harness/advisor-reconciliation.md
    operation: update
    capture_class: new_behavior
    tasks: [TASK-002]
knowledge_registry_changes:
  - capability: harness.core-admission
    doc: docs/domain/harness/core-admission.md
    operation: extend_sources
    sources: [.agents/scripts/knowledge_indexed_hold.py]
    tasks: [TASK-002]
no_knowledge_rationale:
  - capability: harness.knowledge-intent-binding
    code: no_behavior_change
    capture_class: mechanical
    paths: [.agents/scripts/knowledge_activation.py]
    note: Removing occupant publication plumbing does not change intent approval or registry binding.
  - capability: unmapped
    code: no_capability
    capture_class: mechanical
    paths: [.github/workflows/agent-contracts.yml]
    note: The Windows selectors track renamed behavioral cases without changing CI policy.
```

## Implementation order and invariants

1. **Separate checkout from workflow.** Remove `require_no_retained_cancellation`, linked Git topology and foreign-state scans, enrollment and `recover-occupant` preview/publication. Drop every live `verify_identity` caller including core, owner/recovery, indexed hold and correction. No lease in new lock/idle or binding diagnostics; no occupant/identity in fresh admission observations or JS verification fingerprints. Remove only the worktree cache branch. Keep historical refusal shapes/codes, original state pins on replay, signed lease digest derivation and immutable replay without reading today's checkout files. `recover-lease` already checks committed history, not a current lease. Preserve `retain_exact`, `same_directory`, `require_parent_idle`, `publish_flex_native`, protected runtime paths, policy pins and S mixed-profile rejection. No change to profile enablement.
2. **Scope native admission.** Remove occupant-based `before`, `guardWrite`, release and advisor settlement branches. Keep exact terminal validation, publication locks, live markers, detached provenance and session conflicts for the affected workflow. Generalize `selectedCorrectionFor` beyond S: resolve from the selected parent or registered dispatch, match boundary, claim, admission, started child and ancestry; reject ambiguous or contradictory provenance, never choose a workflow by directory order or child name alone. Retain write limits and nested-execution prohibitions.
3. **Make the foreign bind path read-only until yes.** Preserve synchronous normal `bind` callers; give the async tool a read-only takeover assessment and await `ctx.ui.confirm` only for an eligible foreign effective owner. Do not catch arbitrary bind errors as a takeover request. Check `ctx.agent.kind`, `ctx.hasUI`, actual session-file realpath digest, current selection, original binding, verified transfer chain, policy, advisor mode, live state and cancellation first. Prompt: “Take over workflow <id>? Confirm the old session and all its children have stopped. Partial edits will be kept.” Only literal yes proceeds. No model argument, automatic retry, console dialogue, `reserveBinding`, evidence, cache/selection mutation or lock creation on refusal. Recheck signal, session, selection head and observed state/binding/owner/epoch after the await. Keep the `workflow_id`-only tool schema. Use the existing JS-to-Python bridge pattern for an internal confirmed operation, not a public force flag or ordinary `recover-owner` bypass.
4. **Recover retained controls before taking `state_lock`.** `runtime_state_publication.lock_path` derives `-core-update.lock` even for `bootstrap-publish`; `recover_lock` does not currently target `-bootstrap.lock`. Factor its observation and exact guarded removal for the two derived names only. Under the same workflow OS guard (`create=False` for retained controls), compare pre-confirmation identities; validate all present controls before deleting either. Require ignored regular untracked paths, canonical state and digest, structured record, guard/token, operation and exact bytes; separate bootstrap name requires `bootstrap-publish`. Persist diagnostic pointers, recompare before unlink, sync directory. No age/PID inference, unguarded unlink or recursive lock acquisition. Reacquire normal state lock with expected SHA and recheck all conditions; a replacement or concurrent publisher aborts. A recovered lock alone never authorizes takeover. Retain historical operation names only as needed to identify old structured locks.
5. **Commit one owner change.** Extend `observe`/`publish` with a bind-only variant. Preserve existing authority; if absent, snapshot original binding bytes and pin a tagged local bind authority with original owner, binding digest and confirmation provenance in the same state CAS. Preserve any original key pin, never imply a signature or relax existing local-console/signed authority validation. Retain exact pre-CAS state and a distinct `knowledge-core-bind-takeover/v1` retirement: workflow, authority, original binding digest, previous transfer, old/new owners, affirmative prompt and time, local assurance (not independently attested), state/history/boundary prefixes, intent, actual claim/lifecycle, markers, lock diagnostics and observed snapshot. Dispatch `retirement()` by record contract before authority mode; verify the complete chain in `transfers()` including mixed histories. Allow missing prior authority only on that first proven late pin. Pre-pin intent, staging amendments and boundary history without `owner_epoch` map to epoch zero only when proven in the exact pre-transfer snapshot with original owner; all new records require current epoch. Reject stale, reused retired, broken or reordered owners.
6. **Interrupt, never fabricate success.** For an exact outstanding mutation or review, retain its actual claim (including null for an armed but unclaimed boundary), lifecycle and revision. Allow null claim only for this proven unclaimed takeover, never invent a child or terminal. Verify native owner/stage, unchanged HEAD, review readiness, no conflicting holds or indexed return. Append one `interrupted` resolution linked by a distinct `takeover_cessation` pointer in both diagnostic and resolution. Extend `closed`, historical replay and cessation exclusivity accordingly; reject combinations with infrastructure absence, rejection, success or other cessation evidence. Preserve retry charges and S `not_delivered`; clear only consumed boundary, claim and obsolete readiness/completion. Idle transfer appends no boundary history.
7. **Carry the observed delta.** Reuse `partial_mutation` snapshot/diff rules, not its terminal-only entry or restore step. Under lock compare the original boundary baseline and current trusted-control snapshot, check exact sorted additions, changes and removals, and retain the `knowledge-core-partial-mutation/v1` pointer on both diagnostic and resolution for nonempty deltas. Validate via `validate_partial` and match the retirement snapshot. Consume an existing matching partial record without replacing history; preserve prior observations if the tree evolved and record the current delta separately. No pending restore flag, fake `restored_baseline`, or cancellation disposition. For sealed tester delivery retain revision and interruption reason, not acceptance. Leave source bytes untouched; the next authorized `core-prepare` captures the current tree without replacing the aggregate intent baseline. Include retained edits in impact assessment, not the next worker's authored delta. Out-of-scope drift still needs reconciliation.
8. **Finish or recover deterministically.** Validate candidate lineage and closed history, CAS state once, then remove only exact observed singular writer and parent markers in that order. Preserve immutable per-child writer reservations/terminals. On lost acknowledgement or cleanup failure, report committed identity and pending cleanup; resume only exact latest transfer at unchanged frontier via existing cleanup logic. Re-read effective owner before publishing selection and attaching. A retry by the new owner finishes outstanding cleanup/selection without another transfer. Old sessions and callbacks revalidate effective owner and epoch before mutation. Never clear an unrelated marker or release a binding to make progress.
9. **Publish together.** Update Harness opening, recovery F03 and holds, advisor line 11, runtime admission/ownership (including lines 813–832 and 919–925), S lease wording, bind description and capability records. Replace both Windows CI command selectors and literal pass guards with `test_knowledge_worktree.WorktreeLeaseTests.test_require_parent_idle_is_per_workflow` and `VP-024 guard admits legacy harness without checkout ownership`. Preserve all unrelated controls.

## Rollout and rollback

Quiesce incompatible sessions and reload the extension with matching Python readers; no destructive migration, checkout sweep or flag flip. Confirmed retirement is local testimony, not process fencing. A crash between control cleanup and CAS leaves the old owner authoritative; after CAS the new lineage is authoritative even if selection is missing. On regression stop new takeovers and keep compatible readers for transferred workflows; older binaries cannot safely resume a new record. Never undo a committed transfer by editing evidence or restoring a source tree.
