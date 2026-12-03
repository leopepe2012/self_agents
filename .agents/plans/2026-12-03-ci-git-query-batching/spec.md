# CI git-query batching and default-activation sharding — spec

Status: proposal pending user approval (workflow `WF-CI-OPTIMIZE-20261203-F`, `wf_feature_development`, definition 6). Plan: [implementation-plan.md](implementation-plan.md). Tasks: [tasks.md](tasks.md). Verification: [verification-plan.md](verification-plan.md).

Sources: requirement brief `.agents/orchestration/runtime/WF-CI-OPTIMIZE-20261203-F-evidence/handoffs/requirement-analysis-req_analyzer.jsonl` (EB-1..EB-4, AC-1..AC-6), exploration report `…/handoffs/exploration-report-explorer.md`, CI timing/profile `.agents/orchestration/runtime/WF-CI-OPTIMIZE-20261203-evidence/ci-timing-and-profile.md`.

## Goal

Bring PR wall time of `.github/workflows/agent-contracts.yml` (42 min evidence run; `validate` job dominated by the 2468 s `test_knowledge_default_activation.py` step) materially down, in one workflow, by:

- **P1** — removing repeated per-ref `git ls-files` / `git check-ignore` subprocesses in runtime-evidence admission (`ignored_runtime_ref`) without changing any admission decision;
- **P2** — sharding `test_knowledge_default_activation.py` across a parallel matrix and removing the two true duplicate CI invocations.

## Requirements

| ID | Requirement | Source |
|---|---|---|
| REQ-001 | `ignored_runtime_ref` returns/raises exactly as today for every input: tracked or not-ignored runtime refs raise `CheckError` code `scope_evidence_invalid`, message `Runtime evidence must be ignored and untracked`, `path` = the ref; tracked membership still independently rejects tracked refs. | EB-2, AC-4 |
| REQ-002 | Check order in `ignored_runtime_ref` is unchanged (workflow ID → canonical ref → workflow ownership → live `optional_regular_path` → Git membership). The filesystem check is never cached. Integrity/content verification in `knowledge_core.closed()` is never cached. | EB-3 |
| REQ-003 | Git membership answers are reused only inside an explicit, bounded pass keyed by root identity and workflow; no process-global cache. A Git index or ignore-rule change made between two independent passes is observed by the later pass. Outside any pass, behavior is today's live per-call query. | EB-4, AC-4 |
| REQ-004 | Within one pass, membership checks for refs that already exist cost a constant number of Git subprocesses, not two per call; re-profiling `test_active_bug` shows far fewer `check_knowledge_targets.git` calls than the 7208 / 143 s baseline. | AC-6 |
| REQ-005 | Every test that runs in PR CI today still runs on every `pull_request` (and `push` to `main`), including both `test_b3_*` and all three `test_b4_*` tests; no test becomes nightly or path-gated beyond the existing workflow-level `paths` filter. | EB-1, AC-3 |
| REQ-006 | The default-activation shards together run exactly the test IDs that `unittest` discovers in `test_knowledge_default_activation.py` — none missing, none twice; a newly added test is assigned automatically and never silently skipped. Stdlib only. | AC-2 |
| REQ-007 | `test_contract_validators.py` VP-014/VP-017 tests keep passing unchanged (exactly one per-file `unittest discover -p "<name>"` step for the four enrolled suites); moved steps keep their `if: ${{ !cancelled() }}` failure visibility. | AC-5 |
| REQ-008 | Only the two true duplicates are removed: harness `test_knowledge_bootstrap.py -k vp` (full file already runs in `validate`) and `test_knowledge_core_task_guard.mjs` from the harness `^VP-` node invocation (full file already runs in `validate`; `test_advisor_reconciliation_stage3.mjs` stays). v5-fixture, Windows and candidate-integration repeats stay. | Exploration §4 |
| REQ-009 | PR wall time (slowest job of one PR run) is materially below 42 min; proposed target ≤ 15 min **[derived — needs user confirmation at PLAN_REVIEW]**. Supporting: slowest shard < 820 s; per-test durations reported in the shard logs. | AC-1 |

## Settled decisions (binding user decisions)

- One workflow for P1 and P2. Staged B3/B4 tests stay on every PR via sharding. The `validate` job is not a required status check and may be renamed or split. No test leaves PR CI. No new dependency. CI stays on Python 3.12.

## Constraints

- Admission keeps refusing anything it cannot prove; error codes/messages unchanged.
- Inline membership checks in `knowledge_lifecycle.current_binding` and `knowledge_recovery_control.control_ref` stay live (see DEC-003).
- Tests mutate Git index/ignore state between in-process passes (`test_knowledge_scope.py:104-111`), so cache lifetime must be a bounded pass.
- The publication lock does not exclude external writers; the plan claims no stronger in-pass consistency than "membership as observed at the pass's first query" (DEC-001).

## Acceptance conditions

REQ-001..REQ-008 are verified by the `always` cases in the verification plan. REQ-009 requires one real PR CI run on GitHub after push, which is outside local TESTING (see open question Q2).

## Out of scope

Removing tests from PR CI; nightly/path-gated runs; changing what admission decides; caching `git()` generically, `tracked_index_entry`, `tracked_delta`, or `closed()` integrity checks; the v5-fixture and Windows jobs' intentional repeats; runner concurrency/billing configuration.

## Open questions (non-blocking for approval of P1/P2 design)

- **Q1 (REQ-009):** confirm the ≤ 15 min PR wall-time target and the AC-6 measured threshold (≤ 2,500 `git()` calls for `test_active_bug`, both derived). Changes only the pass/fail line of VP-013/VP-014, not the design.
- **Q2 (REQ-009):** AC-1 can only be measured from a GitHub PR run. Who pushes the branch / opens the PR, and is that run part of this workflow's TESTING evidence or a post-completion check? Without it, REQ-009 can be reported only as `partial` with local proxies.
- **Q3:** shard count is 4 (DEC-004). Confirm the repository's Actions concurrency allows 4 extra Ubuntu jobs per PR (total 8 concurrent jobs); a lower limit raises wall time.
