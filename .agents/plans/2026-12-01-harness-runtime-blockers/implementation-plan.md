# Harness runtime blockers — proposed implementation plan (revision 2)

Status: proposal pending user approval. Requirements: [spec.md](spec.md). Tasks: [tasks.md](tasks.md). Verification: [verification-plan.md](verification-plan.md). Nothing here is implemented or verified. Design-challenge findings are cited as F1–F9.

## Verified current state

- **B5:**
  - `knowledge_core.logical_slot` keeps the slot through BLOCKED resumes.
  - `prepare` checks attempts (`:454`) before predecessor, schedule and provenance checks (`:466-486`). It refuses an unreserved `attempt > 1` and any earlier ID after the writer (`:472-484`). The historical mirror is `knowledge_recovery.py:724-737`.
  - Transition publication needs a current return or a qualifying `recovery_resolution` (`knowledge_transition.py:344-366`).
  - Transition provenance is written on publication (`:546-548`).
- **B7:**
  - `guardWrite` resolves the owner before classifying the tool (guard `:632-646`). Identity is a digest of the canonical path, computed with `realpathSync` (`:19-31`).
  - The operator-recovery refusal scans `command`, `code`, `script` and `args` on every non-read tool (`:639-643`).
  - The extension calls the guard before every tool (`advisor-reconciliation-gate.mjs:131-133`).
- **B3:**
  - Whole-delta settlement is at `knowledge_core.py:827`; whole-tree aggregate reconciliation at `check_knowledge_targets.py:1950-1956`.
  - The binding pins the workspace realpath (`knowledge_lifecycle.py:54-58`).
  - Binding recovery recomputes its exact diagnostic, then unlinks under the state lock (`knowledge_recovery_control.py:148-183`).
- **Profiles:**
  - Bootstrap replay rebuilds its fragment from `core_contract_profile` (`knowledge_bootstrap.py:141-149`).
  - Provenance and history compare the raw `contract_profile` (`knowledge_provenance.py:58-77`, `knowledge_transition_history.py:67-68`).
  - Truthy B-family sites: `workflow_definition.py:80-90,99`, `knowledge_stage_evidence.py:886,943`, `knowledge_transition_history.py:75,103`.
- **B2:**
  - A failed tester close preseal returns before any state candidate (`tester_stage.py:793-825`), so the claim stays held and delivery stays unsealed.
  - The existing B2 `redeliver` corrects only an already sealed delivery, and only when it is mechanically equivalent (`knowledge_delivery_revision.py:242-295`). It is B2-gated and is not reused as-is.
  - The reusable pieces are profile-neutral: `knowledge_artifact_history.retain_bytes`, provenance `store`, the lifecycle chain helpers, and the read-only `knowledge_return_rejection.checker_classification`.
- **B4:**
  - Receipt validation compares against dispatch `agent_config.model` (`check_result_contract.py:504-509`).
  - `gate_paths_read` has no producer anywhere in `.agents/scripts` or `.omp/extensions`, and a list of paths alone yields `evidenced` (`:553-564`).
- **B1/B6/B8:** as cited in revision 1 and still valid: `check_knowledge_targets.py:1788-1790`; guard `:483-505`; guard `:33-38`.

## Decisions

**DEC-001 — Raw profile identity vs. capabilities (F1, REQ-011).**
- Add `HARNESS_CONTRACT_PROFILE = "knowledge-core/harness-v1"` and `HARNESS_ENROLLMENT_ENABLED = False`.
- `core_contract_profile` keeps returning the **raw** validated profile, including harness. Bootstrap replay, provenance, intent and history therefore keep comparing raw identity unchanged.
- Add `b_family_profile(knowledge)`, which returns the raw value only for B1–B4. Every truthy B-feature site uses it instead: `plan_check_contract`, `profile_history_required`, `require_profile_writer`, `knowledge_stage_evidence.py:886,943`, `knowledge_transition_history.py:75,103`.
- `harness_profile(knowledge)` selects B3/B5/B2-correction behavior.
- Python `core_contract_profile` and the JS `pinnedPolicy` allowlist accept the harness value. Planning-control and retry-policy fields stay forbidden.
- `fresh_core_profile` returns harness only when the switch is on, and raises if any B1–B4 writer switch is also on. Those switches are never changed.

**Operation matrix**

| Situation | New harness enrollment | Existing harness instance (idle / claimed / correction / terminal unreleased) | Readers, history, status, recovery, release |
|---|---|---|---|
| Switch on (released code) | allowed in a linked worktree | all operations | supported |
| Switch off, same or newer code (drain) | refused; fresh workflows are unprofiled | **all operations continue**, including prepare/arm/claim/resolve/commit, correction, refusal, transition, complete, release and occupant recovery | supported |
| Code reverted below the harness reader | n/a | unreadable: older readers reject the unknown profile and fail closed. Quarantine-and-successor in another worktree; the occupant stays only in that linked worktree and can be cleaned up once compatible code returns. | not promised |

**Rollback rule:** switch off and drain first. Downgrade code only after every harness instance is terminal and released. `require_profile_writer` never freezes an existing harness instance.

**DEC-002 — POST retry eligibility (REQ-001, F9).** Under harness only, the scheduled-retry rule also admits attempt 2 with an unreserved ID when all of these hold:
- the role is `tester` and the state is `TESTING`;
- a closed record exists whose dispatch is the designated writer, with outcome `accepted`;
- the existing predecessor checks pass.

The generic predecessor checks require the same slot, intent, role and state; a predecessor outcome that is not `accepted`; and attempts in `(1,2)`. The harness-only unreserved POST exception additionally requires a genuine failed ordinary return (outcome `failed` with return, acceptance, receipt and claim). Recovery outcomes such as `not_started`, `interrupted`, and `uncorrectable_return` do not satisfy REQ-001's genuine-return condition. The accepted designated writer must belong to the same intent and IMPLEMENTATION role/state. An absent or unsuccessful writer or a non-return predecessor is refused with `retry_not_eligible`. Pending is still allowed only for earlier IDs. The historical validator applies the same predicate and re-derives the logical slot from retained history, so restart or historical replay changes nothing.

**DEC-003 — Observation-bound admission refusal (REQ-002, F2).**
- `core-admission-refusal` (read-only) takes request `{dispatch, allowed_paths}` and returns `knowledge-core-admission-refusal/v1`, with:
  - the exact request pointer and dispatch pointer;
  - the state SHA-256, the history digest and the intent pointer;
  - the boundary_history tail;
  - an `observation` object, defined below;
  - the stable code and message.
- The `observation` object is canonical and digest-pinned. It contains:
  - whether outstanding or expected boundaries and a claim exist;
  - closed dispatch IDs;
  - result-index rows for the dispatch;
  - every evidence-dir record for the dispatch ID whose `contract` is a native or uncertainty type. These are classified by parsed `contract`, not by filename:
    - `knowledge-core-native-*` admission, start, terminal and veto records;
    - `knowledge-core-claim-rejection/v1` and `knowledge-core-lifecycle-rejection/v1`;
    - publication-rejected records;
    - partial or interrupted records.

    The refusal's own immutable records are excluded by exact contract **and** exact pointer: the `knowledge-core-admission-refusal/v1` proposal, its observation, and the ordinary decision. Other records of the refusal contract for the same dispatch, and unparseable files bound to the dispatch, count as uncertainty.
  - presence of `core-parent-live`, `core-delegated-writer-live` and `-bootstrap.lock`, plus the **external** publication lock status. The proposal is computed outside any lock, so a present `-core-update.lock` is recorded as foreign there.
  - orphan-arm evidence;
  - the identity-record and occupant SHA-256.
- **Validation.** Transition publication recomputes the observation inside its own `state_lock`. At that moment the current publisher's lock exists by construction: `runtime_state_publication.py:96-116` creates `-core-update.lock` with `{contract, state_name, expected_state_sha256, operation, boundary, guard_token, token}` before yielding.
  - **Own-lock exclusion.** The observer is passed the exact bytes this publisher wrote and the guard token it holds. It excludes that lock from both the uncertainty check and the observation comparison only when all of these hold:
    - the lock file bytes equal those bytes exactly;
    - its `operation` is `transition-publish`;
    - its `guard_token` equals the held guard.
  - **Foreign locks.** Any other lock is treated as uncertainty and refuses: different bytes, a stale `expected_state_sha256`, another operation or guard, a malformed lock, or a symlink. Lock checks elsewhere are unchanged.
  - **Required observation.** After the exclusion, the observation must equal the proposal's and must show no native, claim, admission, start, terminal, veto, orphan, interrupted, foreign lock or marker evidence. Only then is `prepare` rerun, and it must return the same code.
  - **Outcome.** Any uncertainty refuses, whichever error `prepare` raises, and the refusal names no-start/interrupted/partial recovery.
- **Eligible codes:** `slot_attempts_exhausted`, `retry_predecessor_invalid`, `retry_not_eligible`, `earlier_after_writer_deadline`, `schedule_order_violation`, `writer_role_invalid`, `scope_exceeds_approval`, `pending_schedule_missing`, `worktree_identity_mismatch`.
- **Eligible stages:** `PREPARE_CODEBASE`, `PRE_IMPLEMENT_TESTING`, `IMPLEMENTATION`, `TESTING`. The route is `knowledge_return_rejection.BLOCKED_EVENTS` with `verify_rejected_route`, and the blocker must already be recorded.
- **Provenance:** transition provenance retains the refusal and observation pointers. The historical reader checks four things:
  - the immutable pointer hashes;
  - that the state SHA, history digest and intent equal those at that history index;
  - that no closed boundary or lifecycle record for the dispatch ID exists at that point;
  - that the dispatch ID is never reused afterwards.

  It does not replay `prepare` and does not consult current Git.
- **CAS scope:** state CAS protects state bytes. The occupant, marker and lifecycle files are re-observed under the lock immediately before replacement. Drift from non-cooperating writers outside the lock is a stated cooperating-enforcement limit.

**DEC-004 — Missing pending schedule (REQ-002).** Harness only. Two checks:
- `activation-plan` adds the finding `staging_schedule_required` when all of these hold: v2 is enabled; the plan's `knowledge_targets` is nonempty; no `staging_ref` was supplied to scope-plan.
- In `prepare`, before arming, refuse with `pending_schedule_missing` when all of these hold:
  - the preflight reconcile outcome would be `pending`;
  - the dispatch is neither the writer nor in `before_writer_dispatch_ids`;
  - the state is not `IMPLEMENTATION` or `REMEDIATION`.

Unprofiled workflows keep the existing behavior.

**DEC-005 — Linked-worktree isolation and the crash protocol (REQ-004, F3, F6).**
- **Identity.** Identity is the realpath of `--show-toplevel`, `--absolute-git-dir` and `--git-common-dir`. It is valid only when the git dir differs from the common dir, that is, in a linked worktree. The main checkout is refused with `linked_worktree_required`.
- **Bootstrap order** (inside `bootstrap-publish`, under the existing `state_lock` on the workflow state, `knowledge_bootstrap.publish`):
  1. Verify the worktree is linked. Verify that no other nonterminal runtime state of any workflow kind exists in this runtime directory, other than this workflow's own pristine state.
  2. Write `<wf>-evidence/core-worktree-identity.json` no-clobber; identical bytes are accepted. The bytes are derived only from the Git paths.
  3. Create `.agents/orchestration/runtime/.knowledge-core-worktree-occupant.json` with `O_EXCL`, containing `{workflow_id, identity pointer}`. If it already exists, identical bytes mean continue. Anything else is refused, naming the occupant.
  4. CAS-replace the state with the fragment, which includes the `worktree_identity` pointer.
- **Crash states.** Bootstrap can run only on the pristine initial state (`verify_initial`), and steps 2–3 are exact-byte idempotent.
  - Crash after step 2 or step 3: rerun `bootstrap-publish` on the same pristine state and expected SHA. It completes with identical records.
  - A pristine W never resumed: W keeps the worktree. **Ordinary cancellation of a pristine, unbootstrapped state is not supported.** `candidate()` and transition publication require an initialized policy. The plan relies on neither cancellation nor occupant removal here. The supported outcomes are to resume W by rerunning bootstrap, or to use a different linked worktree for a successor workflow.
  - Nothing deletes W's state, identity or occupant, and there is no timeout takeover.
- **Rechecks.** Bind, `prepare` (before the baseline) and settlement recheck the identity record against the current identity and the occupant bytes. A mismatch gives `worktree_identity_mismatch`.
- **Release.**
  1. JS `release` stores one immutable `binding-recovery` diagnostic that includes `occupant: {ref, sha256} | null`.
  2. `recover_binding`, under the state lock, compares the recomputed diagnostic to the persisted one. The single permitted difference is a current occupant that is **absent** while the persisted occupant pointer is non-null; that means the expected occupant was already removed.
  3. If the occupant is present with bytes equal to the pointer, it is unlinked. If it is present with different bytes, the operation is refused with `occupant_replaced` and nothing is deleted.
  4. The binding is unlinked. If the binding is already absent while the persisted pointer exists, the result is the idempotent `binding_already_recovered`.
  5. Replaying the same diagnostic pointer works across restart and while the switch is off.
- **`core-recover-occupant`** (read-only proposal plus guarded publish under the occupant-named workflow's `state_lock`). It applies only when the occupant names a workflow W whose state is terminal (`COMPLETED`/`CANCELLED`/`DEFERRED`) and has no retained binding, for example after a pre-identity-release crash.
  - It records an immutable diagnostic `{occupant ref and sha256, W state sha256, identity pointer}`.
  - It unlinks the occupant only when the current bytes exactly match the diagnostic.
  - If the occupant is absent and the diagnostic still matches W's state and identity, the result is a no-op `occupant_already_recovered`. A different occupant is refused with `occupant_replaced`.
  - A nonterminal or pristine W is refused, with the resume-or-successor guidance above. There is no timeout or PID takeover.
- **Guard.** In an occupied worktree, non-owner sessions keep read tools and `thinker`/`uiux_designer` tasks. Native write/edit and other task roles are refused with "use a separate linked worktree". The owner may run those read-only roles while a boundary is armed, without consuming its claim.
- **Known contamination.** Known contamination is a byte change against a pinned capture (refusal observation, correction baseline, settlement delta) or a blocked foreign write. It is refused, foreign bytes are preserved, and the existing partial or quarantine-successor routes are named. Arbitrary same-file edits made outside guarded tools are not attributable.

**DEC-006 — Lazy identity with the canonical-path assurance kept (REQ-003, F4).**
- Read tools pass without identity. For every other tool, if any of `command`, `code`, `script` or `args` matches the operator-recovery pattern, identity is resolved. The call is refused when the session is selected or its identity is unavailable. The prohibition stays on every executor surface.
- Write/edit resolves identity. When identity is unavailable:
  - write/edit to protected runtime paths of any live candidate workflow is refused;
  - any write/edit in an occupied worktree is refused.
- At bind, the in-memory selection also records the raw session path string. If that path later fails to resolve, non-read-only tasks are refused as "selected session identity unavailable".
- After a guard restart the in-memory selection is gone. The session is unselected until it rebinds; rebinding needs the file. Marked tasks, bind, release and lifecycle stay fail-closed.
- Restoring the same canonical path restores normal operation. A different source path or a retargeted symlink yields a different digest, which is a different session.
- Appends and same-path content rewrites keep the existing path identity. That is a stated limit, not a guarantee.

**DEC-007 — Exact lifecycle replay (REQ-009).**
- **Started:** if a started record exists, its bytes are compared with the would-be record first. Identical bytes are a no-op, even after terminal or settlement, with no parent-marker recreation and no diagnostic. Any difference (child, session, admission) is refused with a diagnostic. With no started record but an existing terminal record, the existing terminal-before-start refusal applies.
- **Terminal:** an identical terminal record is a no-op before the claim check. A different status or child is refused with a diagnostic.

**DEC-008 — Exact path and report semantics (REQ-005, REQ-006).** Applies to all profiles; strings are never trimmed.
- **Impact paths.** In `impact_handoff_normalization.path_identity`, `exact_paths` and the CLI `--changed-file` handling in `build_test_execution_plan.build`, C0 control characters and DEL are refused with `<field>[<index>]: control character U+XXXX`. The field is `impact_handoff.changed_files`, `changed_paths` or `--changed-file`.
- **Final report refs.** In `knowledge_stage_evidence.verify_final_report`, `failures[*].file_refs`, `artifact_refs` and `stack_trace_ref` are checked before `evidence_bytes`:
  - A control character is refused with the same format, with field `test_report.failures[<i>].<key>[<j>]`.
  - A value matching `^(.+):\d+(?::\d+)?$` whose full value does not exist but whose prefix is an existing regular file is refused as a line suffix. The message says to cite lines in `probable_cause` or `log_excerpt`.
  - Otherwise the existing exact-path checks apply.
- **Unchanged checks.** Traversal, absolute, case-alias and symlink checks stay as they are.
- **PRE reasons.** In `verify_pre_report`, a `not_executed` row checks the raw `reason` before `yaml_scalar`. If the reason is missing, or blank after scalar parsing, it is refused with `PRE report pre_test_report.observations[<i>].reason: not_executed requires a stated readiness exception reason`. This message has no line number; grammar errors keep `at line N`.
- **CR producer.** Not traced, and unchanged.

**DEC-009 — Trusted receipt evidence path (REQ-007, F5).**
- **Producer.** The new orchestrator-run `.agents/scripts/capture_context_observation.py` takes `--root --workflow-id --boundary <pointer> --session-file <path> --output <ref>`.
  1. It reads the boundary's immutable native `started` and `terminal` lifecycle records.
  2. It requires `sha256(realpath(session-file))` to equal their `session_sha256`, and the child ID to match.
  3. It parses the native session JSONL. The shape is confirmed in `native-context-schema-2d0154176472.json` (sha256 `2d015417…627a02`). Envelope `type`, `id`, `parentId` and `timestamp` are read on every record. Two record kinds carry the evidence:
     - assistant messages with `provider`, `model` and `content[{type: toolCall, id, name, arguments}]`;
     - `toolResult` messages with `toolCallId`, `toolName` and `isError`.
  4. **Lineage.** Starting from the last record, follow `parentId` to the root and use only that branch. A branch fork after the first toolCall is reported as `not_verified: ambiguous_lineage` unless the fork's abandoned side contains no toolCall.
  5. **Event identity.** Each call's identity is its toolCall `id` plus its compound position `(record_ordinal, content_part_index)`. Position is identity, not chronology: several calls in one assistant record are a single batch with no internal order.
  6. **Completion.** A gate read counts only when its matching `toolResult` (same `toolCallId`) has `isError: false`, and that result record comes before the assistant record containing the first task action of the same epoch. Failed or missing results never count. A gate read batched in the same assistant record as a task action, or completing after it, is `gate_read_after_work`.
  7. **Model epochs.** An epoch begins at the session's initial model and at each `model_change`, using the `resolvedModelIsFallback` and `fallback{from,trigger,reason}` fields. Assistant `provider` and `model` must match the epoch model, otherwise `not_verified: model_mismatch`. Every epoch containing a task action must contain a completed read of the gate that is selected for that epoch's model before that epoch's first task action. A gate read in an earlier epoch satisfies a later epoch only if the selected gate path is identical.
  8. **Output.** Emit `knowledge-core-context-observation/v1` with:
     - dispatch, boundary and lifecycle pointers, and the session digest;
     - the configured model;
     - `epochs[{model, start, fallback, selected_gate, gate_read_call, gate_read_result, first_task_action, verdict}]`;
     - `final_actual_model`, `fallback_chain`, and `first_invalid_epoch` (null or an index).
  9. **Task action.** A task action is any toolCall other than `read`, `grep`, `glob` or `find` of gate candidates, `.omp/AGENTS.md`, `.agents/agent_instructions/**`, `.agents/skills/**` or `skill://`.
  10. **Not verified.** Malformed JSON, duplicate call IDs, an unmatched result, or a missing model make the observation `not_verified` with a reason.
- **Validator.** `check_result_contract.py` accepts `--context-observation <file>` and checks it against the dispatch record and receipt. The receipt's `resolved_model` and `authoritative_gate` must equal the final epoch's model and selected gate. A configured/actual difference is reported as `model_fallback`, citing the native fallback chain. An unknown model is `not_verified`.
  - Receipt gate does not match the final selected gate: `gate_selection_mismatch`, `not_verified`.
  - Any epoch with a late, batched, failed or missing gate read: `gate_read_after_work`, `violated`, citing `first_invalid_epoch`. A later successful revalidation never erases an earlier invalid epoch.
  - Every epoch valid: `gate_performed` is `evidenced`.
  - Boundary-evidence ordinals or `gate_paths_read` supplied by the child or caller never produce `evidenced`. Legacy output reports them as `unverified_claim`/`not_verified` and stays informational, with unchanged exit codes for legacy and undeclared dispatches.
- **Policy declaration.** Harness dispatch records must carry `receipt_policy: "model-gate/v1"` and `agent_config`. `knowledge_core.dispatch_identity` refuses a harness dispatch without them, so the producer obligation is enforced, not optional.
- **Independent acceptance.** Harness `core-resolve` and the correction flow require a context-observation pointer whose checker verdict is `evidenced`. Anything else is a non-success:
  - preflight failures are not correctable (DEC-013);
  - a certain, completed native child with an invalid preflight resolves `uncorrectable_return`;
  - an unavailable transcript resolves `interrupted` only where existing recovery permits it; otherwise the boundary is retained.

  Declared dispatches never downgrade to legacy.
- **Acceptance evidence.** `native-context-schema-2d0154176472.json` records this planner session's facts:
  - epoch 0 is `openai-codex/gpt-6-astra`; the `.codex/AGENTS.md` read is call ordinal 27, with a successful result at ordinal 34;
  - the original `spec.md` write is at ordinal 196, under a valid epoch;
  - the fallback `model_change` to `anthropic/claude-opus-5-5` is at ordinal 199 (06:50:14.747Z, `usage_limit_reached`);
  - writes of implementation-plan, tasks and verification-plan are at ordinals 299, 314 and 317, with no Claude gate read yet;
  - the `.claude/CLAUDE.md` call is at ordinal 328, with its result at ordinal 330.

  The expected verdict is that epoch 1 is the first invalid epoch, so the run is `violated`, even though later writes after ordinal 330 are valid. After approval, the tester generates the sanitized fixture from the source session path recorded in that evidence. Metadata only, and the original is never modified.

**DEC-010 — B1 conflict (REQ-008).** In `check_knowledge_targets.py`, the initial-bind refusal at `:1788-1790` keeps code `registry_conflict` and exit 1, and adds structured fields:
- `expected_registry_digest`: the pinned `initial_registry_digest`, which is null for a missing pin;
- `expected_registry_status`;
- `observed_registry_digest` and `observed_registry_status`;
- `policy_snapshot`: a `{ref, sha256}` pointer;
- `path`: `docs/domain/index.md`;
- `recovery`: `successor_reapproval`, meaning a new workflow ID in an authorized linked worktree, with fresh bootstrap, plan check and approval.

No intent is written. The pinned snapshot is never rewritten, re-pinned or deleted.

**DEC-011 — B8 (REQ-010).** No production change, unchanged.

**DEC-012 — Rollout and rollback (REQ-011, REQ-013).** The R0 code stage is not the effective fix for B3/B5/REQ-012: those take effect only after R1 = TASK-013 and R2 = TASK-017, each separately approved. The spec's effective-vs-staged table is the reporting source.
- R0: land readers, producer and diagnostics with enrollment off, and restart all OMP sessions.
- R1: disposable installed native acceptance with enrollment enabled only in a disposable clone, using linked worktrees.
- R2: separate release approval, a one-line enrollment switch change, and a restart.
- Rollback: switch off and drain (DEC-001 matrix). Downgrade code only after harness instances are terminal and released. Never delete identity, occupant, lifecycle, refusal, correction or observation records automatically.

Unchanged throughout: the state models, workflow definition 6, runtime schema version 1, and the B1–B4 switches.

**DEC-013 — Bounded same-instance correction (REQ-012, F8, user decision).** Harness only. This is a new profile-neutral module. It does not enable B2 indexing, delivery revisions or the rejected-return contract.

**Eligibility** (proposal `core-correction-prepare`, read-only). All of the following must hold:
- an active boundary and claim exist;
- the native lifecycle chain for that claim is complete with terminal status `completed`; `failed`/`aborted` are uncertain for authorship;
- the original return or report bytes are still present and their hashes are pinned;
- no result-index row, sealed delivery or `delivered_report` exists for the dispatch;
- the workspace delta since the boundary baseline is within the allowed paths and unchanged from a capture taken at proposal time;
- the failure class is correctable:
  1. **Serialization and identity.** A result-contract `schema_invalid` or report-projection field error whose fix only re-serializes values already present. Required identity fields may be filled from native or dispatch sources: dispatch ID, cycle token, refs.
  2. **Report grammar.** A canonical report grammar refusal, including a PRE preseal grammar failure with the claim held.
  3. **Format, reason and refs.** Covers an evidence-ref formatting refusal (control character, line suffix) and a missing `not_executed` reason.
     - A ref may be respelled only to the exact path the proposal pinned. For each malformed ref, the proposal records the existing regular file obtained by stripping only the refused suffix or control characters, together with its sha256. That file must also be part of the original return's evidence or dependency set.
     - At resolve, the corrected ref must equal the pinned path, and that file's bytes must still match the pinned digest.
     - Any other file, digest or new evidence is refused with `correction_changes_fact`.
     - The invalid spelling is never treated as a measured fact.
     - A missing reason may be supplied only when it is stated verbatim in the original return, report or its pinned evidence.

  **Factual invariant.** The correction must leave all of these semantically equal to the original's recoverable projection, compared field by field:
  - status and conclusion;
  - per-case `result`/`observation`;
  - selected obligation and case IDs;
  - failure classifications;
  - measured outputs and evidence-ref digests;
  - `expected_result` references.

  If the original projection cannot be recovered from the pinned bytes, the case is ineligible. A changed fact is refused with `correction_changes_fact`, for example failed or blocked turned into passed, or an added case or evidence.

**Ineligible** (no correction): identity mismatch; receipt or context-observation findings (preflight cannot be retroactively performed); boundary violation; delta mismatch; dependency or plan drift; lifecycle conflict; an indexed, sealed or delivered return; no native terminal.

**Mechanism:**
1. The proposal retains the original raw bytes with `retain_bytes` and builds `knowledge-core-correction-boundary/v1`. It contains:
   - parent boundary and claim pointers;
   - correction index `n`, equal to the number of lineage entries plus 1;
   - original snapshot pointers and the pinned ref repairs;
   - the failure diagnostic;
   - `allowed_paths`, limited to the canonical artifacts of that role and phase:
     - PRE: `pre-test-report.md` plus `base_spec_test_manifest`;
     - TESTING: `test-report.json`;
     - ordinary returns: the result file only;
   - a baseline captured now.

   The factual comparison always uses the **parent's pinned original snapshot**, never an earlier failed correction.
2. **Reservation and charge.** `correction-arm` is published by CAS and, atomically:
   - sets `k.correction_boundary`;
   - appends `{index n, boundary pointer, resolution: null}` to `k.correction_lineage[dispatch_id]`.

   That append is the single charge for index `n`.
   - Arming is refused when `len(lineage) >= HARNESS_CORRECTION_LIMIT`, when a correction boundary is outstanding, or when the last entry's resolution is null.
   - An exact replay of the same arm request after commit is a byte-level no-op. No other path decrements the charge.
3. The guard admits exactly one main task of the same role, carrying the line `KNOWLEDGE_CORE_CORRECTION <dispatch_id> <n> <correction_boundary_sha256>`. The dispatch record ID is `<dispatch_id>-c<n>`. The guard publishes `correction-claim` and writes lifecycle records under the correction-boundary SHA using the existing writer.
   - **Permitted:** mandatory gate, intake and skill reads; reads of the original snapshots and pinned evidence; writes only to the allowed artifacts.
   - **Forbidden:** tests, builds, shell or code execution, and source edits.
   - **Enforcement:** the context observation classifies every non-read toolCall other than `write`/`edit` of an allowed artifact as `correction_execution_forbidden`. The delta check refuses any other path.
4. **Settlement.** `core-correction-resolve` is read-only, then writes an immutable proposal. It produces `knowledge-core-correction/v1` with exactly one outcome:
   - **`corrected`.** Requires a complete lifecycle with native terminal `completed`. The delta since the correction baseline must lie within the allowed paths, and the remaining workspace must be unchanged. The corrected return must pass the checker and the factual invariant, including the ref pins. The correction child's context observation must be `evidenced`. A tester report must also pass `validate_tester_delivery` under the same cycle token.
   - **`correction_failed`** (certain non-success). Requires a complete lifecycle with native terminal `completed`, `failed` or `aborted`. The delta must lie within the allowed paths and the remaining workspace must be unchanged, so the child's possible writes are bounded to the allowed artifacts. Covers any of: the output fails the checker or factual invariant; the observation is not `evidenced`; forbidden execution was observed; the native status is `failed`/`aborted`. Retains the corrected-attempt bytes snapshot and the diagnostic.
   - **`correction_not_started`.** Requires an exact native pre-start veto, or a claim-less no-start, under the existing no-start rules (`knowledge_recovery.no_start` semantics applied to the correction boundary). The delta since the correction baseline must be empty.
   - **Otherwise the case stays held:** no settlement and no commit, with `correction_boundary` retained. This covers admitted or started without a terminal, a lifecycle conflict, a delta outside the allowed paths, or a changed remaining workspace. Only the existing parent-boundary recovery routes (interrupted, partial, quarantine-successor) apply. Tester close, a further correction-arm and `core-uncorrectable` are all refused while the case is held.
5. **`correction-commit`** (CAS). It requires the settled resolution for the current `correction_boundary`. It then sets that lineage entry's `resolution` pointer and clears `correction_boundary`. An exact replay of the same commit is a no-op, and a different resolution for a settled index is refused.
   - `corrected`: the ordinary flow resumes for the **same** boundary, claim, attempt and slot (tester close, ordinary index, `core-resolve`). The resolution carries `correction_lineage`.
   - `correction_failed` or `correction_not_started`: a next correction may be armed only if budget remains. The canonical artifact may contain the failed correction's bytes. The next correction overwrites only the allowed artifacts, and its baseline is captured at its own proposal. The orchestrator never rolls back or edits files.
   - A failed correction never produces a successful ordinary return, and it never fabricates a terminal.

**Bound:** `HARNESS_CORRECTION_LIMIT = 2` charged indices per parent boundary attempt. The count is the length of the immutable lineage. It is never reset by BLOCKED, resume, restart, replay or a failed or not-started outcome.

**Exhaustion, or certain ineligibility after a completed native child:** `core-uncorrectable` records `knowledge-core-resolution/v1` with outcome `uncorrectable_return`. It includes the pinned original bytes, the full correction lineage with every settled resolution, the delta and the reason. It requires that no correction is outstanding or held. It consumes the parent attempt. The harness `recovery_resolution` branch accepts it only for the stage BLOCKED edge, with a recorded blocker.

**Uncertainty** of the parent itself (no terminal, lifecycle conflict, drift): the parent boundary is retained and existing recovery routes apply.

## Change map

| ID | Target / symbols | Action and intended outcome | REQ |
|---|---|---|---|
| CHG-001 | `.agents/scripts/workflow_definition.py`: `HARNESS_CONTRACT_PROFILE`, `HARNESS_ENROLLMENT_ENABLED`, `harness_profile`, `b_family_profile`, `core_contract_profile`, `plan_check_contract`, `profile_history_required`, `fresh_core_profile`, `require_profile_writer` | modify per DEC-001 | REQ-011 |
| CHG-002 | `.agents/scripts/knowledge-core-task-guard.mjs`: `pinnedPolicy`, `selectedOwner`, `guardWrite`, `before`, `bind`, `release`, `lifecycle` | modify per DEC-001/005/006/007/013; protect the occupant and correction records | REQ-003,004,009,011,012 |
| CHG-003 | `.agents/scripts/knowledge_worktree.py` | add linked identity and occupant create/verify/remove plus `recover_occupant` proposal | REQ-004 |
| CHG-004 | `.agents/scripts/knowledge_bootstrap.py`: `fragment`, `propose`, `publish` | modify per DEC-001/005 (raw profile replay, ordered bootstrap) | REQ-004,011 |
| CHG-005 | `.agents/scripts/knowledge_core.py`: `dispatch_identity`, `prepare`, resolve/settlement | modify per DEC-002/003/004/005/009/013 | REQ-001,002,004,007,012 |
| CHG-006 | `.agents/scripts/knowledge_recovery.py`: historical slot validator, `admission_refusal` | modify per DEC-002/003 | REQ-001,002 |
| CHG-007 | `.agents/scripts/knowledge_runtime.py`, `.agents/scripts/knowledge_request_validation.py` | route and validate `core-admission-refusal`, `core-correction-prepare`, `core-correction-resolve`, `core-uncorrectable`, `core-recover-occupant` | REQ-002,004,012 |
| CHG-008 | `.agents/scripts/knowledge_transition.py` | blocker preflight; observation-bound refusal branch; harness `uncorrectable_return` recovery branch | REQ-002,006,012 |
| CHG-009 | `.agents/scripts/knowledge_transition_history.py` | lineage validation of refusal and uncorrectable decisions; `b_family_profile` sites | REQ-002,011,012 |
| CHG-010 | `.agents/scripts/knowledge_recovery_control.py`: `retained_binding`, `recover_binding` | occupant-aware exact release per DEC-005 | REQ-004 |
| CHG-011 | `.agents/scripts/knowledge_activation.py`: `plan_check`, `bind_checked`, `_publish_update` | DEC-004 finding; bind identity; publish ops `correction-arm`, `correction-claim`, `correction-commit`, `uncorrectable`, `recover-occupant` | REQ-002,004,012 |
| CHG-012 | `.agents/scripts/check_knowledge_targets.py` | DEC-010 | REQ-008 |
| CHG-013 | `.agents/scripts/knowledge_stage_evidence.py` | DEC-008; `b_family_profile` at `:886,943` | REQ-005,006,011 |
| CHG-014 | `.agents/scripts/impact_handoff_normalization.py`, `.agents/scripts/build_test_execution_plan.py` | DEC-008 | REQ-006 |
| CHG-015 | `.agents/scripts/check_result_contract.py`: `dispatch_problems`, `receipt_findings`, `boundary_outcome`, CLI `--context-observation` | DEC-009 validator | REQ-007 |
| CHG-016 | `.agents/orchestration/contracts/{RUNTIME,DISPATCH,RESULT,TESTING}_CONTRACT.md` | normative text for DEC-001–013, the operation matrix and the capture procedure. The shared-worktree paragraph is superseded only for harness instances. | all |
| CHG-017 | `docs/domain/index.md`, three new harness docs, `tester-report-validation.md` | per declaration | all |
| CHG-018 | `.github/workflows/agent-contracts.yml` | add the new focused invocations | REQ-011 |
| CHG-019 | `.agents/scripts/knowledge_return_correction.py` (create) | DEC-013 proposal, resolve, uncorrectable and lineage reader | REQ-012 |
| CHG-020 | `.agents/scripts/capture_context_observation.py` (create) | DEC-009 producer | REQ-007 |
| CHG-021 | `.agents/scripts/tester_stage.py`: `close` | refuse while `correction_boundary` is outstanding; after commit, close the corrected report with the same cycle | REQ-012 |

Test artifacts are tester-owned; see the verification plan.

## Ordering and invariants

- CHG-001 → CHG-003/004/010 → CHG-005/011 and CHG-002 → CHG-006–009 → CHG-019/021 → CHG-020/015 (independent of B5) → CHG-012–014 (independent) → CHG-016–018.
- Never fabricate a return, report, lifecycle, resolution, ordinal or approval. Never reset a counter, mutate an immutable record, delete foreign bytes or remove a non-matching occupant.
- Every refusal names the next supported route.

```yaml
preparation_targets: []
no_preparation_rationale: PRE drives behavior through existing public seams (knowledge_runtime.py phases, activation-publish operations, check_result_contract CLI, exported guard functions, the extension tool_call handler) and records planned-missing readiness for absent phases; no neutral scaffold is needed (F7).
```

## Knowledge declaration

```yaml
knowledge_bootstrap: false
knowledge_targets:
  - capability: harness.core-admission
    doc: docs/domain/harness/core-admission.md
    operation: create
    capture_class: new_capability
    tasks: [TASK-011]
  - capability: harness.knowledge-intent-binding
    doc: docs/domain/harness/knowledge-intent-binding.md
    operation: create
    capture_class: new_capability
    tasks: [TASK-011]
  - capability: harness.result-contract-evidence
    doc: docs/domain/harness/result-contract-evidence.md
    operation: create
    capture_class: new_capability
    tasks: [TASK-011]
  - capability: harness.tester-report-validation
    doc: docs/domain/harness/tester-report-validation.md
    operation: update
    capture_class: new_behavior
    tasks: [TASK-011]
knowledge_registry_changes:
  - capability: harness.core-admission
    doc: docs/domain/harness/core-admission.md
    operation: register
    sources: [.agents/scripts/workflow_definition.py, .agents/scripts/knowledge_worktree.py, .agents/scripts/knowledge_bootstrap.py, .agents/scripts/knowledge_recovery_control.py, .agents/scripts/knowledge_runtime.py, .agents/scripts/knowledge_transition.py, .agents/scripts/knowledge_transition_history.py, .agents/scripts/knowledge_core.py, .agents/scripts/knowledge-core-task-guard.mjs, .agents/scripts/knowledge_recovery.py, .agents/scripts/knowledge_return_correction.py, .agents/scripts/tester_stage.py, .agents/tests/test_knowledge_candidate_integration.py, .agents/tests/test_knowledge_core_task_guard.mjs, .agents/tests/test_advisor_reconciliation_stage3.mjs, .agents/tests/test_knowledge_worktree.py, .agents/tests/test_knowledge_bootstrap.py, .agents/tests/test_tester_stage.py]
    tasks: [TASK-011]
  - capability: harness.knowledge-intent-binding
    doc: docs/domain/harness/knowledge-intent-binding.md
    operation: register
    sources: [.agents/scripts/check_knowledge_targets.py, .agents/scripts/knowledge_activation.py, .agents/tests/test_check_knowledge_targets.py]
    tasks: [TASK-011]
  - capability: harness.result-contract-evidence
    doc: docs/domain/harness/result-contract-evidence.md
    operation: register
    sources: [.agents/scripts/check_result_contract.py, .agents/scripts/capture_context_observation.py, .agents/scripts/impact_handoff_normalization.py, .agents/scripts/build_test_execution_plan.py, .agents/tests/test_check_result_contract.py, .agents/tests/test_capture_context_observation.py, .agents/tests/fixtures/context_observation/**, .agents/tests/test_build_test_execution_plan.py]
    tasks: [TASK-011]
  - capability: harness.tester-report-validation
    doc: docs/domain/harness/tester-report-validation.md
    operation: extend_sources
    sources: [.agents/tests/test_knowledge_activation.py]
    tasks: [TASK-011]
no_knowledge_rationale:
  - capability: harness.core-owner-recovery
    code: docs_still_accurate
    capture_class: new_behavior
    paths: [.agents/scripts/knowledge-core-task-guard.mjs, .agents/scripts/knowledge_core.py, .agents/scripts/knowledge_recovery.py, .agents/scripts/knowledge_request_validation.py]
    note: Owner enrollment, transfer and recovery rules are unchanged; new admission and correction behavior is captured in harness.core-admission.
  - capability: unmapped
    code: no_capability
    capture_class: non_capability
    paths: [.agents/orchestration/contracts/DISPATCH_CONTRACT.md, .agents/orchestration/contracts/RESULT_CONTRACT.md, .agents/orchestration/contracts/RUNTIME_CONTRACT.md, .agents/orchestration/contracts/TESTING_CONTRACT.md]
    note: Normative orchestration contract text references behavior captured by the harness capability docs.
  - capability: unmapped
    code: no_capability
    capture_class: mechanical
    paths: [.github/workflows/agent-contracts.yml]
    note: CI only invokes the new focused checks.
```

## Handoff constraints

- Persistent doc, index, contract, CI and source writes belong to the approved implementer; tests and fixtures belong to the tester. This dispatch writes none of them.
- Before scope-plan, the parent must provide a staging schedule whose earlier IDs cover every PRE dispatch and reserved PRE retry. The PREPARE stage is gone because preparation is empty. This workflow is unprofiled: its own POST retries need reapproval, and it has no correction path.
- After approval, the tester generates the sanitized metadata-only fixture from the source session path in `native-context-schema-2d0154176472.json`. That evidence is supporting planner-session metadata. It is not a core lifecycle record or installed attestation. Nobody copies the original before approval, and the original is never modified.
