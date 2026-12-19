# Advisor reconciliation

## Purpose

Keep concerns and individual user decisions with the workflow and original review across host changes, independently of dispatch permission.

## Business rules and invariants

- Only an explicit `advisor_mode: checkpoint` on a new definition-6 delivery opts in. Bootstrap pins `advisor-completion/v1`, initial state and canonical ledger. No in-flight upgrade, automatic enrollment or new enforce mode.
- Reopen by workflow ID. Keep the original dispatch, attempt, child-session evidence and review cycle. Duplicate completion cannot advance the cycle again; late callbacks cannot settle a replacement. An S candidate is provisional until its matching committed resolution.
- `workflow-inventory` reads warnings, questions and answers under the workflow evidence directory independently of ledger health. Unassigned diagnostics are separate and cannot settle a workflow. Warnings do not override core, role, write or native checks. Unsafe association is skipped.
- After real reviewer finalization run one-shot `reconcile` and `check`. Incomplete collection leaves that review pending. A known-source checkpoint pass is not exhaustive certification.
- `completion-assessment` is read-only. Ask “Resolve now, or defer these eligible items individually?” Silence or repair intent does not settle evidence. Stop surfaces the question and retains its notice without advisor veto, collection, ledger mutation or history rewrite.
- A defer requires independently proven lifecycle, authority, approval and original evidence plus an eligible advisor obligation: unmet test obligation, Medium/Low finding, documentation/comment or environment check. Missing receipts require an explicit original-report link to a proven eligible underlying obligation. Integrity/unknown lifecycle/authority gaps, production failures, high/blocking findings and certification cannot defer.
- Keys bind profile, review cycle/boundary, item ID and relevant original evidence, not query time or generated output. Each approved item retains obligation, impact, owner, revisit condition and verbatim individual user approval. A separate per-item approval binds exact key/digest/terms; blanket approval or a reviewer claim is insufficient. These are cooperating recorded user choices, not authenticated chat origin.
- Only A `review_accepted → COMPLETED` may carry ordinary `advisor_decision`. Under runtime-then-ledger locks, recompute, retain exact assessment/decision/original/report closure, verify final-report/state debt parity and recheck before CAS. Keep raw non-pass visible; deferred never means passed. PRE, actual successful final testing, no unresolved production failure, current accepted review, settled work and knowledge reconciliation remain required.
- Historical A readers replay retained values with shared JS item/eligibility validation, not today's Git or mutable ledger. Identical accepted keys do not ask again; changed evidence/new observations do. Finalized history is never rewritten by stop or reopened questions.
- `workflow-answer` retains verified individual choices as decision pointers, not transitions. Reopen and `completion-assessment --decision` revalidate eligible keys, evidence and approvals. New or changed keys remain unanswered. Presentation and unassigned inventory do not alter approval identity.

- S debt is not success. `evaluate_deferred_items` is one evaluator for A and non-A workflows: it keys items by workflow, source gate/cycle/boundary, original obligation ID and evidence digest, and needs an eligible underlying obligation, nonblocking severity, known lifecycle, exact user approval and intact evidence (rechecked before CAS and on replay). It never rewrites advisor A raw verdicts, enrollment or stops.
- Raw role event and receipt are evaluated first and kept; the effective gate is derived only afterwards (required set minus verified item decisions), recorded in transition audit with the raw event, and never sets `last_result` or ordinary success. Completion still needs a real POST run or completed independent review. `knowledge_core.prepare(review)`, `complete` and the retained `knowledge_recovery.historical` COMPLETED reader evaluate the same predicate (`s_deferred_gate`): a raw failed gate counts only when its exact verified defer decisions cover it; the raw outcome stays failed.

## Reasons and decisions

A ledger cannot reliably journal its own corruption. Separate workflow inventory keeps uncertainty visible without granting authority. Creation-time policy and evidence-specific choices prevent a changed obligation from inheriting approval.

## Known pitfalls

- A hook returning no block is not proof that downstream dispatch occurred; installed acceptance must observe task/lifecycle and continuation.
- Console output alone does not prove interactive visibility. Session notices and structured headless output require installed interactive/headless/reopen acceptance before activation.
- A missing call ID is not no-start proof. A warning occurrence ID never substitutes for native identity.
- An unwritable store cannot promise reopen durability. Disclose `not_persisted` and preserve in-process diagnostics.
- A warning remains open until the exact dispatch or verdict proves repair, or the user individually acknowledges that occurrence through `workflow-answer`. Never mix acknowledgement with deferral or reuse choices across changed evidence.
- CODE_REVIEW and REMEDIATION require settled cancellation, not invented resume edges. Quarantine uncertainty and separately approve an isolated successor.

## Entry points

- `.agents/scripts/advisor-session.mjs`: workflow inventory, immutable warnings, questions and answer pointers.
- `.omp/extensions/advisor-reconciliation-gate.mjs`: main tools, native lifecycle correlation, stop and reopen.
- `.agents/scripts/advisor-reconciliation-core.mjs`: separate discovery/matches, active lookup, ledger CAS, native inventory/reviewer markers and one-shot collection.
- `.agents/scripts/advisor-reconciliation-enforcement.mjs`: unchanged raw verdicts, fresh enrollment checks, exact assessment/item identity and retained eligibility replay.
- `.agents/scripts/advisor-reconcile.mjs`: workflow inventory, answers, completion assessment and retained-assessment verification.
- `.agents/scripts/advisor_reconciliation_runtime.py`: bootstrap identity, exact individual disposition, terminal fencing/snapshots and retained reader; `validate_runtime_state.py` and the common runtime schema expose that contract to persisted validation.
- `.agents/scripts/knowledge-native-guard.mjs`: exact active arming, retained native authority and independent lifecycle proof.
- S: `advisor_reconciliation_runtime.evaluate_deferred_items` and the effective gate in `knowledge_stage_evidence.py`/`knowledge_transition.py`.
- [Runtime exit inventory](../../../.agents/orchestration/contracts/RUNTIME_CONTRACT.md#read-only-runtime-exit-inventory): dated read-only accounting and individually authorized prerequisites, not live incident intervention.

## Not yet surveyed

Installed OMP notification delivery, interactive/headless continuation, restart behavior, Windows/Linux process-barrier races and matching-revision CI remain independent acceptance work. This capability does not implement enforce certification, general deferral, extra retry budget, new recovery authority, automatic checkout provisioning or historical backfill.

## Change history

- [Workflow-scoped checkpoints and decisions](../../plans/2026-12-19-sessionless-workflow-authority/).

- [Workflow-scoped settlement and takeover limits](../../../.agents/plans/2026-12-18-worktree-lock-removal/).

- [Distinguished provisional S candidates from native inventory](../../../.agents/plans/2026-12-16-retire-b-f/).

- Added shared S item/debt evaluation and raw-versus-effective gate interpretation, now applied through review preparation, completion and retained replay: [approved slice-3 plan](../../../.agents/plans/2026-12-12-flexible-guards/slice-3/implementation-plan.md).

- Added durable session escape/diagnostics and creation-pinned evidence-bound advisor completion: [approved slice-2 plan](../../../.agents/plans/2026-12-12-flexible-guards/slice-2/implementation-plan.md).
