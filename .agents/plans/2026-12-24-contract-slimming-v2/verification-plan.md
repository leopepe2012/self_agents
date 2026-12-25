# Contract slimming v2 — verification contract

[Spec](spec.md) defines file tags, cells, hard limits and dispositions. [Tasks](tasks.md) defines write boundaries. Main selects the actual cycle and retains evidence; tester owns baseline, test edits and final execution. All eight cases are mandatory direct acceptance, including the explicitly requested regression matrix. No inferred optional coverage.

```json
{"planning_trace_version":1,"verification_plan":{
"objective":"Show real route savings, fail closed on growth or missing loads and preserve operator behavior, consumers and parsed contracts.",
"source_acceptance_criteria":["REQ-001","REQ-002","REQ-003","REQ-004","REQ-005","REQ-006","REQ-007","REQ-008","REQ-009","REQ-010","REQ-011","REQ-012","REQ-013"],
"environment":{"prerequisites":["Approved isolated workspace at retained revision, repository Python and Git, writable temporary fixture directories, unchanged runner prerequisites for listed suites"],"constraints":["No retained live records as test fixtures; run only authorized checks. No change to approval, core, adapters or test runner."]},
"cases":[
{"id":"VP-001","requirement_refs":["REQ-001","REQ-002","REQ-003","REQ-004"],"objective":"Bound actual cold reading","level":"contract","mandatory":true,"selection_policy":"always","freshness_policy":"fresh_required","impact_targets":["normal route file unions","guide ceiling"],"risk_tags":["shared contract"],"triggers":[],
"setup":["Pin before/after trees and the spec matrix"],"inputs":"22 cells, O, all direct siblings and selected workflow pairs","steps":["Run the cost protocol below and compare independent sums with every emitted member and total"],"expected_result":"All cells and O satisfy their hard limits and the frozen 3% rule; no double counts, omissions or unexplained ratios above 50%.","evidence_required":["Per-file bytes, membership, before/after totals, percentages and reasons, caps and distinct trigger deltas"]},
{"id":"VP-002","requirement_refs":["REQ-002","REQ-003"],"objective":"Boundary and platform parity","level":"contract","mandatory":true,"selection_policy":"always","freshness_policy":"fresh_required","impact_targets":["validator exit status and diagnostics"],"risk_tags":[],"triggers":[],
"setup":["Isolated structurally valid fixtures"],"inputs":"LF, CRLF, multibyte text, equality and one-byte excess","steps":["Apply boundary protocol at each guide/route limit"],"expected_result":"Matching totals and verdicts; equality passes, excess exits 1 naming cell or guide, total, cap and exact excess with no pass line. Heading warnings alone still pass.","evidence_required":["Fixture identities, stdout, stderr, exits and independent byte counts"]},
{"id":"VP-003","requirement_refs":["REQ-004","REQ-005","REQ-008"],"objective":"Reach every owner before use","level":"contract","mandatory":true,"selection_policy":"always","freshness_policy":"fresh_required","impact_targets":["loading rows","companion registry","inbound links"],"risk_tags":["child context"],"triggers":[],
"setup":["Complete consumer inventory and isolated mutations"],"inputs":"All direct live siblings and all listed consumer trees","steps":["Run loading/link protocol below, including adverse fixtures"],"expected_result":"Every direct contract has a real condition, a route or explicit reason; all links reach required rules. Missing, ambiguous, late, orphaned and broken targets are detected.","evidence_required":["Resolved source/line/destination/fragment/trigger list and per-mutation results"]},
{"id":"VP-004","requirement_refs":["REQ-006","REQ-007"],"objective":"Reconcile ledger coverage","level":"contract","mandatory":true,"selection_policy":"always","freshness_policy":"fresh_required","impact_targets":["pre-call safety","role visibility","removed clauses"],"risk_tags":["authorization","replay"],"triggers":[],
"setup":["Pinned originals, merged ledger and delivered text"],"inputs":"All sections and SO occurrences","steps":["Check unique dispositions, evidence, destinations, audience and loading before action against the ledger protocol"],"expected_result":"Every section accounted for; all SO-01 through SO-22 occurrences mapped to reachable rules. No missing evidence or unexplained loss.","evidence_required":["Coverage by original section and SO, load and destination references, exceptions"]},
{"id":"VP-005","requirement_refs":["REQ-009","REQ-006"],"objective":"Account for affected pins and preserve applicable negatives","level":"contract","mandatory":true,"selection_policy":"always","freshness_policy":"fresh_required","impact_targets":["validator and test pins","existing refusals"],"risk_tags":[],"triggers":[],
"setup":["Use pin protocol below"],"inputs":"Actual validator and test delta, ledger and VP-008 logs","steps":["Match changed or removed pins to ledger rows and inspect retained negative outcomes"],"expected_result":"Every affected pin has location, rule and disposition. No incidental wording dependency on rewritten rules; state, transition, approval and companion mutations still rejected for the intended reason.","evidence_required":["Pin-to-ledger references and applicable negative results"]},
{"id":"VP-006","requirement_refs":["REQ-010","REQ-013"],"objective":"Protect machine contracts and retire only dead backups","level":"regression","mandatory":true,"selection_policy":"always","freshness_policy":"fresh_required","impact_targets":["state-model parsing","raw-byte identity","backup consumers"],"risk_tags":["public contract"],"triggers":[],
"setup":["Retain original model projection and path inventory"],"inputs":"Four models, protected files and exact deletion list","steps":["Compare projections, observed delta, fingerprint behavior and backup references"],"expected_result":"Four equal complete projections and model bytes, protected interfaces and files untouched. Only three approved backups deleted; no active reference.","evidence_required":["Projection pairs, delta and scoped search results, raw fingerprint evidence"]},
{"id":"VP-007","requirement_refs":["REQ-012","REQ-003"],"objective":"Publish accurate maintenance policy","level":"contract","mandatory":true,"selection_policy":"always","freshness_policy":"fresh_required","impact_targets":["contract-loading capability and maintenance checklist"],"risk_tags":[],"triggers":[],
"setup":["Collect current operator and maintainer references"],"inputs":"U2 R maintenance checklist, U3 capability doc and measured output","steps":["Check that U2 states policy without claiming early CLI enforcement; compare final guidance and observed behavior and inspect active references for stale claims"],"expected_result":"Seven routes, distinct CRLF-normalized bytes, guide and route failures, reviewed increases, reasons and limits match spec. No growth-only warning claim; fingerprint semantics remain raw.","evidence_required":["Source locations and checklist comparison"]},
{"id":"VP-008","requirement_refs":["REQ-011","REQ-010","REQ-013"],"objective":"Keep all named consumers working","level":"regression","mandatory":true,"selection_policy":"always","freshness_policy":"fresh_required","impact_targets":["contract validator CLI and listed consumers"],"risk_tags":["shared contract"],"triggers":[],
"setup":["Retain seven PRE results and original revision"],"inputs":"Integrated final tree","steps":["Run the 26-command matrix once in final TESTING; compare available baselines. For an unbaselined failure run only that suite on the pinned original."],"expected_result":"Four validators and 22 nonempty suites exit 0, no errors, failures or omitted mandatory checks. Never waive old failures.","evidence_required":["Per-command revision, versions, output, exit, counts, skips and failure attribution"]}
],
"execution_order":["VP-008","VP-001","VP-002","VP-003","VP-004","VP-005","VP-006","VP-007"],
"verification_mapping":[
{"pre_obligation_id":"PRE-O-001","requirement_or_case_ids":["REQ-001","REQ-002","REQ-003","REQ-004","VP-001","VP-002"],"observable_surface":"Workflow validator CLI","expected_result":"Given the specified cells and guide, when equivalent trees and cap/cap+1 fixtures are validated, then normalized distinct totals agree, equality succeeds and every overage fails with exact diagnostics.","existing_check":"test_contract_validators.ContractValidatorTests.test_validator_reports_cold_read_bytes_and_warns_without_failing:431–489","coverage_gap":"Raw warning-only five-route assertion has opposite behavior and incomplete membership.","artifact_action":"extend","source_ref":"spec.md Route contract"},
{"pre_obligation_id":"PRE-O-002","requirement_or_case_ids":["REQ-004","REQ-005","REQ-008","VP-003"],"observable_surface":"Loading table, owner links and adapter destinations","expected_result":"Given a live contract or consumer, when its classification, real loading condition, owner or target is removed, then the affected check fails; valid references resolve before use.","existing_check":"ContractValidatorTests.test_workflow_validator_rejects_missing_required_appendix_and_displaced_row:353–417 and KnowledgeDocumentationTests.test_relocated_documents_keep_every_baseline_link_target:120–136","coverage_gap":"Arbitrary siblings, H, three absent rows and external adapters lack full coverage.","artifact_action":"extend","source_ref":"spec.md Ownership and LF-byte estimates"},
{"pre_obligation_id":"PRE-O-003","requirement_or_case_ids":["REQ-006","REQ-007","VP-004"],"observable_surface":"Original sections and safety obligations","expected_result":"Given the pinned source, retain the original sections, SO locations and existing pre-action checks for later comparison; no missing source or unexplained baseline failure.","existing_check":"ContractValidatorTests.test_default_load_path_keeps_pre_action_rules_and_pinned_owner_text:299–351 and test_kgf_normative_contract_and_checklist_semantics:100–124 on original inputs","coverage_gap":"Semantic preservation requires the merged ledger and independent review, not new tests.","artifact_action":"reuse","source_ref":"spec.md REQ-006/007 and brief §4.3"},
{"pre_obligation_id":"PRE-O-004","requirement_or_case_ids":["REQ-009","VP-005"],"observable_surface":"Affected test pins and existing refusals","expected_result":"When retiring editorial pins, list source, rule and ledger key; retain applicable state, transition, approval and companion negatives with their intended rejections.","existing_check":"ContractValidatorTests:353–417,734–1382 and TestScopeSelectorContractTests.test_rejects_missing_vp007_selector_markers:228–269","coverage_gap":"Separate brittle wording fixtures from applicable negatives in both writable modules.","artifact_action":"extend","source_ref":"spec.md REQ-009 and pin protocol"},
{"pre_obligation_id":"PRE-O-005","requirement_or_case_ids":["REQ-010","REQ-011","VP-006","VP-008"],"observable_surface":"Original CLI, direct readers and model parser","expected_result":"On untouched inputs retain four passing validators, three passing nonempty reader suites and four complete model projections for parity comparison. Record every exception.","existing_check":"ContractValidatorTests.test_workflow_contract_validator_accepts_current_contract_tree:891, first seven commands and model probe below","coverage_gap":"No fresh retained narrow baseline yet.","artifact_action":"reuse","source_ref":"spec.md REQ-010/011"},
{"pre_obligation_id":"PRE-O-006","requirement_or_case_ids":["REQ-012","REQ-013","VP-006","VP-007"],"observable_surface":"Maintenance guidance and active backup inventory","expected_result":"Given live guidance and consumers, when compared with approved policy and deletion list, then no obsolete warning claim, backup or active reference survives.","existing_check":"ContractValidatorTests.test_kgf_normative_contract_and_checklist_semantics:100–124 checks existing guidance","coverage_gap":"Retain original policy and backup inventory for final manual comparison, not a new assertion.","artifact_action":"reuse","source_ref":"spec.md REQ-012 and REQ-013"}
],
"pre_units":[{"unit_id":"slim-pre","vector_ids":["PRE-O-001","PRE-O-002","PRE-O-003","PRE-O-004","PRE-O-005","PRE-O-006"],"selector":"First seven catalog commands on untouched tree; then mapped budget, loading, link and retained negative checks in the two writable modules plus snapshot protocols",
"inputs":[".agents/orchestration/ORCHESTRATOR.md",".agents/orchestration/contracts/*.md",".agents/orchestration/contracts/archived/*.md",".agents/orchestration/wf_*/*.md",".agents/orchestration/wf_*/*.bak",".agents/scripts/*.py",".agents/tests/*.py",".agents/agent_instructions/**/*.md",".agents/skills/**/*.md",".agents/domain/**/*.md",".agents/maintenance/**/*.md",".omp/**/*.md",".codex/**/*.md",".claude/**/*.md"],
"test_write_scope":[".agents/tests/test_contract_validators.py",".agents/tests/test_test_scope_selector_contract.py"],"required":true}],
"zero_obligation_rationale":null,"non_goals":["New test files, runner changes, archived resolver changes, runtime migration or broad unrelated suites"]}}
```

## PRE and final evidence

One required PRE unit, six shared vectors, no partition. Before edits run **only the first seven matrix commands**: four validators and direct readers `test_contract_validators.py`, `test_test_scope_selector_contract.py`, `test_knowledge_documentation.py`. Capture original identity, model projections, sizes, links and ledger sources. Use an authorized isolated tree without retained runtime data (the documentation reader recursively enumerates Markdown). Report denied checks as gaps. Return mapping verbatim, manifest, token, snapshot, dispositions, scoped evidence and PRE report.

Reuse then extend only the two writable modules. Expected reds through U2: old budgets/output, missing rows, H or adapter coverage. Assert presence before reading H. Missing imports, failed fixture replacements, unrelated errors or crashes are not expected reds. No PRE or implementer result substitutes for fresh final evidence. Run the matrix once after U3, collecting method results for earlier VPs without repeating suites.

**Stage estimates for approval.** PRE 25–35 min, `slo_minutes: 40` (default 30): allow about 20–25 min design for cap/link fixtures and pin edits plus baseline and scoped reruns. TESTING `slo_minutes: 120` (default 20): the cancelled workflow's tester stage with the same 26-command matrix was stopped at 115 min against a 90-min budget. The matrix itself remains unmeasured. Independent suites with separate temporary fixtures may run concurrently; the first two readers ran concurrently in 218 s and 12 s respectively. Track runner separately. On overrun notify the user and default to continuing to wait; never cancel or truncate checks for time.

### Cost and loading protocol

- Extend the existing `--root` fixture; use a fresh isolated input per independent mutation. Compare every cell with a separately enumerated expectation from spec, using `read_bytes` and only CRLF→LF; raw LF multibyte text counts encoded bytes, not characters. Sum unique resolved paths; compare sets, not presentation order. Apply the same measurement to retained pre-change inputs and final files. Record original and expanded baselines, after, after/original × 100 and percent saved. Verify caps from delivered totals, not current padded fixtures. No missing or extra cell. Count U/F/G as specified. Confirm a repeated link adds zero and increasing any member adds its exact LF delta on every containing route and nowhere else.
- For each cell, pad inert content to exactly its frozen cap and append one ASCII byte; keep other cells under cap by reducing unrelated inert fixture bytes or isolating their limits in the fixture process, never modifying real caps. Exercise the actual CLI for O and at least one route in both newline styles. Compare verdicts for corresponding fixtures. At equality expect zero and success; over expect exit 1, identity, total, cap and excess 1, no success. Verify a coded heading without overage still only warns. Do not accept an unrelated budget failure for a structural mutant.
- Reject a new unclassified direct Markdown sibling, a missing registered sibling, absent/empty/duplicate/displaced/fenced row, missing/wrong/multiple whole-owner links, missing or duplicate loading condition and copied long line or normalized paragraph. Keep archive outside discovery. Identify each exclusion's reason and exercise its trigger in the count worksheet; add nested, partition, JEV, H or C once when applicable. Multi-unit PRE includes C. Do not infer timely loading from a link alone.
- Inventory guide, direct contracts, workflow docs/models and inbound `.agents/agent_instructions`, `.agents/skills`, `.agents/domain`, `.agents/maintenance`, `.omp`, `.claude`, `.codex` recursively for relevant links. Include `.omp/WORKFLOW_ROUTER.md`, `.omp/extensions/jev/README.md`, `.claude/ORCHESTRATOR.md`, `.codex/ORCHESTRATOR.md` explicitly. Resolve inline/reference/HTML links, repository paths in non-Markdown consumers, same-file anchors, encoded fragments, duplicate heading slugs and explicit IDs. Exclude fenced examples from live link conclusions. Record unresolved candidates and disposition, not just a count.
- Break a target and a fragment per omitted adapter in isolation, including a reference link and explicit anchor. Expect failure naming the destination; an equivalent label passes. Verify every brief §4.2 child consumer reaches its actual rule, especially explorer metadata, planner trace and both knowledge sections, scoped audit, OMP admission, tester appendices, producer/result paths and nested roles. Preserve the maintenance test's fragment multiplicities including F03. No accidental remapping to an unrelated heading.

### Section ledger and independent reviewer checklist

Main retains each implementer's ledger part as immutable workflow evidence linked to its reconciled unit return, not a repository file. U1 covers its Markdown and selector pins; U2 covers R/C and retained pin references; U3 covers O/D, unchanged siblings, new H destinations and both remaining validators' pin dispositions. Tester supplies changed test pins in PRE. Start from `.analysis/contract-slimming-mechanical-inventory.md:255–510` if available; pinned original bytes control. Include introductions, unheaded clauses, tables, examples, deeper headings and hidden anchors. Split mixed sections by clause under one parent disposition.

Required columns: original path, heading hierarchy and line range (key); unit; rule and SO IDs per occurrence; disposition (kept, condensed, moved, duplicate, removed); final path, section and lines or evidenced retirement; reader/child, action and pre-action loading row; commands/fields, polarity and exceptions; inbound links, affected pin references and justification. A code guard alone never proves retirement. Preserve uncertain rules.

Main joins by original key, attaching pin rows and cross-unit destinations, retaining source references and superseding affected rows on repair. Tester checks completeness, unique disposition, evidence and reachable targets before review. Independent reviewer compares every section and occurrence against the actual old and new text, including access for distinct audiences. Record verdicts separately per [completion gate](tasks.md).

|SO|Owner / section and loading point|Meaning to preserve|
|---|---|---|
|SO-01|R Main operations, before allocating work|Prepare → arm → claim once; only fresh claimant issues one native task.|
|SO-02|R Main operations, before replay|Lost reply → `operation` first; lookup/replay never relaunches.|
|SO-03|R Attempts and writer routing, before dispatch/transition|Unresolved work blocks both; doubt never permits redispatch.|
|SO-04|R Request diagnostics, before retry|Follow `operation_outcome.action`; `retry_safe` defaults false; false, absent or ambiguous outcome means hold.|
|SO-05|O Operating loop, before setup|Missing v6 host capability explicitly blocks on every runtime; no manual fallback.|
|SO-06|O Mandatory invariants, before any production/test mutation|Explicit user approval for both, no bypass of later gates.|
|SO-07|R Content controls, before approval|Reserve PRE retry IDs before plan approval; `amend-staging-schedule` needs separate approval and never expands budget.|
|SO-08|R Content controls, before binding|Exact approved plan paths and digests; changed bytes return to review.|
|SO-09|R Content controls, before VP revision|Show exact diff and obtain separate consent plus ordinary plan approval.|
|SO-10|D Artifact preflight, before tester dispatch|Artifact preflight must pass as part of `tester_stage` open before launch; neither authorizes dispatch.|
|SO-11|R Finalization, before indexing|Mutating result reconciles with actual armed dispatch baseline, not an aggregate replacement.|
|SO-12|O Operating loop, before treating silence as evidence|No fabricated result, blocker cause, veto, no-start or terminal; silence proves nothing.|
|SO-13|O Operating loop, before enrollment/resume|Retired profiles read-only; no enrollment, resume, correction or dispatch.|
|SO-14|C Host cancel action, before delivery cancellation|User-consented host `cancel` only; ordinary `transition-publish` cannot cancel. Preserve standalone exception.|
|SO-15|R Admission refusal, before successor decision|`registry_conflict` / `successor_reapproval`: preserve evidence, hold, no repin or automatic successor; require explicit approval.|
|SO-16|T Two-phase testing, before implementation and final acceptance|Initial PRE required; PRE and `implementation_feedback` never final evidence. Keep preparation and approved re-entry distinctions.|
|SO-17|T Testing strategy, before tester call|`draft` or nonempty `unresolved_cases` prevents dispatch.|
|SO-18|D Mutation boundary and baseline, before child and return|Role-specific write intent, scope and required baseline; violations never silently accepted.|
|SO-19|R Finalization, before accepting review|Completed review advances `review_cycle` once via finalization, never separately.|
|SO-20|O Operating loop, before publication|Never hand-edit runtime or reconstruct prior evidence.|
|SO-21|R Attempts and writer routing, before allocating retry|No attempt/limit reset by rewording, occurrence or lost metrics; C preserves grant/no-start distinctions.|
|SO-22|V Completion decision, before advisor disposition|Opt-in debt needs independent core check and individual user decisions; no blanket/silent approval.|

### Pin migration protocol

For each removed or changed pin record file:line, method or symbol, rule, disposition and original ledger key. Drop wording/order pins on rewritten sections; leave untouched sections alone. Keep parsed exceptions and applicable negative checks. Only budgets, loading, links and model parity warrant new scripted text checks. No full census or SO mutants. Stop on new writable scope.

|Likely breakpoints in `test_contract_validators.py` unless noted|Treatment|
|---|---|
|100–229, 299–351, 707–792, 910–957, 1421–1502, 1555–1678|Separate guide/R/C, phase, freshness, preparation, telemetry, D and knowledge prose from live guards. Preserve reload, wire, absence and topology checks including 734–1382.|
|257–298, 353–489|Replace raw warnings with VP-001–003; retain companion and heading negatives. Extend fixture inputs to adapters, skills and maintenance.|
|1681–1783, 2019–2066, 2247–2398, 2640–3126, 3233–3243|Retire Hub location and phrase assertions. R retains root metadata, H optional delivery. Preserve in-memory model tests (2961–2981, 3090), transport, composition, intake and CI behavior.|
|`test_test_scope_selector_contract.py` 93–132, 228–269|Resolve workflow destination independent of label. Retire prose-only markers with selector validator changes; preserve executable guards, provenance fields and archived checks.|
|Read-only documentation and fingerprint suites|Keep destination multiplicities including lifecycle, F03 and supplied-plan reuse anchors, deterministic raw identity and one-byte hash checks.|

### Commands and evidence

From repository root use the PRE prefix above and full list once in final TESTING. For adopted scoped groups enumerate exact mapped method IDs first, retain snapshot, `expected_test_ids` and expansion reason (REQ-011 named file), then use these paired commands with approved paths/group. Discovery alone does not prove scoped coverage. Deduplicate within a snapshot where allowed.

```text
python -B .agents/scripts/run_scoped_tests.py --plan <execution-plan.json> --group <group-id> --output <evidence.json>
python -B .agents/scripts/validate_test_scope_selector.py --root . --execution-plan <execution-plan.json> --evidence <evidence.json>
```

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

Additional read-only probes on both snapshots:

```bash
python -B .agents/scripts/contract_fingerprints.py --json
python -B -c "import sys,json,pathlib;sys.path.insert(0,'.agents/scripts');import workflow_definition as w;print(json.dumps({str(p):[w.state_model_name(t),w.state_model_states(t),w.state_model_edges(t),json.loads(w.state_model_template_text(t))] for p in sorted(pathlib.Path('.agents/orchestration').glob('wf_*/state-model.md')) for t in [p.read_text(encoding='utf-8')]},sort_keys=True))"
git grep -n -F 'state-model.yaml.bak' -- . ':!.agents/plans/**' ':!.analysis/**' ':!.agents/orchestration/runtime/**'
```

Expect fingerprint JSON over O and every direct sibling including H after delivery; line-ending conversion changes raw identities but not budget totals. Compare the four nonempty parser tuples (ordered edges including duplicates) and untouched file identities. Compare the aggregate tracked, staged, unstaged and untracked delivery delta to the pinned baseline and exact task paths. Check actual backup absence plus zero active references (grep exit 1 for no matches; inspect computed names and untracked delivery separately). Ignore only historical evidence, not live consumers. Inspect R and capability doc against VP-007. Retain command-specific diagnostics, skips and access restrictions; distinguish production, artifact, environment, plan or unknown failure. Never waive mandatory outcomes, infer a pass from silence or edit the approved plan during testing.
