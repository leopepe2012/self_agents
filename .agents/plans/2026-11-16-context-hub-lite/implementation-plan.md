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
