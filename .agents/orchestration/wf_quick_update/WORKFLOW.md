# Quick Update Workflow

- **Workflow name:** `wf_quick_update`
- **State model:** [`state-model.md`](./state-model.md)

Use for small, bounded code or configuration updates that are not new features. The workflow is **low-ceremony, not low-context**: it shortens planning, never context or quality gates. The state model is authoritative for states, agents, events, guards and escalation; this file adds the decisions to make on the way.

## Eligibility and escalation

- Continue only while evidence supports a bounded, deterministic, low-risk, non-feature change.
- Escalate on a new user/system capability, unresolved broad root-cause investigation, public-contract or compatibility change, schema/data or migration work, dependency change, security boundary, transaction/concurrency concern, messaging/cache/distributed-state impact, infrastructure/deployment impact, unexpectedly broad scope, or verification that needs unapproved product assumptions.
- When eligibility fails, enter `DEFERRED`, record the recommended workflow and reuse all gathered artifacts: defect or root-cause work → `wf_bug_resolving`; broader or new behavior → `wf_feature_development`; review-led work on an existing change set → `wf_code_review`.
- This does not replace `QUICK_FIX_PLANNING` in `wf_bug_resolving`, for defects that need normal investigation first.

## Context sufficiency

- `CONTEXT_ASSESSMENT` decides only whether verified requirement and repository context is enough for a safe `quick_execution_brief`; it never designs the solution. Apply clarification, eligibility, risk and blocker guards first.
- `context_sufficient` needs verified planner context. `exploration_required` needs a concrete repository gap; explore only that gap. Missing requirement or expected-behavior context returns to clarification.
- If readiness stays genuinely ambiguous, prefer available lightweight semantic advice on that one question; it may inform but not replace these conditions. Without it assess normally.
- **Shadow pilot (manual, opt-in):** only with the `jev_optional_dispatch=shadow_v1` opt-in note, follow [`JEV_OPTIONAL_DISPATCH_PILOT.md`](../contracts/JEV_OPTIONAL_DISPATCH_PILOT.md) here: guards → baseline freeze → optional call → trace → baseline event. Jev stays shadow-only and the baseline action remains the event.

## Planning and approval

- `planner` persists four compact artifacts per the quick-update template in [`planner.md`](../../agent_instructions/planner.md). `quick_execution_brief` is an alias of `artifacts.implementation_plan`, not an extra file. New packages use `CHG-001` with `requirement_refs: [REQ-001]`.
- Keep `verification_plan` separate; put no verification cases or routine code in the brief. Runtime JSON is canonical, YAML only model-facing. Only an explicit user no-write request permits handoff-only planning.
- Explicit user approval is mandatory before production or test mutation. Quick planning never compensates for missing context or weakens a gate.
- Approval enters `PREPARE_CODEBASE` only for valid nonempty `preparation_targets`, including required reconciliation. Missing or valid empty declarations without pending cleanup enter `PRE_IMPLEMENT_TESTING`. Only `codebase_prepared` advances preparation to PRE.

## Testing, review and remediation

- `implementer` owns production changes and compile/build validation. `tester` owns approved test-only artifacts, the minimal PRE baseline and the selected final tests. PRE results and `implementation_feedback` never satisfy `tests_passed`.
- Build each final scope from approved intent and the actual delta with the shared [test scope selector](../contracts/TEST_SCOPE_SELECTOR.md) and send mapping and delta inline to the tester. Eligibility does not weaken impact discovery; broad regression is conditional. Missing or invalid evidence executes or blocks before review.
- Passing tests go to `code_reviewer` before completion. In-scope production or mixed findings go to `REMEDIATION`, whether or not a detecting check exists; the tester adds missing approved checks in `TESTING`. Test-only findings return to `TESTING`.
- Scope-expanding findings need explicit remediation approval. All remediation is retested and re-reviewed and never returns to PRE.
