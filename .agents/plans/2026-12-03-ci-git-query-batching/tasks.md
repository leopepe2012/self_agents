# CI git-query batching and default-activation sharding — tasks

All tasks are pending user approval. CHG/DEC entries: [implementation-plan.md](implementation-plan.md). VP cases: [verification-plan.md](verification-plan.md). REQ IDs: [spec.md](spec.md).

- [ ] **TASK-001 — Codebase preparation** (implementer). Creates the two `preparation_targets` scaffolds: a behavior-neutral no-op `evidence_membership_pass()` in `check_knowledge_targets.py` and `unittest_shard.py` with `WEIGHTS`, `partition` and the CLI argument shape, raising `NotImplementedError`. No caller wiring, no CI change. Enables VP-003..VP-007. Depends on approval.
- [ ] **TASK-002 — PRE baseline** (tester). Builds PRE-O-001..PRE-O-008 in reuse → extend → create order: extend `.agents/tests/test_knowledge_scope.py` (VP-001..VP-005), create `.agents/tests/test_unittest_shard.py` (VP-006, VP-007), extend `.agents/tests/test_contract_validators.py` (VP-008). Expected red: VP-005 (subprocess bound), VP-006/VP-007 (scaffold raises), VP-008 (no shard job yet). VP-001..VP-004 must be green against current code (behavior-preservation baseline). Depends on TASK-001.
- [ ] **TASK-003 — Bounded membership pass and batched priming** (implementer). REQ-001..REQ-004. CHG-001, CHG-002, CHG-003 per DEC-001..DEC-003. Verified by VP-001..VP-005, VP-011, VP-013. Depends on TASK-002.
- [ ] **TASK-004 — Shard runner and CI restructure** (implementer). REQ-005..REQ-009. CHG-004, CHG-005 per DEC-004/DEC-005. Verified by VP-006..VP-010. Depends on TASK-002. Independent of TASK-003.
- [ ] **TASK-005 — Core-admission knowledge update** (implementer). REQ-002, REQ-003. CHG-006, knowledge target in the implementation plan. Depends on TASK-003.
- [ ] **TASK-006 — Final TESTING** (tester). Runs every `always` VP fresh; VP-011 by impact; VP-012 on trigger; records VP-013 profile evidence and VP-010 inventory diff. Depends on TASK-003, TASK-004, TASK-005.
- [ ] **TASK-007 — PR CI run evidence** (requires user authorization to push/open a PR; spec Q2). REQ-009. VP-014. Depends on TASK-006.
