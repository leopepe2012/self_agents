# Spec — Project knowledge consolidation guarantee

Workflow `project-knowledge-20261121` (`wf_feature_development`). Source artifact: [design.md](design.md), which stays authoritative for intent, mechanism, U1-U21, A1-A11, known limits and scenarios 1-12. This spec gives the requirements stable IDs and does not restate rationale. Related: [implementation plan](implementation-plan.md), [tasks](tasks.md), [verification plan](verification-plan.md).

## Scope

In scope: opt-in and index lookup; plan declaration; `plan`, `result`, `complete` and `stale` checks in one script; two guard predicates in the three delivery state models and the validator rule that requires them; review-scope exception; doc-shape skill; definition version 4 → 5 with migration of this workflow's own record.

Out of scope (design non-goals, anti-goals, deferred): knowledge checkpoints in `wf_code_review`; gating `DIRECT` or manual edits; machine validation of doc content; backfill, catalog, federation, effectiveness measurement.

## Requirements

Each requirement keeps its brief ID. "Enabled" means `docs/domain/index.md` exists at the project root.

| ID | Brief | Requirement | Design source |
|---|---|---|---|
| REQ-001 | PK-01 | Not enabled: every mode of the checker reports not enabled and exits 0; no knowledge checkpoint changes routing. | U7, U12, A3; scenario 1 |
| REQ-002 | PK-02 | Enabled: capability ID, doc path and source globs resolve from `docs/domain/index.md` only; docs carry no metadata. | U2, U11, A4 |
| REQ-003 | PK-03 | `plan` rejects a missing, malformed or incomplete declaration; a target outside `docs/domain/`; `update` on a missing doc; `create` on an existing doc; an indexed capability touched by a planned path and covered by neither key, including coverage by `unmapped` only. Each touched capability has exactly one decision. | U5-U8, U13, U14, A8; scenarios 2-4, 12 |
| REQ-004 | PK-04 | A capability touched for the first time without a doc is declared `create`; when its index row is absent or incomplete, the row is added or completed in the same approved diff. A planned path matching no row needs a new capability or an `unmapped` / `no_capability` entry. | U10-U14; scenario 5 |
| REQ-005 | PK-05 | `result`, run on each accepted `implementer.change` result, rejects a verified changed doc or indexed source path whose capability is not declared. Continuing needs plan revision and user approval; the implementer adds no rationale. | U15, A9, A10; scenarios 7, 10 |
| REQ-006 | PK-06 | An undeclared doc edit in a declared capability passes `result` and is printed as a deviation. | U15; scenario 6 |
| REQ-007 | PK-07 | `complete` rejects the aggregate workflow delta when a declared doc is unchanged, missing, empty or lacks the change-history reference, or when a created capability has no index row. | U5, U6, U10, U18, A5; scenarios 5, 8 |
| REQ-008 | PK-08 | `complete` rejects an indexed capability that appears anywhere in the aggregate changed paths and has no decision, including remediation and delegated-worker changes. | A9, A10; scenario 11 |
| REQ-009 | PK-09 | `knowledge_declaration_valid` is on both `PLAN_REVIEW` → `approved` rows and `knowledge_targets_reconciled` is on every row into `COMPLETED` in the feature, bug and quick-update models; `validate_workflow_contracts.py` requires both. The orchestrator evaluates them from the checker's exit code and records the knowledge outcome, with deviations, in the final report. | U5-U7, A1, A2 |
| REQ-010 | PK-10 | Enabled: changed files under `docs/domain/` are primary review material; the reviewer checks their claims against code and checks that each no-doc rationale is true. Doc-only fixes keep the existing testing and evidence-reuse rules. | U4, U16 |
| REQ-011 | PK-11 | A created or updated capability doc follows the agent-first, code-grounded shape, states what was not surveyed, and has a change-history entry: a link to the task's planning folder when Git tracks it, otherwise the workflow ID. No artifact content is copied. | U1-U4, U10, U17, U18, A5, A6 |
| REQ-012 | PK-12 | `stale` lists capability docs whose source globs have a commit newer than the doc's last commit, exits 0 and gates nothing. The planner runs it for the capabilities it touches. | U5, U9, A7; scenario 9 |
| REQ-013 | PK-13 | `workflow_definition_version` is 5 in the validator constant and in the header and template of all four state models; the migration guidance says 5. `wf_code_review` gets the version only. Terminal records stay readable. | A2, U20 |
| REQ-014 | PK-14 | In the cutover cycle the orchestrator migrates `runtime/project-knowledge-20261121.json` to version 5: state and evidence preserved, exactly one `definition_migrated` history entry, then `validate_runtime_state.py --state` passes. | A11, U19 |
| REQ-015 | PK-15 | `runtime/advisory-write-20261115.json` is byte-identical after delivery; the final report states it cannot resume until its owner migrates it. | U21 |

## Acceptance scenarios

Scenarios 1-12 are those of design.md "Acceptance scenarios", unchanged. They are referenced as SC-1 … SC-12 and mapped to cases in the verification plan.

| Scenario | Requirements | Scenario | Requirements |
|---|---|---|---|
| SC-1 | REQ-001 | SC-7 | REQ-005 |
| SC-2 | REQ-003 | SC-8 | REQ-007 |
| SC-3 | REQ-003 | SC-9 | REQ-012 |
| SC-4 | REQ-003, REQ-005, REQ-007 | SC-10 | REQ-005 |
| SC-5 | REQ-004, REQ-007 | SC-11 | REQ-008 |
| SC-6 | REQ-006 | SC-12 | REQ-003, REQ-005, REQ-007 |

## Settled decisions

U1-U21 and A1-A11 are settled and are not reopened here. The implementation plan holds the eight builder decisions as DEC-001 … DEC-008, the cutover order as DEC-009 and the checker interface as DEC-010.

Correction carried from exploration: the `COMPLETED` entry guards differ per workflow, so `knowledge_targets_reconciled` is added to each existing guard and replaces nothing. The exact guard strings are in the implementation plan.

## Constraints

- No new role, workflow state, contract file loaded by every dispatch, second metadata store, runtime-state schema change or extension hook. `implementer-change.schema.json` is unchanged and the checker does not read `documentation_updates`.
- The checker is read-only and standard-library only.
- A project that is not enabled sees no change in knowledge behavior. The version migration applies to every project (U20).
- A checker that cannot obtain its evidence exits nonzero. Missing evidence is never a pass.
- This repository has no `docs/domain/index.md`, so it is not enabled and this package carries no knowledge declaration.
- Preserve the user's `.omp/config.yml` change and `.omp/extensions/jev/yarn.lock`. Keep each edited file's existing line endings.

## Known limits

Those of design.md "Known limits", plus:

- A changed path that matches no index row does not fail `result` or `complete`; only `plan` requires the `unmapped` decision (design checkpoint table).
- `complete` attributes every change since the workflow baseline to the workflow, except pre-existing dirty files whose bytes are unchanged. A foreign edit made during the workflow counts.
- The checker verifies that the history reference exists in the doc, not that it sits under the change-history heading. Placement is a review matter (DEC-007).

## Plan questions

None. The cutover is authorized by U19-U21, and a valid work order exists (DEC-009).
