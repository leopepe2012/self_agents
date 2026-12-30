# Impact-Aware Test Scope Selector

The orchestrator uses this policy to select each final `TESTING` scope after a production or test-remediation delta. It adds no workflow state, owns no production or test mutation, and changes neither the approved `verification_plan` nor any approval boundary.

> Impact discovery establishes what is structurally related. Semantic resolution evaluates behavioral relevance only inside that verified relation set. Orchestrator policy decides the final execution scope.

## 1. Discover impact

Use verified evidence: implementation/remediation report, changed files/symbols, approved behavior refs, repository inspection or targeted exploration, factual implementer `impact_handoff`, prior tester/reviewer evidence. Establish the actual delta, its callers, consumers, dependencies and state/contract surfaces, direct behavior/acceptance surfaces, cross-cutting risks, unknown relationships and confidence:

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

- Use only the settled current implementation or remediation delta from core finalization, never an older retry, an independent worker index or a provisional or unsettled return.
- `behavior_refs` point to approved behavior/acceptance or recorded change intent; an implementation agent may not invent them.
- Keep `unknowns` explicit. An unverifiable relationship lowers confidence or completeness; nothing infers it silently. Missing evidence requires conservative selection.
- An explicitly empty changed-path array claims zero delta; it is not an omission. Contradictory authoritative evidence is refused. Re-normalization never upgrades downgraded completeness. Malformed impact/trigger arrays stay unresolved, and foreign runtime symbol mappings prove no local consumer coverage.

## 2. Classify deterministically

Deterministic analysis runs before any semantic resolution:

```text
selection_policy = always                -> SELECT
trigger_based + approved trigger active  -> SELECT
direct acceptance/behavior intersection  -> SELECT as direct
explicit broad-regression risk trigger   -> SELECT / EXPAND per existing policy
no verified structural relation          -> EXCLUDE from semantic frontier
```

Expansion signals: shared/core utility behavior, public contracts or schema, security boundaries, transaction/concurrency semantics, messaging/cache/distributed state, global runtime configuration, low-confidence blast radius, and unexpected downstream behavior seen in test/review evidence.

- These selections and risk overrides hold regardless of any semantic signal.
- A semantic resolver may never invent dependencies, compensate for weak impact discovery, admit a case without a verified relation, or narrow a case at medium/low structural confidence.
- Final policy combines deterministic requirements, confidence/completeness, relation class, risks/triggers, semantic assessment when available and rollout mode. Only that policy yields the canonical decision.
- Scope outside the approved verification catalog needs the normal scope-expansion approval.

## 3. Record provenance

`test_execution_plan.decisions` (shape in `TESTING_CONTRACT.md`) is canonical: `case_id`, `mode: execute`, `selection_source`, `assessment_ref`, `reason`. Active sources are `deterministic`, `risk_override` and `fallback_conservative`. Link resolver provenance only through `selection_source` and `assessment_ref`; never copy the final decision into a semantic assessment or treat provenance as execution authority.

The offline analyzer `python .agents/scripts/test_scope_shadow.py` is advisory and selects nothing. It reads only the exact ref and digest a delivered cycle recorded: a missing or since overwritten source makes that cycle `not_evaluable`, never a pass, and no comparison bridges the gap.

`python .agents/scripts/build_test_execution_plan.py`, fed from the approved verification plan, may draft `always` cases, `impact_paths` glob matches and evaluated triggers. It lists every other case in `unresolved_cases` and never excludes one. The draft is not dispatchable until the orchestrator resolves it here. It cannot authorize risk expansion or semantic narrowing, or reconstruct a mutation receipt.

## 4. PRE and first final cycle

- `PRE_IMPLEMENT_TESTING` is outside this selector: it follows the approved `verification_plan` and `pre_test_execution_plan`, has no delta, builds no frontier, makes no `impact_based`/`trigger_based` selection and never invokes Jev here.
- PRE evidence is never reusable by `TESTING`, even when the file set is unchanged. `implementation_feedback` is never reusable or counted as `executed` or `satisfied`.
- The first post-implementation cycle runs every direct base obligation, then applies this selector to the actual delta.

## 5. Remediation cycles

- Always rebuild impact assessment from the current remediation delta, not the original frontier or Jev assessment.
- The selected set includes the check that exposed the repaired defect. A repair round runs the failed cases first, stops if one still fails, and otherwise runs each other selected case once on the final code; the order never changes the selection ([failure isolation and repair rounds](./TESTING_CONTRACT.md#failure-isolation-and-repair-rounds)).
- Broaden scope when review/test evidence shows a wider blast radius, within the approval rule above.

## 6. Tester boundary

`tester` executes the final `test_execution_plan`. It never calls Jev, reinterprets semantic probabilities or outcomes, or narrows or broadens the selected scope. It reports a newly found affected surface to the orchestrator, which reassesses.

## 7. Archived semantic resolver

The optional Jev resolver (`jev_judge_batch`) stays `disabled`. Shadow runs only for a recorded calibration objective with an eligible bounded frontier and never changes the baseline scope. Resolver failure or absence falls back to this conservative selector without blocking `TESTING`. The full contract, including the `jev_promoted`, `jev_narrowed` and `shadow_baseline` sources, is in [`archived/SEMANTIC_SELECTOR_RESOLVER.md`](./archived/SEMANTIC_SELECTOR_RESOLVER.md); revive it only through that archive's calibration and rollout ladder.

## 8. Changing this policy

Validation scenarios must still cover: always, active-trigger and direct cases stay selected; high-risk expansion cannot be narrowed; remediation uses its own delta; tester ownership is unchanged; PRE evidence and `implementation_feedback` are never reused; the first post-implementation cycle runs direct obligations. Keep workflow lifecycle validators and smoke tests green.
