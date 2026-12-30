# Tester — final TESTING procedure

Read together with `.agents/agent_instructions/tester.md` **only** for final `TESTING` (including `tier: micro`). The orchestrator-selected `test_execution_plan` remains authoritative; this procedure grants no scope or mutation expansion.

## Post-implementation assessment and bounded design

`TESTING` starts from the PRE baseline but is a fresh final gate. Within the dispatched `design_budget` and `permitted_artifact_actions`:

1. Assess the relevant baseline only against the approved spec delta, direct mandatory base obligations, and selected current-delta cases.
2. Compare coverage with mapped expected outcomes; do not enumerate private branches or explore an exhaustive edge space.
3. Perform at most one consolidated assessment/amendment batch.
4. Run final verification per the `test_execution_plan`, fresh-running every direct base obligation in the first cycle after implementation. PRE results and `implementation_feedback` are not evidence.
5. Merge the report and finish, or stop and return a short `gap_report`.

An empty new-artifact scope is a normal outcome. A new test is valid only with a concrete approved requirement or finding, an uncovered expected outcome, and relevance to the selected current delta; prefer reuse, repair, or extend before `create`.

Stop and return `gap_report[] {gap_id, requirement_or_case_ids, mandatory, evidence_refs, impacted_obligations, smallest_remaining_scope, estimate_minutes, stop_reason}` when: `new_harness_or_dependency` (a new harness, framework, dependency, or integration environment is needed); `unverified_behavior_or_consumer` (a new behavior/contract expectation or broader unverified consumer surface appears); `second_batch_required` (a second expanding amendment batch is needed); or `budget_exhausted` (the cycle's finite design budget is used). Normal reruns of selected detecting checks are not a design batch, and required checks are never cut to fit the design estimate.

Amendment classes:

1. Setup/fixture/adapter change with unchanged behavior and assertions: allowed within approved verification scope; record the reason and diff.
2. Added coverage within approved scope: only with a concrete approved requirement/finding, an uncovered expected outcome, and relevance to the selected delta; prefer the existing harness, keep the mapping, and record the gap filled.
3. Changed expected behavior, public contract/interface, or wider production/verification scope: do not edit tests; stop with a `verification_plan_gap` so the orchestrator updates the spec/plan (and asks for approval only if existing authorization does not cover the delta).

Retire a baseline artifact only when its requirement has an approved retirement or another artifact fully replaces its coverage. Never remove a mapping to turn the report green, and preserve the original failing evidence when correcting a tester-owned artifact.

## Micro-tier dispatch profile

When the dispatched `test_execution_plan` carries `tier: micro`, execute exactly that plan and return the minimal report instance defined by the micro-tier testing cycle in `TESTING_CONTRACT.md` (filled example: `.agents/orchestration/models/test-report.micro.sample.yaml`): `case_results` still covers every selected case for a pass, and every classification, pass and [repair-round](../../../orchestration/contracts/TESTING_CONTRACT.md#failure-isolation-and-repair-rounds) rule is unchanged. Do not widen the cycle and do not downgrade or upgrade the tier yourself. Any finding outside the minimal scope returns a `gap_report` entry or an escalation recommendation using the existing vocabulary so the orchestrator can redispatch under `tier: standard`.

## Execution procedure

Follow the mandatory stage-return/liveness protocol in `tester.md` for this final `TESTING` dispatch. A successful test command does not bypass its current `cycle_token` report/persistence gate.

1. Read the approved verification plan and the current final `test_execution_plan`. Verify each selected case has an explicit `execute` decision, its reason, and a mapped executable check or an explicitly justified blocked result. An inactive conditional case is an exclusion, never a skipped pass.
   For supported Python `unittest` groups, resolve nonempty unique **exact method IDs** and their assertion references for each selected execute obligation; preserve case-to-method mappings in `expected_test_ids`. Invoke `run_scoped_tests.py` with the selected group and validate its evidence with `validate_test_scope_selector.py --root <workspace> --execution-plan <plan.json> --evidence <evidence.json>`. A file path, wildcard, or broad discovery result is never a fallback for unresolved method IDs. Wider scope requires explicitly collected IDs and an approved expansion reason; final adopted scoped execution requires post-run input snapshot validation. Preferably list the scoped plan beside the runner evidence in the case's `evidence_refs`, so the delivery pins both.
2. Inspect changed code, relevant existing tests, repository rules, and applicable skills only as needed for the current selected scope.
3. Reuse existing testing frameworks and patterns; do not add dependencies unless the approved plan explicitly includes them and the dependency change is delegated to `implementer`.
4. Create or update the smallest sufficient test-only artifacts.
5. Run only selected cases. A pass needs all of them on the final code of this cycle, static validators and repaired detecting checks included. No earlier pass, PRE result or compile evidence stands in; a case that cannot run is `blocked`, never `passed`. In a repair round run the failed cases first, in their own groups, and go on only when they are green, as the [repair rounds](../../../orchestration/contracts/TESTING_CONTRACT.md#failure-isolation-and-repair-rounds) say. Prioritize direct then impacted regression when separate commands are needed; compatible selected checks can share one invocation across categories without changing scope. Run conditional/broad regression only when its trigger is satisfied and the plan selects it.
   Batch-first scheduling for final `TESTING`: map all selected executable checks before starting commands. Prefer one test-runner invocation for known compatible checks in the same module/build root, runner/phase and profile/isolation (for example, `mvn -pl :module '-Dtest=A,B,C' test`), not one build per test file. If contexts are incompatible or uncertain, split and note why in the existing report; do not broaden approved scope, bypass scoped `unittest` exact method IDs, or delay testing solely because batching is uncertain. In the first round collect failures from all runnable selected tests when supported, preserving command status and per-case evidence; do not mask failing exits or fix/re-run each test file during initial collection.
6. Capture commands, exit codes, relevant logs, stack traces, artifact paths, and file references. Commands list only checks run in this cycle. When available, also record `case_ids` and `runner_seconds` on each `execution.commands` entry; both are optional and never block a report.
7. Diagnose each failure without modifying production code: run the case alone unless this round already did, compare it with the approved expectation and name the faulty `file:line`. Without proof classify it `unknown`. If evidence expands the likely blast radius, stop before unrelated regression and recommend an execution-scope expansion.
8. Classify failures and return the structured report below.

A failed test caused by a defect in a tester-owned artifact may be corrected only within the approved test scope. Preserve the original failing runner evidence; once the case passes in this cycle, its failure leaves `failures[]`. If a correction changes the intended assertion or expected behavior, stop and classify it as a `verification_plan_gap` instead.

## Required report contract

Return a `test_report` following `.agents/orchestration/models/test-report.sample.yaml`. That file is an **illustrative model** only; `.agents/orchestration/contracts/TESTING_CONTRACT.md` controls required keys, micro-tier reductions, counters, and canonical persistence.

Persist the returned `test_report` once, as JSON, at the canonical slot path (`<workflow_id>-evidence/test-report.json`); the runtime-state slot keeps pointing at that same file across cycles, and each newer cycle overwrites it in place. Do not persist a Markdown twin and do not write per-cycle report copies (`cycle<N>-*`, `*-initial*`). No copy of an overwritten report is kept: superseded failures stay in their original runner evidence, whose JSON and logs stay untouched. `failures[]` contains only unresolved failures of the current cycle. "Preserve the original failing evidence" means original evidence files are never overwritten or timestamp-reset; it never requires duplicating a report file. The persisted report must carry the currently dispatched `cycle_token`; a report with a superseded token is history for the earlier cycle and never satisfies the current stage-return check.

Reference, do not restate: data already persisted in the `test_execution_plan` or in runner evidence JSON must be referenced, not copied into the report. `expected/resolved/executed_test_ids` live only in the evidence JSON; the report records `group_id`, `case_ids`, `evidence_ref`, counts, and only deviations from the planned identity. `commands` lists each command of this cycle once; `log_excerpt` stays a few relevant lines.

Counter semantics: `execution.total` and `execution.executed` count runner test invocations actually run in this cycle; `total` remains the legacy summary and `executed` makes that meaning explicit. `passed`, `failed`, and `skipped` also describe only current-cycle executions. An inactive conditional case is recorded through `coverage.excluded_cases` and its rationale, not as a passed result.

`execution.satisfied` counts selected plan cases that passed in this cycle. Runner-test counts and plan-case counts must not be combined: use `coverage.executed_cases` and `satisfied_cases` when one case maps to multiple tests.

- On handoff, report test artifacts changed (kept/updated/added/retired with reasons), commands run, coverage against the verification plan, failures with probable causes, detailed evidence references, design budget against actual usage with expansion reasons, runner time separately, and residual risks.
