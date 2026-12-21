# Advisor reconciliation: workflow checkpoints and evidence-bound completion

## Enrollment and continuation

Only explicit `advisor_mode: checkpoint` on `create_workflow` opts a fresh v6 delivery into advisor
reconciliation. Submit `bootstrap-publish` before the first child. Keep one canonical ledger at
`.agents/orchestration/runtime/<workflow_id>-evidence/advisor-concerns.json` with the workflow's
completion policy. No automatic enrollment or mode upgrade. `checkpoint` is the only advisor mode:
retired `observe`/`enforce` enrollment requests and records fail closed with an `advisor_mode_retired*`
error naming checkpoint (assessment reports non-pass); they are never relabelled and have no reader.

Continue by workflow ID from any main. Pending reviews, concerns, decisions, debt and warnings stay
with that workflow. Dispatch attribution follows the original call, index, attempt and child evidence;
never infer it from the last active UI, cwd or main transcript. A unique eligible review may be
correlated; ambiguous reviews require investigation. Do not redirect late callbacks to a replacement.
Advisor diagnostics neither authorize nor veto dispatch. Independent core, native, role, approval and
write guards remain mandatory.

## Warning journal and task admission

D1–D5/D5b retain their internal diagnostics, but warn and continue when independent guards permit:

| Category | Observation | Safe behavior |
|---|---|---|
| D1 | Inactive workflow or missing actual call identity | No new work in terminal inventory; no fabricated call ID |
| D2 | Missing, unacknowledged, stale or incomplete reconciliation | Preserve receipt/marker; do not claim a pass |
| D3 | Mixed reviewer batch, wrong review state, pending/conflicting reviewer | Preserve the original pending review; never overwrite it |
| D4 | Inventory registration, save or lifecycle association failed | Preserve concurrent bytes; expose the known gap externally |
| D5 | Ambiguous association, unreadable or wrong-identity runtime | Do not guess a workflow |
| D5b | Unreadable, malformed, unsafe or contract-invalid ledger | Preserve bytes; investigate attribution |

Warnings are immutable `advisor-warning/v1` records under `<workflow_id>-evidence/advisor-inventory/`,
separate from the ledger. Unassigned diagnostics live in `runtime/.advisor-unassigned/` and cannot
settle a workflow. Keep bounded category/reason, actor, call/lifecycle correlation, time and evidence
or explicit unavailability, never transcript bodies or secrets. Same-call replay coalesces; missing call
identity yields a unique occurrence, not an invented dispatch. `not_persisted` means reopen loss is
possible even if an in-process diagnostic remains available.

Read inventory without loading the ledger:

```text
node .agents/scripts/advisor-reconcile.mjs workflow-inventory --root . --workflow-id <id>
node .agents/scripts/advisor-reconcile.mjs workflow-inventory --root . --unassigned true
```

Warnings stay open until authoritatively settled, including actual warnings without enrollment. D4 may
settle through exact terminal inventory repair; D2/D3/D5 through a clean enrolled verdict. Otherwise use
`workflow-answer` with a separate `advisor-completion-decision/v1` containing only `action: acknowledge`
entries with key, evidence_digest, approval_ref and approval_verbatim. Each needs an `advisor-item-approval/v1`
with matching workflow/key/digest, action, `source: user` and exact user message. The warning occurrence,
record digest and review boundary determine identity. A changed warning reopens; agent notes do not settle it.
Check `settled_warnings`. Acknowledgement is neither deferral nor certification.

Core and native checks run independently. Registration describes dispatch intent, not actual execution;
only matching lifecycle proves observation. Failure to save inventory does not replace native evidence.

## One-shot reconciliation and raw verdicts

After accepting and persisting each real completed reviewer result, advance the review cycle exactly once (v6 core finalization owns it), then run:

```text
node .agents/scripts/advisor-reconcile.mjs reconcile --root . --workflow-id <id>
node .agents/scripts/advisor-reconcile.mjs check --root . --workflow-id <id>
```

Reconciliation collects only at this explicit review boundary. A known incomplete collection leaves the same native review pending, returns `collection_incomplete` and exit 3, and writes no successful receipt. Repair and explicitly rerun that event. Same-event successful replay neither rescans nor rewrites. Explicit `collect` is diagnostic recovery and invalidates the receipt. `decide --decision <file>` retains existing evidence-backed concern dispositions; `deferred`/`suppressed` in the ledger alone never supplies A completion approval.

Raw `check` semantics and exit codes are unchanged: exit 3 is non-pass, exit 2 is unusable/tooling evidence. `checkpoint pass` is known-source receipt and triage only, never exhaustive coverage. No advisor mode certifies runtime execution; a checkpoint pass is never runtime certification. Standalone HTML generated after reconcile/decide/collect remains a non-authoritative offline presentation; `report` regenerates it without collection, `report --format md` explicitly exports Markdown. Report failure after ledger persistence does not undo reconciliation.

## Fresh-only completion profile

A fresh definition-6 delivery opting into checkpoint pins `advisor-completion/v1` (A). Bootstrap retains
`advisor-completion-policy/v1` and initial state and publishes `completion_policy`. Check workflow,
definition, mode, ledger, initial state and policy on replay. Orphan evidence cannot authorize enrollment.
No in-flight upgrade. Other profiles retain their own completion proof. Unenrolled
workflows acquire no checkpoint obligation.

## Ask, repair or explicitly defer

```text
node .agents/scripts/advisor-reconcile.mjs completion-assessment --root . --workflow-id <id>
```

Use the read-only raw verdict, items, eligibility/exclusions, `decision_required`, unassigned inventory and
actions. Before completion ask **“Resolve now, or defer these eligible items individually?”** Explain
impacts, gaps, lawful cancellation and isolation. Silence is no decision. Repair intent does not prove
repair. Leave state unchanged; never wait under lock or create BLOCKED just for this question.

The main stop hook can surface and retain `advisor-pending-question/v1` in workflow inventory without
collection, ledger write, history change or advisor veto. On reopen examine pending item identities and
reassess original sources; notices omit note and report bodies. Link the original reviewer dispatch,
child and canonical child-session path to the accepted review boundary and admitted/started/completed
chain. A prior unrelated review proves nothing. Never add debt retroactively to finalized history.

### Item and decision contract

Item key includes workflow namespace, profile pin, review boundary/cycle, obligation/concern/gap ID and digest of original relevant evidence. Query time, question text, generated reports/debt and transition status are excluded. Per-concern source watermarks, original report/receipt, approval/lifecycle identities and diagnostics remain bound; unrelated new items do not replace existing choices.

Eligibility comes from the accepted original reviewer report (`advisor_obligations`, `review_findings` or `findings`; JSON or its single explicit fenced JSON projection), not a completion request. Link `concern_id` or the existing `related_finding_id`; retain `obligation_type` and Medium/Low severity. Allowed types: `unmet_test`, `review_finding`, `documentation`, `comment`, `environment_check`. A missing reconciliation/receipt gap additionally needs an explicit `reconciliation_gap_ids` link to exactly one independently proven eligible underlying obligation. Require observed completed reviewer lifecycle, current authority/approval and intact original advice/report evidence. Invalid schema, unknown lifecycle, absent authority/approval, integrity drift, high/blocking findings, production failures and certification gaps cannot defer.

The orchestrator publishes immutable `advisor-completion-decision/v1` evidence with `workflow_id`, `profile_pin`, `source_history_digest`, `assessment` pointer and one `items` entry per remaining key. Each entry has `key`, `action: defer`, `evidence_digest`, `obligation_type`, `independent_evidence_refs`, `approval_ref`, and five nonempty fields: `obligation`, `impact`, `owner`, `revisit_condition`, `approval_verbatim`. Each approval is a separate `advisor-item-approval/v1` record with workflow/profile/key/digest/action, `source: user`, exact `user_message` and identical obligation/impact/owner/revisit terms. The user message must equal `approval_verbatim`; blanket consent, reviewer assertion, paraphrase or a self-approving decision is insufficient. These are recorded actual user choices through the cooperating orchestrator, not independent authentication of chat origin.

Carry the decision pointer in ordinary `decision.advisor_decision` and `decision.evidence` only on A `CODE_REVIEW / review_accepted → COMPLETED`. Cancellation, operational blockers, recovery and concern routing cannot mix with it. No decision is needed on clean pass. Every remaining item must have exact admissible coverage; resolve and reassess any ineligible item. PRE, actual successful final testing, no unresolved production failure, accepted current review, settled boundaries and knowledge reconciliation remain mandatory.

Use `workflow-answer --root . --workflow-id <id> --decision <workflow-local-decision-ref>` to retain
verified individual choices as immutable `advisor-workflow-answer/v1` pointers without changing history.
Preview with `completion-assessment --decision <ref>`. Reopen revalidates choices; changed or new keys
remain unanswered and conflicts require reconciliation. Pending notices and unassigned inventory are
not approval. The final decision must cover the exact current item set and frontier.

### Terminal publication and replay

Prepare `artifacts.final_report` before completion. Include a single machine-readable JSON object (or fenced JSON projection) with `contract: advisor-completion-report/v1`, `workflow_id`, the exact `raw_verdict`, `open_obligations` (all item IDs) and `debt` (the exact state debt rows). Display actual verdict and all five debt fields to the user; deferred is not passed.

Under runtime lock then ledger writer exclusion, recompute the shared assessment, validate each decision and report, retain immutable source-state/ledger/assessment/report/original-evidence snapshots, and publish `terminal_assessment`, `completion_decision` (null for clean pass), `debt` and terminal state together. Recheck evidence/report immediately before CAS. A lock, unavailable checker, stale snapshot or precommit crash produces no terminal commit; orphan evidence grants no authority. Lost acknowledgment requires reading the committed facts, never blind replay. Persisted/candidate/historical A readers validate the retained closure and shared JS item/eligibility projection, not today's Git or mutable ledger. Raw non-pass remains visible with deferred debt; it is never converted to pass.

## Decision table, accounting and rollout

| Profile/stage | Evidence/lifecycle | Action | Accounting/replay |
|---|---|---|---|
| All / reopen | Workflow inventory and original review | Reassess original evidence by ID | Zero charge; no new dispatch or cycle |
| All / dispatch | D1–D5b, independently permitted | Warn externally; skip unsafe association; dispatch once | Only actual existing claim/attempt costs; replay coalesces inventory |
| All / dispatch | Warning-store failure or independent denial | Disclose persistence loss; independent denial still wins | No advisor charge or automatic task replay |
| A / completion | Clean or all eligible items individually approved | Publish exact assessment/report/debt and terminal state | One ordinary transition; lost acknowledgment reads committed facts |
| A / completion | Missing answer, noneligible gap, lock, drift or conflict | Ask/repair/exit; no terminal write or wait under lock | Zero extra charge; unchanged item keys retained, changed keys reassessed |
| All / stop | Finalized history, retired `observe`/`enforce` record, missing or unverifiable evidence | Surface repair or lawful exit without advisor veto; retired records fail closed | No rewrite/charge; no new debt or certification |
| All / recovery | Supported operational stage vs review/remediation vs unsettled | Existing blocker/resume vs settled explicit cancellation vs quarantine | Existing counters only; exact fresh frontier/diagnostic required |

Deploy compatible readers and contracts together, quiesce writers and restart OMP at an authorized settled
boundary. Installed interactive/headless visibility, continuation, restart and platform acceptance remain
independent gates. Do not hot-swap.
On rollback stop enrollment, preserve journals, evidence and debt and isolate unresolved work.
