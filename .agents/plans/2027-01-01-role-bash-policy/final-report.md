# Final report: OMP bash rights by role

`.omp/bash-policy.json` now sets the bash level of five OMP roles. An edit takes effect after an OMP restart, without a code change. With the shipped file no command that ran before is refused in any check. Workflow `wf_feature_development-16403c27f45d0e90d04cde9fd54e204b`, approval `user-approval:role-bash-policy-revised-2027-01-01`, final code `d98a9ef`, then squashed into one commit together with this report.

| Requirement | Status | Evidence |
|---|---|---|
| REQ-001 one file, snapshot per process, whole-file fallback with a warning | completed | VP-001 passed on Node and Bun |
| REQ-002 levels `codegraph`, `inspect`, `full` for external writers | completed | VP-002, VP-005 passed |
| REQ-003 `code_reviewer` keeps its old commands and gains views and CodeGraph | completed | VP-003, VP-005 passed; live run below |
| REQ-004 refusals name role, level and file | completed | VP-004 passed; live run below |

Shipped levels: `planner`, `worker` and `code_reviewer` `inspect`; `implementer` and `tester` `full`. [How to use the file](../../../.omp/README.md#bash-rights-by-role).

## Verification

Final testing (cycle 3, attempt `rb-test-5`) on the final tree: 497 tests passed, 3 symlink tests were skipped for lack of privileges. This includes the full core guard suite, 208 of 208. All six validator commands passed.

Old guard (`e29a0f1`) against new guard, on distinct real subagent bash calls. Only counts were kept.

| Role | Calls compared | Allowed before | Allowed now | Lost |
|---|---|---|---|---|
| planner | 1526 | 42 | 95 | 0 |
| worker | 188 | 5 | 75 | 0 |
| implementer | 5393 | 8 | 4829 | 0 |
| code_reviewer | 1642 | 1276 | 1290 | 0 |
| tester | 3000, random sample | 2389 | 2389 | 0 |

**Live run.** OMP was restarted before the third review, so later subagents ran under the new guard:

- The managed reviewer: `cat README.md` and `git status --short` were allowed; `ls && pwd` was refused with role, level and file in the message.
- An external `worker`, after completion: `git status --short`, `cat README.md`, `ls -la`, `git diff -U0` and the CodeGraph help were allowed. `ls && pwd` and `git grep -e x --textconv` were refused with the same kind of message.

A live `planner`, `implementer` and `tester` with a `TARGETS:` line were not tried.

## Review

Three rounds. None found a Critical or High defect or a lost command. The third accepted the change.

| Findings | Level | Result |
|---|---|---|
| CR-001 `cwd` could reach a sibling directory that differs only in case | Medium | fixed |
| CR-002, CR-005 Git options that start helper programs passed `inspect` | Medium | fixed |
| CR-006 a search pattern after `-e` was treated as an option | Medium | fixed |
| CR-003, CR-007 `--` was not recognized after some attached values | Low | fixed |
| CR-004 two reviewer cases had no test | Low | fixed |
| CR-008 `git diff -S'<U+2028>' -- *.js` is refused | Low | open; quoting the glob works |

## Known limits

- **`full` confines no files.** Such a role can write outside its `TARGETS`, run `git push`, or change the policy file for the next start.
- **Older reviewer gap, unchanged on request:** `git diff --output=x`, `git grep -O<command>` and the other helper options still pass for `code_reviewer`.
- `inspect` refuses options from a list. A future Git or `rg` option that starts a program is not covered until it is added.
- `inspect` refuses composition (`&&`, `|`), so most past `planner` and `worker` calls stay refused. Set the role to `full` if that is too strict.
- Not run: POSIX shells and file symlinks.

## Process deviations

- **Plan approved twice.** Main first dispatched PRE without the declared unit `PRE-001` and put the unquoted `*` rule into the task text instead of the plan. That attempt was stopped before any edit.
- **Two accepted implementation deliveries were withdrawn** with the user's consent (`rb-impl-1`, `rb-impl-2`), because the approved plan had no REMEDIATION task. Their code was kept and corrected.
- Main decided the repair scope of both withdrawn deliveries itself: all 14 approved paths, as the plan trace requires.
- Five attempts were replaced: one prepared but never started, one with runtime files in `changed_paths`, two reports with a format error, one killed by an OMP restart.
- In cycle 1 the full core suite ran once, in attempt `rb-test-1`, and was not repeated by its replacement. Cycles 2 and 3 each ran it again with the user's approval.

`.omp/config.yml` is the user's own change and is not part of this work.

## Follow-up 2027-01-02: full reaches runtime state

At the user's order, a pinned external writer at `full` under a valid policy may now read, change and delete `.agents/orchestration/runtime/**` through `bash`. This replaces the earlier refusal in this plan folder. Under fallback `tester` keeps the refusal. The host bridge and opaque MCP shell wrappers stay refused at every level. The change ran in `DIRECT` mode, without a workflow.

Verification: 84 related guard tests passed on the final code. After a stricter assertion the `role-bash:` group passed again, 26 of 26. The full core suite was not repeated. One independent review found one High and one Medium defect, both fixed; the fixes were not reviewed again.
