# Shadow fixes — implementation plan

## quick_execution_brief

Correct [spec](spec.md) findings in the existing Python reader without changing delivery. [Tasks](tasks.md) · [Verification](verification-plan.md)

```json
{"planning_trace_version":1,"change_map":[
{"id":"CHG-001","action":"modify","requirement_refs":["REQ-001","REQ-002","REQ-003","REQ-004","REQ-005","REQ-006","REQ-007","REQ-008","REQ-009"],"paths":[".agents/scripts/test_scope_shadow.py"],"intent":"Validate retained proof before reuse; isolate scoring."},
{"id":"CHG-002","action":"modify","requirement_refs":["REQ-011"],"paths":[".agents/domain/harness/test-scope-shadow.md"],"intent":"Qualify both unknown statements, explain proof limits and v1 exception; link this plan in history."},
{"id":"CHG-003","action":"modify","requirement_refs":["REQ-001","REQ-002","REQ-003","REQ-004","REQ-005","REQ-006","REQ-007","REQ-008","REQ-009","REQ-011"],"paths":[".agents/scripts/test_scope_shadow.py",".agents/domain/harness/test-scope-shadow.md"],"intent":"Conditional remediation only for accepted in-scope production findings."}
]}
```
```yaml
knowledge_bootstrap: false
knowledge_targets:
  - capability: harness.test-scope-shadow
    doc: .agents/domain/harness/test-scope-shadow.md
    operation: update
    capture_class: new_behavior
    tasks: [TASK-003]
knowledge_registry_changes: []
no_knowledge_rationale: []
```

```yaml
preparation_targets: []
no_preparation_rationale: Existing analyze, classify and CLI surfaces suffice; no scaffold or cleanup.
```

```yaml
execution_units:
  - unit_id: TASK-002
    state: IMPLEMENTATION
    role: implementer
    required: true
    dependencies: []
    change_ids: [CHG-001]
    paths: [.agents/scripts/test_scope_shadow.py]
  - unit_id: TASK-003
    state: IMPLEMENTATION
    role: implementer
    required: true
    dependencies: [TASK-002]
    allow_dependency_revalidation: true
    change_ids: [CHG-002]
    paths: [.agents/domain/harness/test-scope-shadow.md]
```

Retain for scope and binding: `{"contract":"knowledge-staging-schedule/v2","writer_unit_id":"TASK-003","allowed_before_writer_units":["TASK-002"],"allowed_before_writer_checkpoints":["PRE_IMPLEMENT_TESTING"],"must_reconcile_by":"IMPLEMENTATION_EXIT"}`.

## Evidence before decisions

1. In `read_verified`/`read_workflow` reconcile ordered (dispatch_id, receipt) pairs **before** filtering phases (`knowledge_core.py:320–323`). Every mutation with non-null receipt consumes its matching link, including failed returns, PRE, implementation, remediation and no-delivery returns. Reviews and receiptless retired attempts consume none. Skip proven non-deliveries; include delivered failed/blocked reports. Keep duplicate/link rejection local. Unexplained intervening links or unreadable possible deliveries sever adjacency; resume at the next uniquely matched delivery with `previous_unreadable`, then compare normally. Never replay the full lifecycle.
2. Enforce `changed_paths_v2` shape only (`check_knowledge_targets.py:602–617`, including relative_posix, exact keys, null deletions, lowercase SHA-256 and integer modes 0–07777). No live reads. In `file_changed`, differing OIDs prove change before availability checks. For equal regular entries require cached `blob_digest` via existing no-lazy-fetch `git`; unavailable means uncertainty. Preserve raw-byte and mode rules.
3. In `command_facts` require each mapping a nonempty list of distinct nonblank selected IDs. Any invalid mapping counts as missing for all cases and savings. Reject absent/blank text before any tokenization, including `classify`.
4. `command_paths`: independently require each command in both cycles to supply verified scoped source or explicit files. Accept simple `pytest`, `python -m pytest` or `python -m unittest` followed by one or more literal relative `.py` operands under recorded workspace-relative cwd; pytest also allows `::` identifier selectors and trailing `-k` plus one identifier. Normalize path separators for lookup only. No traversal, expansion, shell composition, discovery, wrappers or other syntax as proof. Option values never count. Retain known file changes even beside uncertainty. Non-scoped identity remains exact text and cwd, even for opaque commands.
5. Recognize actual scoped runner invocations, not wrapper substrings. `scoped_identity` keeps unique retained joins; enforce `run_scoped_tests.py:94–159` identity constraints lexically on both sides: integer interface 1, method granularity, unique nonblank matching IDs, module-qualified methods, dotted identifiers matching `.py` stem, safe relative source and nonblank cwd (reject drives, roots and `..` before normalization). Ignore labels, ordering and dispatch paths. Separately require **previous** executed passes to have integer exit 0, exact all-passed method outcomes, snapshot_match true and equal valid group/input/post snapshots including source (runner lines 41–68,268–300; no live checks). Never use current success evidence to predict.
6. `inputs_changed`/`decide`: apply spec precedence across verified identities, exact nonblank expected_result and nonempty impact_paths sets. Compare union of known globs, test files and both cycles' edits, preserving fnmatchcase across `/`. Missing declarations or unmatched patterns leave doubt, not an early return.
7. `measure`/`score`: treat absent results locally, count only executed pass/fail. Reject negative, boolean, overflowing or nonfinite seconds and nonfinite sums before savings; retain valid neighbors and misses. Serialize with `allow_nan=False`.

Low operational risk: opaque validators may increase unknown share. Other case fields remain out of scope. No integration or deployment; stop invoking to roll back.
