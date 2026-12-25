# Contract slimming v2 — implementation plan

**Goal:** make the [specified cold paths](spec.md) smaller and enforce their ceilings while keeping the live operating contract usable throughout delivery. Python standard library and Markdown only. [Tasks](tasks.md) · [Verification](verification-plan.md).

## Change map

```json
{"planning_trace_version":1,"change_map":[
{"id":"CHG-001","action":"modify","requirement_refs":["REQ-001","REQ-002","REQ-005","REQ-006","REQ-008"],"paths":[".agents/orchestration/ORCHESTRATOR.md"],"intent":"Keep a short action sequence, invariants and pre-action loading table above the established detailed rules."},
{"id":"CHG-010","action":"modify","requirement_refs":["REQ-001","REQ-002","REQ-005","REQ-006","REQ-008","REQ-012"],"paths":[".agents/orchestration/contracts/RUNTIME_CONTRACT.md",".agents/orchestration/contracts/RUNTIME_RECOVERY_CORRECTION.md"],"intent":"Establish default call and approval rules before guide cuts. Consolidate exceptional actions in recovery; preserve links, early holds and maintenance policy."},
{"id":"CHG-002","action":"modify","requirement_refs":["REQ-001","REQ-005","REQ-006","REQ-008"],"paths":[
".agents/orchestration/contracts/PLANNING_CONTRACT.md",".agents/orchestration/contracts/TESTING_CONTRACT.md",".agents/orchestration/contracts/TESTING_APPENDIX_PRE.md",".agents/orchestration/contracts/RESULT_CONTRACT.md",".agents/orchestration/contracts/TEST_SCOPE_SELECTOR.md",".agents/orchestration/contracts/ADVISOR_RECONCILIATION.md"],"intent":"Consolidate shared rules by action; retain child inputs, fields, gates, exceptions and pre-call evidence."},
{"id":"CHG-003","action":"create","requirement_refs":["REQ-001","REQ-004","REQ-005","REQ-008"],"paths":[".agents/orchestration/contracts/DISPATCH_APPENDIX_CONTEXT_HUB.md"],"intent":"Move optional planner prompt delivery and pilot sampling together, preserving distinct storage, selection and evaluation authority."},
{"id":"CHG-004","action":"modify","requirement_refs":["REQ-001","REQ-006","REQ-008","REQ-009"],"paths":[
".agents/orchestration/wf_feature_development/WORKFLOW.md",".agents/orchestration/wf_bug_resolving/WORKFLOW.md",".agents/orchestration/wf_quick_update/WORKFLOW.md",".agents/orchestration/wf_code_review/WORKFLOW.md"],"intent":"Keep workflow-specific decisions and required selector, state and ownership references. Defer duplicate topology to the unchanged state models."},
{"id":"CHG-005","action":"modify","requirement_refs":["REQ-001","REQ-002","REQ-003","REQ-004","REQ-005","REQ-006","REQ-008","REQ-009"],"paths":[".agents/scripts/validate_workflow_contracts.py",".agents/scripts/validate_agent_contracts.py"],"intent":"Enforce loading, caps and links; retire editorial pins with ledger coverage."},
{"id":"CHG-008","action":"modify","requirement_refs":["REQ-001","REQ-005","REQ-006","REQ-008"],"paths":[".agents/orchestration/contracts/DISPATCH_CONTRACT.md"],"intent":"Keep ordinary dispatch and child rules; link the optional Hub owner."},
{"id":"CHG-009","action":"modify","requirement_refs":["REQ-008","REQ-009"],"paths":[".agents/scripts/validate_test_scope_selector.py"],"intent":"Retire affected wording pins, retaining selector behavior and link checks."},
{"id":"CHG-006","action":"modify","requirement_refs":["REQ-012"],"paths":[".agents/domain/harness/contract-loading.md"],"intent":"Record measured units, route composition, classification, failing budgets and reviewed cap policy in the existing capability."},
{"id":"CHG-007","action":"remove","requirement_refs":["REQ-013"],"paths":[".agents/orchestration/wf_feature_development/state-model.yaml.bak",".agents/orchestration/wf_bug_resolving/state-model.yaml.bak",".agents/orchestration/wf_code_review/state-model.yaml.bak"],"intent":"Remove the three unconsumed backups, never a model or archived contract."}
]}
```

## Ordered implementation

```yaml
execution_units:
  - unit_id: TASK-002
    state: IMPLEMENTATION
    role: implementer
    required: true
    dependencies: []
    change_ids: [CHG-002, CHG-004, CHG-007, CHG-009]
    paths: [.agents/orchestration/contracts/PLANNING_CONTRACT.md, .agents/orchestration/contracts/TESTING_CONTRACT.md, .agents/orchestration/contracts/TESTING_APPENDIX_PRE.md, .agents/orchestration/contracts/RESULT_CONTRACT.md, .agents/orchestration/contracts/TEST_SCOPE_SELECTOR.md, .agents/orchestration/contracts/ADVISOR_RECONCILIATION.md, .agents/orchestration/wf_feature_development/WORKFLOW.md, .agents/orchestration/wf_bug_resolving/WORKFLOW.md, .agents/orchestration/wf_quick_update/WORKFLOW.md, .agents/orchestration/wf_code_review/WORKFLOW.md, .agents/orchestration/wf_feature_development/state-model.yaml.bak, .agents/orchestration/wf_bug_resolving/state-model.yaml.bak, .agents/orchestration/wf_code_review/state-model.yaml.bak, .agents/scripts/validate_test_scope_selector.py]
  - unit_id: TASK-005
    state: IMPLEMENTATION
    role: implementer
    required: true
    dependencies: [TASK-002]
    allow_dependency_revalidation: true
    change_ids: [CHG-010]
    paths: [.agents/orchestration/contracts/RUNTIME_CONTRACT.md, .agents/orchestration/contracts/RUNTIME_RECOVERY_CORRECTION.md]
  - unit_id: TASK-004
    state: IMPLEMENTATION
    role: implementer
    required: true
    dependencies: [TASK-002, TASK-005]
    allow_dependency_revalidation: true
    change_ids: [CHG-001, CHG-003, CHG-005, CHG-006, CHG-008]
    paths: [.agents/orchestration/ORCHESTRATOR.md, .agents/orchestration/contracts/DISPATCH_CONTRACT.md, .agents/orchestration/contracts/DISPATCH_APPENDIX_CONTEXT_HUB.md, .agents/scripts/validate_workflow_contracts.py, .agents/scripts/validate_agent_contracts.py, .agents/domain/harness/contract-loading.md]
```

Exact `knowledge-staging-schedule/v2` JSON to submit as workflow staging evidence:

```json
{"contract":"knowledge-staging-schedule/v2","writer_unit_id":"TASK-004","allowed_before_writer_units":["TASK-002","TASK-005"],"allowed_before_writer_checkpoints":["PRE_IMPLEMENT_TESTING"],"must_reconcile_by":"IMPLEMENTATION_EXIT"}
```

All three unprofiled units are mandatory. Each owns all edits to its paths. Use the original section ledger protocol in [verification](verification-plan.md); main supplies pinned sources, not assumptions about local analysis files. Preserve each inbound fragment at its actual rule, including explicit IDs, and every load trigger at each boundary. No identical line or normalized prose paragraph of 80+ characters across R/C, T/A, T/U or D/H. Establish destinations before removing copies; never leave a rule missing or only in an unloaded file.

**U1 · TASK-002.** Establish P/T/A/X/S/V and workflow destinations before O/D cuts. P keeps supplied-plan reuse, both knowledge anchors, examples and revision exclusions. Preserve T's two-phase, migration and restricted-grammar anchors; move only PRE-specific duplication into A. Preserve X producer and versioned projection anchors. Keep workflow names, model and selector links, approval and role distinctions. Drop duplicate topology only where already loaded. No links to H; R:159 still reaches D. Confirm literal and constructed consumers including fixtures and CI before deleting backups here: this root never needs dependency revalidation.

Change only affected selector, workflow, T and D pins in `validate_test_scope_selector.py` now, including those D's later move would break. Keep wire fields, executable, archive, absence and negative guards. Preserve all four `validate_reuse_contract` markers and all ten agent validator T markers verbatim in meaningful context; T stays untouched when pins retire in U3. Retain existing companion rows, conditions and owner links. Return ledger for U1 sources, selector pin dispositions, backup evidence and cross-unit destinations.

**U2 · TASK-005.** Keep R/C together: R retains boot, operations, metadata, allocation, reconciliation, approval, early holds, cancellation prohibition, publication and review persistence; C owns exceptional procedures. Establish every R destination for later O cuts now. Keep the R→C owner link, C loading condition and all consumer anchors, especially brief §4.2, context-gap measurement, main checkpoints, read-only exit, default lifecycle and F03. R:159 must still cite `./DISPATCH_CONTRACT.md#context-hub-lite-optional-planner-delivery`, not H. Preserve both R literals from `validate_agent_contracts.py:92–95` verbatim in context (tester-stage writes and unavailable values); U3 retires their pins, not their rules.

Write R's checklist as maintenance instructions, not a claim about today's CLI: count distinct LF bytes on all seven routes and the guide, treat overages as failures, require reviewed reasons and limits for raises. Return the R/C ledger with destinations and retained pin references.

**U3 · TASK-004, knowledge writer.** Confirm U1/U2 destinations and establish D destinations before cutting O. Preserve D preflight, child inputs, scoped audit and optional-context exclusion from assured bindings. Keep O's operating loop, reload sentences, catalog, cancellation markers, commands and early stops.

Move optional delivery and sampling from D into H with D's single whole-file link at the existing eligibility fragment used by R, H's single unfenced nonblank loading condition, `APPENDICES["DISPATCH"]` registration and O's pre-evaluation row. Other citations use fragments. Give F/G/JEV explicit rows. Complete REQ-012 with the seven-section capability, history link and enforced caps.

Retire affected prose/order pins in `validate_agent_contracts.py` and `validate_workflow_contracts.py`, not unrelated checks. Keep applicable negatives; no new semantic proxies. Extend `loading_rows`/`validate_appendices` to every direct live sibling; reject blank, ambiguous, fenced or missing rows. Extend `validate_contract_links` to adapter consumers and guide, contract and workflow targets, respecting source-relative references, explicit IDs, encoding, duplicate slugs, fixtures and fenced examples; exclude records.

Last, replace warning-only `report_contract_costs` scenarios with spec sets, `discover_workflows`/catalog agreement, explicit exclusions and cached normalized lengths. Reject missing/unknown members and stale exclusions. Freeze literal guide and cell caps from the completed tree per spec. Emit `cold_read_bytes` JSON with path, workflow (null for selection), members, total, baseline, delta, cap and excess; fail before success output. Keep heading warnings and raw fingerprints independent. Return remaining section and pin rows, including untouched siblings, reconciled cross-unit moves and final loads.

**Each integration.** Implementer runs `python -B -m py_compile` on changed Python (U1/U3, temporary cache outside delivery) and all four validator commands on every resulting tree, including Markdown-only U2. Return executed `compile_validation` with commands, exits and `passed` only on all zero; no suite or PRE-red gate here. Do not push to the remote between units: test modules edited in PRE stay red until U3. Main reconciles the armed delta before indexing. Before the next governed action reread O and selected workflow, reapply fingerprint/full-read rules to required contracts including changed owners and any newly triggered H. Hold on partial integration, missing rules or stale inputs; existing recovery governs. Rollback requires approved coherent disposition including matching tests, preserving unrelated edits and receipts.

**Repair.** Record rather than rewrite away P's unstaged restriction versus R:777's bounded staged exception. U2 and U3 opt in: only actual TESTING `production_failure` with retained settled debt-free proof and core admission can use staged repair. Carry only fresh eligible receipts; replace affected units. A superseded dependency needs substantive delivery or eligible U2/U3 revalidation with unchanged regular files, matching baseline, fresh return and compile. U1 deletions preclude zero-delta repair. No revived debt, retry reset or post-allocation unit reapproval; hold on unsupported scope or lineage.

## Preparation and knowledge

```yaml
preparation_targets: []
no_preparation_rationale: Existing validator CLIs and Markdown inputs support PRE directly; no new callable surface, scaffold or cleanup is required.
```

```yaml
knowledge_bootstrap: false
knowledge_targets:
  - capability: harness.contract-loading
    doc: .agents/domain/harness/contract-loading.md
    operation: update
    capture_class: new_behavior
    tasks: [TASK-004]
knowledge_registry_changes: []
no_knowledge_rationale:
  - capability: harness.core-admission
    code: no_behavior_change
    capture_class: mechanical
    paths: [.agents/orchestration/ORCHESTRATOR.md, .agents/orchestration/contracts/RUNTIME_CONTRACT.md, .agents/orchestration/contracts/DISPATCH_CONTRACT.md, .agents/orchestration/contracts/TESTING_CONTRACT.md, .agents/tests/test_contract_validators.py]
    note: Admission and authority are unchanged by the text consolidation and loading assertions.
  - capability: harness.core-owner-recovery
    code: no_behavior_change
    capture_class: mechanical
    paths: [.agents/orchestration/contracts/RUNTIME_RECOVERY_CORRECTION.md]
    note: Recovery actions and refusal conditions are preserved.
  - capability: harness.advisor-reconciliation
    code: no_behavior_change
    capture_class: mechanical
    paths: [.agents/orchestration/contracts/ADVISOR_RECONCILIATION.md]
    note: No advisor enrollment or disposition changes.
  - capability: harness.knowledge-intent-binding
    code: no_behavior_change
    capture_class: mechanical
    paths: [.agents/orchestration/contracts/PLANNING_CONTRACT.md]
    note: Existing declaration and binding semantics remain intact.
  - capability: harness.result-contract-evidence
    code: no_behavior_change
    capture_class: mechanical
    paths: [.agents/orchestration/contracts/RESULT_CONTRACT.md, .agents/orchestration/contracts/TEST_SCOPE_SELECTOR.md]
    note: Neither result acceptance nor selection behavior changes.
  - capability: unmapped
    code: no_capability
    capture_class: mechanical
    paths: [.agents/orchestration/contracts/DISPATCH_APPENDIX_CONTEXT_HUB.md, .agents/orchestration/contracts/TESTING_APPENDIX_PRE.md, .agents/orchestration/wf_feature_development/WORKFLOW.md, .agents/orchestration/wf_bug_resolving/WORKFLOW.md, .agents/orchestration/wf_quick_update/WORKFLOW.md, .agents/orchestration/wf_code_review/WORKFLOW.md]
    note: Existing prompt and workflow guidance is reorganized without changing capabilities.
  - capability: unmapped
    code: no_capability
    capture_class: mechanical
    paths: [.agents/scripts/validate_agent_contracts.py, .agents/scripts/validate_test_scope_selector.py, .agents/tests/test_test_scope_selector_contract.py]
    note: Replace editorial checks while keeping the same active obligations.
  - capability: unmapped
    code: no_capability
    capture_class: non_capability
    paths: [.agents/orchestration/wf_feature_development/state-model.yaml.bak, .agents/orchestration/wf_bug_resolving/state-model.yaml.bak, .agents/orchestration/wf_code_review/state-model.yaml.bak]
    note: Unused backups do not define any active capability.
```

Retain the core scope/semantic check over all task paths before review. Bind exact paths, digests, policy and aggregate baseline only after consent. Only scheduled PRE, U1 and U2 may defer capture. Require fresh dependencies, accepted nonpending writer and aggregate closure before exit. VP revisions require exact diff, separate consent and plan approval.
