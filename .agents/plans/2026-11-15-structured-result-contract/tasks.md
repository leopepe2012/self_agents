# Tasks — structured result contract

Requirements are in the [spec](spec.md), changes in the [implementation plan](implementation-plan.md), cases in the [verification plan](verification-plan.md).

A dependency orders work. It does not authorize a dispatch or a transition. Every production and test task is pending approval. Tasks marked **B** run only if Block B is approved; if it is not, they stay `not_approved` and every other task ignores its Block B part.

| Status | ID | Block | Owner | Depends on | Work | Requirements | Verification |
|---|---|---|---|---|---|---|---|
| pending | TASK-001 | A, B | orchestrator and user | four artifacts ready | `PLAN_REVIEW`. Approve Block A, or Blocks A and B, each with its production, test-only and verification scope below. Record the answer to each of the spec's ten confirmation items. | REQ-001 to REQ-025 | approval references recorded |
| pending | TASK-002 | A, B | implementer | TASK-001 | `PREPARE_CODEBASE`. Write the manifest: no entries, one gap per approved surface (PRE-S-001; PRE-S-002 only with Block B), the no-scaffold rationale, executed compile evidence for the unchanged scripts. Create no stub. | REQ-007, REQ-019 | manifest accounts for each approved surface |
| pending | TASK-003 | A, B | tester | TASK-002 manifest accepted | PRE, single tester. Author the spec-first tests of CHG-008 for PRE-O-001 to PRE-O-008, and of CHG-017 for PRE-O-009 to PRE-O-013 with Block B. New-script obligations are readiness-only; obligations on existing modules execute and are expected red. | REQ-001 to REQ-010, REQ-013, REQ-015, REQ-017 to REQ-022 | VP-001 to VP-010; with Block B VP-013 to VP-018 |
| pending | TASK-004 | A | implementer | TASK-003 `baseline_ready` | CHG-002 and CHG-003: registry, two schemas, the check script. | REQ-001 to REQ-010, REQ-013, REQ-025 | VP-001 to VP-009 |
| pending | TASK-005 | A | implementer | TASK-003 `baseline_ready` | CHG-004: `agent_outputs` item typing and the marker check, as one change. | REQ-015 | VP-010 |
| pending | TASK-006 | A | implementer | TASK-004, TASK-005 | CHG-001, CHG-005, CHG-006, CHG-007. Run the pin inventory first. Confirm CHG-009 targets are byte-identical. Return compile validation and the factual `impact_handoff` for the Block A delta. | REQ-003 to REQ-007, REQ-011, REQ-013, REQ-015, REQ-016, REQ-023 | VP-011, VP-012 |
| pending | TASK-007 | B | implementer | TASK-006 | CHG-010, CHG-011, CHG-012, CHG-013 as one change: class data, both guards, four adapters, both validators. `node --check` and both guard test files before handoff. | REQ-017, REQ-018, REQ-021 | VP-013, VP-014, VP-015 |
| pending | TASK-008 | B | implementer | TASK-007 | CHG-014 and CHG-016: boundary script and the `advisory.locator` variant. | REQ-018, REQ-019, REQ-020, REQ-022 | VP-016, VP-017, VP-018 |
| pending | TASK-009 | B | implementer | TASK-008 | CHG-015 and the CI step of CHG-017. Run the pin inventory first. Confirm CHG-018 targets are unchanged. Return compile validation and the `impact_handoff` for the Block B delta. | REQ-011, REQ-017, REQ-019, REQ-020, REQ-021 | VP-015, VP-019 |
| pending | TASK-010 | A, B | tester | TASK-006 (and TASK-009 with Block B) with valid compile evidence | Final `TESTING`. Fresh-run every `always` case of the approved blocks and the regression cases the orchestrator selects. | REQ-001 to REQ-011, REQ-013, REQ-015 to REQ-024 | VP-001 to VP-012; with Block B VP-013 to VP-019 |
| pending | TASK-011 | A, B | code_reviewer | TASK-010 `tests_passed` | Review the actual delta, return-only (DEC-008). Confirm no definition file changed, Block A changed no adapter or guard, and no roadmap item was activated. Findings go to the owning role. | REQ-001 to REQ-025 | cases selected from the findings |
| pending | TASK-012 | A, B | orchestrator | TASK-011 accepted | Final report by requirement ID. Report REQ-012 and REQ-014 as `open`, REQ-002 and REQ-016 as `partial`, and Block B requirements as `open` if Block B was not approved. Record the roadmap and the `handoff_ok` gate defect. | REQ-001 to REQ-025 | all accepted evidence |

TASK-004 and TASK-005 touch disjoint files and may run in either order.

## Approval package for TASK-001

This is `requested_implementation_scope`. A target outside these lists is returned to the orchestrator as a scope gap.

### Block A

**Production (implementer)**

- Create: `.agents/orchestration/contracts/RESULT_CONTRACT.md`; `.agents/orchestration/result-contract/registry.json`, `envelope.schema.json`, `implementer-change.schema.json`; `.agents/scripts/check_result_contract.py`.
- Modify: `.agents/orchestration/ORCHESTRATOR.md`; in `.agents/orchestration/contracts/`: `DISPATCH_CONTRACT.md`, `RUNTIME_CONTRACT.md`, `SUBAGENT_TASK_PROMPT_TEMPLATE.md`, `SUBAGENT_DISPATCH_ARTIFACT_GUIDE.md`; `.agents/orchestration/runtime-state.common.schema.json`; `.agents/scripts/validate_runtime_state.py`; `.agents/agent_instructions/implementer.md`, `worker.md`; `.github/workflows/agent-contracts.yml`.
- Evidence (implementer): `.agents/orchestration/runtime/structured-result-contract-20261115-evidence/codebase-preparation.json` and the implementation report.

**Test-only (tester)**

- Create: `.agents/tests/test_check_result_contract.py`.
- Modify: `.agents/tests/test_runtime_state_schema.py`, `.agents/tests/test_build_test_execution_plan.py`.

**Verification scope:** VP-001 to VP-012.

### Block B

**Production (implementer)**

- Create: `.agents/orchestration/advisory-write-classes.json`; `.agents/scripts/advisory_write_boundary.py`; `.agents/orchestration/result-contract/advisory-locator.schema.json`.
- Modify: `.omp/extensions/enforce-agent-boundaries.mjs`; `.claude/hooks/enforce-agent-boundaries.js`; `.omp/agents/thinker.md`, `.omp/agents/code_reviewer.md`; `.claude/agents/thinker.md`, `.claude/agents/code_reviewer.md`; `.agents/scripts/validate_agent_contracts.py`, `.agents/scripts/audit_runtime_compatibility.py`, `.agents/scripts/check_result_contract.py`; `.agents/agent_instructions/thinker.md`, `code_reviewer.md`, `README.md`; `.agents/orchestration/contracts/DISPATCH_CONTRACT.md`, `PLANNING_CONTRACT.md`, `RESULT_CONTRACT.md`; `.agents/orchestration/result-contract/registry.json`; `.claude/CLAUDE.md`, `.codex/AGENTS.md`, `.omp/AGENTS.md`, `.omp/README.md`, `.agents/RUNTIME_COMPATIBILITY.md`; `.github/workflows/agent-contracts.yml`.
- Conditional: `.omp/extensions/nested-delegation-guard.mjs`, limited to exporting its existing component-walk function.

**Test-only (tester)**

- Create: `.agents/tests/test_advisory_write_boundary.py`.
- Modify: `.omp/extensions/enforce-agent-boundaries.test.mjs`, `.claude/hooks/enforce-agent-boundaries.test.js`, `.agents/tests/test_contract_validators.py`, `.agents/tests/test_runtime_compatibility_audit.py`, `.agents/tests/test_check_result_contract.py`.

**Verification scope:** VP-013 to VP-019.

### Not in scope for either block

`.omp/config.yml` (user-owned; it may change outside this workflow, and no dispatch may change it); every file under `.agents/orchestration/wf_*/`; `.codex/agents/*.toml`; `.claude/settings.json`; `.agents/scripts/dispatch_assurance.py`, `check_dispatch_return.py`, `tester_stage.py`, `build_test_execution_plan.py`, `validate_subagent_dispatch.py`; `.agents/agent_instructions/tester.md`; `contracts/TESTING_CONTRACT.md`; every roadmap item in the spec.
