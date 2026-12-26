# Delivery checklist

```json
{"planning_trace_version":1,"tasks":[
{"id":"TASK-001","state":"PRE_IMPLEMENT_TESTING","role":"tester","dependencies":[],"requirement_refs":["REQ-001","REQ-002","REQ-003","REQ-004","REQ-005","REQ-006","REQ-007","REQ-008","REQ-009","REQ-010","REQ-011"],"paths":[".agents/tests/test_test_scope_shadow.py"],"change_refs":[],"verification_refs":[],"pre_obligation_refs":["PRE-O-001","PRE-O-002","PRE-O-003"]},
{"id":"TASK-002","state":"IMPLEMENTATION","role":"implementer","dependencies":["TASK-001"],"requirement_refs":["REQ-001","REQ-002","REQ-003","REQ-004","REQ-005","REQ-006","REQ-007","REQ-008","REQ-009"],"paths":[".agents/scripts/test_scope_shadow.py"],"change_refs":["CHG-001"],"verification_refs":[],"pre_obligation_refs":[]},
{"id":"TASK-003","state":"IMPLEMENTATION","role":"implementer","dependencies":["TASK-002"],"requirement_refs":["REQ-011"],"paths":[".agents/domain/harness/test-scope-shadow.md"],"change_refs":["CHG-002"],"verification_refs":[],"pre_obligation_refs":[]},
{"id":"TASK-004","state":"TESTING","role":"tester","dependencies":["TASK-003"],"requirement_refs":["REQ-001","REQ-002","REQ-003","REQ-004","REQ-005","REQ-006","REQ-007","REQ-008","REQ-009","REQ-010","REQ-011"],"paths":[".agents/tests/test_test_scope_shadow.py"],"change_refs":[],"verification_refs":["VP-001","VP-002","VP-003","VP-004"],"pre_obligation_refs":[]},
{"id":"TASK-005","state":"REMEDIATION","role":"implementer","dependencies":["TASK-004"],"requirement_refs":["REQ-001","REQ-002","REQ-003","REQ-004","REQ-005","REQ-006","REQ-007","REQ-008","REQ-009","REQ-011"],"paths":[".agents/scripts/test_scope_shadow.py",".agents/domain/harness/test-scope-shadow.md"],"change_refs":["CHG-003"],"verification_refs":[],"pre_obligation_refs":[]}
]}
```

- [ ] After checked approval and binding, TASK-001 extends the baseline in one default PRE unit.
- [ ] TASK-002 repairs predictions and scoring. TASK-003 updates knowledge. Require passed compile evidence per unit and debt-free exit.
- [ ] TASK-004 verifies fresh before independent review. Actual TESTING production failure from implementation permits same-intent debt-free POST repair; replace failed proof and redeliver or explicitly revalidate unchanged dependent writer against new receipts. No renewed deferral.
- [ ] Only accepted, contained production/mixed review findings with approved detecting coverage activate TASK-005 (default remediation, no unit ID). Reservation alone authorizes nothing. Compile, reconcile, repeat TASK-004 and review. Test-only fixes stay with tester.
