# Tasks: local operator cooperative owner recovery and remaining blockers

Spec: [spec.md](./spec.md) · Plan: [implementation-plan.md](./implementation-plan.md) · Verification: [verification-plan.md](./verification-plan.md).
Coordination fields (status, evidence, blockers) are orchestrator-owned. Checkboxes are progress only and are never verification evidence.

| ID | Owner | Task | CHG | REQ | Depends on | VP |
|---|---|---|---|---|---|---|
| TASK-001 | tester (`RecoveryPre`) | Build the spec-first PRE baseline from `verification_mapping`, with one design batch inside the verification-plan budget. Extract the original pre-n4 report bytes from archive A into the fixture path and verify SHA-256 `3b31…29cd6` (line-ending equivalence only). Do not run other archive analysis. Keep new test modules collection-safe: resolve the operator module lazily inside each test, never with a module-level import. Record each obligation with the readiness the verification plan pins for it. Create or extend only the test artifacts listed under PRE. | — | REQ-002, REQ-003, REQ-004, REQ-005, REQ-006, REQ-007, REQ-008, REQ-009, REQ-010, REQ-012 | Plan approval, bind, arm | VP-001, VP-002, VP-003, VP-004, VP-005, VP-006, VP-007, VP-008, VP-009, VP-010, VP-011, VP-012, VP-013, VP-016 |
| TASK-002 | implementer (`RecoveryImplement`) | Mode-aware lineage, enrollment and publish in owner recovery. `authority()` stays signed-only. | CHG-001 | REQ-004, REQ-006, REQ-007, REQ-008 | TASK-001 accepted | VP-003, VP-005, VP-006, VP-007, VP-008, VP-009, VP-010 |
| TASK-003 | implementer | Guard: mode dispatch in `binding()`, digest in the bind refusal, operator-prefix protection, cooperative refusal of the operator command, and a signed-contract requirement for key-pinned bindings. | CHG-003 | REQ-002, REQ-003, REQ-005, REQ-006, REQ-007 | TASK-002 contracts fixed | VP-001, VP-002, VP-004, VP-005, VP-008, VP-009 |
| TASK-004 | implementer | Historical `operator_cessation` branch, and mode-neutral provenance and terminal audit. | CHG-004, CHG-005 | REQ-006, REQ-008 | TASK-002 | VP-006, VP-010 |
| TASK-005 | implementer | Enrollment request shape. B3 refuses `operator_cessation`. | CHG-006, CHG-007 | REQ-004, REQ-005, REQ-007 | TASK-002 | VP-003, VP-004, VP-008 |
| TASK-006 | implementer | Operator CLI: status, recover and commit, console confirmations, the two records, and CAS commit. | CHG-002 | REQ-003, REQ-005, REQ-006 | TASK-002, TASK-003, TASK-004, TASK-005 | VP-002, VP-004, VP-005, VP-006, VP-007 |
| TASK-007 | implementer | Offset-aware fence iteration, and PRE field/line diagnostics. | CHG-008, CHG-009 | REQ-009, REQ-010 | TASK-001 accepted | VP-011, VP-012 |
| TASK-008 | implementer | Runtime contract amendments: F03 rewritten in place, legacy disposition, staging/retry guidance and rollout. | CHG-010 | REQ-002, REQ-003, REQ-006, REQ-007, REQ-011, REQ-012, REQ-013 | TASK-002, TASK-003, TASK-004, TASK-005, TASK-006, TASK-007 | VP-013 (behavior); static checks S-03, S-04 |
| TASK-009 | implementer | PRE grammar contract and sample alignment. | CHG-011 | REQ-009 | TASK-007 | VP-011 |
| TASK-010 | implementer | Orchestrator keyless default and optional local enrollment step. | CHG-012 | REQ-002, REQ-004, REQ-013 | TASK-002 | static check S-03 |
| TASK-011 | implementer | Separate-scope row in the release ledger. Flags are not touched. | CHG-013 | REQ-013 | — | VP-014 (S-02) |
| TASK-012 | implementer (designated index writer) | Knowledge bootstrap: index plus the two capability docs, per the declaration. | CHG-014 | REQ-014 | TASK-002, TASK-003, TASK-004, TASK-005, TASK-006, TASK-007, TASK-008, TASK-009, TASK-010, TASK-011 | static check S-05 |
| TASK-013 | implementer | Diff self-review. Run S-01 (compile plus the read-only r3 state check) and S-06 (the canonical-contract validators required by ORCHESTRATOR §Validation), then return compile and validation evidence. Confirm `.omp/config.yml` and `.omp/extensions/jev/yarn.lock` are untouched. | — | REQ-001, REQ-002, REQ-003, REQ-004, REQ-005, REQ-006, REQ-007, REQ-008, REQ-009, REQ-010, REQ-011, REQ-012, REQ-013, REQ-014 | TASK-002, TASK-003, TASK-004, TASK-005, TASK-006, TASK-007, TASK-008, TASK-009, TASK-010, TASK-011, TASK-012 | S-01, S-06 |
| TASK-014 | tester (final TESTING) | Run the `always` cases (including VP-016, which shares the single close method with VP-012), the POST cases the orchestrator selects from the actual delta, and S-07: the focused unittest files `test_validate_subagent_dispatch.py`, `test_check_dispatch_return.py` and `test_workflow_lifecycle_smoke.py`. | — | REQ-001, REQ-002, REQ-003, REQ-004, REQ-005, REQ-006, REQ-007, REQ-008, REQ-009, REQ-010, REQ-011, REQ-012, REQ-013, REQ-014 | TASK-013 | VP-001, VP-002, VP-003, VP-004, VP-005, VP-006, VP-007, VP-008, VP-009, VP-010, VP-011, VP-012, VP-013, VP-014, VP-015, VP-016, S-07 |
| TASK-015 | code_reviewer | Review against DEC-001, DEC-002, DEC-003, DEC-004, DEC-005, DEC-006, DEC-007 and the invariants. Check that no doc or output claims attestation or sandboxing, and that every amended F03 statement is consistent. | — | REQ-001, REQ-002, REQ-003, REQ-004, REQ-005, REQ-006, REQ-007, REQ-008, REQ-009, REQ-010, REQ-011, REQ-012, REQ-013, REQ-014 | TASK-014 | S-03, S-04 |

## Exact planned paths (for scope-plan `--planned-path`)

**Production / docs / knowledge (implementer)**
- `.agents/scripts/knowledge_owner_recovery.py`
- `.agents/scripts/knowledge_operator_recovery.py` (new)
- `.agents/scripts/knowledge-core-task-guard.mjs`
- `.agents/scripts/knowledge_core.py`
- `.agents/scripts/knowledge_provenance.py`
- `.agents/scripts/knowledge_recovery.py`
- `.agents/scripts/knowledge_request_validation.py`
- `.agents/scripts/knowledge_infrastructure_evidence.py`
- `.agents/scripts/check_knowledge_targets.py`
- `.agents/scripts/knowledge_stage_evidence.py`
- `.agents/orchestration/contracts/RUNTIME_CONTRACT.md`
- `.agents/orchestration/contracts/TESTING_CONTRACT.md`
- `.agents/orchestration/models/pre-test-report.sample.yaml`
- `.agents/orchestration/ORCHESTRATOR.md`
- `.agents/orchestration/KNOWLEDGE_V2_RELEASE.md`
- `docs/domain/index.md` (new)
- `docs/domain/harness/core-owner-recovery.md` (new)
- `docs/domain/harness/tester-report-validation.md` (new)

**Verification (tester)**
- `.agents/tests/test_knowledge_core_task_guard.mjs` (extend)
- `.agents/tests/test_knowledge_candidate_integration.py` (extend)
- `.agents/tests/test_knowledge_operator_recovery.py` (new)
- `.agents/tests/test_pre_report_diagnostics.py` (new)
- `.agents/tests/fixtures/pre_incident_n4/pre-test-report.md` (new; original bytes)

No other paths. Runtime state, bindings, leases, original archives and other projects are out of scope.

## Proposed logical dispatch IDs

The parent finalizes these. See the implementation plan's §Proposed staging schedule.
- `RecoveryPre`, then `RecoveryPreRetry`. The retry is reserved and used only after an unsuccessful `RecoveryPre`.
- `RecoveryImplement` is the writer and the index writer.
- Any other retry needs reapproval.
