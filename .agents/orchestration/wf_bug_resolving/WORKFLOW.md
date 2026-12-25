# Bug Resolution Workflow

- **Workflow name:** `wf_bug_resolving`
- **State model:** [`state-model.md`](./state-model.md)

Use when existing behavior differs from an expected contract: defects, regressions, incident-driven fixes and small corrective updates. The state model is authoritative for states, agents, events, guards and resume targets; this file adds the decisions to make on the way.

## Diagnosis

- The bug brief separates facts, clues, hypotheses and missing evidence.
- Root cause needs evidence tied to an execution path, contract, state transition, data condition, configuration condition or deterministic local defect.
- Only a deterministic local issue with verified location, expected behavior and change condition may go from `BUG_ANALYSIS` straight to `COMPLEXITY_ASSESSMENT`.

## Planning Complexity Guide

Once evidence describes the defect and probable change condition, first check reuse of a reviewed supplied plan; otherwise classify before dispatching a planner. Before selecting a planning profile, and also when reusing a supplied plan, record in `planning`: `complexity` (`simple`, `standard`, `complex`), `risk_level` (`low`, `medium`, `high`), `mode` (`quick_fix`, `full`), `rationale` and `escalation_triggers`. Record the mode on every exit to planning or `PLAN_REVIEW`, `provided_plan_ready` included, so a later `changes_requested` or `spec_or_scope_change_required` returns to the right planning state.

### Supplied fix plan

Reuse a reviewed plan while it stays valid; do not replan merely to restate it. It may skip both planning states only when bug scope, root cause, risk and validation are verified and covered, it is normalized into the four artifacts, and code changes have a tester-ready verification scope with deterministic expected results. Otherwise `planner` revises it, or replaces it with explicit justification.

### Quick-fix planning

Select `QUICK_FIX_PLANNING` only when all hold:

- Actual and expected behavior are explicit.
- The affected file, symbol, mapping, assignment or configuration entry is known or directly verifiable.
- The change is localized and deterministic, normally a few files and one bounded behavior.
- Diff review, compile/build, lint/static checks or a focused behavior check validate it simply.
- There is no material compatibility, security, data, concurrency, distributed-system, deployment or migration risk.

Typical cases: a syntax error or invalid expression; a wrong constant, assignment, mapping, setter, condition or returned value; a non-breaking internal or optional field whose source, destination and serialization are established; a small configuration or metadata update with a known consumer and no infrastructure side effect.

The brief uses the compact [planner format](../../agent_instructions/planner.md): verified defect and expected behavior, focused change map and only material preservation, sequencing or side-effect risks. Checks stay in the separate `verification_plan`. Preserve IDs of supplied or approved plans.

Quick fix prefers `preferred_model: sonnet` and `preferred_reasoning_effort: medium` in `planning.execution_profile`. This is a preference: use a matching configured worker or supported per-dispatch model/effort, else the canonical `planner` (`fallback_agent_type`) limited to the quick-fix brief. Never edit agent files during an active instance merely to change a model. Save the selected profile and rationale in runtime state and `metadata.additional_context.notes`.

### Full planning

Select `FIX_PLANNING` with the canonical full profile when any applies:

- Root cause, affected path or expected behavior is uncertain.
- The change crosses modules, services, repositories or ownership boundaries.
- It affects a public API, external contract, schema, migration, stored data or backward compatibility.
- It touches authentication, authorization, secrets, security controls, transactions, concurrency, retries or idempotency.
- It changes Kafka or other messaging contracts, Redis/cache invalidation, distributed locks, scheduled jobs, infrastructure, deployment or dependencies.
- The blast radius is broad, rollback is hard, or validation needs several environments or coordinated consumers.

Add architecture, contract, migration, risk or sequencing detail only when material; leave routine coding to `implementer`.

### Mandatory escalation

Move immediately from `QUICK_FIX_PLANNING` to `FIX_PLANNING` when new evidence violates any quick-fix eligibility guard or reveals any full-planning condition. Never keep the light profile to save time. A simple path removes no user approval, compile/build validation, tester verification or review.

## Approval, preparation and implementation

- The quick-fix brief, reused, revised or full plan and its scope need explicit user approval. The orchestrator owns it; writing agents verify the recorded approval and do not ask again.
- Approval enters `PREPARE_CODEBASE` only for valid nonempty `preparation_targets`, including required reconciliation. Missing or valid empty declarations without pending cleanup enter `PRE_IMPLEMENT_TESTING`. Only `codebase_prepared` advances preparation to PRE.
- PRE runs before initial implementation only; prefer the bug reproducer as baseline.
- `implementer` makes production changes and `tester` makes approved test-only changes and runs planned behavioral verification; the main agent does neither.
- A compile/build failure stays in `IMPLEMENTATION`. Changed logic needs a risk-based documentation/comment assessment before review acceptance: required durable context must exist; trivial units may be `not_required` with rationale.

## Retest

- Build each final scope from approved intent and the actual delta with the shared [test scope selector](../contracts/TEST_SCOPE_SELECTOR.md). Run direct checks first, impacted regression only for verified affected surfaces, and broad regression only on an explicit trigger. Missing or invalid evidence executes or blocks before review.
- `production_failure` returns to `IMPLEMENTATION` only when `testing_source_state` is `IMPLEMENTATION`; after production or test-only remediation it goes to `REMEDIATION`.

## Review and remediation

- Inside approved scope, production or mixed findings go to `REMEDIATION`, whether or not a detecting check exists, and test-only findings to `TESTING`. They need no second approval.
- A finding that expands production or verification scope goes to `REMEDIATION_APPROVAL`: record the requested delta and get explicit user approval, never remediate it silently. Approved work follows the same owner route; rejected or deferred goes to `BLOCKED`.
- Expansion means a module or artifact outside approved scope, a new API/contract or behavior change, schema or migration work, dependency or production configuration changes, an infrastructure/security boundary change, a materially larger blast radius, or additional mandatory verification not covered by approval.
- Remediation compiles, passes `TESTING` and is reviewed again; it never returns to PRE. The tester adds or updates approved detecting checks during that `TESTING`. Blocking findings must be fixed, retested and re-reviewed before completion.
