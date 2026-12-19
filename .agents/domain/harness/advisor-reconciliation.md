# Advisor reconciliation

## Purpose

Separate leaving a workflow session from changing workflow authority, and separate advisor diagnostics from independent execution permission. The [advisor contract](../../../.agents/orchestration/contracts/ADVISOR_RECONCILIATION.md) owns the exact CLI, decision, approval and report formats. Core ownership, native admission, actual testing/review and workflow transitions remain independent.

## Business rules and invariants

- An S result candidate is provisional. Only its matching committed resolution establishes accepted lineage for collection. Native inventory remains independent of this filter.

- `workflow_session_detach` is main-only and uses canonical actual workspace/session identity: one native physical-path policy (case aliases and 8.3 names resolved), shared with the core guard, for selection, inventory, binding and lifecycle. Prove core and advisor associations separately, then commit one external selection generation. Never release or transfer an owner, clear a lease/claim/pending reviewer, erase history or infer a match from broken bytes.
- Selection generations live under the workspace/session SHA-256 namespace in `.advisor-sessions`, outside workflow evidence. No-clobber publication, exclusive selection lock, previous digest and reread distinguish precommit failure from committed confirmation. Binding intents prevent partial publication from becoming implicit legacy selection. Stale detach cannot clear a later explicit bind.
- Historical ledger discovery is not active selection. Reopen/admission/auto-bind and callbacks consult the durable head. Automatic runtime writes cannot resurrect a detached workflow. Explicit reselect verifies effective authority. Unresolved work, locks, markers and terminal audits constrain that workflow, not other workflows in the checkout. Ignore checkout controls. Core bind cannot transfer checkpoint/enforce ownership because the advisor ledger has no corresponding transfer.
- D1–D5/D5b warn and record without advisor veto. Invalid/ambiguous sources grant no binding or ownership and remain byte-identical. Independent core preliminary/native/committed admission still runs, with one actual core claim on an allowed route. Unsafe reviewer/inventory updates are skipped, not independent native/core lifecycle.
- Every warning occurrence is immutable `advisor-warning/v1`, with bounded reason, actual actor/call/lifecycle correlation and evidence fingerprints or explicit unavailable values. Unknown child ancestry remains unassigned; a corrupt ledger never establishes attribution. Store failure reports `not_persisted` and reopen-loss risk without blocking otherwise permitted work. No truncating ring buffer, transcript bodies or secret-bearing exception payloads belong in this journal.
- Raw `check` still detects missing proof. A known-source checkpoint pass is not exhaustive coverage; enforce always retains `omp_runtime_certification_not_implemented`. No field or user choice certifies that gap.
- Only pristine definition-6 feature/bug/quick checkpoint/enforce workflows may explicitly pin `advisor-completion/v1` at core bootstrap. Its immutable policy binds the initial state, workflow, definition, mode and canonical ledger independently of the core profile. No default switch, in-flight migration, fresh S activation or old-instance debt authority.
- `completion-assessment` is read-only and returns exact items and eligibility even when the ledger is unusable. The orchestrator asks “Resolve now, or defer these eligible items individually?”; silence/repair intent does not settle evidence. Stop surfaces the question and external pending notice without advisor veto, collection, ledger mutation or history rewrite.
- A defer requires independently proven lifecycle, authority, approval and original evidence plus an eligible advisor obligation: unmet test obligation, Medium/Low finding, documentation/comment or environment check. Missing receipts require an explicit original-report link to a proven eligible underlying obligation. Integrity/unknown lifecycle/authority gaps, production failures, high/blocking findings and certification cannot defer.
- Keys bind profile, review cycle/boundary, item ID and relevant original evidence, not query time or generated output. Each approved item retains obligation, impact, owner, revisit condition and verbatim individual user approval. A separate per-item approval binds exact key/digest/terms; blanket approval or a reviewer claim is insufficient. These are cooperating recorded user choices, not authenticated chat origin.
- Only A `review_accepted → COMPLETED` may carry ordinary `advisor_decision`. Under runtime-then-ledger locks, recompute, retain exact assessment/decision/original/report closure, verify final-report/state debt parity and recheck before CAS. Keep raw non-pass visible; deferred never means passed. PRE, actual successful final testing, no unresolved production failure, current accepted review, settled work and knowledge reconciliation remain required.
- Historical A readers replay retained values with shared JS item/eligibility validation, not today's Git or mutable ledger. Identical accepted keys do not ask again; changed evidence/new observations do. Finalized history is never rewritten by stop or reopened questions.
- `session-answer` retains independently verified individual choices as external decision pointers, not workflow transitions. Reopen and optional `completion-assessment --decision` revalidate exact eligible keys, evidence and per-item approvals; new/changed keys remain unanswered. Prompt/pending-notice presentation and unassigned inventory do not alter approval identity.

- S debt is not success. `evaluate_deferred_items` is one evaluator for A and non-A workflows: it keys items by workflow, source gate/cycle/boundary, original obligation ID and evidence digest, and needs an eligible underlying obligation, nonblocking severity, known lifecycle, exact user approval and intact evidence (rechecked before CAS and on replay). It never rewrites advisor A raw verdicts, enrollment or stops.
- Raw role event and receipt are evaluated first and kept; the effective gate is derived only afterwards (required set minus verified item decisions), recorded in transition audit with the raw event, and never sets `last_result` or ordinary success. Completion still needs a real POST run or completed independent review. `knowledge_core.prepare(review)`, `complete` and the retained `knowledge_recovery.historical` COMPLETED reader evaluate the same predicate (`s_deferred_gate`): a raw failed gate counts only when its exact verified defer decisions cover it; the raw outcome stays failed.

## Reasons and decisions

A ledger cannot reliably journal its own corruption or failed write. Independent session storage keeps uncertainty discoverable without granting authority. One selection commit prevents core/advisor split-brain; retaining original provenance protects recovery after escape. Creation-pinned completion policy prevents existing delivery records from acquiring new privileges. Retained item-level choices preserve actual evidence and debt rather than manufacturing a successful raw verdict.

## Known pitfalls

- A hook returning no block is not proof that downstream dispatch occurred; installed acceptance must observe task/lifecycle and continuation.
- Console output alone does not prove interactive visibility. Session notices and structured headless output require installed interactive/headless/reopen acceptance before activation.
- A missing call ID is not no-start proof. A warning occurrence ID never substitutes for native identity.
- An unwritable store cannot promise reopen durability. Preserve in-process diagnostics and disclose loss; selection persistence failure means no confirmed detach.
- A warning stays an open completion item until authoritatively settled, including in observe/unenrolled workflows (which add no checkpoint obligations): D4 by the ledger recording the exact terminal dispatch, D2/D3/D5 by a clean checkpoint/enforce verdict, or by an explicit user acknowledgement recorded through `session-answer`: an `advisor-completion-decision/v1` whose every entry has `action: acknowledge` for one warning item, backed by an individual `advisor-item-approval/v1` (`source: user`, exact `user_message`). The item key binds the exact warning occurrence and record digest, so a changed warning or review boundary reopens it. Agent-authored repair notes never settle a warning; the original warning is never rewritten.
- A new source or changed review/approval invalidates the affected item. Never reuse approval by mutable concern ID alone, across cycles, or for an unassigned warning against an arbitrary workflow.
- A waiting dispatch-return or old cancellation text is not current-frontier settlement. CODE_REVIEW/REMEDIATION use their existing settled cancellation, not invented BLOCKED resume edges. Otherwise detach/quarantine and separately approve an isolated successor.
- Ship compatible JS/Python readers/contracts together, quiesce incompatible writers and restart only at an authorized settled frontier. Fresh A creation/session-hook activation remains operationally held pending installed acceptance. Never hot-swap this delivery; rollback retains journals, debt and original recovery through drain/quarantine.

## Entry points

- `.agents/scripts/advisor-session.mjs`: canonical identity, immutable selection/binding intents, warning/question records, inventory and retained detached holds.
- `.omp/extensions/advisor-reconciliation-gate.mjs`: essential detach/bind tools, independent dispatch order, lifecycle-safe diagnostics, stop/reopen surfacing.
- `.agents/scripts/advisor-reconciliation-core.mjs`: separate discovery/matches, active lookup, ledger CAS, native inventory/reviewer markers and one-shot collection.
- `.agents/scripts/advisor-reconciliation-enforcement.mjs`: unchanged raw verdicts, fresh enrollment checks, exact assessment/item identity and retained eligibility replay.
- `.agents/scripts/advisor-reconcile.mjs`: ledger-independent session inventory, completion assessment and retained-assessment verification.
- `.agents/scripts/advisor_reconciliation_runtime.py`: bootstrap identity, exact individual disposition, terminal fencing/snapshots and retained reader; `validate_runtime_state.py` and the common runtime schema expose that contract to persisted validation.
- `.agents/scripts/knowledge-native-guard.mjs`: exact active arming, retained native authority and independent lifecycle proof.
- S: `advisor_reconciliation_runtime.evaluate_deferred_items` and the effective gate in `knowledge_stage_evidence.py`/`knowledge_transition.py`.
- [Runtime exit inventory](../../../.agents/orchestration/contracts/RUNTIME_CONTRACT.md#read-only-runtime-exit-inventory): dated read-only accounting and individually authorized prerequisites, not live incident intervention.

## Not yet surveyed

Installed OMP notification delivery, interactive/headless continuation, restart behavior, Windows/Linux process-barrier races and matching-revision CI remain independent acceptance work. This capability does not implement enforce certification, general deferral, extra retry budget, new recovery authority, automatic checkout provisioning or historical backfill.

## Change history

- [Workflow-scoped settlement and takeover limits](../../../.agents/plans/2026-12-18-worktree-lock-removal/).

- [Distinguished provisional S candidates from native inventory](../../../.agents/plans/2026-12-16-retire-b-f/).

- Added shared S item/debt evaluation and raw-versus-effective gate interpretation, now applied through review preparation, completion and retained replay: [approved slice-3 plan](../../../.agents/plans/2026-12-12-flexible-guards/slice-3/implementation-plan.md).

- Added durable session escape/diagnostics and creation-pinned evidence-bound advisor completion: [approved slice-2 plan](../../../.agents/plans/2026-12-12-flexible-guards/slice-2/implementation-plan.md).
