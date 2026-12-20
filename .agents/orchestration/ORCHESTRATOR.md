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
| Before status/history investigation, interruption, no-start, partial work, unresolved claim, ambiguous publication, marker/lock repair, abnormal hold or quarantine | [`RUNTIME_APPENDIX_RECOVERY.md`](./contracts/RUNTIME_APPENDIX_RECOVERY.md) with RUNTIME |
| Before any attempt with an S pin, explicit S request or local `.s-rollout.local` control (including implicit default) | [`RUNTIME_APPENDIX_S.md`](./contracts/RUNTIME_APPENDIX_S.md) with RUNTIME |
| Pinned Harness, proposed admission or occupancy, observation or correction | [`RUNTIME_APPENDIX_HARNESS.md`](./contracts/RUNTIME_APPENDIX_HARNESS.md) with RUNTIME |
| Historical/v5 validation, pilot, requested preview, enforcement or consumption rehearsal, or pinned native H | [`RUNTIME_APPENDIX_LEGACY.md`](./contracts/RUNTIME_APPENDIX_LEGACY.md) with RUNTIME |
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

Before each implementer/tester or delegated production worker dispatch, run the deterministic artifact-reference preflight in `DISPATCH_CONTRACT.md`. It cannot override approval or mutation guards. For v6 PRE and TESTING, use `tester_stage` with `argv` starting `["open","--workflow-id","<id>"]` (no `--root`). This runs preflight, persists the envelope and records `execution.stage_clock` (default SLO or justified larger value) and `execution.dispatch_return` (fresh `cycle_token`, `handle`, `wait_started_at`). It does not authorize dispatch. Missing capability blocks v6; manual fallback is pinned legacy only. An immediate wait no-op means `handle_lost`, not completion.

## Operating loop

**S hold:** creation is disabled as shipped. `S_PROFILE_WRITER_ENABLED` stays false.
Only the separately authorized [worktree trial](./contracts/RUNTIME_APPENDIX_S.md#local-trial-and-drain) changes local admission.
Deploy compatible readers and the native publication fence together. Quiesce incompatible writers.
Restart OMP at an authorized settled frontier before native reliance on the changed guard.
Restart does not authorize creation. Require separate installed and CI acceptance and explicit release approval.
For pinned S, abandon an unused waiting tester token under the publication guard before reopening.
Missing metrics or envelopes prove nothing. Abandonment grants no retry credit or budget reset.
Use fresh confirmed cancellation or an independent operational failure route if redispatch is illegal.
Never fabricate a tester result, BLOCKED cause or no-start resolution.
Route correction decisions, retry grants, replacements and corrections only through the guarded
operations in the [S section](./contracts/RUNTIME_APPENDIX_S.md#s-flexible-guard-profile-creation-disabled);
a deferral never turns a raw failed or blocked result into success and no BLOCKED exit is required
when a decision is available.

1. Normalize the request and keep clarification open when a missing fact could change workflow choice, scope, or approval.
2. Load the planning contract and select the workflow from the requested outcome. Load the runtime and dispatch contracts before creating or resuming state and before every child dispatch, applying the contract reload rule above to a contract already loaded in this session; follow the selected workflow state model as topology authority.
   - For new definition-6 feature, bug and quick-update delivery, use [default core v2](./contracts/RUNTIME_CONTRACT.md#default-v6-core-lifecycle). From main call `create_workflow` with the workflow name and only on explicit opt-in `advisor_mode: checkpoint`. Submit `bootstrap-publish` with `{}` at the returned revision and validate before any child. Missing capability blocks setup. Standalone review and DIRECT do not enroll; live v5 requires its pinned harness.
   - Any main can `inspect(workflow_id)` and continue. Use `put_evidence` for immutable inputs and `submit(workflow_id, expected_revision, operation_id, action, payload)` for guarded CAS. After reply loss check `operation(operation_id)`; never relaunch from lookup or replay. Preserve outstanding work and follow the [recovery procedure](./contracts/RUNTIME_APPENDIX_RECOVERY.md#interrupted-work-and-retained-evidence).
3. Obtain the required planning artifacts and approval before production or test mutation.
   - On OMP obtain a [planning grant](./contracts/RUNTIME_CONTRACT.md#omp-scoped-admission) through `authorize_scope` for the current workflow revision, package and exact slots. Include `PLAN_SCOPE <id> 0` in the planner task. Planner writes in the target checkout without an attempt. Record every approved plan path and exact digest in `approval.approved_plan_artifacts` for host publication before writer dispatch.
   - For main progress or coordination reports, obtain a separate `coordination` grant for the exact files. Renew after a revision change or restart; never use the planner grant for these writes.
   - Before `PLAN_REVIEW`, including supplied plans, use the core scope/semantic plan check and retain the exact receipt. After explicit approval bind the intent and original aggregate baseline via the runtime contract; no dispatch from a preview alone.
   - Reserve PRE retry IDs in the staging schedule before approval; reservations do not increase attempt budgets. Exact planning controls are worktree SHA-256/mode identities regardless of untracked/staged/committed status; only declared/pinned controls may be staged. For future PRE reservations, use the separately user-approved `amend-staging-schedule` preflight/CAS operation, never rebind intent or extend retry budgets as a substitute. For VP edits, show the exact diff and obtain separate revision approval plus ordinary new plan approval; protect successful evidence per the runtime contract and retain both authoritative source-bound projections. Their producer owns faithful projection of Markdown.
4. For initial production or mixed implementation, load the testing contract and validate the current approved `preparation_targets` declaration. A valid nonempty declaration, including required cleanup/reconciliation, enters `PREPARE_CODEBASE`; missing legacy declarations and valid empty declarations enter `PRE_IMPLEMENT_TESTING` only when no required cleanup remains; malformed declarations return to clarification/planning. Before preparation, capture the trustworthy baseline and existing-scaffold ownership. On `codebase_prepared`, require the current manifest and compile evidence, then capture PRE's post-preparation source snapshot. Review remediation instead enters `REMEDIATION` after any needed approval, then final `TESTING` updates and executes approved checks without returning to PRE. Partitioned PRE is dormant tooling under `PRE_TEST_PARTITIONER.md`; the existing single-tester PRE flow is the only active path, and neither a partition candidate, partial worker output, nor guard success authorizes `baseline_ready`. Run dispatch preflight/postflight via `DISPATCH_CONTRACT.md` before considering any transition. `baseline_ready` permits the normal approved implementer dispatch; the testing contract defines the contained `approved_detecting_check_present`, tester `production_failure`, and already-baselined `BLOCKED` resume exceptions.
5. After a verified implementer or delegated-worker production mutation, load testing and selector contracts. Assess the actual delta. For a settled live core production source, pass canonical `--runtime-state` and exact `--runtime-state-sha256` to `build_test_execution_plan.py`; use its verified current dispatch delta, not an agent-authored list or fresh baseline. Resolve all cases and remove `draft` before dispatch. Preserve the pre-preparation baseline and accepted reports as aggregate provenance. Persist `test_execution_plan` with implementation report `source_change_ref`, `tier` and `tier_rationale` (`micro` only for small bounded deltas, `standard` on any trigger). Open via `tester_stage`, dispatch with the fresh token, run `check_stage_clock.py` and `check_dispatch_return.py` whenever control returns while open, and close via `tester_stage` after reconciliation and report publication. Route valid evidence through review/re-review.
   - For core preparation, PRE, implementation, remediation, final tester and reviewer dispatches follow [attempt handling](./contracts/RUNTIME_CONTRACT.md#attempts-and-writer-routing). Prepare, arm and claim once. Use the assigned absolute linked root for writer edits and command cwd. Only a native terminal plus reconciled snapshot (integrated or rejected), or committed `interrupted` without delivery, closes uncertain launched work. No next dispatch or transition over unresolved work. Preserve ordinary result and independent review/test evidence.
   - **Before indexing a mutating return**, run read-only raw result reconciliation with the actual armed dispatch baseline, not an aggregate replacement:
     ```bash
     python .agents/scripts/check_knowledge_targets.py reconcile --contract v2 --root . --workflow-id <id> --phase result --intent <original-intent-ref> --intent-sha256 <sha> --dispatch-id <actual-id> --dispatch-baseline <armed-baseline-ref> --dispatch-baseline-sha256 <sha>
     ```
     Add `--allow-pending` only for an eligible earlier scheduled ID outside TESTING. With amendments also pass paired `--schedule-state <canonical-runtime-ref> --schedule-state-sha256 <sha>` so the shared reader verifies canonical state and amendment chronology; caller schedule overrides are forbidden. Supply paired previous-result evidence when required by current lineage. This is **result-reconcile-before-index**, not a nonexistent `core-request-preflight core-resolve`. Success is not acceptance: publish canonical artifacts, close tester stage where applicable, then call core `finalize-return` with the exact boundary, return and ordinary evidence pointers (plus completed reviewer report or Harness context observation when applicable). For already indexed returns use only original retained pointers including acceptance; preserve refusals and never index or redispatch to bypass prepared recovery.
6. **Advisor checkpoint (explicit opt-in only):** reopen the original workflow inventory and pending questions by ID. After a real completed reviewer result advances its cycle once through core finalization, run `advisor-reconcile.mjs reconcile`. Incomplete collection leaves that review pending. Warnings never override independent guards. Before completion run `completion-assessment` and present **“Resolve now, or defer these eligible items individually?”** with impacts, gaps, eligible IDs, excluded reasons and lawful exits. Silence or repair intent leaves state unchanged without BLOCKED or a waiting lock. Follow [ADVISOR_RECONCILIATION](./contracts/ADVISOR_RECONCILIATION.md) for evidence, individual approvals, report parity and rollout gates. Include the dated [runtime exit inventory](./contracts/RUNTIME_CONTRACT.md#read-only-runtime-exit-inventory) in handoff; inventory is not recovery.
7. Load the runtime contract before every transition, blocked resume, migration, and terminal completion decision.
   - In v6 use `ordinary-publish` and `transition-publish` through `submit`. Before `COMPLETED`, verify independent guards and `core-complete`; publish completion with the terminal transition and audit retained history. Never hand-edit runtime or reconstruct past evidence.
   - On runtime refusal, follow `operation_outcome.action` and `retry_safe` per the runtime contract; legacy `retryable` alone is not authorization. For required initial `registry_conflict` with `successor_reapproval`, preserve the original workflow, policy/plan/approval and any candidate evidence. Hold binding/approval publication; explain expected versus observed registry and obtain explicit user approval for the existing authorized linked-worktree successor with fresh bootstrap, plan check and approval. Never create a successor automatically or change a pin; malformed/unsafe or unverified evidence requires its own refusal. On failed PRE close, inspect `preseal_recovery`: preserve original claim/cycle and retained artifact pointers; use only the pinned profile's authorized correction or ordinary reconciliation route. Never invoke B2 redelivery for an unsealed report or redispatch solely to repair delivery format. Hold the affected operation on unknown outcome, no progress or unverified durable retry budget; `hold_and_reconcile` is not a request to reload the SHA and repeat. The two-retry ceiling spans the logical operation, never a helper/tool/session call. Do not reset budget by issuing another call or changing operation identity. Reconcile durable evidence before any separately justified publication, never edit a SHA/JSON to force acceptance, redispatch uncertain execution, or auto-restart a workflow.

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
