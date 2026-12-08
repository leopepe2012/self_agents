# PRE Hybrid Partition — live OMP pilot runbook

**Purpose:** independently verify true two-sibling `tester` execution before any
production-workflow enablement. Synthetic fixtures and GitHub Actions are **not**
real runtime evidence. This runbook is operational guidance, not an agent
instruction or rollout log.

## Current capability boundary

- Current default: **single-tester PRE**. Existing policy/dispatch/aggregation
  scripts can check normalized records and filesystem state, but do not invoke
  OMP's task runtime or authenticate provider execution traces.
- No environment-specific OMP invocation syntax is assumed. Confirm the
  installed runtime's actual task dispatch interface and use the existing
  canonical `tester` agent; do not add a fake provider adapter or expand
  `.omp/config.yml` concurrency on the assumption it proves isolation.
- Parallel PRE must not become active simply because this validator or CI passes.
  Require user approval for rollout, independent live evidence review and an
  enforceable orchestrator/adapter hook invoking these guards at the right times.

## Required local preconditions

1. Start OMP at repository root, confirm project gate and the installed runtime
   version/provider/model. Use the **same** model selection and runtime version
   for sequential/parallel comparisons.
2. Use a safe disposable project fixture. No production credentials, real
   external services, sensitive test data, deployment mutations or live DBs.
3. Capture the **effective** pre-implementation source/test snapshot, including
   modified/untracked files and independent Git provenance. Require the same
   source/approved-plan fingerprint for paired trials; pin approved scope.
4. Verify the provider genuinely supports **two concurrent sibling same-role**
   tester sessions, separate cwd/workspace, independent context gates, different
   worker session IDs and exclusive test-only writes. Record raw task/runtime
   trace references and any observed tool-boundary violations.
5. Record monotonically timed dispatch/worker start/end events in one shared
   clock domain for *each trial*. Timestamps from different host clock domains
   cannot demonstrate overlap. Runtime log visibility is essential: two
   concurrent shell processes are not proof of two OMP tester sessions.

## Pilot matrix

| Workflow | PRE source | Controls |
|---|---|---|
| `wf_feature_development` | `implementation` | Single tester + concurrent sibling testers |
| `wf_bug_resolving` | `implementation` | Same approved behavior and snapshot |
| `wf_quick_update` | `implementation` | Same approved core obligations; no extra regression |
| `wf_code_review` | `remediation` | Approved production/mixed remediation, not review-only |

For every row, run the **existing single-tester PRE control** and an isolated
two-tester trial. Both must produce usable canonical PRE manifest/report and
one valid `baseline_ready` transition (not final `tests_passed`). For the
parallel trial, archive real raw evidence for:

- Stage 2 `two_partition_candidate` policy plus approved mapping and source;
- Stage 3 preflight and postflight from
  `.agents/scripts/validate_pre_partition_dispatch.py`;
- Stage 4 prepare/finalize from
  `.agents/scripts/validate_pre_partition_aggregation.py`, with tester-owned
  canonical manifest/report and serialized Markdown equivalence check;
- runtime session trace showing two distinct direct `tester` children with
  actual overlapping work, distinct workspaces and observed context gate;
- provider/version, model, input/output token counts, API calls, measured cost,
  run wall-time and real resource namespace/isolation evidence.

Track overhead by workflow (not a single invented mean):

`speedup = single_wall_ms / parallel_wall_ms`

`cost_delta_usd = parallel_cost_usd - single_cost_usd`

Record CPU/IO, test runner setup overhead, duplicated exploration, provider
quota and fallback use where available. There is **no auto-pass speedup or
cost threshold**: decide operational suitability after real measurements.

## Negative control trials

Create controlled, nonproduction probes to demonstrate conservative handling.
Every probe must preserve PRE scope and prevent a partial `baseline_ready`:
1. Jev judge unavailable → verified deterministic policy only or sequential
   PRE; pilot negative probe should confirm the conservative single-tester path.
2. Workspace isolation not verified → single-tester PRE or existing PRE blocker.
3. Same-role provider concurrency not verified → single-tester PRE or blocker.

A failure probe's raw trace is mandatory. Do not claim that a provided JSON
`verified` string proves isolation or that GitHub CI is a provider probe.

## Evidence format and validation

Create a local `pilot-evidence.json` in a protected location (do not commit
secrets or raw user files). It has:

- `protocol_version: 1`, `origin: live_omp`, `pilot_id`,
  `source_revision`, and
  `external_review: {provider_trace_inspected, canonical_artifacts_inspected,
    operator, review_ref}`;
- `cases[]` for exactly the four supported workflows;
- each case: `{workflow, pre_source_state, trials: {single, parallel}}`;
- each trial: `run_id, mode, workflow_id, approved_plan_ref,`
  `snapshot_fingerprint, plan_fingerprint, provider, runtime_version,`
  `timebase_id, runtime_trace_ref, canonical_manifest_ref,`
  `canonical_report_ref, started_ns, ended_ns, workers[], evidence{}, usage{}`;
- worker: `session_id, role: tester, parent_session_id: workflow_id,`
  `workspace_root, started_ns, ended_ns, timebase_id,`
  `context_preflight_ref, provider_trace_ref`;
- usage: `input_tokens, output_tokens, api_calls, cost_usd` (**decimal string**),
  `usage_evidence_ref`;
- evidence: `approval_ref, effective_scope_ref, source_snapshot_ref,`
  `context_gate_ref, runtime_probe_ref, canonical_artifacts_serialization_checked:`
  `true, baseline_ready_event_count: 1, final_tests_passed_from_pre: false,`
  `post_selector_unchanged: true`, plus for parallel
  `preflight_status: dispatch_preflight_passed,`
  `postflight_status: partial_worker_deltas_validated,`
  `prepare_status: ready_for_tester_integration,`
  `finalize_status: canonical_ready_for_orchestrator_gate,`
  `stage3_dispatch_authorized: false, stage4_transition_authorized: false,`
  `verified_isolation_ref`;
- `failure_probes[]`: one each for
  `judge_unavailable, workspace_isolation_missing,`
  `provider_concurrency_missing`, with `fallback: single_tester_pre`
  or `pre_testing_blocked`, `parallel_workers_started: false`,
  `partial_baseline_ready_emitted: false`, and `raw_trace_ref`.

Validate the **real** locally collected JSON:

```bash
python .agents/scripts/validate_pre_partition_pilot.py \
  --evidence pilot-evidence.json
```

A structurally valid result returns `pilot_evidence_structurally_complete`,
`activation_allowed: false`, `runtime_certified: false` and measured
per-workflow latency/cost comparisons. External review must cross-check raw
trace refs, provider sessions, workspace ownership and persisted canonical
artifacts against physical observations. The evaluator **cannot cryptographically
attest** those references and never flips a feature flag.

## Final activation / rollback gate

Keep parallel PRE **off** unless all of the following are independently true:
actual OMP same-role concurrent dispatch was witnessed; real isolation/approval,
pre/post boundaries and canonical integration were verified; the four pilot
scenarios and failure probes completed; extra time/cost is acceptable; the
orchestration integration actively enforces these checks before each dispatch;
and the user explicitly approves rollout.

On any missing, contradictory, stale or failed precondition: use existing
single-tester PRE (or existing blocker/spec-revision route). Never downgrade
approved verification, mutate production through tester, reinterpret PRE
`expected_red` as `passed`, or count PRE observations as final evidence.
