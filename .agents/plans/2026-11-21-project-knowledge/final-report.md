# Final report — Project knowledge consolidation guarantee (`project-knowledge-20261121`)

Workflow `wf_feature_development`, definition version 5 (this workflow bumped it from 4). Outcome: **delivered, tested (three TESTING cycles, the last two passed) and reviewed (two review cycles); nothing is committed or pushed.** One minor review finding (CR-006) is deferred by the user's explicit decision and listed under "Limits".

Companions: [design](design.md), [spec](spec.md), [implementation plan](implementation-plan.md), [tasks](tasks.md), [verification plan](verification-plan.md). Evidence directory (git-ignored, local only): `.agents/orchestration/runtime/project-knowledge-20261121-evidence/`, called `E/` below. Runtime state: `.agents/orchestration/runtime/project-knowledge-20261121.json`.

## What was delivered

Production, 20 approved paths, all changed:

- `.agents/scripts/check_knowledge_targets.py` (new, about 660 lines, standard library, read-only): modes `plan`, `result`, `complete`, `stale`; exit 0 passed or not enabled, 1 finding, 2 unusable evidence; `stale` always 0.
- `.agents/skills/self/project-knowledge/SKILL.md` (new): index format, seven-section capability doc template, change-history rule.
- Guards and version: `knowledge_declaration_valid` on both `PLAN_REVIEW` → `approved` rows and `knowledge_targets_reconciled` on the `COMPLETED` row of `wf_feature_development`, `wf_bug_resolving`, `wf_quick_update` (each workflow keeps its own existing completion guard text); `validate_workflow_contracts.py` requires each exactly once as an `_and_` element and forbids both in `wf_code_review`; `workflow_definition_version` 4 → 5 in `validate_runtime_state.py`, the four state-model headers and templates, and `TESTING_CONTRACT.md` (migration text).
- Contract and role text: `PLANNING_CONTRACT.md` (knowledge declaration), `RESULT_CONTRACT.md` and `RUNTIME_CONTRACT.md` (result and completion checkpoints, required baseline shape, clean-filter limit), `DISPATCH_CONTRACT.md`, `ORCHESTRATOR.md`, `planner.md`, `implementer.md`, `code_reviewer.md`, `wf_code_review/WORKFLOW.md` (changed capability docs under `docs/domain/` are primary review targets), `CONCISE_DOCUMENTATION.md` (capability docs; `docs/domain/index.md` is the single metadata authority).
- `.github/workflows/agent-contracts.yml`: one step for the new suite (implementer-owned, as in earlier workflows).

Tests, 4 approved paths: new `.agents/tests/test_check_knowledge_targets.py` (9 methods, subtests over one fixture, real subprocess in temporary Git repositories); extended `test_contract_validators.py`, `test_runtime_state_schema.py`, `test_workflow_lifecycle_smoke.py`.

Not changed: `implementer-change.schema.json`, `registry.json`, any runtime-state schema, adapters, `.omp/config.yml`, `.omp/extensions/jev/yarn.lock` (both are the user's own).

## Requirements

All fifteen are **completed** against fresh execution in TESTING cycle 3 (`E/test-report.json`, 16 of 16 selected cases passed, none reused). Where a requirement needs more than a case result to be read correctly, "Limits" says so.

| Requirement | Status | Evidence |
|---|---|---|
| REQ-001 not enabled changes nothing | completed | VP-001, VP-011, VP-015 |
| REQ-002 index is the only metadata authority | completed | VP-002 |
| REQ-003 plan declaration rejected when absent, malformed or incomplete | completed | VP-004 |
| REQ-004 first touch creates doc and index row | completed | VP-005, VP-007 |
| REQ-005 result check rejects undeclared capability | completed | VP-006, VP-011 |
| REQ-006 undeclared doc in a declared capability is a printed deviation | completed | VP-006 |
| REQ-007 completion rejects unfulfilled targets | completed | VP-007 (SC-8 fixed in D3), VP-011 |
| REQ-008 aggregate catches later remediation and worker deltas | completed | VP-008 |
| REQ-009 guard predicates and validator rule | completed | VP-012, VP-014 (structural: presence of the predicates, not a live evaluation) |
| REQ-010 capability docs are primary review material | completed | VP-014 |
| REQ-011 doc shape and change-history reference | completed | VP-007, VP-014 |
| REQ-012 stale report | completed | VP-010 |
| REQ-013 version 5 everywhere | completed | VP-013 |
| REQ-014 this workflow's record migrated | completed | VP-016: one `definition_migrated` entry, `E/pre-migration-state.json` and `E/post-migration-state.json` differ only in version, one history entry and `updated_at` |
| REQ-015 `advisory-write-20261115.json` untouched | completed | VP-017: sha256 `cb9031c7fbaaabcef229aa29a6bc122cdde7cbc0401704b9e925fe715de6c6e0`, unchanged |

## Knowledge outcome for this workflow

This repository has no `docs/domain/index.md`, so knowledge checks are not enabled and the package carries no declaration. `check_knowledge_targets.py complete` with the aggregate baseline `E/baseline-pre-testing.json` returned `enabled: false`, `outcome: not_enabled`, exit 0, which makes `knowledge_targets_reconciled` true. No capability docs were created or updated and there are no deviations.

## Verification and review

| Step | Result |
|---|---|
| PRE (`pre-f8fcc083…`, 20 min) | 15 observations: 13 expected red (9 planned missing contract, 4 behavioral mismatch), 2 not executed (PRE-O-014, PRE-O-015); readiness data only |
| TESTING cycle 1 | failed: 15 of 16 passed, VP-007 SC-8 `production_code` (history reference reported for a declared doc absent from the delta; REQ-011 / U18) |
| Implementation D3 | one-line fix in `completion_findings` |
| TESTING cycle 2 | passed 16 of 16 |
| CODE_REVIEW 1 | `findings_found`: CR-001 major, CR-002 major, CR-003 minor, CR-004 minor, CR-005 nit; I reproduced CR-001, CR-003 and CR-004 and confirmed CR-002 against the contracts |
| REMEDIATION_APPROVAL | user approved CR-001 .. CR-004 (two of them add behavior and verification rows) |
| Remediation R1 | `git diff-index` instead of porcelain `diff` (the checker no longer rewrites `.git/index`); baseline shape stated once; nested repository and symlink handling; `stale` diagnostics |
| TESTING cycle 3 | passed 16 of 16; four approved test edits in the new suite; 284 tests run, 11 skipped, none counted as passed |
| CODE_REVIEW 2 | CR-001, CR-002, CR-004, tests and line endings resolved; CR-003 partially resolved; new CR-006 (minor) |

Final fresh run: new suite 9 OK; `test_contract_validators.py` 106 OK; `test_runtime_state_schema.py` 33 OK; `test_workflow_lifecycle_smoke.py` 27 OK; regression suites for the scope selector, tester stage, optional context selector and handoff acceptance OK; `validate_agent_contracts.py`, `validate_workflow_contracts.py`, `validate_test_scope_selector.py`, `validate_runtime_state.py` and `check_result_contract.py --validate-registry` exit 0. Native Windows, Python 3.14. The 11 skips are Windows-limited cases in two regression suites (9 in `test_select_optional_context.py`, 2 in `test_accept_context_handoff.py`); none touch the changed delta and Linux was not exercised by the tester.

## Limits and residual risks

- **CR-006 (minor, deferred by the user).** An untracked nested Git repository sitting exactly at the root of an indexed glob (for example a row mapping `vendor_repo/**` and a nested repo at `vendor_repo/`) makes `result` and `complete` exit 0 without a finding, because the trailing slash that Git reports is stripped and the bare name does not match `vendor_repo/.*`. A plain file in the same glob gives `capability_undeclared`. A nested repo deeper inside a glob matches correctly. Introduced by the approved CR-003 fix; before it this state exited 2. Avoid it by not placing a nested repository at the root of a mapped area. A fix needs a fourth TESTING cycle (the cap of three is used up) and was declined for now.
- **Live use.** The checkpoints were never run in an enabled project: this repository is not enabled, so `plan`, `result` and `complete` were exercised only by the test suite and the orchestrator's temporary-directory demonstrations. The orchestrator must run the three calls itself; the validators prove only that the predicates exist in the state models, as for `preparation_targets`.
- **`advisory-write-20261115` cannot resume** (nonterminal, definition version 4) until its owner migrates it per `TESTING_CONTRACT.md` "Definition-version resume and migration". `validate_runtime_state.py --state` on it now exits 1 with `nonterminal record has 4, current definition is 5`, as planned (U21). Any other nonterminal version-4 record in a project that takes this change is in the same position.
- **Plan wording (CR-005 and a stale sentence).** `implementation-plan.md` line 49 lists `history_reference_missing` per target without "only for a doc in the delta" (REQ-011 governs; the code is right), and line 66 still says `GIT_OPTIONAL_LOCKS=0` prevents index rewrites (it does not; the script no longer relies on it). Left unedited by the user's choice.
- **Reviewer warnings, not defects, left as known limits:** a workflow revised through `plan_revision_ready` skips `PLAN_REVIEW`, so a changed declaration is checked only by `result` and `complete`, which do not repeat the plan-only checks; files marked `assume-unchanged` or `skip-worktree` are invisible to the delta; in `plan`, any `create` target clears an unmapped-path finding even if the new row's globs do not cover the path; a file deleted before the baseline capture always counts as changed, which can give a false `capability_undeclared` for the user's own deletion in a mapped area; `stale --capability` naming an incomplete row is skipped silently; filenames containing `:` or a backslash still make `result` and `complete` exit 2; a configured clean or process filter (for example Git LFS) that would have to run to compare a changed file makes the checker refuse (exit 2) instead of running it, which RUNTIME_CONTRACT.md now states.
- **Review evidence is reading-based.** Both reviewers ran no code (read-only Git shell; a nested explorer was blocked by the delegation guard). The orchestrator reproduced the behavioral claims itself.
- **Advisor reconciliation** stayed in `observe`; the read-only `check` returns `stale` (exit 3) with `session_lineage_unverified`, `session_inventory_empty` and `review_checkpoint_missing`, no outstanding concerns. This is reported as a gap, not as a clean result, and never blocks completion in `observe`.
- **Test size.** The reviewer judged the new suite proportionate and `test_knowledge_predicate_routing` redundant with the validator's accepts-current-tree test; the user kept it.

## Next steps for the user

1. Review the change set and commit it (`.omp/config.yml` and `.omp/extensions/jev/yarn.lock` are yours and were left alone).
2. To use the mechanism in a project: add `docs/domain/index.md` (table `| Capability | Doc | Sources |`, see the `project-knowledge` skill), ensure the project carries this harness version, and migrate any nonterminal workflow records to definition version 5.
3. Decide whether CR-006 and the plan wording deserve a follow-up workflow.
