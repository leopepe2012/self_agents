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


Optional partitioned PRE verification is dormant tooling governed by [`PRE_TEST_PARTITIONER.md`](../contracts/PRE_TEST_PARTITIONER.md); no partial worker outcome authorizes a workflow transition, and the standard single-tester PRE path remains the active default.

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
      -> REMEDIATION (detecting check missing) -> TESTING -> CODE_REVIEW
```

`CONTEXT_ASSESSMENT` does not design the solution. It only decides whether the normalized request already provides enough verified planner context or whether a focused explorer pass is required.

At `CONTEXT_ASSESSMENT`, apply existing clarification, eligibility, risk, and blocker guards first. If planner readiness remains genuinely ambiguous, prefer available lightweight semantic decision support under the shared orchestration guidance. Ask whether verified requirement and repository context are sufficient for a safe `quick_execution_brief` without more inspection. The advice may inform routing, but `context_sufficient` still requires verified planner context and `exploration_required` requires a concrete repository gap. Otherwise use normal assessment; escalation remains under existing rules.

**Shadow pilot branch (manual, opt-in):** only when the workflow carries the `jev_optional_dispatch=shadow_v1` opt-in note, follow [`JEV_OPTIONAL_DISPATCH_PILOT.md`](../contracts/JEV_OPTIONAL_DISPATCH_PILOT.md) at this state: guards -> baseline freeze -> optional call -> trace -> baseline event. Jev stays shadow-only and the baseline action remains the event; this is a manual advisory branch, not a hook or enforcement. Without the marker, the assessment above applies unchanged.

`PREPARE_CODEBASE` follows initial `PLAN_REVIEW --approved--` only for valid nonempty `preparation_targets` (including required reconciliation); missing or valid-empty declarations without pending cleanup enter `PRE_IMPLEMENT_TESTING`. Preparation blocks/resumes through `BLOCKED`, and only `codebase_prepared` advances it to tester-owned PRE. After review, production/mixed remediation proceeds directly to `REMEDIATION`; final `TESTING` updates missing approved checks. Initial PRE planning loops remain unchanged.

## Planning contract

`req_analyzer` produces `quick_update_brief`; `explorer` resolves specific repository gaps when needed. `planner` persists the usual four compact artifacts, following the canonical quick-update template in [`planner.md`](../../agent_instructions/planner.md). The `quick_execution_brief` remains an alias to `artifacts.implementation_plan`, not an extra file; for new packages its change-map entries use `CHG-001` and `requirement_refs: [REQ-001]`.

Keep the tester-consumable `verification_plan` in its own artifact; do not embed verification cases or routine code instructions in the brief. Runtime persistence remains JSON (YAML is model-facing only). Only an explicit user no-write request permits handoff-only planning.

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

Per-cycle scope construction follows the shared [`TEST_SCOPE_SELECTOR.md`](../contracts/TEST_SCOPE_SELECTOR.md). Quick-update eligibility does not weaken impact discovery. The initial semantic-resolver mode is `disabled` and the resolver contract is archived; shadow only for a recorded calibration objective with an eligible bounded frontier, and resolver failure follows the selector's conservative fallback without blocking `TESTING`.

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
