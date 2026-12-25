# Contract slimming v2 — operator reading budget

Cut the bytes a cold operator needs, not just the size of a top-level file. Keep each action, prerequisite, refusal, exception, command and handoff available before use. The only intended change to operational outcomes is static contract validation: oversize or incompletely declared loading sets fail. [Plan](implementation-plan.md) · [Tasks](tasks.md) · [Verification](verification-plan.md).

Revision at `d89ec8c`: the new request supersedes the supplied plan only on units, semantic evidence and PRE scope. Retain `.analysis/contract-slimming-requirement-brief.md` §§4–9 otherwise. Inventory is not proof of retention.

## Requirements and dispositions

```json
{"planning_trace_version":1,"requirements":[
{"id":"REQ-001","disposition":"change_required","acceptance":"Every applicable cell below meets its ceiling. Report LF before, after, percent of baseline and explanation above 50%."},
{"id":"REQ-002","disposition":"change_required","acceptance":"Guide limited to routing, invariants, loads, sequence and validation entry; enforce at most 10000 LF bytes independently."},
{"id":"REQ-003","disposition":"change_required","acceptance":"Fail over a fixed cap with identity, total, cap and excess, no success line. Equality passes; CRLF and LF agree. At most 3% headroom."},
{"id":"REQ-004","disposition":"change_required","acceptance":"Count distinct triggered members including both workflow files. Reject any unclassified live sibling."},
{"id":"REQ-005","disposition":"change_required","acceptance":"Every live contract has a real pre-action row. Register and validate every new conditional owner."},
{"id":"REQ-006","disposition":"change_required","acceptance":"Map every occurrence of SO-01 through SO-22 to its owner, section and pre-action load. Independent code_reviewer records a verdict per SO on meaning, polarity, exceptions, timing and role visibility; no open mismatch."},
{"id":"REQ-007","disposition":"verification_only","acceptance":"Independent reviewer compares every original section with its destination and single ledger disposition. Removing any action, refusal, field or command needs retirement or surviving-owner evidence; green tests or self-report alone never suffice."},
{"id":"REQ-008","disposition":"change_required","acceptance":"All inbound links resolve to their intended files and rules, including adapters and child readers."},
{"id":"REQ-009","disposition":"change_required","acceptance":"Equivalent wording or order cannot fail checks except parsed surfaces, reload sentences, wire terms, fields and commands. Link each changed or removed pin by location and rule to its ledger row. Keep state, transition, approval and companion negatives. Limit new or replacement text checks to caps, loading table, links and state-model parse parity."},
{"id":"REQ-010","disposition":"unchanged","acceptance":"Four identical model projections; no changes to core, schemas, extensions, assurance or fingerprint interfaces."},
{"id":"REQ-011","disposition":"regression_only","acceptance":"Baseline only four validators and three direct Markdown reader suites in PRE. All four validators pass after each unit. Run the four validators and 22 suites as a matrix once in final TESTING; all pass. For any unbaselined failure run only that suite on the pinned original. Record failures, never waive them."},
{"id":"REQ-012","disposition":"change_required","acceptance":"U2 sets the maintenance policy; U3 completes it with enforced caps and matching capability guidance. Cover counting, routes, failures and reviewed raises; no live warning-only guidance."},
{"id":"REQ-013","disposition":"change_required","acceptance":"Delete only the three obsolete YAML backups. No active references or dependent failures."}
]}
```

## Ownership and LF-byte estimates

Keep the direct contract layout and existing filenames. Prefer removing repeated explanation to moving it. The former appendix split hid real cost; unconditional relocation earns no reduction. One new file separates genuinely optional planner delivery from mandatory root evidence. Tags below denote files directly under `.agents/orchestration/contracts/`, except O and workflow files under `.agents/orchestration/`.

|Tag / file|Target|Decision|
|---|---:|---|
|O ORCHESTRATOR.md|8500|Keep catalog, preparation decision, ownership, exact reload rule, table, short operating loop and validation commands. Put detailed call payloads in R/D, testing in T, advisor decisions in V.|
|P PLANNING_CONTRACT.md|20000|Keep selection and escalation, supplied plans, preparation, v1 and v2 declarations, examples needed for syntax, unit/staging constraints and readiness. Collapse historical explanations, not supported revision exclusions.|
|R RUNTIME_CONTRACT.md|33000|Keep lifecycle, host verbs, metadata, root Hub evidence, approvals/trace, stage clock/return, refusal and finalization, maintenance and existing inbound anchors. Consolidate abnormal procedures in C, keep early hold conditions here.|
|C RUNTIME_RECOVERY_CORRECTION.md|25000|One procedure per exceptional action: attempts/grants, debt, correction, cancellation, fences, damaged refs, multi-unit PRE, interruption, retained replay. Keep authority, evidence and branch-specific commands.|
|D DISPATCH_CONTRACT.md|18000|Keep actor/payload, preflight, actual phase, mandatory child rules, mutation/baseline, boundary, knowledge, worker, scoped audit and refusal rules. Move optional delivery and sampling only to H.|
|H DISPATCH_APPENDIX_CONTEXT_HUB.md|8500|New DISPATCH companion for optional delivery and sampling from D:80–125. Keep prompt position, flags, exclusions, rerun, thresholds, fallback and non-authority together. R:159 still cites D's eligibility fragment, which links to H in U3.|
|T TESTING_CONTRACT.md|20000|Keep two phases, readiness, grammar, single report, freshness, design budget, evidence and remedy guards. Consolidate PRE-only dispatch instructions into A without moving mandatory child inputs.|
|X RESULT_CONTRACT.md|14000|Keep producer discovery, variants, envelope, transport, checks, persistence, builder and finalization projection; strip internal narration.|
|S TEST_SCOPE_SELECTOR.md|7500|Keep deterministic frontier, disabled rollout, fallback, provenance, PRE exclusion, current delta and detecting checks. No resolver revival.|
|V ADVISOR_RECONCILIATION.md|8500|Keep opt-in, warning journal, actual review, raw verdicts, individual decision and completion replay, parity and rollout.|
|A TESTING_APPENDIX_PRE.md|5832|Retain PRE handoff and micro form, absorb PRE-only duplicates within estimate.|
|U TESTING_APPENDIX_SCOPED_UNITTEST.md|4079|Unchanged; adopted scoped execution only.|
|F SUBAGENT_TASK_PROMPT_TEMPLATE.md|4753|Unchanged; row before composing child prompt.|
|G SUBAGENT_DISPATCH_ARTIFACT_GUIDE.md|4917|Unchanged; row before preparing artifact/assurance envelopes.|
|JEV_OPTIONAL_DISPATCH_PILOT.md|15624|Unchanged; row before opted-in quick-update shadow assessment.|
|NESTED_DELEGATION_CONTRACT.md|12588|Unchanged; row before eligible nested delegation, including implementer.|
|PRE_TEST_PARTITIONER.md|10795|Unchanged; optional partition assessment only, no authority to execute.|

|Workflow directory|WORKFLOW.md target|state-model.md fixed|Keep in workflow after removing duplicate diagrams, state lists and shared procedures|
|---|---:|---:|---|
|wf_feature_development|6000|25829|Design decision, plan reuse, approval through review, clarification and recovery|
|wf_bug_resolving|8000|30600|Diagnosis, complexity, quick-fix escalation, fix approval and retest|
|wf_quick_update|4000|27168|Eligibility, context sufficiency and deferral to standard workflow|
|wf_code_review|6000|19968|Scope priority including knowledge, findings, approval, direct remediation, retest and re-review; no delivery enrollment|

## Route contract

B = O R D F G plus **both** files in the selected directory. Charge both dispatch aids conservatively on every D route, even where no envelope is needed. Include U on all test-bearing routes so adopting scoped execution cannot hide cost. No workflow on selection. The normal delivery union is one uninterrupted session, single PRE unit, no recovery investigation, optional pilot, nested work or partition evaluation. Ordinary guards stay in R/D/T; do not shift them into an excluded file.

Cumulative LF-byte projections (% of fixed brief baseline), not results. U1 (TASK-002) uses targets for P/T/A/X/S/V and workflows. U2 (TASK-005) adds R/C targets. O/D stay at 19560/44800 until U3 (TASK-004), when all targets apply and caps freeze. Selection is shared; standalone review has no enrollment, initial PRE or delivery union. Its recovery includes C without granting delivery authority.

|Route / members|Workflow|Baseline|U1 bytes (%)|U2 bytes (%)|U3 bytes (%)|Ceiling|
|---|---|---:|---:|---:|---:|---:|
|selection O P|all|59708|39560 (66.3%)|39560 (66.3%)|28500 (47.7%)|32000|
|fresh_v6 B P|feature|262525|243622 (92.8%)|158859 (60.5%)|120999 (46.1%)|144000|
||bug|272191|250393 (92.0%)|165630 (60.9%)|127770 (46.9%)|149000|
||quick|257248|242961 (94.4%)|158198 (61.5%)|120338 (46.8%)|141000|
|pre B T X A U|feature|294473|267533 (90.9%)|182770 (62.1%)|144910 (49.2%)|161000|
||bug|304139|274304 (90.2%)|189541 (62.3%)|151681 (49.9%)|167000|
||quick|289196|266872 (92.3%)|182109 (63.0%)|144249 (49.9%)|159000|
|testing B T X S U|feature|299053|269201 (90.0%)|184438 (61.7%)|146578 (49.0%)|164000|
||bug|308719|275972 (89.4%)|191209 (61.9%)|153349 (49.7%)|169000|
||quick|293776|268540 (91.4%)|183777 (62.6%)|145917 (49.7%)|161000|
||code review|293313|263340 (89.8%)|178577 (60.9%)|140717 (48.0%)|161000|
|review B X V|feature|258960|246122 (95.0%)|161359 (62.3%)|123499 (47.7%)|142000|
||bug|268626|252893 (94.1%)|168130 (62.6%)|130270 (48.5%)|147000|
||quick|253683|245461 (96.8%)|160698 (63.3%)|122838 (48.4%)|139000|
||code review|253220|240261 (94.9%)|155498 (61.4%)|117638 (46.5%)|139000|
|recovery B C|feature|262541|263786 (100.5%)|163859 (62.4%)|125999 (48.0%)|144000|
||bug|272207|270557 (99.4%)|170630 (62.7%)|132770 (48.8%)|149000|
||quick|257264|263125 (102.3%)|163198 (63.4%)|125338 (48.7%)|141000|
||code review|256801|257925 (100.4%)|157998 (61.5%)|120138 (46.8%)|141000|
|delivery_union B P T X A S V U|feature|358162|303533 (84.7%)|218770 (61.1%)|180910 (50.5%)|196000|
||bug|367828|310304 (84.4%)|225541 (61.3%)|187681 (51.0%)|202000|
||quick|352885|302872 (85.8%)|218109 (61.8%)|180249 (51.1%)|194000|

Also report like-for-like expanded baselines: add 9670 for F/G on each B route and 4079 where U applies. These charges explain U1 recovery above 100% and push projected final unions above 50%; never credit them as savings.

Explicit normal-route exclusions: H only before optional Hub planner delivery consideration or pilot assignment/collection/evaluation; nested only for nested delegation; JEV only for the shadow pilot; partitioner only for partition tooling. Give each its own guide row and exclusion reason. C is mandatory on recovery and whenever its current triggers fire, including multi-unit PRE. For an exceptional run report the actual union with every triggered owner once, not the normal subtotal as its cost. Do not assign a normal ceiling to a different exceptional workload. If any supposedly exceptional step proves necessary on a normal path, add its file to every affected cell and union **under the same ceilings** before acceptance. No archive or hidden branch as a substitute for default guidance.

Measure `len(bytes.replace(b'\r\n', b'\n'))` per distinct file, preserving all other bytes. The fixed hard ceiling is floor(55% of the brief baseline to 1000 bytes), or 10000 for O. At cutover store literal integer caps `min(ceiling, after * 103 // 100)` for each cell and O. Never derive a passing cap from the tree under validation. Equality passes. Any later rise requires a reviewed reason, before/after values, trigger/owner impact and the same limits; changing a hard ceiling requires a new explicit decision. Keep delivery-code heading warnings independent.

## Constraints, risks and decisions

No changes to reload semantics, non-OMP support, archived resolver, JEV or partition availability, state models, v6 scripts, schemas, extension code, evidence formats, fingerprints or runtime records. No rollout switch or new dependency. Keep both exact reload sentences, parsed headings/table syntax, workflow identity/link, commands, field names and cancellation markers. Keep all consumer anchors at the rule, not a vacant redirect. Preserve historical references without treating retired profiles as executable.

Accepted risk: most SO deletions will no longer be detected automatically. Independent section and SO review is primary, especially for refusals, exceptions, timing and child inputs. Reload after each integration; keep unrelated fixtures within headroom. If limits cannot be met safely, report the miss for decision; never cut obligations. Aim for lines within 768 bytes without a new gate.

Blocking questions: none.
