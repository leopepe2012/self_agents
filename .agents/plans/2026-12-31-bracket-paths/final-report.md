# Final report: literal brackets in delivery paths

`[` and `]` are ordinary characters in harness paths. `*` and `?` keep their meaning at each surface. Workflow `wf_bug_resolving-0f27d1dc7806032fefaec098f06db3c7`, approval `user-approval:bracket-paths-2026-12-31`.

| Requirement | Status | Evidence |
|---|---|---|
| REQ-001 exact scope, impact, trace and unit paths accept bracket names | completed | VP-001, VP-004 passed |
| REQ-002 exact `TARGETS` entries bind only the named file | completed | VP-002, VP-003 passed |
| REQ-003 one `*` works beside literal brackets | completed | VP-002 passed |
| REQ-004 `impact_paths` and `test_globs` match literally | completed | VP-004 passed |
| REQ-005 PRE fingerprints follow the bracket file | completed | VP-005 passed |
| REQ-006 every other refusal is unchanged | completed | negative cases in VP-001 to VP-006 passed; review found no wider write access |
| REQ-007 a bracket file counts as a file in the micro tier | completed | VP-006 passed |

VP-007 (contract text and both contract validators) passed. The final run had 222 tests: 220 passed, 2 skipped because this Windows host cannot create file symlinks. The full harness suite was not run. The review accepted the change with two low findings.

## Orchestrator decisions

- PRE-001 ran twice. The first manifest listed only its own obligation, so it was refused; the replacement kept the integrated tests.
- The final test scope added whole test files, because the change touches write admission.

## Open, not blocking

- **CR-001:** `test_scope_shadow.py:598,605` still reads `[id]` as a character class. The advisory analyzer can report an unchanged pass for a changed bracket route. It selects no tests. The exploration note that a mismatch only adds doubt was wrong.
- **CR-002:** three refusal rows in `test_knowledge_core_task_guard.mjs:2941-2943` also accept the no-match message. They should require `unsupported glob pattern`.
- Restart OMP to load the changed guard. No live session has exercised it yet.
