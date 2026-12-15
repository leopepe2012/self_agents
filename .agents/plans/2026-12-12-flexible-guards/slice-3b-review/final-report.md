# Slice 3b review — final report (CANCELLED)

Workflow `wf-review-flexguard-s3b-20261214` (`wf_code_review`, definition 6, not core-enrolled). It ended CANCELLED by user decision after the review cap was reached (`.agents/orchestration/runtime/wf-review-flexguard-s3b-20261214-evidence/023-user-decision-block-cancel.json`). The full uncommitted delta is kept; nothing was reverted or committed. `S_PROFILE_WRITER_ENABLED` is still False, `.omp/config.yml` was not touched, and nothing was released.

## Requirements

| Req | Finding | Status | Evidence |
|---|---|---|---|
| REQ-001 | CR-001 historical correction replay | completed | `022-re-review-3-report.md`; VP-002 groups (with and without Git) in `test-report.json` |
| REQ-002 | CR-002 S-only debt guard | completed | re-review 3 table; VP-001 |
| REQ-003 | CR-003 post-writer debt assessment | **open** | Registry, rollback, pending and authority separation are done. Remaining: an invalid UTF-8 live target doc (`check_knowledge_targets.py:2351`, `UnicodeDecodeError`) and a raw `OSError` bypass the assessment. `RUNTIME_CONTRACT.md:760` and `core-admission.md:46` overstate the behavior. The fix needs `check_knowledge_targets.py`, which was not approved. |
| REQ-004 | CR-004 `unit_before` pin | completed | re-review 3; VP-004/005 |
| REQ-005 | CR-005 fresh evidence | **not completed (CI)** | Local: 14/14 scoped groups, 60/60 methods, cycle 3. VP-009: no CI run on the same revision (`environment_or_tooling`, non-blocking by user decision `006`). Release stays held. |
| REQ-006 | CR-006 detecting checks | completed | The cycle-3 expectations match all four plan artifacts (re-review 3 conformance table). |
| REQ-007 | CR-007 early byte check | completed | re-review 3; VP-004 |
| REQ-008 | CR-008 S label | completed | re-review 3 |
| REQ-009 | CR-009 shared carry opt-in | completed | re-review 3; VP-006 |
| REQ-010 | CR-010 repair attribution | completed | re-review 3; VP-006 |
| — | CR-011 recovery pending authority (new in re-review 1) | completed | re-review 2/3 |

## Verification
- Compile: `py_compile` and the `validate_runtime_state` import, exit 0 in each of remediation cycles 1–3.
- Final tests: cycle 3, token `s3brev-t3-a3c9d1ce9e288080`, 14 scoped groups / 60 methods passed, `audit_runtime_compatibility.py` exit 0. The orchestrator re-validated every group: `snapshot_match` true and no input drift.
- Not done: same-revision CI, mutation testing of the detecting checks, a run on Python 3.12 (3.14.7 was used), a debt fault after claim but before settlement, and the ownerless native-binding fallback.

## Process deviations (recorded, not cured)
- Remediation cycle 2: the implementer edited before reading `.claude/CLAUDE.md` and `SOURCE_TRUST.md`. It later supplied a supplemental receipt (`014`).
- Remediation cycle 3: the implementer edited before reading the approval, baseline and plans. It withdrew its handoff (`019`) and later rechecked read-only (`020`).
- The orchestrator moved REMEDIATION → TESTING before both gates were verified (history seq 10, 13).
- Testing cycle 3: the tester did not open spec/implementation-plan/tasks/approval. By user decision (`021`) the reviewer checked the expectations against the plan instead.
- The orchestrator wrote 4 provenance files empty, then repaired them with the old hashes retained.
- The review cap was extended 3 → 4 by user decision (`016`).
- `test-report.json` carries chronology wording from cycle 2 (re-review 3, non-blocking).

## Follow-ups
1. A new workflow for the rest of CR-003, with `check_knowledge_targets.py` in scope: classify live-observation errors at their origin (target-doc decode, raw `OSError`), add a real target-doc detecting test, and align `RUNTIME_CONTRACT.md:760`, `core-admission.md:46` and the stale comment `knowledge_core.py:506-510`.
2. Replace the `current_registry.__code__` traceback match with classification at the origin.
3. VP-009: run CI on the same revision once the tree is committed.
