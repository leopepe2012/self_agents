# Implementation plan — Project knowledge consolidation guarantee

[Spec](spec.md) owns requirements; [design.md](design.md) owns mechanism and rationale; [tasks](tasks.md) owns order and owners; [verification plan](verification-plan.md) owns cases. Locations, line numbers, test pins and line endings come from the exploration report (`.agents/orchestration/runtime/project-knowledge-20261121-evidence/exploration-report.md`, sections 1-9) and are not repeated here.

## Objective

Deliver REQ-001 … REQ-015: one read-only checker with four modes, two guard predicates with a validator rule, contract and role text in existing files, one on-demand skill, and the definition cutover 4 → 5 with migration of this workflow's own record.

## Decisions

| ID | Decision | Rationale | Rejected alternative |
|---|---|---|---|
| DEC-001 | `docs/domain/index.md` holds exactly one Markdown pipe table with the header `Capability`, `Doc`, `Sources`. One row per capability. `Sources` is a comma-separated list of globs. The checker reads that table only and ignores other content. | A table is what a person or agent edits in place, and it needs no parser beyond the standard library. | A fenced YAML block: the standard library has no YAML parser, and a second syntax would sit beside the declaration grammar. |
| DEC-002 | `plan` receives the planned paths as repeated `--planned-path` arguments. The orchestrator passes the exact requested production and verification paths the planner returned, the same list it records for `PLAN_REVIEW`. No planned path in an enabled project is an error (exit 2). | The requested scope is the only list of exact paths that exists at plan time, and it already has an owner. The check can run in the planning state, so a failure returns to the planner. | Parsing change-map targets: they are free-form and may name components or evidence gaps. Reading `approval.requested_scope` from runtime state: it is written at the transition, after the point where a failed check must still return to planning. |
| DEC-003 | `result` and `complete` compute the changed paths themselves, by content, from a workspace baseline passed as `--baseline`: `result` gets the accepted dispatch's baseline, `complete` gets the baseline captured before the first mutating dispatch after plan approval. A missing or unusable baseline, an unresolvable `head`, or no Git exits 2. | Every production dispatch already has a baseline, with or without a dispatch record. A delta computed from one baseline cannot omit a remediation or worker dispatch. | Reading `<dispatch_id>.boundary.json` and joining those files for the aggregate: the files exist only for dispatches with a dispatch record, and a join cannot show that no file is missing, so a gap would pass. |
| DEC-004 | `validate_workflow_contracts.py` gets one rule keyed by workflow name. In the feature, bug and quick-update models, every `PLAN_REVIEW`/`approved` row must hold `knowledge_declaration_valid`, and every row whose target is `COMPLETED` must hold `knowledge_targets_reconciled`, each exactly once as an element of the guard split on `_and_`. In `wf_code_review` neither may be an element of any guard. | Element equality cannot be satisfied inside a longer predicate; the existing fragment check is a substring test. The exclusion makes U7 checkable. | Adding the names to the existing fragment tuples only: `not_knowledge_declaration_valid` would pass. |
| DEC-005 | `wf_quick_update` uses the same two keys and the same grammar, as one fenced block placed directly after `quick_execution_brief` in the implementation-plan artifact, with no heading or prose. The all-none case is four lines. | One grammar, one parser, one set of tests. | Keys nested inside `quick_execution_brief`, or a one-line shorthand: either is a second syntax to parse and verify. |
| DEC-006 | Enablement is read from the workspace at every check and is not frozen per workflow. A workflow whose plan was approved before the index appeared fails its next `result` or `complete` with `declaration_missing` and returns through the existing plan-revision and approval path. A plan that itself creates `docs/domain/index.md` carries the declaration. | Keeps goal 1 without a switch: no workflow completes in an enabled project without a decision. | Recording "not enabled at approval" in runtime notes and skipping the checks: a note would turn the completion guard off. |
| DEC-007 | `complete` decides the form per A5 from Git: when the implementation plan's path is not Git-ignored, the doc must contain a Markdown link whose target resolves, relative to the doc, to the planning folder or a file in it; otherwise the doc must contain the `--workflow-id` value as a whole token. The search covers the whole doc. | The heading text is in the project's language (A6) and cannot be matched. "Not ignored" also covers a new, uncommitted planning folder. | Accepting either form in both cases: A5 assigns each form to one case. Requiring the reference under a fixed heading: breaks A6. |
| DEC-008 | The migration section keeps its heading and bullets, changes the version to 5, names the history event, and gains one bullet for the 4 → 5 step. Text below. | Version 5 adds no state, field or slot, so the procedure is the existing one. | A separate migration document or a helper script: the contract says to add a helper only on repeated need. |
| DEC-009 | Cutover order: PRE tests first, then one implementer dispatch that applies the cutover set last and whole, then the orchestrator migrates the record before it evaluates that dispatch's event. Detail under "Cutover order". | No transition, guard or state-validating script runs between the bump and the migration. | Migrating before the bump: the record would fail validation under version 4. Updating pinned tests after implementation: breaks spec-first PRE. |
| DEC-010 | The checker prints one JSON object on stdout and uses exit 0 (passed or not enabled), 1 (a finding: the guard is false), 2 (input or evidence unusable). `stale` exits 0 whatever it finds. | Three outcomes the orchestrator must route differently; JSON lets it copy deviations into the final report. | Markdown output: the orchestrator would have to parse prose. |

## Checker contract (CHG-001)

Invocation, with `allow_abbrev=False`; `--root` defaults to `.`; all paths are workspace-relative POSIX and must stay inside the root:

```text
check_knowledge_targets.py plan     [--root R] --implementation-plan P --planned-path X [--planned-path Y ...]
check_knowledge_targets.py result   [--root R] --implementation-plan P --baseline B
check_knowledge_targets.py complete [--root R] --implementation-plan P --baseline B --workflow-id W
check_knowledge_targets.py stale    [--root R] [--capability ID ...]
```

**Enablement first.** When `docs/domain/index.md` is absent, every mode prints `outcome: not_enabled` and exits 0 before it reads any other input.

**Output.** One JSON object: `mode`, `enabled`, `outcome` (`not_enabled | passed | failed | error`; `stale` also uses `unavailable`), `findings[] {code, capability, path, detail}`, `deviations[] {capability, doc}` (`result`, `complete`), `stale[] {capability, doc, reason, commit}` (`stale`). Lists are sorted. `capability`, `path` and `commit` are `null` when not applicable.

**Index (DEC-001).** A capability ID matches `[a-z0-9]+([._-][a-z0-9]+)*` and is not `unmapped`. `Doc` is a `.md` path under `docs/domain/` other than `index.md`. In a glob, `*` and `?` stay inside one path segment, `**` spans segments, and a trailing `/` matches everything below. Cells may be wrapped in backticks. A row with an empty `Doc` or `Sources` cell is incomplete: it is legal and still maps paths. A missing table, a second table with that header, a wrong column count, a duplicate ID, a duplicate `Doc`, or an invalid ID, doc path or glob is `index_malformed` (exit 1) in `plan`, `result` and `complete`. A table with no rows is valid.

**Declaration.** The declaration is the single fenced block in the implementation plan whose first non-blank line starts with `knowledge_targets:`. Its grammar is the two shapes in design.md "Plan declaration" and nothing else: the two top-level keys; `[]` or a block list of flat mappings; plain or quoted scalars; `tasks` as a flow list; `#` comments. No such block is `declaration_missing`. `declaration_malformed` covers: more than one block; a null or non-list value; a target without `doc`, `capability`, `operation` (`create | update`) or a nonempty `tasks`; a rationale without `capability`, `code` or a nonempty `note`; an unknown key or code; `no_capability` with anything but `unmapped`, or `unmapped` with another code; a capability named twice or in both keys; empty targets with no rationale entry. A revision replaces the block in place.

**Path to capability.** A changed or planned path under `docs/domain/` other than `index.md` belongs to the capability whose row `Doc` or whose declared target `doc` equals it. Any other path belongs to every capability with a matching glob. A capability is declared when it is a target's `capability` or a rationale's `capability`.

**`plan` findings.** `target_outside_docs_domain`; `target_doc_mismatch` (the capability has a complete row with a different `Doc`); `update_missing_doc`; `create_existing_doc`; `index_row_not_planned` (a target's capability has no complete row and `docs/domain/index.md` is not a planned path); `unknown_capability` (a rationale names an ID that is neither a row nor `unmapped`); `rationale_doc_missing` (a `docs_still_accurate` rationale names a capability whose row is incomplete or whose row `Doc` file does not exist; `no_behavior_change` on such a capability is allowed); `capability_uncovered` (a planned path maps to an undeclared capability); `path_unmapped_uncovered` (a planned path outside `docs/domain/` maps to no row, there is no `unmapped` entry, and no target introduces a capability without a complete row).

**`result` findings.** The declaration findings above, then for the delta since `--baseline`: `capability_undeclared` (a source path), `doc_capability_undeclared` (a path under `docs/domain/` that belongs to no declared capability). The index gives each capability one doc, so a deviation is a changed doc whose capability has a rationale and no target; it is printed and is not a finding. `result` never requires a declared doc to be present.

**`complete` findings.** Those of `result` on the aggregate delta, plus per target: `target_doc_unchanged` (not in the delta), `target_doc_missing`, `target_doc_empty` (no non-whitespace content), `history_reference_missing` (DEC-007; a path is Git-ignored when `git check-ignore` reports it, so a tracked file is never ignored), `index_row_missing` (no complete row whose `Doc` equals the target's `doc`). Deviations are printed as in `result`.

**Delta since a baseline (DEC-003).** The baseline is a JSON object with `head` (a commit the repository resolves) and `hashes` (path → sha256 of the file's bytes at capture, for every file that was modified or untracked then); other keys are ignored. This is the shape the orchestrator's baselines already have.

```text
candidates = paths that differ in content between <head> and the working tree (renames as delete + add)
             + untracked paths that are not ignored
changed    = { p in candidates or in hashes :
               p not in hashes, or p is missing now, or sha256(p now) != hashes[p] }
```

A stat-only difference is not a change. A file that was dirty at capture and is not in `hashes` counts as changed.

**`stale` (A7).** For each complete row, or each `--capability`: find the doc's last commit; a doc with no commit is listed with `reason: doc_not_committed`; otherwise the doc is listed with `reason: source_newer` and the newest such commit when a commit reachable from `HEAD` and not from the doc's last commit changes a path matching the row's globs. Uncommitted edits are not history and are not listed. Without Git history the outcome is `unavailable`. Exit 0 in every case.

**Errors (exit 2).** `input_unreadable` (plan or baseline file, or a path outside the root), `baseline_unusable`, `git_unavailable`, `planned_paths_missing`.

**Read-only.** The script uses only the standard library, sets `sys.dont_write_bytecode` before any sibling import, runs only read-only Git commands with `GIT_OPTIONAL_LOCKS=0` so Git does not rewrite its index file, and leaves every workspace file, ref and configuration value as it was. Reuse the path-safety pattern of `check_result_contract.py` or `select_optional_context.py` (exploration section 6).

## Guard strings (CHG-008)

The knowledge predicate goes before the preparation predicate on approval rows and last on completion rows. Exact results:

| Model | Row | Guard after the change |
|---|---|---|
| feature, bug, quick | `PLAN_REVIEW`/`approved` → `PREPARE_CODEBASE` | `explicit_user_plan_approval_and_production_and_verification_scope_recorded_and_knowledge_declaration_valid_and_preparation_targets_declared` |
| feature, bug, quick | `PLAN_REVIEW`/`approved` → `PRE_IMPLEMENT_TESTING` | `explicit_user_plan_approval_and_production_and_verification_scope_recorded_and_knowledge_declaration_valid_and_no_preparation_targets_declared` |
| feature | `CODE_REVIEW`/`review_accepted` → `COMPLETED` | `no_blocking_findings_and_completion_artifacts_present_and_knowledge_targets_reconciled` |
| bug | `CODE_REVIEW`/`review_accepted` → `COMPLETED` | `expected_behavior_restored_and_no_blocking_findings_and_knowledge_targets_reconciled` |
| quick | `CODE_REVIEW`/`review_accepted` → `COMPLETED` | `approved_expected_behavior_verified_and_no_blocking_findings_and_knowledge_targets_reconciled` |

`wf_code_review` guard rows do not change. `REMEDIATION_APPROVAL`/`approved` rows do not change.

Validator messages (CHG-009), in the existing `fail(path, ...)` form: `{source}/{event} -> {target}: guard must contain 'knowledge_declaration_valid' exactly once`, the same with `'knowledge_targets_reconciled'`, and for `wf_code_review` `{source}/{event} -> {target}: guard must not contain '<predicate>'`.

## Migration text (DEC-008, CHG-011)

In `TESTING_CONTRACT.md` "Definition-version resume and migration", keep the heading and every sentence not listed here:

- Template line and prose: `workflow_definition_version: 5`; "the current version is `5`".
- Migration bullet: "set `workflow_definition_version: 5`", and "append exactly one history entry with event `definition_migrated` whose source and target are the record's current state".
- New bullet: "Version 5 adds the guard predicates `knowledge_declaration_valid` and `knowledge_targets_reconciled` to the three delivery workflows and no state, template field or artifact slot; `wf_code_review` changes in version only. A version-4 record migrates by the version field and the one history entry. It receives no retrospective knowledge declaration: without `docs/domain/index.md` both predicates are true, and in an enabled project its next knowledge check applies the in-flight rule of the planning contract."

## Change map

Owner `I` = implementer, `T` = tester, `O` = orchestrator. All targets are verified by the exploration report unless marked new.

| ID | Owner | Target | Action | Outcome | Requirements |
|---|---|---|---|---|---|
| CHG-001 | I | `.agents/scripts/check_knowledge_targets.py` (new) | create | The four modes per "Checker contract". | REQ-001–REQ-008, REQ-012 |
| CHG-002 | I | `.agents/skills/self/project-knowledge/SKILL.md` (new) | create | Loaded on demand. Frontmatter `name: project-knowledge` and a description. Doc template with the seven sections of design.md "Doc shape"; index format of DEC-001; writing guidance from U1-U4, U10, A5, A6: about 150 lines, project language, code is the truth, state what was not surveyed, history entry in the two forms, copy no artifact content. | REQ-002, REQ-011 |
| CHG-003 | I | `.agents/agent_instructions/policies/CONCISE_DOCUMENTATION.md` | modify | One short section: capability docs exist in enabled projects; `docs/domain/index.md` is the single authority for capability metadata and docs carry none; pointer to the skill. `documentation_updates` keeps its meaning. | REQ-002, REQ-011 |
| CHG-004 | I | `.agents/orchestration/contracts/PLANNING_CONTRACT.md`, `.agents/agent_instructions/planner.md` | modify | Contract: a "Knowledge declaration" section after the preparation declaration with the two keys, the closed codes and combinations, first touch and index-row rule, the `plan` call and its three exits, failure returns to planning, DEC-005 and DEC-006. Planner: declare per the contract, match planned paths against the index, run `stale` for touched capabilities and report the result in the plan. | REQ-003, REQ-004, REQ-012 |
| CHG-005 | I | `.agents/orchestration/contracts/RESULT_CONTRACT.md`, `.agents/agent_instructions/implementer.md` | modify | Contract: after each accepted `implementer.change` result, and each accepted legacy implementer or delegated-worker production result, the orchestrator runs `result` with that dispatch's baseline; nonzero stops acceptance of further work on that scope and routes to plan revision and approval; deviations are kept for the final report; the schema and `documentation_updates` are unchanged. Implementer: may edit the doc of a declared capability and report it; stops and returns on an undeclared capability, in docs or code; never adds a rationale; loads the skill before writing a capability doc. | REQ-005, REQ-006, REQ-011 |
| CHG-006 | I | `.agents/orchestration/contracts/RUNTIME_CONTRACT.md`, `.agents/orchestration/ORCHESTRATOR.md` | modify | Runtime contract: the exit code of `plan` is the evidence for `knowledge_declaration_valid` and of `complete` for `knowledge_targets_reconciled`; nonzero means the transition is not taken; exit 2 is a blocker, not a pass; `complete` runs before `COMPLETED` with the pre-implementation baseline and the workflow ID; the final report states the knowledge outcome (enabled or not, each capability's decision, docs created or updated, deviations). Orchestrator guide: the three calls at their points in the operating loop. | REQ-007–REQ-009 |
| CHG-007 | I | `.agents/agent_instructions/code_reviewer.md`, `.agents/orchestration/contracts/DISPATCH_CONTRACT.md`, `.agents/orchestration/wf_code_review/WORKFLOW.md` | modify | One exception beside the existing "secondary" wording in each file: capability docs under `docs/domain/` that appear in the diff are primary review targets. The reviewer file also says to check their claims against the changed code and to check that each `no_knowledge_rationale` is true. Testing and evidence-reuse rules are not edited. | REQ-010 |
| CHG-008 | I | `state-model.md` of `wf_feature_development`, `wf_bug_resolving`, `wf_quick_update` | modify | The five guard strings of "Guard strings". | REQ-009 |
| CHG-009 | I | `.agents/scripts/validate_workflow_contracts.py` | modify | The rule of DEC-004 with the messages above. Existing preparation checks unchanged. | REQ-009 |
| CHG-010 | I | `.agents/scripts/validate_runtime_state.py`; all four `state-model.md` | modify | `WORKFLOW_DEFINITION_VERSION = 5`; each header `schema_version: 5`; each template `"workflow_definition_version": 5`. Nothing else in `wf_code_review`. | REQ-013 |
| CHG-011 | I | `.agents/orchestration/contracts/TESTING_CONTRACT.md` | modify | "Migration text". | REQ-013, REQ-014 |
| CHG-012 | T | `.agents/tests/test_check_knowledge_targets.py` (new) | create | Real-subprocess cases for the checker in temporary Git workspaces. | REQ-001–REQ-008, REQ-012 |
| CHG-013 | T | `.agents/tests/test_contract_validators.py` | modify | Update the three tests pinned to version 4 or to the old approval guard; add the predicate-rule mutations, the contract-text checks and the CI enrolment entry. | REQ-009–REQ-011, REQ-013 |
| CHG-014 | T | `.agents/tests/test_runtime_state_schema.py` | modify | Update the version-4 pins to 5; add version 4 to the blocked nonterminal versions. | REQ-013 |
| CHG-015 | T | `.agents/tests/test_workflow_lifecycle_smoke.py` | modify | Add the knowledge-predicate routing check beside the preparation one. | REQ-009 |
| CHG-016 | I | `.github/workflows/agent-contracts.yml` | modify | One step for the new suite, in the existing step form, before the validator steps. Production scope, as in the two earlier workflows that added a CI step. Not part of the cutover set. | REQ-001–REQ-008, REQ-012 |
| CHG-017 | O | `.agents/orchestration/runtime/project-knowledge-20261121.json`; `.agents/orchestration/runtime/advisory-write-20261115.json` | modify; inspect | Migrate the first per DEC-008 and DEC-009. Read the second only to hash it. | REQ-014, REQ-015 |

Existing tests that the bump or the guard edits break, all tester-owned: listed with their owners and required change in the verification plan under "Existing tests updated".

## Cutover order (DEC-009)

1. `PLAN_REVIEW` is approved under version 4. The record and the definition agree.
2. `PRE_IMPLEMENT_TESTING`: the tester applies CHG-012 … CHG-015. The updated pins and the enrolment check are red for the right reason until step 3. The definition is untouched, so every state validation still passes.
3. `IMPLEMENTATION`: one implementer dispatch applies CHG-001 … CHG-007 and CHG-016 in any order, then the cutover set CHG-008 … CHG-011 last and whole. The implementer does not return with the cutover set partly applied; if it cannot finish the set it reverts the set and reports. Its compile validation runs the validators without `--state`.
4. On that dispatch's return, before the orchestrator evaluates the proposed event, runs `tester_stage.py`, or validates state: if the validator constant is 5 and the record is 4, the orchestrator performs CHG-017. This holds for every proposed event, including `compile_failed` and `blocked`.
5. Normal flow resumes: `implementation_ready` → `TESTING` → `CODE_REVIEW` → `COMPLETED`, all under version 5.

Between steps 3 and 4 the record does not validate. Nothing reads it in that window: the only callers of `validate_runtime_state.py` are scripts the orchestrator or tester runs, and no hook or extension calls it. `PLAN_REVIEW` approval of this workflow is evaluated under version 4 and has no knowledge predicate; its `COMPLETED` guard has one, and `complete` returns `not_enabled` here because this repository has no index.

## Invariants and risks

- Preserve every pinned string named in exploration section 8; add text beside pinned sentences, never inside them. Keep the heading `### Definition-version resume and migration`.
- Line endings: keep each edited file as it is in the working tree (exploration section 8 table). New files use LF.
- No edit to `implementer-change.schema.json`, any runtime-state schema, `registry.json`, adapters, `.yaml.bak` files, `.omp/config.yml` or `.omp/extensions/jev/yarn.lock`. No new state, event, role or contract file.
- The checker forces a doc only where the rationale contradicts its absence: `docs_still_accurate` on a doc-less capability is `rationale_doc_missing` in `plan`. `no_behavior_change` on a doc-less capability passes; first-touch creation for it is a planner rule in CHG-004, checked at plan approval and in review.
- Risk: an orchestrator that passes the wrong baseline to `complete` narrows the aggregate. The contract text names the baseline exactly, and the final report cites its path.
- Risk: other nonterminal version-4 records stop validating. Only `advisory-write-20261115` exists here and U21 covers it.
- Rollback: revert CHG-008 … CHG-011 together and set the record back to 4 with a second history entry. The checker, skill and text changes are inert without the guards.

## Preparation declaration

```yaml
preparation_targets: []
no_preparation_rationale: "The only new PRE surface is a CLI script. PRE tests drive it as a real subprocess, so its absence is a planned missing contract, not an import error. All other PRE obligations extend existing tests against existing files. No scaffold exists that needs retention, cleanup or replacement."
```

This repository is not enabled, and the definition in force at this plan's approval is version 4, so this package carries no knowledge declaration.

## Completion conditions

Every always-selected case in the verification plan passes; the three validators and the registry check exit 0; `validate_runtime_state.py --state` passes on this workflow's record; `advisory-write-20261115.json` has its baseline hash; the final report states the knowledge outcome and the advisory-write limitation.
