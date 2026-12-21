# Testing Contract Appendix — PRE dispatch

**Loading condition:** `current_state` is, or the next transition enters, `PRE_IMPLEMENT_TESTING`.

Conditional part of [`TESTING_CONTRACT.md`](./TESTING_CONTRACT.md), continuing its "PRE dispatch and report" section. The core stays mandatory; this appendix relaxes no core rule.

## PRE plan and scope handoff

Build `pre_test_execution_plan` from the approved `verification_plan` and a source/test snapshot taken after valid preparation when preparation ran, otherwise before implementation. This phase has no `source_change_ref`, `impact_handoff`, production delta, or POST impact semantic selector. Only a valid current-revision preparation manifest narrows `planned_missing_contract` to declared, accounted-for gaps; legacy/no-preparation paths keep the existing readiness rule. The active path runs the approved ordered units sequentially, one tester-owned unit per dispatch, with per-unit freshness and one aggregate as defined in [multi-unit PRE](./RUNTIME_RECOVERY_CORRECTION.md#multi-unit-pre); a plan without units is one default unit. Zero PRE obligations still return a real empty `pre_test_report` and `base_spec_test_manifest` from one tester attempt. Partitioned PRE remains dormant tooling governed by [`PRE_TEST_PARTITIONER.md`](./PRE_TEST_PARTITIONER.md), and neither a partition candidate, partial worker result, nor guard success authorizes `baseline_ready`. Tester returns `base_spec_test_manifest`, `pre_test_report`, and assertion traceability under the PRE profile in `tester.md`, which defines the observation set and classification rules.

#### Bounded PRE scope handoff (orchestrator-owned)

Before dispatch, summarize **every approved core** `verification_mapping` entry in a compact PRE handoff; preserve the original `pre_test_execution_plan.obligations` and source/test snapshot. This is dispatch guidance, not a new required runtime schema: include it inline, or as optional additive plan metadata only when supported.

- **Primary behavior:** retain stable `PRE-O-*` / approved legacy mapping identity, all requirement/case IDs, observable Given–When–Then outcome, deterministic `expected_result`, `existing_check`, `coverage_gap`, `artifact_action`, and approved spec reference. One mapping need not equal one test method/file. Missing provenance or expectation is a plan gap, not an invented target.
- **Initial targets:** reference only verified existing test/assertion paths, directly needed fixtures and public/observable interfaces; record unresolved targets as gaps, never fabricate paths or scan the whole module by default.
- **Artifact policy:** reuse → extend → create; a new test artifact needs an approved uncovered behavior and recorded coverage gap. Calling an existing service/mapper/utility is not itself a test obligation. Independently approved component contracts/defects/risks remain valid.
- **Deferred cases:** label POST-only `impact_based`/`trigger_based` cases as deferred (when known); do not use the POST impact selector, implementation delta or Jev to narrow PRE.
- **Expansion:** permit only targeted additional reads for an evidenced missing check, needed fixture/interface, approved contract ambiguity or verified dependency/risk; record reason, evidence and target in the handoff/report. New expected behavior or verification scope follows existing planner/approval routing, never ad-hoc tester expansion.
- **Stop/effort:** stop when all assigned approved obligations have traceable baseline evidence/readiness outcomes, or return a named gap/blocker when evidence, environment or the cumulative design budget prevents completion. Budget exhaustion never silently drops a mandatory obligation.

**Completeness check:** reconcile the handoff against the full approved PRE mapping (exactly once per atomic entry, including valid legacy IDs). For `obligations: []`, require the approved `zero_obligation_rationale`; do not fabricate a main case. This policy does not change scoped-runner evidence, `baseline_ready` semantics or final `TESTING`.

## PRE micro form

A PRE plan may carry `tier: micro` with a `tier_rationale` only under the deterministic PRE tier rule in the core's "Micro-tier testing cycle" section. The tier shortens the plan and report form only: routing, obligations, observation classification, the manifest, the completeness check above, `baseline_ready` semantics, and the stage-clock SLO are unchanged.

- **Before claiming it:** the orchestrator writes the verification-plan projection `<workflow_id>-evidence/verification-plan.normalized.json` (`source {path, sha256}` of the approved Markdown plan plus its `verification_plan` object with `cases[] {id, risk_tags}`), so the risk-tag condition can be evaluated from data. `python .agents/scripts/tester_stage.py open` re-checks every condition and rejects an ineligible claim with its reason codes; a plan without `tier` is `standard`.
- **Minimal plan:** the existing `pre_test_execution_plan` shape plus `tier` and `tier_rationale`, with 1 to 4 `obligations` whose `artifact_action` is `reuse` or `extend`. The bounded scope handoff may stay inline in those obligations; empty `existing_checks[]` and `constraints[]` may be omitted.
- **Minimal report:** `context_preflight`, then `pre_test_report` with `status`, the dispatched `cycle_token`, the three references, and exactly one `observations` entry per manifest entry, covering every obligation exactly once; empty `artifact_changes[]` and `blockers[]` may be omitted. `base_spec_test_manifest` keeps its full shape.
- **One-way escalation:** a needed `create` action, a blocker, a plan gap, or any need outside the minimal form returns through the existing PRE events, and the orchestrator redispatches under `tier: standard`. A tier never drops an obligation or weakens a guard.
