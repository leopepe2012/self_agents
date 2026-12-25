# Contract slimming v4 — implementation plan

Preserve the [spec](spec.md) while reducing repeated instructions. Use Markdown and standard Python. Restore runtime rules first. Integrate the guide, dispatch split, validators and knowledge together. [Tasks](tasks.md) · [Verification](verification-plan.md)

```json
{"planning_trace_version":1,"change_map":[
{"id":"CHG-001","action":"modify","requirement_refs":["REQ-001","REQ-005","REQ-006","REQ-008","REQ-012"],"paths":[".agents/orchestration/contracts/RUNTIME_CONTRACT.md",".agents/orchestration/contracts/RUNTIME_RECOVERY_CORRECTION.md"],"intent":"Restore losses in the draft. Put ordinary actions and maintenance in R and exceptional procedures in C. Retain inbound anchors and pre-action holds."},
{"id":"CHG-002","action":"modify","requirement_refs":["REQ-001","REQ-002","REQ-005","REQ-006","REQ-008"],"paths":[".agents/orchestration/ORCHESTRATOR.md"],"intent":"Keep the operating loop and mandatory guards. Align all loading rows with their owners."},
{"id":"CHG-003","action":"modify","requirement_refs":["REQ-001","REQ-005","REQ-006","REQ-008"],"paths":[".agents/orchestration/contracts/DISPATCH_CONTRACT.md"],"intent":"Keep normal dispatch and child obligations in D. Retain the Hub eligibility anchor and link H once."},
{"id":"CHG-004","action":"create","requirement_refs":["REQ-001","REQ-004","REQ-005","REQ-008"],"paths":[".agents/orchestration/contracts/DISPATCH_APPENDIX_CONTEXT_HUB.md"],"intent":"Isolate optional planner delivery and pilot sampling without changing authority."},
{"id":"CHG-005","action":"modify","requirement_refs":["REQ-001","REQ-003","REQ-004","REQ-005","REQ-008","REQ-009"],"paths":[".agents/scripts/validate_workflow_contracts.py",".agents/scripts/validate_agent_contracts.py"],"intent":"Validate membership, loading and links. Report sizes and warn on growth. Retire affected editorial pins."},
{"id":"CHG-006","action":"modify","requirement_refs":["REQ-012"],"paths":[".agents/domain/harness/contract-loading.md"],"intent":"Align capability guidance with the delivered validator and runtime checklist."}
]}
```

```yaml
execution_units:
  - unit_id: TASK-002
    state: IMPLEMENTATION
    role: implementer
    required: true
    dependencies: []
    change_ids: [CHG-001]
    paths: [.agents/orchestration/contracts/RUNTIME_CONTRACT.md, .agents/orchestration/contracts/RUNTIME_RECOVERY_CORRECTION.md]
  - unit_id: TASK-003
    state: IMPLEMENTATION
    role: implementer
    required: true
    dependencies: [TASK-002]
    allow_dependency_revalidation: true
    change_ids: [CHG-002, CHG-003, CHG-004, CHG-005, CHG-006]
    paths: [.agents/orchestration/ORCHESTRATOR.md, .agents/orchestration/contracts/DISPATCH_CONTRACT.md, .agents/orchestration/contracts/DISPATCH_APPENDIX_CONTEXT_HUB.md, .agents/scripts/validate_workflow_contracts.py, .agents/scripts/validate_agent_contracts.py, .agents/domain/harness/contract-loading.md]
```

## Unit A — restore R and C

Start only these two files from `ae68341`. Compare with `d89ec8c`, not the draft ledger. Main supplies retained originals, draft and `.analysis/contract-slimming-v4-u2-comparison-{operations,lifecycle,recovery}.md`. Check every Part A item (31 + 18 + 23). Record each separately, even overlaps, with original and final locations. Use `restored`, `already covered` (where) or `rejected` (why). Restore every confirmed loss in meaning, not necessarily the suggested sentence. Part B cuts are optional. Estimate only, before final relocations: R about 56–59 KB and C about 41–43 KB.

Keep boot, host verbs, metadata, allocation, dispatch, approvals, trace, reconciliation, publication, stage clock, return, finalization and early holds in R. Retain evidence bindings, replay, CAS rechecks, disabled-registry exceptions and boolean policy checks. Keep root Hub evidence in R. Cite `./DISPATCH_CONTRACT.md#context-hub-lite-optional-planner-delivery`, never H. Preserve the two current `validate_agent_contracts.py` strings in context:

- “`tester_stage.py` writes only `execution.stage_clock`, `execution.dispatch_return`, and `metadata.updated_at`”
- “a value the runtime cannot supply is recorded as `null`, never `0`”

Use `.analysis/contract-slimming-v4-recovery-triggers.md` to check each reference. R must supply the following without opening C:

- Ordinary inspection and admission. Count open, terminal and interrupted attempts, not evidenced no-start. Allow five per work plus one per user grant. Only distinct approved new work starts fresh. No occurrence reset or aggregate limit. Require remaining spend, no effective head, retired nearest predecessor, no conflicting pending effect or fence and no blocking debt.
- One declared PRE unit, not just implicit PRE. Retain declaration fields, sizing, reuse-first selection, unique vectors, ordered first eligible unit, exact dispatch scope and out-of-scope refusal. Include post-delta OIDs, input freshness including absent inputs, boundary digest, occurrence, prefix observations, claim recheck, close seal, accepted delivery and historical replay. Cover aggregate freshness, every required or selected vector exactly once, and zero-obligation attempt, report and manifest.
- Move the complete exit inventory report from C into R. Keep timestamp, all top-level JSON including dot controls, hashes, identities, definition/profile, namespace and status. Reconcile inspect, attempts, results, snapshots, locks, writers, pending claims, boundaries, reviews, partial recovery, returns and blockers with references. Classify active, hold or residual with reasons, uncertainty, individually authorized actions and prerequisites. Rehash changes. Unreadable means unknown. Preserve recorded BLOCKED routes, no invented rejection, no exit/resume/migration and separate clean physical checkout for an approved successor.
- Keep ordinary staged handover rules, including crossing a separate writer, in R. Preserve both mandatory owners, exact paths, direct dependency, ordered baseline and receipt chain, regular-file identity, writer acceptance, freshness and debt constraints. No knowledge or registry transfer, third owner or concurrent mutation. This plan shares no paths.

Replace the blanket read-on-citation instruction in R. Match C's own condition to actual exceptions. Retain abnormal status/history investigation, interruption, no-start, exhaustion or grant, partial work, unresolved claim, admission refusal or operational BLOCKED, non-delivery, integration debt, correction, cancellation, fences, damaged refs, ambiguous publication, marker/lock repair, abnormal holds and quarantine. Include multiple PRE units, stale, skipped or failed PRE, revision, debt migration, staged repair and remediation reapproval. Load C before these actions. Keep normal rules in R even where unchanged files cite C for additional procedures.

Keep one R→C whole-file link. Retain meaningful destinations for incoming links, especially `#multi-unit-pre`, `#direct-failure-scope`, `#stale-cutoff-and-rewind`, `#integration-debt-and-remediation`, `#successor-correction`, `#default-v6-core-lifecycle`, `#metadata-contract`, `#read-only-runtime-exit-inventory`, context-gap measurement, main checkpoints and F03. Keep exceptional details at their existing anchors. No shared line or normalized paragraph of 80 or more characters across core and companion. Move the report, do not copy it.

R's checklist specifies the maintenance policy in REQ-012 without claiming the old CLI already implements it. Until B, honor any wider guide instruction to read C. R and C require every actual exception immediately. Make any newly explicit exception fall under an existing guide trigger or R's mandatory pre-action instruction. Never use the temporary guide to skip a required read.

## Unit B — finish loading and reporting

Establish destinations before removing guide copies. Keep full-read-before-action, exact reload text, preparation decision, early stops, ownership, cancellation, workflow catalog and validation entry points in O. Align O's C row and O/D references to ordinary PRE, budget and handoff with R. Include all exceptional triggers. Add rows before F prompt composition, G artifact or assurance preparation, JEV shadow assessment and H eligibility or sampling. Preserve all eligible nested roles, including implementer.

Keep D's phase echo, `test_execution_plan`, child inputs, PRE read boundary, scoped audit, knowledge, preflight, role-specific intent, baseline, support writes, worker and refusal rules. Keep D's Hub anchor with one whole-file link to H. Move D:80–125 optional delivery and sampling to H. Preserve runtime/role eligibility, opt-in and exclusions, flags, mandatory-first placement, reruns, ordering, escaping, stale sources, diagnostics, fallback, thresholds, cohort decisions and non-authority. Never put optional context in assured bindings. Use one unfenced nonblank `**Loading condition:**` and register H in `APPENDICES["DISPATCH"]`.

In `validate_workflow_contracts.py`, extend `loading_rows` and `validate_appendices` to all live direct siblings. Reject missing, blank, ambiguous, displaced or fenced declarations and invalid companion ownership. Extend `validate_contract_links` to the four adapters named in verification. Preserve source-relative resolution, exact fragments, explicit IDs, duplicate slugs, encoding and fixture roots. Ignore fenced examples and runtime records. Retire affected editorial checks here and in `validate_agent_contracts.py`, including R/T pins, without editing R or T. Preserve live negatives and record pin dispositions.

Replace `report_contract_costs`' five raw scenarios with the spec matrix. Check `discover_workflows` against the catalog and classify direct siblings both ways. Reject stale exclusions. Cache each normalized length once. Keep the success line and `cold_read_bytes` rows. For each positive delta print one `WARNING cold_read_bytes growth` line with path, workflow (null for selection) and signed delta in bytes. Do not change status for size. Update all relevant sections of the existing seven-section capability and link this plan in its history. Last, measure the completed tree and store its 22 literal references. Refresh these after any pre-delivery changes to members.

## Existing conflicts and repair

Record both sides without adjudication. F10: P restricts staged carry, revalidation, shared handover and debt migration. R retains its bounded exceptions, including unstaged shared POST repair. K11: preserve builder amendment support and the preflight-only checkpoint instruction. Preserve installed proof and release acceptance for default verified context activation alongside D's default v6 selection. None grants new authority.

Only B opts in to dependency revalidation. Require genuine POST `production_failure`, admitted settled debt-free proof, eligible prior receipt, replaced dependency, unchanged regular files, matching baseline, fresh return, reconciliation and passed compile. Never infer eligibility from the flag. No revived debt, reset spend or post-allocation unit reapproval. Hold on unsupported lineage or scope. Rollback requires approved coherent disposition of matching docs, code and tests while preserving unrelated work and receipts.

## Preparation and knowledge

```yaml
preparation_targets: []
no_preparation_rationale: Existing validator CLIs and fixtures support PRE without a new callable surface, scaffold or cleanup.
```

```yaml
knowledge_bootstrap: false
knowledge_targets:
  - capability: harness.contract-loading
    doc: .agents/domain/harness/contract-loading.md
    operation: update
    capture_class: new_behavior
    tasks: [TASK-003]
knowledge_registry_changes: []
no_knowledge_rationale:
  - capability: harness.core-admission
    code: no_behavior_change
    capture_class: mechanical
    paths: [.agents/orchestration/ORCHESTRATOR.md, .agents/orchestration/contracts/RUNTIME_CONTRACT.md, .agents/orchestration/contracts/DISPATCH_CONTRACT.md, .agents/tests/test_contract_validators.py]
    note: The loading edits and reporting tests do not change admission or authority.
  - capability: harness.core-owner-recovery
    code: no_behavior_change
    capture_class: mechanical
    paths: [.agents/orchestration/contracts/RUNTIME_RECOVERY_CORRECTION.md]
    note: Relocating ordinary instructions preserves recovery actions and refusals.
  - capability: unmapped
    code: no_capability
    capture_class: mechanical
    paths: [.agents/orchestration/contracts/DISPATCH_APPENDIX_CONTEXT_HUB.md, .agents/scripts/validate_agent_contracts.py]
    note: Moving existing optional guidance and retiring wording checks add no capability.
```

Submit this exact logical schedule. Only PRE and A may defer knowledge. The registry already maps the workflow validator and test file to the target. The test file also matches core admission.

```json
{"contract":"knowledge-staging-schedule/v2","writer_unit_id":"TASK-003","allowed_before_writer_units":["TASK-002"],"allowed_before_writer_checkpoints":["PRE_IMPLEMENT_TESTING"],"must_reconcile_by":"IMPLEMENTATION_EXIT"}
```
