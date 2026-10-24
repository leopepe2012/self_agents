# Software Delivery Workflow Orchestrator

This entrypoint selects and operates the supported software-delivery workflow. It is authoritative with the mandatory contracts in [`contracts/`](./contracts/). For OMP it applies only after `.omp/WORKFLOW_ROUTER.md` selects `WORKFLOW`; `DIRECT` and `CLARIFICATION` do not create workflow runtime state or require this guide. Other runtimes may enter this orchestrator directly according to their project gates.

## Supported workflows

| Workflow | Name | Definition |
|---|---|---|
| Feature Development | `wf_feature_development` | [`wf_feature_development/WORKFLOW.md`](./wf_feature_development/WORKFLOW.md) |
| Bug Resolution | `wf_bug_resolving` | [`wf_bug_resolving/WORKFLOW.md`](./wf_bug_resolving/WORKFLOW.md) |
| Quick Update | `wf_quick_update` | [`wf_quick_update/WORKFLOW.md`](./wf_quick_update/WORKFLOW.md) |
| Code Review and Remediation | `wf_code_review` | [`wf_code_review/WORKFLOW.md`](./wf_code_review/WORKFLOW.md) |

## Mandatory invariants

- The orchestrator owns workflow selection, runtime state, transitions, approvals, artifact references, retries, and completion. A child performs only its assigned state and never advances the workflow.
- `implementer` exclusively changes production code and code-adjacent artifacts. `tester` exclusively changes tester-owned artifacts and owns behavioral verification. The main agent does not perform either category of write.
- Explicit user approval is required before production or test mutation. Approval does not bypass PRE, final testing, review, evidence, or completion guards.
- Preserve approved expected behavior and verification scope. For supported scoped unittest execution, select obligations before tester maps and verifies their exact method IDs; a full-file command does not satisfy an adopted scoped group. Record unknowns, failures, blocked work, scope expansion, and evidence freshness decisions; never turn a gap into a pass claim.

## Required contract loading

These are execution requirements. Read the stated contract in full before taking the associated action; a link alone is not sufficient.

| Condition | Required reading before action |
|---|---|
| Clarifying, assessing a supplied plan, selecting a workflow, choosing planning granularity/profile, or persisting planning artifacts | [`PLANNING_CONTRACT.md`](./contracts/PLANNING_CONTRACT.md) |
| Initializing, resuming, validating, persisting, transitioning, approving, blocking, or completing runtime state | [`RUNTIME_CONTRACT.md`](./contracts/RUNTIME_CONTRACT.md) |
| Dispatching any child agent or applying child-context and mutation-boundary rules | [`DISPATCH_CONTRACT.md`](./contracts/DISPATCH_CONTRACT.md) |
| Entering PRE, giving implementer baseline feedback, assessing final `TESTING`, selecting evidence reuse, applying the design budget, or routing testing remediation | [`TESTING_CONTRACT.md`](./contracts/TESTING_CONTRACT.md) |
| Evaluating an optional planner PRE partition, requesting Jev advisory judgment, reducing policy outcomes or bounded adjustment | [`PRE_TEST_PARTITIONER.md`](./contracts/PRE_TEST_PARTITIONER.md) |
| Selecting final post-implementation/remediation test scope only | [`TEST_SCOPE_SELECTOR.md`](./contracts/TEST_SCOPE_SELECTOR.md) |

The selector does not apply and is not required for PRE. Before each final tester dispatch, load both testing and selector contracts: testing governs evidence, PRE boundaries, freshness, cumulative budget, and remediation; the selector governs final-scope classification and provenance.

For each orchestrated implementer/tester dispatch, run the deterministic artifact-reference preflight in `DISPATCH_CONTRACT.md` against the current runtime state before spawning the child. A green preflight never overrides approval or mutation guards. Before spawning a tester child in `PRE_IMPLEMENT_TESTING` or `TESTING`, also record `execution.stage_clock` per the stage-clock SLO rules in [`RUNTIME_CONTRACT.md`](./contracts/RUNTIME_CONTRACT.md) (default SLO, or a larger scope-adjusted value with its reason).

## Operating loop

1. Normalize the request and keep clarification open when a missing fact could change workflow choice, scope, or approval.
2. Load the planning contract and select the workflow from the requested outcome. Load the runtime and dispatch contracts before creating or resuming state and before every child dispatch; follow the selected workflow state model as topology authority.
3. Obtain the required planning artifacts and approval before production or test mutation.
4. For initial production or mixed implementation, load the testing contract and enter `PRE_IMPLEMENT_TESTING` after plan approval. Review remediation instead enters `REMEDIATION` after any needed approval, then final `TESTING` updates and executes approved checks without returning to PRE. For an optional PRE partition proposal, apply `PRE_TEST_PARTITIONER.md`; its result is a candidate, not dispatch authorization. Use partitioned tester execution only when the runtime has a verified concurrent-workspace isolation capability and an operational canonical aggregation barrier. Run dispatch preflight/postflight via `DISPATCH_CONTRACT.md`, then apply the prepare/finalize canonical PRE aggregation gate in `TESTING_CONTRACT.md` before considering any transition. If any prerequisite or guard is missing, failed, or unverified, use the existing single-tester PRE flow. Neither partial worker outputs nor guard success can authorize `baseline_ready`. `baseline_ready` permits the normal approved implementer dispatch; the testing contract defines the contained `approved_detecting_check_present`, tester `production_failure`, and already-baselined `BLOCKED` resume exceptions.
5. After mutation, load testing and selector contracts, assess the actual delta, persist the final `test_execution_plan`, record the stage clock, dispatch tester, run `check_stage_clock.py` on return per the stage-clock SLO rules in [`RUNTIME_CONTRACT.md`](./contracts/RUNTIME_CONTRACT.md), then route valid evidence through review/re-review.
6. Load the runtime contract before every transition, blocked resume, migration, and terminal completion decision.

## Validation

After changing a workflow definition, supported-workflow catalog, state model, transition, approval state, runtime template, runtime schema, or a canonical contract, run:

```bash
python .agents/scripts/validate_workflow_contracts.py
python .agents/scripts/validate_runtime_state.py
python .agents/scripts/validate_agent_contracts.py
python .agents/scripts/validate_test_scope_selector.py
python -m unittest discover -s .agents/tests -p test_validate_subagent_dispatch.py
```

These validators check declared contracts and do not execute workflows or replace semantic review.
