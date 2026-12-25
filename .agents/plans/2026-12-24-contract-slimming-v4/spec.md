# Contract slimming v4 — remaining scope

Reduce what an operator must read. Remove duplication, not obligations. Quality comes first. Size is a measurement, never an acceptance criterion. The user chose warnings on growth and a new workflow. This package preserves the applicable decisions of the cancelled plan. It does not authorize mutation.

[Implementation](implementation-plan.md) · [Tasks](tasks.md) · [Verification](verification-plan.md)

`d89ec8c` supplies the original text and before measurements. `821fc4a` is the delivery baseline. It includes earlier test edits (`4d19158`) and unit 1, not final acceptance. Unit 1 covered planning, testing, its PRE appendix, results, selector, advisor, four workflow guides, selector validator and three backup deletions. Do not rewrite these files. The only remaining tester edit is in `test_contract_validators.py`.

```json
{"planning_trace_version":1,"requirements":[
{"id":"REQ-001","disposition":"change_required","acceptance":"Remove obsolete or duplicate text without sacrificing meaning. Report each of 22 cells before and after in LF bytes and after as a percentage of before, with identical membership."},
{"id":"REQ-002","disposition":"change_required","acceptance":"Keep routing, catalog, invariants, loading conditions, sequence and validation commands in the guide. Put details with their owners. Report guide bytes separately in the final report."},
{"id":"REQ-003","disposition":"change_required","acceptance":"Report every cell against a committed reference. Positive delta warns with route, workflow and exact growth in bytes. Equality and decline do not warn. Any valid size exits 0 with success. LF and CRLF agree."},
{"id":"REQ-004","disposition":"change_required","acceptance":"Count each distinct route member once, including both workflow files and all ordinary triggered owners. Fail on missing, unknown or unclassified live members."},
{"id":"REQ-005","disposition":"change_required","acceptance":"Give each direct live contract a real pre-action loading row. Register conditional owners. Normal delivery requires no recovery file. Actual exceptions require it before action."},
{"id":"REQ-006","disposition":"change_required","acceptance":"Retain every occurrence of SO-01 through SO-22 with owner, section and pre-action access for the correct role. Preserve polarity, timing, evidence, exceptions and refusals."},
{"id":"REQ-007","disposition":"verification_only","acceptance":"Account for every original section exactly once. Support each removal with retirement or surviving-owner evidence. Independent section and SO comparison is primary, not tests or self-report."},
{"id":"REQ-008","disposition":"change_required","acceptance":"Resolve all inbound links at their intended rules, including child readers and the four adapters. Validate destinations rather than labels."},
{"id":"REQ-009","disposition":"change_required","acceptance":"Retire affected editorial pins and trace each to its rule. Keep parsed surfaces, exact reload text, wire terms, fields, commands and applicable state, transition, approval and companion negatives. Limit new or replacement scripted text checks to size reporting, loading table, links and state-model parity."},
{"id":"REQ-010","disposition":"unchanged","acceptance":"Preserve all four model projections and bytes. Leave core, schemas, extensions, assurance and raw fingerprint interfaces unchanged."},
{"id":"REQ-011","disposition":"regression_only","acceptance":"Baseline seven commands on main. Pass all four validators after each unit. Pass the 26-command matrix once in final TESTING. Attribute failures without waivers."},
{"id":"REQ-012","disposition":"change_required","acceptance":"The runtime maintenance checklist and capability doc explain LF counting, seven routes, fixed references, warnings and reviewed updates with reasons and before/after values. Remove contrary live guidance."},
{"id":"REQ-013","disposition":"regression_only","acceptance":"The feature, bug and code-review state-model.yaml.bak files removed in unit 1 remain absent. No active consumer depends on them."}
]}
```

## Route contract

Paths start at `.agents/orchestration/`. O is `ORCHESTRATOR.md`. The following files are direct children of `contracts/`:

|Tag|Owner|
|---|---|
|P|PLANNING_CONTRACT.md|
|R|RUNTIME_CONTRACT.md|
|C|RUNTIME_RECOVERY_CORRECTION.md|
|D|DISPATCH_CONTRACT.md|
|H|DISPATCH_APPENDIX_CONTEXT_HUB.md|
|T|TESTING_CONTRACT.md|
|A|TESTING_APPENDIX_PRE.md|
|U|TESTING_APPENDIX_SCOPED_UNITTEST.md|
|X|RESULT_CONTRACT.md|
|S|TEST_SCOPE_SELECTOR.md|
|V|ADVISOR_RECONCILIATION.md|
|F|SUBAGENT_TASK_PROMPT_TEMPLATE.md|
|G|SUBAGENT_DISPATCH_ARTIFACT_GUIDE.md|

Delivery means `wf_feature_development`, `wf_bug_resolving` and `wf_quick_update`. All adds `wf_code_review`. Base means O R D F G and the selected directory's `WORKFLOW.md` and `state-model.md`. Include F and G even if no envelope is needed. Include U on test routes even without scoped execution.

|Route|Workflow|Distinct members|Cells|
|---|---|---|---:|
|selection|null|O P|1|
|fresh_v6|delivery|Base P|3|
|pre|delivery|Base T X A U|3|
|testing|all|Base T X S U|4|
|review|all|Base X V|4|
|recovery|all|Base C|4|
|delivery_union|delivery|Base P T X A S V U|3|

A normal uninterrupted delivery includes explicit units, a knowledge writer, one declared PRE unit, one accepted attempt per work, completion and handoff inventory. Keep ordinary approved handover rules available there. Standalone review gains no delivery authority. C is for real exceptions, not plain inspection, first admission, ordinary PRE or handoff. A procedure citation alone does not trigger C.

Exclude H except before considering optional planner delivery or assigning, collecting or evaluating Hub samples. Exclude `NESTED_DELEGATION_CONTRACT.md` except before eligible nested delegation, `JEV_OPTIONAL_DISPATCH_PILOT.md` except before opted-in shadow assessment and `PRE_TEST_PARTITIONER.md` except before partition assessment. Each needs a reason and a row. Report any exceptional run separately with each actual additional owner once. Never hide required guidance in optional files or archives.

Measure encoded bytes after replacing only CRLF with LF. Print one `cold_read_bytes` JSON row per cell. Keep `path` (route), `workflow` (null for selection), `members` (repository paths), `total`, `baseline` (literal reference) and `delta` (signed total minus reference). Keep heading warnings independent. Structural and loading faults exit 1 regardless of size. No separate guide row in the CLI.

Use delivered totals as the initial references, not the larger historical totals. Freeze them as literals at the end of unit B. Later updates require reviewed reasons, affected members and before/after values. Never recompute the reference from the tree under validation. Example historical checks with these members: selection 59,708 and feature delivery union 371,911 LF bytes. The final report compares against `d89ec8c`, not against the warning references.

## Boundaries

Preserve both exact reload sentences and semantics, workflow identities, model links, parsed tables, cancellation markers and historical compatibility. No changes to non-OMP runtimes, JEV or partition availability, archived contracts, state models or templates, v6 scripts, schemas, extensions, evidence formats, runtime records or dependencies. Only static reporting, structural validation and guidance placement change. No per-SO deletion tests or replacement prose pins. Independent review addresses the resulting risk of undetected semantic loss.

Blocking questions: none. Present the delivered-tree reference choice explicitly for approval.
