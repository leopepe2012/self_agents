# Test scope shadow — implementation plan

**Goal:** Replay [wave 1](design.md) on demand. One Python standard-library script uses existing evidence readers and Git. No integration into delivery. [Spec](spec.md) · [Tasks](tasks.md) · [Verification](verification-plan.md)

```json
{"planning_trace_version":1,"change_map":[
{"id":"CHG-001","action":"create","requirement_refs":["REQ-001","REQ-002","REQ-004","REQ-005","REQ-006","REQ-007","REQ-008","REQ-009","REQ-010","REQ-011","REQ-012","REQ-013"],"paths":[".agents/scripts/test_scope_shadow.py"],"intent":"Read retained cycles, predict, then score."},
{"id":"CHG-002","action":"modify","requirement_refs":["REQ-014","REQ-015"],"paths":[".agents/agent_instructions/planner.md",".agents/agent_instructions/playbooks/tester/final_testing.md"],"intent":"Improve optional evidence without changing checks."},
{"id":"CHG-003","action":"modify","requirement_refs":["REQ-001","REQ-004"],"paths":[".github/workflows/agent-contracts.yml",".agents/domain/index.md"],"intent":"Register the test beside test_scoped*.py (does not match) and the independent capability."},
{"id":"CHG-004","action":"create","requirement_refs":["REQ-004","REQ-013"],"paths":[".agents/domain/harness/test-scope-shadow.md"],"intent":"Document invocation, limits, replay and correction using the seven-section template and plan link."}
]}
```

```yaml
preparation_targets: []
no_preparation_rationale: Delayed imports and subprocess checks can record the absent script in PRE without a scaffold.
```

```yaml
execution_units:
  - unit_id: TASK-002
    state: IMPLEMENTATION
    role: implementer
    required: true
    dependencies: []
    change_ids: [CHG-001, CHG-002, CHG-003, CHG-004]
    paths: [.agents/scripts/test_scope_shadow.py, .agents/agent_instructions/planner.md, .agents/agent_instructions/playbooks/tester/final_testing.md, .github/workflows/agent-contracts.yml, .agents/domain/index.md, .agents/domain/harness/test-scope-shadow.md]
```

Offline predictions neither validate reports nor admit results. Register only their dedicated sources; shared instructions and CI remain unmapped.

```yaml
knowledge_bootstrap: false
knowledge_targets:
  - capability: harness.test-scope-shadow
    doc: .agents/domain/harness/test-scope-shadow.md
    operation: create
    capture_class: new_capability
    tasks: [TASK-002]
knowledge_registry_changes:
  - capability: harness.test-scope-shadow
    doc: .agents/domain/harness/test-scope-shadow.md
    operation: register
    sources: [.agents/scripts/test_scope_shadow.py, .agents/tests/test_test_scope_shadow.py]
    tasks: [TASK-002]
no_knowledge_rationale:
  - capability: unmapped
    code: no_capability
    capture_class: non_capability
    paths: [.agents/agent_instructions/planner.md, .agents/agent_instructions/playbooks/tester/final_testing.md, .github/workflows/agent-contracts.yml]
    note: Optional reporting advice and test inventory introduce no separate runtime behavior.
```

Staging evidence: `{"contract":"knowledge-staging-schedule/v2","writer_unit_id":"TASK-002","allowed_before_writer_units":[],"allowed_before_writer_checkpoints":["PRE_IMPLEMENT_TESTING"],"must_reconcile_by":"IMPLEMENTATION_EXIT"}`.

## Read boundary

`main(argv: list[str] | None = None) -> int` sets `sys.dont_write_bytecode` at module start before local imports. Root from script. `analyze(root: Path, workflow_ids: list[str]) -> dict` sorts unique positional IDs (tester_stage.require_safe_id), default nonhidden runtime JSON stems. Reject unsafe names before lookup. Never execute evidence. Isolate read/schema/Git errors per workflow and history entry; return reason codes, not raw logs. Valid invocation exits 0 even without usable data.

`read_cycle(root: Path, workflow_id: str, ref: dict) -> dict` follows `execution.project_knowledge.boundary_history` in list order, including terminal states. Use `knowledge_core.pointer` and `knowledge_artifact_history.verify` with historical=True, not `closed`: full lifecycle replay is expensive and one defect would discard valid neighbors. Check resolution/boundary contracts, workflow, unique dispatch, tester TESTING mutation, ordered results receipt link, matching boundary/intent/acceptance/plan and cycle token. Require verified dispatch_boundary, allowed transition and valid schema in retained acceptance. Require accepted resolution with ordinary_success for success. **Delivered failures matter:** knowledge_core.py:1540–1545,1635–1660 marks non-success events `failed`; include only verified delivered failed/blocked reports with ordinary_success false, not failed attempts without delivery. Skip unrelated phases; list undelivered attempts. Never bridge an unreadable potential delivery. This checks recorded acceptance, not independent approval, chronology or lifecycle proof.

Read pinned baseline directly. Resolve tester_plan, tester_delivery, stage_dependencies.verification_plan and referenced evidence exclusively through verified snapshot map (report_evidence or case_evidence). Match report refs; use knowledge_plan_trace.declaration on retained verification bytes, version 1 only. No live fallback.

## Review focus: uncertainty before scoring

`classify(command: dict | str) -> str`: tokenize without execution. Recognize python/py unittest file, module, class or discovery/pattern targets versus exact module.Class.test_method lists; suppress broad flag only with linked nonblank expansion_reason. Other runners not_evaluated; ambiguous parsing unknown.

`identity(cycle: dict, case_id: str) -> tuple | None`: compare complete command multisets by case_ids. For scoped runs require unique same-dispatch plan groups.id to evidence group_id join, matching workflow/phase, case sets, test_source and expected/resolved/executed method sets. Compare unittest, module/file, sorted exact methods and plan relative cwd; ignore workspace_root, group labels and dispatch paths. Never downgrade incomplete scoped evidence to literal identity. Otherwise use exact command and cwd. Missing or ambiguous mapping is unknown.

`inputs_changed(root: Path, previous: dict, current: dict, case_id: str) -> bool | None`: overlay entries (null deletes) on each validated head's `ls-tree -rz` via check_knowledge_targets.git; read needed raw blobs with cat-file by object ID, no filters or lazy fetch. Compare both path sets for known test files (test_source.file or explicit command paths) and impact_paths using POSIX fnmatchcase (`*` crosses `/`). Missing tests, absent declarations or no matches across either tree leave uncertainty; one-sided matches prove addition/deletion. Relevant artifact_changes from either report force run. Compare entries by raw SHA-256 and recorded mode without normalization, blobs by verified object identity and Git mode. Mixed: compare raw blob SHA-256 to recorded digest, never recover bytes or normalize CRLF; mismatch forces run conservatively. With equal digests, 0644 matches 100644 and 0755 matches 100755. In either direction, Windows entry 0666 (438) matches Git 100644 but is unknown against 100755. Ambiguous modes, unavailable objects or unsupported types stay unknown.

`decide(previous: dict, current: dict, case_id: str) -> tuple[str, str]`: flatten selected_cases. First delivery S1 only. Prior explicit nonpass or any proven identity/input change wins; otherwise missing proof, absent prior result or reused pass means unknown; only unchanged executed pass permits would_reuse. Ignore current results and freshness here.

`score(cycles: list[dict]) -> dict`: emit `{rule_version:1,workflows,totals}` via analyze. Each workflow: workflow_id,status,reason,cycles; each cycle: dispatch_id,status,reason,commands,cases,misses,environment_or_tooling,confirmed,qualifies,runner_seconds,potential_seconds,blocked_seconds,saving_fraction. Command: index,classification,case_ids,mandatory (by ID),runner_seconds. Case: case_id,outcome,reason,freshness_policy. Use null for missing measures. Score predicted reuse only against fresh pass/fail; tooling misses are a subset. Sum finite nonnegative seconds once per fully mapped all-reuse command, separately if any fresh_required; mixed decisions save nothing. Incomplete command coverage makes savings unknown. Qualify only with nonempty predicted reuse, all such results fresh pass/fail and every executed command mapped and timed. Totals: qualifying_reruns,qualifying_workflows,misses,whole_file_runs,unknown_share (unknown decisions/all decisions),median_saving_fraction (median qualified potential/total); undefined denominators yield null. Count observed misses even outside qualification. Never recommend promotion. Bump rule_version on correction and replay; stop invoking to roll back.

## Guidance

Append advice at planner.md:211 (all known inputs regardless of policy), final_testing.md execution items 1 (retain scoped plan alongside runner evidence in case evidence_refs) and 7 (case_ids and runner_seconds per execution.commands entry when available). Preserve pinned text and report rules. Register only test discovery in CI, never an operational analyzer step.
