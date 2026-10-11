# Impact-Aware Test Scope Selector

## Purpose

This document is the detailed source of truth for selecting the per-cycle behavioral test execution scope after a production or test-remediation delta.

The selector is an **orchestrator-owned policy capability**. It preserves deterministic verification requirements and may optionally use a semantic resolver such as Jev only for bounded ambiguity inside an already verified structural candidate frontier.

Core boundary:

> Impact discovery establishes what is structurally related. Semantic resolution evaluates behavioral relevance only inside that verified relation set. Orchestrator policy decides the final execution scope.

The selector does not create workflow states, own implementation/test mutation, replace the approved `verification_plan`, or change approval boundaries.

## 1. Ownership and Decision Domains

The selector separates three domains that must not be collapsed into one model decision.

### 1.1 Impact Discovery

Owner: orchestrator, using verified repository/workflow evidence.

Impact discovery determines:

- the actual implementation/remediation delta;
- verified callers, consumers, dependencies, state/contract surfaces, and other structural relations;
- direct changed behavior/acceptance surfaces;
- material cross-cutting risk signals;
- evidence gaps and unknown relationships;
- the structural confidence/completeness of the impact picture.

Evidence may come from:

- implementation/remediation reports;
- verified changed files/symbols;
- approved behavior or acceptance references;
- repository inspection or targeted exploration;
- factual implementer impact handoff;
- prior tester/reviewer evidence.

A semantic resolver must not invent repository dependencies or compensate for missing structural discovery.

### 1.2 Semantic Resolution

Owner: optional resolver selected by orchestrator policy; initial resolver: Jev.

Semantic resolution receives only bounded candidates with verified structural relations and answers a narrower question:

> Given the supplied production delta and supplied structural relationship evidence, does the delta materially affect the behavior verified by this approved verification case?

The semantic resolver:

- may assess behavioral relevance;
- may express a strong-impact, uncertain, or low-impact signal;
- must not discover undocumented dependencies;
- must not add verification cases outside the approved catalog;
- must not decide whether a test is finally executed, reused, or excluded.

### 1.3 Execution Policy

Owner: orchestrator.

Execution policy combines:

- deterministic requirements;
- structural confidence/completeness;
- relation class;
- material risks/triggers;
- semantic assessment when available;
- rollout mode;
- reuse/freshness validity.

Only execution policy produces the canonical case decision recorded in `test_execution_plan.decisions`.

## 2. Selector Invariants

The following rules are mandatory:

1. Deterministic analysis runs before semantic resolution.
2. `always` cases are selected regardless of semantic signal.
3. Active approved triggers remain authoritative.
4. Direct changed-behavior/acceptance cases remain authoritative.
5. Broad-regression risk overrides remain authoritative.
6. A case without a verified structural relation must not enter the semantic candidate frontier.
7. Medium/low structural confidence must not be narrowed by a semantic resolver.
8. Semantic resolver unavailability must not block the workflow; fall back to the existing conservative selector.
9. The tester consumes the final `test_execution_plan` and must not independently call or reinterpret the semantic resolver.
10. The selector uses the current implementation/remediation delta, not the original change scope by default.
11. Semantic resolution must never be used to compensate for weak impact discovery.
12. Shadow mode must not change the baseline selected/excluded execution scope.
13. Scope outside the approved verification catalog still requires the normal scope-expansion approval path.

## 3. Input Normalization

Before classification, normalize the current cycle delta:

```yaml
actual_delta:
  source_change_ref: <implementation/remediation reference>
  changed_files: []
  changed_symbols: []
  behavior_refs: []
  verified_consumers: []
  verified_dependencies: []
  risk_tags: []
  structural_confidence: high | medium | low
  structural_completeness: complete | partial | unknown
  unknowns: []
```

`behavior_refs` must point to approved behavior/acceptance intent or recorded change intent. They are not permission for an implementation agent to invent behavioral claims.

`unknowns` must remain explicit. Unknown or unverifiable relationships lower structural confidence/completeness rather than being silently inferred by the semantic resolver.

## 4. Deterministic Classification

Apply deterministic classification before candidate construction:

```text
selection_policy = always
    -> SELECT

trigger_based + approved trigger active
    -> SELECT

direct acceptance/behavior intersection
    -> SELECT as direct

explicit broad-regression risk trigger
    -> SELECT / EXPAND according to existing policy

no verified structural relation
    -> EXCLUDE from semantic frontier
```

Authoritative expansion signals include verified cross-cutting risks such as:

- shared/core utility behavior;
- public contracts or schema;
- security boundaries;
- transaction/concurrency semantics;
- messaging/cache/distributed state;
- global runtime configuration;
- low-confidence blast-radius analysis;
- unexpected downstream behavior revealed by test/review evidence.

A semantic resolver cannot override these conditions.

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

Use the existing deterministic selector only.

### `shadow` — initial default

- Existing deterministic selector remains authoritative.
- Jev records hypothetical semantic/policy outcomes.
- `narrowing_eligible` candidates still execute when the baseline would execute them.
- Collect calibration evidence.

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

## 13. Remediation Cycles

Always rebuild impact assessment from the **current remediation delta**.

Do not automatically reuse the original implementation frontier or original Jev assessment.

Additional rules:

- rerun the check that exposed the repaired defect;
- invalidate reuse when the repair affects its prior evidence assumptions;
- broaden scope when review/test evidence establishes a wider blast radius;
- keep scope outside the approved verification catalog behind the normal approval path.

### 13.1 Pre-implementation phase and initial post cycle

Pre-implementation phase is outside this selector. `PRE_IMPLEMENT_TESTING` is driven by the approved `verification_plan` and `pre_test_execution_plan`; it has no implementation delta, so it builds no frontier and makes no `impact_based` or `trigger_based` selection. Jev is not invoked in `PRE_IMPLEMENT_TESTING`.

Evidence from that phase never enters the selector's reuse path:

- pre-implementation evidence is not reusable by `TESTING`, even when the file set is unchanged;
- `implementation_feedback` is not reusable and is never counted as `executed` or `satisfied`;
- the first post-implementation cycle fresh-runs every direct base obligation, then applies this selector (including `impact_based` and `trigger_based` selection) to the actual delta;
- later remediation cycles remain delta-based under section 13.

## 14. Tester Boundary

`tester` receives the final `test_execution_plan` and executes it.

Semantic provenance is informational for tester execution. Tester must not:

- call Jev independently;
- reinterpret semantic probabilities/outcomes;
- independently narrow or broaden the orchestrator-selected regression scope.

If execution reveals a previously unknown affected surface, tester reports that evidence to the orchestrator, which rebuilds the assessment/frontier as necessary.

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

## 16. Validation Requirements

Contract-level scenarios must cover at least:

```text
always case remains selected
active trigger remains selected
direct case remains selected
high-risk expansion cannot be narrowed
no verified relation never enters Jev frontier
medium/low structural confidence cannot be narrowed
semantic low-impact + shadow mode still executes baseline case
semantic low-impact + high risk is narrowing_forbidden
unexpectedly broad frontier falls back conservatively
Jev failure falls back to baseline
remediation uses remediation delta
tester lifecycle/ownership remains unchanged
pre-implementation phase excluded; no Jev in PRE_IMPLEMENT_TESTING
PRE evidence and implementation_feedback never reused
first post-implementation cycle fresh-runs direct base obligations
```

Existing workflow lifecycle validators/smoke tests must remain green. The selector itself adds no workflow state or transition; the separate `PRE_IMPLEMENT_TESTING` state is defined by the workflow state models.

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
- make active narrowing the initial default.