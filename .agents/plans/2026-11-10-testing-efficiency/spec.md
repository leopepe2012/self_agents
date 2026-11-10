# Spec — testing-phase efficiency (`2026-11-10-testing-efficiency`)

Workflow `wf_feature_development`, state `PLANNING`. Sources: [requirement brief](../../orchestration/runtime/2026-11-10-testing-efficiency-evidence/requirement-brief.md), [exploration report](../../orchestration/runtime/2026-11-10-testing-efficiency-evidence/exploration-report.md), runtime decisions Q1–Q8. Companion artifacts: [implementation plan](implementation-plan.md), [tasks](tasks.md), [verification plan](verification-plan.md).

Baseline: Git `118a496b`; the only pre-existing change is the user's ` M .omp/config.yml`, which no task may touch.

## Goal

Reduce wall time and token cost of `PRE_IMPLEMENT_TESTING` and `TESTING` without weakening any gate. Eight items ship now. Two gate-changing items are specified only and stop at a user checkpoint that needs telemetry.

## Requirement IDs

This package uses canonical IDs. Each maps one-to-one to the brief's in-flight ID, which stays valid for traceability.

| ID | Brief ID | Group | Requirement |
|---|---|---|---|
| REQ-001 | REQ-TE-001 | execute now | One measurement record per tester dispatch attempt: time, token usage, interruptions. Measurement only, never a gate. |
| REQ-002 | REQ-TE-002 | execute now | `TESTING_CONTRACT.md` becomes a mandatory core plus conditional appendices, each with one explicit loading condition. |
| REQ-003 | REQ-TE-003 | execute now | A contract read in full in the current orchestrator session and unchanged since does not need re-reading. |
| REQ-004 | REQ-TE-004 | execute now | Open and close commands replace the manual per-dispatch bookkeeping for tester stages. |
| REQ-005 | REQ-TE-005 | execute now | A stack-agnostic builder produces a `test_execution_plan` draft from declared runner-profile data. |
| REQ-006 | REQ-TE-006 | execute now | A PRE micro tier shortens plan and report form only. |
| REQ-007 | REQ-TE-007 | execute now | Guidance tells the implementer to run only the relevant manifest commands. |
| REQ-008 | REQ-TE-008 | plan only | Script-generated zero-obligation PRE without a tester dispatch. |
| REQ-009 | REQ-TE-009 | plan only | Reduced tester intake on retest cycles. |
| REQ-010 | REQ-TE-010 | execute now | Three deferred items recorded as backlog entries. |

## Constraints

C-1 to C-8 from the brief apply unchanged. In this package they mean:

- No file under `.agents/orchestration/wf_*/` changes. No runtime-state schema changes. `runtime_schema_version` stays 1 and `workflow_definition_version` stays 4.
- No transition, guard, approval rule, obligation, `tests_passed` evidence rule, or tester fresh final run changes.
- No existing validator-pinned marker moves or changes. New markers and their pins land in the same task (TASK-005).
- The four-file tester intake, the zero-obligation rule (`TESTING_CONTRACT.md` line 182), `validate_subagent_dispatch.py`, and `validate_pre_verification_plan.py` stay byte-identical.
- The tester liveness sidecar and its five-minute refresh rule are unchanged.
- No runner, language, or build tool is named in builder code; Python `unittest` appears only as declared profile data for this repository.

## Settled decisions

Full records with rationale and rejected alternatives are in the implementation plan.

| ID | Decision |
|---|---|
| DEC-001 | Telemetry is an append-only `<workflow_id>-evidence/dispatch-metrics.jsonl`, written by the stage script on every runtime. Token usage is recorded only when the orchestrator passes it; otherwise every usage field is `null`. |
| DEC-002 | The core keeps every pinned marker and every inbound anchor. Two feature- or phase-conditional appendices and one sample model take the unpinned blocks. |
| DEC-003 | The stage script writes runtime state itself, limited to `execution.stage_clock`, `execution.dispatch_return`, and `metadata.updated_at`. The read-only checkers stay read-only. |
| DEC-004 | Runner profiles are declared in `.agents/runner-profiles.json`. A missing or unbound profile is an explicit gap. |
| DEC-005 | PRE micro eligibility: no preparation, approved production scope of 1–2 exact files, 1–4 core obligations, no `create` action, no risk tag. |
| DEC-006 | A session is one uninterrupted orchestrator context. Unchanged means the file's sha256 equals the value recorded at the in-session full read. |
| DEC-007 | Validator batching is not included. |
| DEC-008 | The builder resolves only what is decidable from declared data; everything else is listed in `unresolved_cases`. |
| DEC-009 | This running instance keeps manual stage bookkeeping for its own PRE and first `TESTING`. |
| DEC-010 | `preparation_targets` is nonempty: three new script surfaces, each a declared no-scaffold gap. |

## Frozen literals

Tester and implementer both depend on these strings. They must appear exactly as written.

| Label | File | Literal |
|---|---|---|
| MRK-01 | `ORCHESTRATOR.md` | `A contract already read in full in the current orchestrator session and byte-identical since that read satisfies "read before action"` |
| MRK-02 | `ORCHESTRATOR.md` | `A new session, a resumed workflow, context compaction or truncation, or any doubt that the full text is still loaded requires a full read` |
| MRK-03 | `TESTING_CONTRACT.md` | `PRE tier eligibility uses only the approved scope and the approved PRE obligations, never an implementation delta` |
| MRK-04 | `TESTING_CONTRACT.md` | `Feedback is selective: run only the manifest commands relevant to the current change, not the whole manifest by default` |
| MRK-05 | `implementer.md` | `Selective feedback: run only the approved manifest commands that cover the behavior you are currently changing` |
| MRK-06 | each `TESTING_APPENDIX_*.md` | exactly one line starting with `**Loading condition:**` |
| MRK-07 | `RUNTIME_CONTRACT.md` | `` `tester_stage.py` writes only `execution.stage_clock`, `execution.dispatch_return`, and `metadata.updated_at` `` |
| MRK-08 | `RUNTIME_CONTRACT.md` | `` a value the runtime cannot supply is recorded as `null`, never `0` `` |
| MRK-09 | `TESTING_CONTRACT.md` | `` A plan carrying `draft: true` or a nonempty `unresolved_cases` list is never dispatchable `` |

Validator error fragments for the new structural checks: `appendix missing single loading condition`, `appendix must be linked exactly once in the loading table`, `core contract missing appendix link`, `appendix duplicates core contract text`, `missing contract reload rule`.

## Acceptance conditions

### REQ-001 — telemetry

1. After a tester dispatch returns and the stage is closed, exactly one record exists for that attempt, keyed by `workflow_id`, `phase`, `cycle`, `attempt`, and `cycle_token`.
2. The record holds `dispatched_at`, `returned_at`, `elapsed_minutes`, a `usage` object, and an `interruptions` object.
3. A value the runtime cannot supply is `null`. No usage or interruption field is ever written as `0` to mean unknown.
4. A redispatch adds a record; earlier lines stay byte-identical. An attempt superseded without a close gets one record with `outcome: superseded_unclosed`.
5. A telemetry write failure never changes an exit code, a verdict, or runtime state.
6. The six validation commands pass.

### REQ-002 — core and appendices

1. Every existing pinned marker is still in `TESTING_CONTRACT.md`.
2. The core is at most 270 lines and 38,500 bytes (before: 330 lines, 43,962 bytes). Before and after counts are reported from `contract_fingerprints.py`.
3. Each appendix has exactly one loading condition and is linked exactly once in the `ORCHESTRATOR.md` loading table.
4. No appendix line of 80 characters or more appears verbatim in the core.
5. Every baseline line of 40 characters or more appears verbatim exactly once in the core, an appendix, or the micro sample model, except baseline line 268.
6. The six validation commands pass.

### REQ-003 — no reload of unchanged contracts

1. `ORCHESTRATOR.md` contains MRK-01 and MRK-02 and defines session, loaded, and unchanged as in DEC-006.
2. The rule covers the orchestrator only and states that child preflight is unaffected.
3. `contract_fingerprints.py` prints path, sha256, line count, and byte count deterministically.
4. The six validation commands pass.

### REQ-004 — stage open and close

1. Open on a valid state records a fresh `cycle_token`, the stage clock, the stage-return block, and a preflight result, and persists the dispatch envelope.
2. Open exits nonzero and leaves the runtime state byte-identical when preflight fails. Its output always carries `dispatch_authorized: false`.
3. Close with a mismatched or superseded token records no delivery and exits 3.
4. For the same files and the same `--now`, close reports the same stage-return verdict and stage-clock status as `check_dispatch_return.py` and `check_stage_clock.py`.
5. Close never asserts a test pass or report acceptance.
6. Unit tests cover these cases and the six validation commands pass.

### REQ-005 — draft builder

1. Identical inputs produce a byte-identical draft.
2. Every verification case appears exactly once: selected, excluded with a concrete reason, or unresolved.
3. A case with unresolved impact is never in `excluded_cases`.
4. Every `always` case is selected.
5. Two different declared profiles are processed with no code change.
6. A missing or unbound profile yields a `runner_profile_gaps` entry and no runner or command value.
7. The draft carries `draft: true`. The open command refuses a `TESTING` plan that is a draft or has unresolved cases.

### REQ-006 — PRE micro tier

1. The eligibility rule is DEC-005 and contains MRK-03.
2. A micro PRE report has one `observations` entry per manifest entry and covers every obligation exactly once. The completeness check is unchanged.
3. Open rejects a PRE plan that claims `tier: micro` but fails the rule.
4. No `state-model.md` changes. The six validation commands pass.

### REQ-007 — selective feedback

1. MRK-04 is in the `TESTING_CONTRACT.md` core and MRK-05 is in `implementer.md`.
2. The three pinned strings in `implementer.md` are byte-identical.
3. No text permits copying `implementation_feedback` into `test_report.case_results`. The first-cycle fresh-run rule is unchanged.

### REQ-010 — backlog

Three entries exist in `.agents/plans/2026-10-24-testing-overhead-backlog.md`: `resumed_turn` for retests, lower Claude tester effort, tester advisor cost measurement. A fourth entry records the gated checkpoint below. No adapter, config, or contract behavior changes for them.

### REQ-008 and REQ-009 — plan only

1. Both are specified in the implementation plan.
2. Nothing that activates either lands in this workflow.
3. The checkpoint presents the measured count and cost from REQ-001 data. This condition cannot be met inside this workflow, so the final report lists both requirements as `open`.

## User-decision checkpoint (proposed criteria)

The user accepts or changes these at `PLAN_REVIEW`. They gate REQ-008 and REQ-009 only.

- **When:** after 3 workflows reach a terminal state with telemetry, or 30 days after REQ-001 lands, whichever comes first.
- **Data quality:** `elapsed_minutes` is non-null for at least 95% of attempts. The share of attempts with `null` usage is reported, not hidden.
- **REQ-008 presentation:** number of zero-obligation PRE attempts, their total and median elapsed minutes, and token totals where known.
- **REQ-008 proposed go rule:** at least 2 such attempts, median elapsed of 3 minutes or more, and every one returned `ready` with an empty manifest. Zero attempts in the sample means the recommendation is not to build it.
- **REQ-009 presentation:** number of retest attempts, their median elapsed minutes, and the share of declared intake bytes taken by the four planning artifacts.
- **REQ-009 proposed go rule:** at least 3 retest attempts, planning artifacts at 20% or more of intake bytes, median elapsed of 5 minutes or more, and no retest that ended in a `verification_plan_gap` or context gap.
- **Outcome:** the decision is recorded in runtime metadata and the backlog. A go decision starts a new workflow with its own plan and approval.

## Open questions

None blocks planning. All are for `PLAN_REVIEW`.

| ID | Question | Default if unanswered |
|---|---|---|
| PQ-1 | Accept the checkpoint criteria above? | As proposed. |
| PQ-2 | Accept the PRE micro bounds in DEC-005? | As proposed. |
| PQ-3 | Token usage visibility to the orchestrator is unverified on all three runtimes. Is an all-`null` usage sample acceptable at the checkpoint, or should an OMP `tool_result` capture hook be added later? | Accept `null`; decide the hook at the checkpoint. |
| PQ-4 | The split keeps all pins in the core, so the core shrinks about 18% in lines. Do you want the deeper split that moves pinned final-only blocks and updates about 12 pins? | No. |
| PQ-5 | DEC-003 amends the stated rule that scripts do not write runtime state. Confirm the narrow writer exception. | Confirmed with approval of this plan. |
