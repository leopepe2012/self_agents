# Tasks — Context Hub Lite v1.2

[Spec](spec.md) owns requirements/decisions; [implementation plan](implementation-plan.md) owns CHG entries; [verification plan](verification-plan.md) owns VP outcomes. Revision 2: D1 selects **P1 only**, D4/D5 approve S1/S2, D6 selects option A, and S3 adds executable intake subject to revised-plan approval. TASK-001–005 and TASK-013 form this instance's executable task set. TASK-014 is retained as not required because no scaffold/reconciliation is needed. TASK-006–012 are retained for later operation/workflows and are **not executable here**. Dependencies never authorize dispatch; planner/main do not perform production/test work.

## Delivery tasks

P1 requirement coverage (literal ID index): REQ-001, REQ-002, REQ-003, REQ-004, REQ-005, REQ-006, REQ-007, REQ-008, REQ-009, REQ-020, REQ-021, REQ-022.

P1 task index: TASK-001, TASK-002, TASK-003, TASK-004, TASK-005, TASK-013; TASK-014 remains not required. P1 case index: VP-001, VP-002, VP-003, VP-004, VP-005; impact-selected regression: VP-013, VP-014. These indexes only expand existing ranges; ownership, dependencies and selection policies remain in the rows and verification plan.

| ID | Phase | Owner | Dependencies | Outcome / change map | Requirements | Cases |
|---|---|---|---|---|---|---|
| TASK-001 | P1 | orchestrator + user | four revised planning artifacts | Re-approve the exact P1 package including S3 DEC-009; S1/S2, option A and phase selection are settled, not open questions. | REQ-001–REQ-009, REQ-020–REQ-022 | approval evidence |
| TASK-014 | P1 — not required | implementer (no dispatch) | none | Retired preparation-only task: empty preparation_targets with rationale; no scaffold or reconciliation exists to perform. Keep ID for traceability; no manifest/compile-only preparation dispatch. | REQ-002, REQ-003, REQ-005, REQ-007, REQ-008 | PRE-O-001 handled by TASK-002 |
| TASK-002 | P1 | tester | TASK-001 revised approval | PRE: CHG-005 and CHG-015, extending existing tests and creating real helper subprocess cases; absent new CLI is readiness-only under normal no-preparation PRE rules. Existing boundaries retain baseline/failure evidence. | REQ-001–REQ-009, REQ-020–REQ-022 | VP-001–VP-005 |
| TASK-003 | P1 | implementer | TASK-002 baseline_ready | Ship CHG-001–CHG-004, approved S1 CHG-006 and S3 CHG-014 as one intake/measurement release; shared shape helper precedes accept CLI. Return actual paths and compile evidence. | REQ-001–REQ-009, REQ-020–REQ-022 | VP-001–VP-005 |
| TASK-004 | P1 | tester | TASK-003 compile accepted | Final P1 verification plus approved S2 CHG-007 registration of prune and accept-helper tests; fresh direct/selected regression evidence. CI registration lands before final evidence snapshot. | REQ-001–REQ-009, REQ-020–REQ-022 | VP-001–VP-005, VP-013, VP-014 |
| TASK-005 | P1 | code_reviewer | TASK-004 tests_passed | Review P1 delta, accept or return findings to owner; confirm no optional delivery and no forbidden paths changed. Orchestrator may release P1 independently. | REQ-001–REQ-009, REQ-020–REQ-022 | approved evidence |
| TASK-006 | P2 later | implementer | later workflow approval; TASK-005 | Account for retained PRE-S-001 with no-scaffold preparation manifest; not executable in WF-CTXHUB-001. | REQ-018 | readiness only |
| TASK-007 | P2 | tester | TASK-006 preparation accepted | PRE: CHG-010 selector/contract cases using explicit subprocess interface. Mark absent new script readiness-only, not successful execution. | REQ-010–REQ-019 | VP-006–VP-009 |
| TASK-008 | P2 | implementer | TASK-007 baseline_ready | CHG-008/009 selector and canonical dispatch procedure. Preserve mandatory prompts and read-only selector. Return compile evidence. | REQ-010–REQ-019 | VP-006–VP-009 |
| TASK-009 | P2 later | tester, then code_reviewer | TASK-008 compile accepted | Tester registers CHG-011 under approved S2 when P2 lands, executes final cases/regressions; reviewer reviews afterward. Separate role dispatches; not executable here. | REQ-010–REQ-019 | VP-006–VP-009, VP-013, VP-014 |
| TASK-010 | P3 later | implementer | later operational/workflow approval | CHG-012: document selected option A and exact sample/threshold procedure; sequence DISPATCH_CONTRACT ownership with TASK-008. Tester reviews VP-010–012 and reviewer reviews docs before adoption. Not executable here. | REQ-023–REQ-025 | VP-010–VP-012 |
| TASK-011 | P3 | orchestrator | TASK-005; TASK-010 procedure accepted; pilot use additionally TASK-009 | CHG-013: historical-first inventory then prospective alternate baseline/pilot assignments; same attribution/quotes; token capture under approved option. Collection never blocks TASK-006–009. | REQ-020, REQ-021, REQ-023, REQ-025 | VP-010, VP-012 |
| TASK-012 | P3 | orchestrator + user | TASK-011 yields 10 usable baseline and 10 pilot samples | Produce cohort report, criteria and per-type breakdown; owner spot-checks quotes. Apply only Expand/Stop rules; user decides other actual outcomes. No fabricated completion while waiting. | REQ-024, REQ-025 | VP-011, VP-012 |
| TASK-013 | P1 | orchestrator | TASK-005 review accepted | Report P1 requirements by evidence; leave REQ-010–REQ-019 and REQ-023–REQ-025 open for later workflows. Baseline collection starts after P1 and cannot delay this release. | REQ-001–REQ-025 | accepted P1 evidence |

New-script PRE need not run missing production code as a successful check. Existing changed boundaries are exercised in PRE; new surface is readiness-only until implemented. Post-implementation evidence is always required. No nested delegation is required by this plan.

## requested_implementation_scope

Paths below are workspace-relative. A path absent from the approved list requires scope reconciliation before mutation. `modify` includes only the named behavior; no broad cleanup. Tests and CI test registration belong to tester; product scripts and canonical docs belong to implementer.

### P1 — exact requested scope for this instance

Production — modify:
- `.agents/agent_instructions/explorer.md`
- `.agents/orchestration/contracts/RUNTIME_CONTRACT.md`
- `.agents/scripts/validate_runtime_state.py`
- `.agents/scripts/prune_runtime_artifacts.py`
- `.agents/orchestration/contracts/RESULT_CONTRACT.md` — approved S1 compatibility wording only.

Production — create:
- `.agents/scripts/accept_context_handoff.py` — S3, DEC-009; pending revised-package approval.

Test artifacts — modify:
- `.agents/tests/test_runtime_state_schema.py`
- `.agents/tests/test_prune_runtime_artifacts.py`
- `.agents/tests/test_contract_validators.py`
- `.agents/tests/test_tester_stage.py`
- `.github/workflows/agent-contracts.yml` — approved S2 test-only registration of prune and accept-helper suites.

Test artifacts — create:
- `.agents/tests/test_accept_context_handoff.py` — S3 subprocess tests, CHG-015.

S1/S2 are approved scope additions, not conditional choices. S3 is approved in principle and included in the revised package for re-approval. No selector test registration is added during P1 because that script/test belongs to later P2.

### P2 — retained later-workflow scope, not requested in this instance

Production:
- create `.agents/scripts/select_optional_context.py`
- modify `.agents/orchestration/contracts/DISPATCH_CONTRACT.md`

Test artifacts:
- create `.agents/tests/test_select_optional_context.py`
- modify `.agents/tests/test_contract_validators.py`
- modify `.github/workflows/agent-contracts.yml` under approved S2 when P2 lands — register `test_select_optional_context.py`; CHG-011.

Reuse P1 validator helper without a new module or helper file. If the implementer discovers the agreed helper contract needs a P1 modification while implementing P2, return the exact dependency to the orchestrator; do not silently broaden P2 scope.

### P3 — retained later operational scope, not requested in this instance

Production documentation — modify:
- `.agents/orchestration/contracts/DISPATCH_CONTRACT.md` — chosen token/sampling/evaluation procedure only.

Test source artifacts: none. Tester uses procedural cases in this plan and existing contract checks. Selected option A adds no automated evaluator, token capture script or fixture file.

Operational artifacts — orchestrator-owned, **not** production implementation permission:
- create `.agents/plans/2026-11-16-context-hub-lite-pilot-report.md` only after operational evaluation is authorized; contains cohort accounting, exact workflow IDs, source session paths/record ranges, per-role token components, gaps/dispatches, type strata, missingness and owner decision. Raw transcripts remain in the existing OMP store, no copying secrets into the report.
- per sampled workflow, modify its existing `.agents/orchestration/runtime/<workflow_id>.json` notes entry for group and approved attribution; preserve schema and transition ownership.
- per sampled workflow, append `.agents/orchestration/runtime/<workflow_id>-evidence/context-gaps.jsonl` under Q30 and gap procedure; never reference that file from runtime state.
- P1 accepted handoff storage remains `.agents/orchestration/runtime/<workflow_id>-evidence/handoffs/<record_id>.md`: orchestrator writes the helper-returned exact bytes and corresponding runtime records. This P1 runtime procedure is distinct from the later cohort work.

The `<workflow_id>` and `<record_id>` substitutions are runtime identities, not permission to mutate arbitrary files. Their concrete safe values are declared by the owner when each workflow is sampled. This planning assignment creates **only** the four Markdown files in this package, not the later operational report.

### Not requested

No changes to `.omp/config.yml`, ORCHESTRATOR.md, result-contract registry/envelope, `dispatch_assurance.py`, `tester_stage.py`, runtime schemas/version, workflow state models, agent adapters, package dependencies or OMP extensions. No added contract file. Test fixtures are generated inside TemporaryDirectory by existing unittest conventions rather than committed generated runtime data.

## Execution boundary

Only P1 paths and tasks above are executable after revised-plan approval. S1/S2 rejection branches are removed. Option A is selected for later TASK-010/011/012; B/C are rejected alternatives, not execution branches. P2 runs in a later workflow reusing this plan, and P3 baseline collection starts after P1 outside this instance. Do not create the P3 report or claim live token/exit outcomes during P1. Gate/approval decisions, runtime state and measurement writes remain orchestrator-owned.
