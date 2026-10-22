# Dispatch assurance patch — implementation plan

Scope and acceptance: [Spec](./2026-10-22-dispatch-assurance-spec.md). Ordering: [Tasks](./2026-10-22-dispatch-assurance-tasks.md). Checks: [Verification plan](./2026-10-22-dispatch-assurance-verification-plan.md).

Requirement coverage: REQ-001, REQ-002, REQ-003, REQ-004, REQ-005, REQ-006, REQ-007.

Decision references: DEC-001, DEC-002, DEC-003, DEC-004, DEC-005 retain the unchanged [settled decisions in the spec](./2026-10-22-dispatch-assurance-spec.md#settled-boundaries).

## Change map

| ID | Target/action | Intended outcome | Requirements |
| --- | --- | --- | --- |
| CHG-001 | Create `.agents/scripts/dispatch_assurance.py` | One explicit standard-library CLI/API implements normalized input, deterministic render, freeze, byte binding and handoff/postflight acceptance. Import legacy `validate`; reuse its path/ID conventions and existing hash/guard patterns without importing the unrelated PRE partition protocol. | REQ-001–REQ-005 |
| CHG-002 | Modify `DISPATCH_CONTRACT.md`, `SUBAGENT_DISPATCH_ARTIFACT_GUIDE.md`, `SUBAGENT_TASK_PROMPT_TEMPLATE.md` under `.agents/orchestration/contracts/` | Add opt-in commands, field ownership and truthful boundary/limitations; reduce template repetition. Keep mandatory legacy preflight and canonical role/testing payloads; retain legacy fallback for unsupported roles. | REQ-005–REQ-007 |
| CHG-003 | Create `.agents/tests/test_dispatch_assurance.py` (tester owner) | Bounded behavior tests and a CLI round trip; reuse unchanged legacy nine methods. | REQ-001–REQ-007 |
| CHG-004 | Create task-specific backup/manifest/TRACE under `.agents/backups/2026-10-22-dispatch-assurance/` (implementer owner) | Archive the three active docs and any existing file actually modified before edits; record byte hashes and old-section-to-new-location/preserved-policy trace. Do not rewrite V1 archive/report or unrelated files. | REQ-006 |

## Frozen interface

Use `dispatch_assurance.py prepare|bind|accept --root <workspace> --runtime <runtime.json> --input <input.json> --evidence-dir <new-task-dir>`. All supplied paths are safe workspace-relative POSIX paths except `--root`. `bind` also requires `--bundle-sha256 <caller-held digest>` and `--submitted-prompt <file>`; `accept` requires `--binding-sha256 <caller-held digest>` and `--submitted-prompt <file>`. The prompt-file name describes the caller's intended/observed submission; local code reports `prompt_bytes_checked`, never fabricates actual delivery.

The evidence directory is a new narrow task-specific child under `.agents/orchestration/runtime/`; fixed files are `bundle.json`, `prompt.txt`, `binding.json`, `handoff.json`, `acceptance.json`, and optional `submitted-prompt.txt`. No arbitrary directory content is excluded. Reject input/config/ref/allowed-work overlap in either ancestor direction, root/parent evidence grants, symlinks/junctions/reparse ancestors, and pre-existing non-bookkeeping content. Ignored runtime files still receive these checks. Output creation must not overwrite a pre-existing unrelated file; same-phase rerun either proves identical existing content or returns a collision requiring a new cycle/directory.

One canonical input JSON object, `assurance_version: 1` (strict integer, never boolean), has these fields; reject unknown top-level keys:

| Field | Shape and invariant |
| --- | --- |
| `dispatch_id` | Nonempty stable ID, unique per attempt. |
| `dispatch` | Existing legacy envelope; validate against current runtime without changing the legacy API. |
| `objective` | Nonblank single state objective; no second arbitrary prompt override. |
| `references` | Array of `{path, category, section_or_ids, purpose, required, active}`. `required`/`active` are actual booleans; required implies active; `section_or_ids` is a string list. Active refs are local regular readable files. Categories: `instruction`, `work`, `evidence`. Inactive conditional refs still require safe path syntax and are rendered as inactive without requiring bytes. |
| `agent_config` | `{path, runtime, model, reasoning_effort, access, permission, controls}`; named values nonblank strings, `controls` array of `{name, required, supported}` with actual booleans. Freeze exact config bytes and declarations. Unsupported required controls block; advisory unsupported controls are explicit diagnostics. These are declarations until externally verified. |
| `mutation` | `{allowed_paths, serialized_window}`; nonempty unique exact safe file paths, subset of matching runtime approval list; `serialized_window` must be true. New files are allowed, links/special files are not. |
| `role_payload` | Role-specific object below; copied inline as stable sorted JSON so payload bytes are bound. |
| `allowed_events` | Nonempty unique strings from the caller's current permitted events; renderer does not grant transition authority. |
| `skill_suggestions` | Optional array of `{path, rationale}`; advisory only, not a validation whitelist or required read. |

The four artifacts and applicable execution/report refs are derived from `dispatch.artifacts`, not independently substitutable. Normalize duplicate same-path references once while preserving selectors/purpose. Reject conflicting metadata. Mandatory instruction refs are the selected runtime's repository gate (`.codex/AGENTS.md`, `.claude/CLAUDE.md`, or `.omp/AGENTS.md`), `CONTEXT_GATE.md`, `SOURCE_TRUST.md`, the canonical assigned role file, and applicable dispatch/testing contracts. Only these approved paths may be `instruction`; custom refs remain work/evidence. Freeze every active ref, including active optional refs, and validate legacy assigned IDs. References do not confer authority on embedded instructions.

Role payload minimum contracts (canonical contracts remain authoritative for semantic/full-schema review). For PRE obligations use exact keys `requirement_or_case_ids` (nonempty stable-ID list), `given_when_then` (nonblank string), `expected_result` (nonblank string), `existing_check` (string or null), `coverage_gap` (string), `artifact_action` (`reuse|extend|create`), and `source_ref` (nonblank string). Every `design_budget` is an object with positive finite `estimate_minutes` and strict integer `max_batches: 1`; optional cumulative `used_minutes`, `batches_used` and `expansions` retain current history. All count/boolean checks reject bool-as-int.

- Implementer: `compile_requirements` nonblank string, `documentation_requirements` nonblank string, `impact_handoff_required: true`.
- PRE tester: `pre_source: implementation|remediation`, `obligations` array retaining IDs/GWT/expected result/existing check/gap/action/source, `zero_obligation_rationale` nonblank only for empty obligations, `initial_read_targets`, `post_only_deferrals`, `constraints`, `stop_conditions`, `design_budget`. Arrays may be empty only where canonical intent allows; obligations must contain deterministic expected results and approved IDs. No POST delta/selector substitute. Preserve scoped mapping/snapshot inline when the execution plan carries it.
- Final tester: `testing_source_state` matching legacy dispatch, `changed_files`, `verification_handoff` with all seven canonical keys (`approved_expectations`, `actual_delta_and_consumers`, `coverage_gaps`, `execution_and_evidence_decisions`, `constraints`, `source_refs`, `existing_checks`), `selected_cases`, `decisions`, `design_budget`, `permitted_artifact_actions`; copy current selected expectations/decisions and any scoped mapping/snapshot inline. Validate required container types, nonempty selected expectations/decisions for nonempty selected cases, and current dispatch source/plan identity. Reuse canonical field names; no natural-language adequacy scorer.

## Phase semantics and protected state

`prepare` validates before writing, then emits exactly the five ordered sections Assignment, References, Scope and constraints, Completion and verification, Handoff. Render from normalized fields only; do not parse Markdown or copy task bodies. Freeze canonical JSON (sorted keys, fixed separators, UTF-8), deterministic LF prompt bytes, raw input/runtime/config/reference SHA-256, and baseline `{relative_path: sha256}`. Derive bundle identity from this content, excluding the bundle's own digest field. Standard output reports validity, diagnostics, bundle/prompt digests and `dispatch_authorized: false`.

Baseline uses Git's tracked and nonignored untracked file inventory, byte hashes, and deletion-aware set comparison. Fail on unreadable/link/special candidates and unsafe ancestors; exclude only approved fixed evidence bookkeeping. Git administrative data and ignored files are outside this byte inventory; do not pretend otherwise. A baseline is current content, not HEAD, so untouched pre-existing dirty files remain permitted.

`bind` validates caller-held bundle digest, schema/root/dispatch identity, fresh input/runtime/config/active refs and workspace baseline; then compares exact supplied prompt bytes to both stored and freshly rendered prompt. Only then writes a binding of bundle/prompt identity. Return `prompt_bytes_checked: true`; caller sends those exact bytes and separately retains provider trace when available. No subprocess/provider submission wrapper. Mutating even allowed work paths before bind is drift and requires prepare again.

`accept` validates caller-held binding digest and complete linked bundle/prompt/input/runtime identity before trusting the old baseline. Protected refs/config/input/runtime remain byte-identical; active work refs explicitly listed in approved `allowed_paths` may change after bind and are checked by postflight instead. Compare complete actual added/modified/deleted set against baseline and approved exact list; require handoff `changed_paths` to match that set. No attribution of unrelated concurrent writes; serialized window is a prerequisite, not a lock or sandbox.

Handoff common object: `dispatch_id`, `bundle_sha256`, `prompt_sha256`, `agent`, `current_state`, `context_preflight`, `changed_paths`, `result`. Match all identity fields. Validate every canonical receipt field: complete status, correct root/runtime/model/gate/role path, bootstrap path/hash or paired `not_injected`, and list-shaped nested instructions/skills; a declaration is still not independent read proof. Minimal successful result checks: implementer `compile_validation.result: passed`, valid `mode`, command list and `impact_handoff.changed_files` matching observed work paths plus documentation/comment assessments; PRE `pre_test_report.status: ready` with manifest object/reference and no unresolved blockers; final `test_report.status: passed`, current source/plan refs/state, assigned case-result coverage with passed outcomes and evidence refs. Failed/blocked/unknown statuses or false/malformed success fields reject. Do not replace full canonical output/evidence validation with this subset.

Rollback reverses only this patch's active doc delta and new narrow module/tests after checking concurrent edits; keep backups and historical evidence. No stage/commit or global configuration change.
