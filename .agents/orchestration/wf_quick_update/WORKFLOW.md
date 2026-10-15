# Quick Update Workflow

- **Workflow name:** `wf_quick_update`
- **State model:** [`state-model.md`](./state-model.md)

## Purpose

Use this workflow for small, bounded code or configuration updates that are not new features and can reach implementation faster by reducing planning ceremony without reducing context quality or delivery quality.

The workflow is **low-ceremony, not low-context**:

- `req_analyzer` still normalizes the request and identifies missing or ambiguous requirements.
- `explorer` is dispatched when repository evidence is needed, but exploration is targeted to concrete context gaps instead of broad architecture discovery.
- `planner` still owns the solution and verification plan, but persists a compact four-artifact planning set instead of a full architecture-oriented plan.
- `implementer`, `tester`, and `code_reviewer` keep the standard production-mutation, verification, review, remediation, retest, and re-review boundaries. `tester` also owns the minimal spec-first baseline in `PRE_IMPLEMENT_TESTING`.

Do not use this workflow for a new user/system capability or when material public-contract, compatibility, schema/data, security, concurrency, distributed-state, dependency, infrastructure, or deployment risk is already known.

## Flow

```text
QUICK_ANALYSIS (req_analyzer)
  -> CONTEXT_ASSESSMENT (main)
      -> QUICK_PLANNING (planner)
      -> TARGETED_EXPLORATION (explorer) -> QUICK_PLANNING
  -> PLAN_REVIEW (explicit user approval)
  -> PRE_IMPLEMENT_TESTING (tester; minimal spec-first baseline, empty manifest when zero-obligation)
  -> IMPLEMENTATION (implementer)
  -> TESTING (tester)
  -> CODE_REVIEW (code_reviewer)
      -> COMPLETED
      -> REMEDIATION (detecting check present) -> TESTING -> CODE_REVIEW
      -> PRE_IMPLEMENT_TESTING (detecting check missing) -> REMEDIATION -> TESTING -> CODE_REVIEW
```

`CONTEXT_ASSESSMENT` does not design the solution. It only decides whether the normalized request already provides enough verified planner context or whether a focused explorer pass is required.

At `CONTEXT_ASSESSMENT`, apply existing clarification, eligibility, risk, and blocker guards first. If planner readiness remains genuinely ambiguous, prefer available lightweight semantic decision support under the shared orchestration guidance. Ask whether verified requirement and repository context are sufficient for a safe `quick_execution_brief` without more inspection. The advice may inform routing, but `context_sufficient` still requires verified planner context and `exploration_required` requires a concrete repository gap. Otherwise use normal assessment; escalation remains under existing rules.

`PRE_IMPLEMENT_TESTING` follows `PLAN_REVIEW --approved--` and every production/mixed remediation approval; it never skips, even for zero-obligation scope. `spec_or_scope_change_required` returns to `QUICK_PLANNING` (implementation source) or `REMEDIATION_APPROVAL` (remediation source). `plan_revision_ready` re-enters PRE without approval only while quick eligibility still holds and the delta stays inside approved scope and expected results; otherwise use `quick_plan_ready` to `PLAN_REVIEW` or `escalate_to_standard`. The two-phase contract and legacy-record policy live in [`ORCHESTRATOR.md`](../contracts/TESTING_CONTRACT.md#two-phase-testing-contract).

## Planning contract

`req_analyzer` produces a concise `quick_update_brief`. When needed, `explorer` resolves only the repository questions required for safe planning. `planner` then persists four compact Markdown artifacts: a spec (requirements, goals, settled decisions), an implementation plan, ordered tasks, and a separate verification plan. The implementation plan contains the `quick_execution_brief` below and excludes verification-plan content:

```yaml
quick_execution_brief:
  objective: <one bounded change objective>
  source_context_refs: []
  expected_behavior: []
  change_map:
    - target: <file/module/component>
      symbols: []
      action: create | modify | remove | inspect
      intent: []
      notes: []
  preserve: []
  constraints: []
  risk_check:
    level: low
    escalation_triggers: []

verification_plan:
  objective: <what verification proves>
  cases: []
```

Keep `verification_plan` separate from `quick_execution_brief`. The brief guides `implementer` by target, intent, preservation constraints, and material notes; it must not pre-write routine code. Code/pseudocode is included only for a non-obvious correctness constraint. Runtime persistence remains JSON; YAML is only a compact model-facing representation when dispatching these artifacts. An explicit user no-write request is the only handoff-only exception.

## Eligibility and escalation

Continue the quick workflow only while the evidence supports a bounded, deterministic, low-risk non-feature change. Missing repository context may be resolved with `TARGETED_EXPLORATION`; missing requirement or expected-behavior context returns to clarification.

Escalate when evidence reveals a new capability, unresolved broad root-cause investigation, public contract/compatibility change, schema or migration work, dependency change, security boundary, transaction/concurrency concern, messaging/cache/distributed-state impact, infrastructure/deployment impact, unexpectedly broad scope, or verification that requires unapproved product assumptions.

When quick eligibility stops holding, transition to `DEFERRED`, record the recommended standard workflow, and reuse all gathered context/artifacts:

- defect/root-cause work -> `wf_bug_resolving`;
- broader/new behavior -> `wf_feature_development`;
- review-led work on an existing change set -> `wf_code_review`.

This does not replace `QUICK_FIX_PLANNING` inside `wf_bug_resolving`. That path remains useful when a defect first needs normal investigation and is only later proven to have a localized low-risk fix.

## Quality gates

Plans map approved verification obligations to existing checks and coverage gaps; the orchestrator sends the selected mapping and actual delta inline to the tester for the `PRE_IMPLEMENT_TESTING` baseline and again for the final `TESTING` gate.

Selected verification cases require either current execution or valid same-workflow reuse evidence. Legacy freshness defaults to `fresh_required`; missing or invalid evidence executes or blocks before review.

Per-cycle scope construction follows the shared [`TEST_SCOPE_SELECTOR.md`](../contracts/TEST_SCOPE_SELECTOR.md). Quick-update eligibility does not weaken impact discovery. The initial semantic-resolver mode is `disabled`; shadow only for a recorded calibration objective with an eligible bounded frontier. Optional shadow assessment may add semantic/policy provenance for bounded ambiguous `impact_based` candidates, but it must not change the baseline execution scope. Resolver failure follows the selector's conservative fallback and does not block `TESTING`.

- Explicit user approval is mandatory before workspace mutation.
- `implementer` owns production/runtime mutation and compile/build validation.
- `tester` owns approved test-only artifacts, the minimal PRE baseline, and the orchestrator-selected focused final test scope; broad regression is conditional rather than the default. PRE results and `implementation_feedback` never satisfy `tests_passed`.
- Before tester dispatch, the orchestrator derives `test_execution_plan` from the approved verification intent plus the actual implementation/remediation delta.
- Passing tests must route to `code_reviewer` before completion.
- Production remediation must be retested and re-reviewed.
- Test-only review findings return to `TESTING`.
- Scope-expanding review findings require explicit remediation approval.
- Quick planning never compensates for missing context or weakens these gates.

The Markdown state model (`state-model.md`) is authoritative for states, transitions, guards, runtime template, and escalation semantics.
