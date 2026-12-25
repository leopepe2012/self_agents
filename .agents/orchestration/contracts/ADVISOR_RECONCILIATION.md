# Advisor reconciliation: workflow checkpoints and evidence-bound completion

## Enrollment and continuation

- Only explicit `advisor_mode: checkpoint` on `create_workflow` opts in a fresh v6 delivery; submit `bootstrap-publish` before the first child. No automatic enrollment or in-flight upgrade. Retired `observe`/`enforce` requests and records fail closed with `advisor_mode_retired*` naming checkpoint, assess as non-pass and are never relabelled. Unenrolled workflows get no checkpoint obligation.
- Bootstrap pins `advisor-completion/v1` (A), `advisor-completion-policy/v1`, initial state and `completion_policy`, and one canonical ledger `.agents/orchestration/runtime/<workflow_id>-evidence/advisor-concerns.json`. Check workflow, definition, mode, ledger, initial state and policy on replay. Orphan evidence authorizes no enrollment. Other profiles keep their own completion proof.
- Any main continues by workflow ID. Pending reviews, concerns, decisions, debt and warnings stay with that workflow. Attribute by original call, index, attempt and child evidence, never by last active UI, cwd or main transcript. Correlate only a unique eligible review; investigate ambiguity; never redirect late callbacks to a replacement.
- Advisor diagnostics neither authorize nor veto dispatch. Core, native, role, approval and write guards stay mandatory.

## Warning journal and task admission

Warn externally for every category below. Skip an unsafe association and dispatch once when independent guards permit:

| Category | Observation | Safe behavior |
|---|---|---|
| D1 | Inactive workflow or missing call identity | No new work in terminal inventory; no fabricated call ID |
| D2 | Missing, unacknowledged, stale or incomplete reconciliation | Keep receipt/marker; do not claim a pass |
| D3 | Mixed reviewer batch, wrong review state, pending/conflicting reviewer | Keep the original pending review; never overwrite |
| D4 | Inventory registration, save or lifecycle association failed | Keep concurrent bytes; expose the gap externally |
| D5 | Ambiguous association, unreadable or wrong-identity runtime | Do not guess a workflow |
| D5b | Unreadable, malformed, unsafe or contract-invalid ledger | Keep bytes; investigate attribution |

Warnings are immutable `advisor-warning/v1` records in `<workflow_id>-evidence/advisor-inventory/`, apart from the ledger. Unassigned ones in `runtime/.advisor-unassigned/` settle no workflow. Keep bounded category/reason, actor, call/lifecycle correlation, time and evidence or explicit unavailability, never transcript bodies or secrets. Same-call replay coalesces; missing call identity is a unique occurrence, not an invented dispatch. `not_persisted` means the warning may be lost on reopen. Read without loading the ledger:

```text
node .agents/scripts/advisor-reconcile.mjs workflow-inventory --root . --workflow-id <id>
node .agents/scripts/advisor-reconcile.mjs workflow-inventory --root . --unassigned true
```

Warnings, enrolled or not, stay open until settled:

- D4 by exact terminal inventory repair; D2/D3/D5 by a clean enrolled verdict.
- Otherwise `workflow-answer` with a separate `advisor-completion-decision/v1` holding only `action: acknowledge` entries (key, evidence_digest, approval_ref, approval_verbatim). Each needs an `advisor-item-approval/v1` matching workflow/key/digest and action, with `source: user` and the exact user message.
- Identity is occurrence, record digest and review boundary: a changed warning reopens, and agent notes settle nothing. Check `settled_warnings`. Acknowledgement is neither deferral nor certification.

Registration describes dispatch intent; only matching lifecycle proves observation. A failed inventory save does not replace native evidence.

## One-shot reconciliation and raw verdicts

After accepting and persisting each real completed reviewer result, and after core finalization advanced the review cycle exactly once, run:

```text
node .agents/scripts/advisor-reconcile.mjs reconcile --root . --workflow-id <id>
node .agents/scripts/advisor-reconcile.mjs check --root . --workflow-id <id>
```

- Collection happens only at this review boundary. A known incomplete collection keeps the same native review pending, returns `collection_incomplete` with exit 3 and writes no success receipt: repair and rerun that event. Successful same-event replay neither rescans nor rewrites. Explicit `collect` is diagnostic recovery and invalidates the receipt.
- `decide --decision <file>` keeps evidence-backed concern dispositions. Ledger `deferred`/`suppressed` alone never gives completion approval.
- `check` exit 3 is non-pass, 2 unusable/tooling evidence. `checkpoint pass` is known-source receipt and triage only, never exhaustive coverage or runtime certification.
- HTML output is non-authoritative; `report` regenerates it without collection, `report --format md` exports Markdown. Report failure after ledger persistence undoes nothing.

## Ask, repair or explicitly defer

```text
node .agents/scripts/advisor-reconcile.mjs completion-assessment --root . --workflow-id <id>
```

Before completion use the read-only raw verdict, items, eligibility/exclusions, `decision_required`, unassigned inventory and actions. Ask **“Resolve now, or defer these eligible items individually?”** with impacts, gaps, eligible IDs, excluded reasons, lawful cancellation and isolation. Silence is no decision and repair intent no repair: leave state unchanged, never wait under lock or create BLOCKED just for this question.

The stop hook may retain `advisor-pending-question/v1` in inventory without collection, ledger or history change, or veto. On reopen examine pending item identities and reassess the original sources; notices omit bodies. Link the original reviewer dispatch, child and canonical child-session path to the accepted review boundary and its admitted/started/completed chain; an unrelated earlier review proves nothing. Never add debt to finalized history. Include the dated [runtime exit inventory](./RUNTIME_CONTRACT.md#read-only-runtime-exit-inventory) in handoff; it is not recovery.

### Item and decision contract

- **Item key:** workflow namespace, profile pin, review boundary/cycle, obligation/concern/gap ID and digest of original relevant evidence; never query time, question text, generated reports/debt or transition status. Per-concern source watermarks and diagnostics, original report/receipt and approval/lifecycle identities stay bound. Unrelated new items do not replace existing choices.
- **Eligibility** comes from the accepted original reviewer report (`advisor_obligations`, `review_findings` or `findings`; JSON or its single fenced JSON projection), not a completion request. Link `concern_id` or `related_finding_id`; keep `obligation_type` and Medium/Low severity. Types: `unmet_test`, `review_finding`, `documentation`, `comment`, `environment_check`. A missing reconciliation/receipt gap also needs `reconciliation_gap_ids` naming exactly one independently proven eligible obligation.
- **Never deferrable:** invalid schema, unknown lifecycle, absent authority/approval, integrity drift, high/blocking findings, production failures and certification gaps. Eligibility needs observed completed reviewer lifecycle, current authority/approval and intact original evidence.
- **Decision:** immutable `advisor-completion-decision/v1` with `workflow_id`, `profile_pin`, `source_history_digest`, `assessment` pointer and one `items` entry per remaining key: `key`, `action: defer`, `evidence_digest`, `obligation_type`, `independent_evidence_refs`, `approval_ref` and nonempty `obligation`, `impact`, `owner`, `revisit_condition`, `approval_verbatim`.
- **Approval:** one separate `advisor-item-approval/v1` per item with workflow/profile/key/digest/action, `source: user`, exact `user_message` equal to `approval_verbatim`, and identical obligation/impact/owner/revisit terms. Blanket consent, reviewer assertion, paraphrase or a self-approving decision is insufficient. These records do not independently authenticate the user.
- **Use:** put the pointer in `decision.advisor_decision` and `decision.evidence` only on an A-profile `CODE_REVIEW / review_accepted → COMPLETED`, never with cancellation, operational blockers, recovery or concern routing. A clean pass needs none. Every remaining item needs exact admissible coverage; resolve and reassess ineligible ones. PRE, successful final testing, no unresolved production failure, accepted current review, settled boundaries and knowledge reconciliation stay mandatory.
- **Retain answers:** `workflow-answer --root . --workflow-id <id> --decision <workflow-local-decision-ref>` keeps verified individual choices as immutable `advisor-workflow-answer/v1` pointers without changing history; preview with `completion-assessment --decision <ref>`. Reopen revalidates: changed or new keys are unanswered, conflicts need reconciliation. Notices and unassigned inventory are not approval. The final decision covers the exact current items and frontier.

### Terminal publication and replay

Prepare `artifacts.final_report` first with one machine-readable JSON object (or fenced projection): `contract: advisor-completion-report/v1`, `workflow_id`, exact `raw_verdict`, `open_obligations` (all item IDs) and `debt` (exact state rows). Show the user the actual verdict and all five debt fields; deferred is not passed.

Under runtime lock then ledger exclusion the publisher recomputes the assessment, validates decisions and report, retains immutable source-state, ledger, assessment, report and original-evidence snapshots, and publishes `terminal_assessment`, `completion_decision` (null for clean pass), `debt` and terminal state together, rechecking evidence and report immediately before CAS. A lock, unavailable checker, stale snapshot or precommit crash commits nothing; orphan evidence grants no authority. After a lost acknowledgment read the committed facts; never replay blindly. Persisted, candidate and historical A readers validate the retained closure and shared JS item/eligibility projection, not today's Git or ledger. Raw non-pass stays visible beside deferred debt.

## Accounting and rollout

- Reopening and advisor handling add no charge, dispatch, task replay, cycle or extra transition; only actual claim/attempt costs count. Independent denial always wins; disclose lost warning persistence.
- Finalized history and unverifiable evidence get repair or a lawful exit without advisor veto, rewrite, new debt or certification. Recovery uses the existing blocker/resume, settled explicit cancellation or quarantine, with a fresh frontier and diagnostic.
- Deploy compatible readers and contracts together, quiesce writers and restart OMP at an authorized settled boundary; never hot-swap. Installed interactive and headless visibility, continuation, restart and platform acceptance are separate gates. On rollback stop enrollment, preserve journals, evidence and debt, and isolate unresolved work.
