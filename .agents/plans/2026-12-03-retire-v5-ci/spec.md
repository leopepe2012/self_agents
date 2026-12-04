# Retire the pinned-v5 CI fixture and rebalance default-activation shards — spec

Status: proposal pending user approval. Route (user decision 2026-12-03): outside the v6 knowledge-core harness — planner → user approval → tester PRE → implementer → tester final → code_reviewer; no workflow bind, no runtime state. Plan: [implementation-plan.md](implementation-plan.md). Tasks: [tasks.md](tasks.md). Verification: [verification-plan.md](verification-plan.md).

Sources: user decisions 2026-12-03 (main-agent brief); CI run #96 on `0bceda5` (`gh run view 47038890728 -R chiendao1808-dev/self_agents --log` / `--json jobs`); local planning runs on `0bceda5` (Windows, Python 3.14): every v5-only suite on the v6 tree, and the failing ones again on a local pinned-v5 clone (`prepare_v5_compatibility_fixture.py`); explorer classifications (cited as "Expl-A" candidate/runtime/delivery, "Expl-B" contracts/schema/accept/select, "Expl-C" tester_stage).

## Goal

`.github/workflows/agent-contracts.yml` validates only the active v6 tree. The `v5-compatibility-fixtures` job (critical path, 283 s of steps; wall 4m47s) and its fixture script go away; every test that ran only there runs on the v6 tree; `test_knowledge_default_activation.py` shards are rebalanced from current timings.

## Settled decisions (binding)

- v5 workflows are obsolete and no longer a concern. Rollback via a previously pinned harness does not depend on current code running against v5 contracts.
- Scope = CI + tests only. Production scripts keep their historical-v5 state readers; contract/role wording stays unchanged.
- Include the `WEIGHTS` rebalance.

## Requirements

| ID | Requirement |
|---|---|
| REQ-001 | The `v5-compatibility-fixtures` job and `.agents/tests/prepare_v5_compatibility_fixture.py` are removed. No CI step swaps contract bytes or runs with `CURRENT_DEFINITION_VERSION` ≠ 6. |
| REQ-002 | Every suite that ran **only** in the v5 job (implementation-plan §Inventory, rows marked *move*) runs on every `pull_request`/`push` to `main` on the v6 tree, as a whole-file invocation, exactly once in the workflow. Steps that duplicated `validate` (validators, candidate routing, documentation, bootstrap, scope, plan controls, core, native enrollment, recovery, publication, task/native guard node suites) are dropped, not moved. |
| REQ-003 | Each test that fails or never runs on the v6 tree gets the disposition in implementation-plan §Disposition: **DELETE** (proves a path reachable only under definition 5, or duplicates a CI-run v6 test), **REWRITE** (shared behavior, v5-shaped fixture/expectation; the rewritten test asserts the same behavior against the v6 tree), or **ENV** (Windows-only environment failure; passes on Linux; unchanged). After the change every moved file passes on Linux/Python 3.12 with no skip other than those listed in VP-004. |
| REQ-004 | Historical-v5 reader coverage stays and keeps passing unchanged: tests that build a v5 (or `None`) record and assert v6 refusal/readability, or patch the definition constant to prove the switch (e.g. `test_knowledge_default_activation.py` `test_v5_pilot_and_native_terminal_shape_without_git`, `test_legacy_active_blocked_terminal_readable_and_code_review_excluded`, `test_active_legacy_tester_refuses_before_writing_evidence`; `test_knowledge_candidate_routing.py`, `test_knowledge_activation.py`, `test_knowledge_plan_controls.py` patch-based cases). |
| REQ-005 | `test_knowledge_candidate_integration.py` runs as one whole file exactly once; the method-list steps in `validate` and `harness-profile-validation` are removed so no method runs twice and a new method is never silently unrun. |
| REQ-006 | `unittest_shard.WEIGHTS` holds the run-#96 per-test seconds (rounded) for all 31 discovered methods; with those weights the four LPT shards each sum to ≤ 125 s of run-#96 time. Partition semantics, shard count (4), CLI and the shard-matrix job are unchanged. |
| REQ-007 | The existing CI-shape contract tests pass unchanged: `test_vp014_ci_*`, `test_vp017_ci_*` (each of the four `CI_ENROLLED` suites in exactly one per-file discover step) and `test_vp008_ci_runs_default_activation_as_a_fail_fast_false_shard_matrix`. |
| REQ-008 | PR wall time (first job start → last job end) drops below run #96's 4m47s; target ≤ 3m30s **[derived — confirm, Q2]**. |
| REQ-009 | Changed paths are limited to `.github/workflows/agent-contracts.yml`, `.agents/scripts/unittest_shard.py` (only `WEIGHTS` and its comment), and `.agents/tests/**`. |

## Constraints

- No production-behavior change; no new dependency; Python 3.12 on CI.
- Rewrites never weaken an assertion to make it pass: a rewritten negative case must still reach its intended diagnostic, not an unrelated stale-version/policy error (Expl-B "Unknowns").
- Do not "migrate" a v5 record by relabeling it 6 in a test; the active contract forbids that (`TESTING_CONTRACT.md:280-287`, Expl-B group V).
- Windows remains covered only by the unchanged `windows-knowledge-publication` job.

## Acceptance conditions

REQ-001..REQ-007 and REQ-009 by the `always` cases in the verification plan; REQ-008 by a GitHub PR run (VP-013).

## Out of scope

Production code (including now-unreachable legacy/pilot writer paths in `tester_stage.py`, `knowledge_runtime.py`), contract/role wording, `windows-knowledge-publication`, removing now-tautological `skipUnless(default_live_enabled())` decorators in files not otherwise edited, new coverage for v6 behaviors beyond what a REWRITE row states, runner concurrency/billing.

## Open questions

- **Q1 (non-blocking; default as planned):** (a) 10 `test_knowledge_runtime.py` methods are DELETE because they prove the v2-pilot adapter, which v6 core never calls (Expl-C, `knowledge_runtime.py:98-110,476-487`); their v6 analogues live in core tests. (b) 21 of the 23 legacy `test_tester_stage.py` methods are REWRITE (≈ 16 on a real v6 core fixture per DEC-003, the rest as direct function calls) because v6 core reaches the same open/close/telemetry code and no CI-run v6 test asserts it — the largest single test task. Confirm, or choose DELETE for the fixture-based ones in (b) to cut effort at the cost of that coverage.
- **Q2 (REQ-008):** confirm the ≤ 3m30s target and who pushes the branch / opens the PR for VP-013. Without a PR run, REQ-008 is reported `partial`.
- **Q3:** jobs per PR go from 8 to 9 (`v5-compatibility-fixtures` out; `unit` and `candidate-integration` in). Confirm Actions concurrency allows 9 concurrent jobs; otherwise merge `candidate-integration` into `unit` (wall ≈ +2 min).
