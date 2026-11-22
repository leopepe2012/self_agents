# Design — Project knowledge consolidation guarantee

Status: **draft for user approval; nothing implemented.** Source discussion: review of `Self_Agents_Project_Knowledge_Management_Design_Review_v0.1.md` plus three decision rounds with the user on 2026-11-21. Delivery after approval: `wf_feature_development` of this harness.

## Intent

When this harness is applied to a project, task knowledge piles up in per-task artifacts and nobody folds it into current-state documentation. The harness must **guarantee** that every delivery workflow makes an explicit documentation decision, so capability docs are maintained as a by-product of delivery instead of by goodwill.

Evidence from the pilot project `F:\CodeSource\vivas\2nd_brand_agent_be` (16 Maven modules, about 10,200 Java files):

| Location | Content | Activity |
|---|---|---|
| `docs/features/` | 383 Markdown files, almost all per-task spec/plan/tasks/report | 642 file changes in 6 months |
| `docs/domain/` | 6 current-state documents | no commit in 6 months |

Evidence from this harness: nothing enforces a documentation decision today.

- `implementer-change.schema.json` requires `documentation_updates` but types it as a bare array; an empty array passes.
- `validate_planning_artifacts.py` checks IDs only and states it is not a readiness gate.
- `preparation_targets` is the only comparable plan declaration. It is enforced by the guard predicates `preparation_targets_declared` / `no_preparation_targets_declared` on the `PLAN_REVIEW` → `approved` transitions of all three state models; `validate_workflow_contracts.py:74-75,572-579` requires those predicates to be present. No script parses the declaration's content.
- The guards into `COMPLETED` are named predicates, not machine checks, and differ per workflow: feature `no_blocking_findings_and_completion_artifacts_present`, bug `expected_behavior_restored_and_no_blocking_findings`, quick update `approved_expected_behavior_verified_and_no_blocking_findings`. `knowledge_targets_reconciled` is added to each and replaces nothing.
- `code_reviewer.md:39,54`, `DISPATCH_CONTRACT.md:150` and `wf_code_review/WORKFLOW.md:24` class context documents as secondary review material.

## Goals

1. In an opted-in project, a workflow cannot reach `COMPLETED` without a recorded documentation decision: named capability docs to create or update, or an explicit "none" with a coded reason.
2. Declared docs are changed in the same reviewed diff as the code.
3. Changes made outside workflows are detectable.
4. A project that has not opted in sees no change in knowledge-feature behavior. The definition-version migration applies to every project (U20).

## Non-goals

- Proving doc content is correct by machine. Content is checked by `code_reviewer` and the user.
- Measuring whether the knowledge base improves agent performance.
- Bulk-generating docs from historical task artifacts.
- A new agent role, a new workflow state, a search index, or a multi-repository catalog.

## Anti-goals

- A no-op task pays a noticeable cost. The "none" path must be one declaration and one script call per checkpoint.
- A new contract file that every dispatch must load.
- A second metadata store that must be kept in sync by hand.
- Docs written after review, outside the reviewed diff.

## Decisions made by the user

| # | Decision |
|---|---|
| U1 | Readers: agents first, humans second. |
| U2 | Docs live in the project's own tree at `docs/domain/<domain>/<capability>.md`. Per-task artifacts stay where they are as history. |
| U3 | Content: only what cannot be read from code (business rules, invariants, reasons, known pitfalls) plus a short entry-point map. About 150 lines or fewer. |
| U4 | Code is the truth. Task artifacts supply reasons and business rules and must be checked against code. |
| U5 | Strength: blocking on the *decision*. A missing decision stops the workflow. A stale-source condition does not block. |
| U6 | Three checkpoints: planning, implementer result, before `COMPLETED`. No new state. |
| U7 | Applies to `wf_feature_development`, `wf_bug_resolving`, `wf_quick_update` (compact form). Not `wf_code_review`. |
| U8 | Docs affected are identified at `PLANNING` and approved with the plan. |
| U9 | Changes outside workflows (`DIRECT`, manual edits): an independent staleness report, non-blocking. |
| U10 | Capability without a doc: create the doc on first touch, limited to what the task touched, with the unsurveyed remainder stated. |
| U11 | Capability lookup: `docs/domain/index.md` maps each capability to its code paths. |
| U12 | Opt-in per project by the presence of `docs/domain/index.md`. |
| U13 | The plan declaration mirrors `preparation_targets`: `knowledge_targets`, or an empty list with `no_knowledge_rationale`. |
| U14 | "None" uses a code from a closed list plus one sentence. |
| U15 | Implementer deviation: an undeclared doc in an already-declared capability may be edited and reported; a different capability stops and returns to the orchestrator for approval. |
| U16 | Doc-only fixes follow existing testing rules (`micro` tier, evidence reuse). No exemption. |
| U17 | Rules go into existing files. Writing guidance goes into a skill loaded on demand. |
| U18 | When a doc is created or updated, add a link to the task's artifacts under a change-history section. No content is copied. |
| U19 | One-time authorization to modify the running workflow's own definition in this delivery: add the two guards, bump `workflow_definition_version` 4 → 5, and have the orchestrator migrate this workflow's record in the same cycle. This waives `RUNTIME_CONTRACT.md` "Loading a Workflow" item 10 for this delivery only. |
| U20 | "No behavior change without opt-in" means the knowledge feature only. The version migration of in-flight workflows is an accepted cost. |
| U21 | `runtime/advisory-write-20261115.json` is not touched. The final report states that it cannot resume until its owner migrates it. |

## Mechanism

### Opt-in and the index

The mechanism is active when `docs/domain/index.md` exists at the project root. Otherwise every check reports "not enabled" and exits 0.

`index.md` is the single authority for capability metadata. Each row gives a capability ID, its doc path, and the source path globs that belong to it. Docs carry no duplicate metadata.

### Plan declaration

The implementation plan carries one of:

```yaml
knowledge_targets:
  - doc: docs/domain/dayup/coupon.md
    capability: dayup.coupon
    operation: update        # create | update
    tasks: [TASK-003]
```

```yaml
knowledge_targets: []
no_knowledge_rationale:
  - capability: dayup.coupon   # an index capability ID, or `unmapped` for paths matching no row
    code: no_behavior_change   # no_behavior_change | no_capability | docs_still_accurate
    note: Renames a private helper; no rule or contract changes.
```

Both keys may be nonempty together: a plan that touches two capabilities may target one doc and give a rationale for the other. Every capability the plan touches must appear in exactly one of the two.

The planner finds candidates by matching the files it plans to change against the index globs. A matched capability whose doc does not exist yields `operation: create` and, in the same plan, a new or completed index row. Changed files matching no row require either a new capability (row plus doc) or an `unmapped` entry with `no_capability`.

Allowed combinations: `no_capability` only with `unmapped`; `no_behavior_change` and `docs_still_accurate` only with an index capability ID. Null, non-list, duplicate, incomplete, or conflicting declarations (a capability in both keys) are malformed, as for `preparation_targets`.

### Checkpoints

Enforcement has two layers, following the `preparation_targets` precedent.

**Guard predicates in the state models.** In the feature, bug and quick-update state models, add `knowledge_declaration_valid` to both `PLAN_REVIEW` → `approved` transitions and `knowledge_targets_reconciled` to every transition into `COMPLETED`. `validate_workflow_contracts.py` requires both predicates, so a state model cannot drop them. Both predicates are true when the project has not opted in.

**A script that evaluates them.** One new read-only standard-library script, `.agents/scripts/check_knowledge_targets.py`, with four modes. The contracts name its exit code as the evidence for each predicate: a nonzero exit means the guard is false and the transition is not taken.

| Mode | When the orchestrator runs it | Fails when |
|---|---|---|
| `plan` | Before presenting `PLAN_REVIEW` | Declaration missing or malformed; a target path is outside `docs/domain/`; a planned changed path matches an index capability that is neither targeted nor covered by a rationale; `update` on a missing doc or `create` on an existing one |
| `result` | On accepting each `implementer.change` result | A boundary-verified changed path under `docs/domain/` belongs to a capability that is not declared; a boundary-verified changed source path maps through the index to a capability that is in neither `knowledge_targets` nor `no_knowledge_rationale` |
| `complete` | Before entering `COMPLETED` | A declared doc is absent from the workflow's aggregate changed paths, missing, or empty; a created capability has no index row; the change-history reference is missing; the aggregate changed source paths map to a capability that is in neither key |
| `stale` | On demand, and by the planner for capabilities it touches | Never fails. Lists docs whose source globs have a commit newer than the doc's last commit |

`documentation_updates` keeps its current meaning and shape: the implementer's general documentation report under `CONCISE_DOCUMENTATION.md` (API guides, README, configuration, migration and operational notes). The mechanism does not read it. The script derives capability-doc changes from the boundary-verified changed paths under `docs/domain/`, mapped to capabilities through the index, and prints any U15 deviation (an undeclared doc in a declared capability) for the orchestrator to record in the final report.

`result` does not require every declared doc in every result, because work may be split across dispatches and remediation cycles. `complete` checks the aggregate.

**Coverage rule.** The decision must cover what was actually changed, not what was planned. `result` and `complete` map real changed paths through the index. An uncovered capability is a scope change: the orchestrator returns to the existing plan-revision and approval path to add a target or a rationale. The implementer does not add a rationale on its own. `complete` repeats the check on the aggregate so that remediation cycles and delegated worker deltas are covered.

### Review

Docs under `docs/domain/` that appear in the diff are primary review targets. The reviewer checks their claims against the changed code and checks that a `no_knowledge_rationale` is true. The three files that class context documents as secondary each get this one exception.

### Doc shape

Sections: purpose; business rules and invariants; reasons and decisions; known pitfalls; entry points; not yet surveyed; change history. Template and writing guidance live in a new skill, `.agents/skills/self/project-knowledge/`.

### Files expected to change

| File | Change |
|---|---|
| `.agents/scripts/check_knowledge_targets.py` (new) and its tests | The four modes |
| `.agents/skills/self/project-knowledge/SKILL.md` (new) | Doc template, index format, writing guidance |
| `.agents/agent_instructions/policies/CONCISE_DOCUMENTATION.md` | Capability docs and the single-authority rule |
| `.agents/orchestration/contracts/PLANNING_CONTRACT.md`, `planner.md` | Declaration, index lookup, `plan` check |
| `.agents/orchestration/contracts/RESULT_CONTRACT.md`, `implementer.md` | Deviation rule, `result` check. `implementer-change.schema.json` is not changed |
| `.agents/orchestration/contracts/RUNTIME_CONTRACT.md`, `ORCHESTRATOR.md` | `complete` check before `COMPLETED`; final report states the knowledge outcome |
| Three `state-model.md` files, `validate_workflow_contracts.py` and its tests | The two guard predicates |
| All four `state-model.md` files, `validate_runtime_state.py`, `TESTING_CONTRACT.md` | `workflow_definition_version` 4 → 5. The version is one shared constant, so `wf_code_review` is bumped too although it gets no guard |
| `code_reviewer.md`, `DISPATCH_CONTRACT.md`, `wf_code_review/WORKFLOW.md` | Primary-scope exception |
| `.github/workflows/agent-contracts.yml` | Enroll the new tests |

## Calls made by the author, not by the user

| # | Call | Reason |
|---|---|---|
| A1 | One new script instead of extending `validate_planning_artifacts.py`, `check_result_contract.py` and `validate_runtime_state.py`. This differs from what the user was shown in the decision rounds. | The planning validator is documented as a non-gate and no script parses plan declarations today. One script keeps the mechanism in one place and leaves existing gates untouched. |
| A2 | Guard predicates in the three state models plus the script as their evidence. `workflow_definition_version` goes from 4 to 5. No runtime-state schema change, no extension hook. | Same enforcement as `preparation_targets`. The version bump means nonterminal version-4 workflows need explicit migration before resume (`RUNTIME_CONTRACT.md:46`), as happened with `PREPARE_CODEBASE`. |
| A11 | The delivering workflow's own runtime record is migrated to version 5 by the orchestrator in the same cycle as the bump: one `definition_migrated` history entry, then `validate_runtime_state.py --state`. Other nonterminal version-4 records are not touched. | After the bump the validator rejects this workflow's own record, which would stall its testing, review and completion. Precedent: `runtime/2026-10-25-prepare-codebase.json`. In this repository `advisory-write-20261115` (at `PLAN_REVIEW`) is the other affected record and stays blocked from resume until its owner migrates it. |
| A3 | The opt-in path is fixed at `docs/domain/index.md` in the first version; no configuration key. | One convention; the pilot project already has `docs/domain/`. |
| A4 | `index.md` holds all capability metadata; docs have no frontmatter. | U11 puts the map in the index; a second copy in frontmatter would drift. |
| A5 | The change-history entry links the task's planning folder when that folder is tracked by Git, otherwise it records the workflow ID only. | In the pilot project `.agents/plans` is git-ignored while `docs/features` is tracked. |
| A6 | Docs are written in the language the project's existing docs use. | The pilot project's docs are Vietnamese with English identifiers. |
| A7 | `stale` compares Git commit order of the doc against its source globs; no stored revision field. | No metadata to maintain; also covers U9. |
| A8 | `no_knowledge_rationale` is a per-capability list and may coexist with nonempty `knowledge_targets`. This extends U13, which described it only alongside an empty list. | A task touching two capabilities, where only one needs a doc change, otherwise has no valid declaration. |
| A9 | Code that drifts into an undeclared capability fails `result` and goes back through plan revision and user approval. | Extends U15 from docs to code: the documentation decision for a newly touched capability is a scope decision the user approves. |
| A10 | Capability-doc changes are derived from verified changed paths, not from a typed `documentation_updates`. This reverses the earlier proposal, shown to the user, to type that field. | The field already reports documentation outside capability docs; making it capability-only would reject legitimate README or API-guide entries and change behavior for projects that have not opted in. Verified paths are also stronger evidence than a self-report. |

## Known limits

- The guarantee covers the existence of a decision and a change to the declared doc. A wrong business rule in a doc passes every machine check.
- `no_capability` on a nearly empty index is easy to overuse in the first weeks after opt-in. The only control is the user's plan approval and the reviewer.
- Guards are evaluated by the orchestrator. `validate_workflow_contracts.py` proves the predicates exist in the state models; it does not prove a given workflow run evaluated them. This is the same limit `preparation_targets` has today.

## Deferred

Generated catalog, knowledge-debt records, multi-repository federation, per-assertion IDs, per-doc provenance blocks, semantic impact classification, effectiveness measurement.

## Left to the builder

- Exact Markdown shape of `index.md` rows and how the script parses them.
- How `plan` mode obtains the planned changed paths from the planning package.
- How `complete` mode obtains the aggregate changed paths (existing baseline and boundary evidence are available).
- The migration procedure text for nonterminal version-4 records (`TESTING_CONTRACT.md` "Definition-version resume and migration"), and the rule for a project that opts in while a workflow is in flight.
- Compact form of the declaration for `wf_quick_update`.

## Acceptance scenarios

1. Project without `docs/domain/index.md`: all modes exit 0 and no workflow step changes.
2. Plan without a declaration in an opted-in project: `plan` fails.
3. Plan changes files under an indexed capability and lists only an `unmapped` / `no_capability` rationale: `plan` fails.
4. Mechanical change with a `no_behavior_change` rationale naming the capability: all checkpoints pass with no doc written.
5. First touch of an unindexed capability: plan declares `create` plus an index row; `complete` passes only when both exist in the diff.
6. Implementer edits an undeclared doc in a declared capability: `result` passes and prints the deviation.
7. Implementer edits a doc in an undeclared capability: `result` fails.
8. Declared doc never changed by the end of the workflow: `complete` fails.
9. A source file changes through a manual commit: `stale` lists the capability doc and exits 0.
10. Plan declares capability A only; the implementer's verified diff also changes a source file mapped to capability B and no doc: `result` fails.
11. The same drift arrives in a remediation cycle after `result` passed earlier: `complete` fails.
12. Plan touches capabilities A and B, targets A's doc and gives `docs_still_accurate` for B: all checkpoints pass when A's doc is in the diff.
