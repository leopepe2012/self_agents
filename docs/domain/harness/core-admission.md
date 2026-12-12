# Core admission

## Purpose

Keep bounded core work progressing or return an honest BLOCKED outcome without fabricating a result, resetting an attempt or weakening native lifecycle evidence.

## Business rules and invariants

- `knowledge-core/harness-v1` is a raw profile identity, not a B1–B4 capability alias. Fresh/default enrollment remains off. Existing pinned harness instances remain operable with the enrollment switch off; B-family writer switches are unchanged.
- Enrollment requires a separate linked Git worktree. Identity pins the real worktree, git-dir and common-dir paths. A no-clobber occupant reserves this worktree for one workflow. Other nonterminal runtime states prevent enrollment, regardless of workflow kind.
- Bootstrap crash after identity or occupant publication is resumed only by the same pristine workflow with identical bytes. A pristine reservation has no cancellation or timeout takeover; resume bootstrap or start a successor in another worktree.
- Prepare, bind and settlement recheck identity and occupant. Non-owner sessions retain read tools and thinker/UIUX tasks; writes and other task roles require a separate linked worktree. Session identity is the canonical session-file path digest, not its contents.
- Harness POST attempt 2 may use an unreserved tester dispatch ID only in TESTING after the designated writer succeeded and the existing predecessor checks pass. It retains the slot, attempt budget and testing cycle; POST never settles pending knowledge.
- Admission failure is not no-start proof. An observation-bound refusal requires an eligible stage/code and no uncertain claim, native lifecycle, marker, orphan-arm or foreign publication lock. Transition publication re-observes under its own CAS lock, excluding only its exact lock bytes and guard. The blocker must already exist.
- Exact native started/terminal replay is a no-op before current-claim checks, even after settlement. Conflicting replay refuses without replacing the originals or recreating live markers.
- A completed native return may receive at most two charged mechanical corrections per parent attempt. Arm appends the immutable lineage charge; restart, BLOCKED, failed/no-start correction and replay never reset it. One same-role task carries `KNOWLEDGE_CORE_CORRECTION <parent_dispatch_id> <index> <boundary_sha256>` and dispatch ID `<parent_dispatch_id>-c<index>`.
- Corrections may read and write only the canonical return/report artifacts; no tests, builds, shell/code execution or source edits. The parent original snapshot, per-case outcomes, classifications, selected IDs, measurements and evidence identities remain fixed. Malformed refs can only become the proposal-pinned exact path/digest; missing reasons must already occur verbatim in original evidence.
- Completed bounded correction settles `corrected` or `correction_failed`; exact pre-start veto or claim-less empty-delta no-start settles `correction_not_started`. Missing/conflicting lifecycle, foreign delta or changed remaining workspace stays held for existing interrupted/partial/quarantine-successor recovery. Tester close and uncorrectable resolution refuse while held.
- Corrected ordinary flow resumes the same parent claim, slot, attempt and cycle, carrying correction lineage. Exhaustion or certain ineligibility can resolve `uncorrectable_return` only through the original stage BLOCKED edge. No result indexing or B2 delivery revision is added.
- Runtime-evidence Git membership is reused only inside an explicit bounded pass: `check_knowledge_targets.evidence_membership_pass()` opens a context-local pass keyed by resolved root and workflow; nested entries share it and the outermost exit discards it. The first membership query for a key primes the pass with one `git ls-files` under the runtime prefix and one batched `git check-ignore --stdin`; a ref absent at priming gets one live `check-ignore -q`, memoized for the rest of the pass. Outside a pass every `ignored_runtime_ref` call stays live. Inside a pass, membership is the state Git reported at the pass's first query for that key; the filesystem check (`optional_regular_path`) and `closed()` content/lineage verification are never cached. Inline binding/control-file checks in `knowledge_lifecycle.current_binding` and `knowledge_recovery_control.control_ref` stay live per call.

- Every profile with a bound schedule refuses unscheduled pending PRE dispatches before baseline capture at prepare/arm and again at claim. Reserve retry IDs before approval; IMPLEMENTATION/REMEDIATION and existing no-schedule semantics remain. Reservations never increase slot/attempt limits.
- Separately approved `amend-staging-schedule` appends immutable evidence pointers under CAS without rebinding intent or changing original schedule/approval/baseline bytes. It may add only unused future PRE IDs in order before the unchanged writer. Any writer allocation, even failed/no-start, closes this lane; active work must settle first.
- Shared effective-schedule replay verifies exact approval, previous amendment, prior schedule and boundary/history prefixes at each frontier. Later amendments cannot authorize earlier boundaries. New intents retain amended reservations; old receipts without amendment heads retain original-schedule meaning.
- Staged exact pinned controls are admitted by worktree content/mode, not index membership. Shared baseline/delta, recovery, source-impact and cached-witness consumers receive only verified scope context; standalone no-context checks stay strict.
- Existing digest-only workspace pins keep the sparse control membership from their immutable dispatch/correction baseline. Delivery, correction, impact and witness readers use that frontier rather than adding clean controls to old hashes. Zero-delta reuse validates the original pin before normalized comparison; no retained receipt is rewritten.

- Historical stage replay requires an exact matching resolution-boundary entry and retained `intent_provenance` before effective-schedule replay. Missing either fails closed with a specific refusal; a valid frontier at index zero is not missing. No prior evidence is rewritten.
- B3 interrupted infrastructure evidence remains a signed-observer route, requires the B3 profile and no partial mutation or sealed delivery, and its live baseline comparison uses trusted controls with `baseline_matches` rather than an unscoped fresh capture. The exemption does not alter ordinary execution-charge rules.
- Amended PRE reservation coverage now includes fixture exercise of actual amendment publication, prepare, arm, claim and commit and the real pending decision; the reconciliation receipt itself remains fixture-supplied. This is source/test coverage, not installed acceptance.

- `knowledge-core/flex-v1` (F) is independent of Harness and B profiles: plan-check v2/default history, no Harness occupancy/corrections, B controls or logical-unit staging. Creation remains disabled operationally until coordinated reader/fence deployment, writer quiescence and OMP restart. Only a new non-unit v6 delivery may then insert the exact null-policy F fragment before first bind; initialized identities never migrate.
- F `tester_stage.py abandon` retires exactly one unchecked, unused waiting PRE/TESTING token under the state publication guard. It pins entry/history, closed boundary prefix, raw preimage, clock/return/input snapshots, intent/provenance/plan/approval and prior-row digest in protected `tester_abandonments`, removing the two open blocks in the same CAS.
- The idle proof refuses active/uncertain work, retained locks, orphan claim/native evidence, unterminated delegated reservations and every unlinked/prepared/conflicting journal. Only exact verified closed historical journals are exempt. Native lifecycle, parent and writer publications hold the same Python guard through exclusive write/fsync, and cleanup compares exact retained markers.
- F reopening an unused token requires abandonment first. Arm/claim bind a unique current envelope/token and the retirement-chain head; late evidence cannot satisfy a replacement. A failed post-CAS envelope publication requires exact state/lock reconciliation, abandonment and reopen, not an implicit second open.
- F unreserved POST attempt 2 requires the accepted designated IMPLEMENTATION writer before a genuine failed ordinary tester return, with claim/return/acceptance/receipt and unchanged intent, role scopes, approval, checked plan/controls and original verification identity. Blocked reports resolving failed qualify; success, rejection, recovery-only, changed authority and exhaustion do not. History rederives slot/schedule/authority at its own prefix.
- Abandonment has no boundary and no charge/refund/reset. A replacement stays attempt 1 or the already eligible attempt 2. PRE reservations, pending deadlines, cumulative budgets/counters and old-profile semantics remain unchanged. Fresh actual explicit cancellation after abandonment uses the existing terminal route without a tester report; an illegal retry is not an operational blocker.

## Reasons and decisions

Harness identity and occupant prevent cooperating sessions from sharing a mutable checkout; CAS and immutable observations prevent an admission error from being mistaken for proof that execution never began. Charged correction permits serialization repair without manufacturing new execution evidence. F deliberately separates stopping an undispatched open from permission to dispatch again: one locked retirement commit preserves prior identity without granting retry credit. See the linked plans for the profile-specific decisions.

## Known pitfalls

Never delete a foreign occupant or restore/edit failed correction bytes as orchestrator. Terminal release removes only the exact diagnostic-pinned occupant, then binding; absent expected bytes support idempotent replay. A replaced occupant yields `occupant_replaced`. Terminal workflows without binding use `core-recover-occupant`. Same-OS unguarded edits are outside attribution guarantees; known contamination is preserved and refused.

Never cache `optional_regular_path` liveness or `closed()` integrity in the membership pass, and never widen the pass to process lifetime or across an operation that stages, commits or edits ignore rules. The pass only batches Git membership; check order, error codes and messages stay contractual, and the next pass must re-query.

Raw read-only result reconciliation runs with the actual armed baseline before indexing; only eligible earlier scheduled IDs outside TESTING may leave pending. Amendments additionally require paired canonical schedule-state ref/hash. Result validation, tester close, indexing, core resolution and commit still follow; pre-index success is not acceptance. See the [orchestrator checklist](../../../.agents/orchestration/ORCHESTRATOR.md#operating-loop).

Install compatible readers and writers together. Restart OMP only at an orchestrator-controlled settled frontier; do not infer installed acceptance from compile/unit checks. After new record publication, rollback needs compatible readers through drain/release or quarantine, preserving evidence.

## Entry points

- `workflow_definition.py`: raw profile validation, capability selection and enrollment switch.
- `knowledge_worktree.py`, `knowledge_bootstrap.py`, `knowledge_recovery_control.py`: linked identity, occupancy, bootstrap and exact release/recovery.
- `knowledge_core.py`, `knowledge_recovery.py`, `knowledge_transition.py`, `knowledge_transition_history.py`: retry, refusal, settlement and historical validation.
- `knowledge-core-task-guard.mjs`: lazy identity, isolation, correction admission and native replay.
- `knowledge_return_correction.py`, `tester_stage.py`: Harness correction lifecycle, tester open/close and F abandonment/retirement validation.
- `knowledge_finalization.py`, `knowledge_candidate_validation.py`: committed-journal verification and live/terminal retirement readers.
- `check_knowledge_targets.py`: `evidence_membership_pass` and `ignored_runtime_ref` own the bounded membership rule; its pass scopes are entered by `runtime_state_publication.observe_state_commit`, `knowledge_candidate_validation.candidate_errors` and `knowledge_core.closed`.
- `knowledge_staging_schedule.py`: exact-approved proposal, append-only chain and effective schedule; `knowledge_request_validation.py` and `knowledge_activation.py` route the preflight/CAS operation.

All scripts above live under `.agents/scripts/`. The normative operational rules are in [RUNTIME_CONTRACT](../../../.agents/orchestration/contracts/RUNTIME_CONTRACT.md).

## Not yet surveyed

Installed acceptance, process restarts and release activation are separate TASK-013/TASK-017 work. R0 code is staged, not an effective default fix. Same-path session rewrites retain identity. Downgrading below the harness reader is unsupported: switch off, drain and release every instance first; otherwise quarantine it and use a successor worktree.

Source-delta review at [`3d12569`](https://github.com/chiendao1808/self_agents/blob/3d12569c9918861fec68c4692475c36cda099a18/docs/domain/index.md): static review of changes to the indexed sources since the previous substantive document commit; no installed acceptance, test pass or release approval is inferred.

## Change history

- Added reader-first F identity, locked tester abandonment/native evidence fencing and approval-stable bounded POST retry: [approved implementation plan](../../../.agents/plans/2026-12-12-flexible-guards/slice-1/implementation-plan.md).

- Added universal pending reservation guards, append-only approved PRE amendments, content-stable staged controls and pre-index reconciliation: [approved plan](https://github.com/chiendao1808/self_agents/blob/5f450355a524fa38ec27f15dbbf7fe57792ecd81/.agents/plans/2026-12-06-knowledge-guard-fixes/implementation-plan.md).
- Added pass-scoped runtime-evidence membership batching while preserving admission decisions and inline live checks: [approved implementation plan](https://github.com/chiendao1808/self_agents/blob/6ad38713aa0227d74fcfd3bbcfd22d4c380c5841/.agents/plans/2026-12-03-ci-git-query-batching/implementation-plan.md).

- Added harness admission, linked-worktree isolation, observation-bound refusal and bounded correction: [approved implementation plan](https://github.com/chiendao1808/self_agents/blob/5f450355a524fa38ec27f15dbbf7fe57792ecd81/.agents/plans/2026-12-01-harness-runtime-blockers/implementation-plan.md).

- Parent implementation decision: review boundaries are excluded from correction because they have no mutation baseline/allowed paths. The stable refusal is `correction_not_applicable_review_boundary`; existing review/rejected-return handling is unchanged.
