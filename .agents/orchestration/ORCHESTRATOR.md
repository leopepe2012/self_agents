# Software Delivery Workflow Orchestrator

This guide selects and operates the supported software-delivery workflows. It is authoritative together with the mandatory contracts in [`contracts/`](./contracts/). On OMP it applies only after `.omp/WORKFLOW_ROUTER.md` selects `WORKFLOW`; `DIRECT` and `CLARIFICATION` create no workflow runtime state and do not require this guide. Other runtimes may enter here directly according to their project gates.

## Supported workflows

| Workflow | Name | Definition |
|---|---|---|
| Feature Development | `wf_feature_development` | [`wf_feature_development/WORKFLOW.md`](./wf_feature_development/WORKFLOW.md) |
| Bug Resolution | `wf_bug_resolving` | [`wf_bug_resolving/WORKFLOW.md`](./wf_bug_resolving/WORKFLOW.md) |
| Quick Update | `wf_quick_update` | [`wf_quick_update/WORKFLOW.md`](./wf_quick_update/WORKFLOW.md) |
| Code Review and Remediation | `wf_code_review` | [`wf_code_review/WORKFLOW.md`](./wf_code_review/WORKFLOW.md) |

## Preparation routing

Before PRE, validate the `preparation_targets` declaration of the current approved plan:

| Declaration | Route |
|---|---|
| Valid and nonempty, including required cleanup or reconciliation | `PREPARE_CODEBASE` |
| Valid but empty, or missing in a legacy plan, and no required cleanup remains | `PRE_IMPLEMENT_TESTING` |
| Malformed | Back to clarification or planning |

- An empty or missing declaration never enters PRE while required cleanup remains.
- After a plan revision, reconcile the earlier manifest, report and boundary evidence with the actual content before cleanup is approved.
- Preserve the immutable pre-preparation baseline and the accepted report of each dispatch. They let the tester and the reviewer see the net production change of the workflow. They do not change assurance semantics.

## Mandatory invariants

- The orchestrator owns workflow selection, runtime state, transitions, approvals, artifact references, retries and completion. A child performs only its assigned state and never advances the workflow.
- `implementer` is the accountable owner of production changes. `worker` may execute a bounded, explicitly approved mechanical production, doc or config delta under the [delegated executor rules](./contracts/DISPATCH_CONTRACT.md#bounded-worker-support-and-delegated-execution); state ownership does not move. `tester` exclusively changes tester-owned artifacts and owns behavioral verification. The main agent performs neither category of write.
- Explicit user approval is required before production or test mutation. Approval does not bypass PRE, final testing, review, evidence or completion guards.
- Preserve the approved expected behavior and verification scope. For supported scoped unittest execution, select the obligations before the tester maps and verifies their exact method IDs. A full-file command does not satisfy an adopted scoped group. Record unknowns, failures, blocked work and scope expansion. Never turn a gap into a pass claim.
- Silence, a missing reply or a missing event proves nothing. Never invent a tester result, a `BLOCKED` cause, a veto or a terminal. A raw failed or blocked result never becomes success.
- Never edit runtime state by hand and never reconstruct past evidence.
- S, Harness, legacy v5 execution, pilot/native enrollment and profile corrections are retired. Their records are read-only history and fail closed. Never enroll, pin, resume, correct or dispatch them.

## Required contract loading

These are execution requirements. Read the stated contract in full before taking the associated action; a link alone is not sufficient.

| Condition | Required reading before action |
|---|---|
| Clarifying, assessing a supplied plan, selecting a workflow, choosing planning granularity/profile, or persisting planning artifacts | [`PLANNING_CONTRACT.md`](./contracts/PLANNING_CONTRACT.md) |
| Initializing, inspecting, resuming, validating, persisting, transitioning, approving, blocking, migrating or completing runtime state; dispatching any child agent; or writing the exit inventory of a handoff | [`RUNTIME_CONTRACT.md`](./contracts/RUNTIME_CONTRACT.md) |
| Before you act on one of these exceptions:<br>**Attempts:** a veto; an uncertain or abandoned claim; repeating an unclaimed arm; any further attempt for a work that already has one, including re-entry after a failure, a finding or `BLOCKED`<br>**Refusals:** an actual admission refusal; an operational `BLOCKED`<br>**Results:** a launched attempt without acceptable delivery; a lost terminal callback or recovery from a retained terminal snapshot; open integration debt<br>**Routes:** any route that withdraws an existing accepted head, including `production_failure` and `findings_found`, before you publish the route<br>**User decisions:** successor correction; cancellation<br>**Controls:** damaged or missing evidence that an action needs<br>**Publication:** an ambiguous publication, or one that stays pending after a crash; a confirmed post-commit failure; a lost finalization acknowledgment<br>**History:** investigation of an abnormal status or history<br>**PRE:** more than one declared PRE unit; a stale, skipped or failed PRE unit; a PRE revision<br>**Units and knowledge:** POST repair; post-unit remediation reapproval; an open missing-knowledge repair<br>**These are not exceptions:** a claim that is executing normally; ordinary progress between accepted units, such as an accepted first unit that waits for the second; a first forward transition with no earlier accepted head to withdraw; the waiting debt between integration and valid finalization | [`RUNTIME_RECOVERY_CORRECTION.md`](./contracts/RUNTIME_RECOVERY_CORRECTION.md) together with the runtime contract |
| Dispatching any child agent or applying child-context and mutation-boundary rules | [`DISPATCH_CONTRACT.md`](./contracts/DISPATCH_CONTRACT.md) |
| Composing the prompt of any child dispatch | [`SUBAGENT_TASK_PROMPT_TEMPLATE.md`](./contracts/SUBAGENT_TASK_PROMPT_TEMPLATE.md) |
| Preparing a dispatch envelope, running its artifact preflight, or preparing dispatch-assurance input | [`SUBAGENT_DISPATCH_ARTIFACT_GUIDE.md`](./contracts/SUBAGENT_DISPATCH_ARTIFACT_GUIDE.md) |
| Considering optional Context Hub delivery to a planner, or assigning, collecting or evaluating Context Hub samples | [`DISPATCH_APPENDIX_CONTEXT_HUB.md`](./contracts/DISPATCH_APPENDIX_CONTEXT_HUB.md), together with the dispatch contract |
| OMP nested delegation: `planner` or `code_reviewer` to `explorer`, or `implementer` to `explorer` or `worker` | [`NESTED_DELEGATION_CONTRACT.md`](./contracts/NESTED_DELEGATION_CONTRACT.md) |
| Opting a `wf_quick_update` workflow in to the `jev_optional_dispatch=shadow_v1` shadow assessment, or running or evaluating that assessment | [`JEV_OPTIONAL_DISPATCH_PILOT.md`](./contracts/JEV_OPTIONAL_DISPATCH_PILOT.md) |
| Entering codebase preparation (`PREPARE_CODEBASE`) or PRE, giving implementer baseline feedback, assessing final `TESTING`, applying the design budget, or routing testing remediation | [`TESTING_CONTRACT.md`](./contracts/TESTING_CONTRACT.md) (mandatory core) |
| `current_state` is, or the next transition enters, `PRE_IMPLEMENT_TESTING` | [`TESTING_APPENDIX_PRE.md`](./contracts/TESTING_APPENDIX_PRE.md), together with the testing core |
| The current PRE or `TESTING` plan carries a `scoped_execution` group, or the cycle adopted `interface_version: 1` scoped execution | [`TESTING_APPENDIX_SCOPED_UNITTEST.md`](./contracts/TESTING_APPENDIX_SCOPED_UNITTEST.md), together with the testing core |
| Assessing an optional planner PRE partition: evaluating the partition, requesting Jev advisory judgment on it, reducing its policy outcomes or adjusting it within bounds | [`PRE_TEST_PARTITIONER.md`](./contracts/PRE_TEST_PARTITIONER.md) |
| Selecting final post-implementation/remediation test scope only | [`TEST_SCOPE_SELECTOR.md`](./contracts/TEST_SCOPE_SELECTOR.md) |
| Preparing the dispatch record of an implementer, delegated production worker, or core v6 tester or reviewer dispatch, or accepting a `result-contract/v1` result | [`RESULT_CONTRACT.md`](./contracts/RESULT_CONTRACT.md) |
| Opting a workflow in to the advisor checkpoint, continuing an opted-in workflow, handling any advisor warning whether or not the workflow is enrolled, accepting a code-review result, reopening pending advisor questions, recording advisor dispositions, or making a post-review completion decision | [`ADVISOR_RECONCILIATION.md`](./contracts/ADVISOR_RECONCILIATION.md) |

The selector does not apply and is not required for PRE. Before each final tester dispatch, load both the testing and the selector contract. Testing governs evidence, PRE boundaries, freshness, cumulative budget and remediation. The selector governs final-scope classification and provenance.

**Contract reload rule (orchestrator only).** A contract already read in full in the current orchestrator session and byte-identical since that read satisfies "read before action". A *session* is one uninterrupted orchestrator context; it starts at the later of conversation start, a workflow resume, a compaction, summarization or truncation, or an agent handoff. A contract is *loaded* when the complete output of a full read of the file is present in that context, and *unchanged* when the sha256 that `python .agents/scripts/contract_fingerprints.py` prints now equals the sha256 it printed right after that full read in the same session. Before an action whose row names contracts already read, run the fingerprint command once: a loaded and unchanged contract is satisfied; any other contract is read in full and its new hash becomes the reference; if the command cannot run, read in full. A new session, a resumed workflow, context compaction or truncation, or any doubt that the full text is still loaded requires a full read. The reference hash lives only in the session and is never persisted. This rule covers the orchestrator only; every child agent still performs its own context preflight and reads its required files in full.

## Early stops

In each case stop the affected operation, keep the evidence and follow the linked rule before you continue.

- **Missing v6 host capability.** On every runtime a missing `create_workflow`, `submit`, `tester_stage` or other required host tool blocks the step that needs it, setup included. There is no manual fallback.
- **Unresolved launched work.** Publish no transition over it. For a missing or bad return, prepare the same work under a new dispatch ID and claim it directly; no arm, terminal or non-delivery step is required while its claim is held. The old child may still run; inspect its workspace and `git diff`. [Attempt handling](./contracts/RUNTIME_CONTRACT.md#two-closures-for-launched-work) gives the replacement and optional closure rules. Reconcile pending Git CAS first. Correction and maintenance actions never launch work or manufacture delivery.
- **Runtime refusal or unknown outcome.** Hold, and follow [`operation_outcome`](./contracts/RUNTIME_CONTRACT.md#request-diagnostics-and-publication-safety), not the legacy `retryable` hint. The same section covers a failed PRE close.
- **`registry_conflict` with `successor_reapproval`.** Hold binding and approval publication and follow the [successor rule](./contracts/RUNTIME_CONTRACT.md#mandatory-and-optional-dependencies). Only explicit user approval permits a successor.
- **A wait that returns at once without a result.** This means `handle_lost`, not completion. Follow the [dispatch-loss guard](./contracts/RUNTIME_CONTRACT.md#stage-return-and-dispatch-loss-guard).
- **Redispatch is not legal.** Use the user-consented host [`cancel`](./contracts/RUNTIME_RECOVERY_CORRECTION.md#host-cancel-action) from any nonterminal state, including standalone code review, or an independent operational failure route. Cancellation is not completion and does not stop children; the user must inspect `git diff`, reported workspaces and refs.

## Operating loop

1. **Clarify.** Normalize the request. Keep clarification open while a missing fact could change workflow choice, scope or approval.
2. **Select and set up.** Load the planning contract and select the workflow from the requested outcome. The state model of the selected workflow is the topology authority. Load the runtime and dispatch contracts before you create or resume state and before every child dispatch. The reload rule above applies.
   - Core v6 delivery means `wf_feature_development`, `wf_bug_resolving` and `wf_quick_update`. The host operations to create, bind, publish, finalize and run `core-complete`, and the [dispatch cycle](#dispatch-cycle), apply only to it. Standalone `wf_code_review` follows its own state model; its definition-6 state also permits host inspection, user-decision evidence, operation lookup and cancellation, not delivery creation, bootstrap, dispatch or knowledge writes.
   - For a new feature, bug or quick-update delivery, main calls `create_workflow`, submits `bootstrap-publish` and validates the record before any child starts. Follow [setup](./contracts/RUNTIME_CONTRACT.md#loading-a-workflow). Pass `advisor_mode: checkpoint` only on the user's explicit opt-in. Standalone code review and `DIRECT` do not enroll.
   - Before you resume or migrate a workflow, read the [definition-version rules](./contracts/TESTING_CONTRACT.md#definition-version-resume-and-migration). A resume alone does not require the rest of the testing contract.
   - Any main may `inspect` a workflow by its ID. Any main may also continue a core v6 delivery with the [host operations](./contracts/RUNTIME_CONTRACT.md#main-operations). After a lost reply look up the original `operation` first. A lookup or replay never relaunches. Preserve outstanding work.
3. **Plan and approve.** Obtain the required planning artifacts and approval before production or test mutation.
   - On OMP give the planner task its [`TARGETS:` line](./contracts/DISPATCH_CONTRACT.md#omp-planning-and-main-reports).
   - Before `PLAN_REVIEW`, also for a supplied plan, run the core scope and semantic plan check and keep the exact receipt. A preview alone permits no dispatch.
   - After explicit approval, publish the approved plan pins, then bind the intent to the original aggregate baseline. The host publishes the approved plan bytes; verify that before a writer dispatch. [Main operations](./contracts/RUNTIME_CONTRACT.md#main-operations) gives the exact order and payloads.
   - An approved package stays as approved; record progress outside it. Before any later edit, `plan_revision_ready` included, apply [Direct PRE revision](./contracts/RUNTIME_CONTRACT.md#direct-pre-revision): it says what you may decide yourself and what you report.
   - A later edit of the [verification plan](./contracts/RUNTIME_CONTRACT.md#verification-plan-revision) needs its own user approval and the ordinary new plan approval. Read the rule before you edit anything.
4. **Prepare and run PRE.** This step covers initial production or mixed implementation. Load the testing contract and apply [preparation routing](#preparation-routing).
   - The [preparation stage](./contracts/TESTING_CONTRACT.md#codebase-preparation-stage-prepare_codebase) defines the baseline before preparation, the evidence for `codebase_prepared` and the PRE snapshot after it.
   - Run PRE as [ordered units](./contracts/RUNTIME_CONTRACT.md#ordered-pre-units), one tester-owned unit per dispatch, in sequence. Without declared units it is one default unit.
   - Partitioned PRE is dormant tooling under `PRE_TEST_PARTITIONER.md`. No partition candidate, partial worker output or guard success authorizes `baseline_ready`.
   - `baseline_ready` permits the normal approved implementer dispatch. The other entries into an implementer state are a production or mixed review finding, a tester `production_failure` and a `BLOCKED` resume after an existing baseline. The state model of the selected workflow owns their routes and guards.
5. **Implement.** Dispatch each approved unit when its dependencies are accepted and nothing blocks it. Before `implementation_ready` (`fix_ready` in bug resolving) require the accepted return of all approved implementation work, with the [documentation, comment and compile evidence](./contracts/RUNTIME_CONTRACT.md#approval-boundaries).
6. **Run final `TESTING`.** Enter after a verified production mutation by `implementer` or a delegated `worker`. Test-only remediation also enters here, without a preceding production mutation. Load the testing and selector contracts. Assess the actual delta, resolve every case, and persist a [`test_execution_plan`](./contracts/TESTING_CONTRACT.md#testing-strategy-contract) without `draft` before dispatch. Keep the accepted reports, and the pre-preparation baseline when preparation ran, as aggregate provenance.
   - After a failed or blocked report, in PRE too, follow the [failure routing](./contracts/TESTING_CONTRACT.md#handoff-pass-bar-and-failure-routing). Repair and [retry](./contracts/TESTING_CONTRACT.md#missing-checks-and-retries) without waiting; stop only where these rules send you to the user.
   - Repair [integration debt](./contracts/RUNTIME_RECOVERY_CORRECTION.md#integration-debt-and-remediation) of the same work first, by your own recorded decision, and list each such repair in the final report.
7. **Review.** Route valid evidence through review or re-review. In core v6 delivery route accepted findings by owner and approved scope:
   - A production or mixed finding inside the approved scope goes to `REMEDIATION`, whether or not a detecting check exists.
   - A test-only finding inside the approved verification scope goes to `TESTING`, without a production mutation.
   - A finding that expands production or verification scope goes to `REMEDIATION_APPROVAL`. Once approved it takes the same owner route.
   - No finding returns to PRE. Final `TESTING` updates and executes the approved checks.

   Standalone code review triages findings and obtains remediation approval as its state model says. It then uses the same owner routes. New remediation there does not enter PRE either.

   Advisor warnings follow [ADVISOR_RECONCILIATION](./contracts/ADVISOR_RECONCILIATION.md) in every workflow. Only a workflow with the opted-in advisor checkpoint also takes these actions:
   - After core finalization has advanced the review cycle once, run `advisor-reconcile.mjs reconcile` and then `check`. `check` must acknowledge the review before the transition.
   - Before completion run `completion-assessment` and ask the user to resolve or individually defer the eligible items.
8. **Transition, complete and hand off.** Load the runtime contract before every transition, blocked resume, migration and terminal completion decision.
   - In core v6 delivery publish only through `submit`, with `ordinary-publish` and `transition-publish`.
   - Before `COMPLETED` verify the independent guards. In core v6 delivery also verify `core-complete`, publish the completion with the terminal transition, then validate the persisted state. If `core-complete` reports missing documents or registry rows, follow [Knowledge completeness](./contracts/RUNTIME_CONTRACT.md#knowledge-completeness) instead.
   - Include the dated [runtime exit inventory](./contracts/RUNTIME_CONTRACT.md#read-only-runtime-exit-inventory) in every handoff. An inventory is not recovery.

### Dispatch cycle

In core v6 delivery steps 4 to 7 use this cycle for core preparation, PRE, implementation, remediation, final tester and reviewer dispatches. Every other dispatch follows the dispatch contract without a core attempt. That includes the planner and all of standalone code review.

1. **Bind.** Bind one exact work occurrence and its approved scope under [attempt accounting](./contracts/RUNTIME_CONTRACT.md#attempt-accounting-and-admission). An exceeded ceiling warns; it does not refuse work.
2. **Preflight.** Before each implementer, tester or delegated production worker dispatch run the [artifact preflight](./contracts/DISPATCH_CONTRACT.md#implementer--tester-artifact-reference-preflight). For ordinary v6 PRE and TESTING open the stage through `tester_stage`, which includes this preflight. A held-claim replacement keeps the existing tester cycle. Neither preflight nor stage opening overrides approval or mutation guards or authorizes dispatch.
3. **Launch.** Normally prepare, arm and claim once; repeat an unclaimed arm only for the same work with fresh evidence and no attempt charge, as [attempt handling](./contracts/RUNTIME_CONTRACT.md#attempts-and-writer-routing) says. For a missing or bad return with a held claim, run `core-prepare` or `core-review-prepare` with a new dispatch ID for the same work, store its boundary and claim record, then submit `claim` with `{boundary,claim}` directly. Keep the same tester cycle. Without a held claim, arm then claim normally. Writers use the assigned absolute linked root for edits and as command directory.
4. **Watch.** While a tester stage is open, run `check_stage_clock.py` and `check_dispatch_return.py` whenever control returns, as the [stage-return guard](./contracts/RUNTIME_CONTRACT.md#stage-return-and-dispatch-loss-guard) says.
5. **Reconcile.** Run the dispatch postflight and settle the terminal snapshot. Before finalizing a mutating return, reconcile the raw result with the actual armed dispatch baseline, never with an aggregate replacement. [Finalization](./contracts/RUNTIME_CONTRACT.md#core-return-finalization) gives the command. Reconciliation success is not acceptance.
6. **Finalize.** Publish the canonical artifacts, close the tester stage where applicable and submit `finalize-return` with `boundary`, `return`, `ordinary_evidence` and, when required, the persisted `review_report`. This is the only core acceptance path. Only its state CAS accepts the return; a valid failure stays a failure. After reply loss look up the original operation. Only then consider a transition. Keep the ordinary result and independent review and test evidence.

**Ceiling warnings:** Relay each new attempt, review or TESTING warning verbatim to the user with the work it concerns. Continue without waiting for a reply. Do not repeat it when re-reading the same attempt or transition. Read TESTING warnings from the `transition-publish` result, not `inspect`. Follow the [warning contract](./contracts/RUNTIME_CONTRACT.md#ceiling-warnings); approval, cancellation and successor decisions stay unchanged.

**User-facing reporting (advisory):** When presenting meaningful progress or final results to the user, see the [Human-Facing Reporting Guide](../agent_instructions/policies/HUMAN_REPORTING_GUIDE.md). State the actual status, the evidence for material problem/change/outcome claims, and unresolved limits. This guidance changes presentation only; it adds no workflow step, contract-loading requirement, completion guard, or authority to modify canonical handoffs and evidence.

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
