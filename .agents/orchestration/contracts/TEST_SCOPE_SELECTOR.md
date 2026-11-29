# Impact-Aware Test Scope Selector

## Purpose

This document is the detailed source of truth for selecting the per-cycle behavioral test execution scope after a production or test-remediation delta.

The selector is an **orchestrator-owned policy capability**. It preserves deterministic verification requirements. The optional Jev semantic resolver for bounded `impact_based` ambiguity is dormant and archived in [`archived/SEMANTIC_SELECTOR_RESOLVER.md`](./archived/SEMANTIC_SELECTOR_RESOLVER.md).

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

### 1.2 Execution Policy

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

### Staged B4 authoritative mutation source (D09)

Use the exact canonical runtime state and hash with the existing draft builder. For staged B4 the settled mutation receipt pins its dispatch baseline, ordinary verified changed paths, post-settlement workspace digest and source report identity when available. A production source is the current accepted implementer parent boundary (including its settled delegated writes, never independently trusted worker index entries). Live parent/delegated writer or pending boundary blocks this adapter. A settled tester mutation belongs to the actual current TESTING entry, including failed ordinary returns with verified mutation; do not select an older retry. TEST_REMEDIATION is a testing source marker, not a new state: before any committed tester correction, use unknown/conservative scope rather than the preceding production delta. No source report pin, unsupported or interrupted mutation, and legacy missing post snapshot cannot establish complete coverage. Same-path byte drift and mismatched declared delta are refused. Historical receipts without the new versioned pin remain readable; no retroactive synthesis. Ordered mutation lineage is separate from current delta; The staged H13-02 narrow explicit static-check freshness gate is separate from this draft, and rejects unsupported or unproven reuse. No change to Jev rollout or orchestrator decision authority.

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

## 5. Selection Provenance

The canonical decision lives in `test_execution_plan.decisions` (shape defined in `TESTING_CONTRACT.md`): `case_id`, `mode: execute | reuse`, `selection_source`, `assessment_ref`, `reason`, `evidence_ref`, and `validity_assessment`. Active selection sources are `deterministic`, `risk_override`, and `fallback_conservative`; resolver-specific sources (`jev_promoted`, `jev_narrowed`, `shadow_baseline`) are defined in the archive. Link any resolver provenance through `selection_source` and `assessment_ref` only; never duplicate the complete final decision inside a semantic assessment, and never treat provenance as execution authority.

`python .agents/scripts/build_test_execution_plan.py` may draft the deterministic part of these decisions (`always` cases, `impact_paths` glob matches, explicitly evaluated triggers); the draft lists every other case in `unresolved_cases`, never excludes an unresolved case, and is not dispatchable until the orchestrator resolves it under this selector.

## 6. Remediation Cycles

Always rebuild impact assessment from the **current remediation delta**.

Do not automatically reuse the original implementation frontier or original Jev assessment.

Additional rules:

- rerun the check that exposed the repaired defect;
- invalidate reuse when the repair affects its prior evidence assumptions;
- broaden scope when review/test evidence establishes a wider blast radius;
- keep scope outside the approved verification catalog behind the normal approval path.

### 6.1 Pre-implementation phase and initial post cycle

Pre-implementation phase is outside this selector. `PRE_IMPLEMENT_TESTING` is driven by the approved `verification_plan` and `pre_test_execution_plan`; it has no implementation delta, so it builds no frontier and makes no `impact_based` or `trigger_based` selection. Jev is not invoked in `PRE_IMPLEMENT_TESTING` **by this POST impact selector**.

Evidence from that phase never enters the selector's reuse path:

- pre-implementation evidence is not reusable by `TESTING`, even when the file set is unchanged;
- `implementation_feedback` is not reusable and is never counted as `executed` or `satisfied`;
- the first post-implementation cycle fresh-runs every direct base obligation, then applies this selector (including `impact_based` and `trigger_based` selection) to the actual delta;
- later remediation cycles remain delta-based under section 6.

## 7. Tester Boundary

`tester` receives the final `test_execution_plan` and executes it.

Semantic provenance is informational for tester execution. Tester must not:

- call Jev independently;
- reinterpret semantic probabilities/outcomes;
- independently narrow or broaden the orchestrator-selected regression scope.

If execution reveals a previously unknown affected surface, tester reports that evidence to the orchestrator, which rebuilds the assessment as necessary.

## 8. Validation Requirements

Contract-level scenarios must cover at least:

```text
always case remains selected
active trigger remains selected
direct case remains selected
high-risk expansion cannot be narrowed
remediation uses remediation delta
tester lifecycle/ownership remains unchanged
PRE evidence and implementation_feedback never reused
first post-implementation cycle fresh-runs direct base obligations
```

Resolver-specific validation scenarios are archived with the resolver contract. Existing workflow lifecycle validators/smoke tests must remain green. The selector itself adds no workflow state or transition; the separate `PRE_IMPLEMENT_TESTING` state is defined by the workflow state models.

## 9. Archived semantic resolver

The optional Jev semantic resolver (`jev_judge_batch`) is dormant: the initial mode is `disabled`; shadow runs only for a recorded calibration objective with an eligible bounded frontier and never changes baseline selected/excluded scope; resolver failure falls back to this conservative selector without blocking `TESTING`. The complete resolver contract — candidate frontier, assessment wiring, three-layer decision trace, policy reducer, additive `semantic_selector` trace, rollout modes, calibration model, fallback rules, and shadow telemetry — is archived verbatim in [`archived/SEMANTIC_SELECTOR_RESOLVER.md`](./archived/SEMANTIC_SELECTOR_RESOLVER.md), together with the semantic-resolution ordering rules moved from `TESTING_CONTRACT.md`. Revive it only through that archive's calibration and rollout ladder.

For a runtime-bound B4 draft, the projection source path and hash must equal the active approved verification-plan revision, including conservative unknown-source cases. An explicitly empty changed-path array is a claim of zero delta, not omission; contradictory authoritative evidence is refused. Previously downgraded completeness is never upgraded by re-normalization. Malformed impact/trigger arrays remain unresolved, and foreign runtime symbol mappings cannot establish local consumer coverage. The deterministic builder cannot grant risk expansion, reuse or semantic narrowing authority; existing orchestrator approval and archived Jev rollout rules remain controlling.
