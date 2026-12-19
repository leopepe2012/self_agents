# Advisor reconciliation: session escape and evidence-bound completion

Advisor diagnostics do not authorize or veto task dispatch. Independent core, native, approval, role and write guards remain authoritative. Session escape is not permission to transition, transfer ownership, certify coverage or share a mutable checkout.

## Session selection and detach

Invoke the essential main-only OMP tool `workflow_session_detach({workflow_id: '<id>'})` using the actual current session. It proves core and advisor associations separately, including legacy, held and terminal bindings, and publishes one external `session-selection/v1` generation for both views. The response names the proven sides. It never deletes workflow evidence, concerns, pending review, ownership, leases, callbacks or recovery records and never calls terminal release. Insufficient/conflicting proof or failed persistence means no confirmed detach: inspect inventory, use original recovery or leave through a separate session/checkout.

Selection lives under `.agents/orchestration/runtime/.advisor-sessions/<canonical-workspace-sha256>/<actual-session-sha256>/`, outside workflow evidence. Both digests hash the native physical path (`fs.realpathSync.native`: case aliases and 8.3 names resolved), the same policy the core guard uses for the session digest, so equivalent Windows spellings of cwd or session file select one namespace and association. Retained digests replay from their stored strings; no historical record is rewritten. Immutable generations bind identity, action, workflow, previous digest, binding identities, evidence and confirmation. Publication uses an exclusive lock, flushed temporary bytes, no-clobber link and reread. The committed generation switches both views. Reopening, auto-binding and callbacks consult that chain; an automatic runtime write cannot resurrect a detached association. Explicit reselect rechecks authority. A binding intent written before provenance prevents interrupted initialization from becoming an implicit legacy binding. A stale detach cannot clear a later bind.

Historical discovery remains separate from active selection; terminal ledgers and exact native arming remain readable. Double bind in one session refuses until explicit detach. Unsettled provenance, locks, markers and terminal validation constrain the affected workflow, not unrelated workflows sharing a checkout. Ignore legacy checkout lease, occupant and identity files. Detach never transfers authority. [Confirmed core takeover](./RUNTIME_APPENDIX_RECOVERY.md#confirmed-main-session-takeover) refuses checkpoint/enforce because it cannot transfer the separate advisor ledger.

Detach also retains the actual native request digest and immutable acknowledgment to its committed generation. Replaying that request after a later bind reports the original confirmation and current-selection mismatch, never detaches the later binding. If acknowledgment/cleanup fails after commit, reread that exact request; report committed/unknown cleanup rather than claiming rollback or retry authority. Session inventory exposes the durable selection head and unresolved binding intents as well as diagnostics.

## Warning journal and task admission

D1–D5/D5b retain their internal diagnostics, but warn and continue when independent guards permit:

| Category | Observation | Safe behavior |
|---|---|---|
| D1 | Inactive workflow or missing actual call identity | No new work in terminal inventory; no fabricated call ID |
| D2 | Missing, unacknowledged, stale or incomplete reconciliation | Preserve receipt/marker; do not claim a pass |
| D3 | Mixed reviewer batch, wrong review state, pending/conflicting reviewer | Preserve the original pending review; never overwrite it |
| D4 | Inventory registration, save or lifecycle association failed | Preserve concurrent bytes; expose the known gap externally |
| D5 | Ambiguous association, unreadable or wrong-identity runtime | No guessed binding or owner |
| D5b | Unreadable, malformed, unsafe or contract-invalid ledger | Preserve every byte; record an unassigned diagnostic |

Each occurrence is an immutable `advisor-warning/v1` record in the session store, independent of ledger health. It records bounded category/reason, stage, actor, observation time, actual call/lifecycle correlation and evidence fingerprints or explicit unavailability. Workflow attribution requires positive correlation. Child diagnostics without independently proved ancestry remain unassigned; proximity is not ownership. No transcript bodies or raw exception payloads belong in this journal. A warning counts toward completion until authoritatively settled, in every mode (observe/unenrolled workflows synthesize no checkpoint obligation but keep their recorded D1-D5 warnings open). Settlement is derived: D4 once the ledger records the exact native dispatch as terminal (late callback repaired or inventory re-synced), D2/D3/D5 once a checkpoint/enforce verdict is clean. Any warning that is not derivably settled may be settled only by an explicit user acknowledgement recorded through `advisor-reconcile.mjs session-answer --decision <workflow-evidence-ref>`. The decision is an `advisor-completion-decision/v1` whose entries are all `action: acknowledge` (never mixed with `defer`), each naming a warning item's `key`, `evidence_digest`, `approval_ref` and nonempty `approval_verbatim`; each approval is a separate `advisor-item-approval/v1` with workflow/key/digest, `action: acknowledge`, `source: user` and the exact user message. The item evidence includes the warning's `occurrence_id` and record digest, so any changed warning, or a new review boundary, yields a new key and reopens it. Agent-authored repair or resolution records never settle a warning. The original warning is never edited or deleted, and `assessment.settled_warnings` lists every settlement. An acknowledgement is not a deferral or certification. Same-call/reason/evidence replay coalesces; a missing call identity gets an occurrence ID, not a synthetic native call. Storage failure exposes `not_persisted` and reopen-loss risk while retaining in-process evidence; it never vetoes a task or claims durable success.

Read inventory without loading any ledger:

```text
node .agents/scripts/advisor-reconcile.mjs session-inventory --root . --session-sha256 <canonical-session-digest>
node .agents/scripts/advisor-reconcile.mjs session-inventory --root . --unassigned true
```

Core write/preliminary checks run first, applicable native before/unbound checks run independently, and committed core admission runs exactly once on every permitted route. Advisor catches never downgrade an independent refusal. Registration follows admission and reloads current runtime/ledger bytes. Expected dispatches describe admitted intent, not guaranteed execution; only matching native lifecycle proves observation. Late callbacks remain correlated to their original call/generation, never a successor. Native/core lifecycle must not depend on successful diagnostic persistence.

## One-shot reconciliation and raw verdicts

After accepting and persisting each real completed reviewer result, advance the review cycle exactly once (v6 core finalization owns it), then run:

```text
node .agents/scripts/advisor-reconcile.mjs reconcile --root . --workflow-id <id>
node .agents/scripts/advisor-reconcile.mjs check --root . --workflow-id <id>
```

Reconciliation collects only at this explicit review boundary. A known incomplete collection leaves the same native review pending, returns `collection_incomplete` and exit 3, and writes no successful receipt. Repair and explicitly rerun that event. Same-event successful replay neither rescans nor rewrites. Explicit `collect` is diagnostic recovery and invalidates the receipt. `decide --decision <file>` retains existing evidence-backed concern dispositions; `deferred`/`suppressed` in that legacy ledger alone never supplies A completion approval.

Raw `check` semantics and exit codes are unchanged: exit 3 is non-pass, exit 2 is unusable/tooling evidence. `checkpoint pass` is known-source receipt and triage only, never exhaustive coverage. `enforce` retains `omp_runtime_certification_not_implemented` and cannot certify a pass. Standalone HTML generated after reconcile/decide/collect remains a non-authoritative offline presentation; `report` regenerates it without collection, `report --format md` explicitly exports Markdown. Report failure after ledger persistence does not undo reconciliation.

## Fresh-only completion profile

Only a pristine definition-6 feature, bug or quick workflow may explicitly add `execution.advisor_reconciliation.completion_profile: advisor-completion/v1` with checkpoint/enforce mode and canonical ledger. Core bootstrap pins separate `advisor-completion-policy/v1` and initial-state evidence, creates the canonical ledger, and CAS-publishes `completion_policy`. Identity includes workflow, definition, mode, ledger, initial state and policy. Exact partial publication may resume; divergent/orphan evidence never authorizes enrollment. Every admission/transition/candidate/historical reader preserves the pin and rejects removal, substitution or mixed profiles. No template/default flip, core-profile replacement, fresh S activation or in-flight enrollment occurs.

Legacy/unprofiled/S/Harness/pinned-v5 instances gain session escape and warning routing only. Their existing completion proof remains required; do not offer new debt there. Observe and unrelated DIRECT acquire no workflow completion obligation: assessment and session stop synthesize no checkpoint requirement for them and surface only warnings actually recorded.

## Ask, repair or explicitly defer

```text
node .agents/scripts/advisor-reconcile.mjs completion-assessment --root . --workflow-id <id>
```

This read-only command returns the raw verdict, exact evidence-bound items, eligibility/exclusion reasons, `decision_required`, unassigned inventory and actions even when ledger loading fails. Before proposing completion the orchestrator presents: **“Resolve now, or defer these eligible items individually?”** Explain impacts, evidence gaps and valid detach/cancel/isolation exits. Silence is no decision. Resolve-now is repair intent, not successful repair. Leave state unchanged while awaiting an answer; never hold a lock waiting for chat or create BLOCKED solely for an advisor question.

The main stop hook does no collection, ledger write or workflow-history update and never returns an advisor stop veto. It emits a diagnostic and stores an `advisor-pending-question/v1` record outside workflow history for continuation/reopen; headless output is structured. Pending questions remain actionable. A finalized workflow permits investigation or separately authorized follow-up, never retroactive debt. Identical accepted item/evidence keys are silent; changed sources, uncertainty, repair attempts or new items require reassessment. Detached history remains discoverable without attributing it to a successor.

The external pending notice contains item/evidence identities and actions, not advisor note/report bodies. On reopen, re-read the authorized original sources for current impacts and evidence. Eligibility links the current reviewer marker's dispatch/child/canonical-session identities to the accepted core review boundary and its immutable admitted/started/completed chain; a prior unrelated completed reviewer is not proof of the current obligation.

### Item and decision contract

Item key includes workflow namespace, profile pin, review boundary/cycle, obligation/concern/gap ID and digest of original relevant evidence. Query time, question text, generated reports/debt and transition status are excluded. Per-concern source watermarks, original report/receipt, approval/lifecycle identities and diagnostics remain bound; unrelated new items do not replace existing choices.

Eligibility comes from the accepted original reviewer report (`advisor_obligations`, `review_findings` or `findings`; JSON or its single explicit fenced JSON projection), not a completion request. Link `concern_id` or the existing `related_finding_id`; retain `obligation_type` and Medium/Low severity. Allowed types: `unmet_test`, `review_finding`, `documentation`, `comment`, `environment_check`. A missing reconciliation/receipt gap additionally needs an explicit `reconciliation_gap_ids` link to exactly one independently proven eligible underlying obligation. Require observed completed reviewer lifecycle, current authority/approval and intact original advice/report evidence. Invalid schema, unknown lifecycle, absent authority/approval, integrity drift, high/blocking findings, production failures and certification gaps cannot defer.

The orchestrator publishes immutable `advisor-completion-decision/v1` evidence with `workflow_id`, `profile_pin`, `source_history_digest`, `assessment` pointer and one `items` entry per remaining key. Each entry has `key`, `action: defer`, `evidence_digest`, `obligation_type`, `independent_evidence_refs`, `approval_ref`, and five nonempty fields: `obligation`, `impact`, `owner`, `revisit_condition`, `approval_verbatim`. Each approval is a separate `advisor-item-approval/v1` record with workflow/profile/key/digest/action, `source: user`, exact `user_message` and identical obligation/impact/owner/revisit terms. The user message must equal `approval_verbatim`; blanket consent, reviewer assertion, paraphrase or a self-approving decision is insufficient. These are recorded actual user choices through the cooperating orchestrator, not independent authentication of chat origin.

Carry the decision pointer in ordinary `decision.advisor_decision` and `decision.evidence` only on A `CODE_REVIEW / review_accepted → COMPLETED`. Cancellation, operational blockers, recovery and concern routing cannot mix with it. No decision is needed on clean pass. Every remaining item must have exact admissible coverage; resolve and reassess any ineligible item. PRE, actual successful final testing, no unresolved production failure, accepted current review, settled boundaries and knowledge reconciliation remain mandatory.

To retain partial individual choices across continuation without changing workflow history, use `session-answer --root . --workflow-id <id> --session-sha256 <digest> --decision <workflow-local-decision-ref>`. It verifies current eligible keys and exact per-item user approvals before publishing an immutable external `advisor-session-answer/v1` pointer. `completion-assessment --decision <ref>` also previews those choices read-only. Reopen revalidates recorded answers; changed/new keys remain unanswered, conflicting/unverifiable answers request reconciliation. Presentation-only pending notices and unassigned inventory are excluded from approval identity. The final decision must still cover the exact current item set and frontier.

### Terminal publication and replay

Prepare `artifacts.final_report` before completion. Include a single machine-readable JSON object (or fenced JSON projection) with `contract: advisor-completion-report/v1`, `workflow_id`, the exact `raw_verdict`, `open_obligations` (all item IDs) and `debt` (the exact state debt rows). Display actual verdict and all five debt fields to the user; deferred is not passed.

Under runtime lock then ledger writer exclusion, recompute the shared assessment, validate each decision and report, retain immutable source-state/ledger/assessment/report/original-evidence snapshots, and publish `terminal_assessment`, `completion_decision` (null for clean pass), `debt` and terminal state together. Recheck evidence/report immediately before CAS. A lock, unavailable checker, stale snapshot or precommit crash produces no terminal commit; orphan evidence grants no authority. Lost acknowledgment requires reading the committed facts, never blind replay. Persisted/candidate/historical A readers validate the retained closure and shared JS item/eligibility projection, not today's Git or mutable ledger. Raw non-pass remains visible with deferred debt; it is never converted to pass.

## Decision table, accounting and rollout

| Profile/stage | Evidence/lifecycle | Action | Accounting/replay |
|---|---|---|---|
| All / detach | Exact core/advisor proof, held or terminal | One selection commit; retain authority/evidence | Zero charge; precommit keeps old view, postcommit reload honors head; duplicate confirms original |
| All / bind/detach | Conflict, stale generation, partial publication | No new authority; inspect winner or original recovery/isolation | Zero; never detach a later bind or reuse retired identity |
| All / dispatch | D1–D5b, independently permitted | Warn externally; skip unsafe association; dispatch once | Only actual existing claim/attempt costs; replay coalesces inventory |
| All / dispatch | Warning-store failure or independent denial | Disclose persistence loss; independent denial still wins | No advisor charge or automatic task replay |
| A / completion | Clean or all eligible items individually approved | Publish exact assessment/report/debt and terminal state | One ordinary transition; lost acknowledgment reads committed facts |
| A / completion | Missing answer, noneligible gap, lock, drift or conflict | Ask/repair/exit; no terminal write or wait under lock | Zero extra charge; unchanged item keys retained, changed keys reassessed |
| Legacy / completion; all / stop | Old proof, finalized history, missing or unverifiable evidence | Retain old authority; surface repair or lawful exit without advisor veto | No rewrite/charge; no new legacy debt or enforce certification |
| All / recovery | Supported operational stage vs review/remediation vs unsettled | Existing blocker/resume vs settled explicit cancellation vs detach/quarantine | Existing counters only; exact fresh frontier/diagnostic required |

Deploy compatible JS/Python readers and contracts together, quiesce incompatible writers, and restart OMP only at an authorized settled boundary. **Fresh A creation and session-hook activation remain operationally gated on installed interactive/headless visibility, continuation, restart and platform acceptance.** No compile/unit result proves that gate. Do not hot-swap the running delivery or lift the [S hold](./RUNTIME_APPENDIX_S.md#s-flexible-guard-profile-creation-disabled). On rollback stop fresh enrollment and retain compatible readers, journals, evidence and original recovery through drain or quarantine; never erase detach or debt history.
