# Final report: nested slot identity

An explorer or read-only worker now keeps its quota slot when a lifecycle event contradicts its role, index or session. The admission document states correctly when a production worker's slot, child ID and reservation are freed. Workflow `wf_bug_resolving-65fa784706e5e2a0b91d1609e40548a2`, approval `user-approval:nested-slot-identity-2026-12-31`.

**The CR-004 fix is proven by tests only.** No OMP session has loaded it yet; it takes effect after a restart.

| Requirement | Status | Evidence |
|---|---|---|
| REQ-001 contradictory events change nothing | completed | VP-001 passed; 111 rows failed on the code before the fix |
| REQ-002 the true terminal frees one slot once | completed | VP-001 passed |
| REQ-003 absent optional fields are no contradiction | completed | VP-002 passed |
| REQ-004 a terminal before start still frees the slot | completed | VP-002 passed |
| REQ-005 synchronous failure handling unchanged | completed | VP-003, VP-006 passed; existing tests unmodified |
| REQ-006 production settlement unchanged | completed | VP-003, VP-006 passed |
| REQ-007 `core-admission.md` corrected (CR-005) | completed | VP-004 passed; review |
| REQ-008 item 3 of the nested contract clarified | completed | VP-004, VP-006 passed |
| REQ-009 real nested production worker | completed | VP-005 passed; live record below |

Final testing ran ten commands: 450 tests passed, 3 symlink tests were skipped for lack of privileges. The full harness suite and POSIX were not run. The review accepted the change with one low finding.

## Live nested worker

During IMPLEMENTATION the managed implementer `SiImpl` started one real `worker`, `SiImpl.admission-text-01`. Main checked its transcript and the harness receipt:

- It worked in its own root, separate from the implementer's and from the checkout.
- `git status` there was allowed.
- A write outside its approved path was refused by the core guard, and the file does not exist.
- Its edit of `core-admission.md` arrived byte for byte as approved, with handback `integrated`.

This closes the gap that the [previous report](../2026-12-31-extension-shared-state/final-report.md) left open. The run used the guards of `a2285d7`. The nested guard's own path check was not reached, because the core guard refuses first.

## Incident

A failed `cd` made `req_analyzer` download four OMP source files into the repository root. It moved them to the system temp directory; the checkout was clean afterwards.

## After completion

- **CR-006, fixed in a separate text-only edit:** item 3 of `NESTED_DELEGATION_CONTRACT.md` said that a matching terminal frees the slot, without the exception for production workers. It now says that the host must settle the terminal first.

## Open, not blocking

- A production worker that fails before its start in background mode keeps its slot. This is documented, not changed.
