# Bug Resolution Workflow

- **Workflow name:** `wf_bug_resolving`
- **State model:** [`state-model.md`](./state-model.md)

## Purpose

Use this workflow when existing behavior differs from an expected contract, including defects, regressions, incident-driven fixes, and small corrective updates.

The workflow separates verified bug facts from technical clues and root-cause hypotheses. It also selects between a lightweight quick-fix planning path and a full planning path according to evidence, change scope, and operational risk.

## Agents

- `req_analyzer`: extracts bug facts and reviews supplied fix or implementation plans for reuse.
- `explorer`: traces affected code paths, dependencies, and possible blast radius.
- `planner`: creates a plan only when needed, or revises a reviewed supplied plan using the selected complexity profile; both quick and full plans use an outcome-oriented change map instead of routine code-level instructions, and code-changing plans include a tester-consumable `verification_plan`.
- `implementer`: exclusively applies the approved production fix, adds documentation/comments required by the risk-based documentation policy, and performs compile/build validation.
- `tester`: owns both testing phases. In `PRE_IMPLEMENT_TESTING` it creates or normalizes the minimal spec-first baseline, preferring the bug reproducer; in `TESTING` it re-assesses that baseline against the actual delta, executes the approved regression/functional verification plan, and returns result/cause/evidence.
- `code_reviewer`: reviews the fix for regressions, side effects, and unresolved findings.


Optional partitioned PRE verification uses the shared tester-owned canonical aggregation barrier in [`TESTING_CONTRACT.md`](../contracts/TESTING_CONTRACT.md#partitioned-pre-integration-and-recovery); no partial worker outcome authorizes a workflow transition. The standard single-tester PRE path remains valid.

## Flow

### Analysis and complexity selection

```text
+-------+
| START |
+---+---+
    |
    v
+--------------+
| BUG_ANALYSIS |
+------+-------+
       |
  +----+------------------------------------------+
  |                                               |
  | bug_brief_ready                               | quick_fix_candidate
  v                                               |
+--------------------+                            |
| IMPACT_EXPLORATION |<----------------------+    |
+---------+----------+                       |    |
          |                                  |    |
          | impact_mapped                    | more_evidence_needed
          v                                  |    |
+-----------------------+--------------------+    |
| ROOT_CAUSE_ASSESSMENT |                         |
+-----------+-----------+                         |
            |                                     |
            | evidence_sufficient                 |
            +------------------+------------------+
                               |
                               v
                  +-----------------------+
                  | COMPLEXITY_ASSESSMENT |
                  +-----------------------+
```


### Reusing a supplied fix plan

```text
+--------------+
| BUG_ANALYSIS |
+------+-------+
       |
       | supplied plan reviewed
       v
+-----------------------+
| COMPLEXITY_ASSESSMENT |
+-----------+-----------+
            |
            | provided_plan_ready
            v
+-------------+
| PLAN_REVIEW |
+-------------+
```

The supplied plan may bypass both planning states only when verified bug scope, root cause, risk, and validation are covered. For code-changing work, validation must include a tester-consumable verification scope with deterministic expected results. Otherwise `planner` revises the existing plan or replaces it with explicit justification. `COMPLEXITY_ASSESSMENT` records `planning.mode` (`quick_fix` or `full`) on this route too (`provided_plan_ready` guard `planning_mode_recorded`), so a later `changes_requested` or `spec_or_scope_change_required` routes to the right planning state.

### Planning mode selection

```text
+-----------------------+
| COMPLEXITY_ASSESSMENT |
+----------+------------+
           |
      +----+---------------------------+
      |                                |
      | quick_fix_selected             | full_planning_selected
      v                                v
+--------------------+          +----------------+
| QUICK_FIX_PLANNING |          |  FIX_PLANNING  |
+---------+----------+          +--------+-------+
          |                              |
          | quick_plan_ready             | plan_ready
          +---------------+--------------+
                          |
                          v
                    +-------------+
                    | PLAN_REVIEW |
                    +-------------+
```

### Quick-fix escalation

```text
+--------------------+
| QUICK_FIX_PLANNING |
+---------+----------+
          |
          | escalate_to_full_planning
          v
+----------------+
|  FIX_PLANNING  |
+----------------+
```

### Plan review and revision

```text
+-------------+
| PLAN_REVIEW |
+------+------+ 
       |
  +----+-------------------+
  |                        |
  | approved               | rejected
  v                        v
+-----------------------+    +-----------+
| PRE_IMPLEMENT_TESTING |    | CANCELLED |
+-----------------------+    +-----+-----+
                                   |
                                   v
                               +---+---+
                               |  END  |
                               +-------+
```

```text
+-------------+
| PLAN_REVIEW |
+------+------+ 
       |
       | changes_requested
       v
+----------------------+
| PLANNING MODE ROUTER |
+----+------------+----+
     |            |
     v            v
+--------------------+  +----------------+
| QUICK_FIX_PLANNING |  |  FIX_PLANNING  |
+--------------------+  +----------------+
```

### Pre-implementation testing

```text
PLAN_REVIEW --approved--> PRE_IMPLEMENT_TESTING <-- plan_revision_ready -- QUICK_FIX_PLANNING | FIX_PLANNING
                              |   ^
                              |   +-- test_artifact_failure (stays in PRE)
                              |
                              +-- baseline_ready (source=IMPLEMENTATION) --> IMPLEMENTATION
                              +-- baseline_ready (source=REMEDIATION) -----> REMEDIATION
                              +-- spec_or_scope_change_required (IMPL, planning.mode=quick_fix) --> QUICK_FIX_PLANNING
                              +-- spec_or_scope_change_required (IMPL, planning.mode=full) --------> FIX_PLANNING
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
        | fix_ready                           | production_failure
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

Compile/build failure remains in `IMPLEMENTATION`; it does not advance to `TESTING`. Behavioral regression/functional verification belongs to `tester`, not `implementer`.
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
+----------------------------+
| STATE REQUIRING USER INPUT |
+-------------+--------------+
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
+--+----------+------+--+  +-----+-----+
   |          |      |           |
   v          v      v           v
+--------------+  +-----------------------+  +--------------------+  +-----+
| BUG_ANALYSIS |  | COMPLEXITY_ASSESSMENT |  | QUICK_FIX_PLANNING |  | END |
+--------------+  +-----------------------+  +--------------------+  +-----+
```

```text
+----------------------+
| RESUME STATE ROUTING |
+----------+-----------+
           |
           v
+----------------+
|  FIX_PLANNING  |
+----------------+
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
+--+----+----+----+----+
   |    |    |    |
   v    v    v    v
+--------------+  +--------------------+  +-----------------------+
| BUG_ANALYSIS |  | IMPACT_EXPLORATION |  | COMPLEXITY_ASSESSMENT |
+--------------+  +--------------------+  +-----------------------+
```

```text
+----------------------+
| RESUME STATE ROUTING |
+--+---------+--------+-+
   |         |        |
   v         v        v
+--------------------+  +----------------+  +----------------+
| QUICK_FIX_PLANNING |  |  FIX_PLANNING  |  | IMPLEMENTATION |
+--------------------+  +----------------+  +----------------+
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

## Planning Complexity Guide

### Quick-fix planning

Select `QUICK_FIX_PLANNING` only when **all** of the following are true:

- The actual and expected behavior are explicit.
- The affected file, symbol, mapping, assignment, or configuration entry is known or directly verifiable.
- The change is localized and deterministic, normally limited to a small number of files and one bounded behavior.
- Validation is straightforward through diff review, compile/build, lint/static checks, or a focused behavior check.
- There is no material compatibility, security, data, concurrency, distributed-system, deployment, or migration risk.

Typical candidates include:

- Correcting syntax or an invalid expression.
- Fixing an incorrect constant, property assignment, field mapping, setter, condition, or returned value.
- Adding a non-breaking internal or optional field when its source, destination, and serialization behavior are already established.
- Applying a small configuration or metadata update with a known consumer and no infrastructure side effect.

Use the compact canonical [planner format](../../agent_instructions/planner.md): record the verified defect and expected behavior, a focused change map (new-package `CHG-*` IDs linked to `REQ-*`), and only material preservation, sequencing, or side-effect risks. Keep detailed expected checks in the separate tester-consumable `verification_plan`; do not turn the brief into statement-level code instructions. Preserve IDs from supplied or already-approved plans.

Preferred execution profile:

```yaml
mode: lightweight
model: sonnet
reasoning_effort: medium
```

Use a matching configured worker or a supported per-dispatch model profile when available. If the runtime cannot select that profile, use the canonical `planner` but keep the output constrained to the quick-fix brief contract.

### Full planning

Select `FIX_PLANNING` when any of these conditions apply:

- Root cause, affected path, or expected behavior is still uncertain.
- The change crosses modules, services, repositories, or ownership boundaries.
- It affects a public API, external contract, schema, migration, stored data, or backward compatibility.
- It touches authentication, authorization, secrets, security controls, transactions, concurrency, retries, or idempotency.
- It changes Kafka or other messaging contracts, Redis/cache invalidation, distributed locks, scheduled jobs, infrastructure, deployment, or dependencies.
- The blast radius is broad, rollback is difficult, or validation requires multiple environments or coordinated consumers.

Use the canonical full planner profile and change-map format in [`planner.md`](../../agent_instructions/planner.md). Add architecture, contract, migration, risk, or sequencing details only when material; leave routine coding choices to `implementer`.

### Mandatory escalation

Immediately move from `QUICK_FIX_PLANNING` to `FIX_PLANNING` if exploration or planning reveals an escalation condition. Do not preserve the lightweight profile merely to reduce latency.

A simple planning path does **not** remove user approval, implementer compile/build validation, tester verification, or code review.

## Key Gates

Plans map approved verification obligations to existing checks and coverage gaps; the orchestrator sends the selected mapping and actual delta inline to the tester for the `PRE_IMPLEMENT_TESTING` baseline and again for the final `TESTING` gate.

Selected verification cases require either current execution or valid same-workflow reuse evidence. Legacy freshness defaults to `fresh_required`; missing or invalid evidence executes or blocks before review.

- The bug brief must distinguish facts, clues, hypotheses, and missing evidence.
- Root-cause assessment must have evidence tied to an execution path, contract, state transition, data condition, configuration condition, or deterministic local defect.
- Complexity and risk must be recorded before selecting a planning profile.
- A reviewed supplied fix plan must be reused when it remains valid; new planning is not performed merely to restate it. Code-changing plans must include an executable verification scope for `tester`.
- The quick-fix brief, reused plan, revised plan, or full fix plan and scope require explicit user approval. The orchestrator owns that workflow approval; write-owning agents verify the recorded approval rather than requesting it again.
- Review remediation may proceed without another approval only when the accepted finding remains fully contained in the recorded production and verification scopes. Any scope delta requires `REMEDIATION_APPROVAL`.
- Production code-related writes must be performed by `implementer`; approved test-only writes and planned behavioral verification are owned by `tester`, never by the main agent.
- Changed production logic must have a risk-based documentation/comment assessment before review acceptance; required durable context must be present, while trivial/self-evident units may be marked `not_required` with rationale.
- The fix/remediation must pass compile/build validation before tester handoff, and mandatory `TESTING` must pass before review/re-review/completion.
- `PRE_IMPLEMENT_TESTING` runs after every production-scope approval and before every production mutation reached from approval or review, except a contained review finding with `approved_detecting_check_present`; tester `production_failure` and `BLOCKED` resume transitions return to implementer states directly. Final `TESTING` fresh-runs every direct base obligation; PRE results and `implementation_feedback` never satisfy `tests_passed`.
- Blocking review findings must be remediated, retested, and re-reviewed.

The Markdown state model (`state-model.md`) is authoritative for state definitions, metadata expectations, execution profiles, transition events, and guards.
