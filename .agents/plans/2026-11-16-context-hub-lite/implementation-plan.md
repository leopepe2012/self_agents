# Context Hub Lite v1.2 — Implementation plan

Goal: ship reference-first explorer evidence and an opt-in planner pilot in independently useful increments. Architecture: additive runtime evidence objects plus a read-only selector; existing orchestrator procedures own acceptance and fallback. Stack: Python standard library, existing Markdown contracts, unittest. This is a plan, not mutation authority. Follow the repository's role-owned workflow, not an inline coding recipe.

Spec: [spec.md](spec.md). Delivery dependencies and exact approved-path candidates: [tasks.md](tasks.md). Verification intent and commands live only in [verification-plan.md](verification-plan.md).

Revision 2 (D1–D6): **P1 only in WF-CTXHUB-001**; P2/P3 remain later-instance plans. S1/S2 approved; S3 adds CHG-014/CHG-015 for executable acceptance and subprocess tests, pending revised-package approval. DEC-003 now reacts only to validator-reported invalid records. Option A is selected for later P3. Preparation clarification: P1 needs no scaffold or reconciliation, so its declaration is empty and TASK-014 is not required; PRE-S-002 remains only a historical surface label, not an active preparation target.

## Decision traceability

The decisions remain defined in spec.md; these references map them to their implementation changes without changing scope.

| Decision | Realizing changes |
|---|---|
| DEC-001 — Serialization and kind precedence | CHG-001, CHG-002, CHG-003, CHG-006, CHG-014 |
| DEC-002 — Dispatch provenance without a registry | CHG-001, CHG-002, CHG-009, CHG-014 |
| DEC-003 — Non-blocking optional intake | CHG-002, CHG-003, CHG-008, CHG-014 |
| DEC-004 — Selection interface and mandatory references | CHG-008, CHG-009 |
| DEC-005 — Eligibility, freshness and exclusions | CHG-008, CHG-009 |
| DEC-006 — Procedure homes and measurement | CHG-002, CHG-004, CHG-009, CHG-012, CHG-013 |
| DEC-007 — Token capture options | CHG-012, CHG-013 |
| DEC-008 — Evaluation without a third rule | CHG-012, CHG-013 |
| DEC-009 — Executable accept helper | CHG-002, CHG-003, CHG-007, CHG-014, CHG-015 |

## Verified starting points

Direct source inspection confirms:

- `validate_runtime_state.py:374–390,438–452`: persisted `agent_outputs` entries are checked only for result_contract presence; nonmatching dictionaries are currently unchecked.
- `tester_stage.py:173–191`: every open/close candidate is sent through that validator. Preserve this behavior; DEC-003 is a prerequisite for safe optional intake.
- `prune_runtime_artifacts.py:47–80,105–118,211–215`: recursive string references keep a full runtime-relative handoff path; a named exception currently keeps dispatch metrics.
- `explorer.md:48–54`: prose handoff only; no metadata format. Adapters are not targets.
- RUNTIME_CONTRACT Metadata and Retention sections, DISPATCH_CONTRACT Agent Dispatch section, and SUBAGENT_TASK_PROMPT_TEMPLATE References row already provide the insertion seams. RESULT_CONTRACT:144 receives the approved S1 wording correction.
- `test_runtime_state_schema.py:239–253` pins mixed legacy/result entries; `test_prune_runtime_artifacts.py:184–200` pins metrics retention. `.github/workflows/agent-contracts.yml:38–81` enumerates test files individually and omits prune tests.
- Accepted exploration q6/q8/q9 supplies workflow path, OMP usage and historical-transcript evidence. No code index exists in the root listing. No historical-state compatibility outside this checkout or OMP stats filtering is claimed verified.
- For S3, directly inspected `dispatch_assurance.py:41–83` (lexical paths, per-ancestor symlink/reparse checks) and `check_result_contract.py:107–161` (inside-root resolution and single marker block). Reuse those patterns without modifying either script.

## P1 — Evidence and measurement foundation

Requirements: REQ-001, REQ-002, REQ-003, REQ-004, REQ-005, REQ-006, REQ-007, REQ-008, REQ-009, REQ-020, REQ-021, REQ-022. Code plus contract changes. Usable alone: root-explorer evidence is preserved with formal provenance, malformed intake cannot poison runtime state, and baseline gaps/fallbacks survive terminal pruning. No optional prompt delivery occurs.

| Change | Action / verified target | Intended outcome | Requirements |
|---|---|---|---|
| CHG-001 | Modify `.agents/agent_instructions/explorer.md`, Expected output | Define the optional root-requested metadata block and echoed binding; preserve gate, source labels and nested constraints. | REQ-001, REQ-009 |
| CHG-002 | Modify `.agents/orchestration/contracts/RUNTIME_CONTRACT.md`, Metadata and Retention | Canonical DEC-001–003,006 record/acceptance/reconciliation procedure, four formal checks, safe publish ordering, gap/fallback definitions and retention. Amend existing line 100's blanket legacy wording. No approval authority. | REQ-002–REQ-009, REQ-020–REQ-022 |
| CHG-003 | Modify `.agents/scripts/validate_runtime_state.py`, `validate_agent_output_entries` | Add exact-marker shape and record-relation validation after result-contract precedence; expose a pure record-error helper reused by P1 acceptance and later P2 selection. Preserve existing CLI/template behavior. | REQ-004–REQ-007 |
| CHG-004 | Modify `.agents/scripts/prune_runtime_artifacts.py`, named exception and module docstring | Retain context-gaps.jsonl with the existing metrics exception; leave dry-run/terminal/safety behavior intact. Full handoff_ref already traverses existing keep logic. | REQ-003, REQ-022 |
| CHG-005 | Modify `.agents/tests/test_runtime_state_schema.py`, `.agents/tests/test_prune_runtime_artifacts.py`, `.agents/tests/test_contract_validators.py`, `.agents/tests/test_tester_stage.py` | Tester-owned behavioral coverage of new record kind, procedure obligations, retention and unchanged stage semantics. Extend existing fixtures rather than adding a framework. | REQ-001–REQ-009, REQ-020–REQ-022 |
| CHG-006 | **S1 approved:** modify `.agents/orchestration/contracts/RESULT_CONTRACT.md:144` | Limit old unchecked-legacy claim to entries not matching another explicitly defined kind; point to RUNTIME_CONTRACT. No envelope, registry, result validation or artifact changes. | REQ-004, REQ-007 |
| CHG-007 | **S2 approved:** modify `.github/workflows/agent-contracts.yml` | Register prune and new accept-helper tests explicitly in the current per-file style. | REQ-002, REQ-003, REQ-005, REQ-008, REQ-022 |
| CHG-014 | **S3:** create `.agents/scripts/accept_context_handoff.py` | DEC-009 CLI executes formal checks 2–4, computes anchors and returns candidate record plus original handoff bytes as base64. Reuse CHG-003 shape helper; no writes or runtime authority. | REQ-002–REQ-005, REQ-007–REQ-009 |
| CHG-015 | **S3:** create `.agents/tests/test_accept_context_handoff.py` | Tester-owned real subprocess tests of positive/negative intake, byte preservation, anchors, shared shape compatibility and no writes; manual receipt/provenance judgments remain separately replayed. | REQ-001–REQ-003, REQ-005, REQ-007–REQ-009 |

Material order: CHG-003's shared pure shape helper precedes CHG-014; producer/protocol, validator and accept helper ship as one release boundary. The helper returns diagnostics rather than process-global failures so both CLI consumers retain their own exit behavior. Root prompt binding and helper invocation are documented in P1 RUNTIME_CONTRACT, so P1 does not depend on P2 DISPATCH changes. Only the orchestrator writes handoff/state after manual receipt/provenance judgments; stdout is a candidate, not acceptance. It sets supersedes only after checking predecessor relations and validates the staged state before publishing. Shape validation never reads live source contents. Existing invalid records are withdrawn only upon validator diagnostics, not a proactive resume/stage scan.

## P2 — Selective delivery (later workflow; not executable in this instance)

Requirements: REQ-010–REQ-019. Code plus contract changes. Depends on shipped P1, not the baseline tally. Usable alone with P1: opt-in same-workflow planner delivery, read-only selector, stale annotations and warnings; no measurement verdict required.

| Change | Action / verified target | Intended outcome | Requirements |
|---|---|---|---|
| CHG-008 | Create `.agents/scripts/select_optional_context.py` | Implement DEC-004/005 CLI: eligibility, shared record validation, integrity/path checks, supersession, mandatory de-duplication, stale labels, literal producer gaps, warning-only budget and fail-open orchestration diagnostics. No runtime/provider package dependency. | REQ-010–REQ-018 |
| CHG-009 | Modify `.agents/orchestration/contracts/DISPATCH_CONTRACT.md` | Add compact procedure: actual runtime/role, opt-in/Jev/group detection, root token dispatch, authoritative mandatory-reference list, invocation and conditional Reference insertion. Cross-link runtime acceptance/reconciliation; preserve mandatory inline payloads and assurance boundaries. | REQ-009–REQ-019 |
| CHG-010 | Create `.agents/tests/test_select_optional_context.py`; extend `.agents/tests/test_contract_validators.py` | Tester-owned CLI/contract coverage using temp roots and UTF-8 subprocesses; no committed runtime fixture tree. | REQ-010–REQ-019 |
| CHG-011 | **S2 approved; later P2:** modify `.github/workflows/agent-contracts.yml` | Register the new selector test file when P2 lands; do not register unrelated currently omitted suites. | REQ-018 |

Material order: produce mandatory References first, call selector with the actual complete list, then append optional content. Never insert after assured binding or target an assured role. The selector imports only the small validation helper from the existing validator; it does not execute full-state validation, repair state, scan other workflows, mutate notes, or determine dispatch authority. Root path validation and filesystem safety must agree with DEC-001/005; preserve existing script-local stdlib conventions rather than extracting a new path utility framework.

## P3 — Prospective sampling and evaluation (outside this instance)

Requirements: REQ-023–REQ-025. Operational procedure only, plus documentation of selected option A. Baseline collection starts after P1; evaluation requires P2 and real samples. No token hook or measurement script is planned. None of these P3 changes/tasks executes in this P1-only instance.

| Change | Action / target | Intended outcome | Requirements |
|---|---|---|---|
| CHG-012 | Modify `.agents/orchestration/contracts/DISPATCH_CONTRACT.md` | Record Q28–Q30 sampling and DEC-007 selected token procedure; define group notes, historical-first fallback and criteria before collection. | REQ-023–REQ-025 |
| CHG-013 | Orchestrator operational artifacts, not product code | Assign groups; preserve raw OMP session attribution; log actual gaps/fallbacks in existing workflow evidence locations; compile the user-reviewed cohort report. | REQ-020, REQ-021, REQ-023–REQ-025 |

Do not manufacture historical samples from old plan summaries, claim tokens from tester metrics, or delay P1 shipment for cohort completion. The final report for this instance leaves REQ-010–REQ-019 and REQ-023–REQ-025 open, distinguishes the selected token design from operational capture, and directs later workflows to reuse this plan.

## Preparation declaration

```yaml
preparation_targets: []
no_preparation_rationale: "P1 PRE authors subprocess tests against the specified accept-helper CLI without requiring a production scaffold. Existing validator/prune surfaces need no preparation. No existing Hub scaffold requires retention, cleanup or replacement."
```

Rule: PLANNING_CONTRACT.md §Codebase preparation declaration (line 7) permits an empty declaration with rationale when no required reconciliation remains; planner.md §Codebase preparation declaration (line 233) explicitly permits it when no preparation applies. TESTING_CONTRACT.md lines 9 and 166 route valid empty declarations directly to PRE when preparation/reconciliation is absent; lines 11 and 204 describe actual scaffold/manifest work, not a mandatory dispatch merely because a new CLI will exist. No rule requires a nonempty declaration for an absent subprocess CLI that PRE need not import.

Accordingly, retire TASK-014 as not required and enter PRE after TASK-001 approval. Tester records absent-CLI readiness under the ordinary no-preparation PRE rules; an attempted missing-script runtime error is not a passing check or automatically expected-red. No preparation manifest, stub or preparation-only compile dispatch is required. Actual behavioral implementation and compile validation remain TASK-003; final subprocess execution remains mandatory.

Retained later-P2 surface (not an active preparation target): PRE-S-001, `.agents/scripts/select_optional_context.py` CLI, `kind: new_script`, DEC-004 shape (repeated --mandatory-ref; References stdout, diagnostics stderr, exit 0/2), TASK-006/007/008, PRE-O-006/007/008/009, no-scaffold rationale as above. A later P2 workflow reactivates that declaration after approving its own scope.

## Invariants, risks and rollout

Preserve every INV in spec. Do not change state-model/schema files, result registry/envelope, `dispatch_assurance.py`, `tester_stage.py`, adapters, `.omp/config.yml`, or ORCHESTRATOR.md. S1 is wording only; S2 is explicit per-file CI registration only.

- **Runtime poisoning:** strict candidate validation before publish, and withdrawal only for validator-reported Hub-only failures; no proactive resume/stage scan or tester-stage suppression. Preserve original invalid objects as legacy text. Unrelated errors remain failures.
- **Untrusted evidence:** exact token equality is provenance bookkeeping, not cryptographic identity or truth. Literal gaps remain evidence, never instructions. Unsafe paths never become permissions.
- **Races:** hash files at acceptance and again at selection; later source edits are labeled stale on the next selection. This is not a filesystem lock. Failed handoff storage does not publish a dangling accepted record.
- **Legacy collision:** exact marker and result-first precedence minimize collisions; external historical keys remain unverified. No migration or bulk rewrite.
- **Drift:** the accept helper and later selector reuse the validator's pure shape helper. Contract fingerprint changes require reload; cached pre-change validator evidence is not fresh post-change evidence.
- **Partial rollout:** P1 writes no prompt rows. P2 begins disabled; only explicitly approved pilot workflows enable it. P3 user verdict is not an automatic transition.
- **Rollback:** remove the Hub opt-in for future dispatches; preserve collected evidence and group notes. Leave additive validation and named retention available while records remain. Do not roll back validator support before removing/archiving exact-marker records through orchestrator-owned reconciliation. Existing mandatory dispatch behavior remains usable.
- **Review disposition:** S1/S2 approved; S3's exact helper/test design awaits revised-plan approval. Option A selected. Only P1 is executable here; unselected requirements are not claimed completed.

Completion is phase-specific: requirements for each approved phase have accepted owner handoffs, compile evidence for code, tester evidence and review. Live cohort success is separate from implementation success. See the separate verification plan; no test execution has been performed during planning.

## Revision 3 — WF-CTXHUB-002 (Phase 2)

This section is the current implementation plan, pending TASK-015 approval; earlier P1-only/later-P2 statements, stale starting-point claims and preparation declarations are historical for WF-CTXHUB-001, not current routing instructions. P1 shipped at `55ac407`. Active requirements: REQ-010, REQ-011, REQ-012, REQ-013, REQ-014, REQ-015, REQ-016, REQ-017, REQ-018, REQ-019. P3 is excluded. Recommendations S4-A, S5-B, S6-A are executable as specified by spec DEC-010, DEC-011, DEC-012, once explicitly approved.

### Current verified seams

Independently read for this revision: `.agents/scripts/validate_runtime_state.py:372-507` provides `CONTEXT_HUB_ID`, pure `context_hub_path_is_safe`, `context_hub_dispatch_errors`, `context_hub_record_errors`, and the separate global-error relation loop in `validate_agent_output_entries`. The shape helper is not relation validation; no helper computes superseded IDs. Selector uses the constant/record helper (which already calls dispatch/path helpers), with DEC-010 local relation checks. Do not import full-state validation or parse its global errors under S4-A.

`.agents/scripts/accept_context_handoff.py:21-28,50-68,71-96,129-166` establishes bytecode suppression, ancestor safety, standalone marker parsing and original-byte hashing. Reuse `safe_target` from that existing script for filesystem safety without editing it; for sources use `exists=False`, then classify missing/unreadable reads as stale while unsafe paths exclude. Reuse is a script-local stdlib import, not a new utility framework. Handoffs must be readable regular files with matching hashes.

`.agents/orchestration/contracts/DISPATCH_CONTRACT.md:53-60` is the new procedure insertion seam; preserve the assured-role preflight below it. `.agents/orchestration/contracts/RUNTIME_CONTRACT.md:104,134` contains the S5/S6 wording. Intake `accept.stderr` and `exp_be59dc488c33f597.received.txt` corroborate F1 without rerunning failure. `.agents/scripts/validate_subagent_dispatch.py:45-46,145-178` requires literal requirements in both spec and implementation plan, cases in verification plan plus execution JSON, tasks in tasks. Ranges do not supply interior IDs.

`.agents/tests/test_contract_validators.py:1192-1290` is an existing contract-assertion precedent, not existing P2 coverage. `.github/workflows/agent-contracts.yml:38-39,82-85` already registers contract, prune and intake suites; add only the selector step. Explorer-report line 28–29 for the contract test registration was inaccurate; direct inspection locates it at 38–39. No `.codegraph/` exists in the root listing; no index creation is proposed.

### Active change map (supersedes earlier P2 rows)

| Change | Owner / action / target | Intended outcome | Requirements |
|---|---|---|---|
| CHG-008 | implementer; create `.agents/scripts/select_optional_context.py` | DEC-004, DEC-005, DEC-010, DEC-011 CLI; complete eligible membership, safe freshness, relation validity, rendering, no writes | REQ-010, REQ-011, REQ-012, REQ-013, REQ-014, REQ-015, REQ-016, REQ-017, REQ-018 |
| CHG-009 | implementer; modify `.agents/orchestration/contracts/DISPATCH_CONTRACT.md` | Compose mandatory references, pass actual runtime/role and full mandatory list, select then append conditional evidence; rerun after prompt changes; optional failure preserves original dispatch; cross-link acceptance and approved S5/S6 procedure | REQ-010, REQ-011, REQ-012, REQ-013, REQ-014, REQ-015, REQ-016, REQ-017, REQ-018, REQ-019 |
| CHG-010 | tester; create `.agents/tests/test_select_optional_context.py`; extend `.agents/tests/test_contract_validators.py` | Observable subprocess and canonical procedure coverage; isolated fixtures, no committed runtime tree | REQ-010, REQ-011, REQ-012, REQ-013, REQ-014, REQ-015, REQ-016, REQ-017, REQ-018, REQ-019 |
| CHG-011 | tester; modify `.github/workflows/agent-contracts.yml` | Explicit per-file selector registration, retaining prior registrations | REQ-018 |
| CHG-016 | implementer; modify `.agents/orchestration/contracts/RUNTIME_CONTRACT.md` only if S5-B or S6-A/S6-B approved | Bounded phase wording and received-text procedure; no schema, runtime mechanism or helper CLI change under recommendations | REQ-019; finding F1 |

REQ-009 is a completed P1 behavior checked as nested-origin regression inside VP-007, not reopened by CHG-009. Production does not modify tests; tester does not modify canonical contracts. Conditional S4-C adds only validator/helper extraction plus its existing test artifact as listed in tasks; S4-B changes only the selector's relation approach. Conditional S6-B adds producer instruction scope. No alternative silently inherits approval.

### Phase 2 preparation declaration

```yaml
preparation_targets: []
no_preparation_rationale: "P2 PRE authors real subprocess tests against the specified selector CLI without importing a missing module or needing a production scaffold. Existing contract and intake surfaces need no preparation. No existing selector scaffold requires retention, cleanup or replacement; no reconciliation remains."
```

This is the sole current declaration under PLANNING_CONTRACT §Codebase preparation declaration. The earlier P1 declaration is historical. PRE-S-001 is retired as a historical surface label, not a target; TASK-006 is not required, with no dispatch, preparation manifest, stub or compile-only preparation run. TASK-007 depends on TASK-015 approval, not TASK-006. Absent selector execution is readiness-only in PRE, never a successful check or automatically expected-red; existing changed contract boundaries retain baseline/failure evidence. Behavioral implementation/compile and final subprocess verification remain required.

### Ordering and release

Approval of exact scope/choices → sequential PRE → selector and canonical procedure implementation (including approved CHG-016) → implementer compile → fresh final testing and impact-selected regression → separate code review → orchestrator Phase 2 report. No cohort wait. Full verification details remain in verification-plan.md.

Keep all nine invariants and the forbidden paths from spec. No changes to tester_stage.py, dispatch_assurance.py, registry/envelope/schemas, runtime-state version, state models, ORCHESTRATOR.md or adapters; stdlib only; no new contract. S6-A fixes a received-text interpretation, not provenance or approval. Rollout is disabled by default; enable only with an approved per-workflow note. Rollback removes that note for future dispatches while retaining evidence/mandatory references. Contract changes invalidate pre-change cached evidence. P1 CI is not yet confirmed and is disclosed, not invented as a passed dependency.

## Revision 4 — WF-CTXHUB-003 (Phase 3, TASK-010)

This section is the current implementation plan for WF-CTXHUB-003, pending TASK-017 approval. It is this quick-update instance's `quick_execution_brief`. The earlier "P3 outside this instance" statements, the earlier P3 change rows and the Revision 3 seams are history for WF-CTXHUB-001 and WF-CTXHUB-002. Decisions and acceptance conditions: spec Revision 4. Tasks and exact paths: tasks Revision 4. Verification: verification-plan Revision 4 only.

Active requirements: REQ-023, REQ-024, REQ-025. Completed requirements clarified without being reopened: REQ-017, REQ-018, REQ-019. Active changes: CHG-012, CHG-017, CHG-018, CHG-019, CHG-020. Excluded: CHG-013.

```yaml
quick_execution_brief:
  objective: "Write the approved Phase 3 measurement procedure into DISPATCH_CONTRACT.md as one new subsection, add one clarifying paragraph on paste position, and relax the FR-001 test pins."
  source_context_refs:
    - "spec.md Revision 4: DEC-013, DEC-014, DEC-015; spec.md DEC-006, DEC-007, DEC-008"
    - ".agents/orchestration/runtime/WF-CTXHUB-003-evidence/quick-update-brief.json"
    - ".agents/orchestration/runtime/WF-CTXHUB-002-evidence/final-review.json (FR-001)"
  expected_behavior:
    - "The dispatch contract states sampling (REQ-023), token attribution (REQ-025) and evaluation (REQ-024) before any sample is collected."
    - "Gap and fallback recording stays in RUNTIME_CONTRACT.md and is linked, not restated."
    - "The procedure and its result have no runtime authority."
    - "Harmless rewording of two Phase 2 clauses and harmless CI formatting no longer fail the contract suite; real deletions still do."
  change_map: "see 'Change map' below"
  preserve: "see 'Constraints on the contract text' below"
  constraints: "spec INV-1, INV-2, INV-3, INV-4, INV-5, INV-6, INV-7, INV-8, INV-9; one production file; one test file"
  risk_check:
    level: low
    escalation_triggers: "see 'Risk check' below"
```

### Decision traceability

| Decision | Realizing changes |
|---|---|
| DEC-006 — Procedure homes and measurement | CHG-012, CHG-017 |
| DEC-007 — Selected token capture option A | CHG-012, CHG-017 |
| DEC-008 — Evaluation without an invented third rule | CHG-012 |
| DEC-013 — Sample note form and attribution keys | CHG-017, CHG-020 |
| DEC-014 — Cohort counting and alternation | CHG-012, CHG-020 |
| DEC-015 — Contract placement, preserved text and verification form | CHG-012, CHG-018, CHG-019, CHG-020 |

### Verified seams (HEAD `cf9267f`, read for this revision)

- `.agents/orchestration/contracts/DISPATCH_CONTRACT.md`: `## Agent Dispatch Contract` starts at line 25. `### Context Hub Lite optional planner delivery` is lines 60 to 82. `### Return channel declaration` is line 84. The baseline-exclusion sentence is in line 64, the "repeat the flag" sentence in line 74, and the paragraph that begins "On exit 0" is line 76. The Revision 3 anchor "DISPATCH_CONTRACT.md:53-60" is stale. The file has CRLF line endings in the worktree.
- `.agents/orchestration/contracts/RUNTIME_CONTRACT.md`: `### Context-gap measurement` is line 140. Lines 142 to 146 hold the gap and fallback line shapes, the a/b/c definitions, once-per-incident counting, the retrospective label and "unknown, never zero". This file is not changed.
- `.agents/tests/test_contract_validators.py`, class `ContextHubPhase2ContractTests` (line 1501):
  - `dispatch()` returns the whole "Agent Dispatch Contract" section. `optional_delivery()` and `assured_binding_statements()` cut the Phase 2 subsection at the next `##` or `###` heading.
  - `DELIVERY_CLAUSES` is lines 1548 to 1554. The CI scanner is lines 1566 to 1582.
  - The layout pin is line 1598 and the baseline pin is line 1610. The forbidden-string check is lines 1615 to 1619.
  - The deletion proofs that start at lines 1636 and 1664 require the assured-binding sentence and each clause sentence to occur exactly once in the section.
  - The CI deletion proof and its decoys are lines 1699 to 1729.
- Other readers of `DISPATCH_CONTRACT.md`, found by search: `validate_agent_contracts.py` (one `current_state` marker), `validate_test_scope_selector.py` (one `test_execution_plan` marker), `validate_workflow_contracts.py` (file present and linked), three literal sentences of "Codebase preparation dispatch" in `test_contract_validators.py`, and the frozen-instruction list of `dispatch_assurance.py`. An insert-only change affects none of their checks.
- `.github/workflows/agent-contracts.yml`: one `- name:` line and one `run:` line per suite. The three enrolled suites are the last three unittest steps. The CI test reads the file as text. This file is not changed.
- `.agents/scripts/validate_subagent_dispatch.py`: `contains()` matches literal IDs. Requirement IDs are checked in the spec and in this file, task IDs in tasks, case IDs in the verification plan and in the execution plan. `REQ-024` did not occur literally in this file before this revision.
- No `.codegraph/` index exists in the root. None is proposed.

### Change map

| Change | Owner / action / target | Placement seam | Intended outcome | Requirements |
|---|---|---|---|---|
| CHG-012 | implementer; modify `.agents/orchestration/contracts/DISPATCH_CONTRACT.md` | New subsection `### Context Hub Lite pilot sampling and evaluation`, inserted between line 82 and the heading at line 84 | REQ-023: historical-first, otherwise prospective alternating assignment; one group note per sampled workflow; no relabelling; 10 completed measurable workflows per group; exclusions, missing data and type composition reported; sampling never gates work. REQ-025: option A, one workflow per dedicated main OMP session; `input + cacheRead + cacheWrite` per usage-bearing message record, counted once; orchestrator and planner only; null on ambiguity or a missing component. REQ-024: pooled and per-type gap rates with raw counts; token means; Expand only at all four criteria; Stop when the pooled rate does not fall; every other outcome is the user's; not-evaluable cases. All of it links to the runtime contract for gap and fallback recording and creates no authority. | REQ-023, REQ-024, REQ-025 |
| CHG-017 | implementer; modify the same file, inside the new subsection | The sample-note paragraph of the new subsection | DEC-013: the `; `-separated form is required; the group assignment is the first field; attribution keys `session_id` and `planner_id`; runs without a sample note are never counted. Refers back to the existing baseline-exclusion sentence; does not reword it. | REQ-023, REQ-025 |
| CHG-018 | implementer; modify the same file, inside the Phase 2 subsection | One new paragraph after line 76 and before the paragraph at line 78 | The emitted selector block directly follows the last mandatory References row, with no blank line or other text between, so the optional rows continue the same table. No existing sentence changes. | REQ-017, REQ-019 (clarified, not reopened) |
| CHG-019 | tester; modify `.agents/tests/test_contract_validators.py`, class `ContextHubPhase2ContractTests` | `DELIVERY_CLAUSES`, `CI_DISCOVER_RUN`, `ci_discover_steps`, `ci_enrollment_gaps`, and the test methods that use them | FR-001: the repetition and base-path obligations are checked by meaning; CI enrollment is checked per step block and accepts equivalent explicit per-file commands; the two formatting decoys become passing cases and a genuinely missing suite replaces them. Subsection scoping and every deletion proof stay. | Finding FR-001; verification of REQ-018, REQ-019 |
| CHG-020 | tester; modify the same test file and class. Only when A6 is approved as recommended | New test methods; no existing method is weakened | Meaning-level assertions for the clauses marked "auto" in the verification plan, scoped to the new subsection, with one deletion proof and one rewording proof. Includes the paste-position clause of CHG-018. | REQ-023, REQ-024, REQ-025; REQ-019 |

CHG-013 is not part of this instance. Production does not modify tests. The tester does not modify contracts or the CI workflow.

### Content of the new subsection (CHG-012, CHG-017)

The clause checklist in the verification plan (Revision 4) is the acceptance list. This outline gives the order and the sources. Wording is the implementer's.

1. Opening. Purpose: a procedure declared before collection. It is measurement only and creates no gate, transition, approval or verdict consumer. Eligibility by reference to the Phase 2 subsection. Recording and classification by link to `./RUNTIME_CONTRACT.md#context-gap-measurement`. Clauses P3-X01, P3-X02, P3-S02.
2. Sampling. Source DEC-006 and DEC-014. Clauses P3-S01, P3-S03, P3-S07, P3-S08, P3-S09, P3-S10.
3. Sample note. Source DEC-013. Clauses P3-S04, P3-S05, P3-S06, P3-S11, P3-T02.
4. Token attribution. Source DEC-007. Clauses P3-T01, P3-T03, P3-T04, P3-T05, P3-T06, P3-T07, P3-T08.
5. Evaluation. Source DEC-008. Clauses P3-E01, P3-E02, P3-E03, P3-E04, P3-E05, P3-E06, P3-E07.

Keep it compact: about the size of the Phase 2 subsection or smaller. The concise documentation policy applies.

### Constraints on the contract text

- **Insert-only.** No existing line of `DISPATCH_CONTRACT.md` is changed or removed. CHG-018 is a new paragraph, not an edit of line 76. Keep CRLF line endings.
- **Heading.** Exactly `### Context Hub Lite pilot sampling and evaluation`, once, at the stated position. No other heading is added.
- **Forbidden strings.** The new text contains none of `CONTEXT_HUB_METADATA_BEGIN`, `handoff_sha256`, `accept_context_handoff.py --root`.
- **Link, do not restate.** No gap or fallback line shape (no `{dispatch:`), no a/b/c definition, no counting rule copied from the runtime contract.
- **No repeated Phase 2 sentences.** Do not repeat a Phase 2 sentence verbatim. The new text does not mention assured dispatches or `--mandatory-ref`. The Phase 2 deletion proofs need those sentences to occur once.
- **No masking.** The new subsection does not contain the literals that the Phase 2 text tests look for anywhere in the section (clause P3-X07 lists them). Refer to the Phase 2 rules instead of repeating the workflow names, `TARGETED_EXPLORATION`, the opt-in note or the Jev note. Write "one separate notes entry", as DEC-006 does.
- **Terms.** "Fallback" means only the measurement line of the runtime contract. The move from historical to prospective sampling is described as "when no usable historical transcript exists". No instruction to wait for P1 or P2.
- **Literals that must appear exactly.** `context_hub_sample=baseline`, `context_hub_sample=pilot`, `; `, `session_id`, `planner_id`, `input`, `cacheRead`, `cacheWrite`, `totalTokens`, `model_usage`, `10`, `30%`, `15%`, `Expand`, `Stop`. These are interface values and decided numbers, not prose pins.
- **No new mechanism.** No script, hook, schema, state field or file is named as required.

Edge cases the text must not contradict:

- A `wf_quick_update` workflow is assigned only when it reaches `TARGETED_EXPLORATION`; one that never does is not sampled.
- A workflow that did not run in a dedicated main session from its start has a null token value.
- A pilot workflow whose delivery emitted no rows, or fell back, stays a pilot sample.
- With a zero baseline gap rate the text says only that the reduction is not evaluable. It does not say whether Stop applies (spec DEC-014).
- The text does not say which workflows are pooled when a group exceeds 10 (spec DEC-014).

### Guidance for the test changes (CHG-019, CHG-020)

VP-017 in the verification plan gives the cases that must pass and the cases that must fail; the tester owns patterns, helper design and method names.

- Keep: scoping to the Phase 2 subsection, the deletion and outside-subsection proofs, the proof that removing only the section/line selector exclusion fails, the assured-binding check, the forbidden-string check, all replays.
- Relax: `repeat_ref` and `repeat_flag` become one repetition obligation that either existing sentence satisfies; `base_path` accepts any wording that keeps both the base file path and the exclusion of section/line selectors.
- CI: scan each step block, not adjacent lines. A suite is enrolled when a step that is not commented out runs unittest with the exact file name and no glob.
- Not relaxed: lines 1598 and 1610 and every other pin.
- CHG-020 assertions match anchors (literals, numbers, key terms close together), never a whole sentence, punctuation or word order.

### Preparation declaration

```yaml
preparation_targets: []
no_preparation_rationale: "The production change is documentation in one existing file. It adds no script, module, CLI or other new PRE surface. The tests read the contract and the CI workflow as text, so an absent subsection is an assertion failure in PRE, not a missing import. No scaffold exists that needs retention, cleanup or replacement."
```

This is the only current declaration for WF-CTXHUB-003. The earlier declarations are history. The route after approval is directly to PRE.

### Ordering and validation

TASK-017 approval → TASK-018 PRE (CHG-019, CHG-020) → one implementer dispatch for TASK-010, TASK-019 and TASK-020 (CHG-012, CHG-017, CHG-018; one file) → TASK-021 final testing, then separate code review → TASK-022 report.

No compilable artifact changes. Proposed implementer validation evidence: `validate_agent_contracts.py`, `validate_workflow_contracts.py` and `validate_test_scope_selector.py` exit 0 with `python -B`, and `git diff --numstat` shows 0 deletions for `DISPATCH_CONTRACT.md`. The orchestrator decides whether this satisfies its compile-evidence guard for a documentation-only change.

The contract change alters the contract fingerprint. The orchestrator reloads the file under its reload rule. Evidence cached before the change, and any assurance bundle prepared before it, is not fresh afterwards.

Rollback: remove the inserted subsection and paragraph. No runtime state, record or sample depends on them in this instance.

### Risk check

Level: low. One contract file with inserted text, one test file, no runtime mechanism, no machine-read interface.

Escalation triggers:

- The user adds TASK-011 or TASK-012 collection to this instance.
- A clause cannot be written without changing `RUNTIME_CONTRACT.md` or another file.
- The user wants a rule beyond DEC-006, DEC-007, DEC-008 and the refinements of spec Revision 4 written into the contract. The two undecided points of spec DEC-014 are the known examples: a recorded decision and a planner revision come first, and quick eligibility is reassessed.
- The FR-001 work needs pins beyond the three groups, or the carried candidates need existing Phase 2 sentences reworded.
- The insert-only rule cannot be kept.

Residual risks recorded for the report:

- Text checks show what the contract says. They do not show that a live orchestrator follows it.
- Several Phase 2 presence checks read the whole section and are loose patterns. Clause P3-X07 keeps the new subsection from supplying the Phase 2 literals. It does not cover the loose patterns: if a Phase 2 sentence is deleted later, text of the new subsection could satisfy one of them. This weakness predates this change and is not in the FR-001 scope.
- The CI check still reads the workflow as text and does not evaluate step or job conditions.
