# Retire the pinned-v5 CI fixture and rebalance default-activation shards — tasks

All tasks pending user approval. Route outside the knowledge-core harness (no workflow bind, no runtime state). CHG/DEC: [implementation-plan.md](implementation-plan.md). VP: [verification-plan.md](verification-plan.md). REQ: [spec.md](spec.md).

- [ ] **TASK-001 — Approval** (user). Approve the plan; answer Q1 (default as planned), Q2 (wall target, PR run owner), Q3 (9 concurrent jobs).
- [ ] **TASK-002 — v6-tree test modernization** (tester, PRE). REQ-003, REQ-004, REQ-005. CHG-001..CHG-005 per §Disposition, DEC-001..DEC-003, in this order: DEC-002 helper (unblocks P rewrites in four files) → contract_validators / schema / accept / select / delivery → candidate integration → knowledge_runtime + bootstrap → tester_stage DEC-003 fixture and rewrites. Done when VP-002..VP-008 pass on the **unmodified** workflow tree (v5 lane still present, untouched). Depends on TASK-001.
- [ ] **TASK-003 — CI cutover and WEIGHTS** (implementer). REQ-001, REQ-002, REQ-005..REQ-009. CHG-006 (DEC-004 layout), CHG-007 (delete fixture script), CHG-008 (DEC-005 WEIGHTS). Verified by VP-001, VP-009, VP-010, VP-011, VP-012. CHG-008 may start after TASK-001; CHG-006/007 depend on TASK-002.
- [ ] **TASK-004 — Final TESTING** (tester). All `always` VPs fresh; VP-012 inventory and scope diff; VP-014 on trigger. Depends on TASK-002, TASK-003.
- [ ] **TASK-005 — Code review** (code_reviewer). Focus: no weakened assertions in REWRITE rows, REQ-004 tests byte-unchanged, DEC-004 inventory. Depends on TASK-004.
- [ ] **TASK-006 — PR CI run evidence** (needs user authorization to push/open a PR; spec Q2). REQ-008. VP-013. Depends on TASK-005.
