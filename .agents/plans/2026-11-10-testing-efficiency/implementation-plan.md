# Implementation plan — testing-phase efficiency

Scope and acceptance are in the [spec](spec.md). Order and owners are in [tasks](tasks.md). Expected results and checks are in the [verification plan](verification-plan.md) and are not repeated here.

Requirement inventory: REQ-001, REQ-002, REQ-003, REQ-004, REQ-005, REQ-006, REQ-007, REQ-010 are changed by this plan. REQ-008 and REQ-009 are specified in the last section and have no change entry. The brief's IDs REQ-TE-001 to REQ-TE-010 map one-to-one.

## Revision 1 (2026-11-10, after PRE `spec_or_scope_change_required`)

PRE reported five `verification_plan_gap` blockers: interface facts were missing, so tests could not be written without guessing. This revision adds those facts. No decision, change entry, file list, task, or preparation target changed.

| Gap | Closed in |
|---|---|
| `open --report` role, requiredness, path rule; envelope shape | "Interfaces" → "Common rules" and "`tester_stage.py open`" |
| `summary` keys and nesting | "Interfaces" → "`tester_stage.py summary`" |
| Projection hash field, container, schema | "Interfaces" → "Verification-plan projection" |
| Fingerprint root, `--path`, JSON container | "Interfaces" → "`contract_fingerprints.py`" |
| Machine-readable `risk_tags` source for DEC-005 | "Interfaces" → "PRE micro check" |
| Same class of gap, found by self-check | `close` arguments and output nesting; builder input files, glob rule, serialization, output keys; exit-code classes |

One additive item: the PRE micro check gains the reason `risk_tags_unverifiable` for the case where DEC-005 condition 5 cannot be evaluated. Every previously approved reason and result is unchanged. Fixtures and expected outputs are in the verification plan.

## Decisions

### DEC-001 — where a telemetry record lives and how it is captured

- **Decision:** one JSON object per dispatch attempt, appended to `<workflow_id>-evidence/dispatch-metrics.jsonl`. `tester_stage.py close` writes it. `tester_stage.py open` writes it for a prior attempt that was never closed.
- **Capture:** time and identity come from the runtime state the script already reads. Token usage comes only from an optional `--usage-json` argument holding whatever the runtime showed the orchestrator. Absent fields are `null` and `usage.source` is `unavailable`.
- **Rationale:** the script is a shell command, so it runs the same way on OMP, Claude, and Codex. The evidence directory already allows dispatch records. A separate file keeps measurement out of guard-bearing state.
- **Rejected:** an `execution.dispatch_telemetry[]` array in runtime state. It grows the file read on every transition and mixes advisory data with guard inputs.
- **Rejected:** an OMP `tool_result` extension. It is the only attachment point proven in this repository, but its usage payload is documented, not verified, and it serves one runtime.

### DEC-002 — core and appendix boundary

- **Decision:** the core keeps every validator-pinned marker, every inbound anchor target, and everything needed on every testing action. Unpinned blocks with a real condition move out, byte-for-byte:

| Target file | Baseline lines moved | Loading condition |
|---|---|---|
| `contracts/TESTING_APPENDIX_SCOPED_UNITTEST.md` | 104–123 | The current PRE or `TESTING` plan carries a `scoped_execution` group, or the cycle adopted `interface_version: 1` scoped execution. |
| `contracts/TESTING_APPENDIX_PRE.md` | 190–203, plus the new PRE micro form | `current_state` is, or the next transition enters, `PRE_IMPLEMENT_TESTING`. |
| `models/test-report.micro.sample.yaml` | 272–315 (the filled example) | Not an appendix. A shape reference by the existing `models/` convention; the tester opens it for a `tier: micro` cycle. |

- **Same directory:** appendices sit beside the core so relative links inside moved text stay valid. No moved line needs a link edit.
- **Rationale:** zero existing pins move, so C-1 holds by construction. With REQ-003 a contract is read once per session, so a phase-keyed split saves little; the durable saving is text a workflow never needs, such as the Python runner section on another stack.
- **Rejected:** a phase-keyed split that moves the plan shape, selection rules, and final-assessment section. It would roughly halve PRE reading but moves about 12 pins across three validators and two test files.
- **Rejected:** appendices in a subdirectory. Every relative link in moved text would change.

### DEC-003 — does the stage script write runtime state

- **Decision:** yes. `tester_stage.py` writes exactly `execution.stage_clock`, `execution.dispatch_return`, and `metadata.updated_at`, and nothing else.
- **Safety:** it builds a candidate state, checks it with the existing runtime-state validator, and replaces the file atomically. Any failure leaves the original byte-identical.
- **Stays with the orchestrator:** `status: handle_lost | dispatch_lost`, `triage`, `escalations`, blockers, artifacts, history, and every transition.
- **Amended wording, `RUNTIME_CONTRACT.md` line 213.** Replace the clause "and the checker never mutates runtime state — the orchestrator persists `status`, `checked_at`, `last_verdict`, and `triage` itself." with: "and the read-only checkers `check_stage_clock.py` and `check_dispatch_return.py` never mutate runtime state. The orchestrator persists these blocks by running `tester_stage.py`; `tester_stage.py` writes only `execution.stage_clock`, `execution.dispatch_return`, and `metadata.updated_at`. `status: handle_lost | dispatch_lost`, `triage`, `escalations`, and every transition remain orchestrator decisions that the orchestrator records itself."
- **Rationale:** a patch the orchestrator applies by hand is still a manual step, so it would add a layer instead of replacing one.
- **Rejected:** emit a patch. Rejected for the reason above.

### DEC-004 — runner-profile data

- **Decision:** `.agents/runner-profiles.json`, beside the existing `.agents/runtime-compatibility.json`. `--profiles` overrides the path.
- **Shape:** `{"version": 1, "profiles": [{"id", "runner", "cwd", "command_template", "evidence": "scoped" | "standalone", "test_globs": [], "snapshot_globs": [], "prerequisites": []}]}`.
- **Binding:** a case names a profile with `runner_profile`. Otherwise the builder matches the case's `existing_check` path against `test_globs`. No match, several matches, an unknown ID, or a missing file each produce a `runner_profile_gaps` entry.
- **Rationale:** runner facts belong to the project, not to one plan. The builder treats `runner` and `command_template` as opaque strings.
- **Rejected:** profiles inside each verification plan. Every plan would restate project facts.

### DEC-005 — PRE micro eligibility

- **Decision:** assign `tier: micro` to a PRE plan only when all hold:
  1. No preparation ran: `preparation_targets` is empty or absent and `artifacts.codebase_preparation_manifest` is `null`.
  2. `approval.approved_scope` has 1 or 2 entries and each is an exact workspace-relative file path.
  3. The plan has 1 to 4 core obligations.
  4. Every obligation's `artifact_action` is `reuse` or `extend`.
  5. The union of `risk_tags` over the referenced verification cases is empty.
- Anything else is `standard`. A zero-obligation plan keeps its existing rule and carries no tier.
- **Machine-readable sources** for each condition are fixed in "Interfaces" → "PRE micro check".
- **Rationale:** every input exists at approval. The numbers mirror the `TESTING` micro rule so a micro PRE normally precedes a micro `TESTING`.
- **Rejected:** reuse "changed files ≤ 2". No implementation delta exists at PRE.

### DEC-006 — session and unchanged

- **Session:** one uninterrupted orchestrator context. It starts at the later of conversation start, a workflow resume, a compaction, summarization or truncation, or an agent handoff.
- **Loaded:** the complete output of a full read of the file is present in that context.
- **Unchanged:** the sha256 that `contract_fingerprints.py` prints now equals the sha256 it printed right after that full read in the same session.
- **Procedure:** before an action whose loading row names contracts already read, run the fingerprint command once. A contract that is loaded and unchanged is satisfied. Any other contract is read in full and its new hash becomes the reference. If the command cannot run, read in full.
- **Rationale:** the reference hash lives only in the session, so losing the session loses the exemption. No persisted ledger can go stale.
- **Rejected:** a persisted load ledger. It would survive the session it describes.

### DEC-007 — validator batching

- **Decision:** not included. `run_cached_check.py` already makes each static validator a cache decision, and a batch command would be a second entry point.

### DEC-008 — what the builder decides

- **Input:** a JSON projection of the approved verification plan at `<workflow_id>-evidence/verification-plan.normalized.json`, the same projection the existing PRE validators accept. It records the Markdown plan's sha256; a mismatch is a refusal. Its schema is in "Interfaces" → "Verification-plan projection".
- **Rules:**

| Case | Result |
|---|---|
| `always` | Selected as direct. `mode: execute` when `fresh_required` or absent; `mode: null` when `reuse_if_valid`. |
| Missing `selection_policy` | Selected as direct with `selection_source: fallback_conservative`. |
| `impact_based`, an `impact_paths` glob matches a changed file or verified consumer | Selected as impacted regression. |
| `impact_based`, `impact_paths` present, nothing matches, handoff says `structural_completeness: complete` with no gaps | Excluded with the globs and the count of paths compared. |
| `impact_based`, anything else | Unresolved. |
| `trigger_based`, every trigger has an explicit boolean in `--trigger-evaluation` | Selected as conditional if any is true; otherwise excluded naming the triggers. |
| `trigger_based`, any trigger not evaluated | Unresolved. |

- **`impact_paths`:** optional workspace-relative globs a planner may add beside semantic `impact_targets`. Without them every `impact_based` case is unresolved, which is correct but saves nothing.
- **Left for the orchestrator:** `scope_mode`, `confidence`, reuse validity, `expansion_triggers`, `design_budget`, `tier`, and resolving each unresolved case.
- **Rejected:** matching semantic `impact_targets` strings against file names. That is a guess.

### DEC-009 — conduct of this running instance

- This instance runs its own PRE and first `TESTING` with the manual bookkeeping it loaded. The new scripts are unverified until that `TESTING` passes. It may use them from a retest onward and records the choice in `metadata.additional_context.notes`.
- After TASK-005 lands, `ORCHESTRATOR.md` and three contracts have changed, so the orchestrator re-reads them in full.

### DEC-010 — preparation declaration

- Three new script surfaces are new approved PRE surfaces. None has a neutral scaffold: a stub command-line tool would either invent output or manufacture a runtime failure. Each is declared as a no-scaffold gap, following `.agents/plans/2026-11-05-jev-optional-dispatch/implementation-plan.md`.

## Change map

| ID | Action and target | Outcome | Requirements |
|---|---|---|---|
| CHG-001 | Create `.agents/scripts/tester_stage.py` | Subcommands `open`, `close`, `summary` as specified below. | REQ-001, REQ-004, REQ-006 |
| CHG-002 | Create `.agents/scripts/build_test_execution_plan.py` and `.agents/runner-profiles.json`; modify `.agents/agent_instructions/planner.md` | Draft builder per DEC-008 and DEC-004. The profile file declares this repository's scoped `unittest` profile and its standalone static-validator profile. `planner.md` gains one sentence making `impact_paths` optional. | REQ-005 |
| CHG-003 | Create `.agents/scripts/contract_fingerprints.py` | Prints path, sha256, lines, and bytes for `ORCHESTRATOR.md` and every `contracts/*.md`, or for `--path` arguments. Read-only. | REQ-002, REQ-003 |
| CHG-004 | Modify `contracts/TESTING_CONTRACT.md`; create the two appendices and `models/test-report.micro.sample.yaml` | The split in DEC-002. The core gains a short appendix index and one pointer line at each removed block. | REQ-002 |
| CHG-005 | Modify `contracts/TESTING_CONTRACT.md` line 268 and add one paragraph after it; extend `TESTING_APPENDIX_PRE.md`; modify `tester.md` lines 14, 23, 29 and `playbooks/tester/pre_implementation.md` | The sentence that PRE always remains standard is replaced by the DEC-005 rule with MRK-03. The appendix documents the minimal PRE plan and report. The playbook gains a micro PRE profile section. | REQ-006 |
| CHG-006 | Add one paragraph after `TESTING_CONTRACT.md` line 252 and one bullet after `implementer.md` line 60 | MRK-04 and MRK-05. Existing lines are untouched. | REQ-007 |
| CHG-007 | Modify `.agents/orchestration/ORCHESTRATOR.md` | Loading table: the testing row names the core and two new rows name the appendices. The reload rule with MRK-01 and MRK-02. Line 41 and loop items 2 and 5 name `tester_stage.py` and the draft builder. | REQ-002, REQ-003, REQ-004, REQ-005, REQ-006 |
| CHG-008 | Modify `contracts/RUNTIME_CONTRACT.md` | Stage-clock duties 1–2 and stage-return duties 1–2 are performed by the script. Line 213 is amended per DEC-003. A short telemetry subsection carries MRK-08. The retention keep set gains `dispatch-metrics.jsonl`. | REQ-001, REQ-004 |
| CHG-009 | Modify `contracts/DISPATCH_CONTRACT.md`, `contracts/SUBAGENT_DISPATCH_ARTIFACT_GUIDE.md`, `contracts/TEST_SCOPE_SELECTOR.md`, `playbooks/tester/final_testing.md` | Tester dispatch preflight runs inside `open`. `DISPATCH_CONTRACT.md` line 86 names the PRE appendix. The selector notes the draft builder in one sentence. The final playbook's micro profile names the sample model. | REQ-002, REQ-004, REQ-005 |
| CHG-010 | Modify `.agents/scripts/validate_workflow_contracts.py` and `.agents/scripts/validate_agent_contracts.py` | New checks for appendix structure and MRK-01, MRK-02 in the first; MRK-03, MRK-04, MRK-05, MRK-07, MRK-08, MRK-09 added to `TWO_PHASE_MARKERS` in the second. Existing entries are unchanged. | REQ-002, REQ-003, REQ-004, REQ-006, REQ-007 |
| CHG-011 | Modify `.github/workflows/agent-contracts.yml` | Three `unittest` steps for the new test files. | REQ-001, REQ-003, REQ-004, REQ-005 |
| CHG-012 | Modify `.agents/plans/2026-10-24-testing-overhead-backlog.md` | Three deferred entries and one gated-checkpoint entry with the criteria the user accepts. | REQ-010 |
| CHG-013 | Create `.agents/tests/test_tester_stage.py`, `test_build_test_execution_plan.py`, `test_contract_fingerprints.py`, and fixtures under `.agents/tests/fixtures/testing_efficiency/`; extend `.agents/tests/test_contract_validators.py` | Tester-owned. | all changed requirements |

## Interfaces

### Common rules

- **Convention.** Standard library only, `argparse`, exit codes in the module docstring.
- **Output.** Every run prints exactly one JSON object on stdout, including runs that exit 1, 2, or 3. The only exception is an `argparse` usage error, which exits 2 with usage text on stderr.
- **`--root`.** Every script takes `--root` (default `.`), resolved to an absolute path. Runtime files are found under `<root>/.agents/orchestration/runtime/`, as the existing checkers do.
- **Workspace paths.** A path that names a workspace artifact is workspace-relative POSIX: no backslash, not absolute, no empty, `.` or `..` segment. This is the rule `artifact()` applies in `validate_subagent_dispatch.py`. These are `open --report`, builder `--changed-file`, and fingerprint `--path`.
- **Input-file paths.** A path that names an input or output file of the command may be absolute or relative; a relative one resolves against `--root`, never the current directory. These are builder `--plan`, `--impact-handoff`, `--trigger-evaluation`, `--profiles`, `--output`.
- **`--now`.** Only `tester_stage.py open` and `close` take it: ISO-8601 with a timezone offset, default the current UTC time. `summary`, the builder, and the fingerprint script have no clock input.
- **`--workflow-id`.** One safe path segment, as in the existing checkers.

### `tester_stage.py open`

| Argument | Rule |
|---|---|
| `--workflow-id` | Required. |
| `--case-id`, `--requirement-id` | Repeatable; at least one of each. They become `assignments.case_ids` and `assignments.requirement_ids`. |
| `--testing-source-state` | `TESTING`: required, one of `IMPLEMENTATION`, `REMEDIATION`, `TEST_REMEDIATION`. PRE: must be absent. |
| `--report` | The implementation or remediation report the tester reads. Workspace path. `TESTING`: optional; when absent the value is `artifacts.implementation_report` from runtime state; with neither, preflight fails. PRE: must be absent. |
| `--handle` | `tracked_task` (default) or `resumed_turn`. |
| `--slo-minutes`, `--slo-scope-reason` | Optional, given together. The integer must be at least the phase default (PRE 30, `TESTING` 20). |
| `--now` | See common rules. |

- **Derived, not passed:** `workflow_name`, `current_state`, the four planning-artifact paths, and the execution-plan path (`artifacts.pre_test_execution_plan` or `artifacts.test_execution_plan`), all from runtime state.
- **Envelope.** Written to `<root>/.agents/orchestration/runtime/<workflow_id>-evidence/tester-dispatch-envelope.json`; the directory is created when absent. `TESTING` shape:

```json
{
  "workflow_id": "<id>",
  "workflow_name": "<name>",
  "current_state": "TESTING",
  "agent": "tester",
  "cycle_token": "test-<32 lowercase hex>",
  "handle": "tracked_task",
  "testing_source_state": "IMPLEMENTATION",
  "artifacts": {
    "spec": "<path>", "implementation_plan": "<path>", "tasks": "<path>", "verification_plan": "<path>",
    "test_execution_plan": "<path>",
    "implementation_or_remediation_report": "<path>"
  },
  "assignments": {"requirement_ids": ["REQ-001"], "case_ids": ["VP-001"]}
}
```

- **PRE envelope.** Same keys, except: `current_state` is `PRE_IMPLEMENT_TESTING`; the token prefix is `pre-`; `artifacts` has `pre_test_execution_plan` instead of the last two keys; there is no `testing_source_state` key.
- **Blocks written on success.**
  - `execution.stage_clock`: `{state, dispatched_at, returned_at: null, slo_minutes, slo_scope_reason, checked_at: null, elapsed_minutes: null, status: "within_slo", escalations: []}`.
  - `execution.dispatch_return`: `{cycle_token, handle, wait_started_at, status: "waiting", triage: []}`. `checked_at` and `last_verdict` are omitted until the first `close`, because the schema's `last_verdict` enum has no `null`.
  - `dispatched_at`, `wait_started_at`, and `metadata.updated_at` all equal `--now`.
- **Order.** Checks first, writes last: preflight, plan checks, candidate-state validation, then envelope, superseded-attempt record, and state replace. A failed run writes nothing.
- **Superseded attempt.** When the state already holds a `dispatch_return.cycle_token` that has no line in `dispatch-metrics.jsonl`, `open` appends one `superseded_unclosed` record for it before writing the new blocks.
- **Output.** `{action: "open", valid, dispatch_authorized: false, errors: [], cycle_token, envelope_path, stage_clock, pre_tier, intake, superseded_attempt_recorded}`.
  - `envelope_path` is workspace-relative. `stage_clock` is the block written. `intake` is `{files, bytes, planning_bytes}`. `superseded_attempt_recorded` is a boolean.
  - `pre_tier` is `null` in `TESTING` and `{tier, eligible, reasons: []}` in PRE.
  - On a failed run `valid` is `false`, `errors` is nonempty, and `cycle_token`, `envelope_path`, `stage_clock`, `intake` are `null`.
- **Exit 2 (refusal):** unsafe workflow id; missing or unparseable state; invalid `--now`; `current_state` is neither tester state; invalid SLO arguments.
- **Exit 1:** any error from the existing `validate()`; `--report` or `--testing-source-state` given in PRE; a draft or unresolved `TESTING` plan; a failed PRE micro check; a candidate state the runtime-state validator rejects.
- **Draft check.** The `TESTING` execution plan is refused when its top-level `draft` is `true` or its top-level `unresolved_cases` is a nonempty list. The error text contains `draft`, or each unresolved `case_id`.

### PRE micro check (inside `open`)

Runs only when the PRE plan's top-level `tier` is `micro`. Without `tier`, or with `tier: standard`, `pre_tier` is `{tier: "standard", eligible: null, reasons: []}` and nothing is checked.

| DEC-005 condition | Machine-readable source | Reason on failure |
|---|---|---|
| Rationale present | PRE plan top-level `tier_rationale`, a nonempty string | `missing_tier_rationale` |
| 1. No preparation | `artifacts.codebase_preparation_manifest` in runtime state is `null`. The Markdown `preparation_targets` declaration stays an orchestrator check. | `preparation_present` |
| 2. Scope size | `approval.approved_scope` in runtime state has 1 or 2 entries | `approved_scope_size` |
| 2. Exact files | Each entry is a string that satisfies the workspace-path rule, has no `*`, `?` or `[`, does not end with `/`, and is not an existing directory. A file that does not exist yet is allowed. | `approved_scope_not_file` |
| 3. Obligation count | PRE plan top-level `obligations` has 1 to 4 entries | `obligation_count`, or `zero_obligation` when empty |
| 4. Actions | Each obligation's `artifact_action` is `reuse` or `extend` | `artifact_action_create` |
| 5. Risk tags | The projection (next section) at `<workflow_id>-evidence/verification-plan.normalized.json`. Referenced cases are the `cases[]` entries whose `id` appears in any obligation's `requirement_or_case_ids`. The union of their `risk_tags` lists (absent means empty) must be empty. | `risk_tags_present` |
| 5. Evaluable | The projection exists, its `source.path` equals `artifacts.verification_plan`, its `source.sha256` matches that file, and every obligation references at least one projection case | `risk_tags_unverifiable` |

- `reasons` lists every failed condition, in the table's order. `eligible` is `true` only when the list is empty. Any reason makes `open` exit 1.
- The orchestrator writes the projection before claiming `tier: micro`.

### `tester_stage.py close`

| Argument | Rule |
|---|---|
| `--workflow-id` | Required. |
| `--usage-json` | Optional inline JSON object, not a file path. Recognized keys: `input_tokens`, `cached_input_tokens`, `output_tokens`, `reasoning_tokens`, `total_tokens`, `cost`. A missing key, or a value that is not a non-negative number, is recorded as `null`. |
| `--runtime`, `--resolved-model` | Optional strings; default `null`. |
| `--interruption KIND[=MINUTES]` | Repeatable. `KIND` is `quota`, `provider`, `user_wait`, `tool`, or `unknown`. Recorded as `{kind, minutes}` with `minutes: null` when omitted. |
| `--no-interruptions` | Records `reported: []`. Giving it with `--interruption` exits 2. |
| `--staleness-minutes` | Passed to `check_dispatch_return.py`; default 10. |
| `--now` | See common rules. Passed unchanged to both checkers. |

- **Verdicts.** `close` runs `check_dispatch_return.py` and `check_stage_clock.py` from its own directory with `--root`, `--workflow-id`, `--now`, `--json`.
- **Delivered.** It sets `stage_clock.returned_at` to `--now`, runs the clock checker again, and records `elapsed_minutes`, `status`, and `checked_at` from that result, plus `dispatch_return.checked_at` and `last_verdict: delivered`. Then it appends telemetry.
- **Not delivered.** It records only `stage_clock.checked_at`, `dispatch_return.checked_at`, and `last_verdict`. `returned_at` and `elapsed_minutes` stay `null`. No telemetry line.
- **Output.** `{action: "close", delivered, stage_return, stage_clock, runtime_updated, telemetry, errors: []}`.
  - `stage_return` is the stage-return checker's JSON object, unchanged. `stage_clock` is the clock checker's JSON object from the last run, unchanged.
  - `runtime_updated` is a boolean. `telemetry` is `{written, path, error}`; on a not-delivered run it is `{written: false, path: null, error: null}`.
- **Usage source.** `usage.source` is `orchestrator_reported` when at least one recognized key has a valid value, `invalid_input` when `--usage-json` is not a JSON object, and `unavailable` otherwise.
- **Exit codes.** 0 delivered and state recorded. 3 not delivered. 1 a checker reported data errors, or the state write failed. 2 refusal: unsafe id, missing or unparseable state, invalid `--now`, state not a tester state, no `dispatch_return.cycle_token`, conflicting interruption flags. A telemetry failure never changes the exit code.

### `tester_stage.py summary`

- **Arguments.** `--root`; repeatable `--workflow-id`. With none, it reads every `<root>/.agents/orchestration/runtime/*-evidence/dispatch-metrics.jsonl`. A named workflow without a metrics file contributes nothing.
- **Exit codes.** 0 always, including zero records. 2 for an unsafe workflow id.
- **Output.**

```json
{
  "action": "summary",
  "workflows": [],
  "records": 0,
  "invalid_lines": 0,
  "attempts": {"total": 0, "delivered": 0, "superseded_unclosed": 0},
  "elapsed_minutes": {"known": 0, "unknown": 0, "total": null, "median": null},
  "usage": {"known": 0, "unknown": 0, "input_tokens": null, "cached_input_tokens": null,
            "output_tokens": null, "reasoning_tokens": null, "total_tokens": null, "cost": null},
  "zero_obligation_pre": {"attempts": 0, "elapsed_minutes": {}, "usage": {}},
  "retest": {"attempts": 0, "elapsed_minutes": {}, "usage": {},
             "intake": {"bytes": null, "planning_bytes": null, "planning_share": null}}
}
```

- `workflows` is the sorted list of workflow IDs whose file was read. `invalid_lines` counts lines that are not JSON objects; they are skipped.
- Every `elapsed_minutes` and `usage` object has the same keys as the top-level one, computed over its own subset. `zero_obligation_pre` is the records with `phase: PRE_IMPLEMENT_TESTING` and `zero_obligation: true`. `retest` is the records with `retest: true`.
- `elapsed_minutes`: `known` counts non-null values; `total` and `median` are over those, rounded to one decimal, and `null` when `known` is 0.
- `usage`: a record is `known` when any of its six usage values is non-null. Each total sums the non-null values of that key and is `null` when no record has one. A `null` is never counted as 0.
- `retest.intake`: `bytes` and `planning_bytes` sum the non-null `intake` values; `planning_share` is their ratio rounded to three decimals, `null` when `bytes` is null or 0.

### Telemetry record

One JSON object per line, UTF-8, keys: `schema` (integer 1), `workflow_id`, `workflow_name`, `phase`, `cycle`, `attempt`, `cycle_token`, `handle`, `tier`, `zero_obligation`, `retest`, `dispatched_at`, `returned_at`, `elapsed_minutes`, `effective_slo_minutes`, `outcome` (`delivered` | `superseded_unclosed`), `intake {files, bytes, planning_bytes}`, `usage {input_tokens, cached_input_tokens, output_tokens, reasoning_tokens, total_tokens, cost, source}`, `runner_seconds`, `interruptions {recorded[], reported}`, `runtime`, `resolved_model`, `recorded_at`.

- `phase` is the runtime `current_state`. `cycle` is the number of `history` entries whose `to` equals that state, and at least 1.
- `attempt` is 1 plus the number of existing lines with the same `workflow_id`, `phase`, and `cycle`.
- `retest` is true when `phase` is `TESTING` and `cycle` or `attempt` exceeds 1.
- `tier` is the execution plan's top-level `tier`, or `null`. `zero_obligation` is true when `phase` is PRE and the plan's `obligations` is empty.
- `intake` counts the envelope's artifact files plus `.agents/agent_instructions/tester.md` and the phase playbook; a file that does not exist is skipped. `planning_bytes` is the four planning artifacts only. It is a runtime-independent proxy for intake cost.
- `runner_seconds` is the top-level number in `test-report.json`, or `null`.
- `interruptions.recorded` is derived from `stage_clock.escalations`, `dispatch_return.triage`, and a `handle_lost` or `dispatch_lost` status. `interruptions.reported` is `null` unless the orchestrator passes `--interruption` or `--no-interruptions`.
- A `superseded_unclosed` record has `returned_at`, `elapsed_minutes`, and `runner_seconds` `null`, every usage value `null` with `source: unavailable`, and `interruptions.reported: null`.

### Verification-plan projection

`<workflow_id>-evidence/verification-plan.normalized.json`, written by the orchestrator. It is the object `validate_pre_verification_plan.py` already accepts, plus one top-level `source` object; that validator ignores unknown keys.

```json
{
  "source": {"path": "<workspace path of the approved Markdown plan>", "sha256": "<64 lowercase hex of that file's bytes>"},
  "verification_plan": {
    "cases": [
      {"id": "VP-001", "selection_policy": "always", "freshness_policy": "fresh_required",
       "impact_paths": [], "triggers": [], "risk_tags": [],
       "existing_check": "<path>::<assertion ref>", "runner_profile": null}
    ],
    "verification_mapping": [],
    "zero_obligation_rationale": null
  }
}
```

- **Required:** `source.path`, `source.sha256`, `verification_plan.cases[].id`. Every other case key is optional: lists default to empty, strings to `null`.
- **Check path.** The part of the case's `existing_check` before the first `::`. When the case has none, the first non-null `existing_check` among `verification_mapping` entries that list the case ID.
- **Readers.** The builder reads all of it. The PRE micro check reads `source` and `cases[].id` and `risk_tags`.

### `build_test_execution_plan.py`

| Argument | Rule |
|---|---|
| `--plan` | Required. Input-file path of the projection. |
| `--verification-plan-ref` | Optional. Default `source.path`. A different value is an error (exit 1). Emitted as `verification_plan_ref`. |
| `--source-change-ref` | Required string, emitted unchanged. |
| `--testing-source-state` | Required, one of the three values. |
| `--changed-file` | Repeatable workspace path. The file need not exist. |
| `--impact-handoff` | Optional input file: the orchestrator's normalized `actual_delta` object from `TEST_SCOPE_SELECTOR.md` section 3. Keys read: `changed_files[]`, `verified_consumers[]`, `structural_completeness`, `unknowns[]`, and optional `verification_relevant_gaps[]`. Non-string list entries are ignored. |
| `--trigger-evaluation` | Optional input file: a JSON object mapping trigger string to boolean. |
| `--profiles` | Optional input file. Default `<root>/.agents/runner-profiles.json`. A file that does not exist is not an error; it yields `profiles_missing` gaps. |
| `--output` | Optional. The draft is always printed on stdout; with `--output` the same bytes are also written there. |

- **Changed paths** are the union of `--changed-file` values and the handoff's `changed_files` and `verified_consumers`. Without `--impact-handoff`, `structural_completeness` is `unknown`.
- **"No gaps"** means `unknowns` and `verification_relevant_gaps` are both empty or absent. Otherwise the reason is `verification_relevant_gaps_present`.
- **Globs** in `impact_paths`, `test_globs`, and `snapshot_globs` use `fnmatch.fnmatchcase` on the POSIX path; `*` also matches `/`.
- **Profile file.** `version: 1` and a `profiles` list are required. Per profile, `id`, `runner`, `evidence`, `test_globs` are required; `cwd` defaults to `.`, `command_template` to `null`, `snapshot_globs` and `prerequisites` to empty.
- **Serialization.** `json.dumps(..., indent=2, sort_keys=True, ensure_ascii=False)` plus one trailing newline, UTF-8. No timestamp. List order follows the projection's case order.
- **Output keys.**
  - `draft: true`, `source_change_ref`, `verification_plan_ref`, `testing_source_state`.
  - `selected_cases {direct[], impacted_regression[], conditional[]}` of case IDs.
  - `decisions[] {case_id, mode, selection_source, assessment_ref: null, reason, evidence_ref: null, validity_assessment: null}`, one per selected case. A case bound to a profile also carries `runner_profile` (the profile `id`) and `runner`; an unbound case has neither key.
  - `excluded_cases[] {case_id, reason}`, `unresolved_cases[] {case_id, reason}`, `runner_profile_gaps[] {case_id, reason}`. Gaps are reported for selected cases only.
  - `snapshot {files[] {path, sha256}}`, sorted by path: `source.path`, each changed file that exists, and each file under the root matching a bound profile's `snapshot_globs`.
  - `builder {version: 1, inputs {plan_sha256, profiles_sha256, changed_paths[]}}`; `profiles_sha256` is `null` when no profile file exists.
- **Never emitted:** `command`, `scoped_execution`, `expected_test_ids`, `scope_mode`, `tier`. The tester still resolves executable IDs.
- **`mode`** follows the DEC-008 `always` rule for every selected case. `selection_source` is `deterministic`, or `fallback_conservative` for a missing `selection_policy`.
- **Reasons.** Unresolved: `impact_paths_missing`, `structural_completeness_not_complete`, `verification_relevant_gaps_present`, `trigger_not_evaluated`. Gaps: `profiles_missing`, `profile_unbound`, `profile_ambiguous`, `profile_unknown`.
- **Exit codes.** 0 draft produced, including drafts with unresolved cases or gaps. 1 invalid content: projection without `source` or `cases`, duplicate case ID, mismatched `--verification-plan-ref`, malformed profile, handoff, or trigger JSON. 2 refusal: an unreadable `--plan`, an explicitly named `--impact-handoff` or `--trigger-evaluation` file that cannot be read, an unsafe workspace path, or `source.sha256` not matching the file at `source.path` (including a missing file). On exit 1 or 2 stdout is `{"draft": null, "errors": []}` with the messages.

### `contract_fingerprints.py`

- **Arguments.** `--root`; repeatable `--path` (workspace path); `--json`.
- **Default set.** Without `--path`: `.agents/orchestration/ORCHESTRATOR.md` and every `.agents/orchestration/contracts/*.md`, not recursive.
- **Output with `--json`.** `{"files": [{"path", "sha256", "lines", "bytes"}]}`, sorted by `path`, serialized like the builder's draft. `path` is workspace-relative. `sha256` is over the raw bytes. `lines` is the number of newline bytes, as `wc -l` counts. `bytes` is the file size.
- **Output without `--json`.** One line per file: sha256, lines, bytes, path, separated by two spaces. The single-JSON-object rule applies only with `--json`.
- **Exit codes.** 0 success. 2 refusal: a `--path` that breaks the workspace-path rule, a `--path` that does not name an existing regular file, or an empty default set. With `--json` the refusal prints `{"files": null, "errors": []}`.

## Invariants

- **Untouched files:** everything under `.agents/orchestration/wf_*/`; `runtime-state.common.schema.json`; `validate_runtime_state.py`; `validate_subagent_dispatch.py`; `check_stage_clock.py`; `check_dispatch_return.py`; `validate_pre_verification_plan.py`; `validate_test_scope_selector.py`; `run_scoped_tests.py`; `run_cached_check.py`; `dispatch_assurance.py`; everything under `.claude/`, `.codex/`, and `.omp/`.
- **Contract edits are additive first.** New rules go in new lines. The only edited baseline lines are `TESTING_CONTRACT.md` 268, `RUNTIME_CONTRACT.md` 213 and the four duty lines, `ORCHESTRATOR.md` 35, 41, 46, 49, `DISPATCH_CONTRACT.md` 86, `tester.md` 14, 23, 29, and `final_testing.md` 29.
- **Pin re-inventory before moving text.** Before TASK-005 moves a block, the implementer searches `.agents/scripts` and `.agents/tests` for distinctive phrases of that block. A hit means the block stays in the core. Planning found no hit for lines 104–123, 190–203, or 272–315.
- **Anchors that must keep resolving in the core:** `#two-phase-testing-contract`, `#deterministic-static-check-reuse`, `#definition-version-resume-and-migration`.
- **Scripts replace steps.** The manual field-by-field procedure stays in `RUNTIME_CONTRACT.md` as the definition of what is recorded and as the fallback when the script cannot run.
- **Telemetry is never a gate.** No guard, verdict, or exit code reads it.

## Running-instance rule (`RUNTIME_CONTRACT.md`, "Loading a Workflow", item 9)

Item 9 forbids modifying the workflow definition while an instance runs. This instance is running.

- **What the definition is.** `ORCHESTRATOR.md` line 54 lists "a workflow definition … state model, transition, approval state, runtime template, runtime schema" separately from "a canonical contract". The definition is the `wf_*/WORKFLOW.md` and `state-model.md` files, their embedded templates, and the runtime-state schemas.
- **What this plan changes.** Contracts, the orchestrator guide, role instructions and playbooks, scripts, tests, CI, one data file, and one backlog file. No definition file changes, so topology, transitions, guards, events, and templates are intact and `workflow_definition_version` stays 4.
- **Precedent.** The stage-return guard (`.agents/plans/2026-10-25-stage-return-guard-plan.md`, section 4) added `execution.dispatch_return` to `RUNTIME_CONTRACT.md` with no version bump and no state-model template change. The micro tier (backlog Item B) added tier metadata with no transition or schema change. `2026-11-05-jev-optional-dispatch` changed `PLANNING_CONTRACT.md` while its own instance ran. By contrast `2026-10-10-spec-first-two-phase-testing` changed topology and needed an explicit one-time migration; this plan does not.
- **Flagged.** Changed contracts take effect for this instance mid-run. DEC-009 handles that.
- **Flagged for later.** Activating REQ-008 would have to change the sentence "Zero-obligation scope still runs this state with an empty manifest" in three `state-model.md` files and the PRE owner semantics. That is a definition change. It must not land while any instance is running unless the checkpoint plan adopts a definition-version decision with migration.

## Preparation targets

```yaml
preparation_targets:
  - surface_id: PRE-S-001
    target: .agents/scripts/tester_stage.py
    symbols: [open, close, summary]
    kind: python_cli_module
    approved_shape: "Subcommands, arguments, output keys and exit codes per CHG-001. PRE: declared gap, no scaffold."
    task_refs: [TASK-002]
    obligation_refs: [PRE-O-001, PRE-O-002, PRE-O-003, PRE-O-006]
    owner: implementer
  - surface_id: PRE-S-002
    target: .agents/scripts/build_test_execution_plan.py
    symbols: [main]
    kind: python_cli_module
    approved_shape: "Arguments, output keys and exit codes per CHG-002. PRE: declared gap, no scaffold."
    task_refs: [TASK-002]
    obligation_refs: [PRE-O-004]
    owner: implementer
  - surface_id: PRE-S-003
    target: .agents/scripts/contract_fingerprints.py
    symbols: [main]
    kind: python_cli_module
    approved_shape: "Arguments, output keys and exit codes per CHG-003. PRE: declared gap, no scaffold."
    task_refs: [TASK-002]
    obligation_refs: [PRE-O-005]
    owner: implementer
```

The preparation manifest has `entries: []`, one gap per surface, a `no_scaffold_rationale`, and executed compile evidence for the unchanged existing scripts. PRE-O-007 targets existing validators and needs no surface. No earlier scaffold exists to reconcile.

## Compile validation and rollback

- The implementer returns `python -m py_compile` for each new or changed script and one run of the four static validators as static validation. Neither is behavioral evidence.
- Rollback is a revert of the task commits. No runtime record migrates. `dispatch-metrics.jsonl` files are untracked evidence and may stay.

## Deferred designs — specified, not scheduled

No change entry, task, or approval covers these. They need the checkpoint decision and then a new plan.

- **REQ-008.** A script writes `base-spec-manifest.json` with `entries: []`, the approved `zero_obligation_rationale`, and the current plan hash, and records the outcome as automated. It never fabricates a tester `context_preflight` receipt. It would touch `TESTING_CONTRACT.md` line 182, three `state-model.md` files, `validate_pre_verification_plan.py`, and the ready-report guard pinned in `validate_workflow_contracts.py`.
- **REQ-009.** On a retest in the same workflow with unchanged planning-artifact hashes, the tester reads the verification plan and the phase execution plan and consults the other artifacts only for a named gap. The parent preflight still validates all four paths. It would touch `tester.md`, `DISPATCH_CONTRACT.md` lines 76 and 88, and both tester playbooks.
