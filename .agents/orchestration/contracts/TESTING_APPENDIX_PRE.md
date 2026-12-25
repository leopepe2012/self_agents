# Testing Contract Appendix — PRE dispatch

**Loading condition:** `current_state` is, or the next transition enters, `PRE_IMPLEMENT_TESTING`.

Conditional part of [`TESTING_CONTRACT.md`](./TESTING_CONTRACT.md); the core stays mandatory and this appendix relaxes no core rule.

## PRE plan and scope handoff

- Build `pre_test_execution_plan` from the approved `verification_plan` and a source/test snapshot taken after valid preparation when it ran, otherwise before implementation. PRE has no `source_change_ref`, `impact_handoff`, production delta or POST impact selector.
- Run approved ordered units sequentially, one tester-owned unit per dispatch, with per-unit freshness and one aggregate per [multi-unit PRE](./RUNTIME_RECOVERY_CORRECTION.md#multi-unit-pre). A plan without units is one default unit.
- Zero obligations still need one tester attempt returning a real empty report and manifest under the approved `zero_obligation_rationale`; never fabricate a main case.
- Tester returns `base_spec_test_manifest`, `pre_test_report` and assertion traceability. The PRE profile in `tester.md` defines observations and their classification.

### Bounded PRE scope handoff (orchestrator-owned)

Before dispatch summarize every approved core `verification_mapping` entry in a compact handoff and keep the original plan `obligations` and snapshot. It is guidance, inline or as supported optional plan metadata, not a new required schema.

- **Primary behavior:** stable `PRE-O-*` or approved legacy mapping identity, all requirement/case IDs, observable Given–When–Then outcome, deterministic `expected_result`, `existing_check`, `coverage_gap`, `artifact_action` and approved spec ref. One mapping need not equal one test method or file. Missing provenance or expectation is a plan gap, not an invented target.
- **Initial targets:** only verified test/assertion paths, directly needed fixtures and public or observable interfaces. Record unresolved targets as gaps; never fabricate paths or scan a whole module by default.
- **Artifact policy:** reuse → extend → create. A new test artifact needs an approved uncovered behavior and a recorded coverage gap; calling a service, mapper or utility is no test obligation. Independently approved component contracts, defects and risks stay valid.
- **Deferred cases:** label known POST-only `impact_based`/`trigger_based` cases. Never narrow PRE with the POST selector, an implementation delta or Jev.
- **Expansion:** allow only targeted reads for an evidenced missing check, needed fixture/interface, ambiguity in an approved contract or verified dependency/risk, and record reason, evidence and target in the handoff or report. New expected behavior or verification scope goes through planner and approval, never ad-hoc tester expansion.
- **Stop** when every assigned obligation has a traceable baseline or readiness outcome, or with a named gap/blocker when evidence, environment or cumulative design budget prevents it. Budget exhaustion never silently drops a mandatory obligation.

**Completeness check:** reconcile the handoff with the full approved PRE mapping, exactly once per atomic entry, valid legacy IDs included. Scoped-runner evidence, `baseline_ready` and final `TESTING` rules do not change.

## PRE micro form

A PRE plan without `tier` is `standard`, also when it would be eligible. A plan may carry `tier: micro` with a `tier_rationale` only when all of these hold; every other plan is `standard`:

- no preparation ran: empty or absent `preparation_targets` and null `artifacts.codebase_preparation_manifest`;
- `approval.approved_scope` has 1 or 2 entries, each an exact workspace-relative file path;
- 1 to 4 core obligations, each with `artifact_action` `reuse` or `extend` (a zero-obligation plan carries no tier);
- the union of `risk_tags` over the referenced verification cases is empty.

The tier shortens the plan and report form only; routing, obligations, classification, manifest, completeness check, `baseline_ready` and stage-clock SLO are unchanged.

- **Before claiming it** the orchestrator writes `<workflow_id>-evidence/verification-plan.normalized.json`: `source {path, sha256}` of the approved Markdown plan plus its `verification_plan` object with `cases[] {id, risk_tags}`. `python .agents/scripts/tester_stage.py open` rechecks every condition and rejects an ineligible claim with reason codes.
- **Minimal plan:** the normal shape plus `tier` and `tier_rationale`. The scope handoff may stay inline in the obligations; empty `existing_checks[]` and `constraints[]` may be omitted.
- **Minimal report:** `context_preflight`, then `pre_test_report` with `status`, the dispatched `cycle_token`, the three references and exactly one `observations` entry per manifest entry, covering every obligation once. Empty `artifact_changes[]` and `blockers[]` may be omitted; the manifest keeps its full shape.
- **One-way escalation:** a needed `create`, a blocker, a plan gap or any need beyond this form returns through the existing PRE events, and the orchestrator redispatches under `tier: standard`.
