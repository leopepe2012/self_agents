# Feature Development Workflow

- **Workflow name:** `wf_feature_development`
- **State model:** [`state-model.md`](./state-model.md)

## Purpose

Use this workflow to deliver a new feature, feature enhancement, or approved behavior-changing technical capability from clarified requirements through implementation and review.

The workflow supports an optional design phase. The orchestrator skips design only when the requirement does not affect user experience, interaction behavior, visual structure, or design-system contracts.

## Agents

- `req_analyzer`: normalizes the feature requirements, identifies missing information, and reviews supplied implementation plans for reuse.
- `explorer`: maps the relevant codebase, project constraints, and implementation surfaces.
- `uiux_designer`: produces or updates design artifacts when design is required.
- `planner`: creates a plan only when needed, or revises a reviewed supplied plan while preserving valid content; planning is expressed as an outcome-oriented change map rather than a code-level implementation recipe, and code-changing plans include a tester-consumable `verification_plan`.
- `implementer`: exclusively performs approved production code-related changes, any documentation/comments required by the risk-based documentation policy, and compile/build validation.
- `tester`: owns both testing phases. In `PRE_IMPLEMENT_TESTING` it creates or normalizes the minimal spec-first baseline from the approved `verification_plan`; in `TESTING` it re-assesses that baseline against the actual delta, executes the approved verification plan, and returns result/cause/evidence.
- `code_reviewer`: reviews the resulting Git change set and returns actionable findings.


Optional partitioned PRE verification uses the shared tester-owned canonical aggregation barrier in [`TESTING_CONTRACT.md`](../contracts/TESTING_CONTRACT.md#partitioned-pre-integration-and-recovery); no partial worker outcome authorizes a workflow transition. The standard single-tester PRE path remains valid.

## Flow

### Requirement and design

```text
+-------+
| START |
+---+---+
    |
    v
+----------------------+
| REQUIREMENT_ANALYSIS |
+----------+-----------+
           |
           | requirements_ready
           v
+----------------------+
| CODEBASE_EXPLORATION |
+----------+-----------+
           |
      +----+------------------------+
      |                             |
      | design_required             | design_not_required
      v                             v
+-------------+<---------------+  +----------+
|   DESIGN    |                |  | PLANNING |
+------+------+                |  +----------+
       |                       |
       | design_ready          | changes_requested
       v                       |
+---------------+--------------+
| DESIGN_REVIEW |
+-------+-------+
        |
        | approved
        v
+----------+
| PLANNING |
+----------+
```


### Reusing a supplied implementation plan

```text
+----------------------+
| REQUIREMENT_ANALYSIS |
+----------+-----------+
           |
           | supplied plan reviewed
           v
+----------------------+
| CODEBASE_EXPLORATION |
+----------+-----------+
           |
           | provided_plan_ready
           v
+-------------+
| PLAN_REVIEW |
+-------------+
```

When design is required, `provided_plan_ready` may route from `DESIGN_REVIEW` to `PLAN_REVIEW` only after the approved design remains covered by the supplied plan. Otherwise `planner` revises the existing plan. For code-changing work, direct plan reuse also requires a tester-consumable verification scope with deterministic expected results.

### Planning granularity

Feature planning follows the canonical planner granularity contract. A full feature plan may contain substantial architecture and cross-module decisions, but additional complexity does not justify pre-writing routine implementation code.

The plan should identify the solution approach, affected modules/files/symbols, target responsibilities, dependencies/order where material, invariants/constraints, and special risks. Leave statement-level control flow, ordinary object construction, local variable choices, boilerplate, and repository-standard coding details to `implementer`.

Use minimal code/pseudocode only when a non-obvious contract or correctness constraint cannot be communicated as precisely in prose. Keep the `verification_plan` deterministic even when implementation guidance is concise.

### Planning and approval

```text
+----------+<---------------------------+
| PLANNING |                            |
+----+-----+                            |
     |                                  |
     | plan_ready                       | changes_requested
     v                                  |
+-------------+-------------------------+
| PLAN_REVIEW |
+------+------+ 
       |
  +----+------------------+
  |                       |
  | approved              | rejected
  v                       v
+-----------------------+   +-----------+
| PRE_IMPLEMENT_TESTING |   | CANCELLED |
+-----------------------+   +-----+-----+
                                  |
                                  v
                              +---+---+
                              |  END  |
                              +-------+
```

### Pre-implementation testing

```text
PLAN_REVIEW --approved--> PRE_IMPLEMENT_TESTING <-- plan_revision_ready -- PLANNING
                              |   ^
                              |   +-- test_artifact_failure (stays in PRE)
                              |
                              +-- baseline_ready (source=IMPLEMENTATION) --> IMPLEMENTATION
                              +-- baseline_ready (source=REMEDIATION) -----> REMEDIATION
                              +-- spec_or_scope_change_required (IMPL) ----> PLANNING
                              +-- spec_or_scope_change_required (REMED) ---> REMEDIATION_APPROVAL
                              +-- pre_testing_blocked ---------------------> BLOCKED
```

Approval never bypasses `PRE_IMPLEMENT_TESTING`, including zero-obligation scope: PRE then runs with an empty manifest and a recorded `zero_obligation_rationale`. `baseline_ready` confirms manifest/artifact readiness only; it is not behavior-correctness or final evidence. The two-phase contract, observation classification, and legacy-record policy live in [`ORCHESTRATOR.md`](../contracts/TESTING_CONTRACT.md#two-phase-testing-contract).

### Implementation and testing

```text
+----------------+<---------------------------+
| IMPLEMENTATION |                            |
+-------+--------+                            |
        |                                     |
        | implementation_ready                | production_failure
        | compile_validation=passed           | source=IMPLEMENTATION
        v                                     |
+---------+-----------------------------------+
| TESTING |
+----+----+
     |
     | tests_passed
     v
+-------------+
| CODE_REVIEW |
+-------------+
```

Compile/build failure remains in `IMPLEMENTATION`; it does not advance to `TESTING`. Planned behavioral verification belongs to `tester`, not `implementer`.
Before dispatching `tester`, the orchestrator derives a focused `test_execution_plan` from the approved verification intent and the actual implementation/remediation delta. Direct acceptance checks run first, impacted regression runs only for verified affected surfaces, and broad regression remains conditional on explicit blast-radius or risk triggers. Remediation cycles are re-scoped from the remediation delta instead of replaying the original full test scope.
Per-cycle scope construction follows the shared [`TEST_SCOPE_SELECTOR.md`](../contracts/TEST_SCOPE_SELECTOR.md). The initial semantic-resolver mode is `disabled`; shadow only for a recorded calibration objective with an eligible bounded frontier. Optional shadow assessment may add semantic/policy provenance for bounded ambiguous `impact_based` candidates, but it must not change the baseline execution scope. Resolver failure follows the selector's conservative fallback and does not block `TESTING`.


Tester-owned and blocked failures route separately:

```text
+---------+<----------------------+
| TESTING |                       |
+----+----+                       |
     |                            | test_artifact_failure
     | testing_blocked            |
     v                            |
+---------+                       |
| BLOCKED |-----------------------+
+---------+  resume_testing after blocker resolution
```

`testing_blocked` covers environment/tooling failures, verification-plan gaps, and unknown failures that require evidence before choosing a mutation owner. A `production_failure` returns to `IMPLEMENTATION` only for `source=IMPLEMENTATION`; failures discovered after production or test-only remediation route to `REMEDIATION`.

### Review and remediation

Review findings are routed by both ownership and approval scope.

```text
CODE_REVIEW
  |
  +-- review_accepted ------------------------------------> COMPLETED
  |
  +-- production/mixed finding within approved scope, detecting check present --> REMEDIATION
  |
  +-- production/mixed finding within approved scope, detecting check missing --> PRE_IMPLEMENT_TESTING
  |
  +-- test-only finding within approved verification ----> TESTING
  |
  +-- finding expands production or verification scope --> REMEDIATION_APPROVAL
                                                            |
                                                            +-- approved production/mixed --> PRE_IMPLEMENT_TESTING
                                                            |
                                                            +-- approved test-only --------> TESTING
                                                            |
                                                            +-- rejected/deferred ---------> BLOCKED
```

A remediation scope expansion includes a newly affected module or artifact outside the approved scope, a new API/contract or behavior change, schema or migration work, dependency or production configuration changes, infrastructure/security boundary changes, a materially larger blast radius, or additional mandatory verification not covered by the approved verification scope.

Contained findings do not require duplicate user approval. Scope-expanding findings must not be silently remediated; the orchestrator records the requested delta and presents it for explicit user approval. Test-only remediation remains tester-owned, and production/runtime remediation remains implementer-owned.
### Clarification routing

```text
+----------------------+
| REQUIREMENT_ANALYSIS |
+----------+-----------+
           |
           | clarification_needed
           v
+------------------------+
| CLARIFICATION_REQUIRED |
+-----------+------------+
            |
       +----+-------------------+
       |                        |
       | clarification_received | cancelled
       v                        v
+----------------------+  +-----------+
| RESUME STATE ROUTING |  | CANCELLED |
+----+------------+----+  +-----+-----+
     |            |             |
     v            v             v
+----------------------+  +----------+  +-----+
| REQUIREMENT_ANALYSIS |  | PLANNING |  | END |
+----------------------+  +----------+  +-----+
```

### Blocked-state recovery

```text
+------------------+
| ANY ACTIVE STATE |
+--------+---------+
         |
         | blocked
         v
+---------+
| BLOCKED |
+----+----+
     |
     v
+----------------------+
| RESUME STATE ROUTING |
+--+---------+--------+-+
   |         |        |
   v         v        v
+----------------------+  +----------+  +----------------+
| REQUIREMENT_ANALYSIS |  | PLANNING |  | IMPLEMENTATION |
+----------------------+  +----------+  +----------------+
```

Testing-specific recovery adds:

```text
+---------+
| BLOCKED |
+----+----+
     |
     | resume_testing
     v
+---------+
| TESTING |
+---------+
```

PRE-specific recovery: `pre_testing_blocked` records `execution.blocker.resume_target: PRE_IMPLEMENT_TESTING`; only `resume_pre_testing` resumes it, never `resume_testing` or `resume_remediation`.

### Blocked-state cancellation

```text
+---------+
| BLOCKED |
+----+----+
     |
     | cancelled
     v
+-----------+
| CANCELLED |
+-----+-----+
      |
      v
+-----+
| END |
+-----+
```

## Key Gates

Plans map approved verification obligations to existing checks and coverage gaps; the orchestrator sends the selected mapping and actual delta inline to the tester for the `PRE_IMPLEMENT_TESTING` baseline and again for the final `TESTING` gate.

Selected verification cases require either current execution or valid same-workflow reuse evidence. Legacy freshness defaults to `fresh_required`; missing or invalid evidence executes or blocks before review.

- Requirements must be normalized before exploration.
- Design must be approved when the feature affects UI/UX or design-system behavior.
- A reviewed supplied plan must be reused when it remains valid; `planner` is used only for targeted revision or replacement supported by evidence. Code-changing plans must include an executable verification scope for `tester`.
- The implementation plan must receive explicit user approval. The orchestrator owns that workflow approval; write-owning agents verify the recorded approval rather than requesting it again.
- Review remediation may proceed without another approval only when the accepted finding remains fully contained in the recorded production and verification scopes. Any scope delta requires `REMEDIATION_APPROVAL`.
- Production code-related writes must be performed by `implementer`; approved test-only writes and planned behavioral verification are owned by `tester`, never by the main agent.
- `implementer` must return a risk-based documentation/comment assessment for changed production logic; required durable context must be present, while trivial/self-evident units may be marked `not_required` with rationale.
- Implementation/remediation must pass compile/build validation before tester handoff, and mandatory `TESTING` must pass before code review/re-review/completion.
- `PRE_IMPLEMENT_TESTING` runs after every production-scope approval and before every production mutation reached from approval or review, except a contained review finding with `approved_detecting_check_present`; tester `production_failure` and `BLOCKED` resume transitions return to implementer states directly. Final `TESTING` fresh-runs every direct base obligation; PRE results and `implementation_feedback` never satisfy `tests_passed`.
- Blocking code-review findings must be remediated, retested, and re-reviewed.

The Markdown state model (`state-model.md`) is authoritative for state definitions, metadata expectations, transition events, and guards.
