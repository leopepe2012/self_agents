# Verification plan — Context Hub Lite v1.2

Objective: prove approved phase behavior without weakening legacy runtime/dispatch contracts or confusing evidence with authority. Sources: [spec](spec.md), accepted REQ-001–REQ-025, decision record §§3–4, Q28–Q30 and plan-review D1–D6. Revision 2 makes VP-001 executable helper subprocess coverage, narrows VP-003 to validator-triggered reconciliation, and adds helper commands/CI/preparation traceability. **This instance selects P1 only:** PRE-O-001–005 and VP-001–005, with impact-selected VP-013/014. P2/P3 mappings/cases are retained for later workflows, not this instance's execution. The planner runs only the requested planning-artifact reference validator; product commands below are assigned-owner instructions, not claimed results.

## Environment and ownership

Run from repository root with Python 3.12-compatible standard library and Git available for acceptance anchors. Use existing unittest/TemporaryDirectory conventions. All mutation scenarios run in isolated fixtures, never the live WF-CTXHUB-001 state. On Windows subprocess text uses explicit UTF-8. Create symlink/reparse fixtures only where supported; if unavailable, report that platform subcase unverified and execute on a capable environment, not a passing skip. Producer path cases include POSIX lexical rejection independent of platform privilege.

Tester owns PRE and final behavioral execution; implementer owns compile validation. Orchestrator selects phase-approved obligations and final impact/trigger regressions, not a full repository suite. New accept-helper PRE is readiness-only until implementation exists; no success claims for a missing CLI and no production stub. S3 automates checks 2–4 and anchors. Procedural replay remains only for receipt/root-call provenance, state publication, supersession, validator-triggered reconciliation and gap classification; executable tests cannot prove a model follows those owner duties. Live P3 metrics cannot be replaced by synthetic examples.

Case defaults (apply to VP-001–VP-012 unless explicitly overridden): `mandatory: true`, `selection_policy: always`, `freshness_policy: fresh_required`, `risk_tags: [optional-context-boundary]`, `triggers: []`. Direct cases run only for approved phases. Each case below supplies level, semantic impact targets, inputs/Given, steps/When, deterministic expected result/Then, and evidence_required. POST-only VP-013/014 are excluded from PRE mappings.

## P1 cases

Literal P1 case index: VP-001, VP-002, VP-003, VP-004, VP-005. POST-only impact-selected regression: VP-013, VP-014. Related P1 task index: TASK-001, TASK-002, TASK-003, TASK-004, TASK-005, TASK-013; TASK-014 remains not required. This is traceability text only; case outcomes and selection policies are unchanged.

### VP-001 — Root metadata, formal acceptance and exact handoff

- Level: functional subprocess + narrowly scoped manual procedure. Impact targets: accept-helper CLI, original-byte output and root explorer provenance. REQ-001–REQ-003, REQ-005, REQ-007–REQ-009.
- Given an isolated temporary Git repository with one committed fixture file (known HEAD), two readable cited files and a handoff containing Unicode/CRLF plus one metadata block for token `exp_001`, question `q_paths`, workflow `wf_hub_fixture`, state `CODEBASE_EXPLORATION`, when the real `accept_context_handoff.py` CLI receives the independently supplied matching tuple, then exit 0, one stdout JSON object with record and handoff_base64, no filesystem writes, exact decoded original bytes, exact handoff/source SHA-256 values and HEAD. Record has canonical full handoff_ref, accepted_by orchestrator and empty supersedes. Embed the candidate into the existing valid-state fixture and run the real runtime validator: shape passes.
- Automated negative matrix (real subprocess): absent/duplicate/unbalanced markers; invalid/non-object JSON or duplicate JSON keys; malformed producer fields/gaps; missing/unreadable/nonregular cited file; duplicate cited paths; absolute, traversal, drive, symlink/reparse or outside-root paths; wrong echoed token/workflow/state/question/role/origin; invalid UTF-8 handoff; unavailable HEAD. Each optional intake error exits 1, stderr has diagnostic, stdout contains no candidate, files remain unchanged. Malformed trusted tuple JSON/shape or CLI arguments exits 2 with the same no-candidate/no-write guarantees. No mocked production accept engine.
- Happy-path variants: empty cited_paths, omitted producer_gaps -> empty arrays; literal multiline/Unicode gaps unchanged; producer-supplied supersedes/acceptance fields cannot override the constructed record. Test the shared shape boundary using records emitted by the helper, rather than a separate duplicated test schema.
- Manual-only negative matrix: missing required receipt, another call's result with a matching-looking tuple, nested/forwarded result, or unavailable received representation => orchestrator persists no record. Gate receipt failures retain their ordinary gate rules. A helper success alone cannot certify these facts: a matching tuple without a receipt may pass the helper and must still be refused by the orchestrator. Nested origin explicitly echoed in metadata is an automated mismatch; a forged root origin needs the manual provenance judgment.
- After owner judgments pass, procedure replay decodes/writes exactly `.agents/orchestration/runtime/wf_hub_fixture-evidence/handoffs/exp_001.md`, verifies its digest, stages/validates state, and only then publishes. Optional failure logs one fallback and does not request redispatch. Helper itself never writes state, handoff or fallback logs.
- Evidence: new test_accept_context_handoff.py subprocess results/stdout/stderr, exit codes, byte/digest comparisons, before/after file snapshots, real validator compatibility result; manual replay only for the owner judgments/storage above. Temporary Git commits are fixture setup by tester, never modifications to repository Git state.

### VP-002 — Additive shape and precedence

- Level: integration. Impact targets: persisted runtime agent_outputs; legacy/result-contract compatibility. REQ-004, REQ-005, REQ-007.
- Given otherwise valid persisted workflow states with a string, ordinary object, `context_hub: old-value`, valid result-contract index and valid DEC-001 evidence record, when validator CLI runs, then exit 0 and `Runtime-state validation passed`; runtime_schema_version unchanged.
- For each required field, test omitted/wrong type; invalid hash length/case; invalid HEAD; wrong role/origin/accepted_by; unsafe lexical path; mismatched enclosing workflow; duplicate record ID/source path; dispatch token mismatch; malformed supersedes relation. Exact-marker invalid records fail with an agent_outputs-localized diagnostic. Shape validation does not fail because a previously cited file changed or vanished.
- Given both keys, result_contract takes precedence: valid result entry with malformed Hub fields still has existing result validation behavior; invalid result marker or missing result_ref still fails. P2 must never select either dual-key form. Marker key with a nonmatching value is legacy unchecked, never a Hub candidate.
- Empty cited_sources and producer_gaps arrays are valid; unknown non-authoritative keys do not change selection/approval semantics.
- Evidence: unittest output, fixture snapshots, exit codes. Extend the two directly verified VP010 methods in test_runtime_state_schema.py, not a new schema or registry.

### VP-003 — Fallback, non-blocking reconciliation and supersession

- Level: functional procedure + integration. Impact targets: optional candidate publication; validator-reported invalid state; tester-stage validation boundary. REQ-006, REQ-008.
- Given accepted record A and a failed same-question redispatch B, when acceptance fails, then no B record or supersession relation is published, A remains eligible, exactly one fallback event is logged and mandatory workflow processing continues. Successful B supersedes A; a different question or role cannot supersede A. Supersession chains retain all originals, selecting only unsuperseded records.
- Given malformed optional intake/storage/hash failure, when candidate validation/publication is attempted, then prior state remains intact, no dangling accepted entry is published, no Hub-induced BLOCKED transition or redispatch occurs. Failure of gap-log writing affects only measurement completeness.
- Given an exact-marker malformed Hub-only object, when the existing runtime validator reports that specific entry, then and only then the orchestrator preserves its original JSON as a legacy string, withdraws the invalid object, records one fallback and validates the repaired candidate before publishing. An otherwise valid state then permits the normal stage operation with no second successful open. No proactive resume or per-stage scan is required or asserted. If existing stage validation discovers the issue, preserve its refusal diagnostic and reconcile before resuming that operation; tester-stage itself remains unchanged. Dual-key result failures and unrelated invalid approval remain errors, never hidden by Hub repair.
- Evidence: validator diagnostic identifying the entry, before/repaired state, original JSON text, fallback line and stage CLI output. Extend test_tester_stage.py using existing refusal fixtures; test setup simulates the documented owner response **after** validator failure, not automatic tester-stage repair. Contract/procedure assertions reject the removed proactive duty. Successful operations retain single-open semantics.

### VP-004 — Context-gap and fallback measurement protocol

- Level: contract + procedure. Impact targets: human-attributed measurement; non-authority. REQ-020, REQ-021, REQ-008.
- Given three separate missing-context incidents (known gap a, clarification b, review finding c), one implementation defect, and one invalid-Hub event, when classified, then four JSONL lines exist: a/b/c each with the assigned dispatch and exact quoted evidence, and fallback once. Gap numerator is 3; fallback_count is 1; defect is not a gap. Repeat evidence of the same incident is not double-counted.
- Given equivalent baseline/pilot incidents, same classification rules apply. Historical classification is labeled retrospective, not represented as immediate.
- When logs are absent, incomplete, malformed or unwritable, no validator/guard/transition verdict changes and measurements are unknown/incomplete rather than zero. No state field references the file.
- Evidence: procedural replay tally and raw quotes; targeted contract assertions in test_contract_validators.py; source inspection that runtime decision paths do not consume the log. Do not claim textual tests demonstrate live classification accuracy.

### VP-005 — Retention without runtime telemetry references

- Level: integration. Impact targets: terminal prune keep-set and reference traversal. REQ-003, REQ-022.
- Given terminal state with full handoff_ref, unreferenced context-gaps.jsonl and dispatch-metrics.jsonl, plus unrelated obsolete evidence, when prune dry-run then apply runs in the fixture, then both logs and the referenced handoff are in kept, never candidates/deleted, and bytes unchanged; obsolete file remains eligible and is removed on apply.
- Given nonterminal state, refusal semantics remain unchanged. No runtime state reference to context-gaps.jsonl is needed or added.
- Evidence: dry-run/apply JSON, byte snapshots and unittest result. Extend test_dispatch_metrics_file_is_never_a_prune_candidate_and_survives_apply pattern in test_prune_runtime_artifacts.py.

## P2 cases (later workflow only; not selected here)

### VP-006 — Explicit activation and eligible consumer only

- Level: functional CLI + contract. Impact targets: opt-in notes; workflow provenance; consumer dispatch role. REQ-010–REQ-012, REQ-019.
- Given valid candidate evidence and exact enabled note, when CLI gets actual runtime omp and consumer planner, then feature and bug workflows emit optional rows. Quick-update emits only when actual history includes TARGETED_EXPLORATION; its context_sufficient shortcut emits none. A bug shortcut with no records emits none without failure.
- Matrix: absent note, conflicting/invalid approval note, baseline sample, other workflow, non-OMP runtime, non-planner role, Jev marker note (including alongside enabled Hub note) => exit 0, no rows, explanatory diagnostic. No shadow mode exists. Unknown CLI arguments/state parse failure => exit 2, no rows; orchestrator continues mandatory dispatch, recording optional fallback rather than blocking.
- Evidence: stdout/stderr/code, notes/history fixtures, contract review of call-site procedure and no runtime dependency import. New test_select_optional_context.py is justified because no existing selector exists.

### VP-007 — Complete selection, de-duplication and exclusions

- Level: functional CLI. Impact targets: accepted evidence membership; mandatory reference preservation. REQ-013, REQ-015, REQ-018.
- Given 3 valid unsuperseded same-workflow records, 1 handoff already mandatory, when selector receives the exact final mandatory list via repeated --mandatory-ref, then exactly 2 conditional rows, in record order, and the original mandatory references are untouched.
- Vary not accepted/malformed marker, result dual-key, other workflow, nested origin, superseded predecessor, unsafe path, missing or hash-mismatched handoff, mandatory duplicate: each is excluded for DEC-005's defined category. Valid evidence from an unrelated question is included (no relevance/symbol matching). HEAD alone changing does not filter.
- PRE/POST exclusion is N/A: adding unrelated tester-stage phase metadata must not change eligible planner rows; dispatch to tester emits none due to role, not a fabricated phase rule.
- Mandatory-path equality is normalized workspace path identity; section selectors in the prompt do not make a mandatory file optional. Orchestrator passes base file paths, not `path:line` strings. No mandatory list is inferred from artifacts.
- Evidence: exact expected row identities, diagnostics, unchanged mandatory prompt excerpt, stdout/stderr/code and state byte snapshot.

### VP-008 — Stale and unsafe are distinct

- Level: functional CLI. Impact targets: source freshness versus path safety. REQ-016, REQ-015.
- Given an accepted safe handoff citing two files, when one file's bytes change, then the row remains with stale_source and exactly that file listed. Delete it: same stale delivery. Make it unreadable inside root: same stale delivery. Do not change bytes: no stale label, even if HEAD changes.
- Replace a cited path or handoff ancestor with a symlink/reparse path escaping root: record is unsafe and excluded. Absolute, traversal and drive paths fail safe. A deleted path must not be mistaken for escape; its existing ancestors must still be checked. Tampered handoff bytes are excluded as no longer accepted usable evidence, not source-stale.
- Evidence: source/anchor digests, emitted rows and unsafe diagnostics. Include portable lexical cases plus supported platform filesystem cases.

### VP-009 — Reference rendering, verbatim gaps and warning-only budget

- Level: functional CLI + procedure. Impact targets: prompt References surface; stdout integrity; read-only execution. REQ-014, REQ-017–REQ-019.
- Given 7 accepted records and rendered References over 2048 UTF-8 bytes, when selector runs, then all 7 rows appear; stderr warns on both thresholds; stdout remains paste-ready. Boundary 6 rows and 2048 bytes produces no warning. No truncation, ranking or generated evidence summary.
- Given producer gap strings containing Unicode, pipes, multiline text and backtick runs, then path-labelled literal blocks preserve each original string's content byte-for-byte; fence framing is not part of the quote. Purpose is the fixed DEC-004 sentence. Rows have the existing five columns and conditional requiredness; stale paths are explicit.
- Snapshot all fixture files before/after: selector changes none. Nonzero selector invocation cannot remove mandatory references or request redispatch.
- Evidence: raw UTF-8 stdout, stderr, expected gap bytes, file snapshots, final five-section prompt excerpt. Contract assertions alone are not proof of final dispatch rendering; retain procedure replay.

## P3 cases (later operation only; baseline starts after P1)

### VP-010 — Historical-first and prospective assignment

- Level: functional procedure. Impact targets: cohort membership and baseline independence. REQ-023.
- Given the accepted inventory of zero historical transcripts, when collecting after P1, then use the prospective alternate baseline/pilot path, one group marker per workflow, same gap procedure, excluding Jev and ineligible types. A later available historical source must be an actual usable transcript; retrospective classification is permitted and labeled.
- Baseline workflows never opt into delivery; pilot workflows receive delivery only after P2 acceptance. Implementation tasks have no dependency on collecting ten baseline workflows. Keep trace of assignments and exclusions rather than silently relabeling outcomes.
- Evidence: group notes, transcript inventory/qualification evidence, ordered assignments, P1/P2 release and workflow dispatch trace. This proves procedure; a synthetic cohort does not complete REQ-023's real collection.

### VP-011 — Fixed thresholds and undecided middle outcomes

- Level: functional/manual arithmetic. Impact targets: cohort report; non-authoritative recommendation. REQ-024.
- Given 10 baseline and 10 pilot workflows, baseline 20 gaps/20 planner dispatches and pilot 14/20, token means 1000 and 1150, complete type strata with no rate increase and no guard regression, then reduction is exactly 30%, token rise exactly 15%, and Expand criteria are satisfied. At 1151 tokens Expand is not satisfied.
- Given pilot gap rate equal to or higher than baseline, then Stop. Given a 20% reduction, or 30% reduction with one type worse/guard regression/unknown tokens, then no predeclared third outcome: present actual unmet conditions and request the user's data-time decision. Missing type coverage, zero baseline denominators or incomplete logs are explicitly not evaluable, never proof of Expand.
- Report each workflow type separately with workflow counts, gaps, planner dispatches, rates and token means. Fallbacks are separate; incomplete data are not zero-filled. Owner may spot-check verbatim quotes.
- Evidence: reproducible arithmetic in report, raw denominator table, selected user decision and guard-regression evidence. No automated runtime guard/verdict consumes this report/log.

### VP-012 — Selected token option and missing-data honesty

- Level: functional procedure. Impact targets: role/session attribution and input-token definition. REQ-025.
- Given option A and a dedicated workflow main session plus two known planner children, when aggregating usage-bearing message records over the documented boundaries, then total is sum of input+cacheRead+cacheWrite once across main and both planners. Example message `input=4, cacheRead=33067, cacheWrite=10` contributes 33081, not 4 or totalTokens. Explorer/nested explorer/tester/reviewer messages, output and model_usage bookkeeping do not contribute.
- Selected option A with an ambiguous range or missing component yields null. Do not assume a provider omission is zero without evidence. Token criterion is not evaluable and Expand is unavailable until complete attributed data exists.
- B/C are rejected alternatives, not tested execution branches. Option A leaves tester_stage.py and dispatch-metrics.jsonl usage semantics unchanged.
- Evidence: recorded selection of A, raw session record references, component totals, role mapping, range accounting and report. No reliance on unverified omp stats filters or usage hooks; no operational token collection is claimed in this P1 instance.

## POST-only regression catalog

### VP-013 — Existing runtime guards and result semantics

- Level: regression. `mandatory: true`, `selection_policy: impact_based`, `freshness_policy: fresh_required`.
- Impact targets: persisted record validation; stage candidate validation; legacy result index; mandatory dispatch preflight. `impact_paths: [.agents/scripts/validate_runtime_state.py, .agents/orchestration/contracts/RUNTIME_CONTRACT.md, .agents/orchestration/contracts/DISPATCH_CONTRACT.md]`. Risk tags: runtime-validation, approval-boundary. Triggers: none.
- Given existing fixtures, when existing shape/contract/stage suites execute after the changed surface, then legacy mixed objects still validate, bad result markers still fail, invalid approval still refuses without side effects, repeated close does not restamp a delivered return, and missing usage stays null. Preserve state/registry/envelope version and mandatory four-artifact preflight.
- Evidence: existing test output plus changed-path owner report; exact source assertions inspected: test_runtime_state_schema.py:239–253; test_tester_stage.py:test_vp002_open_refuses_invalid_state_without_side_effects, test_cr001_repeated_close_does_not_restamp_a_delivered_return, test_vp005_usage_json_records_only_supplied_values; test_contract_validators.py:94–112,400–425.

### VP-014 — Canonical contract consistency and CI registration

- Level: regression/contract. `mandatory: true`, `selection_policy: impact_based`, `freshness_policy: fresh_required`.
- Impact targets: canonical contract pointers/pins and test enrollment. `impact_paths: [.agents/agent_instructions/explorer.md, .agents/orchestration/contracts/RUNTIME_CONTRACT.md, .agents/orchestration/contracts/DISPATCH_CONTRACT.md, .agents/orchestration/contracts/RESULT_CONTRACT.md, .github/workflows/agent-contracts.yml]`. Risk tags: contract-loading. Triggers: none.
- When affected static validators and contract tests run fresh, existing markers/pointers remain valid; no new contract/schema/adapter is required. Approved S1 corrects unchecked wording without changing result semantics. Approved S2 explicitly enrolls prune and accept-helper suites for P1; selector registration waits for later P2. Test registration is not inferred from a broad discover command.
- Evidence: fresh validator output and exact approved scope/CI steps. No broad suite or live-state mutation required.

## verification_mapping

Each row is one atomic PRE obligation; all requirements retain mappings across the full phased plan. **Only PRE-O-001–005 are active in this P1 instance**; PRE-O-006–012 remain later-scope entries, not skipped current obligations. `source_ref` is spec.md plus DEC/source requirements. `artifact_action: reuse` concerns artifacts, not evidence freshness. Zero-obligation rationale: null. PRE partition proposal: none (sequential). P1 preparation_targets is empty: absent accept-helper readiness is handled in ordinary PRE, without a preparation manifest. PRE-S-002 is historical only; later PRE-S-001 is not active.

| pre_obligation_id | requirement_or_case_ids | observable_surface | expected_result | existing_check | coverage_gap | artifact_action | source_ref |
|---|---|---|---|---|---|---|---|
| PRE-O-001 | REQ-001, REQ-002, REQ-003, REQ-005, REQ-007, REQ-008, REQ-009; VP-001 | Accept-helper CLI plus manual owner receipt/provenance boundary | Checks 2–4 produce shape-valid candidate/anchors and exact base64 bytes; failure produces diagnostic/no candidate/no writes. Full acceptance still needs owner judgments and validated persistence. | null; contract-test fixtures are only a procedural precedent | No executable intake exists: create test_accept_context_handoff.py for real subprocess matrix, with manual replay only for remaining owner duties | create | spec DEC-001, DEC-002, DEC-009; D2/S3 |
| PRE-O-002 | REQ-004, REQ-005, REQ-007; VP-002 | Persisted runtime validator CLI | Exact-marker shape checked, result-key precedence, legacy unchanged, no schema bump. | test_runtime_state_schema.py:test_vp010_agent_outputs_accepts_mixed_string_legacy_and_index_entries and test_vp010_agent_outputs_rejects_invalid_marked_and_untyped_entries | New kind, relation and dual-key cases absent | extend | spec DEC-001 |
| PRE-O-003 | REQ-006, REQ-008; VP-003 | Owner publication/reconciliation and stage boundary | Failed intake leaves no selectable record/supersession; invalid Hub-only entry withdrawn only after validator reports it, original JSON/fallback preserved; unrelated errors and stage semantics unchanged. | test_tester_stage.py:test_vp002_open_refuses_invalid_state_without_side_effects; no Hub-specific assertions | Candidate/recovery/supersession procedure and reactive stage fixtures absent | extend | spec DEC-002, DEC-003; D3 |
| PRE-O-004 | REQ-020, REQ-021; VP-004 | Measurement-only JSONL | a/b/c only for missing context; exact quotes and dispatch; fallback excluded; same cohort rules; no authority. | null | Agent-operated classification and log procedure absent; extend existing contract test artifact, retain manual replay | extend | spec DEC-006; Q29/Q30 |
| PRE-O-005 | REQ-022; VP-005 | Prune dry-run/apply | Unreferenced gap log and referenced full-path handoff survive; unrelated stale files remain pruneable. | test_prune_runtime_artifacts.py:test_dispatch_metrics_file_is_never_a_prune_candidate_and_survives_apply | Gap-log and handoff retention not asserted | extend | spec DEC-001/006 |
| PRE-O-006 | REQ-010, REQ-011, REQ-012, REQ-019; VP-006 | Selector activation and contract dispatch | Only eligible opted-in OMP planner workflows emit; quick-update requires actual exploration; Jev/baseline excluded. | null | Selector absent; approved direct CLI boundary requires new test file | create | spec DEC-004/005 |
| PRE-O-007 | REQ-013, REQ-015, REQ-018; VP-007 | References membership | N-M eligible rows, mandatory references retained, only declared exclusions; phase exclusion N/A, no symbol matching. | null | Selector and de-dup coverage absent | create | spec DEC-004/005 |
| PRE-O-008 | REQ-016; VP-008 | Source freshness annotation | Changed/deleted safe sources retained stale; unsafe escape excluded; changed HEAD alone irrelevant. | null | Source freshness/path-safety contract not covered | create | spec DEC-005 |
| PRE-O-009 | REQ-014, REQ-017, REQ-018; VP-009 | Ready-to-paste read-only CLI output | All rows despite budget warning, literal gap strings, conditional format, no summaries or writes. | null | Rendering/budget/read-only selector checks absent | create | spec DEC-004 |
| PRE-O-010 | REQ-023; VP-010 | Cohort assignment and implementation independence | Historical-first retained, zero local history uses alternating groups in notes, no implementation waits. | null | Operational sample protocol not implemented; manual procedure/evidence, no new automated artifact | create | spec DEC-006; Q29 |
| PRE-O-011 | REQ-024; VP-011 | Cohort report and owner decision | Exact 10/10 thresholds and strata; Stop on no decline; other outcomes not predeclared. | null | Operational arithmetic and live sample report missing; no production evaluator proposed | create | spec DEC-008; Q28 |
| PRE-O-012 | REQ-025; VP-012 | Role-attributed token totals, later P3 | Selected A, cache-inclusive definition, missing null/not evaluable, no unsupported Expand. | test_tester_stage.py:test_vp005_usage_json_records_only_supplied_values is precedent only, not orchestrator/planner coverage | Manual session attribution remains later operational evidence | create | spec DEC-007; D6 |

For PRE-O-010–012, `create` means tester creates procedural verification evidence within the workflow's ordinary evidence scope, not new test source or an unapproved fourth measurement tool. PRE checks the prescribed procedure with supplied numerical examples; real cohorts remain a P3 operational dependency. Estimate: medium test-design effort for P1, medium-high for P2 path/rendering cases, low procedure-review effort for P3; sample acquisition has no defensible fixed duration. No supporting-helper tests solely for coverage. All methods added by tester must resolve back to these boundaries; exact new method IDs are tester-owned.

## Exact command catalog and evidence selection

These are full-file discovery surfaces, not invented method-level IDs. The orchestrator/tester may derive approved scoped method groups under existing contracts; a narrowed group cannot silently drop a direct obligation. Set working directory to repository root. No command below mutates the live workflow.

P1 tests:
```text
python -m unittest discover -s .agents/tests -p "test_runtime_state_schema.py" -v
python -m unittest discover -s .agents/tests -p "test_prune_runtime_artifacts.py" -v
python -m unittest discover -s .agents/tests -p "test_contract_validators.py" -v
python -m unittest discover -s .agents/tests -p "test_tester_stage.py" -v
python -m unittest discover -s .agents/tests -p "test_accept_context_handoff.py" -v
```

P2 tests (later workflow only; not run in this instance):
```text
python -m unittest discover -s .agents/tests -p "test_select_optional_context.py" -v
python -m unittest discover -s .agents/tests -p "test_contract_validators.py" -v
```

Affected static checks / VP-014:
```text
python .agents/scripts/validate_agent_contracts.py
python .agents/scripts/validate_workflow_contracts.py
python .agents/scripts/validate_test_scope_selector.py
python .agents/scripts/validate_runtime_state.py
```

Expected final outcome: each selected command exits 0; unittest reports OK and executes the selected assertions (not zero collected tests). PRE records actual red/readiness disposition, not a passing final result. No-argument runtime validation checks static/templates, **not** persisted Hub records: only the fixture tests exercise `--state` and are required for REQ-007. Fresh execution is required after fingerprinted contract/script changes; old cached passes do not count.

Implementer compile commands, once all selected product scripts are present:
```text
python -m py_compile .agents/scripts/validate_runtime_state.py .agents/scripts/prune_runtime_artifacts.py .agents/scripts/accept_context_handoff.py
python -m py_compile .agents/scripts/select_optional_context.py
```
First command is P1 after implementation. TASK-014 is not required: no preparation-only compile run or manifest. Second command is retained for later P2 and is not run here. Compile success is not behavioral evidence. P3 adds no code.

Execution order in this instance: revised P1 approval → PRE-O-001–005 baseline/readiness (TASK-002) → implementation/compile → fresh P1 cases and selected VP-013/014 → review/release. Empty preparation_targets and no outstanding reconciliation route directly to PRE; TASK-014 does not execute. Later P2 reuses retained planning content under its own approval; P3 baseline begins after P1, with pilot collection after P2. No cohort wait delays this release.

Non-goals: executing later phases, token provider integrations, accepting nested explorers, arbitrary helper call-graph tests, altering guards, treating path filtering as a sandbox, or replacing human pilot evaluation with a runtime verdict. Known limitations: receipt/provenance and owner publication/reconciliation/classification remain manual; historical objects elsewhere are unverified; symlink/reparse coverage may need a capable runner; live samples do not yet exist. S1/S2 and option A are settled; revised S3 implementation scope awaits ordinary package approval.

Revision verification (planner only): run `python .agents/scripts/validate_planning_artifacts.py --spec .agents/plans/2026-11-16-context-hub-lite/spec.md --implementation-plan .agents/plans/2026-11-16-context-hub-lite/implementation-plan.md --tasks .agents/plans/2026-11-16-context-hub-lite/tasks.md --verification-plan .agents/plans/2026-11-16-context-hub-lite/verification-plan.md`. Expected exit 0 and `Planning artifact references OK`; this checks references, not semantic readiness or product behavior. No other planner checks.

## Revision 3 — WF-CTXHUB-002 (Phase 2)

Current verification scope supersedes earlier P1-only/later-P2 selections and command labels for this workflow. P1 shipped in `55ac407`; its evidence is historical, not reusable without freshness qualification. Literal direct case index: VP-006, VP-007, VP-008, VP-009, VP-015, VP-016. POST-only: VP-013, VP-014. Literal active PRE index: PRE-O-006, PRE-O-007, PRE-O-008, PRE-O-009, PRE-O-013, PRE-O-014. P1 and P3 mappings are historical/inactive here. No product tests are executed by planner.

### Current environment and execution

All scenarios use isolated temporary fixture roots, never live WF-CTXHUB-001 or WF-CTXHUB-002 state. Windows subprocesses use explicit UTF-8. Native Windows runs ordinary CLI tests and Windows case/separator de-duplication. WSL Ubuntu-22.04 / Python 3.10 runs real symlink and unreadable-file subcases on a fixture copy in Linux `/tmp`, as a non-root user; record interpreter, uid, actual test IDs and no-skip outcomes. Restore denied permissions before snapshot comparison/cleanup. Keep new script/test syntax compatible with that runner and CI Python 3.12.

Windows reparse/junction behavior cannot be proved by Linux symlinks. Assign the real junction/reparse subcase to native Windows using a temporary directory junction (no symlink privilege assumption); record creation and detection. If creation fails, mark that subcase unverified and return the exact capability gap for an approved capable Windows runner or explicit waiver; never silently count WSL as reparse evidence. WSL still executes the symlink/unreadable obligations before local final acceptance. CI ubuntu-latest/Python 3.12 is subsequent confirmation only, unavailable until push and not a substitute for local evidence.

Sequential execution: TASK-015 approval → TASK-007 PRE on PRE-O-006, PRE-O-007, PRE-O-008, PRE-O-009, PRE-O-013, PRE-O-014 → TASK-008 implementation/compile → TASK-009 fresh direct cases and impact-selected VP-013, VP-014 → separate review → TASK-016 report. Empty preparation_targets routes directly to PRE; TASK-006 and PRE-S-001 are retired. Missing selector is readiness-only, not pass/expected-red. Existing contract/intake surfaces can be exercised in PRE. No preparation manifest or product stub.

### Existing cases activated and clarified

The original VP-006, VP-007, VP-008, VP-009 Given/When/Then obligations remain, with these precise additions; each inherits `mandatory: true`, `selection_policy: always`, `freshness_policy: fresh_required`, `risk_tags: [optional-context-boundary]`, `triggers: []`.

- **VP-006:** requirements REQ-010, REQ-011, REQ-012. REQ-019's canonical contract assertion is now VP-015, not hidden under a create-only selector obligation. Include exact single Hub note versus duplicate/conflicting notes, Jev substring with companion text, and quick-update current state/from/to evidence versus malformed/missing history. Eligible feature/bug records emit; unproven quick-update exploration emits none; ineligible exit 0; unusable CLI/state exit 2. Actual runtime/consumer values are caller-supplied, not inferred from model.
- **VP-007:** requirements REQ-013, REQ-015, REQ-018. Add DEC-010 negative fixtures: duplicate ID (including malformed first occurrence), dangling/forward/self/duplicate/cross-question/cross-role supersedes; each invalid successor is skipped with diagnostic and cannot suppress valid A. For valid A→B→C only C emits; unrelated question D still emits. If C is unusable due to handoff hash/missing bytes or unsafe sources, it suppresses nothing, so B remains. If valid B is mandatory, A stays suppressed and B is not re-emitted. Preserve result-key precedence and nested exclusion (completed REQ-009 regression, not reopened scope). On Windows case/separator variants of the same mandatory handoff yield zero duplicate rows; on POSIX genuinely distinct case-sensitive paths remain distinct. No phase filtering or relevance matching.
- **VP-008:** requirements REQ-016, REQ-015. Retain safe changed/deleted/unreadable source → selected with exactly affected stale paths; unsafe source/handoff ancestry → excluded; HEAD-only change → unchanged rows. Run platform subcases on the named runners above, not passing skips. Reuse read-only intake path helper as an implementation dependency does not create helper-unit obligations.
- **VP-009:** requirements REQ-014, REQ-017, REQ-018. Count complete raw UTF-8 stdout per DEC-011. Test 6 rows/2048 bytes → neither warning; 7 rows/below byte cap → row warning only; at most 6 rows/2049 bytes (gap block pushes it over) → byte warning only; 7 rows/over cap → both; all rows/gaps retained. Unicode counts bytes, not characters. Fixed purpose, five columns, conditional state and exact gap bytes remain. Safe cited paths containing pipe/backtick/ampersand/angle brackets/CR/LF render with the defined entities, without adding columns/lines or altering file identity; use Linux for filesystem names Windows forbids. Run selector subprocess without `-B` and with bytecode environment override absent against copied scripts/imports in a temporary root; before/after recursive snapshots include directories and `.pyc` files, so creation of `__pycache__` fails the check. Caller fixtures may write; the selector may not.

### VP-015 — Canonical optional-delivery procedure

Level: contract + procedure. Requirements: REQ-019. `mandatory: true`, `selection_policy: always`, `freshness_policy: fresh_required`, `impact_targets: [planner optional-reference composition, canonical delivery instructions]`, `risk_tags: [approval-boundary]`, `triggers: []`.

Given the revised DISPATCH_CONTRACT and a mandatory-only five-section planner prompt, when tester checks the enclosing Agent Dispatch section and replays composition with selector success, then every mandatory reference remains, exact final base paths feed repeated --mandatory-ref, only conditional evidence/gap output is appended, actual runtime/consumer and exact opt-in/Jev rules are stated, and acceptance is cross-linked rather than redefined. Given a prompt edit, selection reruns; given selector exit 2, mandatory-only dispatch remains and one existing fallback measurement is recorded, with no redispatch/authorization. No insertion into assured implementer/tester binding is permitted. With S5-B, runtime wording distinguishes P1 storage from P2 delivery; with S5-A, dispatch wording explicitly scopes the older sentence to P1. Evidence: targeted assertions extending test_contract_validators.py and fixture prompt before/after/replay results. Text checks alone are not proof of live agent compliance.

### VP-016 — Single-string transport intake continuity (F1)

Level: contract + functional procedure replay. Requirement: REQ-019; source finding F1 / DEC-012 S6. `mandatory: true`, `selection_policy: always`, `freshness_policy: fresh_required`, `impact_targets: [received handoff representation, intake-to-selection continuity]`, `risk_tags: [evidence-integrity]`, `triggers: []`.

Under S6-A, given a synthetic transport JSON string containing one standalone metadata pair, Unicode and CRLF, when the owner procedure decodes once and strict UTF-8 encodes without normalization, then intake file bytes equal the original string value's UTF-8 bytes, serialized transport evidence remains byte-identical, and the unchanged real accept helper returns matching base64/hash. Tester uses the existing temporary Git fixture style, independent trusted tuple, manual receipt/provenance replay, staged validator acceptance and then selector invocation: one eligible optional row results after fixture publication. This is an isolated end-to-end replay, not acceptance of this workflow's failed record or a P3 cohort sample.

Plain text preserves its exact bytes. JSON object/array, invalid encoding, double-encoded text without a standalone pair, missing representation, mismatched tuple, missing receipt or forwarded-call provenance never yield an accepted record; existing fallback remains one line and mandatory dispatch continues. No recursive decoding, object reconstruction, metadata reserialization or helper-success-as-approval. Evidence: transport/intake byte comparison, helper stdout/stderr/exit, state validator and selector results, contract assertions and owner-judgment replay. Extend test_contract_validators.py for this new procedure boundary; no production helper modification.

Alternative S6-B replaces decoding assertions with exact named-file/root-call binding, safe path and byte preservation replay, including wrong-file/unsafe-file fallback. Alternative S6-C replaces success expectation with disclosed transport fallback and no selectable record; it cannot satisfy live pilot usability and requires explicit user limitation acceptance. Scope choice must be frozen before PRE. S4-C would additionally extend existing validator relation assertions, not introduce helper tests just for extraction.

### verification_mapping — current Phase 2 projection

Each row is one indivisible PRE obligation. These rows supersede earlier rows with the same IDs for this workflow; they are not duplicate obligations. Zero-obligation rationale: null. No partition proposal; sequential PRE. `artifact_action` refers to artifacts, never freshness-controlled evidence reuse.

| pre_obligation_id | requirement_or_case_ids | observable_surface | expected_result | existing_check | coverage_gap | artifact_action | source_ref |
|---|---|---|---|---|---|---|---|
| PRE-O-006 | REQ-010, REQ-011, REQ-012; VP-006 | Selector activation CLI | Eligible opted-in OMP planner emits; quick-update requires proven exploration; Jev/baseline/ineligible returns 0 with no rows; unusable input returns 2/no rows | null | No selector exists; create test_select_optional_context.py subprocess boundary | create | spec DEC-004, DEC-005 |
| PRE-O-007 | REQ-013, REQ-015, REQ-018; VP-007 | Selected evidence membership | Three eligible records minus one mandatory yields two ordered rows; valid supersession only, invalid successors never hide predecessors; Windows normalized mandatory identity de-duplicates; phase irrelevant | null | Membership/relation/de-duplication not covered by existing intake tests | create | spec DEC-001, DEC-005, DEC-010, DEC-011 |
| PRE-O-008 | REQ-016, REQ-015; VP-008 | Freshness versus safety | Changed/deleted/unreadable safe source remains with exact stale paths; unsafe ancestor excludes; HEAD-only changes nothing | null | No selector freshness tests; named real filesystem runners required | create | spec DEC-005 |
| PRE-O-009 | REQ-014, REQ-017, REQ-018; VP-009 | Complete read-only stdout | Defined five-column encoded paths and verbatim gaps; 6/2048 boundary no warning, strict overage warns independently without truncation; no writes even without -B | null | Rendering, byte accounting and import-cache absence uncovered | create | spec DEC-004, DEC-011 |
| PRE-O-013 | REQ-019; VP-015 | Canonical dispatch composition | Mandatory rows preserved, exact final paths passed, conditional-only append or fail-open fallback; correct phase cross-link and no assured-role insertion | test_contract_validators.py:ContextHubProcedureContractTests.section and P1 contract assertions are pattern only | No P2 dispatch-procedure assertion; extend existing test artifact plus composition replay | extend | spec DEC-006, DEC-012; S5 |
| PRE-O-014 | REQ-019; VP-016 | Received transport → accepted fixture → selection | Under S6-A one decoding preserves exact value bytes/hash and permits one optional row after owner judgments; invalid representations/provenance publish nothing and fall back | accept_context_handoff.py CLI and test_contract_validators.py P1 procedure fixture pattern; no transport assertion | F1 single-string transport unsupported in current procedure; extend contract test artifact with isolated real-CLI replay | extend | spec DEC-012; F1; S6 |

Design effort: medium-high for selector/path/rendering tests; bounded contract/transport replay extension. Tester owns method names and resolves executable IDs to every selected obligation; do not invent method coverage from full-file commands. PRE authors all direct obligations; absent selector portion is readiness-only until implementation. POST-only VP-013 and VP-014 remain outside this mapping.

### POST-only Phase 2 regression and active command catalog

VP-013 retains `mandatory: true`, `selection_policy: impact_based`, `freshness_policy: fresh_required` and its existing semantic targets/paths. P2 dispatch-contract change selects mandatory preflight/guard regression; approved runtime wording or S4-C additionally selects affected runtime validation. Existing legacy/result, approval refusal, single-open/close and missing-usage assertions remain unchanged. No tester-stage production mutation.

VP-014 retains the same impact policy/freshness. Now require explicit `test_select_optional_context.py` enrollment alongside preserved P1 prune/intake registrations. Remove the obsolete “waits for later P2” expectation for this workflow. Run affected static contract checks fresh; preserve pinned current_state/test_execution_plan text and existing contract pointers. No new schema/adapter/contract file.

The P2 commands below are now active owner instructions, not planning results:

```text
python -B -m unittest discover -s .agents/tests -p "test_select_optional_context.py" -v
python -B -m unittest discover -s .agents/tests -p "test_contract_validators.py" -v
```

WSL uses the same discover arguments with `python3 -B` in the isolated Linux copy; native Windows executes its assigned subcases. Test subprocess for bytecode suppression deliberately omits `-B` as specified above. POST impact selection may use the existing P1 runtime/stage test files read-only, and the existing four static-check commands listed above, with `-B`. If S4-C is approved, tester may extend test_runtime_state_schema.py within its conditional scope. No broad unrelated suite or new registry check is required.

Implementer compile: `python -B -m py_compile .agents/scripts/select_optional_context.py` after implementation (py_compile explicitly writes its cache; this is not selector runtime behavior). Conditional S4-C also compiles the modified validator. Final selected tests require exit 0, actual selected assertions and unittest OK; readiness/skips are not final passes. CI evidence remains unavailable until push. Planner runs only the specified `python -B .agents/scripts/validate_planning_artifacts.py` four-path command and confirms literal ID presence; no product execution.

## Revision 4 — WF-CTXHUB-003 (Phase 3, TASK-010)

Current verification scope for WF-CTXHUB-003. For this workflow only, it supersedes the statements that the P3 cases and mappings are "later operation only", "historical/inactive" or "not selected here". The original VP-010, VP-011 and VP-012 text stays valid for the later live cohort work (TASK-011, TASK-012). This revision adds what a documentation-only TASK-010 can be checked against: the contract text.

Literal direct case index: VP-010, VP-011, VP-012, VP-017, VP-018. Regression: VP-013, VP-014, VP-015, VP-016. Literal active PRE index: PRE-O-010, PRE-O-011, PRE-O-012, PRE-O-015, PRE-O-016. Requirements: REQ-023, REQ-024, REQ-025. Completed requirements clarified without being reopened: REQ-017, REQ-018, REQ-019. The planner executed no product test.

Objective: show that `DISPATCH_CONTRACT.md` states the approved procedure of DEC-006, DEC-007 and DEC-008 with the refinements of spec DEC-013 and DEC-014, that the worked examples follow from that text alone, that no Phase 2 check is weakened or broken, and that the FR-001 checks now test meaning and not incidental syntax.

Not verifiable in this instance, and not claimed: a live cohort (real assignment, real gap tallies, a real evaluation), live token capture from OMP session records, and whether a live orchestrator follows the procedure. The usage-record shape was last verified in WF-CTXHUB-001 and is not re-verified here. CI execution of the changed test file is unconfirmed until a push. REQ-023, REQ-024 and REQ-025 therefore stay `open`.

### Environment and ownership

- Run from the repository root with `python -B`. Native Windows is sufficient; there is no platform subcase. Keep the test source compatible with CI Python 3.12 and WSL Python 3.10.
- Every mutation case runs on an in-memory copy. No test and no tester action edits `DISPATCH_CONTRACT.md`, `RUNTIME_CONTRACT.md` or `.github/workflows/agent-contracts.yml`. The tester writes only `.agents/tests/test_contract_validators.py` and keeps its CRLF line endings.
- The tester owns PRE and final testing. The implementer owns the contract edit and its validation evidence. The code reviewer reviews after accepted final testing.
- Defaults for VP-010, VP-011, VP-012, VP-017 and VP-018: `mandatory: true`, `selection_policy: always`, `freshness_policy: fresh_required`, `triggers: []`. VP-010, VP-011 and VP-012 keep `risk_tags: [optional-context-boundary]`; VP-017 and VP-018 have `risk_tags: []`.

### How a clause is judged

- Scope: the text of the subsection `### Context Hub Lite pilot sampling and evaluation`, from its heading to the next `##` or `###` heading. Clause P2-D01 is judged on the Phase 2 subsection instead.
- A clause passes when the text states the meaning, in any wording, order or punctuation. A string shown in backticks is an interface value or a decided number and must appear exactly.
- A clause may be satisfied by an explicit reference to the Phase 2 subsection or by the link to the runtime contract only where its row says so.
- A clause fails when the meaning is absent, is contradicted, or is stated only outside the scope.
- Evidence for every clause: its ID, the verdict, and the contract sentence quoted with its line number.
- "auto" means: also asserted by a test method under CHG-020 (when A6 is approved as recommended). "replay" means: judged by the tester from the text only. Under the A6 alternative every clause is "replay".
- An "auto" assertion matches anchors: the literals, the numbers, and key terms close together. It never matches a whole sentence, punctuation or word order. FR-001 is the mistake to avoid.

### Clause checklist — sampling (REQ-023; VP-010)

| ID | The text must state | Passes when | Check |
|---|---|---|---|
| P3-S01 | Historical transcripts first, otherwise prospective sampling | It says usable historical transcripts are used first, as baseline, and that prospective assignment applies when none is usable. The retrospective label may come from the runtime-contract link. It fails if the change of path is called a fallback. | auto |
| P3-S02 | Who can be sampled | It says a workflow is sampled, in either group, only when it meets the Phase 2 delivery conditions other than the Hub notes: OMP runtime, an eligible workflow type and state, and no Jev note. A reference to the Phase 2 subsection is enough; the rules are not restated. | replay |
| P3-S03 | When and how a workflow is assigned | It says a workflow is assigned when it first meets the conditions of P3-S02 and before its first planner dispatch, that assignments alternate between baseline and pilot within each workflow type, and that the first of each type is baseline. | auto |
| P3-S04 | One group note | It says each sampled workflow has one separate notes entry whose group field is `context_hub_sample=baseline` or `context_hub_sample=pilot`. | auto |
| P3-S05 | Form of the note | It says the fields are separated by `; `, the group assignment is the first field, later fields are `key=value` in the same entry, and this form is required. | auto |
| P3-S06 | Opt-in and delivery | It says a pilot workflow also carries the Phase 2 opt-in note, and a baseline workflow carries none and receives no optional rows. A reference to the Phase 2 subsection is enough. | replay |
| P3-S07 | No relabelling | It says the assigned group never changes after assignment. | replay |
| P3-S08 | Cohort size | It says collection continues until each group has `10` completed measurable workflows, and that a workflow is measurable when it is completed, its gap log is complete and its token value is not null; a workflow that is not measurable is excluded, reported and does not count. | auto |
| P3-S09 | Reporting | It says exclusions with their reason, missing data and the workflow-type composition are reported. | replay |
| P3-S10 | Independence | It says sampling never blocks, gates or delays a workflow or implementation work. | replay |
| P3-S11 | Runs that are not samples | It says a workflow without a sample note is not a sample, and an opted-in run that was not assigned before its first planner dispatch gets no sample note and is never counted. | replay |

### Clause checklist — token attribution (REQ-025; VP-012)

| ID | The text must state | Passes when | Check |
|---|---|---|---|
| P3-T01 | Dedicated session, manual attribution | It says one workflow runs in one dedicated main OMP session and that attribution is read manually from the session records, with no capture script or hook. | replay |
| P3-T02 | Attribution fields | It says the main session is recorded as `session_id=<value>` and each planner dispatch, redispatches included, as `planner_id=<value>`, with values from the actual tool returns, appended to the same sample note. | auto |
| P3-T03 | Token definition | It says the value is `input` + `cacheRead` + `cacheWrite` per usage-bearing message record, each record counted once, summed for the workflow. | auto |
| P3-T04 | What is not counted | It says `totalTokens`, output tokens and `model_usage` records are not added. | auto |
| P3-T05 | Roles | It says only orchestrator messages of the main session and planner messages count, and that explorer, nested explorer, tester and reviewer usage does not. | replay |
| P3-T06 | Interval | It says messages outside the documented workflow interval are excluded. | replay |
| P3-T07 | Null rule | It says an ambiguous role or session boundary, or a missing component, makes the workflow's token value null, never zero or an estimate; a missing component counts as zero only when the provider says it is zero. | auto |
| P3-T08 | Audit trail | It says component totals, provider and model, and the exact record ranges go into the cohort report, and the raw records stay in the OMP session store. | replay |

### Clause checklist — evaluation (REQ-024; VP-011)

| ID | The text must state | Passes when | Check |
|---|---|---|---|
| P3-E01 | Gap rate | It says the gap rate is gaps per planner dispatch, reported pooled and per workflow type, with the raw gap and dispatch counts shown. | replay |
| P3-E02 | Token comparison | It says the mean orchestrator plus planner input tokens per workflow is compared between the cohorts, with per-type means. | replay |
| P3-E03 | Expand | It says Expand needs all four: a relative reduction of the pooled gap rate of at least `30%`, a token mean increase of at most `15%`, no guard regression, and no represented workflow type with a higher gap rate in the pilot. Both bounds are inclusive. | auto |
| P3-E04 | Stop | It says Stop applies when the pooled gap rate does not fall. | auto |
| P3-E05 | No third verdict | It says every other outcome is the user's decision when the data is available, and it names no further verdict. | replay |
| P3-E06 | Not evaluable | It says missing type coverage, a zero baseline rate, a zero token denominator, an incomplete log or an unknown token value cannot establish Expand, that the criterion is reported as not evaluable, and that missing data is never treated as zero. | auto |
| P3-E07 | Review | It says the owner reviews the tally and may spot-check quoted incidents. | replay |

### Clause checklist — cross-cutting

| ID | Condition | Passes when | Check |
|---|---|---|---|
| P3-X01 | Link, not copy | The subsection links to `RUNTIME_CONTRACT.md#context-gap-measurement`, that heading exists in the runtime contract, and the subsection contains no `{dispatch:` line shape and no definition of the gap types. | auto |
| P3-X02 | No authority | It says the procedure and its result create no gate, transition, approval or dispatch authorization, and that the result is a recommendation to the user. | auto |
| P3-X03 | No acceptance mechanics | The "Agent Dispatch Contract" section contains none of `CONTEXT_HUB_METADATA_BEGIN`, `handoff_sha256`, `accept_context_handoff.py --root`. | existing test `test_vp015_dispatch_procedure_cross_links_acceptance_instead_of_redefining_it` |
| P3-X04 | Placement | The heading occurs exactly once, inside `## Agent Dispatch Contract`, after `### Context Hub Lite optional planner delivery` and directly before `### Return channel declaration`. | auto |
| P3-X05 | Terms | The subsection uses "fallback" only for the measurement line of the runtime contract and contains no instruction to wait for P1 or P2. | replay |
| P3-X06 | Insert-only | `git diff --numstat cf9267f -- .agents/orchestration/contracts/DISPATCH_CONTRACT.md` shows 0 deleted lines. | git output |
| P3-X07 | No masking of Phase 2 literal checks | The new subsection contains none of these literals, which the Phase 2 text tests look for anywhere in the section: `select_optional_context.py`, `--mandatory-ref`, `--runtime-kind omp`, `--consumer-role planner`, `context_hub=selective_v1; approval_ref=`, `jev_optional_dispatch=shadow_v1`, `wf_feature_development`, `wf_bug_resolving`, `wf_quick_update`, `TARGETED_EXPLORATION`. `context_hub_sample=baseline` is allowed: its Phase 2 sentence is pinned separately at line 1610 of the test file. The loose regular-expression patterns of those tests are not part of this clause. | auto |
| P2-D01 | Paste position (CHG-018; VP-018) | The Phase 2 subsection says the emitted selector block is placed directly after the last mandatory References row, with no blank line or other text between. It fails if this is stated only outside the Phase 2 subsection. | auto |

### VP-010, VP-011, VP-012 — projection onto the contract text

- **VP-010 (REQ-023).** Given the revised `DISPATCH_CONTRACT.md`, when the tester judges the new subsection, then P3-S01, P3-S02, P3-S03, P3-S04, P3-S05, P3-S06, P3-S07, P3-S08, P3-S09, P3-S10, P3-S11 and P3-X01, P3-X02, P3-X03, P3-X04, P3-X05, P3-X06, P3-X07 pass. Level: contract. Impact targets: cohort membership rules, sample note form.
- **VP-011 (REQ-024).** Given the same text, then P3-E01, P3-E02, P3-E03, P3-E04, P3-E05, P3-E06, P3-E07 pass and replay rows R-01, R-02, R-03, R-04, R-05, R-06 give the expected results. Level: contract plus manual arithmetic. Impact targets: evaluation rules.
- **VP-012 (REQ-025).** Given the same text, then P3-T01, P3-T02, P3-T03, P3-T04, P3-T05, P3-T06, P3-T07, P3-T08 pass and replay rows R-07, R-08, R-09, R-10 give the expected results. Level: contract plus manual arithmetic. Impact targets: token definition, role and session attribution.

Evidence for all three: the clause table, the replay worksheet, and under A6 the unittest result of the CHG-020 methods. The synthetic numbers below are inputs for the replay. They are not a cohort and complete no requirement.

### Replay of the numerical examples

For each row the tester derives the result using only sentences of the new subsection and, for what counts as a gap, the linked runtime-contract section. The tester cites the sentence used for each step. A row passes when the derived result equals the expected result. A row fails when the result differs, or when a step needs a rule the text does not contain. A missing rule is reported as a `production_code` failure against the contract text; the tester does not fill it in. In every row each group has 10 measurable workflows unless the row says otherwise.

| Row | Given | Expected result |
|---|---|---|
| R-01 | Baseline: 20 gaps in 20 planner dispatches. Pilot: 14 gaps in 20. | Rates 1.00 and 0.70. Relative reduction (1.00 − 0.70) / 1.00 = 30%. The reduction criterion is met; the bound is inclusive. |
| R-02 | R-01, token means 1000 (baseline) and 1150 (pilot), every type present in both groups, no type with a higher pilot rate, no guard regression. | Token increase 15%. The token criterion is met; the bound is inclusive. Expand is satisfied. |
| R-03 | R-02 with a pilot token mean of 1151. | Increase 15.1%. The token criterion is not met. Expand is not satisfied. Stop does not apply, because the pooled rate fell. The user decides. |
| R-04 | Baseline 20 in 20. Pilot 20 in 20, and separately pilot 22 in 20. | The pooled rate does not fall in either case. Stop. |
| R-05 | Baseline 20 in 20. Pilot 16 in 20. Other criteria met. | Reduction 20%. Neither Expand nor Stop. The text names no third verdict; the unmet criterion is shown and the user decides. |
| R-06 | R-01 with one of: (a) one represented type has a higher pilot rate; (b) a guard regression; (c) a type is present in one group only; (d) a gap log is incomplete. | (a), (b): Expand is not satisfied; the user decides. (c), (d): the affected criterion is not evaluable, Expand cannot be established, and no percentage is produced for it. |
| R-07 | One usage-bearing message record with `input=4`, `cacheRead=33067`, `cacheWrite=10` and a `totalTokens` value. | It contributes 33081. Not 4, and not the `totalTokens` value. |
| R-08 | Dedicated main session: message A (4, 33067, 10), message B (10, 100, 0), one `model_usage` record. Planner child 1: one message (5, 200, 20). Planner child 2, a redispatch: one message (1, 50, 0). Explorer child: one message (1000, 1000, 1000). Tester child: one message (7, 7, 7). Triples are input, cacheRead, cacheWrite. | Workflow value = 33081 + 110 + 225 + 51 = 33467. The `model_usage` record, the explorer message and the tester message add nothing. Each message is counted once. |
| R-09 | R-08, but (a) the message of planner child 2 has no `cacheWrite` value and the provider does not say it is zero; or (b) the main session also contains a second workflow and the boundary is unclear. | The workflow's token value is null in both cases. Not 33467 and not a partial sum. |
| R-10 | A pilot group with 10 completed workflows, one of which has a null token value. | That workflow is not measurable. It is reported as an exclusion with its reason and does not count. The group has 9 measurable workflows and sampling continues. The workflow is not relabelled. |

Not replayed, because spec DEC-014 leaves both undecided: whether Stop applies with a zero baseline rate, and which workflows are pooled when a group exceeds 10. The tester asserts nothing about either.

### VP-017 — FR-001 relaxation

Level: contract test artifact. Source: finding FR-001; verification of REQ-018 (VP-014) and REQ-019 (VP-015). Impact targets: Phase 2 clause checks, CI enrollment check. The cases below are executable subtests in `ContextHubPhase2ContractTests`, each on an in-memory copy. "Missing" means the check reports that obligation or that suite as missing.

Delivery clauses. The three obligations are: repetition (the `--mandatory-ref` flag is given once per mandatory path), base path (each argument is a base file path, and section or line selectors are not passed), and no authorization (selector success or failure is not dispatch authorization).

- F-01. Given the real "Agent Dispatch Contract" section, when the clause check runs, then nothing is missing.
- F-02. Given a copy in which `repeat the flag for every actual mandatory path` reads `give the flag once for each actual mandatory path`, then nothing is missing.
- F-03. Given a copy in which ` (not section/line selectors)` reads `; do not pass section/line selectors`, then nothing is missing.
- F-04. Given a copy without the sentence that contains `repeat the flag for every actual mandatory path`, then nothing is missing: the other repetition statement remains. Given instead a copy in which only the word `repeated` before `--mandatory-ref` is removed, then nothing is missing either.
- F-05. Given a copy in which ``repeated `--mandatory-ref` arguments, one base file path per argument`` reads ``a `--mandatory-ref` argument holding a base file path`` and the clause `repeat the flag for every actual mandatory path` is removed, then repetition is missing and nothing else.
- F-06. Given a copy in which `(not section/line selectors)` is removed and nothing replaces it, then base path is missing and nothing else.
- F-07. Given a copy in which every statement of one obligation is removed from the Phase 2 subsection and the same text is added under an unrelated `###` heading at the end of the section, then that obligation is missing. This holds for each of the three obligations.
- F-08. Given a copy without the sentence that says selector success or failure is not dispatch authorization, then no authorization is missing.

CI enrollment. The three suites are `test_prune_runtime_artifacts.py`, `test_accept_context_handoff.py` and `test_select_optional_context.py`. A suite is enrolled when at least one step that is not commented out runs unittest with that exact file name and no glob.

- F-09. Given the real workflow file, then no suite is missing.
- F-10. Given a copy in which the step of one suite is changed in one of these ways, then no suite is missing:
  - the pattern is in single quotes;
  - a comment line stands between the `- name:` line and the `run:` line;
  - the step has no name and starts with `- run:`;
  - ` && echo done` follows the command;
  - `-p` and its value come before `-s .agents/tests`;
  - the interpreter is `python3 -B`;
  - the command is the only line of a `run: |` block.
- F-11. Given a copy in which the step of one suite is changed in one of these ways, then exactly that suite is missing. This holds for each of the three suites:
  - the step, name line and run line, is deleted;
  - the run line is commented out;
  - the file name is replaced by a glob such as `test_select_*.py`;
  - the run command becomes `echo "<file name>"`, so the name is present and unittest is not run.
- F-12. Not asserted either way; the tester adds no case for these: a direct file-path invocation without `discover`, step or job `if:` conditions, and malformed YAML. The existing exactly-once assertion on the real workflow file may stay; no duplicate-step case is added. The existing decoy that replaces a name line with a comment leaves a second `run:` key in the previous step, which is malformed; it is removed, not converted.

Expected result: F-01 to F-11 pass as executable subtests. The existing deletion proofs remain and pass. The assured-binding tests, the forbidden-string test, lines 1598 and 1610, and every replay test are unchanged. `git status` shows that the tester changed only the test file.

Evidence: unittest output for the class with the subtest names, the diff of the test file, and the reviewer's static check that no deletion proof was removed.

### VP-018 — Paste position clause (carried candidate 2)

Level: contract. Requirements clarified: REQ-017, REQ-019. Impact target: composition of the planner References section.

Given the revised contract, when the tester judges the Phase 2 subsection, then P2-D01 passes, the sentence that begins "On exit 0" is unchanged, and P3-X06 passes. The existing composition replays already insert after the last table row and pass unchanged: `test_vp015_composition_replay_keeps_conditional_rows_one_contiguous_table_when_gaps_follow` and `test_vp015_references_helpers_ignore_pipe_lines_inside_a_fenced_gap_block`. The new paragraph matches neither the assured-binding pattern nor a delivery-clause pattern, so both deletion proofs still find each sentence once. Evidence: clause row, unittest output, git numstat.

### Regression selected for this instance

- **VP-013** is selected: `DISPATCH_CONTRACT.md` is in its `impact_paths`. Policy and expected results are unchanged: `impact_based`, `fresh_required`. Relevant targets for this delta: the mandatory dispatch preflight wording and the static readers of the dispatch contract.
- **VP-014** is selected: `DISPATCH_CONTRACT.md` is in its `impact_paths`. For this instance the expected result is: existing markers and pointers remain valid; the three P1 and P2 suites stay enrolled; no new test file exists, so no CI step is added; `.github/workflows/agent-contracts.yml` is unchanged. The Revision 3 sentence about selector enrollment describes WF-CTXHUB-002.
- **VP-015 and VP-016** are re-run as regression: CHG-019 and CHG-020 change their test class, and CHG-018 inserts a paragraph into the subsection VP-015 reads. Expected result: every existing method of `ContextHubPhase2ContractTests` passes, apart from the methods CHG-019 rewrites, which pass in their new form.

The orchestrator derives the execution groups from the actual delta. `ContextHubProcedureContractTests` (runtime contract) must also stay green; `RUNTIME_CONTRACT.md` is not changed.

### verification_mapping — projection for WF-CTXHUB-003

Each row is one indivisible PRE obligation. The rows PRE-O-010, PRE-O-011 and PRE-O-012 supersede the earlier rows with the same IDs for this workflow only. Zero-obligation rationale: null. No partition proposal; one tester, sequential. `artifact_action` refers to artifacts, never to evidence reuse. VP-013, VP-014, VP-015 and VP-016 are POST-only here and are outside this mapping.

| pre_obligation_id | requirement_or_case_ids | observable_surface | expected_result | existing_check | coverage_gap | artifact_action | source_ref |
|---|---|---|---|---|---|---|---|
| PRE-O-010 | REQ-023; VP-010 | Sampling text of the new subsection | Clauses P3-S01 to P3-S11 and the cross-cutting clauses pass as defined above | Only the baseline-exclusion sentence is checked, in `test_vp015_dispatch_procedure_states_actual_runtime_consumer_and_exact_opt_in_and_jev_rules` | No check of any sampling clause | extend `test_contract_validators.py` (auto clauses); replay evidence for the rest | spec DEC-006, DEC-013, DEC-014 |
| PRE-O-011 | REQ-024; VP-011 | Evaluation text of the new subsection | Clauses P3-E01 to P3-E07 pass; rows R-01 to R-06 give the expected results | null | No check of thresholds or verdict rules in the contract | extend (auto clauses); replay evidence | spec DEC-008, DEC-014 |
| PRE-O-012 | REQ-025; VP-012 | Token attribution text of the new subsection | Clauses P3-T01 to P3-T08 pass; rows R-07 to R-10 give the expected results | null; `test_tester_stage.py:test_vp005_usage_json_records_only_supplied_values` is a precedent only | No check of the token definition or the null rule in the contract | extend (auto clauses); replay evidence | spec DEC-007, DEC-013 |
| PRE-O-015 | Finding FR-001; VP-017 | Phase 2 clause checks and CI enrollment check in the test file | F-01 to F-11 hold; both Hub contract test classes are green before and after the change | `test_vp015_dispatch_procedure_selects_with_the_final_mandatory_paths_then_appends_conditional_only`, `test_vp015_scoped_delivery_clause_checks_fail_when_the_subsection_sentence_is_absent`, `test_vp014_ci_runs_prune_accept_and_selector_suites_as_separate_per_file_discover_steps`, `test_vp014_ci_enrollment_check_fails_when_a_step_is_absent_or_only_implied` | These fail on F-02, F-03 and F-10 and treat two harmless CI forms as a missing suite | extend (modify the existing methods and helpers) | final-review.json FR-001; spec DEC-015 |
| PRE-O-016 | REQ-017, REQ-019; VP-018 | Paste position text in the Phase 2 subsection | P2-D01 passes; the "On exit 0" sentence is unchanged | The layout sentence is checked at line 1598; the composition replays model the position but no check requires the contract to state it | The contract does not state the position | extend (auto clause); replay evidence | spec DEC-015; final-report-phase2.md limits |

The literal clause IDs behind "P3-S01 to P3-S11", "P3-E01 to P3-E07", "P3-T01 to P3-T08", "F-01 to F-11" and the replay rows are listed in the tables and lists above. Under the A6 alternative the `artifact_action` of PRE-O-010, PRE-O-011, PRE-O-012 and PRE-O-016 becomes procedural evidence only, with no test source change.

### What PRE can observe before the contract text exists

- Both Hub contract test classes run green on the unchanged contract. This is the baseline for C5.
- After CHG-019, F-01 to F-11 run and pass. They do not depend on the new contract text, so `passed` is the expected PRE observation. It is readiness data, not final evidence.
- The CHG-020 assertions for the new subsection and for P2-D01 fail by assertion, because the subsection and the paragraph are absent: `expected_red`. An error other than an assertion failure, or a skip, is a test artifact defect.
- P3-X03 passes before the change and must keep passing.
- The clause table and the replay rows cannot be judged: there is no text. PRE records their inputs and expected results as `not_executed`.
- P3-X06 and P3-X07 can only be checked after implementation.

### Commands and evidence

Owner instructions, not planner results:

```text
python -B -m unittest discover -s .agents/tests -p "test_contract_validators.py" -v
python -B .agents/scripts/validate_agent_contracts.py
python -B .agents/scripts/validate_workflow_contracts.py
python -B .agents/scripts/validate_test_scope_selector.py
python -B .agents/scripts/validate_runtime_state.py
git diff --numstat cf9267f -- .agents/orchestration/contracts/DISPATCH_CONTRACT.md
git status --short
```

For VP-013 the orchestrator may also select the existing runtime-state, tester-stage and dispatch-preflight suites, read-only. Final results need exit 0, unittest OK with the selected assertions executed, and no skip counted as a pass. PRE results are not final evidence. Evidence from before the contract change is not fresh after it. Implementer validation evidence is described in the implementation plan; there is no compile step.

Estimated tester design effort: about 45 minutes in one file and one class (FR-001 relaxation about 25, clause assertions about 20). The replay worksheet is execution, not design.

Non-goals: executing TASK-011 or TASK-012, a live smoke run, any token capture tool, a YAML parser dependency, a Markdown renderer, proving CI execution, tests for helpers that exist only to support these checks, and any change to the pins not named in spec DEC-015.
