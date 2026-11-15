# Implementation plan — structured result contract

Requirements, frozen literals and the confirmation list are in the [spec](spec.md). Task order is in [tasks](tasks.md). Expected results are in the [verification plan](verification-plan.md) and are not repeated here.

## Objective

- **Block A** (REQ-001 to REQ-011, REQ-013, REQ-015, REQ-016, REQ-023 to REQ-025): one portable result contract, one local acceptance check with three separate outcomes, orchestrator persistence, additive `agent_outputs`, and the `implementer.change` variant reused by delegated worker production.
- **Block B** (REQ-011, REQ-017 to REQ-022, REQ-023): path-scoped advisory write for `thinker` and `code_reviewer`, its boundary script, and the `advisory.locator` variant. Block B lands after Block A and only if approved.

## Verified current state

All from `exploration-report.md` unless marked; items marked *planner* I read directly.

- `agent_outputs` is typed `array` only; no script reads its entries. Persisted entries are 8 strings and 42 objects with ad-hoc keys; none carries a `result_contract` key (*planner*, scan of `runtime/*.json`).
- The repository validator `validate_value` supports type lists and `items` (*planner*, `validate_runtime_state.py:126-175`), and no `oneOf`, `anyOf` or `if/then`.
- `handoff_ok` reads the payload with `.get` and ignores unknown top-level keys (*planner*, `dispatch_assurance.py:370-402`). Nobody writes `handoff.json`. `dispatch_assurance.py` rejects unknown keys in its *input* (`TOP`).
- `build_test_execution_plan.py` reads five root keys of the `--impact-handoff` object; a missing `structural_completeness` is not `complete` (*planner*, `:254-261`, `:209-213`). No call site exists outside tests.
- `implementer.md:66-75` lists seven `impact_handoff` keys; the selector validator pins those seven as substrings, so added keys do not break it.
- `validate_workflow_contracts.py` requires five named contracts and globs only `TESTING_APPENDIX_*.md` (*planner*, `:745`, `:815-828`); a new contract file is not rejected. `contract_fingerprints.py` lists every `contracts/*.md`.
- `test_contract_validators.py` `FIXTURE_PATHS` copies `.agents/orchestration` and `.agents/agent_instructions` whole (*planner*), so new files under them reach the fixtures.
- Neither guard reads a path for `thinker` or `code_reviewer`. The Claude hook returns `null` for `code_reviewer`. Existing guard tests assert `write review.md` and `write x.md` are blocked, and Claude thinker `Write` with an empty `tool_input` is blocked (*planner*); all three stay true under this plan.
- Claude `PreToolUse` input carries the target as `tool_input.file_path` (*planner*, Claude Code hooks guide, https://code.claude.com/docs/en/hooks-guide). The OMP `write` call carries `path`; the OMP `edit` call in this runtime carries its targets inside a patch body (*planner*, observed tool schema of this session).
- The audit script pins the hook line `module.exports = { classifyMcpTool, evaluate, isSafeShellCommand }` (*planner*, `audit_runtime_compatibility.py:206`).
- The evidence directory is git-ignored.

## Decisions

### Block A

**DEC-001 — envelope shape.** Flat top-level fields. For an assured dispatch the same object is written as `handoff.json` and passes the unchanged `handoff_ok`. *Rejected:* a nested `invocation` object (breaks `handoff_ok` identity reads); the proposal's workflow-only identity (cannot represent DIRECT or nested).

| Field | Rule |
|---|---|
| `result_contract` | Required. Exactly `result-contract/v1`. |
| `variant` | Required. Equals the dispatch record's `variant`. |
| `invocation_kind` | Required. `workflow`, `direct` or `nested`. |
| `dispatch_id` | Required. For `nested` it is the envelope's `delegation_id`. |
| `agent`, `executor_agent` | Required. Both equal the dispatched agent. A delegated worker returns `worker` in both. |
| `workflow_id`, `current_state` | Required when `workflow`; forbidden otherwise. |
| `parent {role, id}` | Required when `nested`; forbidden otherwise. |
| `bundle_sha256`, `prompt_sha256` | Required when the dispatch record has `assurance`; forbidden otherwise. |
| `status` | Per registry row (DEC-010). |
| `proposed_event` | Per registry row (DEC-010). |
| `context_preflight` | Required. The ten keys of `CONTEXT_GATE.md`; the two list fields are arrays. |
| `changed_paths` | Required array of workspace-relative POSIX paths. |
| `gaps` | Required array of `{detail, blocking}`; may be empty. |
| `result` | Required object; validated by the variant schema. |

The envelope schema sets `additionalProperties: false`. Presence rules that depend on `invocation_kind`, assurance or the registry row cannot be expressed in the keyword subset, so the check enforces them and reports `identity_field_missing` or `identity_field_forbidden`.

**DEC-002 — registry instead of a union.** `registry.json` lists rows; a dispatch resolves to exactly one row or is refused. Block A rows:

| `variant` | `agent` | `invocation_kind` | `current_state` | `status` values | `proposed_event` | impact projection |
|---|---|---|---|---|---|---|
| `implementer.change` | `implementer` | `workflow` | `IMPLEMENTATION`, `REMEDIATION` | none — field forbidden | required | yes |
| `implementer.change` | `worker` | `workflow` | `IMPLEMENTATION`, `REMEDIATION` | `completed`, `needs_escalation`, `blocked` | forbidden | yes |
| `implementer.change` | `worker` | `direct` | — | same | forbidden | yes |
| `implementer.change` | `worker` | `nested`, `parent.role: implementer` | — | same | forbidden | yes |

`implementer-change.schema.json` describes `result`: required `compile_validation {commands: array, result: passed|failed|blocked, mode: executed|reused}`, `impact_handoff` with the seven existing array keys required and `structural_completeness: complete|partial|unknown` and `unknowns: array` optional, `documentation_updates: array`, `comment_coverage: array`. Other keys the role already returns (`task_ids`, `report_ref`, `skill_decisions`, `implementation_feedback`, `remediated_findings`) are allowed and unconstrained. There is no worker schema file. *Rejected:* `oneOf` schemas (the repository validator cannot check them); a third-party validator (CI has no install step).

**DEC-003 — three outcomes.** Exit codes and output keys are frozen in the spec. `dispatch_boundary` is evaluated only for a schema-valid payload; otherwise it is `not_verified` with reason `schema_invalid`. `transition` never reports more than membership of `proposed_event` in the dispatch record's `allowed_events`; guard evaluation stays with the orchestrator (REQ-025). *Rejected:* a top-level `valid` flag, the existing family's habit, because REQ-006 forbids collapsing.

**DEC-004 — boundary evidence.** The orchestrator, as boundary owner, writes this object; the check only reads it:

```json
{ "dispatch_id": "<id>", "method": "tool_history | isolation | baseline_comparison",
  "mutation_observed": false,
  "isolation": { "tool": "<name>", "path_scope": "<path>" },
  "baseline_ref": "<path>", "actual_changed_paths": [], "out_of_scope_paths": [],
  "gate_paths_read": [] }
```

Only the fields of the chosen method are required; `gate_paths_read` is optional.

| Dispatch `write_intent` / `baseline_required` | Required method | `verified` when | Otherwise |
|---|---|---|---|
| `none` / `false` | `tool_history` | `mutation_observed` is `false` and the result's `changed_paths` is empty | `violated`: `mutation_conflicts_with_write_intent_none` |
| `support_artifacts` / `false` | `isolation` | `isolation.tool` and `isolation.path_scope` are nonempty; `changed_paths` may be nonempty | `not_verified`: `isolation_evidence_missing` |
| any / `true` | `baseline_comparison` | the result's `changed_paths` and `actual_changed_paths` are equal as sets, and `out_of_scope_paths` is empty | `violated`: `changed_paths_mismatch` or `out_of_scope_paths` |

No evidence file gives `not_verified`: `boundary_evidence_missing`. A wrong method gives `boundary_evidence_method_mismatch`. A different `dispatch_id` gives `boundary_evidence_dispatch_mismatch`. There is no "`baseline_required: false` means empty `changed_paths`" rule.

**DEC-005 — identity and receipt.** Under `dispatch_boundary`:

- Identity fields equal the dispatch record, including both digests when assured; a difference is `violated`: `identity_mismatch`.
- `context_preflight.status` other than `complete` is `not_verified`: `receipt_incomplete`.
- `repository_root`, `runtime` and `resolved_model` equal the dispatch record's `agent_config` when it is present, and `role_instruction` equals `.agents/agent_instructions/<agent>.md`; a difference is `not_verified`: `receipt_mismatch`.
- `authoritative_gate` is `not_found` or a safe workspace-relative path to an existing regular file; otherwise `not_verified`: `gate_path_unresolvable`. No runtime-to-gate map exists in the check.
- `context_preflight.gate_performed` in the output is `evidenced` only when `authoritative_gate` appears in the evidence's `gate_paths_read`; otherwise `not_verified`. It is informational and does not change the outcome, so no dispatch needs tool-history collection it does not have today.

`dispatch_assurance.py` is not modified. Its success gates and digest bindings stay in force whenever `accept` is used (REQ-009). Its hard-coded OMP gate stays a recorded defect; the brief's default is to fix it only if the increment touches `handoff_ok`, and it does not.

**DEC-006 — persistence.** Before a v1 dispatch the orchestrator writes the dispatch record; after return it writes the verbatim result, the boundary evidence, runs the check with `--output`, and appends one index entry to `agent_outputs`:

```json
{ "result_contract": "result-contract/v1", "dispatch_id": "<id>", "agent": "<agent>",
  "variant": "<variant>", "result_ref": "<path>", "acceptance_ref": "<path>" }
```

Dispatch record keys: `result_contract`, `dispatch_id`, `invocation_kind`, `agent`, `variant`, `allowed_events`, `mutation_boundary {ownership, write_intent, baseline_required}`, plus `workflow_id` and `current_state` (workflow), `parent` (nested), optional `agent_config {runtime, model, repository_root}` and optional `assurance {bundle_sha256, prompt_sha256}`. It is a separate file, so neither `validate_subagent_dispatch.py` nor the assurance input changes.

For an assured dispatch the orchestrator also writes the same verbatim result as `handoff.json` in the assurance evidence directory; this names the missing writer. DIRECT runs have no persistence obligation. A nested child's result belongs to its parent's handoff. The script writes only the files named by `--output` and `--emit-impact-handoff`, never runtime state. [INFERENCE] `prune_runtime_artifacts.py` keeps these files because the index entry references them; the implementer confirms and reports if not.

**DEC-007 — `agent_outputs` typing.** The common schema gains `items: {"type": ["string", "object"]}`. `validate_runtime_state.py` gains one persisted-state check: an object entry that has a `result_contract` key must carry the value `result-contract/v1` and nonempty strings `dispatch_id`, `agent`, `variant`, `result_ref`, `acceptance_ref`. Entries without the key are legacy and unchecked. Templates keep `agent_outputs: []`. No version changes. *Rejected:* a single item type (fails this instance and one other); telling entries apart by "parses as JSON".

**DEC-008 — declaration and rollout.** A dispatch declares `result_contract: result-contract/v1` by having a dispatch record; no record means legacy. From landing, new orchestrated dispatches that match a registry row declare v1. A v1 dispatch whose return is legacy-shaped or invalid is rejected (`contract_marker_missing` or `schema_violation`) and redispatched or blocked; it is never re-read as legacy. This instance was past planning when the contract landed, so all its remaining dispatches stay legacy, and its `thinker` and `code_reviewer` dispatches stay `write_intent: none`; the orchestrator records that in `metadata.additional_context.notes`.

**DEC-009 — builder input.** With `--emit-impact-handoff <path>` the check writes `result.impact_handoff` unchanged, only on exit 0 and only for a row with impact projection. It adds, removes and defaults nothing. `implementer.md` gains the two optional keys in its `impact_handoff` block with one sentence: `structural_completeness` states how complete the implementer's own structural inspection was, and `unknowns` lists what it could not inspect. The orchestrator passes the emitted file to `--impact-handoff`; it may lower `structural_completeness` and add `unknowns` from its own assessment, never raise or remove. The check also requires `result.impact_handoff.changed_files` to equal `changed_paths` as sets (`impact_changed_files_mismatch`), as `handoff_ok` does.

**DEC-010 — status and event.** The registry row decides. Where a role has no status vocabulary (`implementer`), `status` is forbidden and the outcome is carried by `compile_validation.result` and `proposed_event`. Where it has one (`worker`), `status` is required with exactly those values. `proposed_event` is required only for the state owner in a workflow dispatch and forbidden elsewhere. A violation is `status_not_allowed`, `proposed_event_missing` or `proposed_event_forbidden`. A `blocked` or `needs_escalation` result is schema-valid.

### Block B

**DEC-011 — path classes.** One data file, read by the OMP guard, the Claude hook and the boundary script:

```json
{ "version": 1,
  "roles": { "thinker": ["advisory_note", "plan_doc"],
             "code_reviewer": ["review_report", "advisory_note", "plan_doc"] },
  "classes": {
    "advisory_note": "^\\.agents/orchestration/runtime/[A-Za-z0-9][A-Za-z0-9._-]*-evidence/advisory/[A-Za-z0-9][A-Za-z0-9._-]*\\.md$",
    "review_report": "^\\.agents/orchestration/runtime/[A-Za-z0-9][A-Za-z0-9._-]*-evidence/(re-)?review-report\\.md$",
    "plan_doc": "^\\.agents/plans/[A-Za-z0-9][A-Za-z0-9._-]*/(implementation-plan|tasks)\\.md$" } }
```

A guard allows a write only when the target, resolved against the workspace root to a normalized POSIX relative path with no `..`, no symlinked component and no escape, matches a class of the calling role. A missing target, an unreadable or invalid data file, or any other mutation tool is denied. Everything not enumerated is denied, which covers REQ-018: tester slots sit at the evidence root, never under `advisory/`; runtime-state JSON, assurance directories, code, tests and configuration match no pattern. A `thinker`'s own report is a file under `advisory/`; the reviewer's canonical report is one of the two `review_report` names, overwritten in place per review cycle. Legacy flat plan files are not writable.

Neither guard knows the active workflow or dispatch, so the guard scopes by class and the per-dispatch exact list is validated after the run (DEC-015). *Rejected:* a per-dispatch allowlist parsed from the child prompt, as the nested guard does — it is OMP-only and the Claude hook has no prompt access.

**DEC-012 — runtimes.**

| Runtime | `thinker` | `code_reviewer` |
|---|---|---|
| OMP | Adapter adds `write`. No `edit`, no `bash`. Guard allows `write` to its classes only. | Adapter adds `write`. No `edit`. `bash` stays guarded as today. |
| Claude | Adapter denies `NotebookEdit` only. Hook allows `Edit`/`Write` to its classes only. Shell and MCP limits unchanged. | Adapter frontmatter unchanged. Hook now restricts `Edit`/`Write`/`NotebookEdit` to its classes, which tightens today's instruction-only limit. Shell and MCP unchanged. |
| Codex | `read-only`, unchanged. | `read-only`, unchanged. |

DIRECT runs of either role stay `write_intent: none`.

**DEC-013 — ownership mapping.** `DISPATCH_CONTRACT.md`: `thinker -> advisory_docs`; `code_reviewer -> review_reports`. Both default to `write_intent: none`, `baseline_required: false`. A writing dispatch sets `write_intent: advisory_docs` (thinker) or `review_reports` (reviewer), `baseline_required: true`, a baseline reference, and `allowed_paths` listing exact paths. Allowed delta for both: only the dispatch's `allowed_paths`, each within the role's classes. `uiux_designer` stays `read_only`. No script enumerates these values today.

**DEC-014 — non-normative edits.** In a `plan_doc` file a writing dispatch may only append, after all existing content, one block that starts with the attribution line; if the file has no advisory section yet, the appended text starts with the section heading. The block may cite existing planning IDs and must introduce none. Scope, acceptance or solution changes are returned as findings. `PLANNING_CONTRACT.md` states that the section is not approved content and that a planner revision keeps it. `thinker` still approves nothing and advances no state.

**DEC-015 — boundary script.** `advisory_write_boundary.py capture` refuses `write_intent: none`, any `allowed_paths` entry outside the role's classes, and a workspace without Git. Otherwise it records content hashes of the allowed paths, every file under the workflow evidence directory, the runtime-state JSON, the four files of each planning package named in `allowed_paths`, plus `git status --porcelain` with hashes of the paths it lists. `compare` recomputes and prints an object in the DEC-004 `baseline_comparison` format with an added `violations[] {code, path}`:

- a changed path outside `allowed_paths` → `path_not_allowed`, and the path is listed in `out_of_scope_paths`;
- a `plan_doc` whose baseline content is not a prefix of the new content, compared after CRLF-to-LF normalization → `append_only_violated`;
- an appended block without the attribution line for this role and `dispatch_id` → `attribution_missing`;
- an appended block containing a `REQ|CHG|TASK|VP|DEC` token absent from the package baseline → `new_planning_id`.

Explicit hashing makes the git-ignored evidence directory visible. A no-write dispatch never runs the script.

**DEC-016 — locator variant.** Two registry rows, both `invocation_kind: workflow`, no impact projection, no `status`: `advisory.locator` for `thinker` (`proposed_event` forbidden; no `current_state` constraint because the role has no state) and for `code_reviewer` in its review states (`proposed_event` required). `result` is `{report_ref: string|null}` with `additionalProperties: false`, so report content cannot be duplicated in the result. When `report_ref` is a string it must be in `changed_paths` (`report_ref_not_written`). Only writing dispatches use it; findings stay in the report until the roadmap's reviewer variant.

**DEC-017 — configuration.** As frozen in the spec. It is realized by the closed class list, not by a deny list.

**DEC-018 — preparation.** See [Preparation targets](#preparation-targets).

## Change map

Owner is `implementer` unless stated. `inspect` entries must end byte-identical, except `.omp/config.yml`: it is user-owned and may change outside this workflow, so its rule is that no dispatch changes it — its content hash in the orchestrator's pre-dispatch baseline for a dispatch equals its hash after that dispatch.

### Block A

| ID | Target | Action | Intended outcome | Requirements |
|---|---|---|---|---|
| CHG-001 | `.agents/orchestration/contracts/RESULT_CONTRACT.md` | create | The single normative text: envelope (DEC-001), registry and variants (DEC-002), the three outcomes and exit codes (DEC-003), boundary evidence (DEC-004, DEC-005), persistence and index entry (DEC-006), declaration and rollout (DEC-008), builder path (DEC-009). States that a schema-valid receipt is not gate proof and that exit 0 is not a transition permission. | REQ-001, REQ-003, REQ-006, REQ-008, REQ-010, REQ-011, REQ-015, REQ-025 |
| CHG-002 | `.agents/orchestration/result-contract/registry.json`, `envelope.schema.json`, `implementer-change.schema.json` | create | Data for DEC-001, DEC-002, DEC-010. Keyword subset only. Exactly these three files. | REQ-002, REQ-004, REQ-005 |
| CHG-003 | `.agents/scripts/check_result_contract.py` | create | The acceptance check: arguments, outputs, codes per the spec; rules per DEC-001 to DEC-005, DEC-009, DEC-010. Standard library only; no Git, no subprocess, no workspace scan beyond the named inputs and the `authoritative_gate` existence test. Accepts a JSON file or text with one marker block. `--validate-registry` checks that every row names an existing schema and a canonical role and that no two rows match the same dispatch. | REQ-001, REQ-002, REQ-003, REQ-004, REQ-005, REQ-006, REQ-007, REQ-008, REQ-009, REQ-010, REQ-013, REQ-025 |
| CHG-004 | `.agents/orchestration/runtime-state.common.schema.json` (`agent_outputs`), `.agents/scripts/validate_runtime_state.py` | modify | DEC-007. | REQ-015 |
| CHG-005 | `.agents/orchestration/ORCHESTRATOR.md`; in `contracts/`: `DISPATCH_CONTRACT.md`, `RUNTIME_CONTRACT.md`, `SUBAGENT_TASK_PROMPT_TEMPLATE.md`, `SUBAGENT_DISPATCH_ARTIFACT_GUIDE.md` | modify | One loading-table row for `RESULT_CONTRACT.md` ("declaring or accepting a `result-contract/v1` result"). `DISPATCH_CONTRACT.md`: a short "Result contract declaration" paragraph. `RUNTIME_CONTRACT.md`: a paragraph after the Transition Evaluation list mapping the three outcomes to steps 1–3 and 5–6, and the index-entry rule under the Metadata Contract. Template: the Handoff row names the declared contract, expected variant and identity values to echo. Guide: the orchestrator writes `handoff.json`. All by pointer to CHG-001, not by copy. | REQ-006, REQ-007, REQ-011, REQ-015 |
| CHG-006 | `.agents/agent_instructions/implementer.md`, `worker.md` | modify | Implementer: the two optional `impact_handoff` keys (DEC-009) and one paragraph — when the dispatch declares v1, return one `implementer.change` payload and echo identity verbatim, never invent it. Worker: one sentence that a v1 production dispatch uses the same variant with `executor_agent: worker` and its existing `status`. | REQ-003, REQ-004, REQ-005, REQ-013 |
| CHG-007 | `.github/workflows/agent-contracts.yml` | modify | One step for `test_check_result_contract.py`; one step running `check_result_contract.py --validate-registry`. | REQ-007, REQ-024 |
| CHG-008 | `.agents/tests/test_check_result_contract.py` (create); `.agents/tests/test_runtime_state_schema.py`, `.agents/tests/test_build_test_execution_plan.py` (extend) — owner `tester` | create, modify | The Block A cases of the verification plan. | REQ-024 |
| CHG-009 | `.agents/scripts/dispatch_assurance.py`, `check_dispatch_return.py`, `tester_stage.py`, `build_test_execution_plan.py`, `validate_subagent_dispatch.py`; `.agents/agent_instructions/tester.md`; every file under `.omp/agents/`, `.claude/agents/`, `.codex/agents/`, `.omp/extensions/`, `.claude/hooks/`; `.omp/config.yml`; every `wf_*/` file | inspect | Unchanged by Block A. | REQ-009, REQ-011, REQ-016, REQ-023 |

### Block B

| ID | Target | Action | Intended outcome | Requirements |
|---|---|---|---|---|
| CHG-010 | `.agents/orchestration/advisory-write-classes.json` | create | DEC-011 data, exactly as shown. | REQ-017, REQ-018 |
| CHG-011 | `.omp/extensions/enforce-agent-boundaries.mjs`; `.omp/agents/thinker.md`, `.omp/agents/code_reviewer.md` | modify | Guard: for the two roles, `write` to a filesystem path is allowed only per DEC-011; `edit`, `ast_edit`, `apply_patch`, `notebook_edit` stay blocked; thinker `bash` stays blocked; reviewer `bash` rule and all MCP rules unchanged. Reuse the symlink-safe component walk of `nested-delegation-guard.mjs` instead of a second implementation. Adapters: add `write`; update the role summary. | REQ-017, REQ-018, REQ-021 |
| CHG-012 | `.claude/hooks/enforce-agent-boundaries.js`; `.claude/agents/thinker.md`, `.claude/agents/code_reviewer.md` | modify | Hook: `Edit`/`Write` by the two roles allowed only per DEC-011 using `tool_input.file_path`; `NotebookEdit` denied for both; thinker shell and MCP limits and reviewer shell and MCP behavior unchanged. The pinned `module.exports` line stays byte-identical. Thinker adapter: `disallowedTools: NotebookEdit`. Reviewer adapter: comments only. | REQ-017, REQ-018, REQ-021 |
| CHG-013 | `.agents/scripts/validate_agent_contracts.py`, `.agents/scripts/audit_runtime_compatibility.py` | modify | Both role-set copies gain a path-scoped-write set `{thinker, code_reviewer}`. Rules: Codex `read-only` for both; OMP adapter may expose `write` only while the extension names the role in its path-scoped set, must not expose `edit`, thinker must not expose `bash`, reviewer must expose `bash`; Claude adapter must deny `NotebookEdit` and the hook must name the role in its path-scoped set; `uiux_designer` rules unchanged. | REQ-021 |
| CHG-014 | `.agents/scripts/advisory_write_boundary.py` | create | DEC-015. | REQ-018, REQ-019, REQ-020, REQ-022 |
| CHG-015 | `.agents/agent_instructions/thinker.md`, `code_reviewer.md`, `README.md`; `contracts/DISPATCH_CONTRACT.md`, `contracts/PLANNING_CONTRACT.md`; `.claude/CLAUDE.md`, `.codex/AGENTS.md`, `.omp/AGENTS.md`, `.omp/README.md`, `.agents/RUNTIME_COMPATIBILITY.md` | modify | Every surface states the same rule: advisory, return-only by default, scoped advisory write per DEC-011 to DEC-014 when the dispatch declares it, Codex and DIRECT return-only, no approval or state ownership. `DISPATCH_CONTRACT.md` carries DEC-013 and defines `advisory/` notes as workflow artifacts. `RUNTIME_COMPATIBILITY.md` lists path-scoped write as not live-verified. | REQ-011, REQ-017, REQ-019, REQ-020, REQ-021 |
| CHG-016 | `.agents/orchestration/result-contract/registry.json` (modify), `advisory-locator.schema.json` (create), `contracts/RESULT_CONTRACT.md` (modify), `.agents/scripts/check_result_contract.py` (modify: `report_ref_not_written`) | create, modify | DEC-016. | REQ-022 |
| CHG-017 | `.github/workflows/agent-contracts.yml` (implementer: one step for `test_advisory_write_boundary.py`); owner `tester`: `.omp/extensions/enforce-agent-boundaries.test.mjs`, `.claude/hooks/enforce-agent-boundaries.test.js`, `.agents/tests/test_contract_validators.py`, `.agents/tests/test_runtime_compatibility_audit.py`, `.agents/tests/test_check_result_contract.py` (extend); `.agents/tests/test_advisory_write_boundary.py` (create) | create, modify | The Block B cases. The existing drift tests that inject `write` into the OMP reviewer adapter are re-pointed to the new rules. | REQ-024 |
| CHG-018 | `.codex/agents/thinker.toml`, `.codex/agents/code_reviewer.toml`, `.claude/settings.json`, `.omp/config.yml`, `.omp/extensions/nested-delegation-guard.mjs` behavior, every `wf_*/` file | inspect | Unchanged. The settings matcher already covers `Edit|Write`. If the component walk must be exported from the nested guard, that export is the only permitted change there. | REQ-021 |

## Material constraints

- **Pins first.** Before editing any Markdown contract or role instruction, list the phrases pinned by `validate_agent_contracts.py`, `validate_test_scope_selector.py`, `validate_workflow_contracts.py` and `audit_runtime_compatibility.py` for that file, and add text outside them. Report the list in the handoff.
- **Land together.** CHG-011, CHG-012 and CHG-013 are one change; a partial state fails a validator or leaves an unguarded write. CHG-004's schema and validator edits are one change.
- **Self-hosting.** No definition file changes, so this instance resumes under version 4. Contracts changed mid-run change `contract_fingerprints.py` output; the orchestrator reloads them. DEC-008 keeps this instance on legacy results and return-only advisory roles.
- **Guard safety.** The OMP extension and Claude hook load into live sessions. A syntax error disables every child session, so compile validation for Block B must include `node --check` on both files and both guard test files passing.
- **No new dependency, no network.**
- **Security.** Path matching runs on the resolved, normalized path, never on the raw string. The data file is itself outside every writable class.
- **Rollback.** Revert the task commits. No runtime record migrates. Index entries and `results/` files are untracked evidence and may stay; legacy readers ignore them.
- **Live confirmation (Block B).** Guard tests exercise the decision functions only. The first writing dispatch in a later workflow is the live confirmation; until then `RUNTIME_COMPATIBILITY.md` says not live-verified.

## Preparation targets

```yaml
preparation_targets:
  - surface_id: PRE-S-001
    target: .agents/scripts/check_result_contract.py
    symbols: [main]
    kind: python_cli_module
    approved_shape: "Arguments, output keys, exit codes and codes frozen in the spec. PRE: declared gap, no scaffold."
    task_refs: [TASK-002]
    obligation_refs: [PRE-O-001, PRE-O-002, PRE-O-003, PRE-O-004, PRE-O-005, PRE-O-006, PRE-O-007]
    owner: implementer
  - surface_id: PRE-S-002   # only when Block B is approved
    target: .agents/scripts/advisory_write_boundary.py
    symbols: [capture, compare]
    kind: python_cli_module
    approved_shape: "Subcommands, violation codes and exit codes frozen in the spec. PRE: declared gap, no scaffold."
    task_refs: [TASK-002]
    obligation_refs: [PRE-O-012]
    owner: implementer
```

The manifest has `entries: []`, one gap per approved surface, a `no_scaffold_rationale` (a stub would add behavior the tests would then have to reject), and executed compile evidence for the unchanged scripts. If only Block A is approved, PRE-S-002 is omitted. The other obligations target existing modules and need no surface. No earlier scaffold exists to reconcile.

## Compile validation

The implementer returns `python -m py_compile` for each new or changed script, a JSON parse of each new data file, `node --check` for each changed JavaScript file, `check_result_contract.py --validate-registry`, and one run of the five static validators named in `.github/workflows/agent-contracts.yml`. None is behavioral evidence.

## Completion

Block A is complete when CHG-001 to CHG-009 hold and its cases pass; Block B when CHG-010 to CHG-018 hold and its cases pass. `requested_implementation_scope` is the approval package in [tasks](tasks.md).
