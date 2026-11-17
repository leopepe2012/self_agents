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

## Revision 3 — WF-CTXHUB-002 (Phase 2)

Current scope after approval is P2, superseding every earlier “only P1”/“P2 later/not requested” execution statement for this workflow, without changing WF-CTXHUB-001 history. P1 shipped at `55ac407`; no P1 task is reopened. P3 tasks remain excluded.

Literal requirement index: REQ-010, REQ-011, REQ-012, REQ-013, REQ-014, REQ-015, REQ-016, REQ-017, REQ-018, REQ-019.
Literal task index: TASK-006 (retired), TASK-007, TASK-008, TASK-009, TASK-015, TASK-016.
Literal case index: VP-006, VP-007, VP-008, VP-009, VP-015, VP-016; POST-only VP-013, VP-014.
Literal PRE index: PRE-O-006, PRE-O-007, PRE-O-008, PRE-O-009, PRE-O-013, PRE-O-014.

| ID | Owner | Dependencies | Current outcome / changes | Requirements | Cases |
|---|---|---|---|---|---|
| TASK-015 | orchestrator + user | four Revision 3 artifacts | Approve P2 scope and explicit S4/S5/S6 choices; recommendations S4-A, S5-B, S6-A. Approval must include any selected conditional paths, not inherit P1 execution approval. | REQ-010, REQ-011, REQ-012, REQ-013, REQ-014, REQ-015, REQ-016, REQ-017, REQ-018, REQ-019 | approval evidence |
| TASK-006 | implementer; no dispatch | none | Retired: empty preparation declaration; PRE-S-001 historical only; no scaffold, cleanup, manifest or preparation-only compile. | REQ-018 | readiness in TASK-007 |
| TASK-007 | tester | TASK-015 approval | PRE CHG-010: selector subprocess cases and contract assertions, including approved transport replay; missing selector is readiness-only. | REQ-010, REQ-011, REQ-012, REQ-013, REQ-014, REQ-015, REQ-016, REQ-017, REQ-018, REQ-019 | VP-006, VP-007, VP-008, VP-009, VP-015, VP-016 |
| TASK-008 | implementer | TASK-007 baseline_ready | CHG-008, CHG-009 and approved CHG-016: selector, dispatch procedure and bounded runtime wording; return compile evidence. Conditional S4-C/S6-B deltas only if approved. | REQ-010, REQ-011, REQ-012, REQ-013, REQ-014, REQ-015, REQ-016, REQ-017, REQ-018, REQ-019 | VP-006, VP-007, VP-008, VP-009, VP-015, VP-016 |
| TASK-009 | tester, then separate code_reviewer | TASK-008 compile accepted; review follows accepted final testing | CHG-011 enrollment before evidence snapshot; fresh direct tests and selected regressions, then review actual delta. Return findings to correct owner. | REQ-010, REQ-011, REQ-012, REQ-013, REQ-014, REQ-015, REQ-016, REQ-017, REQ-018, REQ-019 | VP-006, VP-007, VP-008, VP-009, VP-015, VP-016, VP-013, VP-014 |
| TASK-016 | orchestrator | TASK-009 testing/review accepted | Create `.agents/plans/2026-11-16-context-hub-lite/final-report-phase2.md`; reconcile requirements to actual evidence, approved options, platform/CI limitations and operational usability. Preserve Phase 1 final-report.md unchanged. No P3 cohort/token claim. | REQ-010, REQ-011, REQ-012, REQ-013, REQ-014, REQ-015, REQ-016, REQ-017, REQ-018, REQ-019 | accepted phase-specific evidence |

### requested_implementation_scope — Phase 2

These are exact workspace-relative proposed paths, not current write authorization. Baseline-only existing artifacts may be read without becoming mutation targets.

Production (implementer), unconditional P2:
- create `.agents/scripts/select_optional_context.py` — CHG-008.
- modify `.agents/orchestration/contracts/DISPATCH_CONTRACT.md` — CHG-009.

Test artifacts (tester), unconditional P2:
- create `.agents/tests/test_select_optional_context.py` — CHG-010.
- modify `.agents/tests/test_contract_validators.py` — CHG-010, explicit REQ-019 extend disposition.
- modify `.github/workflows/agent-contracts.yml` — CHG-011, selector registration only.

Conditional scope, separately approved:
- S4-A (recommended) or S4-B: no extra paths; selector/test changes stay above.
- S4-C only: production modify `.agents/scripts/validate_runtime_state.py`; tester modify `.agents/tests/test_runtime_state_schema.py`. Pure relation extraction and unchanged validator semantics only; no new module.
- S5-B (recommended) only: production modify `.agents/orchestration/contracts/RUNTIME_CONTRACT.md` for phase wording; tester extends the already-listed `.agents/tests/test_contract_validators.py`. S5-A adds no path.
- S6-A (recommended): production modify `.agents/orchestration/contracts/RUNTIME_CONTRACT.md` for single-string transport decoding; tester extends already-listed `.agents/tests/test_contract_validators.py` with procedure assertions/replay. No accept-helper flag or modification.
- S6-B only: production modify `.agents/agent_instructions/explorer.md` and `.agents/orchestration/contracts/RUNTIME_CONTRACT.md`; tester extends already-listed `.agents/tests/test_contract_validators.py` for file-bound intake replay. S6-C adds no production path, but requires explicit pilot limitation acceptance.

Thus under the recommendations, RUNTIME_CONTRACT is the only additional production path beyond the original P2 list; it requires S5/S6 approval. Existing accept helper and validator are reused read-only.

Orchestrator operational artifacts are **not** implementer/tester scope: final-report-phase2.md at TASK-016, and separately authorized concrete workflow intake files/state/log writes during procedure use. Planner may modify only these four planning files now. No edit to historical final-report.md.

### Current execution boundary / Not requested

Preserve the earlier forbidden-path list in full. No production/test mutation until TASK-015 approval and ordinary PRE gates. No Phase 3 work: REQ-023, REQ-024, REQ-025 remain open. No Git staging/commit by planner. No new contract, schema, helper module, runtime/provider hook, adapter, token plumbing or guard modification. Alternative choice changes are bounded by spec DEC-010/DEC-012 and must be reflected in the approved task/verification scope before dispatch.

## Revision 4 — WF-CTXHUB-003 (Phase 3, TASK-010)

Current scope after approval is TASK-010 together with the tasks below. For WF-CTXHUB-003 only, this supersedes the earlier "TASK-006–012 ... not executable here", "P3 later", "not requested in this instance" and "No Phase 3 work" statements. WF-CTXHUB-001 and WF-CTXHUB-002 history is unchanged. No P1 or P2 task is reopened. TASK-011 and TASK-012 stay excluded.

Literal requirement index: REQ-023, REQ-024, REQ-025. Completed requirements clarified without being reopened: REQ-017, REQ-018, REQ-019.
Literal task index: TASK-010, TASK-017, TASK-018, TASK-019, TASK-020, TASK-021, TASK-022. Excluded: TASK-011, TASK-012.
Literal change index: CHG-012, CHG-017, CHG-018, CHG-019, CHG-020. Excluded: CHG-013.
Literal case index: VP-010, VP-011, VP-012, VP-017, VP-018. Regression: VP-013, VP-014, VP-015, VP-016.
Literal PRE index: PRE-O-010, PRE-O-011, PRE-O-012, PRE-O-015, PRE-O-016.

| ID | Owner | Dependencies | Current outcome / changes | Requirements | Cases |
|---|---|---|---|---|---|
| TASK-017 | orchestrator + user | four Revision 4 artifacts | PLAN_REVIEW. Approve the scope (A1) and the choices A2, A3, A4, A5a, A5b, A5c and A6 of spec Revision 4. Record the production scope and the verification scope below. This approval does not inherit the WF-CTXHUB-001 or WF-CTXHUB-002 approvals. | REQ-023, REQ-024, REQ-025 | approval evidence |
| TASK-018 | tester | TASK-017 approved | PRE. CHG-019: relax the FR-001 pins. CHG-020, when A6 is approved as recommended: add the meaning-level clause assertions. Run both Hub contract test classes before and after the change. The contract text does not exist yet, so the new clause assertions are expected to fail by assertion. | REQ-023, REQ-024, REQ-025; finding FR-001 | VP-010, VP-011, VP-012, VP-017, VP-018 |
| TASK-010 | implementer | TASK-018 `baseline_ready` | CHG-012: insert the subsection `### Context Hub Lite pilot sampling and evaluation` into `DISPATCH_CONTRACT.md`. Return the changed path and validation evidence. This row replaces the dependencies of the original TASK-010 row: the later approval is TASK-017, and TASK-008 shipped in `0b0a29e`, so no sequencing with it remains. | REQ-023, REQ-024, REQ-025 | VP-010, VP-011, VP-012 |
| TASK-019 | implementer, same dispatch as TASK-010 | TASK-018 `baseline_ready`; A2 approved | CHG-017: the sample-note form and the attribution keys, inside the new subsection. Dropped when A2 is rejected. | REQ-023, REQ-025 | VP-010, VP-012 |
| TASK-020 | implementer, same dispatch as TASK-010 | TASK-018 `baseline_ready`; A3 approved | CHG-018: one new paragraph on paste position in the Phase 2 subsection. No existing sentence changes. Dropped when A3 is rejected. | REQ-017, REQ-019 | VP-018 |
| TASK-021 | tester, then separate code_reviewer | TASK-010, TASK-019 and TASK-020 accepted with validation evidence; review follows accepted final testing | TESTING: fresh run of the direct cases and the regression cases; clause checklist and replay evidence. CODE_REVIEW: the actual delta of the two files. Findings go back to the correct owner. | REQ-023, REQ-024, REQ-025 | VP-010, VP-011, VP-012, VP-017, VP-018, VP-013, VP-014, VP-015, VP-016 |
| TASK-022 | orchestrator | TASK-021 testing and review accepted | Create `.agents/plans/2026-11-16-context-hub-lite/final-report-phase3-procedure.md`. List REQ-023, REQ-024 and REQ-025 as `open` ("procedure documented; no cohort collected"). State the FR-001 outcome, the approved options, and the excluded follow-ups. Leave `final-report.md` and `final-report-phase2.md` unchanged. | REQ-023, REQ-024, REQ-025 | accepted evidence |

TASK-010, TASK-019 and TASK-020 edit one file and run as one implementer dispatch. No nested delegation is needed. No preparation task exists: `preparation_targets` is empty (implementation plan Revision 4).

### requested_scope — production (implementer)

Exact workspace-relative paths. This is a proposal, not write authorization.

- modify `.agents/orchestration/contracts/DISPATCH_CONTRACT.md` — CHG-012, CHG-017, CHG-018. Insert-only.

No other production path. `RUNTIME_CONTRACT.md` is read-only context.

### requested_verification_scope — test artifacts (tester)

- modify `.agents/tests/test_contract_validators.py` — CHG-019, and CHG-020 when A6 is approved as recommended. Class `ContextHubPhase2ContractTests` only.

No new test file, fixture file or CI change. `.github/workflows/agent-contracts.yml`, `DISPATCH_CONTRACT.md` and `RUNTIME_CONTRACT.md` are read as text and never edited by a test or by the tester. Tester reports and replay worksheets go to the workflow evidence directory `.agents/orchestration/runtime/WF-CTXHUB-003-evidence/` as ordinary evidence; they are not test source.

### Orchestrator-owned artifacts

- create `.agents/plans/2026-11-16-context-hub-lite/final-report-phase3-procedure.md` at TASK-022.

This is not implementer or tester scope. The planner modifies only the four planning files of this package.

### Not requested / execution boundary

The earlier forbidden-path list stays in full. In this instance there is no change to `RUNTIME_CONTRACT.md`, `ORCHESTRATOR.md`, `.github/workflows/agent-contracts.yml`, any script under `.agents/scripts/`, any schema or state model, any adapter, `.omp/config.yml` or `docs/`. No new contract file, test file, script, hook or fixture. No sample assignment, no `context-gaps.jsonl` write for a cohort, no pilot report, no smoke run. This workflow is not a Hub sample and carries no opt-in note. No production or test mutation before TASK-017 approval and PRE. No Git staging, commit or push by the planner.
