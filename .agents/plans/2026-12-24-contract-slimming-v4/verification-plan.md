# Contract slimming v4 — verification plan

Use the [spec](spec.md) for membership and the [tasks](tasks.md) for ownership. Main selects each cycle from actual impact. All cases below are direct acceptance, including the requested matrix. Tester collects evidence, not the later review verdict.

```json
{"planning_trace_version":1,"verification_plan":{
"objective":"Measure actual reading, check growth warnings and loading failures, and account for original rules and consumers.",
"source_acceptance_criteria":["REQ-001","REQ-002","REQ-003","REQ-004","REQ-005","REQ-006","REQ-007","REQ-008","REQ-009","REQ-010","REQ-011","REQ-012","REQ-013"],
"environment":{"prerequisites":["Approved isolated tree, repository Python and Git, temporary fixtures, retained originals at d89ec8c and baseline at 821fc4a"],"constraints":["Use a clean test environment without retained runtime data, especially for recursive Markdown readers. Never use live records as fixtures.","Edit only .agents/tests/test_contract_validators.py."]},
"cases":[
{"id":"VP-001","requirement_refs":["REQ-001","REQ-002","REQ-003","REQ-004"],"objective":"Measure identical route sets","level":"contract","mandatory":true,"selection_policy":"always","freshness_policy":"fresh_required","impact_targets":["cold reading","guide contents"],"risk_tags":["shared contract"],"triggers":[],"setup":["Retain both trees and spec matrix"],"inputs":"22 cells, guide and workflow pairs","steps":["Compare reported rows with independent membership and byte sums. Inspect guide scope and compute percentages."],"expected_result":"Exactly 22 unique cells with complete distinct members, LF totals and correct signed deltas. Guide contains only its specified responsibilities. Before and after use the same files.","evidence_required":["Guide and per-cell members, byte counts, references, differences, percentages and exceptional additions"]},
{"id":"VP-002","requirement_refs":["REQ-003"],"objective":"Distinguish growth from a validation failure","level":"contract","mandatory":true,"selection_policy":"always","freshness_policy":"fresh_required","impact_targets":["CLI diagnostics and exit"],"risk_tags":[],"triggers":[],"setup":["Isolate valid fixtures"],"inputs":"Below, equal, +1 byte, larger growth, multibyte content, LF and CRLF","steps":["Apply the warning protocol to every cell"],"expected_result":"All valid sizes exit 0 with success. Exactly one growth warning per positive delta names route, workflow and exact bytes. No growth warning otherwise. Newline styles agree. Heading warnings remain independent.","evidence_required":["Fixture inputs, rows, warning sets, output and exits"]},
{"id":"VP-003","requirement_refs":["REQ-004","REQ-005","REQ-008"],"objective":"Reach each owner before use","level":"contract","mandatory":true,"selection_policy":"always","freshness_policy":"fresh_required","impact_targets":["loading conditions","companion ownership","adapter and child links"],"risk_tags":["child context"],"triggers":[],"setup":["Inventory live readers and use isolated mutations"],"inputs":"Guide, all direct contracts, workflows, adapters and referenced anchors","steps":["Apply the loading protocol. Walk ordinary delivery and each exceptional trigger."],"expected_result":"No normal action needs C. Exceptions load C before action. Each owner has a real row and classification. Links resolve to the intended rule. Structural mutants exit 1 for the intended fault. Equivalent labels pass.","evidence_required":["Source and destination locations, trigger walk and mutation results"]},
{"id":"VP-004","requirement_refs":["REQ-006","REQ-007"],"objective":"Check complete ledger coverage","level":"contract","mandatory":true,"selection_policy":"always","freshness_policy":"fresh_required","impact_targets":["section retention","safety obligations"],"risk_tags":["authorization","replay"],"triggers":[],"setup":["Join unit 1, A and B evidence by original location"],"inputs":"Original and delivered text, all SO occurrences and 72 comparison items","steps":["Reconcile each disposition, reference, destination, audience and loading point with the ledger protocol"],"expected_result":"Every section has one supported disposition. Every SO occurrence reaches a rule before use. All 72 items have evidence. No missing record or unexplained loss.","evidence_required":["Section and SO coverage, comparison counts, conflicts and gaps"]},
{"id":"VP-005","requirement_refs":["REQ-009","REQ-006"],"objective":"Retire only affected editorial checks","level":"contract","mandatory":true,"selection_policy":"always","freshness_policy":"fresh_required","impact_targets":["validator pins","adverse fixtures"],"risk_tags":[],"triggers":[],"setup":["Collect original pin table and current changes"],"inputs":"Validator and test deltas plus matrix logs","steps":["Join changed pins to ledger keys. Check applicable negative outcomes."],"expected_result":"Every changed pin has a justified disposition. Equivalent prose passes except protected syntax. State, transition, approval and companion negatives reject for the intended reason.","evidence_required":["Pin references and negative results"]},
{"id":"VP-006","requirement_refs":["REQ-010","REQ-013"],"objective":"Preserve parsed contracts and backup retirement","level":"regression","mandatory":true,"selection_policy":"always","freshness_policy":"fresh_required","impact_targets":["state-model parser","fingerprints","backup consumers"],"risk_tags":["public contract"],"triggers":[],"setup":["Retain original model bytes and projections"],"inputs":"Four models, actual delta and backup inventory","steps":["Compare models, protected surfaces and fingerprints. Check backup paths and references."],"expected_result":"All four projections and bytes match. Protected interfaces are unchanged. Only the three approved backups disappeared and no active references remain.","evidence_required":["Projection pairs, identities, scoped delta and search results"]},
{"id":"VP-007","requirement_refs":["REQ-012","REQ-003"],"objective":"Check maintenance instructions","level":"contract","mandatory":true,"selection_policy":"always","freshness_policy":"fresh_required","impact_targets":["maintenance and capability guidance"],"risk_tags":[],"triggers":[],"setup":["Retain original guidance"],"inputs":"R checklist, contract-loading.md and delivered output","steps":["Compare both documents with observed reporting and inspect live references"],"expected_result":"Both explain seven routes, distinct LF bytes, literal delivered references, warning-only growth and reviewed updates with reasons and before/after values. No contrary live guidance. Fingerprints remain raw.","evidence_required":["Locations and policy comparison"]},
{"id":"VP-008","requirement_refs":["REQ-011","REQ-010","REQ-013"],"objective":"Verify named consumers","level":"regression","mandatory":true,"selection_policy":"always","freshness_policy":"fresh_required","impact_targets":["validator CLI and matrix consumers"],"risk_tags":["shared contract"],"triggers":[],"setup":["Retain narrow PRE results"],"inputs":"Final integrated tree","steps":["Run the matrix once. Attribute failures against available baselines."],"expected_result":"Four validators and 22 nonempty suites exit 0 without failures, errors or omitted mandatory checks.","evidence_required":["Revision, versions, command output, exits, counts, skips and attribution"]}
],
"execution_order":["VP-008","VP-001","VP-002","VP-003","VP-004","VP-005","VP-006","VP-007"],
"verification_mapping":[
{"pre_obligation_id":"PRE-O-001","requirement_or_case_ids":["REQ-001","REQ-002","REQ-003","REQ-004","VP-001","VP-002"],"observable_surface":"Workflow validator CLI and guide membership","expected_result":"Given valid equivalent trees, validation reports the 22 distinct LF sums and fixed references. Only growth warns with identity and exact bytes. Equality and +1 both exit 0 with success.","existing_check":"ContractValidatorTests size methods 1–4 listed below, lines 459–548","coverage_gap":"Replace obsolete failing size assertions with growth diagnostics and arbitrary-size parity.","artifact_action":"extend","source_ref":"spec.md Route contract"},
{"pre_obligation_id":"PRE-O-002","requirement_or_case_ids":["REQ-004","REQ-005","REQ-008","VP-003"],"observable_surface":"Guide, companion registry and adapter destinations","expected_result":"Given ordinary delivery, the reader finds all rules without C. Actual exceptions require C. Missing classification, owner, row or linked target fails. Relabeling alone passes.","existing_check":"ContractValidatorTests methods 5–7 below and test_workflow_validator_rejects_missing_required_appendix_and_displaced_row","coverage_gap":"No new test. Retain expected reds and walk timing manually after integration.","artifact_action":"reuse","source_ref":"spec.md REQ-004, REQ-005 and REQ-008"},
{"pre_obligation_id":"PRE-O-003","requirement_or_case_ids":["REQ-006","REQ-007","VP-004"],"observable_surface":"Original operator and child instructions","expected_result":"Given d89ec8c, retain every source section and SO location for comparison. Every occurrence must retain its meaning and reach the correct role before action.","existing_check":"Unit 1 ledger and section protocol below against retained original files","coverage_gap":"A and B ledger parts are due after implementation. No scripted semantic proxy.","artifact_action":"reuse","source_ref":"spec.md REQ-006 and REQ-007"},
{"pre_obligation_id":"PRE-O-004","requirement_or_case_ids":["REQ-009","VP-005"],"observable_surface":"Affected pins and retained refusals","expected_result":"When a wording dependency changes, retain its rule and location. State, transition, approval and companion faults still fail on their actual defects.","existing_check":"ContractValidatorTests.test_workflow_validator_rejects_allowed_event_transition_drift, test_workflow_validator_requires_explicit_user_approval_guard and companion negatives","coverage_gap":"Record size test changes now and remaining validator dispositions after B.","artifact_action":"reuse","source_ref":"spec.md REQ-009"},
{"pre_obligation_id":"PRE-O-005","requirement_or_case_ids":["REQ-010","REQ-011","VP-006","VP-008"],"observable_surface":"CLI, readers and state-model parser","expected_result":"On untouched main record four passing validators, three nonempty reader runs with only the seven listed expected red methods, and four complete matching model projections. Investigate every difference.","existing_check":"Matrix commands 1–7 and ContractValidatorTests.test_state_model_projections_and_bytes_match_the_pinned_originals","coverage_gap":"A fresh workflow baseline is required.","artifact_action":"reuse","source_ref":"spec.md REQ-010 and REQ-011"},
{"pre_obligation_id":"PRE-O-006","requirement_or_case_ids":["REQ-012","VP-007"],"observable_surface":"Operator and maintainer guidance","expected_result":"Given the original checklist and capability, retain their policy text for comparison. Final guidance must describe all seven routes, LF counting, warning-only growth and reviewed reference changes.","existing_check":"ContractValidatorTests.test_kgf_normative_contract_and_checklist_semantics plus manual comparison of R maintenance and contract-loading.md","coverage_gap":"Compare actual output after B, without a new wording check.","artifact_action":"reuse","source_ref":"spec.md REQ-012"}
],
"pre_units":[{"unit_id":"slim-pre","vector_ids":["PRE-O-001","PRE-O-002","PRE-O-003","PRE-O-004","PRE-O-005","PRE-O-006"],"selector":"Matrix commands 1–7 before edits, then mapped size, loading, adapter and retained negative checks with the source snapshots","inputs":[".agents/orchestration/ORCHESTRATOR.md",".agents/orchestration/contracts/*.md",".agents/orchestration/contracts/archived/*.md",".agents/orchestration/wf_*/*.md",".agents/scripts/*.py",".agents/tests/*.py",".agents/agent_instructions/**/*.md",".agents/skills/**/*.md",".agents/domain/**/*.md",".agents/maintenance/**/*.md",".omp/**/*.md",".codex/**/*.md",".claude/**/*.md"],"test_write_scope":[".agents/tests/test_contract_validators.py"],"required":true}],
"zero_obligation_rationale":null,"non_goals":["New files or dependencies, runner changes, semantic deletion tests, replacement prose pins and runtime migration"]}}
```

## PRE baseline and test edits

Run only commands 1–7 on untouched `821fc4a` before edits. The seven expected red methods below are predictions, not observed results. They belong to `ContractValidatorTests` in `.agents/tests/test_contract_validators.py`. Capture actual methods and causes, not just failure counts.

1. `test_cold_read_cells_report_independent_totals_membership_baselines_and_bounded_caps` — keep independent sets and sums. Check reported references and deltas.
2. `test_cold_read_cap_equality_passes_and_one_byte_over_fails_for_every_cell` — change to silent equality and a +1 warning with success for every cell.
3. `test_crlf_and_lf_trees_agree_on_every_cell_and_on_the_boundary` — compare warnings as well as totals and status.
4. `test_guide_is_limited_to_10000_lf_bytes_independently_of_the_route_caps` — delete. Guide growth counts only through its cells.
5. `test_every_direct_contract_has_a_real_loading_row_and_unclassified_siblings_fail` — retain. Missing JEV, F and G rows and sibling enforcement.
6. `test_context_hub_appendix_is_registered_loaded_once_and_linked_once_from_dispatch` — retain. H is absent.
7. `test_adapter_consumer_links_are_validated_by_destination_not_label` — retain. Adapter validation is missing.

Rename revised methods to reflect outcomes. Remove `GUIDE_CEILING` and obsolete `CELL_SPECS` values. Adapt `clean_cells`, `assert_cold_read_outcome`, fixtures and the interface comment. Keep independent `ROUTE_OWNERS`. Keep heading, model, appendix, state, transition, approval and companion checks. Do not edit the selector suite. After edits run mapped checks only. Expect missing 22-row reporting and methods 5–7 to remain red through A. Missing imports, fixture errors or crashes are not approved reds.

One required sequential unit. Return exact mapping IDs and expected results, a restricted manifest with one entry per obligation, repository-root evidence paths, snapshot, token, report and dispositions. Use no flow mappings in that manifest. The envelope key is `result_contract`. Existing artifacts can be reused. Previous workflow results, PRE results and implementation feedback cannot prove final acceptance.

PRE `slo_minutes: 40` includes an estimated 20–25 minutes for test design and revision. The narrow baseline measured about two minutes. `test_contract_validators.py` measured 110–220 seconds. TESTING `slo_minutes: 120` covers fresh execution and reconciliation. The matrix duration is unmeasured. Track runner time separately. On overrun notify the user and continue waiting. Never truncate checks or cancel for time.

## Measurement and warning protocol

- Enumerate membership independently from the spec. Sum unique path lengths with only CRLF folded to LF. Multibyte characters count encoded bytes. Compare the guide and all 22 cells on `d89ec8c` and delivery. Report before, after, after/before × 100 and savings. Include F/G and U on both sides wherever specified. Repeated references add nothing. Record triggered extras separately.
- Read references from the report, never hard-code them in tests. Check the same references survive fixture edits. Compute expected deltas and the full set of warnings independently, including shared members. A valid tree may start above any reference. Never require the live tree to match or stay below a reference. Verify initial literal provenance once from B's delivery evidence, not as a permanent equality test.
- Use isolated `--root` fixtures. Exercise real CLI output and success on unchanged and enlarged trees. Append inert bytes and verify exact increases only in containing cells. For boundary cases use fixture-local controlled references if the original totals already exceed the reference. For example, bind a temporary copy of the reference table to the measured fixture totals, then vary one member by one byte. Include a reference one byte above the measured total. Never modify committed values or rely on negative padding. Compare corresponding LF and CRLF rows and growth warnings. Check `test_coded_heading_still_only_warns` independently.

## Loading and consumer protocol

- Check each direct sibling, explicit exclusion and workflow pair. Reject an unclassified addition, missing registration, absent or duplicate condition, blank, duplicate, fenced or displaced row, wrong or multiple owner links and copied long line or normalized paragraph. Exclude archives from discovery. Keep the existing diagnostic checks. A size warning cannot explain a structural rejection.
- Walk first admission, one declared PRE unit, writer, approved ordinary handover, successful return, completion and exit inventory without C. Verify exceptional read-before-action against the trigger list in the implementation plan. Check optional H, nesting, partition and JEV access before evaluation. Include C for exceptional recovery and multi-unit PRE. A link alone does not prove timely access.
- Inventory O, direct contracts, workflows and models. Check consumers under `.agents/agent_instructions`, `.agents/skills`, `.agents/domain`, `.agents/maintenance`, `.omp`, `.claude` and `.codex`. Include `.omp/WORKFLOW_ROUTER.md`, `.omp/extensions/jev/README.md`, `.claude/ORCHESTRATOR.md` and `.codex/ORCHESTRATOR.md`. Resolve source-relative, same-file, reference, inline and HTML links, explicit anchors, duplicate slugs, encoding and non-Markdown path consumers. Exclude fenced examples. Record unresolved candidates individually.
- Break adapter targets and fragments in isolation. Require the intended destination in diagnostics. Relabeling passes. Inspect explorer metadata, planner trace and both knowledge sections, scoped audit, OMP admission, tester appendices, producer results and nested roles. Preserve maintenance fragment multiplicities including F03.

## Section and pin ledger

Main retains original bytes and unit evidence, not new repository ledgers. Start with `.analysis/contract-slimming-v4-u1-ledger.md` and `.analysis/contract-slimming-v4-pin-table.md`. Ignore superseded size advice. The draft ledger is not acceptance. Merge A's R/C and B's O/D/H, unchanged siblings and remaining validator rows. Include earlier test and selector dispositions. Refresh references after repairs.

Key each original section by path, heading hierarchy and line range. Include introductions, unheaded clauses, nested headings, tables, examples and hidden anchors. Give each one disposition: kept, condensed, moved, duplicate or removed. Split mixed clauses under that key. Record unit, rule, each SO occurrence, destination and lines or retirement proof, reader, action, loading row, command, fields, polarity, exceptions, links and pin justifications. A code guard alone does not prove retirement. Retain uncertain rules. Join each changed pin by file, line, symbol, rule and disposition. Check all 72 comparison decisions, including overlaps, and the three recorded conflicts. Coverage is not a semantic verdict.

|SO|Owner and required meaning before action|
|---|---|
|SO-01|R: prepare, arm, claim once. Only the fresh claimant issues one native task.|
|SO-02|R: after reply loss use `operation` first. Replay never relaunches.|
|SO-03|R: unresolved work blocks dispatch and transition. Doubt forbids redispatch.|
|SO-04|R: obey `operation_outcome.action` before retry. `retry_safe` defaults false. Hold on false, missing or ambiguous outcomes.|
|SO-05|O: absent v6 host capability blocks setup on every runtime. No manual fallback.|
|SO-06|O: require explicit user approval before production or test mutation. Preserve later gates.|
|SO-07|R: reserve PRE retry IDs before approval. `amend-staging-schedule` needs separate approval and never expands budget.|
|SO-08|R: bind exact approved paths and digests. Changed bytes require review.|
|SO-09|R: show the exact verification diff. Obtain separate consent and plan approval.|
|SO-10|D: pass artifact preflight at `tester_stage` open before tester launch. Neither grants dispatch authority.|
|SO-11|R: reconcile mutations with actual armed dispatch baseline before indexing, never an aggregate substitute.|
|SO-12|O: silence proves nothing. Never invent result, blocker cause, veto, no-start or terminal.|
|SO-13|O: retired profiles are read-only. No enrollment, resume, correction or dispatch.|
|SO-14|C: require user-consented host `cancel` for delivery. No ordinary `transition-publish` cancellation. Preserve standalone exception.|
|SO-15|R: on `registry_conflict` or `successor_reapproval` preserve evidence and hold. No repin or automatic successor. Require explicit approval.|
|SO-16|T: initial PRE required. Preserve preparation and re-entry distinctions. PRE and `implementation_feedback` never prove final success.|
|SO-17|T: `draft` or nonempty `unresolved_cases` blocks tester dispatch.|
|SO-18|D: enforce role-specific write intent, scope and baseline before dispatch and at return.|
|SO-19|R: completed review advances `review_cycle` once via finalization only.|
|SO-20|O: never hand-edit runtime or reconstruct prior evidence before publication.|
|SO-21|R/C: rewording, occurrence and missing metrics never reset attempts or limits. Keep grant and no-start distinctions.|
|SO-22|V: opt-in debt requires independent core check and individual user decisions, never blanket or silent consent.|

## Command matrix

Run from the repository root. PRE uses the first seven only. Run all 26 once in final TESTING. Reuse that run's logs across cases. For a failure without a baseline, run only that suite on `821fc4a`, also on `d89ec8c` if unit 1 may be responsible. Record and classify every failure as production, test artifact, environment/tooling, plan gap or unknown. Never waive an old failure.

```bash
python -B .agents/scripts/validate_workflow_contracts.py
python -B .agents/scripts/validate_runtime_state.py
python -B .agents/scripts/validate_agent_contracts.py
python -B .agents/scripts/validate_test_scope_selector.py
python -B -m unittest discover -s .agents/tests -p test_contract_validators.py
python -B -m unittest discover -s .agents/tests -p test_test_scope_selector_contract.py
python -B -m unittest discover -s .agents/tests -p test_knowledge_documentation.py
python -B -m unittest discover -s .agents/tests -p test_contract_fingerprints.py
python -B -m unittest discover -s .agents/tests -p test_dispatch_assurance.py
python -B -m unittest discover -s .agents/tests -p test_validate_subagent_dispatch.py
python -B -m unittest discover -s .agents/tests -p test_check_dispatch_return.py
python -B -m unittest discover -s .agents/tests -p test_runtime_state_schema.py
python -B -m unittest discover -s .agents/tests -p test_runtime_state_publication.py
python -B -m unittest discover -s .agents/tests -p test_workflow_lifecycle_smoke.py
python -B -m unittest discover -s .agents/tests -p test_accept_context_handoff.py
python -B -m unittest discover -s .agents/tests -p test_select_optional_context.py
python -B -m unittest discover -s .agents/tests -p test_tester_stage.py
python -B -m unittest discover -s .agents/tests -p test_run_cached_check.py
python -B -m unittest discover -s .agents/tests -p test_check_result_contract.py
python -B -m unittest discover -s .agents/tests -p test_knowledge_bootstrap.py
python -B -m unittest discover -s .agents/tests -p test_knowledge_core.py
python -B -m unittest discover -s .agents/tests -p test_knowledge_runtime.py
python -B -m unittest discover -s .agents/tests -p test_knowledge_default_activation.py
python -B -m unittest discover -s .agents/tests -p test_knowledge_round2.py
python -B -m unittest discover -s .agents/tests -p test_knowledge_crash_recovery.py
python -B -m unittest discover -s .agents/tests -p test_knowledge_candidate_integration.py
```

For adopted scoped groups retain snapshot, exact mapped method IDs, `expected_test_ids` and reason for named-file expansion. Discovery alone does not satisfy scoped coverage. Use `python -B .agents/scripts/run_scoped_tests.py --plan <execution-plan.json> --group <group-id> --output <evidence.json>` then `python -B .agents/scripts/validate_test_scope_selector.py --root . --execution-plan <execution-plan.json> --evidence <evidence.json>`.

Use retained snapshots for the additional read-only comparisons. Check `contract_fingerprints.py --json` covers O and every direct sibling including delivered H. Raw hashes distinguish line endings. Compare nonempty `workflow_definition` name, states, ordered edges including duplicates and parsed template JSON against originals. Inspect tracked, staged, unstaged and untracked delivery changes. Check backup absence, literal and constructed consumers outside historical evidence. Record denied checks as gaps, not passes.
