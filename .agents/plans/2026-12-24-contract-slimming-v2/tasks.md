# Contract slimming v2 — delivery checklist

[Spec](spec.md) · [Change map and unit order](implementation-plan.md) · [Verification](verification-plan.md). Dependencies order work, not permission. Exact paths bound edits, not read-only inputs or retained evidence.

```json
{"planning_trace_version":1,"tasks":[
{"id":"TASK-001","state":"PRE_IMPLEMENT_TESTING","role":"tester","dependencies":[],
"requirement_refs":["REQ-001","REQ-002","REQ-003","REQ-004","REQ-005","REQ-006","REQ-007","REQ-008","REQ-009","REQ-010","REQ-011","REQ-012","REQ-013"],
"change_refs":[],"verification_refs":[],"pre_obligation_refs":["PRE-O-001","PRE-O-002","PRE-O-003","PRE-O-004","PRE-O-005","PRE-O-006"],
"paths":[".agents/tests/test_contract_validators.py",".agents/tests/test_test_scope_selector_contract.py"],
"outcome":"Seven-command baseline, model and source evidence, scoped test edits and explained reds."},
{"id":"TASK-002","state":"IMPLEMENTATION","role":"implementer","dependencies":["TASK-001"],
"requirement_refs":["REQ-001","REQ-005","REQ-006","REQ-008","REQ-009","REQ-013"],
"change_refs":["CHG-002","CHG-004","CHG-007","CHG-009"],"verification_refs":[],"pre_obligation_refs":[],
"paths":[".agents/orchestration/contracts/PLANNING_CONTRACT.md",".agents/orchestration/contracts/TESTING_CONTRACT.md",".agents/orchestration/contracts/TESTING_APPENDIX_PRE.md",".agents/orchestration/contracts/RESULT_CONTRACT.md",".agents/orchestration/contracts/TEST_SCOPE_SELECTOR.md",".agents/orchestration/contracts/ADVISOR_RECONCILIATION.md",
".agents/orchestration/wf_feature_development/WORKFLOW.md",".agents/orchestration/wf_bug_resolving/WORKFLOW.md",".agents/orchestration/wf_quick_update/WORKFLOW.md",".agents/orchestration/wf_code_review/WORKFLOW.md",
".agents/orchestration/wf_feature_development/state-model.yaml.bak",".agents/orchestration/wf_bug_resolving/state-model.yaml.bak",".agents/orchestration/wf_code_review/state-model.yaml.bak",".agents/scripts/validate_test_scope_selector.py"],
"outcome":"U1 shared owners and workflows ready, selector pins reconciled, backups removed; four validators pass."},
{"id":"TASK-005","state":"IMPLEMENTATION","role":"implementer","dependencies":["TASK-002"],
"requirement_refs":["REQ-001","REQ-002","REQ-005","REQ-006","REQ-008","REQ-012"],
"change_refs":["CHG-010"],"verification_refs":[],"pre_obligation_refs":[],
"paths":[".agents/orchestration/contracts/RUNTIME_CONTRACT.md",".agents/orchestration/contracts/RUNTIME_RECOVERY_CORRECTION.md"],
"outcome":"U2 runtime and recovery ready with guide destinations, maintenance policy, retained literals and dispatch fragment; four validators pass."},
{"id":"TASK-004","state":"IMPLEMENTATION","role":"implementer","dependencies":["TASK-002","TASK-005"],
"requirement_refs":["REQ-001","REQ-002","REQ-003","REQ-004","REQ-005","REQ-006","REQ-008","REQ-009","REQ-012"],
"change_refs":["CHG-001","CHG-003","CHG-005","CHG-006","CHG-008"],"verification_refs":[],"pre_obligation_refs":[],
"paths":[".agents/orchestration/ORCHESTRATOR.md",".agents/orchestration/contracts/DISPATCH_CONTRACT.md",".agents/orchestration/contracts/DISPATCH_APPENDIX_CONTEXT_HUB.md",".agents/scripts/validate_workflow_contracts.py",".agents/scripts/validate_agent_contracts.py",".agents/domain/harness/contract-loading.md"],
"outcome":"U3 integrated guide, dispatch, Hub, fixed caps and fulfilled knowledge; four validators pass."},
{"id":"TASK-003","state":"TESTING","role":"tester","dependencies":["TASK-002","TASK-005","TASK-004"],
"requirement_refs":["REQ-001","REQ-002","REQ-003","REQ-004","REQ-005","REQ-006","REQ-007","REQ-008","REQ-009","REQ-010","REQ-011","REQ-012","REQ-013"],
"change_refs":[],"verification_refs":["VP-001","VP-002","VP-003","VP-004","VP-005","VP-006","VP-007","VP-008"],"pre_obligation_refs":[],
"paths":[".agents/tests/test_contract_validators.py",".agents/tests/test_test_scope_selector_contract.py"],
"outcome":"Fresh final measurements, complete ledger and pin reconciliation, link and parity evidence, single wide matrix."}
]}
```

- [ ] Main retains original baseline, checked projection and logical schedule. Bind exact approved artifacts and scopes after consent. No preparation or partition. At tester-stage open use only mutating CHG requirement IDs, not REQ-007/010/011; keep all coverage above.
- [ ] TASK-001: capture untouched narrow baseline and resolve PRE-O-001–006. Return manifest, pin changes and explain old-behavior reds. No implementation before `baseline_ready`.
- [ ] TASK-002: establish destinations and preserve pending literals, links and paired loads. Return U1 ledger and compile evidence.
- [ ] TASK-005: after U1 acceptance, consolidate R/C, preserve pending pins and establish guide destinations. Return U2 ledger and compile evidence.
- [ ] TASK-004: after U1 and U2 acceptance, integrate Hub, guide and dispatch, then freeze caps and settle knowledge (completes REQ-012). Return U3 ledger and compile evidence.
- [ ] Main after **each** unit: reconcile armed delta, executed compilation and four validator passes, documentation/comment coverage and evidence; reload per implementation plan before proceeding. Require full closure and no debt before deriving final scope from actual impact.
- [ ] TASK-003: run VP-001–008 on integrated delivery. Return ratios, exceptions, ledger coverage and command evidence. Only demonstrated test defects permit in-scope test corrections; refresh affected evidence.
- [ ] **Completion requires independent `code_reviewer` acceptance after TESTING.** Compare original and delivered text for every ledger section and every SO occurrence. Record section verdicts and one verdict per SO-01–22 with evidence for polarity, exceptions, timing and role access. Main retains verdicts; route findings through guarded repair, retest and re-review. No closure with missing verdicts, mismatches, coverage gaps, missed caps or unresolved debt.
