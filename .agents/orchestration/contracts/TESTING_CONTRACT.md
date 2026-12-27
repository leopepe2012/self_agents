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
- Map `pre_test_report`: `ready` → `baseline_ready`; `test_artifact` → `test_artifact_failure`; `verification_plan_gap` → `spec_or_scope_change_required`; `environment_or_tooling` or `unknown` → `pre_testing_blocked`. `production_code` is no PRE class: red is an observation. Record status `baseline_ready` or `blocked`.
- A PRE blocker records `execution.blocker.resume_target: PRE_IMPLEMENT_TESTING` and resumes only with `resume_pre_testing`, never `resume_testing` or `resume_remediation`.
- `plan_revision_ready` is the only return to PRE without re-approval. It needs no preparation or reconciliation work and a delta inside approved production and verification scope, with expected results and public contracts unchanged (quick adds `quick_eligibility_holds`). Otherwise use `plan_ready`/`quick_plan_ready` to approval, or `escalate_to_standard` for an ineligible quick update. Feature, bug and quick remediation has no planning state: its spec changes go to `REMEDIATION_APPROVAL`.

### PRE records

`baseline_ready` only confirms a usable manifest, artifacts and observation classification. It asserts no correct behavior, raises no final counter and creates no evidence reusable for `tests_passed`. `planned_missing_contract` is a readiness classification, not a compile pass; only a valid current-revision preparation manifest narrows it to declared gaps.

Artifacts live in `.agents/orchestration/runtime/<workflow_id>-evidence/`, state in `.agents/orchestration/runtime/<workflow_id>.json`; legacy flat artifacts are not migrated. State keeps `testing.pre_implementation {status: not_started | baseline_ready | blocked | legacy_not_run, source_state}` and cumulative `testing.design_budget {estimate_minutes, used_minutes, batches_used, expansions[] {cycle, reason, revised_estimate_minutes, decided_by: orchestrator | user, ref}}`.

| Slot and file | Content |
|---|---|
| `pre_test_execution_plan` `pre-test-execution.json` | `workflow_id`, `workflow_name`, `verification_plan_ref`, `source_state`, `source_snapshot_ref` (`pre-baseline.json`, array of `{path, sha256}`), `obligations[] {requirement_or_case_ids, expected_result, existing_check, artifact_action}`, `existing_checks[]` (same shape as `verification_handoff.existing_checks`), `zero_obligation_rationale`, `constraints[]` |
| `base_spec_test_manifest` `base-spec-manifest.json` | `workflow_id`, `verification_plan_ref`, `source_snapshot_ref`, `zero_obligation_rationale`, `entries[] {artifact_id, requirement_or_case_ids, path, command, cwd, surface, expected_result, assertion_refs[], spec_ref}` |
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
- `test_report.failures[]` holds only unresolved failures of the current cycle. Prior failures stay in immutable core history and original runner evidence.
- The orchestrator creates the evidence directory at the first preparation or testing dispatch and writes plans, baseline and boundary files; the implementer writes the preparation manifest, the tester its own artifacts. Allow only workflow artifacts, runner evidence, dispatch/boundary records and fingerprints, never an environment (`.venv`, `node_modules`, caches); record its versions, fingerprints or paths instead. Assurance bookkeeping stays separate under `SUBAGENT_DISPATCH_ARTIFACT_GUIDE.md`.
- The tester's sidecar `cycle-state.json` (`{cycle_token, phase: received | scope_mapped | running | writing_report | done, updated_at}`) is a liveness record without report content. Every report carries the dispatched `cycle_token` at top level; delivery means equality with `execution.dispatch_return.cycle_token`. A superseded token never satisfies the current cycle.
- Partitioned PRE is dormant; [`PRE_TEST_PARTITIONER.md`](./PRE_TEST_PARTITIONER.md) owns its partials and aggregation. Active PRE is sequential [multi-unit PRE](./RUNTIME_RECOVERY_CORRECTION.md#multi-unit-pre). No partial, stale unit or partition result authorizes `baseline_ready` or raises coverage.

### Core report delivery validation

Core close validates exact report bytes, current token, pinned plan and input evidence before sealing. Ready or passed needs complete existing success evidence and no blockers or failures. Failed or blocked reports keep classified diagnostics and available evidence; never fabricate successful observations or a missing PRE manifest. Before publication recheck report and dependency hashes under the state CAS and retain the exact report bytes in the content-addressed store. Close proves liveness, not success: the result checker and resolution still validate the event. An orphan snapshot after refusal has no authority. There is no redelivery or correction: semantic or execution changes need fresh dispatch or recovery under the same-work rules. A report never proves new execution, a native terminal or no-start.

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
      mode: execute | reuse
      selection_source: deterministic | risk_override | jev_promoted | jev_narrowed | shadow_baseline | fallback_conservative
      assessment_ref: <ref or null>
      reason: <why execute or reuse>
      evidence_ref: <origin evidence or null>
      validity_assessment: <against current delta>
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

**Draft builder:** `python .agents/scripts/build_test_execution_plan.py` drafts the deterministic part from the verification projection, changed paths, impact handoff, triggers and `.agents/runner-profiles.json`. For a settled live core production source pass canonical `--runtime-state` and exact `--runtime-state-sha256` and use its verified current delta, not an agent-written list or fresh baseline. Resolve every `unresolved_cases` and `runner_profile_gaps` entry, add the judgment fields it never emits (`scope_mode`, confidence, reuse validity, `expansion_triggers`, `design_budget`, `tier`), then remove `draft` and the empty `unresolved_cases`.

A plan carrying `draft: true` or a nonempty `unresolved_cases` list is never dispatchable. A missing or unbound runner profile is a recorded gap, never a default runner.

### Selection and evidence freshness

1. Select every `always` case, each `impact_based` case whose impact surface meets the actual changed target or a verified consumer/dependency, and each `trigger_based` case whose approved trigger is active. Every selected case needs an `execute` or `reuse` decision. Missing `freshness_policy` means `fresh_required`.
2. A changed file alone never selects its whole module suite. Broad regression needs a concrete expansion signal from [`TEST_SCOPE_SELECTOR.md`](./TEST_SCOPE_SELECTOR.md) or another verified cross-cutting risk.
3. The first post-implementation cycle fresh-runs every direct base obligation; later cycles use the remediation delta, prior failure/review evidence and affected neighbors, not the original scope. The check that detected a defect reruns after its fix; no earlier pass satisfies it.
4. Selection narrows execution only, never expected results. Verification needed outside approved scope takes the scope-expansion approval path.
5. Reuse only a passed, traceable execution of the same workflow instance. Point directly to the original executed evidence; never overwrite it, reset its timestamp or form a cycle. Keep check identity, scope, proven expectation, result/exit/log ref, input snapshot (dirty tracked, relevant untracked, adds/deletes/renames) and compatible environment/toolchain/profile. Record the snapshot-to-current delta with safe fingerprints, never secrets, and recheck the snapshot before accepting the gate.
6. Reuse is invalid after a relevant input, dependency or configuration change, missing or unreadable metadata or origin, a failed/blocked/unknown/flaky result, an assertion-invalidating finding, a changed expectation or `fresh_required`. Unknown dependency or input scope runs fresh. A mutable external environment runs fresh unless its pinned state/version is approved and verifiable. Invalid reuse executes within scope, or blocks.

`compile_validation` (`mode: executed | reused`) follows the same origin, snapshot, compatibility and invalidation checks, assessed each cycle independently of behavioral tests.

**Typed evidence requirements:** the verification Markdown may hold one closed JSON fence; plans without it stay valid:

```json
{"evidence_requirements":[{"phase":"TESTING","evidence_requirement":{"artifact_slot":"test_report","binding":"current_cycle","case_id":"VP-001"}}]}
```

PRE uses phase `PRE_IMPLEMENT_TESTING` and slot `pre_test_report`. Entries are exact per phase/case. The final draft builder projects the declared requirements from the original approved Markdown and refuses a contradictory projection. The entries authorize no runtime binding, historical reuse or pass carry-forward. Output targets need not exist at dispatch. Never use a foreign runtime alias or a report's own reference as execution origin.

### Deterministic static-check reuse

`python .agents/scripts/run_cached_check.py --root <workspace> --workflow-id <id> --command <allowlisted command>` decides reuse for allowlisted repository validators marked `reuse_if_valid`: same workflow, identical workspace content and a passed origin are reused; anything else runs fresh. The fingerprint omits Python, dependency and environment identity, so a validator that gains external dependencies leaves the allowlist. Report `evidence_mode: reused` and `origin_evidence_ref` in `case_results`. Behavioral suites are never cached and nothing crosses workflow instances. Witnesses and fingerprints grant no separate reuse authority.

### Batch-first final test execution (best effort)

`tester` maps remaining `execute` cases first and prefers one invocation per compatible module, runner/phase, profile and isolation. If compatibility is uncertain, split and say why in `test_report`; never block on it. Batching never widens scope or relaxes scoped method IDs. Collect all runnable failures before remediation. Preserve real exits, failed cases and logs; never mask failures (`|| true`, default Maven `maven.test.failure.ignore`). Build or harness failures are not deferred assertion failures. After remediation batch only newly selected checks.

### Handoff, pass bar and failure routing

- Assemble `verification_handoff` inline from selected expectations, delta/consumers, verified checks, gaps, decisions, constraints and refs; references do not replace essential content. Rebuild a legacy missing mapping only from approved known facts, else return a context gap. Also send the approved plan, `testing_source_state`, report, applicable rules/skills and approved test-only findings.
- `selected_cases` and `decisions` are authoritative; semantic traces are provenance only and `tester` calls no resolver. Command metadata is not executed evidence.
- Outside both phases, feasibility is return-only; reproducer or parallel tester work needs approved verification scope, rationale, ownership boundary, frozen interface/expectation and a checked snapshot, and adds no state, approval or PRE evidence.
- `tests_passed` needs every selected required and triggered case passed by current execution or valid reuse. Keep `executed`, `reused` and `satisfied` counts distinct; `commands` lists only this cycle's executions. An excluded case with a concrete rationale is not a skipped failure. Missing evidence blocks review and completion.

| Failure class | Route |
|---|---|
| `production_code` | `IMPLEMENTATION` for initial implementation, else `REMEDIATION` |
| `test_artifact` | `TESTING` with approved test-only correction scope |
| `environment_or_tooling` | `BLOCKED`, then `resume_testing` |
| `verification_plan_gap` | `BLOCKED`; clarification/planner; new execution plan; `resume_testing` |
| `unknown` | `BLOCKED`; more evidence before choosing a mutation owner |

A mutation or plan-revision route needs all current classifications to support it; mixed or unresolved ones go to `BLOCKED`, in PRE too. Every observed failed case has its own classified diagnostic keyed by case_id; a report-level diagnostic covers only compile/runner failures without a failed case. Do not assume a production defect. Preserve original failing evidence when correcting tester artifacts, and each cycle's impact/exclusion rationale.

### Final `TESTING` design budget

- The budget is a finite effort estimate, not a test quota. `TESTING` performs one consolidated assessment/amendment batch by default: assess the baseline against the approved spec delta, direct obligations and selected cases, compare coverage, apply permitted actions once, verify, then report or stop for re-scope. For remediation, first repair, extend or create approved detecting checks.
- For a `gap_report`, a mandatory gap blocks completion and routes to `BLOCKED`/planning handling; an optional improvement is recorded or deferred without a pass claim. Dispatch a targeted planner only for a material decision; ask the user only when scope exceeds authorization.
- Redispatch carries the cumulative design budget, actual usage, and expansion history; never reset it implicitly. After each cycle add reported `used_minutes` and `batches_used` to `testing.design_budget`, and record each re-scope in `expansions` before redispatch.
- Reruns of selected detecting checks are not a design batch; runner time (`runner_seconds`) is tracked separately, and required checks are never cut to fit a design estimate.

### Micro-tier testing cycle

`tier` shortens the form only. It changes no transition, guard, approval, obligation, expected result, freshness rule, stage SLO or `tests_passed` bar.

- **`TESTING` micro** needs all of: at most 2 changed files; at most 4 selected direct obligations; no public contract, schema or API change; no cross-cutting risk tag (the selector's expansion signals); `scope_mode: focused`; no expansion trigger. Otherwise `standard`.
- **PRE micro** conditions are in the PRE appendix. PRE tier eligibility uses only the approved scope and the approved PRE obligations, never an implementation delta.
- **Minimal plan:** compact inline `decisions` (at most 4) and `verification_handoff` (expectations plus actual delta), no semantic trace, `scoped_execution` only when used, allowlisted static checks marked `reuse_if_valid`.
- **Minimal report** ([sample](../models/test-report.micro.sample.yaml)): `status`, `cycle_token`, the three references, `testing_source_state`, `execution` (commands, counts, `runner_seconds`), `design_budget {estimate_minutes, used_minutes}`, one `case_results` entry per selected case, `failures` when present, `conclusion`. Empty or null `test_artifacts`, `artifact_changes`, `scoped_execution`, `gap_report` and `coverage` may be omitted.
- **One-way escalation:** a mandatory `gap_report`, wider blast radius, `second_batch_required`, an SLO exceedance or any need beyond the minimal scope redispatches under `tier: standard`.

### Definition-version resume and migration

`workflow_definition_version` pins the definition a record was created under: currently `6`, equal to each Markdown `schema_version`. Runtime schema stays 1.

- Terminal records are read-only history. Verify v1, retired pilot/native and core evidence in its original shape, without live Git replay. Never execute their phases or reconstruct missing receipts.
- A nonterminal record at version 5 or earlier (code review included) or without a version cannot resume and stays read-only history. With separate explicit approval restart under a new workflow ID and pristine v6 template; preserve old state, artifacts, decisions and actual delta, and reconcile that delta in the new plan. Never merely change the version field, append a synthetic migration event, enroll an in-flight record or invent a PRE/knowledge receipt.
- There is no v5-to-v6 migration helper; the `definition_migrated` event is retired. A separately designed migration needs reviewed approval, exact original evidence and a verified procedure.
- v6 delivery requires default policy/bootstrap and durable binding even when capture is disabled; standalone code review has no knowledge enrollment. Never roll back to a retired harness or silently downgrade: preserve v6 runtime and domain docs and finish v6 work on v6.
