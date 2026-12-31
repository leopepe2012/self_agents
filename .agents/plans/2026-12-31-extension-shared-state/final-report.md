# Final report: shared guard state in OMP

OMP gives every extension entry its own copy of the shared guard modules. Pins and reservations made in one entry were therefore invisible to the others, which refused approved work. `advisor-reconciliation-gate.mjs` now composes the core, boundary and nested policies in one module graph; the other two entries abstain only when that gate is installed in the same session. Workflow `wf_bug_resolving-9b44b2f3818669ef4f9a689c08659706`, approval `user-approval:extension-shared-state-2026-12-31`.

**Installed acceptance passed for the external worker.** The other evidence comes from Node tests that mirror the OMP 19.9.1 loader. The nested production worker has not run in a live OMP session.

| Requirement | Status | Evidence |
|---|---|---|
| REQ-001 external worker may query CodeGraph through bash | completed | VP-001, VP-006 passed |
| REQ-002 scoped admission contract unchanged | completed | VP-002, VP-008, VP-009 passed; the re-review found no newly granted route |
| REQ-003 both original failures reproduced on `7f50cfa` | completed | Rerun by `tester` after the workflow closed, see below |
| REQ-004 nested production worker completes its approved work | completed | VP-003, VP-005, VP-006 passed, including the native event order |
| REQ-005 workspace and path limits hold in both checks | completed | VP-004 passed |
| REQ-006 authority follows the live attachment and exact identity | completed | VP-002, VP-004, VP-005, VP-006 passed; CR-001 and CR-002 resolved |
| REQ-007 the host request function stays private | completed | VP-007, VP-009 passed; re-review |
| REQ-008 read-only nesting unchanged | completed | VP-008, VP-009 passed; 38 nested tests passed, 3 skipped |
| REQ-009 `.omp/config.yml` and access rules untouched | completed | VP-009 passed |
| REQ-010 repair owner and live acceptance | completed | The repair owner was used; live probe below |

The final run passed 182 of 182 core guard tests; every other selected command exited 0. The full harness suite and POSIX were not run.

## Live acceptance

After an OMP restart main started one real `worker` with a `TARGETS:` line, outside any workflow. Its transcript shows:

- **Allowed:** `mcp__codegraph_explore --help` and two literal queries, the second after all refusals.
- **Refused in bash:** a pipe, a compound command, `--json`, a `projectPath` outside the checkout, another MCP command, `node -e` and `git status --short`. External writers get no other shell command, so the last refusal is correct too.
- **Refused in write:** a file outside the declared target. It was not created.

## REQ-003 baseline rerun

Final testing had not rerun the two original failures. After completion `tester` ran both final tests against the `7f50cfa` files in a disposable copy. Both failed there, and both passed on the final files. The copy and its logs are deleted.

- **VP-001:** the core gate allowed the CodeGraph query, then `enforce-agent-boundaries` refused it: `worker bash restricted to inspection or narrow compile/static commands`.
- **VP-003:** `nested-delegation-guard` refused the spawn: `core delegated writer: hosts.get(...) is not a function`. Its own copy of the core module had no host.

The runs partly overlapped, in separate roots, although the plan asks for real hosts to run one at a time.

## Orchestrator decisions

- Final testing ran three times. The first run failed on `p1-v007`: a new guard member reused the retired name `bind`. It was renamed. The third run followed the review repair.
- The first review found two production defects, both fixed. A mismatched terminal could free a live production worker's quota slot (CR-001), and a child whose attachment had ended could use or revoke a replacement's pin (CR-002). Their tests fail on the files before the repair.
- CR-003 made the test harness follow OMP's per-session buses and event order.

## Open, not blocking

- **CR-004:** a terminal with the right child ID and parent call but a wrong agent, index or session still frees the slot of an explorer or read-only worker, so a third child could be admitted. This predates the change, and normal OMP 19.9.1 events do not cause it.
- **CR-005:** `core-admission.md:83` says an unsettled nested launch keeps its quota slot. That holds only after the child started; a refusal or conclusive failure before the start frees the slot.
- No test replaces the main attachment between a child's `started` event and its `session_start`.
