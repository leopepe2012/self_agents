# Feature Development Workflow

- **Workflow name:** `wf_feature_development`
- **State model:** [`state-model.md`](./state-model.md)

Deliver a new feature, enhancement or approved behavior-changing technical capability from clarified requirements through review. The state model is authoritative for states, agents, events, guards and resume targets; this file adds the decisions to make on the way.

## Requirements and design

- Normalize requirements before exploration.
- Skip design only when the requirement does not affect user experience, interaction behavior, visual structure or design-system contracts. Otherwise the design needs explicit approval in `DESIGN_REVIEW` before planning.

## Planning and approval

- Reuse a reviewed supplied plan while it stays valid; use `planner` only for targeted revision or evidence-supported replacement. Direct reuse of a code-changing plan needs a tester-ready verification scope with deterministic expected results.
- When design is required, `provided_plan_ready` may go from `DESIGN_REVIEW` to `PLAN_REVIEW` only if the supplied plan still covers the approved design. Otherwise `planner` revises it.
- A plan names approach, affected modules/files/symbols, target responsibilities, material order, invariants and risks. More complexity does not justify writing routine code in advance. Use minimal pseudocode only for a non-obvious contract or correctness constraint that prose cannot state as precisely.
- The plan and scope need explicit user approval. The orchestrator owns it; writing agents verify the recorded approval and do not ask again.

## Preparation, PRE and implementation

- Approval enters `PREPARE_CODEBASE` only for valid nonempty `preparation_targets`, including required reconciliation. Missing or valid empty declarations without pending cleanup enter `PRE_IMPLEMENT_TESTING`. Only `codebase_prepared` advances preparation to PRE.
- PRE runs before initial implementation only and is tester-owned.
- `implementer` makes production changes and `tester` makes approved test-only changes and runs planned behavioral verification; the main agent does neither.
- A compile/build failure stays in `IMPLEMENTATION`. `implementer` returns a risk-based documentation/comment assessment: required durable context must exist; trivial units may be `not_required` with rationale.

## Final testing

- Build each final scope from approved intent and the actual delta with the shared [test scope selector](../contracts/TEST_SCOPE_SELECTOR.md). Run direct checks first, impacted regression only for verified affected surfaces, and broad regression only on an explicit trigger. Missing or invalid evidence executes or blocks before review.
- `production_failure` returns to `IMPLEMENTATION` only when `testing_source_state` is `IMPLEMENTATION`; after production or test-only remediation it goes to `REMEDIATION`.

## Review and remediation

Route findings by ownership and approved scope:

| Finding | Route |
|---|---|
| Production or mixed, inside approved scope | `REMEDIATION`, whether or not a detecting check exists |
| Test-only, inside approved verification scope | `TESTING` |
| Expands production or verification scope | `REMEDIATION_APPROVAL`, then the same owner route; rejected or deferred goes to `BLOCKED` |

- Contained findings need no second approval. Never remediate an expansion silently: record the requested delta and get explicit user approval.
- Expansion means a module or artifact outside approved scope, a new API/contract or behavior change, schema or migration work, dependency or production configuration changes, an infrastructure/security boundary change, a materially larger blast radius, or additional mandatory verification not covered by approval.
- Remediation compiles, passes `TESTING` and is reviewed again; it never returns to PRE. The tester adds or updates approved detecting checks during that `TESTING`. Blocking findings must be fixed, retested and re-reviewed before completion.
