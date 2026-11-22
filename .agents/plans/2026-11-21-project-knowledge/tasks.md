# Tasks — Project knowledge consolidation guarantee

[Spec](spec.md) owns requirements; [implementation plan](implementation-plan.md) owns CHG and DEC entries; [verification plan](verification-plan.md) owns cases. A dependency never authorizes a dispatch; the orchestrator dispatches each task to its owner after the listed dependencies hold.

## Delivery tasks

| ID | Owner | Depends on | Outcome | Changes | Requirements | Cases |
|---|---|---|---|---|---|---|
| TASK-001 | orchestrator + user | this package | `PLAN_REVIEW` approval of the scopes below, evaluated under definition version 4. Record the sha256 of `runtime/advisory-write-20261115.json` as the reference for VP-017. | — | REQ-001–REQ-015 | approval evidence |
| TASK-002 | tester (PRE) | TASK-001 | Create the checker suite. The script does not exist yet, so these observations are planned-missing-contract. | CHG-012 | REQ-001–REQ-008, REQ-012 | VP-001–VP-011 |
| TASK-003 | tester (PRE) | TASK-001 | Update the pinned tests listed under "Existing tests updated" in the verification plan, and add the new validator, text and enrolment checks. The enrolment check is red until the implementer adds the CI step. May share one dispatch with TASK-002. | CHG-013, CHG-014, CHG-015 | REQ-009–REQ-011, REQ-013 | VP-012–VP-015 |
| TASK-004 | implementer | TASK-002, TASK-003 `baseline_ready` | Checker, skill, contract or role text, and the CI step for the new suite. No workflow-definition file is touched in this task. | CHG-001–CHG-007, CHG-016 | REQ-001–REQ-012 | VP-001–VP-011, VP-014, VP-015 |
| TASK-005 | implementer | TASK-004, same dispatch | Cutover set, applied last and whole: guard rows, validator rule, version 5 in the constant and four models, migration text. Then compile validation without `--state`: `validate_agent_contracts.py`, `validate_workflow_contracts.py`, `validate_test_scope_selector.py`, `validate_runtime_state.py`. Not returned half-applied. | CHG-008–CHG-011 | REQ-009, REQ-013, REQ-014 | VP-012, VP-013, VP-014 |
| TASK-006 | orchestrator | TASK-005 returned, any proposed event | Before evaluating that event or running any state-validating script: copy the record to `project-knowledge-20261121-evidence/pre-migration-state.json`; in one isolated write set `workflow_definition_version: 5`, append one history entry `{from: <current_state>, event: definition_migrated, to: <current_state>, guard, at, evidence}` and set `metadata.updated_at`; copy the result to `post-migration-state.json`; run `validate_runtime_state.py --state` on the record. Only then continue bookkeeping and the transition. | CHG-017 | REQ-014 | VP-016 |
| TASK-007 | tester (TESTING) | TASK-006 passed | Execute every always-selected case and the regression the orchestrator selects. | — | REQ-001–REQ-015 | VP-001–VP-018 |
| TASK-008 | code_reviewer | TASK-007 `tests_passed` | Review the delta; confirm the anti-goals hold and that no path outside the approved scopes changed. | — | REQ-001–REQ-015 | review evidence |
| TASK-009 | orchestrator | TASK-008 `review_accepted` | Run `check_knowledge_targets.py complete` for this workflow (expected `not_enabled`, exit 0, which makes `knowledge_targets_reconciled` true); confirm VP-017; write the final report with the knowledge outcome and the statement that `advisory-write-20261115` cannot resume until its owner migrates it. | CHG-017 (inspect) | REQ-009, REQ-015 | VP-016, VP-017 |

Order that keeps every gate out of the inconsistent window: TASK-001 → TASK-002 and TASK-003 → TASK-004 → TASK-005 → TASK-006 → TASK-007 → TASK-008 → TASK-009. Rationale is DEC-009 in the implementation plan.

If remediation later touches a cutover file, the same rule holds: the record is already at version 5, so no second migration is needed unless the version changes again.

## requested_implementation_scope

Workspace-relative exact paths. A path not listed needs scope reconciliation before mutation.

### Production — implementer

Create:
- `.agents/scripts/check_knowledge_targets.py`
- `.agents/skills/self/project-knowledge/SKILL.md`

Modify:
- `.agents/agent_instructions/policies/CONCISE_DOCUMENTATION.md`
- `.agents/agent_instructions/planner.md`
- `.agents/agent_instructions/implementer.md`
- `.agents/agent_instructions/code_reviewer.md`
- `.agents/orchestration/ORCHESTRATOR.md`
- `.agents/orchestration/contracts/PLANNING_CONTRACT.md`
- `.agents/orchestration/contracts/RESULT_CONTRACT.md`
- `.agents/orchestration/contracts/RUNTIME_CONTRACT.md`
- `.agents/orchestration/contracts/DISPATCH_CONTRACT.md`
- `.agents/orchestration/contracts/TESTING_CONTRACT.md`
- `.agents/orchestration/wf_feature_development/state-model.md`
- `.agents/orchestration/wf_bug_resolving/state-model.md`
- `.agents/orchestration/wf_quick_update/state-model.md`
- `.agents/orchestration/wf_code_review/state-model.md` — version header and template only
- `.agents/orchestration/wf_code_review/WORKFLOW.md` — review-scope exception only
- `.agents/scripts/validate_workflow_contracts.py`
- `.agents/scripts/validate_runtime_state.py` — the version constant only
- `.github/workflows/agent-contracts.yml` — one test step for the new suite

### Test artifacts — tester

Create:
- `.agents/tests/test_check_knowledge_targets.py`

Modify:
- `.agents/tests/test_contract_validators.py`
- `.agents/tests/test_runtime_state_schema.py`
- `.agents/tests/test_workflow_lifecycle_smoke.py`

### Orchestrator-owned, not implementation scope

- `.agents/orchestration/runtime/project-knowledge-20261121.json` — migration (TASK-006) and normal bookkeeping
- `.agents/orchestration/runtime/project-knowledge-20261121-evidence/` — snapshots, baselines, reports
- the final report beside this package

### Not requested

`.agents/orchestration/runtime/advisory-write-20261115.json`; `.agents/orchestration/result-contract/` (schema and registry); every runtime-state schema; `.yaml.bak` files; the three delivery `WORKFLOW.md` guides; adapters under `.claude/`, `.codex/`, `.omp/agents/`; `.omp/config.yml`; `.omp/extensions/jev/yarn.lock`; `docs/`; [design.md](design.md). No staging or commit by any child.
