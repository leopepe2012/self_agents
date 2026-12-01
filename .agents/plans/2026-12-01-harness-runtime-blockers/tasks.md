# Harness runtime blockers — proposed tasks (revision 2)

All tasks are pending and need user approval. Owners follow their canonical roles. CHG and DEC entries are in [implementation-plan.md](implementation-plan.md); VP cases are in [verification-plan.md](verification-plan.md).

Prerequisites before any task can start:
- an approved plan check with exact planned paths;
- a parent-owned staging schedule covering the PRE dispatches;
- an aggregate baseline captured after planning;
- OMP sessions started from the worktree root.

- [ ] **TASK-001 — Withdrawn (F7).** No preparation stage. `preparation_targets: []` routes approval directly to PRE.
- [ ] **TASK-002 — PRE baseline** (tester). Owns every PRE-O obligation in one tester run, with no partition. Builds tests on existing public seams, in reuse → extend → create order. Generates the sanitized fixture under TASK-018 as part of this PRE work. Expected red is allowed only as a behavioral assertion against current outputs; a scaffold runtime error is never expected red. Depends on approval.
- [ ] **TASK-003 — Profile identity, capabilities and drain matrix** (implementer). REQ-011. Covers CHG-001, CHG-002 (`pinnedPolicy`), CHG-004 (raw replay), CHG-009 and CHG-013 (`b_family_profile` sites). Verified by VP-024 and VP-040. Depends on TASK-002.
- [ ] **TASK-004 — Linked-worktree identity, occupancy, crash protocol and release** (implementer). REQ-004. Covers CHG-003, CHG-004, CHG-010 and CHG-011 (bind, recover-occupant). Verified by VP-010, VP-013 and VP-038. Depends on TASK-003.
- [ ] **TASK-005 — Core admission, POST retry and settlement** (implementer). REQ-001, REQ-002, REQ-004. Covers CHG-005, CHG-006 (historical validator) and CHG-011 (`plan_check`). Verified by VP-001, VP-002, VP-003, VP-007, VP-011, VP-029 and VP-039. Depends on TASK-004.
- [ ] **TASK-006 — Observation-bound admission refusal and blocker preflight** (implementer). REQ-002. Covers CHG-006 (`admission_refusal`), CHG-007, CHG-008 and CHG-009. Verified by VP-004, VP-005, VP-006 and VP-020. Depends on TASK-005.
- [ ] **TASK-007 — Native guard admission, replay and isolation** (implementer). REQ-003, REQ-004, REQ-009, REQ-010. Covers CHG-002. Verified by VP-008, VP-009, VP-012, VP-022, VP-023 and VP-030. Depends on TASK-004.
- [ ] **TASK-008 — Report and path diagnostics** (implementer). REQ-005, REQ-006. Covers CHG-013 and CHG-014. Verified by VP-014, VP-015, VP-016 and VP-017. Depends on TASK-002.
- [ ] **TASK-009 — Receipt validator** (implementer). REQ-007. Covers CHG-015 and CHG-005 (`dispatch_identity` policy enforcement plus resolve acceptance). Verified by VP-018 and VP-019. Depends on TASK-015.
- [ ] **TASK-010 — Registry pin diagnostics** (implementer). REQ-008. Covers CHG-012. Verified by VP-021. Depends on TASK-002.
- [ ] **TASK-011 — Contracts, knowledge and CI** (implementer). Covers REQ-001 through REQ-012 via CHG-016, CHG-017 and CHG-018. The CI change is the documented capture procedure plus the focused invocations. Uses the seven-section docs, with change-history links to this folder. Depends on TASK-003 through TASK-010, TASK-014 and TASK-015.
- [ ] **TASK-012 — Final TESTING and review** (tester, then code_reviewer). Runs every `always` VP fresh. The orchestrator selects VP-026 and triggers VP-027. Depends on TASK-011.
- [ ] **TASK-013 — Release gate** (separately authorized; not part of this approval). REQ-011. Covers VP-028: installed acceptance, release approval for the single enrollment switch, a restart and a drain/rollback rehearsal. Depends on TASK-012 passing and a new user authorization.
- [ ] **TASK-014 — Bounded same-instance correction** (implementer). REQ-012. Covers CHG-019, CHG-021, CHG-002 (correction marker and claim), CHG-005, CHG-007, CHG-008 and CHG-011. Verified by VP-031 through VP-035. Depends on TASK-006 and TASK-015.
- [ ] **TASK-015 — Context-observation producer** (implementer). REQ-007. Covers CHG-020. Verified by VP-036 and VP-037. Depends on TASK-003 and TASK-002, which supplies the fixture.
- [x] **TASK-016 — Transcript format confirmation** (planning-only; completed by the parent's read-only inspection). Evidence: `native-context-schema-2d0154176472.json` (sha256 `2d015417…627a02`). This is supporting planner-session metadata. It is not a core lifecycle record or installed attestation. It writes no code, test or fixture.
- [ ] **TASK-018 — Sanitized acceptance fixture** (tester, after approval, within TASK-002). REQ-007. Writes the metadata-only `.agents/tests/fixtures/context_observation/fallback-gate-session.jsonl` from the source session path recorded in the TASK-016 evidence. Keeps only envelope, role, provider/model, toolCall id/name/path, toolResult id/isError, and model_change fields. Bodies are omitted. The original is never modified.

B8 has no production task. VP-023 in TASK-002/TASK-007 verifies the existing behavior; a failure reopens planning with the new evidence.

- [ ] **TASK-017 — Default fresh-workflow activation** (separately authorized release step; implementer for the one-line `HARNESS_ENROLLMENT_ENABLED = True` change, followed by restart of every OMP session). REQ-013, REQ-011. Makes B3, B5, strict REQ-007 and REQ-012 effective for new default workflows. Historical and live unprofiled instances stay excluded. Depends on TASK-013 PASS and a new explicit user approval. Until it is done, those requirements are reported as staged/open and never as completed.
