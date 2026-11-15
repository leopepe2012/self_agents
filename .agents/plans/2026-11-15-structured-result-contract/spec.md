# Spec — structured result contract (`structured-result-contract-20261115`)

Workflow `wf_feature_development`, state `PLANNING`. Companion artifacts: [implementation plan](implementation-plan.md), [tasks](tasks.md), [verification plan](verification-plan.md).

Sources, all under `.agents/orchestration/runtime/structured-result-contract-20261115-evidence/`: `requirement-brief.md` (RC-01 to RC-16, NF-01 to NF-03, AC-01 to AC-16), `requirement-brief-delta-1.md` (revised RC-11 and AC-10, RC-17 to RC-22, AC-17 to AC-22; it wins on conflict), `exploration-report.md`, `thinker-review.md`, `pilot-observations.json`. Runtime decisions: `metadata.additional_context.user_clarifications` entries 4 and 5.

Baseline: Git `bab54845`. `.omp/config.yml` is user-owned: it carried a user change before this workflow and may change again outside it, so no fixed content hash is pinned. The obligation is that no dispatch of this workflow changes it, verified per dispatch against the pre-dispatch baseline the orchestrator captures.

## Goal

A child's result becomes machine-addressable, tied to its real dispatch, checked by one local acceptance check on every runtime, and persisted by the orchestrator. The result shape varies by role and profile. Separately, `thinker` and `code_reviewer` may write a closed set of advisory documents.

## Scope blocks

The user can approve Block A alone or Blocks A and B. Block B depends on Block A and cannot be approved alone.

| Block | Content | Requirements |
|---|---|---|
| **A — Increment 1** | Contract core, acceptance check with three separate outcomes, orchestrator persistence, additive `agent_outputs`, the implementer implementation/remediation variant with worker-production reuse. | REQ-001, REQ-002 (in-scope roles only), REQ-003 to REQ-011, REQ-013, REQ-015, REQ-016 (constraint part), REQ-023, REQ-024, REQ-025 |
| **B — advisory write enablement** | Path-scoped write for `thinker` and `code_reviewer`, its boundary tooling, and a locator-only result variant. | REQ-011 (as revised), REQ-017 to REQ-022, REQ-023 |
| **Roadmap — not in this plan** | See [Roadmap](#roadmap--not-in-scope). | REQ-012, REQ-014, the rest of REQ-002, the optional part of REQ-016 |

## Requirement IDs

Each package ID maps one-to-one to a source ID, which stays valid for traceability.

| ID | Source | Block | Requirement (short form; the brief and delta hold the full text) |
|---|---|---|---|
| REQ-001 | RC-01 | A | One result contract independent of any runtime transport; the same acceptance on OMP, Claude Code and Codex. |
| REQ-002 | RC-02 | A (partly) | Result shape varies by role and profile; selection distinguishes profiles that share `(agent, current_state)`. Block A covers implementer and delegated worker only. |
| REQ-003 | RC-03 | A | Identity comes from the real dispatch. Workflow, DIRECT and nested invocations are representable without fabricated workflow, state or event values. |
| REQ-004 | RC-04 | A | Existing role status values are preserved; a non-success result is contract-valid. |
| REQ-005 | RC-05 | A | Worker production reuses the implementer result shape with `executor_agent: worker`. |
| REQ-006 | RC-06 | A | Schema validity, dispatch/boundary verification and workflow transition are reported separately and never collapsed. |
| REQ-007 | RC-07 | A | Canonical validation runs locally at acceptance for every new-contract result. |
| REQ-008 | RC-08 | A | The check consumes boundary evidence from the boundary owner; it scans nothing and does not treat child claims as evidence. |
| REQ-009 | RC-09 | A | Existing assurance obligations stay in force for assured dispatches. |
| REQ-010 | RC-10 | A | A schema-valid receipt is not proof the gate ran; a correctly model-resolved `authoritative_gate` is not rejected. |
| REQ-011 | RC-11 (revised) | A, B | The orchestrator persists return-only results. No role except `thinker` and `code_reviewer` gains write permission; return-only stays valid for them everywhere. |
| REQ-012 | RC-12 | roadmap | Tester locator-only result; report plus `cycle_token` stays the only delivery condition. |
| REQ-013 | RC-13 | A | `impact_handoff` reaches `build_test_execution_plan.py --impact-handoff` by a deterministic path; `structural_completeness` is never defaulted. |
| REQ-014 | RC-14 | roadmap | Review findings, planner artifact refs, `compile_validation` provenance. |
| REQ-015 | RC-15 | A | Additive rollout; legacy `agent_outputs` stay readable and unmodified; explicit marker; no downgrade of an invalid new-contract payload. |
| REQ-016 | RC-16 | A (constraint), roadmap (optional transport) | `task.structured` stays off globally; per-agent OMP structured transport is optional and later. |
| REQ-017 | RC-17 | B | `thinker` and `code_reviewer` may write a closed, enumerated set of path classes. |
| REQ-018 | RC-18 | B | Never writable by them: code, tests, configuration, runtime-state JSON, tester slots and evidence, assurance bookkeeping, Git state, external systems. |
| REQ-019 | RC-19 | B | Writing is declared per dispatch; `write_intent: none` stays valid and incurs no baseline. |
| REQ-020 | RC-20 | B | Writes to plan/tasks change no scope, acceptance, requirement ID or approved decision, and are attributable to the dispatch. |
| REQ-021 | RC-21 | B | Write is path-scoped by the runtime guard; all surfaces agree; a runtime without path scoping stays return-only; shell unchanged. |
| REQ-022 | RC-22 | B | One canonical report file; the result references it and lists every written path. |
| REQ-023 | NF-01 | A, B | PRE/TESTING dispatch and return cost does not grow without measurement; no savings claim. |
| REQ-024 | NF-02 | A, B | Verification is proportionate. |
| REQ-025 | NF-03 | A | The acceptance check is not a workflow engine. |

Acceptance criteria AC-01 to AC-22 keep their source IDs. The [verification plan](verification-plan.md) maps each in-scope one to a case. AC-11 is verified in Block A only as "no tester surface changed".

## Settled — not re-decided here

From the brief as amended by the delta: Options B and C are rejected. The foundation is acceptance-first and transport-independent. The three decisions stay separate. The validator does not own boundary validation. The tester channel is unchanged and has no twin. Orchestrator persistence is the default and the fallback; `thinker` and `code_reviewer` write within the user-pinned scope and no other role gains write. Code, tests and configuration are excluded by user decision. Rollout is additive and never downgrades. There is no worker-production schema. No cost claim is made without measurement. Hybrid H is confirmed by the user.

## Constraints

- `workflow_definition_version` stays 4 and `runtime_schema_version` stays 1. No file under `.agents/orchestration/wf_*/` changes. No state table, transition, guard or approval rule changes.
- Existing validator-pinned phrases keep their wording (`TWO_PHASE_MARKERS`, the selector validator markers, the reload-rule markers, the audit's hook-export line). New text is added beside them, never inside them.
- Python is standard library only. CI has no install step.
- Block A changes no adapter, guard, hook or tester surface. No dispatch of this workflow changes `.omp/config.yml`; changes made to it by the user or the runtime outside a dispatch are not a violation.
- This running instance keeps legacy results and return-only `thinker`/`code_reviewer` dispatches for its own remaining states (DEC-008).

## Settled decisions

Rationale and rejected alternatives are in the implementation plan.

| ID | Block | Decision |
|---|---|---|
| DEC-001 | A | The contract is `result-contract/v1`. Its envelope is a flat superset of today's `handoff.json` shape, so one payload serves both the new check and the unchanged `dispatch_assurance.py accept`. |
| DEC-002 | A | A data registry selects the variant from the dispatch. Schemas use only the keyword subset the repository validator supports. No `oneOf`, no third-party library. |
| DEC-003 | A | The check prints three outcomes and no aggregate flag. Exit codes: 0, 1, 2, 3 as frozen below. |
| DEC-004 | A | The orchestrator writes a boundary-evidence file. The check reads it and runs no Git command and no workspace scan. |
| DEC-005 | A | The receipt is checked for shape and for agreement with the dispatch. `gate_performed` is `not_verified` unless read evidence is supplied. No runtime-to-gate map. The hard-coded map in `handoff_ok` is not touched; it is recorded as a separate defect. |
| DEC-006 | A | Results persist under `<workflow_id>-evidence/results/`. The orchestrator writes `handoff.json` for an assured dispatch. |
| DEC-007 | A | `agent_outputs` items are typed `string` or `object`. An object entry is a new-contract entry only when it carries the `result_contract` marker. No version bump. |
| DEC-008 | A | Each dispatch declares `result_contract`. Absent means legacy. A declared v1 dispatch never falls back. This instance stays legacy. |
| DEC-009 | A | The check emits `result.impact_handoff` unchanged as the builder input. The orchestrator may lower `structural_completeness`, never raise it. |
| DEC-010 | A | `status` and `proposed_event` are present or forbidden per registry row. No new status vocabulary is invented. |
| DEC-011 | B | Path classes live in one data file read by both guards and the boundary script. Guards scope by class; the per-dispatch exact path list is validated after the run. |
| DEC-012 | B | OMP enables `write` only; Claude enables `Edit` and `Write`; Codex stays return-only; DIRECT runs stay return-only. |
| DEC-013 | B | `thinker` maps to a new `advisory_docs` ownership. `code_reviewer` keeps `review_reports`, widened to the same advisory classes. `planning_docs` is not reused. |
| DEC-014 | B | "Non-normative" is mechanized: plan and tasks edits are append-only inside one advisory section, carry an attribution line, and introduce no planning ID. The spec and verification plan are not writable. |
| DEC-015 | B | A boundary script captures and compares explicit content hashes, so writes in the git-ignored evidence directory are visible. A no-write dispatch captures nothing. |
| DEC-016 | B | A locator-only variant `advisory.locator` carries the report reference and written paths for a writing dispatch. |
| DEC-017 | B | "Configuration" means every path outside the three writable classes, and explicitly `.omp/`, `.claude/`, `.codex/`, `.github/`, and `.agents/` contracts, role instructions, schemas, data files and scripts. |
| DEC-018 | A, B | `preparation_targets` is nonempty: one new script surface per block, each a declared no-scaffold gap. |

## Frozen literals

Tester and implementer both depend on these. They appear exactly as written.

**Contract and files (Block A)**

| Label | Literal |
|---|---|
| contract id / marker value | `result-contract/v1` under the key `result_contract` |
| variant | `implementer.change` |
| text-transport markers | `RESULT_CONTRACT_BEGIN` and `RESULT_CONTRACT_END`, each alone on a line |
| check script | `.agents/scripts/check_result_contract.py` |
| data directory | `.agents/orchestration/result-contract/` holding `registry.json`, `envelope.schema.json`, `implementer-change.schema.json` |
| contract document | `.agents/orchestration/contracts/RESULT_CONTRACT.md` |
| persistence | `<workflow_id>-evidence/results/<dispatch_id>.dispatch.json`, `.result.json` (or `.result.txt`), `.boundary.json`, `.acceptance.json` |
| `dispatch_id` pattern | `^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$` |

**Check arguments:** `--root`, `--dispatch`, `--result`, `--boundary-evidence`, `--output`, `--emit-impact-handoff`, and the standalone mode `--validate-registry`.

**Check exit codes**

| Code | Meaning |
|---|---|
| 0 | `schema.outcome: valid` and `dispatch_boundary.outcome: verified`. Never a transition permission. |
| 1 | `schema.outcome: invalid`; or `--validate-registry` found an inconsistency. |
| 3 | `schema.outcome: valid` and `dispatch_boundary.outcome` is `not_verified` or `violated`. |
| 2 | Refusal: unreadable or unsafe input path, malformed dispatch record, unregistered dispatch combination, unusable registry. Output is `{"refused": true, "errors": [...]}`. Nothing is written. |

**Check output keys** (exit 0, 1, 3): `result_contract`, `dispatch_id`, `variant`, `schema {outcome, errors[] {code, path, message}}`, `dispatch_boundary {outcome, reasons[]}`, `transition {outcome, proposed_event, in_allowed_events}`, `context_preflight {receipt, gate_performed}`, `transition_authorized` (always `false`). The output has no key named `valid` or `accepted`. `transition.outcome` is always `not_evaluated`.

**Schema error codes:** `payload_not_found`, `payload_ambiguous`, `payload_not_object`, `contract_marker_missing`, `contract_version_mismatch`, `variant_mismatch`, `schema_violation`, `identity_field_missing`, `identity_field_forbidden`, `status_not_allowed`, `proposed_event_missing`, `proposed_event_forbidden`, `executor_agent_mismatch`, `impact_changed_files_mismatch`, `report_ref_not_written` (Block B).

**Boundary reason codes:** `schema_invalid`, `identity_mismatch`, `receipt_incomplete`, `receipt_mismatch`, `gate_path_unresolvable`, `boundary_evidence_missing`, `boundary_evidence_dispatch_mismatch`, `boundary_evidence_method_mismatch`, `mutation_conflicts_with_write_intent_none`, `isolation_evidence_missing`, `changed_paths_mismatch`, `out_of_scope_paths`.

**Refusal codes:** `input_unreadable`, `dispatch_record_invalid`, `variant_not_registered`, `registry_invalid`.

**Advisory write (Block B)**

| Label | Literal |
|---|---|
| class data file | `.agents/orchestration/advisory-write-classes.json` |
| boundary script | `.agents/scripts/advisory_write_boundary.py`, subcommands `capture` and `compare` |
| ownership / write intent | `advisory_docs` |
| variant | `advisory.locator`, schema `advisory-locator.schema.json` |
| advisory section heading | `## Advisory notes (non-normative)` |
| attribution line | `### <role> · <dispatch_id>` |
| notes directory | `<workflow_id>-evidence/advisory/` |
| reviewer report files | `<workflow_id>-evidence/review-report.md`, `<workflow_id>-evidence/re-review-report.md` |
| compare violation codes | `path_not_allowed`, `append_only_violated`, `attribution_missing`, `new_planning_id` |
| boundary script exit codes | 0 no violation; 3 violation; 2 refusal (including `write_intent: none`, a path outside the role's classes, or Git unavailable); 1 unreadable or malformed data |

## Decisions for user confirmation

None blocks planning. Each rests on a default the user has not stated. Declining one changes only the named entries.

1. **Non-normative edits (REQ-020, DEC-014).** `thinker` and `code_reviewer` may only append attributed notes to the plan and tasks documents. Scope, acceptance and solution changes are returned as findings and go through `planner` and approval. *If declined:* DEC-014 and the append-only checks need a planner revision; existing ownership rules in `PLANNING_CONTRACT.md` would have to change.
2. **Spec and verification plan are not writable (DEC-014).** Only the implementation plan and tasks documents are, as the user named them. *If declined:* one class pattern widens.
3. **Definition of configuration (DEC-017).** Everything outside the three writable classes, including all `.agents/` contracts, instructions, schemas and scripts.
4. **Codex stays return-only (DEC-012).** The repository has no Codex path-scoping mechanism; whether Codex offers one is unverified.
5. **DIRECT runs stay return-only (DEC-012).** A DIRECT `thinker` or reviewer has no workflow documents and no evidence directory.
6. **OMP exposes `write` only, not `edit` (DEC-012).** The guard can read a target path from the OMP `write` call; the OMP `edit` call carries its targets inside a patch body. *If declined:* an exploration of the OMP edit input shape is needed first.
7. **Ownership names (DEC-013).** New `advisory_docs` for `thinker`; widened `review_reports` for `code_reviewer`.
8. **Baseline cost (DEC-015).** Both roles are dispatched no-write unless a write is expected; only a writing dispatch captures a baseline.
9. **Schema typing mid-run (DEC-007).** Adding an item type to `agent_outputs` in the common runtime-state schema, with no version bump, while this instance runs. Every persisted instance stays valid. An earlier package treated the schemas as definition files and avoided them. *If declined:* the schema edit is dropped and typing is enforced by the validator's semantic check alone.
10. **Reviewer report location (DEC-011).** `<workflow_id>-evidence/review-report.md`, following the most recent workflow's practice; no contract names a path today.

## Open questions

`plan_questions`: none blocking. The ten items above are the non-blocking confirmations for `PLAN_REVIEW`.

## Roadmap — not in scope

No change entry, task or approval in this package covers these. Each needs its own plan.

| Item | Requirements | Note |
|---|---|---|
| Tester locator-only result | REQ-012 (RC-12, AC-11) | Touches PRE/TESTING return; needs a before/after measurement first (AC-15). |
| Reviewer findings, planner refs, compile provenance | REQ-014 (RC-14) | The reviewer variant would extend `advisory.locator`. |
| Variants for `req_analyzer`, `explorer`, `thinker` analysis, `uiux_designer`, tester `feasibility`, implementer `PREPARE_CODEBASE` | REQ-002 remainder | Explorer and `REVIEW_INTAKE` outputs have no role-instruction contract yet. |
| Optional per-agent OMP structured transport | REQ-016 optional part | Strict mode, nested spawns and OpenAI-provider children are unverified. |
| Cross-check of state-model "Expected outputs" against variants | — | Excludes `main`-owned states and aliases. |
| Cost measurement | REQ-023 | Schema bytes, reminder turns, return bytes. |
| Hard-coded OMP gate in `dispatch_assurance.py` `handoff_ok` | — | Separate defect: an assured OMP dispatch with an Anthropic-model child is rejected today. |
| OMP `edit` for advisory writes; Codex path scoping | — | Evidence gaps. |
| Worker `sha256sum` guard, CRLF normalization | — | Unrelated side findings. |
