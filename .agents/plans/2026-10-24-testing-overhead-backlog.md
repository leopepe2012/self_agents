# Testing-Pipeline Overhead Backlog

**Created:** 2026-10-24, from the test-stage wall-time review (5 recent workflows measured).
**Status header:** Item 1 is implemented; Item A was elevated to first-class resolution scope by the user on 2026-10-24 ("expensive machinery producing no measured value" — elaborate reuse contract with `reused: 0` everywhere, Jev selector disabled by default, dormant partition machinery).

## Measured baseline (2026-10-23/24, runtime-state history)

| Workflow | PRE | TESTING | Test stages share of wall time | runner_seconds |
|---|---|---|---|---|
| 2026-10-22-dispatch-assurance | 9.3m | 6.0m + 3.1m + 107.9m | 126/155m ≈ 82% | 34.2 (in the 107.9m stage) |
| 2026-10-22-subagent-dispatch-prompt (quick) | 7.7m | 12.1m | 20/34m ≈ 58% | — |
| 2026-10-23-concise-documentation | 4.9m | 20.7m | 26/34m ≈ 75% | 0.081 |
| 2026-10-23-portable-skill-validation | 6.0m | 2.9m | 9/15m ≈ 59% | — |
| 2026-10-23-skill-validation-cr001 (10-line fix) | — | 203.5m | ≈99% | 3.14 |

Reading: runner time is 0.003–0.5% of test-stage wall time. The cost is agent ceremony (contract context load, plan/report construction, validator invocation), not test execution.

## Done

- **Stage-clock telemetry + wall-clock SLO** (idea 1) — commit `56719af`: `execution.stage_clock`, `check_stage_clock.py`, defaults PRE 30m / TESTING 20m, scope-adjustable upward only, advisory escalation to the user. Acceptance on first real workflow run under the clock.
- **Stage-return guard** (2026-10-25, follow-up to the reuse-session infinite-block incident) — commits `dc14801`/`b4a2759`/`e2940d4`/`1ff08a3` + review patches `4cd28c6` (hard-cap escalation split from dispatch-loss; wait budget single-sourced from `stage_clock.slo_minutes`, dropping `dispatch_return.wait_budget_minutes`/`hard_cap_minutes`; budget-aware checker recommendations) and `0e38ab5` (phase-2: flattened return-channel envelope fields, `>=` budget boundary, budget-aware stale-sidecar guidance): `execution.dispatch_return` cycle-token fencing, `cycle-state.json` liveness sidecar, `check_dispatch_return.py` verdict checker, `dispatch_lost` routing through existing BLOCKED events, fail-closed `cycle_token` preflight for tester envelopes. Plan: `2026-10-25-stage-return-guard-plan.md`. Acceptance on first real workflow that materializes `dispatch_return` and returns a `delivered` verdict.

## Item A — Dormant machinery with no measured value (elevated 2026-10-24)

**Status (2026-10-24): A2 and A1 implemented.** A2 shipped in commit `bd706c3` (partition procedural prose collapsed to dormant pointers; bash guard block moved verbatim into `PRE_TEST_PARTITIONER.md`; scripts/tests/CI untouched). A1 shipped the split below: active `TEST_SCOPE_SELECTOR.md` 695→192 lines, TESTING_CONTRACT 323→249, tester.md 321→294, DISPATCH_CONTRACT 203→177, RUNTIME_CONTRACT 205→196; the resolver contract lives verbatim in `contracts/archived/SEMANTIC_SELECTOR_RESOLVER.md` (599 lines) and `validate_test_scope_selector.py` pins the resolver markers to that archive. Mandatory reading surface across the 10 canonical files: **2992 → 2353 lines (−639, −21.4%)**. All validators and suites green after each step. A3 remains deferred until Item D. The bounded shadow window of A1 has not been opened: revival still requires a recorded calibration objective.

Three components carry large fixed cost (mandatory reading surface, maintenance, CI) while producing zero measured savings to date.

### A1. Jev semantic selector

- **Inventory:** `contracts/TEST_SCOPE_SELECTOR.md` (695 lines, of which the semantic-resolution chapters §5–§7, §9 trace, §10 rollout modes, §11 calibration, §15 telemetry are Jev-specific), `validate_test_scope_selector.py` (538), `test_test_scope_selector_contract.py` (238); 46 Jev/semantic mentions across `TESTING_CONTRACT.md` (32), `tester.md` (6), `ORCHESTRATOR.md`, and all four `WORKFLOW.md` files. Initial mode `disabled`; shadow requires a recorded calibration objective; no calibration has ever run.
- **Cost:** every tester/orchestrator dispatch pays the reading surface; the deterministic half of the selector contract is buried inside Jev chapters.
- **Options:** (a) *measure* — run a bounded shadow calibration over the next 2–3 workflows using stage-clock telemetry, then keep-or-kill on data; (b) *simplify* — split the contract: keep the active deterministic selection policy as the canonical selector doc, move Jev chapters to an archived advisory doc referenced only when a calibration objective exists; (c) *archive now*.
- **Recommendation:** (b) split, then (a) decide by data: one bounded shadow window. If no calibration objective is recorded within that window, the archived doc stays archived.
- **Acceptance:** canonical selector doc contains only active policy; Jev prose removed from every mandatory-reading contract (mentions → pointer); a recorded keep-or-kill decision with shadow data or an explicit never-calibrated verdict; all pinned markers intact (`validate_agent_contracts.py`, `validate_test_scope_selector.py` no-arg pass).

### A2. PRE partitioner

- **Inventory:** `contracts/PRE_TEST_PARTITIONER.md` (140), five scripts (`evaluate_pre_partition_policy.py` 214, `validate_pre_partition_proposal.py` 110, `validate_pre_partition_dispatch.py` 486, `validate_pre_partition_aggregation.py` 520, `validate_pre_partition_pilot.py` 298), five test files (~1,267 lines), the live pilot runbook (149), and 28 partition mentions across `TESTING_CONTRACT.md`, `DISPATCH_CONTRACT.md`, `RUNTIME_CONTRACT.md`, `tester.md`, `ORCHESTRATOR.md`, `wf_quick_update/WORKFLOW.md`. Total ≈ 3,200 lines + scattered contract mentions.
- **Evidence against current value:** the live pilot has never run; PRE wall time is 4.9–9.3m per workflow — not the bottleneck (TESTING is). Single-tester PRE already works.
- **Options:** (a) run the pilot (high effort, low expected PRE savings); (b) *demote* — mark contracts as dormant tooling: strip partition sections/profiles from the mandatory-reading surface (`tester.md` worker/integrator profiles, contract sections), keep scripts and tests in place untouched; (c) delete.
- **Recommendation:** (b) demote. Revisit only if stage-clock data shows PRE SLO (30m) being hit or parallelism becomes valuable.
- **Acceptance:** mandatory tester/orchestrator reading surface no longer contains partition procedure prose; scripts/tests remain green in CI (kept as dormant tooling); a one-line revival condition recorded (verified concurrent-workspace isolation per the existing runbook).

### A3. Reuse contract with `reused: 0`

- **Evidence:** all 5 measured workflows report `reused: 0` despite elaborate freshness/snapshot/validity-rationale rules (`TESTING_CONTRACT.md` selection rules 8–9, `tester.md` execution procedure items 5/8 and pass/handoff rules). The machinery is all LLM-judgment; nothing makes reuse cheap or deterministic.
- **Options:** (a) make reuse deterministic where it is safe (Item D cache for static validators keyed by command + input sha256) and keep the behavioral-reuse prose; (b) simplify the prose to the cases that actually occur; (c) keep as is.
- **Recommendation:** (a) first — it converts the machinery into measured savings without weakening evidence guarantees; then re-measure. If behavioral reuse still never occurs across the next 3 workflows, reduce rule 8/9 prose to the deterministic cases.
- **Acceptance:** after Item D, static validator commands in doc/config-type workflows are reuse-decided by script and `test_report.execution.reused` / `coverage.reused_cases` reflect it (target: ≥1 workflow with `reused > 0`); reuse rules text shrinks or stays only with recorded justification.

### Item A guardrails (all sub-items)

- Additive-first edits; never remove pinned verbatim markers (17 in `tester.md`, 8 in `TESTING_CONTRACT.md` incl. `test_report.case_results`; guard fragments in `validate_workflow_contracts.py`; `validate_test_scope_selector.py` no-arg static pass).
- `runtime_schema_version` stays 1; `workflow_definition_version` stays 3 unless a sub-item explicitly justifies a migration.
- Every sub-item ships with before/after reading-surface line counts (the metric this item exists to improve).

## Remaining backlog (unchanged priority order)

- **Item B — Tier the ceremony by change size** (implemented 2026-10-24): "Micro-tier testing cycle" subsection in TESTING_CONTRACT (deterministic assignment: changed files ≤ 2, direct obligations ≤ 4, no public contract/schema change, no cross-cutting risk, focused scope, no expansion trigger; TESTING cycles only, PRE stays standard in v1) with documented minimal plan/report instances (same shapes, no second schema), static-check `reuse_if_valid` pre-marking (Item D applies from the first cycle), and one-way escalation to `tier: standard`; tester.md micro dispatch profile; ORCHESTRATOR item 5 tier clause. No new transitions/schema/scripts/pins. Acceptance: next cr001-sized workflow completes TESTING micro within 10 minutes by stage clock (baselines: cr001 203.5m, best measured 2.9m). Re-review follow-up (same day): minimal-report wording tightened — `test_artifacts` added to the acceptable-empty list, `runner_seconds` and a minimal `design_budget {estimate_minutes, used_minutes}` made always-present in micro reports (keeping runner-vs-wall measurement and cumulative budget accounting intact), and a filled minimal-instance example added so the tester copies a template instead of re-deriving the shape from prose. Original intent: micro tier for single-file, ≤4-obligation, no-public-contract deltas (pre-filled plan, collapsed report schema); deterministic tier assignment with escalation to the full tier.
- **Item C — Move deterministic work into scripts:** `build_test_execution_plan.py` draft builder (verification_plan + changed files → deterministic selected/excluded/decisions + hashed snapshots; LLM fills judgment fields only); batch the per-dispatch static validators into one command.
- **Item D — Content-addressable static-check reuse cache** (implemented 2026-10-24): `run_cached_check.py` wraps the four stdlib-only repository validators with one synchronous lookup-run-record flow. Per the user's design constraint the cache is environment-independent: a single shared workspace-content fingerprint (`.agents/agent_instructions`, `.agents/orchestration` minus `runtime/`, `.agents/scripts`, `.claude`, `.codex`, `.omp`) keys all commands identically — no Python/dependency/env identity; allowlist membership requires stdlib-only, and a validator gaining external dependencies must leave the allowlist. Same-workflow scope, only passed results reused, failures always re-run. Contract surface: additive "Deterministic static-check reuse" subsection in TESTING_CONTRACT + tester.md procedure sentence; report shape unchanged (`evidence_mode: reused` + `origin_evidence_ref`). 14 tests green; CI step added. A3 acceptance (`reused > 0`) pends the first real workflow run under the stage clock. Original intent: command + input sha256 → exit code + log ref, same workflow; script-decided reuse (feeds A3).
- **Item E — Tester dispatch-core context split:** short dispatch-core (~80 lines) + appendices; fill-in report templates instead of prose-derived 50-field schemas.

## Sequencing recommendation

A2 (pure deletion of reading surface, no behavior change) → D (enables A3 measurement) → A1 split + shadow window → B → C → E, re-measuring stage-clock data after each.

## Deferred from the testing-efficiency workflow (2026-11-10)

Recorded by workflow `2026-11-10-testing-efficiency` (historical [planning package](https://github.com/chiendao1808/self_agents/tree/2f5005e7c284fbcf47c20670faed5b0fb8ff5036/.agents/plans/2026-11-10-testing-efficiency)). All three are **not started**. No adapter, configuration, or contract behavior changed for them; each needs its own plan and approval.

Related status: the same workflow delivers the Item C draft builder (`build_test_execution_plan.py`; validator batching was not included because `run_cached_check.py` already makes each validator a cache decision) and extends Item B's tier to PRE under its own eligibility rule; both are pending that workflow's final `TESTING`.

- **Item F — `resumed_turn` for retests** (not started): reuse the existing tester session as a new turn on a retest instead of a fresh tracked dispatch, to avoid re-paying the context load. The stage-return checker protocol already supports the `resumed_turn` handle; the open question is whether the saving outweighs losing the tracked-wait channel. Decide with retest telemetry from `tester_stage.py summary`.
- **Item G — Lower Claude tester effort** (not started): the Claude tester adapter runs at `max` effort. Evaluate a lower effort for `tier: micro` or retest cycles. Needs a quality comparison on real cycles before any adapter change.
- **Item H — Tester advisor cost measurement** (not started): measure what the tester's advisor consultation costs per dispatch in time and tokens before deciding whether to keep, bound, or drop it. Depends on per-dispatch usage being visible to the orchestrator, which is unverified on all three runtimes.

## Gated checkpoint — zero-obligation PRE and retest intake (2026-11-10)

**Status: blocked on telemetry; nothing is activated.** Two gate-changing items from the same workflow are specified only (historical [implementation plan, "Deferred designs"](https://github.com/chiendao1808/self_agents/blob/2f5005e7c284fbcf47c20670faed5b0fb8ff5036/.agents/plans/2026-11-10-testing-efficiency/implementation-plan.md)) and wait for a user decision:

- **REQ-008** — script-generated zero-obligation PRE without a tester dispatch.
- **REQ-009** — reduced tester intake on retest cycles.

Until the decision is recorded, `TESTING_CONTRACT.md`'s zero-obligation rule, the four-file tester intake, `validate_pre_verification_plan.py`, and `validate_subagent_dispatch.py` stay unchanged. Criteria accepted by the user at `PLAN_REVIEW` on 2026-11-10 (PQ-1, as proposed):

- **When:** after 3 workflows reach a terminal state with telemetry, or 30 days after the telemetry record lands, whichever comes first.
- **Data quality:** `elapsed_minutes` is non-null for at least 95% of attempts. The share of attempts with `null` usage is reported, not hidden. An all-`null` usage sample is acceptable (PQ-3); whether to add an OMP `tool_result` capture hook is decided at the checkpoint.
- **REQ-008 presentation:** number of zero-obligation PRE attempts, their total and median elapsed minutes, and token totals where known.
- **REQ-008 go rule:** at least 2 such attempts, median elapsed of 3 minutes or more, and every one returned `ready` with an empty manifest. Zero attempts in the sample means the recommendation is not to build it.
- **REQ-009 presentation:** number of retest attempts, their median elapsed minutes, and the share of declared intake bytes taken by the four planning artifacts.
- **REQ-009 go rule:** at least 3 retest attempts, planning artifacts at 20% or more of intake bytes, median elapsed of 5 minutes or more, and no retest that ended in a `verification_plan_gap` or context gap.
- **Source of figures:** `python .agents/scripts/tester_stage.py summary` over `<workflow_id>-evidence/dispatch-metrics.jsonl`.
- **Outcome:** the decision is recorded in runtime metadata and here, separately for REQ-008 and REQ-009. A go decision starts a new workflow with its own plan and approval; for REQ-008 that plan also decides the workflow definition version, because it changes three `state-model.md` files.
