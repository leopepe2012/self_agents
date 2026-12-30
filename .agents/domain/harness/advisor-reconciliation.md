# Advisor reconciliation

## Purpose

Keep concerns and individual user decisions with the workflow and original review across host changes, independently of dispatch permission.

## Business rules and invariants

- Only an explicit `advisor_mode: checkpoint` on a new definition-6 delivery opts in; checkpoint or no enrollment are the only modes. Bootstrap pins `advisor-completion/v1`, initial state and canonical ledger. Retired `observe` and `enforce` ledgers fail closed without migration. No in-flight upgrade or automatic enrollment.
- Reopen by workflow ID. Keep the original dispatch, attempt, child-session evidence and review cycle. Duplicate completion cannot advance the cycle again; late callbacks cannot settle a replacement.
- `workflow-inventory` reads warnings, questions and answers under the workflow evidence directory independently of ledger health. Unassigned diagnostics are separate and cannot settle a workflow. Warnings do not override core, role, write or native checks. Unsafe association is skipped.
- After real reviewer finalization run one-shot `reconcile` and `check`. Incomplete collection leaves that review pending. A known-source checkpoint pass is not exhaustive certification.
- `completion-assessment` is read-only. Ask “Resolve now, or defer these eligible items individually?” Silence or repair intent does not settle evidence. Stop surfaces the question and retains its notice without advisor veto, collection, ledger mutation or history rewrite.
- A defer requires independently proven lifecycle, authority, approval and original evidence plus an eligible advisor obligation: unmet test obligation, Medium/Low finding, documentation/comment or environment check. Missing receipts require an explicit original-report link to a proven eligible underlying obligation. Integrity/unknown lifecycle/authority gaps, production failures, high/blocking findings and certification cannot defer.
- Keys bind profile, review cycle/boundary, item ID and relevant original evidence, not query time or generated output. Each approved item retains obligation, impact, owner, revisit condition and verbatim individual user approval. A separate per-item approval binds exact key/digest/terms; blanket approval or a reviewer claim is insufficient. These are cooperating recorded user choices, not authenticated chat origin.
- Only checkpoint `review_accepted → COMPLETED` may carry ordinary `advisor_decision`. Under runtime-then-ledger locks, recompute, verify final-report/state debt parity and [recheck before CAS](../../orchestration/contracts/ADVISOR_RECONCILIATION.md#terminal-publication). No copy of the basis is kept. Keep raw non-pass visible; deferred never means passed. PRE, actual successful final testing, no unresolved production failure, current accepted review, settled work and knowledge reconciliation remain required.
- A finished record is not assessed again. Identical accepted keys do not ask again; changed evidence/new observations do. Finalized history is never rewritten by stop or reopened questions.
- `workflow-answer` retains verified individual choices as decision pointers, not transitions. Reopen and `completion-assessment --decision` revalidate eligible keys, evidence and approvals. New or changed keys remain unanswered. Presentation and unassigned inventory do not alter approval identity.

## Reasons and decisions

A ledger cannot reliably journal its own corruption. Separate workflow inventory keeps uncertainty visible without granting authority. Creation-time policy and evidence-specific choices prevent a changed obligation from inheriting approval.

## Known pitfalls

- A hook returning no block is not proof that downstream dispatch occurred; installed acceptance must observe task/lifecycle and continuation.
- Console output alone does not prove interactive visibility. Session notices and structured headless output require installed interactive/headless/reopen acceptance before activation.
- A missing call ID is not no-start proof. A warning occurrence ID never substitutes for native identity.
- An unwritable store cannot promise reopen durability. Disclose `not_persisted` and preserve in-process diagnostics.
- A warning remains open until the exact dispatch or verdict proves repair, or the user individually acknowledges that occurrence through `workflow-answer`. Never mix acknowledgement with deferral or reuse choices across changed evidence.
- CODE_REVIEW and REMEDIATION require settled cancellation, not invented resume edges. Preserve uncertain work and separately approve an isolated successor.

## Entry points

- `.agents/scripts/advisor-session.mjs`: workflow inventory, immutable warnings, questions and answer pointers.
- `.omp/extensions/advisor-reconciliation-gate.mjs`: main tools, native lifecycle correlation, stop and reopen.
- `.agents/scripts/advisor-reconciliation-core.mjs`: separate discovery/matches, active lookup, ledger CAS, native inventory/reviewer markers and one-shot collection.
- `.agents/scripts/advisor-reconciliation-enforcement.mjs`: unchanged raw verdicts, checkpoint enrollment checks and exact assessment/item identity.
- `.agents/scripts/advisor-reconcile.mjs`: workflow inventory, answers and completion assessment.
- `.agents/scripts/advisor_reconciliation_runtime.py`: bootstrap identity, exact individual disposition, terminal fencing and the recheck before CAS; `validate_runtime_state.py` and the common runtime schema expose that contract to persisted validation.
- `.agents/scripts/knowledge-core-task-guard.mjs`: native lifecycle correlation consumed by the gate; advisor evidence never grants dispatch authority.
- [Runtime exit inventory](../../../.agents/orchestration/contracts/RUNTIME_CONTRACT.md#read-only-runtime-exit-inventory): dated read-only accounting and individually authorized prerequisites, not live incident intervention.

## Not yet surveyed

Installed OMP notification delivery, interactive/headless continuation, restart behavior, Windows/Linux process-barrier races and matching-revision CI remain independent acceptance work. This capability does not implement enforce or observe modes, general deferral, extra retry budget, new recovery authority, automatic checkout provisioning or historical backfill.

## Change history

- [Advisor evidence judged only at completion, without retained copies](../../plans/2026-12-26-guard-simplification-s6/).

- [Checkpoint-only advisor mode; retired native pilot guard and S debt evaluation](../../plans/2026-12-20-sessionless-phase2/).

- [Workflow-scoped checkpoints and decisions](../../plans/2026-12-19-sessionless-workflow-authority/).

- [Workflow-scoped settlement and takeover limits](../../../.agents/plans/2026-12-18-worktree-lock-removal/).

- [Distinguished provisional S candidates from native inventory](../../../.agents/plans/2026-12-16-retire-b-f/).

- Added shared S item/debt evaluation and raw-versus-effective gate interpretation, now applied through review preparation, completion and retained replay: [approved slice-3 plan](../../../.agents/plans/2026-12-12-flexible-guards/slice-3/implementation-plan.md).

- Added durable session escape/diagnostics and creation-pinned evidence-bound advisor completion: [approved slice-2 plan](../../../.agents/plans/2026-12-12-flexible-guards/slice-2/implementation-plan.md).
