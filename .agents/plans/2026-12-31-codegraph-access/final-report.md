# Final report: CodeGraph access for declared OMP writers

External `planner`, `implementer` and `worker` agents with a `TARGETS:` line can query CodeGraph again, directly or with one literal `bash` command. These three and `tester` can also send a plain message to `agent://Main`. No agent gained file-write authority. Workflow `wf_bug_resolving-bfff0ae0ba0ba6f422790adbfca12302`, approval `user-approval:codegraph-access-2026-12-31`.

| Requirement | Status | Evidence |
|---|---|---|
| REQ-001 one literal bash query | completed | VP-001, VP-002, VP-007 passed |
| REQ-002 direct query | completed | VP-003, VP-007 passed |
| REQ-003 query stays in the checkout | completed | VP-004 passed; the server default is assumed, not enforced |
| REQ-004 all other authority unchanged | completed | VP-005, VP-008 passed |
| REQ-005 plain message to main | completed | VP-006, VP-007 passed |
| REQ-006 refusals name the tool and a next step | completed | VP-002 to VP-007 passed |
| REQ-007 contract, instruction and domain doc | completed | VP-006, VP-008 passed; CR-009 is open |

The last cycle ran nine commands: 278 tests, 275 passed, none failed, 3 skipped for missing symlink privileges. The full harness suite was not run. The third review accepted the change.

## Review findings

- **CR-001 (High), fixed:** with case-sensitive directories on Windows, the guard checked `repo` but let CodeGraph open a different directory `REPO`. The defect was reproduced, and its test fails on the earlier guard.
- **CR-006 (Medium), fixed:** the guard looked up a directory behind an outside junction before it refused the path. It now stops at the junction.
- **CR-002 to CR-005, CR-007, CR-008 (Low), fixed:** refusal advice, test precision and contract wording.

## Decisions

- **User:** withdrew the implementation result twice, after the first and second review, and returned to IMPLEMENTATION. The approved plan declared no REMEDIATION task, so review fixes had no other owner. Main missed this gap before approval.
- **Orchestrator:** repeated PRE once, because five checks accepted any refusal as proof. Two repairs were bound to the open integration receipts of the earlier implementation deliveries.
- The test report of the second cycle omits one extra focused run, 30 of 30; its tests are also in the full runs.

## Open, not blocking

- **CR-009 (Low):** the general sentence in `RUNTIME_CONTRACT.md:414` says every edit or write rechecks the inventory. A message to main does not. It should say "every filesystem edit or write".
- No restarted OMP session was tested. A running OMP keeps the old guard until restart.
- A file symlink as index, POSIX, UNC and mounted volumes were not tested.
- Existing direct CodeGraph access under `write_intent: none` stays, as approved.
