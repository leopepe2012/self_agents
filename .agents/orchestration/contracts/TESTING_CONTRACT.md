# Workflow Testing Contract

Archived copies are never active guidance or validator input. Load an appendix only when its loading condition holds: [`TESTING_APPENDIX_PRE.md`](./TESTING_APPENDIX_PRE.md) (PRE plan, scope handoff, PRE micro form) or [`TESTING_APPENDIX_SCOPED_UNITTEST.md`](./TESTING_APPENDIX_SCOPED_UNITTEST.md) (scoped `unittest`).

## Two-Phase Testing Contract

Initial implementation has two tester-owned phases: `PRE_IMPLEMENT_TESTING`, the spec-first baseline after scope approval and before behavioral implementation, and `TESTING`, the final gate and only source of `tests_passed`. PRE observations and `implementation_feedback` are never final evidence. Each `state-model.md` owns rows, guards and approval loops. The stage clock and return guard in [`RUNTIME_CONTRACT.md`](./RUNTIME_CONTRACT.md) cover both phases and replace no gate here.

### Codebase preparation stage (PREPARE_CODEBASE)

- The workflow guide gives the entry rule from plan approval. Malformed declarations return for revision.
- Before preparation capture a trustworthy baseline (relevant dirty/untracked hashes included) and existing-scaffold ownership. On `codebase_prepared` require the current manifest and executed compile evidence, then capture PRE's post-preparation snapshot.
- The implementer owns this approved-production stage; it is never tester evidence. Neutral scaffolds must be valid for their type, non-null and constructor invariants and declared PRE use. Never invent business behavior or use null merely to compile. A runtime error is a failure or blocker, never expected-red.
- The manifest accounts for every target by entry, gap or approved completed reconciliation. Partial or zero-entry preparation may proceed when each obligation has valid readiness and current compile evidence.
- Replanned cleanup or replacement needs revised approved scope and fresh baseline, manifest and PRE snapshots; keep ownership and history.
- Each handoff keeps only its actual delta. The implementation report behind `source_change_ref` also carries the immutable pre-preparation baseline, accepted report refs and net workflow production change, without preexisting or interleaved user work and net reversions. Uncertain provenance is a gap or blocker. This aggregate only informs tester/reviewer selection, never `impact_handoff.changed_files` or assurance `changed_paths` equality.

### Routing

- Initial `PLAN_REVIEW --approved-->` enters PRE before the first implementation. Required preparation comes first.
- After review the workflow guide routes findings by owner and scope; none returns to PRE.
- Zero obligations never skip PRE. With an approved `zero_obligation_rationale` (compile/build suffices) PRE runs with `obligations: []`; tester returns manifest `entries: []` with that rationale and `status: ready`, then the orchestrator emits `baseline_ready`. `entries: []` without the rationale is `spec_or_scope_change_required`.
- On PRE entry, before any PRE slot, set `testing.pre_implementation.status: not_started` (clears `legacy_not_run`, invalid with a non-null PRE slot) and `source_state` (`implementation`; `remediation` is historical). Keep `source_state` across spec loops.
- Map `pre_test_report`: `ready` → `baseline_ready`; any failure class → [failure routing](#handoff-pass-bar-and-failure-routing). `production_code` is no PRE class: red is an observation. Record status `baseline_ready` or `blocked`.
- A PRE blocker records `execution.blocker.resume_target: PRE_IMPLEMENT_TESTING` and resumes only with `resume_pre_testing`, never `resume_testing` or `resume_remediation`.
- `plan_revision_ready` is the only return to PRE without re-approval. [Direct PRE revision](./RUNTIME_CONTRACT.md#direct-pre-revision) says when it applies (quick adds `quick_eligibility_holds`). Otherwise use `plan_ready`/`quick_plan_ready` to approval, or `escalate_to_standard` for an ineligible quick update. Feature, bug and quick remediation has no planning state: its spec changes go to `REMEDIATION_APPROVAL`.

### PRE records

`baseline_ready` only confirms a usable manifest, artifacts and observation classification. It asserts no correct behavior, raises no final counter and creates no evidence reusable for `tests_passed`. `planned_missing_contract` is a readiness classification, not a compile pass; only a valid current-revision preparation manifest narrows it to declared gaps.

Artifacts live in `.agents/orchestration/runtime/<workflow_id>-evidence/`, state in `.agents/orchestration/runtime/<workflow_id>.json`; legacy flat artifacts are not migrated. State keeps `testing.pre_implementation {status: not_started | baseline_ready | blocked | legacy_not_run, source_state}` and cumulative `testing.design_budget {estimate_minutes, used_minutes, batches_used, expansions[] {cycle, reason, revised_estimate_minutes, decided_by: orchestrator | user, ref}}`.

| Slot and file | Content |
|---|---|
| `pre_test_execution_plan` `pre-test-execution.json` | `workflow_id`, `workflow_name`, `verification_plan_ref`, `source_state`, `source_snapshot_ref` (`pre-baseline.json`, array of `{path, sha256}`), `obligations[] {requirement_or_case_ids, expected_result, existing_check, artifact_action}`, `existing_checks[]` (same shape as `verification_handoff.existing_checks`), `zero_obligation_rationale`, `constraints[]` |
| `base_spec_test_manifest` `base-spec-test-manifest.json` | `workflow_id`, `verification_plan_ref`, `source_snapshot_ref`, `zero_obligation_rationale`, `entries[] {artifact_id, requirement_or_case_ids, path, command, cwd, surface, expected_result, assertion_refs[], spec_ref}` |
| `pre_test_report` `pre-test-report.md` | fenced YAML `context_preflight:`, then `pre_test_report:` with `status` (`ready`, `failed`, `blocked`), `cycle_token`, `pre_test_execution_plan_ref`, `manifest_ref`, `source_snapshot_ref`, `observations[] {artifact_id, requirement_or_case_ids, observation, reason, diagnostic, command, exit_code, evidence_refs}`, `artifact_changes[] {path, action, reason}`, `blockers[] {classification, detail, evidence_ref}` |
| `codebase_preparation_manifest` `codebase-preparation.json` | `workflow_id`, `implementation_plan_ref` with revision/content identity, `entries[] {surface_id, path, symbol, kind: file, class, method, dto, route or schema, task_ids[], signature}`, `gaps[] {surface_id, path_or_symbol, reason}`, `no_scaffold_rationale` (required without entries), `compile_validation_ref`, optional `reconciliation_report_ref` |

Replace the placeholders of the [sample manifest](../models/codebase-preparation.sample.json) with real refs and measured hashes. Cleanup-only targets need no surviving symbol and are not gaps.

### Restricted PRE report grammar

The Markdown has exactly one closed fenced `pre_test_report:` mapping; prose before it and a separate context-preflight fence are allowed. Use two-space indentation, nonblank single-line plain or quoted scalars, and flat block-list mappings for observations, blockers and artifact_changes. Empty sections are `[]`; requirement/case IDs and evidence_refs are inline scalar lists. Comments and blank lines are allowed. Plain `null` or `~` is allowed only for top-level `manifest_ref` on an unsuccessful report; omit other absent optional fields. Quote text with YAML punctuation.

Rejected: flow mappings, nested mappings/lists inside items (including execution_summary children), block scalars, anchors, aliases, tags, other plain nulls, duplicate keys, multiple PRE blocks, unclosed fences. This is not general YAML; a malformed report is never made acceptable.

- Grammar refusals report the first offending line in document order as `PRE report <field_path> at line <N>: <reason>`. The path is `pre_test_report.<key>` or `pre_test_report.<section>[<zero-based-index>].<key>` (the item path when no key parses); document errors name `pre_test_report` and the offending fence. Lines are 1-based in the original document, prose and fences included, ignoring a BOM and counting CRLF once.
- Every `not_executed` observation needs a nonblank reason, else `PRE report pre_test_report.observations[<i>].reason: not_executed requires a stated readiness exception reason`.
- Final `file_refs`, `artifact_refs` and `stack_trace_ref` are exact paths, never trimmed; C0/DEL reports `<field>[<index>]: control character U+XXXX`. Put `path:line` locations in `probable_cause` or `log_excerpt`; a nonexistent `path:line[:column]` ref is refused.

### Single canonical report artifact

- Each slot has exactly one file in one format: those above plus `test-execution.json` and `test-report.json`. Never keep a second format twin or variants such as `cycle<N>-test-report.*`, `test-report-initial*.json` or `final-test-report.*`. The newest cycle overwrites in place.
- `test_report.failures[]` holds only unresolved failures of the current cycle. Core keeps no copy of an overwritten report, so prior failures stay in their original runner evidence.
- The orchestrator creates the evidence directory at the first preparation or testing dispatch and writes plans, baseline and boundary files; the implementer writes the preparation manifest, the tester its own artifacts. Allow only workflow artifacts, runner evidence, dispatch/boundary records and fingerprints, never an environment (`.venv`, `node_modules`, caches); record its versions, fingerprints or paths instead. Assurance bookkeeping stays separate under `SUBAGENT_DISPATCH_ARTIFACT_GUIDE.md`.
- The tester's sidecar `cycle-state.json` (`{cycle_token, phase: received | scope_mapped | running | writing_report | done, updated_at}`) is a liveness record without report content. Every report carries the dispatched `cycle_token` at top level; delivery means equality with `execution.dispatch_return.cycle_token`. A superseded token never satisfies the current cycle.
- Partitioned PRE is dormant; [`PRE_TEST_PARTITIONER.md`](./PRE_TEST_PARTITIONER.md) owns its partials and aggregation. Active PRE is sequential [multi-unit PRE](./RUNTIME_RECOVERY_CORRECTION.md#multi-unit-pre). No partial, stale unit or partition result authorizes `baseline_ready` or raises coverage.

### Core report delivery validation

Core close validates exact report bytes, current token, pinned plan and input evidence before sealing. Ready or passed needs complete existing success evidence and no blockers or failures. Failed or blocked reports keep classified diagnostics and available evidence; never fabricate successful observations or a missing PRE manifest. Before publication recheck report and dependency hashes under the state CAS and pin them; no copy is kept. Close proves liveness, not success: the result checker and resolution still validate the event. There is no redelivery or correction: semantic or execution changes need fresh dispatch or recovery under the same-work rules. A report never proves new execution, a native terminal or no-start.

A valid new TESTING entry increases `testing.cycle` once, even above `testing.max_cycles`. The [ceiling warning](./RUNTIME_CONTRACT.md#ceiling-warnings) appears only in that `transition-publish` result. Main relays it verbatim with the affected work and continues without waiting. Replay returns the same warning; main does not repeat it. BLOCKED resume keeps the cycle and emits no new warning. `inspect` does not carry this transition warning. Neither cycle field may change through an ordinary update. Real testing and report validation remain required.

### Implementer local feedback

During `IMPLEMENTATION`/`REMEDIATION`, `implementer` may re-run exact commands of the approved `base_spec_test_manifest`. Feedback is selective: run only the manifest commands relevant to the current change, not the whole manifest by default. Never edit test artifacts, expectations or the manifest, add a command, or widen a suite or scoped group. Record `implementation_feedback[] {artifact_id, command, exit_code, result}` in the report, separate from compile validation and never in `test_report.case_results`. Return a discrepancy to the orchestrator before any out-of-scope mutation.

## Testing Strategy Contract

The approved `verification_plan` catalogs what may need proof (stable case IDs, deterministic expected results, selection policy, impact targets, risks, triggers), not what every cycle must run.

- `implementer` owns diff sanity and compile/build validation; an approved `worker` may supply the delta and permitted compile/static evidence, with gaps resolved before final testing. Neither creates or runs the planned behavioral suite, except the local feedback above.
- Immediately before every tester dispatch the orchestrator makes one bounded scope assessment from the actual delta (changed files and symbols), the implementation or remediation report, factual `impact_handoff` when available, known callers/consumers/dependencies, approved verification intent, prior test and review evidence and material risks, and records a `test_execution_plan`. `tester` executes it and returns result, cause and evidence; it never broadens scope itself.

```yaml
test_execution_plan:
  source_change_ref: <implementation/remediation reference>
  verification_plan_ref: <approved verification intent>
  testing_source_state: IMPLEMENTATION | REMEDIATION | TEST_REMEDIATION
  tier: micro | standard
  tier_rationale: <why>
  scope_mode: focused | expanded
  impact_assessment: {changed_targets: [], direct_surfaces: [], affected_consumers: [], risk_tags: [], confidence: high | medium | low, structural_completeness: complete | partial | unknown, structural_unknowns: [], semantic_selector: {}}
  selected_cases: {direct: [], impacted_regression: [], conditional: []}
  decisions:
    - case_id: <case id>
      mode: execute
      selection_source: deterministic | risk_override | jev_promoted | jev_narrowed | shadow_baseline | fallback_conservative
      assessment_ref: <ref or null>
      reason: <why selected>
  excluded_cases:
    - {case_id: <case id>, reason: <why the delta does not need it>}
  execution_order: [direct, impacted_regression, conditional_if_triggered]
  expansion_triggers: []
  design_budget: {estimate_minutes: <finite estimate>, max_batches: 1}
  permitted_artifact_actions:
    - {requirement_or_case_ids: [], action: reuse | repair | extend | create}
  scoped_execution:         # supported scoped unittest runner only
    version: 1
    runner: unittest
    groups:
      - {id: EXEC-001, case_ids: [VP-001], cwd: <workspace-relative>, granularity: method, test_source: {module: <module>, file: <path>}, expected_test_ids: [<module.Class.test_method>], input_snapshot: {ref: <ref>, files: [{path: <path>, sha256: <sha256>}]}, expansion_reason: <null or approved reason>}
  verification_handoff:
    approved_expectations: []
    actual_delta_and_consumers: []
    coverage_gaps: []
    execution_and_evidence_decisions: []
    constraints: []
    source_refs: []
    existing_checks:
      - {ref: <check>, proven_coverage: <verified assertion>, command: <or null>, cwd: <or null>, prerequisites: [], verification_status: verified | gap | unknown, artifact_action: reuse | extend | create}
```

**Draft builder:** `python .agents/scripts/build_test_execution_plan.py` drafts the deterministic part from the verification projection, changed paths, impact handoff, triggers and `.agents/runner-profiles.json`. For a settled live core production source pass canonical `--runtime-state` and exact `--runtime-state-sha256` and use its verified current delta, not an agent-written list or fresh baseline. Resolve every `unresolved_cases` and `runner_profile_gaps` entry, add the judgment fields it never emits (`scope_mode`, confidence, `expansion_triggers`, `design_budget`, `tier`), then remove `draft` and the empty `unresolved_cases`.

A plan carrying `draft: true` or a nonempty `unresolved_cases` list is never dispatchable. A missing or unbound runner profile is a recorded gap, never a default runner.

### Selection and fresh execution

1. Select every `always` case, each `impact_based` case whose impact surface meets the actual changed target or a verified consumer/dependency, and each `trigger_based` case whose approved trigger is active. Every selected case needs an `execute` decision. `freshness_policy` is always `fresh_required`; a missing or older value changes nothing.
2. A changed file alone never selects its whole module suite. Broad regression needs a concrete expansion signal from [`TEST_SCOPE_SELECTOR.md`](./TEST_SCOPE_SELECTOR.md) or another verified cross-cutting risk.
3. The first post-implementation cycle runs every direct base obligation; later cycles use the remediation delta, prior failure/review evidence and affected neighbors, not the original scope. The check that detected a defect reruns after its fix.
4. Selection narrows execution only, never expected results. Verification needed outside approved scope takes the scope-expansion approval path.
5. A pass needs every selected case, static validators included, run on the final code of the current cycle. No earlier pass, PRE result or compile evidence stands in for one. A case that cannot run is `blocked`, never `passed`. A [repair round](#failure-isolation-and-repair-rounds) may stop early, but only as `failed`.

`compile_validation` (`mode: executed | reused`) is assessed each cycle, independently of behavioral tests. Reuse only a passed, traceable compile of the same workflow instance:

- **Origin:** point directly to the immutable original evidence; never overwrite it, reset its timestamp or form a cycle. Keep its timestamp, command and check identity, scope, expected result, result/exit/log ref, input snapshot and environment/toolchain/profile. The snapshot includes relevant dirty and untracked inputs, additions, deletions and renames.
- **Acceptance:** record the delta since that snapshot with safe fingerprints, never secrets. Recheck the snapshot and environment/toolchain/profile compatibility before accepting it.
- **Compile again, or block,** after a relevant source, dependency, configuration, environment or toolchain change; on unreadable or incomplete evidence, a missing origin, a changed expected result, an invalidating finding, or failed, blocked, unknown or flaky evidence, a later failure of that check included; or when dependencies or input scope are uncertain. A mutable external environment requires a fresh compile unless its pinned state is approved and verifiable.

**Typed evidence requirements:** the verification Markdown may hold one closed JSON fence; plans without it stay valid:

```json
{"evidence_requirements":[{"phase":"TESTING","evidence_requirement":{"artifact_slot":"test_report","binding":"current_cycle","case_id":"VP-001"}}]}
```

PRE uses phase `PRE_IMPLEMENT_TESTING` and slot `pre_test_report`. Entries are exact per phase/case. The final draft builder projects the declared requirements from the original approved Markdown and refuses a contradictory projection. The entries authorize no runtime binding or pass carry-forward. Output targets need not exist at dispatch. Never use a foreign runtime alias or a report's own reference as execution evidence.

### Batch-first final test execution (best effort)

`tester` maps the selected cases first and prefers one invocation per compatible module, runner/phase, profile and isolation. If compatibility is uncertain, split and say why in `test_report`; never block on it. Batching never widens scope or relaxes scoped method IDs. Preserve real exits, failed cases and logs; never mask failures (`|| true`, default Maven `maven.test.failure.ignore`). Build or harness failures are not deferred assertion failures.

### Failure isolation and repair rounds

The first round collects every runnable failure. Before a repair is handed over, `tester` runs each failed case alone, compares the result with the approved expectation and names the faulty line, in production code or in a test file, as `file:line` in `probable_cause` or `log_excerpt`. Without that proof the class is `unknown`: keep looking, and never hand it to `implementer` by default. A diagnostic run is no pass.

A repair round keeps the complete selection and its `execute` decisions, `tier: micro` included:

1. Run the cases that failed before the others, in runner groups of their own. This run also serves as their diagnosis.
2. If one still fails, stop. Report `failed` with the commands, `case_results`, evidence and classified failures of the cases that ran, and no others. A case not reached is neither blocked, excluded nor passed.
3. If all are green, run each remaining selected case once on the same code in the same cycle, without repeating a green one.
4. A new failure starts the next round with that case. Any code or test edit voids the results before it.

### Missing checks and retries

- **Before dispatch,** also when `open` refuses for a missing case: the orchestrator records the gap, adds the command or runner ID to the execution plan under the approved ID, declares the approved write scope and opens again. No report exists yet, so nothing goes to `BLOCKED` without its own legal ground.
- **After dispatch** `tester` may add a method or variant in its approved files under the same plan ID, mapping and expectation. The pinned execution plan stays. A new scoped runner plan carries the SHA-256 of the edited files in `input_snapshot`.
- **Ask the user first** when the check needs a new plan ID, a file outside the write authority, another expectation or one case fewer, or when authority or intent is unclear. Never edit `verification-plan.md` or a unit declaration for it.
- **Retry without waiting for the user** while a cause can still be found or fixed. Ceilings only warn. Do not repeat the same hypothesis, command and conditions without new information, even when the last try left no evidence.

### Handoff, pass bar and failure routing

- Assemble `verification_handoff` inline from selected expectations, delta/consumers, verified checks, gaps, decisions, constraints and refs; references do not replace essential content. Rebuild a legacy missing mapping only from approved known facts, else return a context gap. Also send the approved plan, `testing_source_state`, report, applicable rules/skills and approved test-only findings.
- `selected_cases` and `decisions` are authoritative; semantic traces are provenance only and `tester` calls no resolver. Command metadata is not executed evidence.
- Outside both phases, feasibility is return-only; reproducer or parallel tester work needs approved verification scope, rationale, ownership boundary, frozen interface/expectation and a checked snapshot, and adds no state, approval or PRE evidence.
- `tests_passed` requires every selected case, mandatory or not, to run and pass in the current cycle. A selected case that cannot run is `blocked`; an inactive conditional case belongs in exclusions. Keep `executed` (runner tests) and `satisfied` (passed plan cases) counts distinct; `commands` lists only this cycle's executions. An excluded case with a concrete rationale is not a skipped failure. Missing evidence blocks review and completion.

| Classes in the delivered report | Route, in both phases unless named |
|---|---|
| Only `production_code` (TESTING) | `production_failure` to `IMPLEMENTATION` for initial implementation, else `REMEDIATION`; compile, then new TESTING |
| Only `test_artifact` | `test_artifact_failure`: tester again in the same phase, within the approved test scope |
| Only `verification_plan_gap`, and the execution plan lacks a command or case | Blocked event; [supplement it](#missing-checks-and-retries); resume the same phase |
| Only `verification_plan_gap`, and the approved package must change | PRE: `spec_or_scope_change_required` under [Direct PRE revision](./RUNTIME_CONTRACT.md#direct-pre-revision). TESTING has no such edge: ask the user |
| `environment_or_tooling`, `unknown`, or a mix without a common route | Blocked event; isolate each cause, repair test errors in scope first, resume and classify again on the new report |
| Any, with no lead left, missing data, or unclear authority or intent | Stop. Tell the user what you tried, what still fails and which decision you need |

The blocked event is `pre_testing_blocked` or `testing_blocked`. The tester proposes an event; the orchestrator decides from the content. One report carries one event: never split or replace it. After finalization record `execution.blocker` with the reason and the same phase as `resume_target`, and leave report, plan and dependencies unchanged until the transition. Resume once the next diagnostic run can start; the failure need not be cured yet. With open integration debt take none of these routes yet: [repair the debt in its phase](./RUNTIME_RECOVERY_CORRECTION.md#integration-debt-and-remediation) first.

Every observed failed case has its own classified diagnostic keyed by case_id; a report-level diagnostic covers only compile/runner failures without a failed case. Do not assume a production defect. Preserve original failing evidence when correcting tester artifacts, and each cycle's impact/exclusion rationale.

### Final `TESTING` design budget

- The budget is a finite effort estimate, not a test quota. `TESTING` performs one consolidated assessment/amendment batch by default: assess the baseline against the approved spec delta, direct obligations and selected cases, compare coverage, apply permitted actions once, verify, then report or stop for re-scope. For remediation, first repair, extend or create approved detecting checks.
- For a `gap_report`, a mandatory gap blocks completion and routes to `BLOCKED`/planning handling; an optional improvement is recorded or deferred without a pass claim. Dispatch a targeted planner only for a material decision; ask the user only when scope exceeds authorization.
- Redispatch carries the cumulative design budget, actual usage, and expansion history; never reset it implicitly. After each cycle add reported `used_minutes` and `batches_used` to `testing.design_budget`, and record each re-scope in `expansions` before redispatch.
- Reruns of selected detecting checks are not a design batch; runner time (`runner_seconds`) is tracked separately, and required checks are never cut to fit a design estimate.

### Micro-tier testing cycle

`tier` shortens the form only. It changes no transition, guard, approval, obligation, expected result, freshness rule, stage SLO or `tests_passed` bar.

- **`TESTING` micro** needs all of: at most 2 changed files; at most 4 selected direct obligations; no public contract, schema or API change; no cross-cutting risk tag (the selector's expansion signals); `scope_mode: focused`; no expansion trigger. Otherwise `standard`.
- **PRE micro** conditions are in the PRE appendix. PRE tier eligibility uses only the approved scope and the approved PRE obligations, never an implementation delta.
- **Minimal plan:** compact inline `decisions` (at most 4) and `verification_handoff` (expectations plus actual delta), no semantic trace, `scoped_execution` only when used.
- **Minimal report** ([sample](../models/test-report.micro.sample.yaml)): `status`, `cycle_token`, the three references, `testing_source_state`, `execution` (commands, counts, `runner_seconds`), `design_budget {estimate_minutes, used_minutes}`, one `case_results` entry per case that ran or is blocked (every selected case for a pass), `failures` when present, `conclusion`. Empty or null `test_artifacts`, `artifact_changes`, `scoped_execution`, `gap_report` and `coverage` may be omitted.
- **One-way escalation:** a mandatory `gap_report`, wider blast radius, `second_batch_required`, an SLO exceedance or any need beyond the minimal scope redispatches under `tier: standard`.

### Definition-version resume and migration

`workflow_definition_version` pins the definition a record was created under: currently `6`, equal to each Markdown `schema_version`. Runtime schema stays 1.

- Terminal records are read-only history and are [not certified again](./RUNTIME_CONTRACT.md#evidence-is-judged-once). Never execute their phases or reconstruct missing receipts.
- A nonterminal record at version 5 or earlier (code review included) or without a version cannot resume and stays read-only history. With separate explicit approval restart under a new workflow ID and pristine v6 template; preserve old state, artifacts, decisions and actual delta, and reconcile that delta in the new plan. Never merely change the version field, append a synthetic migration event, enroll an in-flight record or invent a PRE/knowledge receipt.
- There is no v5-to-v6 migration helper; the `definition_migrated` event is retired. A separately designed migration needs reviewed approval, exact original evidence and a verified procedure.
- v6 delivery requires default policy/bootstrap and durable binding even when capture is disabled; standalone code review has no knowledge enrollment. Never roll back to a retired harness or silently downgrade: preserve v6 runtime and domain docs and finish v6 work on v6.
