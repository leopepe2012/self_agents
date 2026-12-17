# Contract slimming implementation plan

Follow the [spec](spec.md), [ordered tasks](tasks.md) and separate [verification plan](verification-plan.md). Retain thinker §7 steps 0–5. Treat the current line numbers as coordinates in the frozen input, never post-edit selectors. The approved scope is the union of exact writable paths below and tester paths in tasks. No new dependencies.

```json
{"planning_trace_version":1,"change_map":[
  {"id":"CHG-001","action":"inspect","paths":[],"requirement_refs":["REQ-001","REQ-007","REQ-008","REQ-009"],"intent":"Complete and freeze the before-image, disposition and consumer inventory before moves."},
  {"id":"CHG-002","action":"modify","paths":[".agents/scripts/validate_workflow_contracts.py"],"requirement_refs":["REQ-006","REQ-007","REQ-009","REQ-010"],"intent":"Generalize validate_testing_appendices, maintain the required owner set, resolve links and report advisory load costs and heading drift."},
  {"id":"CHG-003","action":"modify","paths":[".agents/orchestration/contracts/RUNTIME_CONTRACT.md",".agents/orchestration/contracts/PLANNING_CONTRACT.md",".agents/orchestration/contracts/DISPATCH_CONTRACT.md",".agents/orchestration/contracts/TESTING_CONTRACT.md",".agents/orchestration/contracts/RESULT_CONTRACT.md"],"requirement_refs":["REQ-002","REQ-003","REQ-004","REQ-005","REQ-007","REQ-008","REQ-010","REQ-011","REQ-012"],"intent":"Consolidate active rules, conditional pointers and directly affected references, add one maintenance checklist and reflow safe prose last."},
  {"id":"CHG-004","action":"create","paths":[".agents/orchestration/contracts/RUNTIME_APPENDIX_LEGACY.md",".agents/orchestration/contracts/RUNTIME_APPENDIX_B.md",".agents/orchestration/contracts/RUNTIME_APPENDIX_HARNESS.md",".agents/orchestration/contracts/RUNTIME_APPENDIX_FLEX.md",".agents/orchestration/contracts/RUNTIME_APPENDIX_RECOVERY.md"],"requirement_refs":["REQ-002","REQ-003","REQ-005","REQ-006","REQ-008","REQ-011","REQ-012"],"intent":"Give each conditional runtime operation one flat authoritative home, retaining shared rules in core."},
  {"id":"CHG-005","action":"modify","paths":[".agents/orchestration/ORCHESTRATOR.md",".agents/orchestration/wf_feature_development/state-model.md",".agents/orchestration/wf_bug_resolving/state-model.md",".agents/orchestration/wf_quick_update/state-model.md"],"requirement_refs":["REQ-002","REQ-005","REQ-008"],"intent":"Publish loading rows and F/S hold links; change only S prose destinations in the three models."},
  {"id":"CHG-006","action":"create","paths":["docs/domain/harness/contract-loading.md"],"requirement_refs":["REQ-006","REQ-009","REQ-010"],"intent":"Capture why structural validity and cold-read measurement differ from proof of consumption."},
  {"id":"CHG-007","action":"modify","paths":["docs/domain/index.md"],"requirement_refs":["REQ-006","REQ-009"],"intent":"Register the contract-loading tooling capability once."}
]}
```

## Step 0 — compatibility and inventory gate

Use the captured baseline and explorer §§1–7 as leads, **not** as complete evidence. Before moving, deleting, merging or rewrapping anything, freeze the source hashes, raw path sets, workflow definition/transition/table/template bytes, active worktrees, canonical profiles, readers, claims, locks, pending handoffs and retained holds. Include this workflow, `WF-CI-OPTIMIZE-20261203-F`, `dispatch-limit-five-20261209-new` and `dispatch-limit-five-20261209`; recheck status, don't assume quiescence from absent pins. Preserve deferred and terminal histories too.

Deliver **contract-disposition-map** as a named temporary section of the ordinary step-0 handoff evidence (orchestrator retains it, not a fifth plan, product file or independent control). Bind it to the original hashes. For each of the five contracts and affected loading/appendix ranges list file:lines + clause, A–E class, actor, operation, trigger/time, prerequisite, obligation/negation, exceptions, evidence, failure/fallback, order, one of keep/move/merge-equivalent/drop-with-reason, destination file/anchor and proof reference. Include tables, fences, non-keyword guards and mixed clauses. No normative drop. Trace each destination back to sources; identify the approved new tooling/checklist separately. Cross-index every exact/regex/negative pin (assertion, file, target span, sensitivity), parsed heading, relative link, fragment, reference-style link and operative plain path across scripts, tests, fixtures, role/skill/playbook, model and adapter trees. Record historical consumers separately. Resolve against actual headings, not grep hits. Include pre/post scenario load sets, predicted and then actual destinations. Stop on any unclassified clause, inaccessible actor, unowned pin or out-of-scope edit; return for revision before moving.

RUNTIME L47 prohibits definition changes mid-flight. These are equivalent presentation changes only; no migration or live-record edits. Isolate each unpublished group from concurrent readers/writers or pause publication until a safe boundary; do not interrupt or bypass a claim. If equivalent loading or isolation cannot be assured, hold. Publish a complete group only; before the next action the orchestrator fingerprints, reads changed/new mandatory files in full including the guide, and resets the session reference. On resume, compaction, handoff, missing comparison or doubt, read in full; children perform their own gates. Missing mandatory content blocks action.

## Step 1 — enforce the loading contract first

Extend `validate_workflow_contracts.py` under its configured root. Retain reload markers and existing negative diagnostics. Seed the required owner set with TESTING → `TESTING_APPENDIX_PRE.md`, `TESTING_APPENDIX_SCOPED_UNITTEST.md`; add each RUNTIME filename from CHG-004 in its own cutover. PLANNING, DISPATCH and RESULT initially own none. Compare the explicit required set with direct sibling `*_APPENDIX_*.md` discovery, not vice versa. Reject missing files even when none are found, unknown/ambiguous owners, unregistered additions or absent cores. Require one nonempty `**Loading condition:**` outside fences, one uniquely linked row with a real condition in the contiguous `Condition | Required reading before action` table under `## Required contract loading`, and exactly one link in the correct core. A second row, repeated link, wrong owner, unrelated table or fenced example cannot satisfy it. Hold links outside the table are not rows.

Resolve live local links relative to each referrer, including cross-contract, loading and model/role/skill references to moved sections. Check file and fragment, Markdown-generated heading slugs including duplicate suffixes and explicit retained IDs; ignore examples, external URLs and immutable snapshots. Keep the ≥80-character identical-line rejection and catch equivalent long prose paragraphs after whitespace normalization within a paragraph only. Do not normalize machine syntax. These checks establish structure, not equivalent intent or human reading.

**Appendix diagnostics (CHG-002).** Exit 1 under the existing stderr failure header. Emit one exact line per affected appendix and fault: `  - .agents/orchestration/contracts/<filename>: <message>` (two leading spaces). Use these literal messages; slash-separated alternatives below correspond in order to the faults. Other independent validator errors may coexist.

| Fault | Message |
|---|---|
| Required file absent, even with empty discovery | `missing required file` (each absent name) |
| Unknown family / unregistered sibling or absent core / multiple registered owners | `unknown appendix owner` / `orphan appendix` / `ambiguous appendix owner` |
| No row / multiple rows or repeated link / only another table / only fenced row | `appendix must be linked exactly once in the loading table: missing` / `appendix must be linked exactly once in the loading table: duplicate` / `appendix row outside loading table` / `appendix row in fence` |
| Blank loading-table condition | `empty loading table condition` |
| Appendix marker absent / blank value / multiple markers | `appendix missing single loading condition: missing` / `appendix missing single loading condition: empty` / `appendix missing single loading condition: duplicate` |
| Owner link absent / repeated / linked by a non-owner | `core contract missing appendix link` / `duplicate core appendix link` / `wrong core appendix link` |
| Broken destination / unresolved anchor | `stale appendix file link` / `stale appendix fragment` |
| Identical long line / rewrapped long paragraph (≥80 normalized characters) | `appendix duplicates core contract text: line` / `appendix duplicates core contract text: paragraph` |

For a displaced row or wrong core, report the specific fault instead of generic absence. Ignore prose hold links and fenced examples when counting valid rows. Attribute stale links to the referenced appendix (intended name for a mistyped destination) or referring appendix for outbound links. A deleted required file always gets its missing-file line. Prefer line over paragraph for the same copy.

## Step 2 — trim only demonstrated non-authority

L502–540 and L852 are review candidates. Delete disposable L506 inventory, snapshots, test-pair narrative, cache implementation detail and W03 fixture history only after disposition. Retain L504 operation-local required/optional consequences, L530 visible fallback gap, L532 actual behavior/parity, L536 canonical state-model authority and refusal, L540 local reduction never durable proof, and any other distinct condition. Retain release restrictions even in historical prose. Keep a single maintenance checklist in RUNTIME's validation section: identify actor/operation, default or trigger, current owner, replace rather than append, consumer load point, affected pins/links/validator and load costs.

## Steps 3–4 — conditional routing and consolidation

Core first. Select from workflow, definition, legitimate pristine selection **before bind**, or the validated existing `execution.project_knowledge.contract_profile`, plus current state, next transition and intended operation **before** data creation. Use `workflow_definition.py` identity/capability relations; combine applicable rows, never infer identity from flags. Unknown/mixed rejects and preserves evidence. In core give each appendix one link, trigger, default restriction and unavailable-input disposition. One matching guide row and appendix condition per file. All five new files are **orchestrator-only**: move operational routing, not instructions an actor needs independently. Keep producer, planner, tester, reviewer and correction-worker requirements in their current mandatory cores/roles; links to operational authority are not new child instructions. No `dispatch_assurance.py` change or new payload. If step 0 disproves this boundary, stop for revised role/allowlist and test scope, not mere link delivery.

| Group in order | Mandatory before action; owner is RUNTIME | Estimated remaining core bytes |
|---|---|---:|
| Input → step 2 | 191,509 raw; remove ~12 KB non-authority | 179,500 |
| LEGACY | Historical/v5 validation or procedure, enrolled pilot, requested preview, enforcement/consumption rehearsal or pinned native H. L187–292 minus shared provenance, verified reads, approval and v6 prohibition. Retarget DISPATCH L226/295, RESULT L123/125, PLANNING L85. | 157,500 |
| B | Raw B1–B4 or applicable shared B2 indexing/rejection and B3 accounting operations (including S). No fresh creation; B4 grammar used by default draft stays visible. | 153,500 |
| HARNESS | Pinned Harness or proposed Harness admission/occupancy, observation and correction. No fresh enrollment. Retarget DISPATCH L124, TESTING L337, RESULT L200. | 145,500 |
| FLEX | F/S pin or explicit fresh selection before any attempt. Keep F operational hold, S disabled writer, raw vs effective gate and F-only retry distinct. S also reads B for B2/B3, never raw B or B4. Retarget ORCHESTRATOR L55/67, TESTING L248/281, PLANNING L338 and feature/bug/quick model prose L311/337/316. | 125,500 |
| RECOVERY | Before optional enrollment (including before initial bind), status/history investigation, interrupted/no-start/partial work, unresolved claim, ambiguous publication, parent/lock recovery, transfer, abnormal hold, quarantine or exceptional release. L542–581 advanced procedures only. | 114,500 |
| Consolidation and final wrap | Target net ~16 KB more by merging mapped duplicates, compacting implementation narration and sharing identical preconditions, notably L321–402, L433–501 and general diagnostics/finalization. | 98,500 |

Estimates, not measured results: source windows are roughly 25.4 KB legacy, 3.8 KB B headings/branches, 8.9 KB Harness-specific candidates, 20.1 KB Flex and 15.5 KB recovery including shared material. Re-estimate from actual mapped clauses and link overhead at step 0. Four splits alone leave too much, so include Recovery once trigger coverage is established. Keep keyless default, evidence preservation, immediate stop/hold/no-retry, escalation and normal release in core. Preserve L582–586 universal reservation and compatibility rules. If unable to meet the target safely, escalate rather than move default rules or silently add Units/Context Hub. Neither extra split has sufficient isolated coverage; keep unit scheduling, P1 pre-explorer, P2 opt-in and baseline sampling reachable.

Promote lifecycle and recovery out of retention (L421–431 only). L780–802: retain default v2 versus pinned identity, unknown refusal, diagnostics without authority, operation outcomes, CAS versus evidence, durable equivalence, ambiguity, reconciliation, commit uncertainty, retry accounting, request checks and read-only builder limits; extract only profile-specific branches. L816 retain any-profile schedules, pending refusal, scope and slots; L818–824 admission evidence, idle unprofiled refusal, operational BLOCKED and explicit cancellation; L830 general PRE-close diagnostics and hold without authority; L836–850 implementer/tester/reviewer finalization, lost acknowledgments, indexed holds/lineage, publication fencing and cross-lane restrictions stay core. Separate Harness-only correction from S exceptions.

Lift active DISPATCH L150–155 and L250–264 and TESTING L145–147 out of dormant contexts. Place PLANNING L49 and v2 rules under active wording. Preserve the historical inactive PLANNING and DISPATCH fragment IDs as explicit compatibility anchors; retain RUNTIME `metadata-contract`, `context-gap-measurement`, `content-controls-and-explicitly-approved-revisions`, `default-v6-core-lifecycle`, `read-only-runtime-exit-inventory` and `f03-signed-and-local-cooperative-owner-recovery` (last as an explicit ID at the recovery pointer for the domain doc). Thus planner L48/237/239, explorer L72, project-knowledge skill L22/36 and prompt-template L19 need no edit. Preserve referenced historical fragments at core routing points where immutable consumers require them. Keep RESULT L188–190 default journal/compile semantics and producer obligations; remove stale rollout narration only. Condense PLANNING history/duplication enough to offset added guide rows on selection alone.

## Step 5 — reporting and presentation

**Advisory stdout (CHG-002).** After the existing success line, emit six `cold_read_bytes ` lines in table order, each followed on that same line by compact JSON with exactly these keys in this order. Example at baseline:

```text
cold_read_bytes {"path":"selection","members":[".agents/orchestration/ORCHESTRATOR.md",".agents/orchestration/contracts/PLANNING_CONTRACT.md"],"total":64839,"baseline":64839,"delta":"+0"}
```

Use `contract_fingerprints.py` workspace-relative POSIX paths and raw bytes without changing its CLI/discovery. List distinct members once in table order; `total` is their byte sum, `baseline` the fixed pre-migration integer below (never recomputed from a fixture), `delta` the signed decimal string `total − baseline` (`+0`, `+12`, `-12`; no padding). Reconcile any step-0 input drift before freezing the comparison. O = ORCHESTRATOR, P/R/D/T/X = PLANNING/RUNTIME/DISPATCH/TESTING/RESULT cores. Unscoped orchestrator cold reads, no optional delegation/partition; include declared v1 result where shown. Not a runtime selector.

| Path ID | Operation | Required set | Baseline bytes |
|---|---|---|---:|
| `selection` | Selection only | O P | 64839 |
| `fresh_v6` | Fresh v6 through first analysis dispatch | O P R D | 302221 |
| `pre` | Default PRE dispatch | O R D T X + TESTING_APPENDIX_PRE.md | 344766 |
| `testing` | Final TESTING dispatch | O R D T X + TEST_SCOPE_SELECTOR.md | 351053 |
| `review` | Accept review result and reconcile | O R X + ADVISOR_RECONCILIATION.md | 261867 |
| `s_validation` | Existing S validation with shared indexing/accounting, no dispatch | O R + RUNTIME_APPENDIX_FLEX.md then RUNTIME_APPENDIX_B.md as each is extracted (inline before) | 213200 |

Then emit these exact stdout warning lines, exit 0 on warnings alone:

- `WARNING cold_read_bytes growth path=<id> delta=<signed delta>` once per positive delta in table order, none for zero or shrinkage.
- `WARNING delivery-code core heading <path>: <title>` once per coded heading in P/R/D/T/X order then source order. Use the same POSIX paths and trimmed title without ATX markers. Include delivery labels such as Batch H, Phase 1, TASK-001, P1-F01, F03, E01, W03 and `Synthetic coded heading (D99)`; exclude fences, retained anchor IDs and ordinary “Two-Phase” or “Batch-first” headings.

Tester migrates exact pins with each owner's cutover (not an OR across old and new); preserve negative cases and scope regexes to paragraphs. Production-pin targets in `validate_agent_contracts.py` and `validate_test_scope_selector.py` remain exact and in place. Reflow only ordinary prose last in a separate reversible patch. Never wrap tables, templates, transitions, fences, parser lines, commands, wire keys, pinned headings or line-sensitive literals. Do not mask failures by fabricating missing markers.

Rollback: step 0 has no product delta. Revert step 1 with its checks after dependent cutovers are undone. Restore trimmed material with its original references for step 2. Each extraction is one reversible patch set including owner, required-set entry, routing, links, affected pins and reporting membership. Keep cross-group pointers through stable core routing points where needed so removing one group restores inline authority without breaking others. Reverse consolidation to the last split version; undo formatting separately. Never patch over a missing rule with a second authority. No runtime downgrade, evidence rewrite or unapproved staging.

## Delivery declarations

Use versioned trace 1 for this new package. Omit optional execution units: one implementer owns overlapping cores, validator and index in one ordered dispatch; rollback groups aren't independent writers. No scaffold or cleanup is needed.

```yaml
preparation_targets: []
no_preparation_rationale: Existing validator CLI and real Markdown fixtures expose all PRE outcomes without production scaffolding or reconciliation.
```

`docs/domain/index.md` already exists. Existing admission and intent-binding identities do not own validator semantics. Register one capability for the two closely coupled tooling decisions, not one per file. Use the project-knowledge template and one index writer. The shared test file also maps to admission, whose behavior is unchanged. No legacy backfill. The orchestrator must check the full exact production, test and capture union via default-v6 scope-plan and activation-plan before review; preview does not approve writes.

```yaml
knowledge_bootstrap: false
knowledge_targets:
  - capability: harness.contract-loading
    doc: docs/domain/harness/contract-loading.md
    operation: create
    capture_class: new_capability
    tasks: [TASK-004]
knowledge_registry_changes:
  - capability: harness.contract-loading
    doc: docs/domain/harness/contract-loading.md
    operation: register
    sources: [.agents/scripts/validate_workflow_contracts.py, .agents/tests/test_contract_validators.py]
    tasks: [TASK-004]
no_knowledge_rationale:
  - capability: harness.core-admission
    code: no_behavior_change
    capture_class: mechanical
    paths: [.agents/orchestration/ORCHESTRATOR.md, .agents/orchestration/contracts/RUNTIME_CONTRACT.md, .agents/orchestration/contracts/TESTING_CONTRACT.md, .agents/orchestration/wf_feature_development/state-model.md, .agents/orchestration/wf_bug_resolving/state-model.md, .agents/orchestration/wf_quick_update/state-model.md, .agents/tests/test_contract_validators.py]
    note: Admission rules and model semantics stay identical while links and their pins move.
  - capability: harness.knowledge-intent-binding
    code: no_behavior_change
    capture_class: mechanical
    paths: [.agents/orchestration/contracts/PLANNING_CONTRACT.md]
    note: The existing v2 declaration and approval boundary remain authoritative.
  - capability: unmapped
    code: no_capability
    capture_class: mechanical
    paths: [.agents/orchestration/contracts/DISPATCH_CONTRACT.md, .agents/orchestration/contracts/RESULT_CONTRACT.md, .agents/orchestration/contracts/RUNTIME_APPENDIX_LEGACY.md, .agents/orchestration/contracts/RUNTIME_APPENDIX_B.md, .agents/orchestration/contracts/RUNTIME_APPENDIX_HARNESS.md, .agents/orchestration/contracts/RUNTIME_APPENDIX_FLEX.md, .agents/orchestration/contracts/RUNTIME_APPENDIX_RECOVERY.md]
    note: Relocation of existing procedures and cross-references adds no runtime behavior.
```
