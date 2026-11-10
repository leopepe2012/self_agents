# Verification plan — testing-phase efficiency

Requirements and frozen literals (MRK-01 to MRK-09) are in the [spec](spec.md). Interfaces, output keys, exit codes, and reason codes are in the [implementation plan](implementation-plan.md). Task order is in [tasks](tasks.md). The brief's IDs REQ-TE-001 to REQ-TE-010 map one-to-one to REQ-001 to REQ-010.

```yaml
verification_plan:
  objective: >
    Prove that the three new scripts, the contract split, the reload rule, the PRE micro tier and the
    feedback guidance behave as specified, and that no gate, pin, definition file or gated item changed.
  source_acceptance_criteria: [REQ-001, REQ-002, REQ-003, REQ-004, REQ-005, REQ-006, REQ-007, REQ-010]
  environment:
    prerequisites:
      - Python 3.12 standard library; Git, for the baseline comparison in VP-014 and VP-016
      - baseline commit 118a496b
    constraints:
      - no network, no provider call, no new dependency
      - script tests run against a tempfile workspace, never the live runtime directory
      - tester_stage.py open and close, and the two existing checkers compared in VP-004, are run with a fixed --now
      - summary, the builder and the fingerprint script take no clock input; repeated-output equality proves their clock independence
  zero_obligation_rationale: null
```

## Case metadata

- Every case is `mandatory: true`.
- VP-001 to VP-024: `selection_policy: always`.
- VP-025 and VP-026: `impact_based`. VP-027: `trigger_based`.
- `freshness_policy` is `fresh_required`, except VP-019 to VP-022, which are `reuse_if_valid` through `run_cached_check.py`.
- VP-001 to VP-013 are PRE core. VP-014 to VP-027 are POST-only.
- Evidence for every executed case: command, integer exit code, resolved test method IDs where a scoped group is used, input snapshot, and the observed result.

## Direct cases — scripts

| ID / level | Given → When → Then (deterministic expected result) | impact_targets / risk_tags |
|---|---|---|
| VP-001 / integration | Given a valid `TESTING` state with approval, four artifacts, an execution plan containing the case IDs, and a report. When `tester_stage.py open` runs with those case and requirement IDs. Then exit 0; output has `valid: true`, `dispatch_authorized: false`, a nonempty `cycle_token`; the state has `stage_clock {state, dispatched_at}` and `dispatch_return {cycle_token, handle: tracked_task, wait_started_at, status: waiting}` with the same token; `tester-dispatch-envelope.json` exists and passes the existing `validate()`; the state passes `validate_runtime_state.py --state`. A second `open` yields a different token. | tester stage open bookkeeping / global-runtime |
| VP-002 / integration | Given the same state with one fault at a time: approval not approved, a missing `spec` file, a case ID absent from the verification plan, `current_state: IMPLEMENTATION`. When `open` runs. Then exit 1 for the first three and exit 2 for the wrong state; `valid: false`; `dispatch_authorized: false`; the runtime-state file is byte-identical; no envelope file is written; no telemetry line is written. | fail-closed dispatch preflight / security-boundary |
| VP-003 / integration | Given an open stage with token `T`. When `close` runs and (a) no report exists, (b) the report carries a different token, (c) only the sidecar carries `T`. Then exit 3; `delivered: false`; `last_verdict` is `not_started`, `stale_leftover`, `in_progress` respectively; `returned_at` and `elapsed_minutes` stay unset; no telemetry line is appended. Given a PRE report whose fenced `pre_test_report:` block carries `T`, `close` exits 0 with `delivered: true`. | stage-return token fencing / global-runtime |
| VP-004 / contract | Given each fixture of VP-003 plus a delivered `test-report.json` and a stage past its SLO. When `close`, `check_dispatch_return.py --json`, and `check_stage_clock.py --json` run on the same files with the same `--now`. Then `close.stage_return.verdict` equals the first checker's `verdict` and `close.stage_clock.status` equals the second checker's `status`, for every fixture. Given a delivered report with `status: failed`, the `close` output contains no `passed`, `accepted`, or `tests_passed` key or value and the state's `current_state` and `history` are unchanged. | verdict equivalence with existing checkers / public-contract |
| VP-005 / integration | Given a delivered close with no `--usage-json`. Then `dispatch-metrics.jsonl` has exactly one line for the token, with matching `workflow_id`, `phase`, `cycle`, `attempt`; `dispatched_at`, `returned_at`, `elapsed_minutes` non-null; every `usage` field `null` except `source: unavailable`; `interruptions.reported: null`. Given `--usage-json` with only `input_tokens: 1200`, then `input_tokens` is 1200 and every other usage field is `null`, none is `0`. Given an unwritable metrics path, `close` still exits 0 with `delivered: true` and `telemetry.written: false`. | per-attempt telemetry record / data-integrity |
| VP-006 / integration | Given attempt 1 opened and never closed. When `open` runs again and attempt 2 is closed as delivered. Then the file has two lines: attempt 1 with `outcome: superseded_unclosed`, `returned_at: null`, `elapsed_minutes: null`; attempt 2 with `outcome: delivered`; the first line's bytes are unchanged after the second append. When `summary` runs on fixture S1, four records (one zero-obligation PRE, one retest, two with `null` usage). Then it reports 4 attempts, 1 zero-obligation PRE, 1 retest, usage known for 2 and unknown for 2, and token totals that sum only the known records; the full output equals the S1 expected object below. | redispatch history and checkpoint summary / data-integrity |
| VP-007 / contract | Given a `TESTING` state whose execution plan has `draft: true`, or has a nonempty `unresolved_cases`. When `open` runs. Then exit 1, an error naming the draft or the unresolved case IDs, and a byte-identical state. With `draft` absent and `unresolved_cases` empty or absent, `open` exits 0. | draft plan is not dispatchable / security-boundary |
| VP-008 / contract | Given PRE plans claiming `tier: micro` with `tier_rationale`, built from fixture M1 below. When `open` runs. Then: 4 obligations, all `reuse` or `extend`, 2 exact-file scope entries, no risk tag, no preparation → exit 0 and `pre_tier.eligible: true`. Each single violation → exit 1 with the matching reason: 5 obligations `obligation_count`; one `create` `artifact_action_create`; 3 scope entries `approved_scope_size`; a directory entry `approved_scope_not_file`; a referenced case with a risk tag `risk_tags_present`; a non-null preparation manifest slot `preparation_present`; no rationale `missing_tier_rationale`; zero obligations `zero_obligation`. A plan without `tier` opens normally and reports `pre_tier.tier: standard`. Added in revision 1: with the projection file absent, or its `source.sha256` stale, the micro claim exits 1 with `risk_tags_unverifiable`. | PRE micro eligibility from approved data only / public-contract |
| VP-009 / unit | Given the fixture projection F1 below, changed file `src/pay/callback.py`, a complete impact handoff, trigger evaluation `{"schema_changed": false}`, and profile file P1. When the builder runs twice. Then both outputs are byte-identical; `draft: true`; `selected_cases.direct` is `[FX-A1, FX-A2]`; `impacted_regression` is `[FX-I1]`; `excluded_cases` is FX-I2 and FX-T1 each with a nonempty reason; `unresolved_cases` is empty; every case ID appears exactly once across selected, excluded, and unresolved; FX-A1 has `mode: execute` and FX-A2 has `mode: null`; the output has no timestamp key. | deterministic selection draft / data-integrity |
| VP-010 / unit | Given F1. When the builder runs with (a) the impact handoff's `structural_completeness: partial`, (b) no trigger evaluation, (c) a projection where FX-I2 has no `impact_paths`. Then FX-I2 is in `unresolved_cases` with reason `structural_completeness_not_complete` for (a) and `impact_paths_missing` for (c); FX-T1 is in `unresolved_cases` with `trigger_not_evaluated` for (b); in each run the affected case is absent from `excluded_cases`; FX-A1 and FX-A2 stay selected; exit 0. | unresolved impact is never excluded / security-boundary |
| VP-011 / unit | Given F1. When the builder runs with profile file P1 and then P2. Then both exit 0 and the selected cases are identical; the P1 output carries `runner: unittest` and the P2 output `runner: maven-surefire` on the bound cases, each copied from the profile. With no profile file: `runner_profile_gaps` has one entry per selected case with `profiles_missing`, and no `runner`, `command`, or `scoped_execution` value appears. With P1 and a case whose check path matches no glob: reason `profile_unbound`. A search of the builder source for `unittest`, `maven`, `mvn`, `pytest`, `npm`, `gradle` finds nothing. | declared runner profile, no default runner / public-contract |
| VP-012 / unit | Given fixture C1 below: a temp tree with two contract files of known content. When `contract_fingerprints.py --root <tmp> --json` runs twice. Then both outputs are identical and list each path with the expected sha256, line count, and byte count. After one byte changes in one file, only that file's sha256 differs. A `--path` that names a nonexistent file exits 2. | contract unchanged check / data-integrity |

## Fixtures and expected outputs (revision 1)

Shapes, path rules, and exit-code classes are in the implementation plan under "Interfaces". The values below are the approved test inputs. Every fixture lives in a temp workspace `<tmp>` passed as `--root`.

### O1 — minimal valid `TESTING` open (VP-001 to VP-007)

- **State** `<tmp>/.agents/orchestration/runtime/wf-test.json`: the `wf_feature_development` runtime template with `workflow_id: wf-test`, `current_state: TESTING`, `previous_state: IMPLEMENTATION`, `active_agent: tester`, `status: running`, `approval.status: approved`, `approval.approved_scope: ["src/a.py"]`, and `metadata.updated_at` set.
- **Artifacts in state:** `spec`, `implementation_plan`, `tasks`, `verification_plan` → four files under `plan/`, each containing the text `REQ-001 VP-001 TASK-001`; `test_execution_plan: plan/execution.json`; `implementation_report: plan/report.md`.
- **Execution plan** `plan/execution.json`: any JSON object whose text contains `VP-001`, with no `draft` key and an empty or absent `unresolved_cases`.
- **Tree:** `<tmp>/.agents/orchestration/` holds a copy of `wf_feature_development/` and `runtime-state.common.schema.json`, so the runtime-state validator can run.
- **Command:** `tester_stage.py open --root <tmp> --workflow-id wf-test --case-id VP-001 --requirement-id REQ-001 --testing-source-state IMPLEMENTATION --report plan/report.md --now 2026-10-24T12:00:00+00:00`.
- **Resulting envelope:** `workflow_id: wf-test`, `workflow_name: wf_feature_development`, `current_state: TESTING`, `agent: tester`, `cycle_token` matching `^test-[0-9a-f]{32}$`, `handle: tracked_task`, `testing_source_state: IMPLEMENTATION`, `artifacts` with the four planning paths plus `test_execution_plan: plan/execution.json` and `implementation_or_remediation_report: plan/report.md`, `assignments: {requirement_ids: [REQ-001], case_ids: [VP-001]}`.
- **Equivalent:** omitting `--report` gives the same envelope, because the state's `implementation_report` is used. `--report /abs/report.md` or `--report ../report.md` exits 1 with the state unchanged.

### O2 — minimal valid PRE open (VP-003 PRE case, base of M1)

- **State:** as O1, with `current_state: PRE_IMPLEMENT_TESTING`, `previous_state: PLAN_REVIEW`, `testing.pre_implementation.source_state: implementation`, `artifacts.pre_test_execution_plan: plan/pre.json`, `artifacts.codebase_preparation_manifest: null`.
- **PRE plan** `plan/pre.json`: `{"obligations": [{"pre_obligation_id": "PRE-O-001", "requirement_or_case_ids": ["REQ-001", "VP-001"], "expected_result": "x", "existing_check": "tests/test_a.py::T.test_a", "artifact_action": "reuse"}], "zero_obligation_rationale": null}`.
- **Command:** `tester_stage.py open --root <tmp> --workflow-id wf-test --case-id VP-001 --requirement-id REQ-001 --now 2026-10-24T12:00:00+00:00`. No `--report`, no `--testing-source-state`.
- **Resulting envelope:** `current_state: PRE_IMPLEMENT_TESTING`, `cycle_token` matching `^pre-[0-9a-f]{32}$`, `artifacts` with the four planning paths plus `pre_test_execution_plan: plan/pre.json`, no `testing_source_state` key, no report key. Output `pre_tier` is `{tier: "standard", eligible: null, reasons: []}`.
- **Faults:** adding `--report plan/report.md` or `--testing-source-state IMPLEMENTATION` exits 1 with the state unchanged.

### M1 — minimal eligible PRE micro input (VP-008)

- **Start from O2**, then set `approval.approved_scope: ["src/a.py", "src/b.py"]` (neither needs to exist).
- **PRE plan:** add top-level `"tier": "micro"` and `"tier_rationale": "two files, one reused check"`.
- **Projection** `<tmp>/.agents/orchestration/runtime/wf-test-evidence/verification-plan.normalized.json`: `{"source": {"path": "plan/verification_plan.md", "sha256": "<sha256 of that file's bytes>"}, "verification_plan": {"cases": [{"id": "VP-001", "selection_policy": "always", "risk_tags": []}], "verification_mapping": [], "zero_obligation_rationale": null}}`. `source.path` equals the state's `artifacts.verification_plan`.
- **Expected:** exit 0; `pre_tier` is `{tier: "micro", eligible: true, reasons: []}`.
- **Variants, one change each:** the VP-008 row lists them. For 4 or 5 obligations, repeat the obligation with IDs `PRE-O-002` onward, all referencing `VP-001`. For the risk-tag variant set the case's `risk_tags` to `["security-boundary"]`. For the directory variant use the entry `"src/"`. For the preparation variant set `artifacts.codebase_preparation_manifest` to an existing file path.

### Close conventions (VP-003 to VP-005)

- "Stay unset" in VP-003 means `stage_clock.returned_at` and `stage_clock.elapsed_minutes` are `null`.
- `close.stage_return.verdict` and `close.stage_clock.status` are read from the checker objects that `close` embeds unchanged.
- `--usage-json` is inline JSON, for example `--usage-json '{"input_tokens": 1200}'`.
- An unwritable metrics path is simulated by making `dispatch-metrics.jsonl` a directory.

### S1 — `summary` fixture and expected output (VP-006)

Two metrics files. Fields not listed carry any valid value; every usage value not listed is `null`.

| Record | File (workflow) | `phase` | `cycle` / `attempt` | `zero_obligation` | `retest` | `elapsed_minutes` | `usage` | `intake {bytes, planning_bytes}` |
|---|---|---|---|---|---|---|---|---|
| R1 | `wf-sum` | `PRE_IMPLEMENT_TESTING` | 1 / 1 | true | false | 4.0 | `input_tokens: 1000`, `output_tokens: 200`, `source: orchestrator_reported` | 40000, 30000 |
| R2 | `wf-sum` | `TESTING` | 1 / 1 | false | false | 12.0 | all `null`, `source: unavailable` | 50000, 30000 |
| R3 | `wf-sum` | `TESTING` | 2 / 1 | false | true | 6.0 | `input_tokens: 2000`, `output_tokens: 500`, `source: orchestrator_reported` | 52000, 31200 |
| R4 | `wf-sum-b` | `TESTING` | 1 / 1 | false | false | 8.0 | all `null`, `source: unavailable` | 50000, 30000 |

All four have `outcome: delivered`. `tester_stage.py summary --root <tmp>` exits 0 and prints an object equal to:

```json
{
  "action": "summary",
  "workflows": ["wf-sum", "wf-sum-b"],
  "records": 4,
  "invalid_lines": 0,
  "attempts": {"total": 4, "delivered": 4, "superseded_unclosed": 0},
  "elapsed_minutes": {"known": 4, "unknown": 0, "total": 30.0, "median": 7.0},
  "usage": {"known": 2, "unknown": 2, "input_tokens": 3000, "cached_input_tokens": null,
            "output_tokens": 700, "reasoning_tokens": null, "total_tokens": null, "cost": null},
  "zero_obligation_pre": {
    "attempts": 1,
    "elapsed_minutes": {"known": 1, "unknown": 0, "total": 4.0, "median": 4.0},
    "usage": {"known": 1, "unknown": 0, "input_tokens": 1000, "cached_input_tokens": null,
              "output_tokens": 200, "reasoning_tokens": null, "total_tokens": null, "cost": null}
  },
  "retest": {
    "attempts": 1,
    "elapsed_minutes": {"known": 1, "unknown": 0, "total": 6.0, "median": 6.0},
    "usage": {"known": 1, "unknown": 0, "input_tokens": 2000, "cached_input_tokens": null,
              "output_tokens": 500, "reasoning_tokens": null, "total_tokens": null, "cost": null},
    "intake": {"bytes": 52000, "planning_bytes": 31200, "planning_share": 0.6}
  }
}
```

With `--workflow-id wf-sum` the output has `workflows: ["wf-sum"]`, `records: 3`, `elapsed_minutes {known: 3, unknown: 0, total: 22.0, median: 6.0}`, and `usage.known: 2`, `usage.unknown: 1`; the two subset objects are unchanged.

### F1 — builder projection (VP-009 to VP-011)

The fixture writes `<tmp>/plans/verification-plan.md` with any content, then `<tmp>/projection.json`:

```json
{
  "source": {"path": "plans/verification-plan.md", "sha256": "<sha256 of that file's bytes>"},
  "verification_plan": {
    "cases": [
      {"id": "FX-A1", "selection_policy": "always", "freshness_policy": "fresh_required",
       "existing_check": "tests/pay/test_callback.py::CallbackTests.test_a1"},
      {"id": "FX-A2", "selection_policy": "always", "freshness_policy": "reuse_if_valid",
       "existing_check": "tests/pay/test_callback.py::CallbackTests.test_a2"},
      {"id": "FX-I1", "selection_policy": "impact_based", "impact_paths": ["src/pay/**"],
       "existing_check": "tests/pay/test_refund.py::RefundTests.test_i1"},
      {"id": "FX-I2", "selection_policy": "impact_based", "impact_paths": ["src/ledger/**"],
       "existing_check": "tests/pay/test_ledger.py::LedgerTests.test_i2"},
      {"id": "FX-T1", "selection_policy": "trigger_based", "triggers": ["schema_changed"],
       "existing_check": "tests/pay/test_schema.py::SchemaTests.test_t1"}
    ],
    "verification_mapping": [],
    "zero_obligation_rationale": null
  }
}
```

- **H1, impact handoff** `<tmp>/handoff.json`: `{"changed_files": ["src/pay/callback.py"], "verified_consumers": [], "structural_completeness": "complete", "unknowns": [], "verification_relevant_gaps": []}`.
- **T1, trigger evaluation** `<tmp>/triggers.json`: `{"schema_changed": false}`.
- **P1** `<tmp>/p1.json`: `{"version": 1, "profiles": [{"id": "py", "runner": "unittest", "evidence": "scoped", "test_globs": ["tests/**/*.py"]}]}`.
- **P2** `<tmp>/p2.json`: `{"version": 1, "profiles": [{"id": "jvm", "runner": "maven-surefire", "evidence": "standalone", "test_globs": ["tests/**"]}]}`.
- **VP-009 command:** `build_test_execution_plan.py --root <tmp> --plan projection.json --source-change-ref plans/report.md --testing-source-state IMPLEMENTATION --changed-file src/pay/callback.py --impact-handoff handoff.json --trigger-evaluation triggers.json --profiles p1.json`.
- **VP-009 detail:** `decisions` has three entries, for FX-A1, FX-A2, FX-I1, each with `selection_source: deterministic`, `runner_profile: py`, `runner: unittest`; FX-I1 has `mode: execute`. `runner_profile_gaps` is empty. `verification_plan_ref` is `plans/verification-plan.md`.
- **VP-010 variants:** (a) H1 with `structural_completeness: partial`; (b) the command without `--trigger-evaluation`; (c) F1 with the `impact_paths` key removed from FX-I2.
- **VP-011 variants:** `--profiles p2.json`; `--profiles absent.json` where that file does not exist, which gives three `profiles_missing` gaps and decisions with no `runner_profile` or `runner` key; P1 with FX-A1's `existing_check` changed to `docs/checklist.md::item`, which gives one `profile_unbound` gap for FX-A1.
- **Stale projection:** changing one byte of `plans/verification-plan.md` after the projection is written makes the builder exit 2.

### C1 — fingerprint fixture (VP-012)

- **Files:** `<tmp>/.agents/orchestration/ORCHESTRATOR.md` with bytes `a\nb\n`, and `<tmp>/.agents/orchestration/contracts/A.md` with bytes `x\n`.
- **Expected `files`, in this order:** `.agents/orchestration/ORCHESTRATOR.md` with `lines: 2`, `bytes: 4`; `.agents/orchestration/contracts/A.md` with `lines: 1`, `bytes: 2`; each `sha256` equals `hashlib.sha256` of the file bytes.
- **`--path`:** `--path .agents/orchestration/contracts/A.md` lists only that file. `--path .agents/orchestration/contracts/missing.md` and `--path ../A.md` each exit 2.

## Direct cases — contracts and validators

| ID / level | Given → When → Then | impact_targets / risk_tags |
|---|---|---|
| VP-013 / contract | Given a fixture copy of the contract tree. When each mutation is applied and the named validator runs. Then it exits nonzero with the stated fragment: remove the `**Loading condition:**` line from an appendix → `appendix missing single loading condition`; add a second one → same; remove an appendix row from the loading table → `appendix must be linked exactly once in the loading table`; remove an appendix link from the core → `core contract missing appendix link`; copy an 80-character appendix line into the core → `appendix duplicates core contract text`; remove MRK-01 or MRK-02 → `missing contract reload rule`; remove any of MRK-03, MRK-04, MRK-05, MRK-07, MRK-08, MRK-09 → `validate_agent_contracts.py` fails naming that marker. The unmutated tree passes both validators. | appendix structure and new pinned rules / public-contract |
| VP-014 / contract | Given `git show 118a496b:.agents/orchestration/contracts/TESTING_CONTRACT.md` as baseline. When each baseline line of 40 characters or more is searched in the core, both appendices, and `test-report.micro.sample.yaml`. Then every such line occurs verbatim exactly once across those four files, except baseline line 268; lines 104–123 are in the scoped appendix, 190–203 in the PRE appendix, 272–315 in the sample model. The core still contains all seven `TWO_PHASE_MARKERS` strings, the four reuse markers, `selection_source:`, `assessment_ref:`, the eight preparation markers, and the headings `## Two-Phase Testing Contract`, `### Deterministic static-check reuse`, `### Definition-version resume and migration`. Line 182 is byte-identical. | no rule lost, weakened or duplicated / public-contract |
| VP-015 / contract | Given the changed tree. When `contract_fingerprints.py --json` runs. Then `TESTING_CONTRACT.md` is at most 270 lines and 38,500 bytes; the report records the measured figures in the table under "Reading-surface acceptance data". | mandatory reading surface size / none |
| VP-016 / regression | Given baseline `118a496b`. When `git diff --stat 118a496b` is taken over the untouched list in the implementation plan. Then it is empty for every `wf_*` file, `runtime-state.common.schema.json`, `validate_runtime_state.py`, `validate_subagent_dispatch.py`, both checkers, `validate_pre_verification_plan.py`, `validate_test_scope_selector.py`, `run_scoped_tests.py`, `run_cached_check.py`, `dispatch_assurance.py`, `.claude/`, `.codex/`. `.omp/` shows only the pre-existing `config.yml` change recorded in the planning baseline. The three pinned `implementer.md` strings and `tester.md` line 44 (four-file intake) are byte-identical. | definition topology and gates untouched / global-runtime |
| VP-017 / contract | Given the CI workflow file. Then it has one `unittest` step each for `test_tester_stage.py`, `test_build_test_execution_plan.py`, `test_contract_fingerprints.py`, and every pre-existing step is still present. | CI coverage of new suites / none |
| VP-018 / contract | Given the backlog file. Then it has entries for `resumed_turn` on retests, lower Claude tester effort, and tester advisor cost measurement, each marked not started, plus one checkpoint entry naming REQ-008 and REQ-009 and the accepted criteria. `git diff 118a496b -- .claude .codex` is empty. | deferred items recorded only / none |

## Validation commands and regression

Working directory is the workspace root. Each command is its own case with required exit code 0.

| ID | Command | Policy |
|---|---|---|
| VP-019 | `python .agents/scripts/validate_workflow_contracts.py` | always, `reuse_if_valid` |
| VP-020 | `python .agents/scripts/validate_runtime_state.py` | always, `reuse_if_valid` |
| VP-021 | `python .agents/scripts/validate_agent_contracts.py` | always, `reuse_if_valid` |
| VP-022 | `python .agents/scripts/validate_test_scope_selector.py` | always, `reuse_if_valid` |
| VP-023 | `python -m unittest discover -s .agents/tests -p test_validate_subagent_dispatch.py` | always, `fresh_required` |
| VP-024 | `python -m unittest discover -s .agents/tests -p test_check_dispatch_return.py` | always, `fresh_required` |

These are standalone checks, not scoped `unittest` evidence. A no-argument selector pass proves static wiring only.

| ID / level | Given → When → Then | Selection |
|---|---|---|
| VP-025 / regression | Given the changed contracts and role files. When `test_contract_validators.py` and `test_test_scope_selector_contract.py` run in full. Then exit 0. | `impact_based`. impact_targets: validator-pinned marker anchors in `TESTING_CONTRACT.md`, `tester.md`, `implementer.md`, the tester playbooks; selector contract wiring. Selected when the delta touches any of those files. |
| VP-026 / regression | When `test_runtime_state_schema.py`, `test_workflow_lifecycle_smoke.py`, `test_stage_clock.py`, and `test_dispatch_assurance.py` run. Then exit 0. | `impact_based`. impact_targets: runtime-state schema and semantics, state-model transitions, stage-clock checker, assurance instruction references. Selected when the delta touches a schema, a `wf_*` file, either checker, the dispatch validator, or `dispatch_assurance.py`. The plan expects none of these to change. |
| VP-027 / regression | When `python -m unittest discover -s .agents/tests` runs. Then exit 0. | `trigger_based`. triggers: VP-016 reports a nonempty diff on an untouched file; or VP-014 reports a missing or duplicated baseline line; or an existing pinned marker was edited. |

## verification_mapping

Existing checks were verified by reading `test_contract_validators.py`, `test_check_dispatch_return.py`, and `test_stage_clock.py`. No test exists for the three new scripts.

| pre_obligation_id | requirement_or_case_ids | observable_surface | expected_result | existing_check | coverage_gap | artifact_action | source_ref |
|---|---|---|---|---|---|---|---|
| PRE-O-001 | REQ-004, REQ-005, VP-001, VP-002, VP-007 | `tester_stage.py open`: exit code, JSON output, runtime-state file, envelope file | A valid state opens with a fresh token, both blocks, and an envelope; an invalid one leaves the state byte-identical and exits nonzero; a draft plan is refused. | null | New command; no check exists. | create (`test_tester_stage.py`) | spec REQ-004 conditions 1–2, REQ-005 condition 7; DEC-003 |
| PRE-O-002 | REQ-004, VP-003, VP-004 | `tester_stage.py close`: exit code, verdict fields, runtime-state file | Only token equality records delivery; verdict and clock status equal the existing checkers' for the same inputs; no pass or acceptance claim. | null. `test_check_dispatch_return.DeliveredTests` and `WaitingTests` cover the checker, not the new command. | New command. | create (same file) | spec REQ-004 conditions 3–5 |
| PRE-O-003 | REQ-001, VP-005, VP-006 | `dispatch-metrics.jsonl` lines; `summary` output | One record per attempt; unknown values are `null`; redispatch appends; unclosed attempts are recorded as superseded; write failure changes no verdict. | null | New record. | create (same file) | spec REQ-001; DEC-001 |
| PRE-O-004 | REQ-005, VP-009, VP-010, VP-011 | `build_test_execution_plan.py`: exit code, draft JSON | Byte-identical drafts; every case exactly once; unresolved cases never excluded; `always` selected; profiles are data; a missing profile is a gap. | null | New command. | create (`test_build_test_execution_plan.py`, fixtures F1, P1, P2) | spec REQ-005; DEC-004, DEC-008 |
| PRE-O-005 | REQ-003, VP-012 | `contract_fingerprints.py`: exit code, JSON output | Deterministic path, sha256, line, and byte figures; a one-byte change alters only that file's hash. | null | New command. | create (`test_contract_fingerprints.py`) | spec REQ-003 condition 3; DEC-006 |
| PRE-O-006 | REQ-006, VP-008 | `tester_stage.py open` on a PRE plan: `pre_tier` output and exit code | A micro claim is accepted only under DEC-005; each violation is rejected with its reason; no tier means standard. | null | New rule. | create (same file as PRE-O-001) | spec REQ-006; DEC-005 |
| PRE-O-007 | REQ-002, REQ-003, REQ-006, REQ-007, VP-013 | `validate_workflow_contracts.py` and `validate_agent_contracts.py` exit code and error text on a fixture tree | Each listed mutation fails with its fragment; the unmutated tree passes. | `test_contract_validators.ContractValidatorTests.test_workflow_contract_validator_accepts_current_contract_tree`; `test_agent_contract_validator_accepts_current_contract_tree` | Accept-current-tree is covered. The appendix and new-marker rejections are not. | extend (`test_contract_validators.py`) | spec REQ-002 conditions 3–4, REQ-003 condition 1, frozen literals |

POST-only dispositions, kept outside the PRE mapping: VP-014 to VP-018 are structural checks on the changed tree and the baseline diff, executed once in final `TESTING` with command output as evidence. They create no permanent wording test. VP-019 to VP-024 reuse the six existing commands. VP-025 to VP-027 reuse existing suites.

## PRE disposition

- **PRE-O-001 to PRE-O-006.** The tests are authored in full. They invoke the script by `subprocess` against a temp tree. Because the script file does not exist, each manifest entry is recorded as `expected_red` with reason `planned_missing_contract`, valid only under the current preparation manifest's gaps PRE-S-001 to PRE-S-003. The tester does not import or run a missing script and does not turn a missing-file error into an assertion.
- **PRE-O-007.** The validators exist. For each mutation the test writes the needed appendix or marker text into the temp fixture and then mutates it. The observation is `expected_red` with reason `behavioral_mismatch` when the validator wrongly accepts the mutated tree.
- **Tier.** This plan's PRE is `standard`: it has seven obligations and a nonempty preparation declaration.
- **Design budget estimate.** 90 minutes for three new test files, one extension, and the fixtures.

## Execution order

1. Preparation manifest accepted.
2. PRE, single tester: PRE-O-001 to PRE-O-007.
3. Implementation TASK-004, TASK-005, TASK-006 with compile validation.
4. Final `TESTING`: VP-001 to VP-013 fresh, then VP-014 to VP-018, then VP-019 to VP-024, then VP-025 and VP-026 as selected. VP-027 only on its trigger.

```yaml
pre_test_partition_proposal:
  strategy: dependency_aware
  max_partitions: 1
  partitions:
    - id: PRE-P01
      obligation_ids: [PRE-O-001, PRE-O-002, PRE-O-003, PRE-O-004, PRE-O-005, PRE-O-006, PRE-O-007]
      rationale: PRE-O-001, 002, 003 and 006 share one test file and one fixture builder; the rest are small.
      effort_hint: medium
      assumptions: []
      evidence_refs: []
  cross_partition:
    known_shared_resources: [.agents/tests/test_tester_stage.py, .agents/tests/fixtures/testing_efficiency/]
    known_conflicts: []
    unresolved_dependencies: []
  fallback: sequential
```

## Reading-surface acceptance data

Before figures were measured at `118a496b`. After figures are targets; VP-015 records the measured values.

| Surface | Before (lines) | After target (lines) |
|---|---|---|
| `TESTING_CONTRACT.md` core | 330 (43,962 bytes) | ≤ 270 (≤ 38,500 bytes) |
| `TESTING_APPENDIX_PRE.md` | — | ≤ 40 |
| `TESTING_APPENDIX_SCOPED_UNITTEST.md` | — | ≤ 30 |
| `ORCHESTRATOR.md` | 65 | ≤ 75 |
| `RUNTIME_CONTRACT.md` | 237 | ≤ 250 |
| `DISPATCH_CONTRACT.md` | 213 | ≤ 216 |
| `tester.md` | 71 | ≤ 72 |
| `pre_implementation.md` | 44 | ≤ 52 |
| `implementer.md` | 93 | ≤ 95 |

| Orchestrator testing-contract reading | Before | After target |
|---|---|---|
| Entering PRE | 330 | ≤ 310 (core + PRE appendix) |
| Final `TESTING`, no scoped group | 330 | ≤ 270 |
| Final `TESTING`, scoped `unittest` group | 330 | ≤ 300 |
| Second and later reads of an unchanged contract in one session | full file each time | 0 lines; one fingerprint command |

The split alone is a modest reduction. The larger saving is the reload rule, which telemetry will have to confirm.

## Non-goals

- No test of REQ-008 or REQ-009 behavior; nothing activates them.
- No live agent dispatch, provider call, or token measurement. Token capture on each runtime stays unverified.
- No permanent test that pins contract wording beyond the markers in VP-013.
- No test for the report builder, validator batching, or the three backlog items.
