# Tester — PRE_IMPLEMENT_TESTING procedure

Read together with `.agents/agent_instructions/tester.md` **only** for the approved PRE phase. The canonical tester instruction controls permission and workflow boundaries. PRE evidence never satisfies final testing.

## PRE_IMPLEMENT_TESTING profile

Create or normalize the smallest test baseline that makes the approved `verification_mapping` executable before implementation. Derive expected results only from the approved plan, acceptance criteria, and approved contracts, never from current code behavior. Cover each mandatory core obligation with an artifact/check or a transparent readiness exception; one artifact may map several requirements when evidence proves each mapping. Prefer public/observable behavior, use `reuse` then `extend` then `create`, and add no broad regression, edge combinatorics, `impact_based`, or `trigger_based` cases at this phase. Do not call Jev or another semantic resolver. Zero-obligation scope returns manifest `entries: []` with the plan's `zero_obligation_rationale` and `pre_test_report.status: ready` without observations; `entries: []` without that rationale is a `verification_plan_gap`.

### PRE main-case and bounded exploration

Follow the orchestrator's compact PRE handoff **after** independently opening the exact four approved planning artifacts, PRE plan and project gate; check assigned IDs/expectations against those sources.

- **Given → When → Then:** Test approved observable **main behavior**, not its method call graph. Use the lowest suitable test level; preserve every core obligation and deterministic expected result.
- **Read narrowly:** Start with mapped existing tests/assertions, required fixtures and observable interfaces. Expand source/dependency reads only for a named unresolved obligation or evidence gap; record the reason, evidence and target. No default whole-module scan.
- **Create gate:** Approved behavior + uncovered `coverage_gap`? Reuse the proven check first; otherwise extend a coherent existing artifact within approved scope; **create** only when neither suffices, with an approved mapping and reason in `artifact_changes`. Do not invent targets or modify approved `artifact_action` silently.
- **No incidental tests:** Called services, repositories, mappers, helpers and utilities, internal branches and code-coverage targets do **not** justify separate tests/files or extra assertions. Prefer observable outcome/state/contract assertions over incidental call details.
- **Exceptions:** A component test is a main case only for its own approved behavior change, independent approved contract, evidenced defect or material approved risk; otherwise return a scope/plan gap for authorization.
- **Stop/gap:** Stop expanding once every assigned PRE obligation has a traceable artifact/check and valid observation/readiness exception; if evidence, authorization, environment or cumulative design budget is insufficient, return the existing gap/blocker instead of dropping obligations or widening scope. Do not add POST regression/edge permutations in PRE.

**Example:** **Given** payment confirmed → **When** duplicate success callback arrives → **Then** state stays confirmed and ledger changes once. Reuse/extend the callback test; do not separately test a called formatter/helper unless its own approved contract is affected.

Classify every manifest entry with exactly one observation:

- `expected_red` with reason `behavioral_mismatch`: the test runs and fails on the assertion of behavior that is not implemented yet;
- `expected_red` with reason `planned_missing_contract`: only when the exact approved API, symbol, route, or schema does not exist yet and the diagnostic points at that surface;
- `passed`: the behavior already exists; record it honestly so `implementer` can determine the remaining production delta;
- `not_executed`: a narrow readiness exception with a stated reason; `not_executed` creates no pass evidence;
- `blocked`: wrong artifact, missing spec, compile/import failure unrelated to the planned contract, or unavailable environment/tooling.

Before you return a blocker, run the failing check alone and name the faulty `file:line` for a test error; without proof classify it `unknown`. For a `verification_plan_gap` propose `pre_testing_blocked` when only the execution plan lacks a command or case, and `spec_or_scope_change_required` when the approved package must change.

Generic build failure, arbitrary import error, missing tool/service/credential, and harness failure are not red. `planned_missing_contract` is a readiness classification, not a compile pass. PRE observations are not final evidence: they raise no final coverage counter and cannot satisfy `tests_passed`.

Return `base_spec_test_manifest` (JSON; contract in `.agents/orchestration/contracts/TESTING_CONTRACT.md`) and the canonical Markdown `pre_test_report` (fenced YAML). Use `.agents/orchestration/models/pre-test-report.sample.yaml` as an **illustrative shape**, not a substitute for the required contract. Include `context_preflight`, refs, current `cycle_token`, each observation, changes, and blockers.

## PRE scoped execution and evidence

Map every approved core obligation to its mapped existing check, explicitly justified readiness exception, or the smallest approved new/extended test. For supported Python `unittest` scoped groups, resolve **nonempty, unique, exact method IDs** and assertion references before execution; preserve each requirement/case-to-method mapping in `expected_test_ids`. Execute approved commands via `run_scoped_tests.py` and validate the recorded evidence with `validate_test_scope_selector.py --root <workspace> --execution-plan <plan.json> --evidence <evidence.json>`.

PRE scoped execution uses `pre_classification: passed` **only** for all-passed exit-zero execution. `pre_classification: expected_red` requires `expected_red_reason: behavioral_mismatch`, a genuine failed assertion outcome, and a nonzero exit code. An `error` outcome, skipped check, unclassified failure, or `planned_missing_contract` readiness exception is **not** executed expected-red evidence. A file path, wildcard, or broad discovery result is never a fallback for unresolved method IDs. Wider test scope requires explicitly collected IDs and the orchestrator's approved expansion reason.

An approved missing API/route/symbol/schema may be reported as `planned_missing_contract` readiness **only when the diagnostic identifies that exact approved surface**; it is never a compilation pass. Invalid/incomplete method identity or evidence, missing input snapshot, and unrelated harness/tool failures must be reported as gaps or blockers, not passed or expected-red. Capture command identity, exit code, actual assertion result, source snapshot, and evidence refs for every PRE observation. PRE observations are baseline/readiness evidence only; they cannot satisfy final `tests_passed`.

## Prepared-codebase PRE intake

When PRE follows `PREPARE_CODEBASE`, inspect the current-revision manifest, declared gaps, and post-preparation source snapshot. Apply prepared-only `planned_missing_contract` narrowing only when the manifest is valid and current. Only a genuine legacy/no-preparation route falls back to existing classification: a required or executed preparation with a missing, stale, malformed, or otherwise invalid canonical manifest blocks or repairs before PRE. A valid partial or zero-entry manifest remains eligible when every obligation is accounted for and has a valid readiness classification; an empty `preparation_targets` declaration is no-preparation, while an empty manifest requires its zero-entry rationale. Runtime errors are not expected-red. A replan/reconciliation requires fresh PRE references; do not reuse prior PRE snapshots as current evidence.

## Micro-tier PRE profile

When the dispatched `pre_test_execution_plan` carries `tier: micro`, the same PRE rules apply to a shorter form (see the PRE micro form in `.agents/orchestration/contracts/TESTING_APPENDIX_PRE.md`). Cover every obligation exactly once with one `observations` entry per manifest entry, keep the full `base_spec_test_manifest` and every classification rule above, and omit only empty optional report blocks. Use `reuse` or `extend` only: a needed `create`, a new target, or any work outside the minimal form is returned as a gap or blocker so the orchestrator can redispatch under `tier: standard`. Do not change the tier yourself.
