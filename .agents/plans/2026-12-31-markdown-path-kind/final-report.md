# Final report: path kind of `test_*.md`

A Markdown file is no longer a test for external `TARGETS:` merely because its name starts with `test_`, in any case. `implementer` and `worker` can now declare `TEST_SCOPE_SELECTOR.md`; `tester` cannot. Workflow `wf_bug_resolving-868039aab5cb7772545945c42c0d442a`, approval `user-approval:markdown-path-kind-2026-12-31`.

| Requirement | Status | Evidence |
|---|---|---|
| REQ-001 prefix-only Markdown is production | completed | VP-001, VP-004 passed |
| REQ-002 every other test and plan rule is unchanged | completed | VP-002, VP-004 passed; the review found no other path that changes role |
| REQ-003 the rule applies to each glob match, and writes stay pinned | completed | VP-003, VP-004 passed |

The final run passed 133 guard tests, 12 extension tests, 61 dispatch and return tests and the four contract validators. The full harness suite was not run. The review accepted the change with one low finding.

## Orchestrator decisions

- PRE ran twice. The first baseline tried refused paths with `write` only; the plan also requires `edit`.
- Final testing ran twice. OMP restarted during the first attempt, so its end was not recorded, and its return did not match the result schema. Nothing from it counts.

## Open, not blocking

- **CR-001:** a file named exactly `test_` is production in the guard, but the bullet in `RUNTIME_CONTRACT.md:409` reads as if it were a test.
