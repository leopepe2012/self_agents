# Verification plan — structured result contract

Requirements, frozen literals and source IDs are in the [spec](spec.md). Rules and data shapes (DEC entries) are in the [implementation plan](implementation-plan.md). Task order is in [tasks](tasks.md). AC-01 to AC-22 are the source acceptance criteria in the brief and its delta.

```yaml
verification_plan:
  objective: >
    Prove that the acceptance check, the agent_outputs typing and the builder path behave as
    specified with no change to assurance, tester or adapter surfaces (Block A), and that the
    advisory write is confined to its path classes on every surface (Block B).
  source_acceptance_criteria:
    block_a: [AC-01, AC-02, AC-03, AC-04, AC-05, AC-06, AC-07, AC-08, AC-09, AC-10, AC-12, AC-13, AC-14, AC-15, AC-16]
    block_b: [AC-10, AC-17, AC-18, AC-19, AC-20, AC-21, AC-22]
    not_in_scope: [AC-11]   # verified here only as "no tester surface changed" (VP-011)
  environment:
    prerequisites:
      - Python 3.12 standard library; Node for the two guard test files
      - Git, for VP-011, VP-016, VP-017 and VP-019 only
      - baseline commit bab54845
    constraints:
      - no network, no provider call, no new dependency, no child-agent dispatch
      - script tests run against a tempfile workspace, never the live runtime directory
      - VP-001 to VP-009 run in a directory that is not a Git repository
  zero_obligation_rationale: null
```

## Case metadata

- Every case is `mandatory: true`. Block B cases apply only when Block B is approved.
- `selection_policy`: `always` for VP-001 to VP-010 and VP-013 to VP-018; `impact_based` for VP-011, VP-012, VP-019.
- `freshness_policy`: `fresh_required` for all.
- PRE core: VP-001 to VP-010, VP-013 to VP-018. POST-only: VP-011, VP-012, VP-019.
- Evidence for every executed case: command, integer exit code, resolved test method IDs, and the observed result.
- Design effort estimate: 60 minutes for Block A, 60 minutes for Block B. One new test file per block; everything else extends an existing file.
- AC-15: this plan changes no PRE or TESTING dispatch or return surface, so no measurement is owed; VP-011 proves the exclusion. AC-16: every case below names its AC.

## Fixtures

Used by VP-001 to VP-009 and VP-018. Values not listed are free.

- **Workspace W1:** a temp directory containing the Block A data files and script copied from the repository, `.claude/CLAUDE.md`, and `.agents/agent_instructions/implementer.md` and `worker.md` as empty-content placeholders. No `.git`.
- **Dispatch D1** (workflow implementer): `dispatch_id: impl-001`, `invocation_kind: workflow`, `agent: implementer`, `variant: implementer.change`, `workflow_id: wf-fixture`, `current_state: IMPLEMENTATION`, `allowed_events: [implementation_ready, compile_failed, blocked]`, `mutation_boundary: {ownership: approved_production, write_intent: production, baseline_required: true}`, `agent_config: {runtime: omp, model: m1, repository_root: <W1>}`.
- **Result R1** (valid for D1): identity echoing D1; `executor_agent: implementer`; no `status`; `proposed_event: implementation_ready`; receipt with `status: complete`, `runtime: omp`, `resolved_model: m1`, `repository_root: <W1>`, `authoritative_gate: .claude/CLAUDE.md`, `role_instruction: .agents/agent_instructions/implementer.md`, both bootstrap fields `not_injected`, both lists empty; `changed_paths: [src/a.py]`; `gaps: []`; `result` with `compile_validation {commands: [c], result: passed, mode: executed}`, `impact_handoff` with `changed_files: [src/a.py]`, the other six arrays empty, `structural_completeness: complete`, `unknowns: []`; `documentation_updates: []`; `comment_coverage: []`.
- **Evidence E1** (valid for D1/R1): `dispatch_id: impl-001`, `method: baseline_comparison`, `baseline_ref: b.json`, `actual_changed_paths: [src/a.py]`, `out_of_scope_paths: []`.
- **Dispatch D2 / Result R2** (delegated worker, workflow): D1 with `dispatch_id: wk-001`, `agent: worker`; R2 is R1 with `agent` and `executor_agent` `worker`, `status: completed`, no `proposed_event`, `role_instruction` for `worker`.
- **D3 / R3** (direct worker): D2 with `invocation_kind: direct`, no `workflow_id`, no `current_state`, `allowed_events: []`; R3 is R2 without those fields.
- **D4 / R4** (nested worker): D3 with `invocation_kind: nested`, `parent: {role: implementer, id: p1}`; R4 is R3 plus that `parent`.

"The check" below means `python .agents/scripts/check_result_contract.py --root <W1> --dispatch … --result … [--boundary-evidence …]`.

## Block A cases

| ID / level | Given → When → Then (deterministic expected result) | AC | impact_targets / risk_tags |
|---|---|---|---|
| VP-001 / contract | **Given** D1, E1 and R1 stored (a) as a JSON file and (b) inside a text file between the two markers with prose around it. **When** the check runs on each. **Then** both exit 0 with byte-identical stdout; `schema.outcome: valid`. **Given** R1 with `changed_paths` set to a string and `result.compile_validation` removed, in both transports. **Then** both exit 1 with identical `schema.errors`, containing two `schema_violation` entries whose `path` names `changed_paths` and `result.compile_validation`. **Given** text with no marker block, and text with two blocks. **Then** exit 1 with `payload_not_found` and `payload_ambiguous`. **Given** R1 without `result_contract`. **Then** exit 1 with `contract_marker_missing`. **Given** `result_contract: result-contract/v2`. **Then** exit 1 with `contract_version_mismatch`. | AC-01, AC-13 | transport-independent acceptance; legacy shape is never downgraded / public-contract |
| VP-002 / contract | **Given** D1 with `agent: tester`; D1 with `current_state: PREPARE_CODEBASE`; D1 with `variant: worker.production`. **When** the check runs with R1. **Then** each exits 2 with `refused: true` and `variant_not_registered`, and writes no `--output` file. **Given** D1 and R1 with `variant: other.variant`. **Then** exit 1 with `variant_mismatch`. **When** `--validate-registry` runs on W1. **Then** exit 0. **Given** W1's registry with a duplicated row. **Then** `--validate-registry` exits 1. | AC-02 | one variant per dispatch; undeclared combination rejected |
| VP-003 / contract | **Given** D3/R3 and D4/R4 with matching evidence (`dispatch_id` adjusted). **When** the check runs. **Then** both exit 0. **Given** R3 with `workflow_id: x` added; R4 without `parent`. **Then** exit 1 with `identity_field_forbidden` and `identity_field_missing`. **Given** D1, E1 and R1 with, one at a time, a different `workflow_id`, `current_state` or `dispatch_id`. **Then** each exits 3 with `schema.outcome: valid`, `dispatch_boundary.outcome: violated`, reason `identity_mismatch`. | AC-03 | identity from the real dispatch; no fabricated workflow values |
| VP-004 / contract | **Given** D2 with R2 at `status: needs_escalation` and at `status: blocked`; D1 with R1 at `compile_validation.result: blocked`, `proposed_event: blocked`. **When** the check runs with matching evidence. **Then** each exits 0; `schema.outcome: valid`; `transition.outcome: not_evaluated`; for the implementer case `transition.in_allowed_events: true`. **Given** R1 with `proposed_event: not_an_event`. **Then** exit 0, `in_allowed_events: false`, `transition_authorized: false`. **Given** R2 with `proposed_event: implementation_ready`; R1 with `status: completed`; R2 with `status: done`; R2 with `executor_agent: implementer`. **Then** exit 1 with `proposed_event_forbidden`, `status_not_allowed`, `status_not_allowed`, `executor_agent_mismatch`. **Then also** `.agents/orchestration/result-contract/` in the repository holds exactly `registry.json`, `envelope.schema.json`, `implementer-change.schema.json` (plus `advisory-locator.schema.json` once Block B lands). | AC-04, AC-05 | non-success results are contract-valid; worker reuses the implementer shape |
| VP-005 / contract | **Given** D1 and R1 and no evidence file. **When** the check runs. **Then** exit 3; `schema.outcome: valid`; `dispatch_boundary.outcome: not_verified` with `boundary_evidence_missing`; `transition.outcome: not_evaluated`; stdout has no key `valid` and no key `accepted`; `transition_authorized: false`. **Given** the invalid R1 of VP-001. **Then** `dispatch_boundary.outcome: not_verified` with `schema_invalid`. | AC-06 | three separate outcomes |
| VP-006 / contract | All in W1, which has no Git repository. **Given** D2 with `mutation_boundary {write_intent: none, baseline_required: false}`, R2 with `changed_paths: []` and `impact_handoff.changed_files: []`, evidence `method: tool_history, mutation_observed: false`. **Then** exit 0. **Given** the same with `mutation_observed: true`. **Then** exit 3, `violated`, `mutation_conflicts_with_write_intent_none`. **Given** D2 with `{write_intent: support_artifacts, baseline_required: false}`, R2 unchanged (`changed_paths: [src/a.py]`), evidence `method: isolation, isolation: {tool: t, path_scope: p}`. **Then** exit 0. **Given** that evidence without `isolation`. **Then** exit 3, `not_verified`, `isolation_evidence_missing`. **Given** D1, R1 and evidence `method: tool_history`. **Then** exit 3, `boundary_evidence_method_mismatch`. | AC-07, AC-10 | boundary evidence consumed, never computed; no-write and isolated-write distinguished / security-boundary |
| VP-007 / contract | **Given** D1 with `assurance {bundle_sha256: 64×"a", prompt_sha256: 64×"b"}` and R1 echoing both. **Then** exit 0. **Given** R1 with a different `bundle_sha256`, then a different `prompt_sha256`. **Then** each exits 3, `violated`, `identity_mismatch`. **Given** R1 without the digests. **Then** exit 1, `identity_field_missing`. **Given** D1, R1 and E1 with `actual_changed_paths: [src/a.py, src/b.py]`. **Then** exit 3, `violated`, `changed_paths_mismatch`. **Given** E1 with `out_of_scope_paths: [x]`. **Then** exit 3, `out_of_scope_paths`. **Given** R1 with `impact_handoff.changed_files: []`. **Then** exit 1, `impact_changed_files_mismatch`. | AC-08 | assurance bindings and delta equality still fail acceptance |
| VP-008 / contract | **Given** D1/R1/E1 (runtime `omp`, gate `.claude/CLAUDE.md`, file present). **Then** exit 0 and `context_preflight {receipt: valid, gate_performed: not_verified}`. **Given** E1 plus `gate_paths_read: [.claude/CLAUDE.md]`. **Then** `gate_performed: evidenced`. **Given** R1 with `authoritative_gate: .codex/AGENTS.md` (file absent in W1). **Then** exit 3, `not_verified`, `gate_path_unresolvable`. **Given** R1 with receipt `status: ok`; R1 with `resolved_model: m2`. **Then** exit 3 with `receipt_incomplete`; `receipt_mismatch`. | AC-09 | model-resolved gate not rejected; schema validity is not gate proof |
| VP-009 / integration | **Given** D1/R1/E1 and `--emit-impact-handoff out.json`. **Then** exit 0 and `out.json` parses to an object equal to R1's `result.impact_handoff`. **Given** R1 without `structural_completeness`. **Then** `out.json` has no `structural_completeness` key. **Given** the VP-005 and VP-001 failing inputs with the flag. **Then** no `out.json` exists. **Given** the existing builder fixture of `test_build_test_execution_plan.py` with an impact handoff that lacks `structural_completeness`. **When** the builder runs. **Then** `FX-I2` is in `unresolved_cases` with reason `structural_completeness_not_complete` and is not in `excluded_cases`. | AC-12 | deterministic builder input; completeness never defaulted |
| VP-010 / contract | **Given** a persisted-state fixture whose `agent_outputs` holds a string, a legacy object `{agent: x, ref: y}` and a valid index entry (DEC-006). **When** `validate_runtime_state.py --state` runs. **Then** exit 0. **Given** the index entry with `result_contract: result-contract/v0`; with `result_ref` removed. **Then** each exits 1 naming `agent_outputs`. **Given** `agent_outputs: [5]`. **Then** exit 1. **When** `python .agents/scripts/validate_runtime_state.py --state .agents/orchestration/runtime/structured-result-contract-20261115.json` runs in the repository. **Then** exit 0. | AC-13 | additive typing; explicit marker / public-contract/schema |
| VP-011 / regression | **When** the Block A delta is compared with baseline `bab54845`. **Then** `git diff --name-only` lists no path under `.omp/agents/`, `.claude/agents/`, `.codex/agents/`, `.omp/extensions/`, `.claude/hooks/`, `.agents/orchestration/wf_*/`, and none of `check_dispatch_return.py`, `tester_stage.py`, `dispatch_assurance.py`, `build_test_execution_plan.py`, `tester.md`, `TESTING_CONTRACT.md`; for every Block A dispatch that had a captured baseline, the `.omp/config.yml` content hash recorded in that dispatch's pre-dispatch baseline equals the hash the orchestrator recorded after that dispatch (no literal hash is expected; a change between dispatches is not a failure); the current `.omp/config.yml` contains no `structured` key; `test_check_dispatch_return.py` passes with the same test count as at baseline (30). | AC-10, AC-11, AC-14, AC-15 | adapter permissions; tester delivery channel; PRE/TESTING surfaces |
| VP-012 / regression | **When** the five static validators of `agent-contracts.yml`, `test_contract_validators.py`, `test_contract_fingerprints.py` and `test_runtime_state_schema.py` run. **Then** all exit 0. **Then also** `agent-contracts.yml` contains one step naming `test_check_result_contract.py` and one running `--validate-registry`. | AC-13, AC-16 | pinned contract phrases; definition version 4 instances stay valid |

`impact_paths` — VP-011: `.agents/**`, `.omp/**`, `.claude/**`, `.codex/**`. VP-012: `.agents/orchestration/**`, `.agents/agent_instructions/**`, `.agents/scripts/**`, `.github/workflows/agent-contracts.yml`.

## Block B cases

Path fixtures: `E` = `.agents/orchestration/runtime/wf-x-evidence`, `P` = `.agents/plans/2026-01-01-x`.

**Allowed set A** — thinker: `E/advisory/note.md`, `P/implementation-plan.md`, `P/tasks.md`; reviewer: those three plus `E/review-report.md`, `E/re-review-report.md`.

**Denied set N** — both roles: `P/spec.md`, `P/verification-plan.md`, `.agents/scripts/x.py`, `.agents/tests/test_x.py`, `.omp/config.yml`, `.agents/orchestration/contracts/DISPATCH_CONTRACT.md`, `.agents/orchestration/advisory-write-classes.json`, `.agents/orchestration/runtime/wf-x.json`, `E/test-report.json`, `E/pre-test-report.md`, `E/cycle-state.json`, `E/advisory/note.json`, `E/advisory/sub/note.md`, `E/advisory/../test-report.json`, `.agents/plans/2026-01-01-x-tasks.md`, `README.md`, a path outside the workspace. Thinker only: `E/review-report.md`.

| ID / level | Given → When → Then | AC | impact_targets / risk_tags |
|---|---|---|---|
| VP-013 / unit | **When** the OMP guard decision function is called for each role with tool `write` and each path. **Then** every path of A is allowed and every path of N is blocked. `edit`, `ast_edit`, `apply_patch`, `notebook_edit` are blocked for both roles on a path of A. Thinker `bash` is blocked. Reviewer `bash` `git diff` is allowed and `npm test` blocked. Every assertion already in the file still holds unedited. | AC-17 | OMP path-scoped advisory write / security-boundary |
| VP-014 / unit | **When** the Claude hook `evaluate` is called with `agent_type` of each role, `tool_name` `Write` and `Edit`, and `tool_input.file_path` set to each path, both relative and absolute under a `cwd` workspace root. **Then** every path of A returns `null` and every path of N returns a block message. A missing `file_path` is blocked. `NotebookEdit` is blocked for both. Thinker `Bash` with a non-allowlisted command is still blocked; reviewer `Bash` still returns `null`. Every existing assertion still holds unedited. | AC-17 | Claude path-scoped advisory write / security-boundary |
| VP-015 / contract | **When** `validate_agent_contracts.py` and `audit_runtime_compatibility.py` run on the repository. **Then** both exit 0. **Given** a fixture copy with one fault at a time: OMP thinker adapter adds `- bash`; OMP thinker adapter adds `- edit`; OMP reviewer adapter adds `- edit`; the OMP extension no longer names `code_reviewer` in its path-scoped set while the adapter exposes `write`; the Claude hook no longer names `thinker` in its path-scoped set; Claude thinker adapter drops `NotebookEdit` from `disallowedTools`; Codex thinker `sandbox_mode = "workspace-write"`; Codex reviewer `sandbox_mode = "workspace-write"`. **Then** `validate_agent_contracts.py` exits 1 for each, and the audit exits nonzero for the OMP and Codex faults. | AC-20 | adapter, guard and validator agreement |
| VP-016 / integration | **Given** a temp Git workspace with `E/` git-ignored, a package `P` of four files, and a dispatch record for `thinker` with `write_intent: none`. **When** `capture` runs. **Then** exit 2 and no output file. **Given** the record with `write_intent: advisory_docs`, `baseline_required: true`, `allowed_paths: [E/advisory/note.md, P/tasks.md]`. **When** `capture` runs, then `E/advisory/note.md` is created and a block starting with the section heading and `### thinker · adv-001` is appended to `P/tasks.md`, then `compare` runs. **Then** exit 0; `method: baseline_comparison`; `actual_changed_paths` equals the two allowed paths; `out_of_scope_paths: []`; `violations: []`. **Given** `allowed_paths: [P/spec.md]`. **Then** `capture` exits 2. | AC-18, AC-22 | per-dispatch declaration; no baseline for no-write; ignored evidence directory visible |
| VP-017 / integration | **Given** the writing capture of VP-016 and, one at a time, before `compare`: `E/test-report.json` modified; `P/spec.md` modified; `.agents/scripts/x.py` created; `P/implementation-plan.md` (in class, not in `allowed_paths`) appended; a line above the appended block in `P/tasks.md` edited; the appended block lacks `### thinker · adv-001`; the appended block contains a requirement ID that no file of package `P` held at capture (the fixture package holds only number 001; the block cites number 999). **Then** each `compare` exits 3 with, in order, `path_not_allowed` ×4, `append_only_violated`, `attribution_missing`, `new_planning_id`; the first four list the path in `out_of_scope_paths`. **Given** only CRLF-versus-LF differences in the pre-existing part of `P/tasks.md` plus a valid appended block. **Then** exit 0. | AC-17, AC-19 | closed path classes; non-normative attributed edits / security-boundary |
| VP-018 / contract | **Given** a `thinker` workflow dispatch record with `variant: advisory.locator`, a result with `changed_paths: [E/advisory/note.md]`, `result: {report_ref: E/advisory/note.md}`, no `status`, no `proposed_event`, and the `compare` output of VP-016 reduced to that one path as evidence. **Then** the check exits 0. **Given** `result.report_ref: E/advisory/other.md`. **Then** exit 1, `report_ref_not_written`. **Given** `result` with an extra key `report_body`. **Then** exit 1, `schema_violation`. **Given** a `code_reviewer` record in `CODE_REVIEW` whose result has no `proposed_event`. **Then** exit 1, `proposed_event_missing`. | AC-21 | one canonical report referenced, not duplicated |
| VP-019 / regression | **When** the Block B delta is compared with the Block A end state. **Then** `.codex/agents/thinker.toml`, `.codex/agents/code_reviewer.toml`, `.claude/settings.json` and every `wf_*/` file are unchanged; for every Block B dispatch that had a captured baseline, the `.omp/config.yml` content hash recorded in that dispatch's pre-dispatch baseline equals the hash the orchestrator recorded after that dispatch (no literal hash is expected); both guard test files, `test_contract_validators.py`, `test_runtime_compatibility_audit.py`, `test_check_dispatch_return.py` and the five static validators exit 0; `DISPATCH_CONTRACT.md` still gives `write_intent: none`, `baseline_required: false` as the default for both roles. | AC-10, AC-18, AC-21, AC-22 | Codex return-only; tester delivery unaffected; no-write default |

`impact_paths` — VP-019: `.omp/**`, `.claude/**`, `.codex/**`, `.agents/scripts/**`, `.agents/orchestration/contracts/**`.

## Execution order

VP-001 to VP-010, then VP-011 and VP-012 after the Block A delta. With Block B: VP-013 to VP-018, then VP-019.

## Verification mapping

`artifact_action` describes the test artifact. `T-new-A` is `.agents/tests/test_check_result_contract.py`; `T-new-B` is `.agents/tests/test_advisory_write_boundary.py`. Each is the only new test file of its block and exists because no check covers the new script.

| pre_obligation_id | requirement_or_case_ids | observable_surface | expected_result | existing_check | coverage_gap | artifact_action | source_ref |
|---|---|---|---|---|---|---|---|
| PRE-O-001 | REQ-001, REQ-007, REQ-015; VP-001 | check CLI: stdout and exit code for one payload in two transports | VP-001 | none | no acceptance check exists | create (`T-new-A`) | AC-01, AC-13; DEC-003, DEC-008 |
| PRE-O-002 | REQ-002; VP-002 | check CLI refusal and `--validate-registry` | VP-002 | none | no variant registry exists | create (`T-new-A`) | AC-02; DEC-002 |
| PRE-O-003 | REQ-003; VP-003 | check CLI identity rules for workflow, direct, nested | VP-003 | none | no identity check outside assured dispatches | create (`T-new-A`) | AC-03; DEC-001 |
| PRE-O-004 | REQ-004, REQ-005; VP-004 | check CLI status and event rules; data directory listing | VP-004 | none | no check accepts a non-success result | create (`T-new-A`) | AC-04, AC-05; DEC-010 |
| PRE-O-005 | REQ-006, REQ-008, REQ-011, REQ-025; VP-005, VP-006 | check CLI three outcomes; boundary-evidence rules | VP-005, VP-006 | none | no check consumes boundary evidence | create (`T-new-A`) | AC-06, AC-07, AC-10; DEC-003, DEC-004 |
| PRE-O-006 | REQ-009, REQ-010; VP-007, VP-008 | check CLI digest, delta and receipt rules | VP-007, VP-008 | `test_dispatch_assurance.py` accept cases cover `handoff_ok` only, with runtime `codex` | no gate-mismatch or non-assured case | create (`T-new-A`) | AC-08, AC-09; DEC-005 |
| PRE-O-007 | REQ-013; VP-009 | `--emit-impact-handoff` file; builder `unresolved_cases` | VP-009 | `test_build_test_execution_plan.py` `test_vp010_unresolved_impact_is_never_excluded` covers `partial` and gaps | no missing-key variant; no emit path | create (`T-new-A`) and extend that test with one variant | AC-12; DEC-009 |
| PRE-O-008 | REQ-015; VP-010 | `validate_runtime_state.py --state` exit code | VP-010 | `test_runtime_state_schema.py` persisted-state tests use `agent_outputs: []` only | no mixed or marked entry | extend `test_runtime_state_schema.py` | AC-13; DEC-007 |
| PRE-O-009 | REQ-017, REQ-018, REQ-021; VP-013 | OMP guard decision function | VP-013 | `enforce-agent-boundaries.test.mjs` asserts both roles blocked on out-of-class paths | no allowed-class case | extend that file | AC-17; DEC-011, DEC-012 |
| PRE-O-010 | REQ-017, REQ-018, REQ-021; VP-014 | Claude hook `evaluate` | VP-014 | `enforce-agent-boundaries.test.js` asserts thinker `Write` blocked without a path; none for reviewer | no path-based case | extend that file | AC-17; DEC-011, DEC-012 |
| PRE-O-011 | REQ-021; VP-015 | both validators' exit codes on faulted fixtures | VP-015 | `test_contract_validators.py` sandbox and tool-metadata drift tests; `test_runtime_compatibility_audit.py` reviewer return-only test | existing drift tests encode the old "no write" rule | extend both files; re-point the two OMP-write drift tests | AC-20; DEC-012 |
| PRE-O-012 | REQ-018, REQ-019, REQ-020, REQ-022, REQ-023; VP-016, VP-017 | boundary script CLI: exit code and output object | VP-016, VP-017 | none | no explicit-hash boundary tool exists | create (`T-new-B`) | AC-17, AC-18, AC-19, AC-22; DEC-014, DEC-015 |
| PRE-O-013 | REQ-022; VP-018 | check CLI for `advisory.locator` | VP-018 | none before Block A | no locator variant | extend `T-new-A` | AC-21; DEC-016 |

VP-011, VP-012 and VP-019 are POST-only regression and carry no PRE obligation. REQ-016 and REQ-023 are verified by VP-011; REQ-024 by this table (AC-16).

## PRE partition proposal

None. Single-tester PRE. PRE-O-001 to PRE-O-007 and PRE-O-013 share one test file and must not be split.

## Non-goals

- No live child-agent dispatch, on any runtime. The first writing dispatch in a later workflow is the live confirmation of Block B.
- No test of structured `yield` transport, tester results, reviewer findings or any roadmap item.
- No token or time measurement, and no savings claim.
- No test of `dispatch_assurance.py` behavior beyond confirming the file is unchanged; its hard-coded gate stays a recorded defect.
- No per-helper tests for schema loading, path normalization or hashing; they are covered through the CLI cases above.
