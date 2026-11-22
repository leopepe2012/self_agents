# Verification plan — Project knowledge consolidation guarantee

[Spec](spec.md) owns requirements and scenarios SC-1 … SC-12; [implementation plan](implementation-plan.md) owns the checker contract, guard strings and decisions; [tasks](tasks.md) owns order. Expected results below are fixed before implementation. The tester does not derive them from code.

## Objective and environment

Prove REQ-001 … REQ-015: the four checker modes with their exit codes and output, the validator rule for the two predicates, the version constant, the contract text, and the cutover of this workflow's record.

- Python standard library and `unittest` only; Git on `PATH`. CI uses Python 3.12.
- Checker tests run the real script as a subprocess against a temporary Git repository with a fixed test identity, as `test_select_optional_context.py` does. A missing script is a failure, not a skip.
- PyYAML is not installed here, so `validate_skill.py` is not run; the skill's structure is checked as text in VP-014.
- Test files are tester-owned. The CI workflow file is implementer-owned production scope. The tester changes no production file and no runtime record.
- Estimated PRE design effort: 150 minutes (one new suite of nine test methods, one per active case VP-001, VP-002, VP-004 … VP-008, VP-010, VP-011; three existing test files extended).

## Checker fixture

Used by VP-001 … VP-011 unless a case says otherwise. A temporary Git repository with one commit holding:

- `docs/domain/index.md` with rows `shop.coupon` → `docs/domain/shop/coupon.md` → `src/coupon/**` (capability A) and `shop.order` → `docs/domain/shop/order.md` → `src/order/**` (capability B);
- both docs, nonempty; `src/coupon/a.py`; `src/order/b.py`; `src/misc/c.py` (matches no row);
- `plans/p1/implementation-plan.md`, where each case writes its declaration block.

A baseline is a JSON file `{head, hashes}` captured by the test at the point the case names. Assertions use the exit code, `outcome`, and the set of `(code, capability)` pairs in `findings`; never the `detail` text.

## Cases

All cases are `mandatory: true`. `always` cases are `fresh_required`.

| ID | Level | Selection | Requirements | Scenarios |
|---|---|---|---|---|
| VP-001 | functional | always | REQ-001 | SC-1 |
| VP-002 | functional | always | REQ-002 | — |
| VP-004 | functional | always | REQ-003 | SC-2, SC-3, SC-4, SC-12 |
| VP-005 | functional | always | REQ-004 | SC-5 |
| VP-006 | functional | always | REQ-005, REQ-006 | SC-4, SC-6, SC-7, SC-10, SC-12 |
| VP-007 | functional | always | REQ-004, REQ-007, REQ-011 | SC-4, SC-5, SC-8, SC-12 |
| VP-008 | functional | always | REQ-008 | SC-11 |
| VP-010 | functional | always | REQ-012 | SC-9 |
| VP-011 | contract | always | REQ-001, REQ-005, REQ-007 | — |
| VP-012 | contract | always | REQ-009 | — |
| VP-013 | contract | always | REQ-013 | — |
| VP-014 | contract | always | REQ-005, REQ-009–REQ-013 | — |
| VP-015 | contract | always | REQ-001–REQ-008, REQ-012 | — |
| VP-016 | contract | always | REQ-014 | — |
| VP-017 | contract | always | REQ-015 | — |
| VP-018 | regression | impact_based | REQ-009, REQ-010, REQ-013 | — |

VP-003 and VP-009 are retired at plan review (user-approved merge): VP-003 is merged into VP-004 and VP-009 into VP-007, with every variant row and expected result kept. The two IDs are not reused.

### VP-001 — Not enabled

- Given the fixture without `docs/domain/index.md`, and an implementation plan with no declaration.
- When each of `plan`, `result`, `complete` and `stale` runs, `plan` with `--planned-path src/coupon/a.py`, `result` and `complete` with a `--baseline` path that does not exist.
- Then each exits 0 and prints `enabled: false`, `outcome: not_enabled`, empty `findings`.

### VP-002 — Index is the single authority

- Given the fixture, a declaration that gives A a `no_behavior_change` rationale, and planned path `src/coupon/deep/x.py`.
- When `plan` runs; then it exits 0 (the `**` glob resolves the path to A).
- When the planned path is `src/order/b.py`; then exit 1 with `(capability_uncovered, shop.order)`.
- When the index has, in turn: no table, a duplicate capability ID, a duplicate `Doc`, a `Doc` outside `docs/domain/`, an ID `unmapped`; then `plan` exits 1 with code `index_malformed` each time.
- When the index gains a row `shop.refund` with an empty `Doc` cell and `src/refund/**`, and the planned path is `src/refund/x.py`; then exit 1 with `(capability_uncovered, shop.refund)` (an incomplete row still maps paths).

### VP-004 — Plan declaration and coverage (includes former VP-003)

Declaration required and well formed. Given the fixture and planned path `src/coupon/a.py`:

- SC-2: the plan has no declaration block → `plan` exits 1 with `declaration_missing`.
- The block is, in turn: `knowledge_targets: null`; a scalar instead of a list; a target without `tasks`; a target with `operation: delete`; a rationale without `note`; code `no_capability` on `shop.coupon`; code `no_behavior_change` on `unmapped`; A in both keys; A named twice; `knowledge_targets: []` with no rationale; two declaration blocks → `plan` exits 1 with `declaration_malformed` each time.

Coverage:

- SC-3: planned `src/coupon/a.py`, only an `unmapped` / `no_capability` rationale → exit 1, `(capability_uncovered, shop.coupon)`.
- SC-4: planned `src/coupon/a.py`, rationale `shop.coupon` / `no_behavior_change` → exit 0, `outcome: passed`.
- SC-12: planned `src/coupon/a.py`, `src/order/b.py`, `docs/domain/shop/coupon.md`; target A `update`; rationale B `docs_still_accurate` → exit 0.
- Target `doc: notes/coupon.md` → exit 1, `target_outside_docs_domain`.
- Target A `create` while the doc exists → exit 1, `create_existing_doc`. Target A `update` after the doc is deleted → exit 1, `update_missing_doc`.
- Target A with `doc: docs/domain/shop/other.md` → exit 1, `target_doc_mismatch`.
- Rationale for `shop.unknown` → exit 1, `unknown_capability`.
- Planned `src/order/b.py`, rationale B `docs_still_accurate`, after `docs/domain/shop/order.md` is deleted or B's row has an empty `Doc` cell → exit 1, `(rationale_doc_missing, shop.order)`. The same two states with rationale B `no_behavior_change` → exit 0.
- `plan` with no `--planned-path` → exit 2, `planned_paths_missing`.

### VP-005 — First touch at plan time

- Given planned `src/refund/api.py`, which matches no row. Unless stated, the declaration is a `no_behavior_change` rationale for `shop.coupon`.
- When the declaration has no `unmapped` entry and no target; then exit 1, `path_unmapped_uncovered`.
- When the rationale is `unmapped` / `no_capability`; then exit 0.
- When the target is `shop.refund`, `docs/domain/shop/refund.md`, `create`, and the planned paths include that doc and `docs/domain/index.md`; then exit 0 (SC-5, plan half).
- When the same target is declared and `docs/domain/index.md` is not a planned path; then exit 1, `index_row_not_planned`.

### VP-006 — Result check

Baseline captured on the clean fixture, then the working tree is edited.

- SC-4: rationale A `no_behavior_change`; edit `src/coupon/a.py` → exit 0, no deviation.
- SC-6: rationale A `docs_still_accurate`; edit `src/coupon/a.py` and `docs/domain/shop/coupon.md` → exit 0, `deviations` equals `[{capability: shop.coupon, doc: docs/domain/shop/coupon.md}]`.
- SC-7: only A declared; edit `docs/domain/shop/order.md` → exit 1, `(doc_capability_undeclared, shop.order)`.
- SC-10: target A; edit `src/coupon/a.py` and `src/order/b.py`, no doc → exit 1, `(capability_undeclared, shop.order)`.
- SC-12: target A, rationale B; edit both sources and A's doc → exit 0.
- Target A declared, A's doc not edited, only `src/coupon/a.py` edited → exit 0 (`result` does not require the doc).
- Edit only `src/misc/c.py` → exit 0.
- A new file `docs/domain/shop/stray.md` that no row or target names → exit 1, `(doc_capability_undeclared, null)`.

### VP-007 — Completion check

Baseline captured on the clean fixture. `--workflow-id wf-demo-1`. Docs that must pass carry a valid history reference, as in the history rows below.

- SC-8: target A `update`; edit `src/coupon/a.py` only → exit 1, `(target_doc_unchanged, shop.coupon)`.
- SC-12: target A, rationale B; edit both sources and A's doc → exit 0.
- SC-4: rationale A only; edit `src/coupon/a.py` → exit 0.
- SC-5: target `shop.refund` `create`; add `src/refund/api.py`, the new doc, and the index row `shop.refund` → `docs/domain/shop/refund.md` → `src/refund/**` → exit 0. Without the row → exit 1, `(index_row_missing, shop.refund)`. With the row and without the doc → exit 1, findings include `(target_doc_unchanged, shop.refund)` and `(target_doc_missing, shop.refund)`.
- Target A `update`, doc rewritten to whitespace only → exit 1, `(target_doc_empty, shop.coupon)`.
- Deviation as in SC-6 is printed and the exit is 0.

Change-history reference, both A5 forms (former VP-009). Target A `update`, A's doc and `src/coupon/a.py` edited, `--workflow-id wf-demo-1`:

- Planning folder not ignored: the doc contains a link to `../../../plans/p1/` or to `../../../plans/p1/spec.md` → exit 0. The doc contains `wf-demo-1` and no such link → exit 1, `(history_reference_missing, shop.coupon)`.
- Planning folder ignored (fixture variant: `plans/` was never committed and `.gitignore` holds `plans/`): the doc contains `wf-demo-1` → exit 0. The doc contains only the link → exit 1, `history_reference_missing`. The doc contains `wf-demo-10` only → exit 1 (whole token).

### VP-008 — Aggregate across dispatches

- Given target A. Baseline B0 on the clean fixture. Dispatch 1 edits `src/coupon/a.py` and A's doc.
- When `result --baseline B0` runs; then exit 0.
- Given baseline B1 captured now (same `head`, `hashes` holding the two edited files), then a remediation edit to `src/order/b.py`.
- When `result --baseline B1` runs; then exit 1, `(capability_undeclared, shop.order)`.
- When `complete --baseline B0` runs; then exit 1, `(capability_undeclared, shop.order)` (SC-11).
- When instead the remediation edits only `src/coupon/a.py` again; then `result --baseline B1` and `complete --baseline B0` both exit 0.

### VP-010 — Staleness report

- Given the fixture commit, then a second commit that changes `src/coupon/a.py` only.
- When `stale` runs; then exit 0 and `stale` equals one entry: `shop.coupon`, its doc, `reason: source_newer`, `commit` equal to the second commit's hash (SC-9).
- When a third commit changes A's doc; then `stale` is empty, exit 0.
- In a fixture variant where `docs/domain/shop/order.md` exists and was never committed; then B is listed with `reason: doc_not_committed`, exit 0.
- When `--capability shop.order` is given in the SC-9 state; then `stale` is empty.
- When the directory is not a Git repository; then `outcome: unavailable`, exit 0.

### VP-011 — Missing evidence is not a pass; the script is read-only

- `result` and `complete` with a `--baseline` path that does not exist, a baseline that is not a JSON object, a baseline without `head`, or a `head` Git cannot resolve → exit 2, `outcome: error`, code `input_unreadable` or `baseline_unusable`. Never exit 0.
- `--implementation-plan` or `--baseline` pointing outside `--root` → exit 2.
- A file that was modified before the baseline, is listed in `hashes`, and is unchanged since → not in the delta: with only that file dirty and it lying under `src/order/`, `result` with only A declared exits 0.
- In-flight opt-in: the index exists, the plan has no declaration → `result` exits 1 with `declaration_missing`.
- After any run of any mode, the workspace file bytes, `git status --porcelain`, `HEAD`, and the listing of `.git` refs equal their values before the run; no `__pycache__` appears beside the script.

### VP-012 — Validator requires the two predicates

- Given a fixture copy of the contract tree after implementation.
- When `validate_workflow_contracts.py` runs unchanged; then exit 0.
- For each of the feature, bug and quick-update models, one mutation at a time, the validator exits 1 with the quoted message part:
  - `knowledge_declaration_valid_and_` removed from one `PLAN_REVIEW`/`approved` row → `guard must contain 'knowledge_declaration_valid' exactly once`;
  - that element renamed to `not_knowledge_declaration_valid` → the same message;
  - the element present twice → the same message;
  - `_and_knowledge_targets_reconciled` removed from the `COMPLETED` row → `guard must contain 'knowledge_targets_reconciled' exactly once`.
- When a `wf_code_review` row into `COMPLETED` gains `_and_knowledge_targets_reconciled`; then exit 1 with `guard must not contain 'knowledge_targets_reconciled'`.
- Lifecycle smoke: in each of the three models both approval guards hold `knowledge_declaration_valid` once and every transition into `COMPLETED` holds `knowledge_targets_reconciled` once, as `_and_` elements; no `wf_code_review` guard holds either.

### VP-013 — Definition version 5

- Each of the four templates has `workflow_definition_version` 5 and each header has `schema_version: 5`; `validate_runtime_state.py` without `--state` exits 0.
- A nonterminal record at version 2, 3 or 4, or without the field, fails with a message containing `workflow_definition_version`.
- A nonterminal record at version 5 passes. A terminal record at version 4 or without the field passes.
- One model's header changed to `schema_version: 4` → `validate_workflow_contracts.py` exits 1 with `schema_version must equal workflow definition version 5, got 4`.

### VP-014 — Contract and role text

Text checks on the real files, in the style of the existing contract-text tests. Each file contains every listed literal:

| File | Required literals |
|---|---|
| `PLANNING_CONTRACT.md` | `knowledge_targets`, `no_knowledge_rationale`, `no_behavior_change`, `no_capability`, `docs_still_accurate`, `unmapped`, `docs/domain/index.md`, `check_knowledge_targets.py plan` |
| `planner.md` | `knowledge_targets`, `check_knowledge_targets.py stale` |
| `RESULT_CONTRACT.md` | `check_knowledge_targets.py result` |
| `implementer.md` | `knowledge_targets`, `project-knowledge` |
| `RUNTIME_CONTRACT.md` | `knowledge_declaration_valid`, `knowledge_targets_reconciled`, `check_knowledge_targets.py complete` |
| `ORCHESTRATOR.md` | `check_knowledge_targets.py` |
| `code_reviewer.md` | a line with both `docs/domain/` and `primary`; `no_knowledge_rationale` |
| `DISPATCH_CONTRACT.md`, `wf_code_review/WORKFLOW.md` | a line with both `docs/domain/` and `primary` |
| `CONCISE_DOCUMENTATION.md` | `docs/domain/index.md` |
| `skills/self/project-knowledge/SKILL.md` | starts with a `---` frontmatter block holding `name: project-knowledge` and a nonblank `description`; `\| Capability \| Doc \| Sources \|` |

And for `TESTING_CONTRACT.md`: the section "Definition-version resume and migration" contains `` current version is `5` ``, `workflow_definition_version: 5` and `definition_migrated`; the file contains no `workflow_definition_version: 4`; the section "Micro-tier testing cycle" contains neither `docs/domain` nor `knowledge` (no exemption for doc-only fixes).

### VP-015 — CI enrolment

- The CI workflow has one uncommented step that runs `unittest` with the exact file name `test_check_knowledge_targets.py` and no glob, checked by the existing enrolment test with that name added to its list. The tester adds the name in PRE; the implementer adds the step (CHG-016), so the check is red in PRE and green after implementation.

### VP-016 — This workflow's record is migrated

Run in `TESTING` after TASK-006; read-only.

- `python .agents/scripts/validate_runtime_state.py --state .agents/orchestration/runtime/project-knowledge-20261121.json` exits 0 and prints `1 persisted instance(s)`.
- The record has `workflow_definition_version` 5 and exactly one history entry with event `definition_migrated`; that entry's `from` equals its `to`.
- `pre-migration-state.json` and `post-migration-state.json` in the evidence directory differ only in `workflow_definition_version` (4 → 5), one appended history entry, and `metadata.updated_at`. Every earlier history entry is equal and in the same order.
- Evidence: the command output, and the key-level diff of the two snapshots.

### VP-017 — The other record and protected files are untouched

- sha256 of `.agents/orchestration/runtime/advisory-write-20261115.json` equals the value recorded at TASK-001. At planning time it was `cb9031c7fbaaabcef229aa29a6bc122cdde7cbc0401704b9e925fe715de6c6e0`.
- `validate_runtime_state.py --state` on that file exits 1 with a message containing `nonterminal record has 4, current definition is 5`. This is the expected, reported limitation.
- `git status --porcelain -- .agents/orchestration/result-contract .agents/orchestration/runtime-state.common.schema.json` prints nothing, and the same holds for the four `runtime-state.schema.json` files.

### VP-018 — Regression (POST only)

Selected when the delta reaches its impact paths: `.agents/orchestration/**`, `.agents/agent_instructions/**`, `.agents/scripts/validate_*.py`.

- `validate_agent_contracts.py`, `validate_workflow_contracts.py`, `validate_test_scope_selector.py`, `validate_runtime_state.py` and `check_result_contract.py --validate-registry --root .` each exit 0.
- These suites pass in full: `test_contract_validators.py`, `test_runtime_state_schema.py`, `test_workflow_lifecycle_smoke.py`, `test_test_scope_selector_contract.py`, `test_tester_stage.py`, `test_select_optional_context.py`, `test_accept_context_handoff.py`.
- Risk tags: shared contract text, global workflow definition. `freshness_policy: fresh_required`.

## Existing tests updated

All are tester-owned and changed in TASK-003, before implementation. They are red between TASK-003 and TASK-005 for the stated reason and green after.

| File and test | Breaks on | Required change |
|---|---|---|
| `test_runtime_state_schema.py` `test_vp001_all_templates_have_workflow_definition_version_4` | bump | Expect 5. |
| `test_runtime_state_schema.py` `test_preparation_schema_and_all_workflow_v4_migration` | bump | Expect 5. |
| `test_runtime_state_schema.py` `test_vp009c_…` | — (stays green) | Add version 4 to the blocked versions. |
| `test_runtime_state_schema.py` `test_vp009d_…`, `test_vp009e_…`, `_migrated_pre_entry_state` and the two CR-004 tests that use it | bump | Fixture version 5. |
| `test_contract_validators.py` `test_workflow_validator_rejects_schema_version_other_than_definition_version` | bump | Anchor `schema_version: 5`, mutate to 4, expect `version 5, got 4`. |
| `test_contract_validators.py` `test_workflow_validator_rejects_inverted_or_contradictory_preparation_guards` | guard edit | The prefix constant gains `knowledge_declaration_valid_and_`. |
| `test_contract_validators.py` `test_workflow_validator_requires_explicit_user_approval_guard` | guard edit | Both pinned guard strings gain `knowledge_declaration_valid_and_` before the preparation predicate. |
| `test_workflow_lifecycle_smoke.py` `test_preparation_declaration_routing` | — (stays green) | Unchanged; the VP-012 smoke check is added beside it. |

No production file is owned by the tester. `validate_workflow_contracts.py`, `validate_runtime_state.py`, the contracts, the state models and `.github/workflows/agent-contracts.yml` are implementer-owned.

## Execution order

VP-012 → VP-013 → VP-014 → VP-015 → VP-001, VP-002, VP-004 … VP-008, VP-010, VP-011 → VP-016 → VP-017 → VP-018.

Commands: `python -m unittest discover -s .agents/tests -p "<file>" -v` for each suite; the validator and hash commands as written in VP-016, VP-017 and VP-018.

## verification_mapping

```yaml
verification_mapping:
  - pre_obligation_id: PRE-O-001
    requirement_or_case_ids: [REQ-001, SC-1, VP-001]
    observable_surface: all four checker modes in a project without docs/domain/index.md
    expected_result: exit 0, outcome not_enabled, no findings
    existing_check: null
    coverage_gap: no test drives check_knowledge_targets.py
    artifact_action: create   # .agents/tests/test_check_knowledge_targets.py
    source_ref: design.md U12, A3, scenario 1
  - pre_obligation_id: PRE-O-002
    requirement_or_case_ids: [REQ-002, VP-002]
    observable_surface: capability lookup from the index table, observed through plan
    expected_result: glob matches resolve to the row's capability; a malformed index exits 1 with index_malformed
    existing_check: null
    coverage_gap: no index parser or test exists
    artifact_action: create   # same file as PRE-O-001
    source_ref: design.md U11, A4; DEC-001
  - pre_obligation_id: PRE-O-003
    requirement_or_case_ids: [REQ-003, SC-2, SC-3, SC-4, SC-12, VP-004]
    observable_surface: plan mode exit code and finding codes
    expected_result: missing or malformed declaration and uncovered capability exit 1 with the stated code; valid coverage exits 0; no planned path exits 2
    existing_check: null
    coverage_gap: no declaration is parsed by any script today
    artifact_action: create   # same file
    source_ref: design.md Plan declaration, Checkpoints; DEC-002
  - pre_obligation_id: PRE-O-004
    requirement_or_case_ids: [REQ-004, SC-5, VP-005, VP-007]
    observable_surface: plan and complete modes for a first-touch capability
    expected_result: plan needs the create target and the index as a planned path; complete passes only with the doc and the index row in the delta
    existing_check: null
    coverage_gap: no first-touch rule is checked today
    artifact_action: create   # same file
    source_ref: design.md U10, scenario 5
  - pre_obligation_id: PRE-O-005
    requirement_or_case_ids: [REQ-005, REQ-006, SC-6, SC-7, SC-10, VP-006]
    observable_surface: result mode exit code, findings and deviations
    expected_result: an undeclared capability in docs or source exits 1; a doc edit in a declared capability exits 0 and is listed as a deviation
    existing_check: null
    coverage_gap: check_result_contract.py compares path sets only and maps nothing to capabilities
    artifact_action: create   # same file
    source_ref: design.md U15, A9, A10; DEC-003
  - pre_obligation_id: PRE-O-006
    requirement_or_case_ids: [REQ-007, REQ-008, SC-8, SC-11, VP-007, VP-008]
    observable_surface: complete mode on the aggregate delta since the pre-implementation baseline
    expected_result: an unfulfilled target or an undeclared capability anywhere in the aggregate exits 1 with the stated code
    existing_check: null
    coverage_gap: no aggregate changed-path check exists
    artifact_action: create   # same file
    source_ref: design.md Checkpoints, Coverage rule; DEC-003
  - pre_obligation_id: PRE-O-007
    requirement_or_case_ids: [REQ-007, REQ-011, VP-007]
    observable_surface: complete mode, change-history reference in both A5 forms
    expected_result: a link to the planning folder when it is not ignored, the workflow ID when it is; the other form exits 1 with history_reference_missing
    existing_check: null
    coverage_gap: no history-reference check exists
    artifact_action: create   # same file
    source_ref: design.md U18, A5; DEC-007
  - pre_obligation_id: PRE-O-008
    requirement_or_case_ids: [REQ-012, SC-9, VP-010]
    observable_surface: stale mode output and exit code
    expected_result: a doc with a newer source commit is listed with that commit; exit 0 in every state
    existing_check: null
    coverage_gap: no staleness report exists
    artifact_action: create   # same file
    source_ref: design.md U9, A7, scenario 9
  - pre_obligation_id: PRE-O-009
    requirement_or_case_ids: [REQ-001, REQ-005, REQ-007, VP-011]
    observable_surface: exit code 2 on unusable evidence; in-flight opt-in; read-only guarantee
    expected_result: unusable baseline or path exits 2 and never 0; an enabled project without a declaration exits 1; no workspace or Git state changes
    existing_check: null
    coverage_gap: new script; no boundary test exists
    artifact_action: create   # same file
    source_ref: spec.md Constraints; DEC-003, DEC-006, DEC-010
  - pre_obligation_id: PRE-O-010
    requirement_or_case_ids: [REQ-009, VP-012]
    observable_surface: validate_workflow_contracts.py rule for the two predicates; state-model guard rows
    expected_result: each predicate is required exactly once as an _and_ element on the three delivery models and forbidden on wf_code_review
    existing_check: test_contract_validators.py preparation-guard mutation tests; test_workflow_lifecycle_smoke.py test_preparation_declaration_routing
    coverage_gap: they cover the preparation predicates only; no COMPLETED guard rule exists
    artifact_action: extend
    source_ref: design.md Checkpoints, A2; DEC-004
  - pre_obligation_id: PRE-O-011
    requirement_or_case_ids: [REQ-013, VP-013]
    observable_surface: WORKFLOW_DEFINITION_VERSION, four headers and templates, resume policy
    expected_result: version 5 everywhere; nonterminal version 4 blocked; terminal records readable
    existing_check: test_runtime_state_schema.py version tests and its test_vp009* tests; test_contract_validators.py schema-version test
    coverage_gap: pinned to version 4
    artifact_action: extend
    source_ref: design.md A2, U20
  - pre_obligation_id: PRE-O-012
    requirement_or_case_ids: [REQ-005, REQ-009, REQ-010, REQ-011, REQ-012, REQ-013, VP-014]
    observable_surface: contract, role, policy and skill text
    expected_result: every literal listed in VP-014 is present; the micro-tier section has no exemption
    existing_check: test_contract_validators.py contract-text tests
    coverage_gap: no test covers the knowledge wording or the version-5 migration text
    artifact_action: extend
    source_ref: design.md Files expected to change, Review, Doc shape; DEC-005, DEC-008
  - pre_obligation_id: PRE-O-013
    requirement_or_case_ids: [REQ-001, REQ-012, VP-015]
    observable_surface: CI enrolment of the new suite
    expected_result: one uncommented step runs the exact file; red in PRE until the implementer adds the step
    existing_check: test_contract_validators.py CI enrolment test (CI_ENROLLED)
    coverage_gap: the new file is not in its list
    artifact_action: extend
    source_ref: design.md Files expected to change
  - pre_obligation_id: PRE-O-014
    requirement_or_case_ids: [REQ-014, VP-016]
    observable_surface: this workflow's runtime record after the cutover
    expected_result: validate_runtime_state.py --state exits 0; version 5; one definition_migrated entry; nothing else changed by the migration
    existing_check: validate_runtime_state.py --state
    coverage_gap: none
    artifact_action: reuse
    source_ref: design.md A11, U19; DEC-009
  - pre_obligation_id: PRE-O-015
    requirement_or_case_ids: [REQ-015, VP-017]
    observable_surface: advisory-write-20261115.json bytes; protected schema files
    expected_result: sha256 unchanged; validator reports the version-4 block; protected files have no diff
    existing_check: validate_runtime_state.py --state; sha256 and git status commands
    coverage_gap: none
    artifact_action: reuse
    source_ref: design.md U21
zero_obligation_rationale: null
```

PRE notes: PRE-O-001 … PRE-O-009 are planned-missing-contract until the script exists. PRE-O-013 is expected red in PRE: the test names the new suite and the CI step does not exist until CHG-016. PRE-O-014 cannot be observed before TASK-006; record it as not executed with that reason. PRE-O-015's hash check already passes in PRE; its validator half is expected to differ until the bump.

## PRE partition proposal

```yaml
pre_test_partition_proposal:
  strategy: dependency_aware
  max_partitions: 2
  partitions:
    - id: PRE-P01
      obligation_ids: [PRE-O-001, PRE-O-002, PRE-O-003, PRE-O-004, PRE-O-005, PRE-O-006, PRE-O-007, PRE-O-008, PRE-O-009]
      rationale: one new test file and one shared fixture; nine test methods; PRE-O-003 shares VP-004 and PRE-O-004, PRE-O-006, PRE-O-007 share VP-007, so they stay together
      effort_hint: high
      assumptions: [the checker contract in the implementation plan is the only interface]
      evidence_refs: [implementation-plan.md Checker contract]
    - id: PRE-P02
      obligation_ids: [PRE-O-010, PRE-O-011, PRE-O-012, PRE-O-013, PRE-O-014, PRE-O-015]
      rationale: existing test files only; no file shared with PRE-P01
      effort_hint: medium
      assumptions: []
      evidence_refs: [exploration-report.md sections 1, 2, 6, 8]
  cross_partition:
    known_shared_resources: []
    known_conflicts: []
    unresolved_dependencies: []
  fallback: sequential
```

## Non-goals

Correctness of capability-doc content; behavior of a live orchestrator run; `validate_skill.py` (PyYAML absent); the pilot project; any knowledge check inside `wf_code_review`.
