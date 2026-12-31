# Nested slot verification

Only `.omp/extensions/nested-delegation-guard.test.mjs` may change. Append independent `slot-identity:` tests; preserve every existing test. Medium design effort, one sequential unit. Use temporary roots, existing `harness`, `allocateSupport`, managed parent fixture and ledger API.

```json
{"planning_trace_version":1,"verification_plan":{
  "objective":"Detect wrong-child state changes without stranding legitimate work.",
  "source_acceptance_criteria":["REQ-001","REQ-002","REQ-003","REQ-004","REQ-005","REQ-006","REQ-007","REQ-008","REQ-009"],
  "environment":{"prerequisites":["Node 22.15+ on 22 or Node 24, Python 3.12, Git, temporary worktrees and native host identity"],"constraints":["Serialize host tests. No fixture state in checkout runtime. Main supplies live evidence."]},
  "cases":[
    {"id":"VP-001","requirement_refs":["REQ-001","REQ-002"],"objective":"Protect quota and support","level":"integration","mandatory":true,"selection_policy":"always","freshness_policy":"fresh_required","impact_targets":["nested start and terminal correlation"],"risk_tags":["native-lifecycle"],"triggers":[],"setup":["Two slots per matrix row below"],"inputs":"One wrong field per frame","steps":["Send contradiction, probe quota and support, then send and replay true terminal."],"expected_result":"No state or support change on conflict. Third spawn denied. True terminal finishes once; exactly one new admission.","evidence_required":["Per-row state, record bytes, access and spawn decisions"]},
    {"id":"VP-002","requirement_refs":["REQ-003","REQ-004"],"objective":"Preserve sparse and early events","level":"unit","mandatory":true,"selection_policy":"always","freshness_policy":"fresh_required","impact_targets":["reservation release before start"],"risk_tags":[],"triggers":[],"setup":["Fresh reservations"],"inputs":"Missing or wrong IDs, minimal pair and absent file","steps":["Apply controls below."],"expected_result":"Bad IDs retain. Minimal start and terminal succeed. Full pre-start terminal releases once without file access failure.","evidence_required":["Lifecycle results and slot counts"]},
    {"id":"VP-003","requirement_refs":["REQ-005","REQ-006"],"objective":"Preserve reconciliation and core settlement","level":"regression","mandatory":true,"selection_policy":"always","freshness_policy":"fresh_required","impact_targets":["sync failure cleanup","production handback"],"risk_tags":["native-lifecycle"],"triggers":[],"setup":["Existing suites and production callback control"],"inputs":"Failure, async, lost reply, foreign event and settled terminal","steps":["Run controls and suites below."],"expected_result":"Only correlated conclusive failures reconcile. Started production writers retain quota until host settlement, then release once.","evidence_required":["Named checks, receipt and quota assertions"]},
    {"id":"VP-004","requirement_refs":["REQ-007","REQ-008"],"objective":"Correct both texts","level":"contract","mandatory":true,"selection_policy":"always","freshness_policy":"fresh_required","impact_targets":["quota and reservation documentation"],"risk_tags":[],"triggers":[],"setup":["Candidate and approved wording"],"inputs":"Attachment bullet, history and item 3","steps":["Compare against implementation-plan.md and brief sections 5–6."],"expected_result":"Exact texts and link; distinguishes blocked ID, durable reservation and quota including background retention; absent optional fields allowed only as specified.","evidence_required":["Changed lines and history link"]},
    {"id":"VP-005","requirement_refs":["REQ-009"],"objective":"Confirm real delegation","level":"functional","mandatory":true,"selection_policy":"always","freshness_policy":"fresh_required","impact_targets":["managed nested writer"],"risk_tags":["security-boundary"],"triggers":[],"setup":["Main-issued dispatch and implementation evidence"],"inputs":"One worker and one approved doc","steps":["Reconcile the live record below against parent and candidate."],"expected_result":"Distinct root, inspection allowed, outside write denied, exact parent change and one integrated handback.","evidence_required":["Redacted live observations, receipt and byte comparison"]},
    {"id":"VP-006","requirement_refs":["REQ-005","REQ-006","REQ-008"],"objective":"Validate canonical contract integration","level":"contract","mandatory":true,"selection_policy":"always","freshness_policy":"fresh_required","impact_targets":["nested and boundary policy","workflow validation"],"risk_tags":["global-runtime"],"triggers":[],"setup":["Integrated candidate"],"inputs":"Final commands","steps":["Run all commands and compare scope with baseline."],"expected_result":"All exit zero, no missing required checks, only approved paths changed and local config untouched.","evidence_required":["Commands, exits, counts, skips, scope comparison"]}
  ],
  "execution_order":["VP-001","VP-002","VP-003","VP-004","VP-005","VP-006"],
  "verification_mapping":[
    {"pre_obligation_id":"PRE-O-001","requirement_or_case_ids":["REQ-001","REQ-002","VP-001"],"observable_surface":"Nested quota and active support writes","expected_result":"Contradictory starts and terminals do nothing; a true terminal frees one slot once.","existing_check":"Nested suite lines 95, 360 and 594: quota, replay and support finish","coverage_gap":"No contradictory nonproduction frames.","artifact_action":"extend","source_ref":"spec.md REQ-001 and REQ-002"},
    {"pre_obligation_id":"PRE-O-002","requirement_or_case_ids":["REQ-003","REQ-004","VP-002"],"observable_surface":"Minimal events and terminal before start","expected_result":"Require matching IDs only when optional fields are absent; release without a start even for a missing file.","existing_check":"Nested suite lines 95 and 148: minimal terminal and call mismatch","coverage_gap":"Missing-file pre-start and combined sparse controls.","artifact_action":"extend","source_ref":"spec.md REQ-003 and REQ-004"},
    {"pre_obligation_id":"PRE-O-003","requirement_or_case_ids":["REQ-006","VP-003"],"observable_surface":"Production callback after core settlement","expected_result":"A settled writer frees one slot even if the same session path is spelled differently.","existing_check":"Core graph-state test at 4237 checks wrong production identity and true release.","coverage_gap":"No equivalent spelling control at the ledger callback.","artifact_action":"extend","source_ref":"spec.md REQ-006"},
    {"pre_obligation_id":"PRE-O-004","requirement_or_case_ids":["REQ-007","REQ-008","VP-004"],"observable_surface":"Published slot and reservation rules","expected_result":"Item 3 permits absent optional nonproduction fields and the admission bullet distinguishes synchronous release from background retention and uncertain ID blocking.","existing_check":"Manual comparison to brief sections 5–6 and approved wording","coverage_gap":"Known text discrepancies; compare candidate manually after delivery.","artifact_action":"reuse","source_ref":"implementation-plan.md Approved wording"}
  ],
  "pre_units":[{"unit_id":"PRE-001","vector_ids":["PRE-O-001","PRE-O-002","PRE-O-003","PRE-O-004"],"required":true,"test_write_scope":[".omp/extensions/nested-delegation-guard.test.mjs"],"inputs":[".omp/extensions/nested-delegation-guard.mjs",".omp/extensions/enforce-agent-boundaries.mjs",".agents/scripts/knowledge-core-task-guard.mjs",".agents/scripts/knowledge-scope-guard.mjs",".agents/scripts/advisor-session.mjs",".agents/scripts/*.py",".agents/domain/harness/core-admission.md",".agents/orchestration/contracts/NESTED_DELEGATION_CONTRACT.md",".agents/plans/2026-12-31-nested-slot-identity/implementation-plan.md"],"selector":"node --test --test-name-pattern=^slot-identity: .omp/extensions/nested-delegation-guard.test.mjs"}],
  "zero_obligation_rationale":null,"non_goals":["No live proof of newly edited guard bytes, new host behavior or automatic retry."]
}}
```

## PRE-001

On a2285d7 expect red **only for contradictions**. Record the two existing wording gaps by inspection, not as source-text tests. Setup failures are not defect evidence.

- For explorer, read-only worker and support explorer, vary agent and index independently on first `started` (must remain reserved, no session bound). After matching start A, vary each of agent, index and session B on duplicate `started` and each of `completed`, `failed`, `aborted`, `cancelled`, `vetoed`. Assert rejection and unchanged A. Keep a sibling, refuse a fresh third spawn, compare active record bytes and allow a support write. True terminal A finishes support and revokes writes; admit one replacement, replay, refuse another. Use separate rows so one red cannot hide another.
- Reject missing and wrong child or parent call IDs. Accept ID-only start and terminal, and omissions individually after a full start. Without start, send a full matching failed terminal naming a nonexistent file; require release and replay rejection.
- Feed the production ledger callback a matching start and core-settled terminal with two spellings of one real file (literal `/./` segment); assert one release. This tests the callback contract, not host authentication. Real settlement is covered below.

## Live record during IMPLEMENTATION

One worker only, per [delivery](implementation-plan.md). Record actual child ID, independent preflight, delegated root distinct from parent and checkout, successful `cd "<delegated-root>" && git status`, and guard refusal of one harmless write to an absent unapproved sibling there (verify absence before and after). Apply only the approved admission edit using its absolute delegated path. Parent checks exact bytes after handback and `handback.disposition=integrated` in the matching terminal receipt. On any unexpected result stop, report exact refusal or discrepancy to main, never retry the name or silently edit. Loaded guards are a2285d7: this proves the nested path, not CR-004. Final tester checks the record afresh, not a second launch.

## Final TESTING

Run fresh, failed cases first on repair. The full nested suite includes PRE. Run the graph selector separately and the full core suite once (allow 15–25 minutes). Record exits, counts, skips and gaps. No PRE or implementer result substitutes for final testing.

```bash
node --test .omp/extensions/nested-delegation-guard.test.mjs
node .omp/extensions/enforce-agent-boundaries.test.mjs
node --test --test-name-pattern=^graph-state: .agents/tests/test_knowledge_core_task_guard.mjs
node --test .agents/tests/test_knowledge_core_task_guard.mjs
python .agents/scripts/validate_workflow_contracts.py
python .agents/scripts/validate_runtime_state.py
python .agents/scripts/validate_agent_contracts.py
python .agents/scripts/validate_test_scope_selector.py
python -m unittest discover -s .agents/tests -p test_validate_subagent_dispatch.py
python -m unittest discover -s .agents/tests -p test_check_dispatch_return.py
```

Unmodified checks (locations at a2285d7):

- REQ-005, nested suite: 269 pre-launch release, 285 unknown/async/unrelated/active retention, 301 exact batch IDs, 310 failed tool result, 325 preflight revocation, 594 CR-012 finish and output retention, 736 CR-016 ambiguous/async support, 761 correlated support failure, 826 reserved sibling versus started support.
- REQ-006, core `graph-state:` test names (historical labels): VP-003 spawn/inspect/edit/handback and replacement binding (4099, 4374); VP-004 independent confinement (4131); VP-005 matching live identity (4178), wrong index/session/agent and true release (4237), lost/refused handback (4267), lost reserve reply and foreign parent (4283).
