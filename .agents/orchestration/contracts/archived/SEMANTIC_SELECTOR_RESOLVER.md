# Archived: Semantic Resolver Contract (Jev)

**Status (2026-10-24): dormant.** The initial operational mode is `disabled`. This archive is the single canonical home of the optional Jev semantic-resolver contract, moved verbatim out of `TEST_SCOPE_SELECTOR.md` and the `Semantic Impact Resolution` section of `TESTING_CONTRACT.md`. The active policy remains the deterministic selector in [`../TEST_SCOPE_SELECTOR.md`](../TEST_SCOPE_SELECTOR.md); a `semantic_selector` trace in a `test_execution_plan` is provenance only, and `validate_test_scope_selector.py` checks this archive for the resolver markers below.

Revival conditions: a recorded calibration objective with an eligible bounded frontier, shadow-mode evidence collected under §15, and the rollout ladder of §10 — never an implicit fallback from `disabled`, and never a change to baseline selected/excluded scope. Resolver failure always falls back to the conservative selector without blocking `TESTING`.

## Semantic Impact Resolution (moved from TESTING_CONTRACT.md)

The orchestrator may use the shared impact-aware selector policy in
[`TEST_SCOPE_SELECTOR.md`](../TEST_SCOPE_SELECTOR.md) to resolve bounded semantic
ambiguity among `impact_based` verification cases. The selector is an
orchestration capability; Jev is an optional semantic resolver inside it and
never owns final test-scope decisions.

Preserve this ordering before every tester dispatch:

1. normalize the current implementation/remediation delta;
2. establish verified structural relations and assess structural confidence/completeness;
3. apply `always`, active-trigger, direct-behavior, and broad-regression risk rules;
4. exclude cases with no verified structural relation from semantic resolution;
5. build a bounded semantic candidate frontier only from remaining ambiguous `impact_based` cases;
6. treat an unexpectedly broad frontier as an impact-discovery confidence problem and use the conservative/expanded path rather than asking the resolver to filter a large catalog;
7. optionally run the semantic resolver;
8. reduce semantic results through orchestrator policy;
9. validate reuse/freshness requirements;
10. persist the final `test_execution_plan` and dispatch `tester`.

The initial operational mode is `disabled`. When the frontier is non-empty,
bounded, structurally evidenced, and eligible for semantic assessment, use the
registered `jev_judge_batch` tool when available rather than issuing independent
single-case calls. Build one shared state from the current delta, approved
behavior references, verified structural relations, material risk signals, and
explicit unknowns. Add one `noul` question per candidate keyed by its stable case
ID (or another stable assessment key linked back to the case). Each question asks
only whether the supplied delta materially affects the behavior verified by that
case using the supplied structural evidence; it must explicitly forbid inference
of undocumented dependencies.

Do not invoke Jev when the frontier is empty, structurally insufficient, or
already forced down a deterministic/risk fallback path. Validate the complete
batch before the SDK/network call. Preserve the returned judgment under the
matching assessment/case identity, then derive the normalized semantic and
policy outcomes defined by `TEST_SCOPE_SELECTOR.md`.

If `jev_judge_batch` is unavailable, authentication/configuration is missing, the
request times out, the response is malformed/incomplete, or another resolver
failure occurs, record `semantic_selector.fallback_reason` and continue with the
existing conservative selector. Resolver failure alone must not block `TESTING`.

In `shadow` mode, first compute the normal baseline selected/excluded scope and
keep that scope authoritative. Jev may populate semantic and hypothetical policy
provenance, including `narrowing_eligible`, but no shadow assessment may remove a
case the baseline would execute or bypass a deterministic selection.

`impact_assessment.confidence` is structural confidence: it describes confidence
in the verified blast-radius evidence, not confidence in a Jev judgment. Preserve
structural completeness/unknowns separately. A semantic result is recorded as an
advisory outcome (`strong_impact`, `uncertain`, or `low_impact`) and must not be
interpreted directly as permission to execute or exclude a case.

For semantic candidates, keep three decision layers distinct:

- **semantic outcome** — resolver signal only;
- **policy outcome** — orchestrator assessment such as `must_select`,
  `conservative_select`, `narrowing_eligible`, `narrowing_forbidden`,
  `more_evidence_required`, or `expanded_scope_required`;
- **final decision** — the canonical `execute`/`reuse` decision in the existing
  `test_execution_plan.decisions` entry, linked to semantic provenance through
  `assessment_ref` when applicable.

Shadow is available only for a recorded calibration objective with an eligible bounded frontier; it does not run by default. During shadow calibration, semantic resolution may record hypothetical
`narrowing_eligible` outcomes, but it must not remove a case that the current
baseline selector would execute. Medium/low structural confidence, incomplete
candidate evidence, resolver failure, an unexpectedly broad frontier, or a
cross-cutting risk override disables semantic narrowing for that cycle and falls
back to the existing conservative selector.

The semantic resolver must not infer repository dependencies, add verification
cases outside approved scope, override deterministic gates, or be called by
`tester`. If testing reveals an unexpected affected surface, return that evidence
to the orchestrator for a fresh impact assessment.

## 1.2 Semantic Resolution (moved from TEST_SCOPE_SELECTOR.md)

Owner: optional resolver selected by orchestrator policy; initial resolver: Jev.

Semantic resolution receives only bounded candidates with verified structural relations and answers a narrower question:

> Given the supplied production delta and supplied structural relationship evidence, does the delta materially affect the behavior verified by this approved verification case?

The semantic resolver:

- may assess behavioral relevance;
- may express a strong-impact, uncertain, or low-impact signal;
- must not discover undocumented dependencies;
- must not add verification cases outside the approved catalog;
- must not decide whether a test is finally executed, reused, or excluded.

## 5. Semantic Candidate Frontier

Only `impact_based` verification cases may enter the frontier, and only when all conditions hold:

```text
approved verification case
+
verified structural relation exists
+
not already direct/mandatory/trigger/risk selected
+
semantic relevance remains ambiguous
```

Each candidate must preserve its structural provenance:

```yaml
candidate:
  case_id: VP-002
  structural_relation:
    type: consumer | dependency | shared_state | contract_surface | other_verified_relation
    source: <changed or affected surface>
    target: <related verification surface/consumer>
    evidence_refs: []
  frontier_reason: semantic_relevance_unclear
  structural_assessment:
    confidence: high | medium | low
    completeness: complete | partial | unknown
    unknowns: []
```

### 5.1 Initial Relation Taxonomy

Keep the first taxonomy deliberately small:

- `consumer`
- `dependency`
- `shared_state`
- `contract_surface`
- `other_verified_relation`

Do not expand the taxonomy merely for naming precision. Add a class only when it materially changes policy or calibration analysis.

### 5.2 Frontier Quality Guard

The frontier must remain bounded, structurally justified, and semantically ambiguous.

An unexpectedly broad frontier is treated as an **impact-discovery confidence problem**, not an opportunity to ask Jev to filter a large test catalog.

Conceptual trace:

```yaml
frontier:
  status: bounded | unexpectedly_broad
  catalog_case_count: <count>
  candidate_count: <count>
  evidenced_candidate_count: <count>
```

Do not hard-code a numeric candidate threshold in the initial rollout. Evaluate breadth relative to:

- actual delta size/nature;
- number and specificity of verified structural relationships;
- verification catalog size;
- cross-cutting risk evidence.

When the frontier is unexpectedly broad:

```text
semantic narrowing disabled
    -> record fallback reason
    -> conservative / expanded selector path
```

## 6. Semantic Assessment Contract

Initial resolver: Jev using `noul`.

Conceptual question:

```text
Does the supplied production delta materially affect the behavior verified by
this verification case, using only the supplied structural relationship evidence?
Do not infer undocumented dependencies.
```

One shared state may be evaluated against several independent candidate questions.

The raw result is preserved for audit. The orchestrator may normalize it into one of these semantic outcomes:

```text
strong_impact
uncertain
low_impact
```

Do **not** invent a separate numeric semantic confidence if the resolver does not provide one. Structural confidence and semantic outcome are independent concepts:

- structural confidence answers whether the supplied impact graph is reliable/complete;
- semantic outcome answers whether the verified relation is behaviorally relevant to the case.

## 7. Three-Layer Decision Trace

Every semantic candidate has three distinct decision layers.

### 7.1 Semantic Outcome

Resolver-owned signal only:

```yaml
semantic_assessment:
  primitive: noul
  raw_result: <resolver result>
  outcome: strong_impact | uncertain | low_impact
```

This layer must not contain workflow execution decisions.

### 7.2 Policy Outcome

Orchestrator evaluates structural evidence, risk, relation class, semantic result, and selector guards.

Initial policy outcomes:

```text
must_select
conservative_select
narrowing_eligible
narrowing_forbidden
more_evidence_required
expanded_scope_required
```

Example:

```yaml
policy_assessment:
  candidate_class: consumer
  outcome: narrowing_eligible
  reasons:
    - structural_confidence_high
    - no_risk_override
    - semantic_low_impact
```

`narrowing_eligible` means policy allows a future rollout mode to narrow; it does not itself exclude the case.

### 7.3 Final Decision

The canonical execution decision remains in `test_execution_plan.decisions`:

```yaml
decisions:
  - case_id: VP-002
    mode: execute | reuse
    selection_source: shadow_baseline
    assessment_ref: JIA-001
    reason: <execution-policy reason>
    evidence_ref: null
    validity_assessment: <freshness/reuse assessment>
```

Do not duplicate the complete final decision inside the semantic assessment. Link it through `assessment_ref`.

Suggested selection sources:

```text
deterministic
risk_override
jev_promoted
jev_narrowed
shadow_baseline
fallback_conservative
```

`jev_narrowed` must not be an active exclusion source during shadow mode.

## 8. Policy Reducer

Baseline reducer behavior:

| Structural state | Semantic outcome | Risk | Policy result |
| --- | --- | --- | --- |
| direct | any | any | `must_select` |
| high confidence | `strong_impact` | low/normal | `must_select` |
| high confidence | `uncertain` | any | `conservative_select` |
| high confidence | `low_impact` | low/normal | `narrowing_eligible` |
| high confidence | `low_impact` | cross-cutting | `narrowing_forbidden` |
| medium/low confidence | any | any | `narrowing_forbidden` or `more_evidence_required` |
| unknown/incomplete | any | any | fallback / explorer / expanded |

Deterministic direct evidence always wins over semantic conflict.

## 9. Additive `test_execution_plan` Trace

Keep the existing top-level artifact and canonical `decisions` array. Existing `impact_assessment.confidence` is retained for compatibility and is explicitly defined as **structural confidence**.

Recommended additive shape:

```yaml
test_execution_plan:
  ...

  impact_assessment:
    changed_targets: []
    direct_surfaces: []
    affected_consumers: []
    risk_tags: []
    confidence: high | medium | low   # structural confidence; existing key retained
    structural_completeness: complete | partial | unknown
    structural_unknowns: []

    semantic_selector:
      mode: disabled | shadow | assist | active_narrowing
      resolver: jev

      frontier:
        status: bounded | unexpectedly_broad
        catalog_case_count: 0
        candidate_count: 0
        evidenced_candidate_count: 0
        candidates:
          - case_id: VP-002
            structural_relation:
              type: consumer
              source: PaymentService.confirmPayment
              target: PaymentCallbackHandler
              evidence_refs:
                - impact-evidence-01
            frontier_reason: semantic_relevance_unclear
            structural_assessment:
              confidence: high
              completeness: complete
              unknowns: []
            assessment_ref: JIA-001

      assessments:
        - id: JIA-001
          case_id: VP-002
          primitive: noul
          raw_result: <resolver result>
          semantic_outcome: low_impact
          policy_assessment:
            candidate_class: consumer
            outcome: narrowing_eligible
            reasons:
              - structural_confidence_high
              - no_risk_override
              - semantic_low_impact

      fallback_reason: null

  decisions:
    - case_id: VP-002
      mode: execute
      selection_source: shadow_baseline
      assessment_ref: JIA-001
      reason: shadow mode does not permit semantic narrowing
      evidence_ref: null
      validity_assessment: current execution required
```

The semantic trace is additive. It does not require a new workflow state or runtime-schema version bump for the initial rollout.

## 10. Rollout Modes

### `disabled`

Use the existing deterministic selector only. This is the pilot default.

### `shadow` — calibration only

- Existing deterministic selector remains authoritative.
- Jev records hypothetical semantic/policy outcomes.
- `narrowing_eligible` candidates still execute when the baseline would execute them.
- Collect calibration evidence.
- Use shadow only for a recorded calibration objective and an eligible bounded frontier. It does not run as an implicit fallback from `disabled`.

### `assist`

Jev may:

- promote a semantically relevant candidate;
- surface uncertainty;
- recommend conservative selection;
- request better structural evidence.

It still cannot narrow a case the baseline selector would execute.

### `active_narrowing`

Not part of the first implementation. Enable only after shadow/assist calibration and explicit policy review.

## 11. Calibration Model

Do not activate narrowing from one global probability threshold.

Shadow data must preserve enough dimensions to calibrate by:

```text
relation class
×
risk class/tags
×
structural confidence/completeness
×
semantic outcome
```

Example future policy direction:

```text
consumer + low risk + high structural confidence
    -> potentially eligible after calibration

shared_state
    -> may remain assist/shadow longer

transaction/concurrency/security/public-contract risk
    -> narrowing forbidden initially
```

The initial rollout collects evidence; it does not hard-code class thresholds.

## 12. Fallback Rules

Disable semantic narrowing for the current cycle when any of these hold:

```text
resolver unavailable
required credential unavailable
resolver timeout/service error
malformed resolver response
candidate input incomplete
structural confidence below policy requirement
frontier unexpectedly broad
cross-cutting risk override present
semantic result conflicts with deterministic direct evidence
```

Fallback is the existing conservative orchestrator selector.

Resolver unavailability alone must not transition the workflow to `BLOCKED`.

## 15. Shadow Calibration Telemetry

Shadow rollout must produce calibration-ready evidence without introducing a new workflow state, runtime schema version, or tester-owned semantic report.

### 15.1 Correlation Keys

Join existing workflow artifacts using stable identifiers already available in the execution context:

```text
workflow_id
+
source_change_ref
+
case_id
+
assessment_ref (semantic candidates only)
```

`assessment_ref` links a semantic candidate to the canonical final decision. `source_change_ref` separates implementation/remediation cycles so a later remediation assessment is not accidentally compared with the original implementation frontier.

### 15.2 Selection-Time Signals

`test_execution_plan.impact_assessment.semantic_selector` provides the selector-side calibration inputs:

- frontier status and candidate counts;
- relation type and frontier reason;
- structural confidence/completeness and explicit unknowns;
- raw resolver result and normalized semantic outcome;
- policy outcome and reasons;
- fallback reason when semantic resolution is unavailable or disallowed;
- canonical final decision provenance through `selection_source` and `assessment_ref`.

Do not duplicate this trace into `test_report`.

### 15.3 Outcome-Time Signals

Use existing downstream artifacts instead:

- `test_report.case_results` for executed/reused result and evidence;
- `test_report.failures` for evidence-based failure classification;
- review/re-review output for regressions or affected surfaces discovered after testing.

A semantic low-impact result is **not** a false-negative signal merely because execution was blocked or a test artifact/environment failed. Treat it as a meaningful semantic false-negative proxy only when later evidence materially contradicts the low-impact judgment, for example:

- the corresponding selected case fails with `classification: production_code` for the behavior being assessed; or
- code review/re-review establishes a related regression/affected surface that the semantic assessment considered low-impact.

When review evidence cannot be mapped reliably to a candidate relation/behavior, keep it as an unmapped cycle-level signal rather than fabricating a case-level association.

### 15.4 Derived Calibration Record

Calibration tooling or manual review may derive a record such as:

```yaml
shadow_evaluation:
  workflow_id: <workflow instance>
  source_change_ref: <implementation/remediation reference>
  case_id: VP-002
  assessment_ref: JIA-001

  relation_type: consumer
  structural_confidence: high
  structural_completeness: complete

  semantic_outcome: low_impact
  policy_outcome: narrowing_eligible

  baseline_decision:
    mode: execute
    selection_source: shadow_baseline

  execution_result: passed | failed | blocked | not_executed
  failure_classification: production_code | test_artifact | environment_or_tooling | verification_plan_gap | unknown | null

  review_signal: none | related_finding | unmapped_finding | not_available
  fallback_reason: null
```

This is a **derived calibration view**, not a required persisted runtime artifact and not a completion gate.

### 15.5 Initial Metrics

Shadow evaluation should be able to aggregate at least:

```text
frontier size and candidate/catalog ratio
candidate distribution by relation type
semantic outcome distribution
policy outcome distribution
resolver fallback rate
baseline-vs-semantic disagreement rate
production-failure contradiction rate for low-impact assessments
mapped review-finding contradiction rate
```

Do not convert these observations into one global narrowing threshold. Calibration remains relation/risk/structural-confidence aware.

### 15.6 Manual Shadow Scenarios

Before considering `assist`, exercise at least:

```text
small localized bug fix
quick bounded update
verified consumer change
shared/core utility change
small review remediation
transaction/concurrency-sensitive change
resolver unavailable/failing
unexpectedly broad frontier
```

For each scenario compare:

```text
baseline selector scope
vs
Jev semantic/policy recommendation
vs
actual test outcome
vs
review/re-review findings
```

Only after this evidence is reviewed should rollout policy move beyond `shadow`.

## 16. Resolver Validation Scenarios (moved from TEST_SCOPE_SELECTOR.md)

Contract-level scenarios for the resolver must cover at least:

```text
no verified relation never enters Jev frontier
medium/low structural confidence cannot be narrowed
semantic low-impact + shadow mode still executes baseline case
semantic low-impact + high risk is narrowing_forbidden
unexpectedly broad frontier falls back conservatively
Jev failure falls back to baseline
pre-implementation phase excluded from impact selection; independent PRE partition advisory is a different policy domain
```

## 17. MVP Non-Goals

The first selector rollout must not:

- make Jev a model role;
- add a workflow state for semantic assessment;
- transfer scope ownership to tester;
- let Jev discover repository dependencies;
- let Jev add verification cases outside approved scope;
- let Jev override deterministic broad-regression risks;
- invent resolver confidence not returned by the resolver;
- hard-code a global skip threshold;
- hard-code a candidate-count frontier threshold;
- block workflow completion solely because Jev is unavailable;
- bump runtime schema solely for additive selector trace;
- make active narrowing the initial default;
- make shadow the default instead of deterministic `disabled` selection.
