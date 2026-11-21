# Software Delivery Workflow Orchestrator

This entrypoint selects and operates the supported software-delivery workflow. It is authoritative with the mandatory contracts in [`contracts/`](./contracts/). For OMP it applies only after `.omp/WORKFLOW_ROUTER.md` selects `WORKFLOW`; `DIRECT` and `CLARIFICATION` do not create workflow runtime state or require this guide. Other runtimes may enter this orchestrator directly according to their project gates.

## Supported workflows

| Workflow | Name | Definition |
|---|---|---|
| Feature Development | `wf_feature_development` | [`wf_feature_development/WORKFLOW.md`](./wf_feature_development/WORKFLOW.md) |
| Bug Resolution | `wf_bug_resolving` | [`wf_bug_resolving/WORKFLOW.md`](./wf_bug_resolving/WORKFLOW.md) |
| Quick Update | `wf_quick_update` | [`wf_quick_update/WORKFLOW.md`](./wf_quick_update/WORKFLOW.md) |
| Code Review and Remediation | `wf_code_review` | [`wf_code_review/WORKFLOW.md`](./wf_code_review/WORKFLOW.md) |

## Preparation routing

Before PRE, validate the approved plan's preparation declaration: route valid nonempty targets to `PREPARE_CODEBASE`, valid missing/empty no-work declarations to PRE, and malformed declarations to clarification/planning. Revisions reconcile prior manifest/report/boundary evidence with actual content before cleanup approval. Preserve the immutable pre-preparation baseline and accepted current-dispatch reports so tester/reviewer context can describe net workflow production delta without changing assurance semantics.

## Mandatory invariants

- The orchestrator owns workflow selection, runtime state, transitions, approvals, artifact references, retries, and completion. A child performs only its assigned state and never advances the workflow.
- `implementer` is the accountable owner for production changes. A bounded, explicitly approved mechanical production/doc/config delta may be executed by `worker` under the delegated executor rules in `DISPATCH_CONTRACT.md`, without transferring state ownership. `tester` exclusively changes tester-owned artifacts and owns behavioral verification. The main agent does not perform either category of write.
- Explicit user approval is required before production or test mutation. Approval does not bypass PRE, final testing, review, evidence, or completion guards.
- Preserve approved expected behavior and verification scope. For supported scoped unittest execution, select obligations before tester maps and verifies their exact method IDs; a full-file command does not satisfy an adopted scoped group. Record unknowns, failures, blocked work, scope expansion, and evidence freshness decisions; never turn a gap into a pass claim.

## Required contract loading

These are execution requirements. Read the stated contract in full before taking the associated action; a link alone is not sufficient.

| Condition | Required reading before action |
|---|---|
| Clarifying, assessing a supplied plan, selecting a workflow, choosing planning granularity/profile, or persisting planning artifacts | [`PLANNING_CONTRACT.md`](./contracts/PLANNING_CONTRACT.md) |
| Initializing, resuming, validating, persisting, transitioning, approving, blocking, or completing runtime state | [`RUNTIME_CONTRACT.md`](./contracts/RUNTIME_CONTRACT.md) |
| Dispatching any child agent or applying child-context and mutation-boundary rules | [`DISPATCH_CONTRACT.md`](./contracts/DISPATCH_CONTRACT.md) |
| OMP nested planner/reviewer evidence delegation | [`NESTED_DELEGATION_CONTRACT.md`](./contracts/NESTED_DELEGATION_CONTRACT.md) |
| Entering codebase preparation (`PREPARE_CODEBASE`) or PRE, giving implementer baseline feedback, assessing final `TESTING`, selecting evidence reuse, applying the design budget, or routing testing remediation | [`TESTING_CONTRACT.md`](./contracts/TESTING_CONTRACT.md) (mandatory core) |
| `current_state` is, or the next transition enters, `PRE_IMPLEMENT_TESTING` | [`TESTING_APPENDIX_PRE.md`](./contracts/TESTING_APPENDIX_PRE.md), together with the testing core |
| The current PRE or `TESTING` plan carries a `scoped_execution` group, or the cycle adopted `interface_version: 1` scoped execution | [`TESTING_APPENDIX_SCOPED_UNITTEST.md`](./contracts/TESTING_APPENDIX_SCOPED_UNITTEST.md), together with the testing core |
| Evaluating an optional planner PRE partition, requesting Jev advisory judgment, reducing policy outcomes or bounded adjustment | [`PRE_TEST_PARTITIONER.md`](./contracts/PRE_TEST_PARTITIONER.md) |
| Selecting final post-implementation/remediation test scope only | [`TEST_SCOPE_SELECTOR.md`](./contracts/TEST_SCOPE_SELECTOR.md) |
| Declaring or accepting a `result-contract/v1` result | [`RESULT_CONTRACT.md`](./contracts/RESULT_CONTRACT.md) |
| Accepting a code-review result, recording advisor dispositions, or making a post-review completion decision | [`ADVISOR_RECONCILIATION.md`](./contracts/ADVISOR_RECONCILIATION.md) |

The selector does not apply and is not required for PRE. Before each final tester dispatch, load both testing and selector contracts: testing governs evidence, PRE boundaries, freshness, cumulative budget, and remediation; the selector governs final-scope classification and provenance.

**Contract reload rule (orchestrator only).** A contract already read in full in the current orchestrator session and byte-identical since that read satisfies "read before action". A *session* is one uninterrupted orchestrator context; it starts at the later of conversation start, a workflow resume, a compaction, summarization or truncation, or an agent handoff. A contract is *loaded* when the complete output of a full read of the file is present in that context, and *unchanged* when the sha256 that `python .agents/scripts/contract_fingerprints.py` prints now equals the sha256 it printed right after that full read in the same session. Before an action whose row names contracts already read, run the fingerprint command once: a loaded and unchanged contract is satisfied; any other contract is read in full and its new hash becomes the reference; if the command cannot run, read in full. A new session, a resumed workflow, context compaction or truncation, or any doubt that the full text is still loaded requires a full read. The reference hash lives only in the session and is never persisted. This rule covers the orchestrator only; every child agent still performs its own context preflight and reads its required files in full.

For each orchestrated implementer/tester dispatch **and delegated worker production dispatch**, run the deterministic artifact-reference preflight in `DISPATCH_CONTRACT.md` against the current runtime state before spawning the child. A green preflight never overrides approval or mutation guards. Before spawning a tester child in `PRE_IMPLEMENT_TESTING` or `TESTING`, run `python .agents/scripts/tester_stage.py open`: it runs that preflight, persists the tester dispatch envelope, and records `execution.stage_clock` per the stage-clock SLO rules in [`RUNTIME_CONTRACT.md`](./contracts/RUNTIME_CONTRACT.md) (default SLO, or a larger scope-adjusted value with its reason) and the stage-return `execution.dispatch_return` block (fresh `cycle_token`, declared `handle`, `wait_started_at`) per the same contract's stage-return guard. Its output always carries `dispatch_authorized: false`; when the script cannot run, record the same blocks by hand per that contract. Treat any immediate wait no-op after dispatch as `handle_lost`, never as completion.

## Operating loop

1. Normalize the request and keep clarification open when a missing fact could change workflow choice, scope, or approval.
2. Load the planning contract and select the workflow from the requested outcome. Load the runtime and dispatch contracts before creating or resuming state and before every child dispatch, applying the contract reload rule above to a contract already loaded in this session; follow the selected workflow state model as topology authority.
3. Obtain the required planning artifacts and approval before production or test mutation.
4. For initial production or mixed implementation, load the testing contract and validate the current approved `preparation_targets` declaration. A valid nonempty declaration, including required cleanup/reconciliation, enters `PREPARE_CODEBASE`; missing legacy declarations and valid empty declarations enter `PRE_IMPLEMENT_TESTING` only when no required cleanup remains; malformed declarations return to clarification/planning. Before preparation, capture the trustworthy baseline and existing-scaffold ownership. On `codebase_prepared`, require the current manifest and compile evidence, then capture PRE's post-preparation source snapshot. Review remediation instead enters `REMEDIATION` after any needed approval, then final `TESTING` updates and executes approved checks without returning to PRE. Partitioned PRE is dormant tooling under `PRE_TEST_PARTITIONER.md`; the existing single-tester PRE flow is the only active path, and neither a partition candidate, partial worker output, nor guard success authorizes `baseline_ready`. Run dispatch preflight/postflight via `DISPATCH_CONTRACT.md` before considering any transition. `baseline_ready` permits the normal approved implementer dispatch; the testing contract defines the contained `approved_detecting_check_present`, tester `production_failure`, and already-baselined `BLOCKED` resume exceptions.
5. After a verified implementer or delegated-worker production mutation, load testing and selector contracts, assess the actual delta (optionally starting from the `build_test_execution_plan.py` draft, which stays undispatchable until every unresolved case is resolved and `draft` is removed), preserve the pre-preparation baseline plus accepted reports as aggregate workflow provenance, persist the final `test_execution_plan` with its implementation report `source_change_ref`, assign the cycle tier by the deterministic rule in the testing contract (`micro` for small bounded deltas; record `tier` and `tier_rationale` in the plan; escalate to `standard` on any trigger), run `tester_stage.py open` to record the stage clock and the stage-return `dispatch_return` block with a fresh `cycle_token`, dispatch tester with that token, run `check_stage_clock.py` and `check_dispatch_return.py` whenever control returns while the stage is open and `tester_stage.py close` on return, per the stage-clock SLO and stage-return guard rules in [`RUNTIME_CONTRACT.md`](./contracts/RUNTIME_CONTRACT.md), then route valid evidence through review/re-review.
6. **Checkpoint bootstrap (new opt-in WORKFLOW instances only):** persist an initial valid runtime state with `execution.advisor_reconciliation.mode: checkpoint` and the exact `.agents/orchestration/runtime/<workflow_id>-evidence/advisor-concerns.json` ledger path, then invoke the existing OMP extension tool `advisor_checkpoint_bind({workflow_id: '<id>'})` from the main session **before the first child dispatch**; require `bound` or `already_bound` and treat any failure as a workflow setup blocker, not a clean reconciliation. The tool reads native OMP session identity and works whether the JSON was created by write/edit, Bash or Python. Native write/edit may bind automatically, but the explicit call verifies this idempotently. Do not call it for DIRECT, legacy, or `observe` workflows, and do not silently upgrade an existing workflow to checkpoint. After every native `code_reviewer` completion, accept and persist the review report, advance `execution.review_cycle` exactly once, and run `advisor-reconcile.mjs reconcile` once **before** routing to another workflow state. Inspect/decide material concerns with evidence, or route them through existing remediation/testing/approval states. The bound main-session `task` guard refuses downstream dispatch without an acknowledged receipt; the read-only `session_stop` and persisted-runtime validator refuse invalid terminal `checkpoint` receipts. Neither guard scans advisor transcripts. F1 binds the main session; F2 now records native child/nested dispatch expectations and session files in the same ledger, including known missing-source gaps. F3 now refuses acknowledgement on `collection_incomplete` (CLI exit code 3): retain the same `pending_review`, repair the reported known-source gaps and rerun `reconcile` explicitly before dispatch. A successful receipt records `collection_status: complete` and is idempotent; `check` reports `mode`, `collection` and `coverage_certified: false`. The CLI atomically updates a standalone, offline, read-only `advisor-reconciliation-report.html` under the workflow evidence folder after `reconcile`, `decide` and explicit `collect` (including incomplete diagnostics); `report` regenerates HTML without scanning, and `report --format md` explicitly exports legacy Markdown. Review every advisor note's `UNRESOLVED`, `RESOLVED`, `SUPPRESSED` or `NEEDS_REVALIDATION` outcome. An explicit suppression is a waiver decision requiring owner, reason and hash-pinned approval evidence, not an implemented fix. The embedded `advisor-reconciliation-report/v1` view is a non-authoritative known-source snapshot with `coverage_certified: false` and on-demand-only raw evidence. A report write failure is diagnostic, not a reconciliation failure; always use the persisted ledger and read-only `check` for completion decisions. Never treat zero discovered concerns on incomplete collection as proof of no advisor concerns. Do not enable production checkpoint without installed OMP smoke verification; full-coverage `enforce` remains uncertified.
7. Load the runtime contract before every transition, blocked resume, migration, and terminal completion decision.

## Validation

After changing a workflow definition, supported-workflow catalog, state model, transition, approval state, runtime template, runtime schema, or a canonical contract, run:

```bash
python .agents/scripts/validate_workflow_contracts.py
python .agents/scripts/validate_runtime_state.py
python .agents/scripts/validate_agent_contracts.py
python .agents/scripts/validate_test_scope_selector.py
python -m unittest discover -s .agents/tests -p test_validate_subagent_dispatch.py
python -m unittest discover -s .agents/tests -p test_check_dispatch_return.py
```

These validators check declared contracts and do not execute workflows or replace semantic review.
