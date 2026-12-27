# Result Contract (`result-contract/v1`)

Use the same payload and local check on OMP, Claude Code and Codex before declaring or accepting a result. Children do only their assigned state and propose events; the orchestrator keeps state, transition, guard and approval authority. The registry covers implementer and delegated-worker production plus core v6 preparation, PRE, final testing and return-only review. Other roles and states keep their existing handoffs.

## Declaration and rollout

A dispatch declares the contract by having a **dispatch record**. Every new orchestrated dispatch matching an `implementer.change` row declares it. The four other rows are mandatory only for core v6 delivery. Without a record the legacy handoff and acceptance apply; note in `metadata.additional_context.notes` that a workflow predating the contract stays legacy. A declared dispatch never falls back: refuse an invalid return under existing recovery policy, never re-read it as legacy.

| Record key | Rule |
|---|---|
| `result_contract` | `result-contract/v1` |
| `dispatch_id` | `^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$`; for `nested` the envelope's `delegation_id` |
| `invocation_kind` | `workflow`, `direct` or `nested` |
| `agent`, `variant` | dispatched role and registry variant |
| `allowed_events` | the state's allowed events; `[]` outside a workflow |
| `mutation_boundary` | `{ownership, write_intent, baseline_required}` per `DISPATCH_CONTRACT.md` |
| `workflow_id`, `current_state` | required for `workflow`, else forbidden |
| `parent {role, id}` | required for `nested`, else forbidden |
| `agent_config {runtime, model, repository_root}` | optional; compared with the receipt |
| `assurance {bundle_sha256, prompt_sha256}` | only for an assured dispatch |

The record is a separate file; it changes neither `validate_subagent_dispatch.py` nor the assurance input.

## Producer discovery (read-only)

`python .agents/scripts/check_result_contract.py --root . --dispatch <dispatch-record> --describe-dispatch` derives exact identity, required/forbidden fields, allowed events, schemas and a factual-field template. The template holds symbolic markers: it is not a result, fills no facts, grants no acceptance and does not show that the fresh core transport applies. Use complete envelopes unless that transport was explicitly selected. Do not copy payload schemas into role guides.

## Envelope

Flat top-level fields, no others (`envelope.schema.json`, `additionalProperties: false`), a superset of the `handoff.json` that `dispatch_assurance.py accept` reads. Children echo identity verbatim and never invent it. Only [fresh core finalization](#normalized-return-projection) may derive omitted identity; direct, nested, assured, legacy and separately indexed results need the complete original envelope.

| Field | Rule |
|---|---|
| `result_contract`, `variant`, `invocation_kind`, `dispatch_id` | required; equal the dispatch record |
| `agent`, `executor_agent` | required; both the dispatched agent (`worker` in both for a delegated worker) |
| `workflow_id`, `current_state` | required for `workflow`, else forbidden |
| `parent {role, id}` | required for `nested`, else forbidden |
| `bundle_sha256`, `prompt_sha256` | required when the record has `assurance`, else forbidden |
| `status`, `proposed_event` | per registry row |
| `context_preflight` | required; the ten keys of `CONTEXT_GATE.md`, both list fields as arrays |
| `changed_paths` | required array of workspace-relative POSIX paths |
| `gaps` | required array of `{detail, blocking}`; may be empty |
| `result` | required object, validated by the variant schema |

## Registry and variants

`result-contract/registry.json` resolves a dispatch to exactly one row by `(variant, agent, invocation_kind, current_state, parent role)`, or refuses it. The schemas may use only the validator keyword subset that `validate_runtime_state.py` supports; there is no `oneOf` and no third-party library.

| `variant` | `agent` / `invocation_kind` / `current_state` | `status` | `proposed_event` |
|---|---|---|---|
| `implementer.change` | `implementer` / `workflow` / `IMPLEMENTATION`, `REMEDIATION` | forbidden | required |
| `implementer.change` | `worker` / `workflow` / `IMPLEMENTATION`, `REMEDIATION` | `completed`, `needs_escalation`, `blocked` | forbidden |
| `implementer.change` | `worker` / `direct`, or `nested` with `parent.role: implementer` | same | forbidden |
| `implementer.prepare` | `implementer` / `workflow` / `PREPARE_CODEBASE` | forbidden | required |
| `tester.pre` | `tester` / `workflow` / `PRE_IMPLEMENT_TESTING` | forbidden | required |
| `tester.verify` | `tester` / `workflow` / `TESTING` | forbidden | required |
| `reviewer.review` | `code_reviewer` / `workflow` / `CODE_REVIEW` | forbidden | required |

Only `implementer.change` rows have the impact projection. `result` content:

- `implementer.change`: `compile_validation {commands, result: passed | failed | blocked, mode: executed | reused}`, `impact_handoff` (the seven array keys of `implementer.md`; optional `structural_completeness: complete | partial | unknown` and `unknowns`), `documentation_updates` and `comment_coverage`. Other role keys are allowed unchecked. `blocked` or `needs_escalation` is schema-valid.
- `implementer.prepare`: `codebase_preparation_manifest_ref` and executed-only `compile_validation`; success needs the manifest ref and a passed compile with commands.
- `tester.pre`: `pre_test_report {status, cycle_token, report_ref, manifest_ref}`; `baseline_ready` needs ready status and both canonical refs.
- `tester.verify`: `test_report {status, cycle_token, report_ref}`; `tests_passed` needs passed status and the canonical report ref.
- `reviewer.review`: `review_summary {assessment}`, `review_findings` with canonical fields and stable id, and `documentation_comment_findings`. The return-only reviewer writes no report; the orchestrator persists the handoff. `review_accepted` needs a nonblocking assessment and no Critical/High finding; `findings_found` needs findings.

A failure may have null artifact refs only with a consistent outcome; never report success with a blocking gap. These projections replace neither canonical artifacts nor guards. The core matches refs with runtime slots and the tester token with `execution.dispatch_return.cycle_token`; the orchestrator still validates report contents, actual delivery and evidence, manifest and compile, findings and transition predicates.

## Transport

One JSON object, either a whole JSON file or the only block between `RESULT_CONTRACT_BEGIN` and `RESULT_CONTRACT_END`, each alone on a line, with any prose around it. Both transports give byte-identical check output.

## Acceptance check

```text
python .agents/scripts/check_result_contract.py --root <root> --dispatch <record> --result <file> \
  [--boundary-evidence <file>] [--output <file>] [--emit-impact-handoff <file>]
python .agents/scripts/check_result_contract.py --root <root> --validate-registry
```

Paths are relative to `--root` and stay inside it. The check reads only named inputs, registry and schemas. It runs no Git, subprocess or workspace scan, never writes runtime state and writes only the files named by `--output` and `--emit-impact-handoff`. `--validate-registry` checks that every row names an existing schema and a canonical role and that no two rows match one dispatch. The output has no aggregate `valid` or `accepted` key:

- `schema {outcome: valid | invalid, errors[] {code, path, message}}`
- `dispatch_boundary {outcome: verified | not_verified | violated, reasons[]}`, evaluated only for a schema-valid payload, else `not_verified` with `schema_invalid`
- `transition {outcome, proposed_event, in_allowed_events}`, with outcome always `not_evaluated`
- `result_contract`, `dispatch_id`, `variant`, `context_preflight {receipt, gate_performed}` and `transition_authorized`, always `false`

| Exit | Meaning |
|---|---|
| 0 | schema valid and boundary verified; never a transition permission |
| 1 | schema invalid, or `--validate-registry` found an inconsistency |
| 3 | schema valid, boundary `not_verified` or `violated` |
| 2 | refusal `{"refused": true, "errors": [...]}`; nothing is written |

- Schema errors: `payload_not_found`, `payload_ambiguous` (two blocks), `payload_not_object`, `contract_marker_missing`, `contract_version_mismatch`, `variant_mismatch`, `schema_violation`, `identity_field_missing`, `identity_field_forbidden`, `status_not_allowed`, `proposed_event_missing`, `proposed_event_forbidden`, `executor_agent_mismatch`, `impact_changed_files_mismatch`, `stage_result_inconsistent`.
- Boundary reasons: `schema_invalid` when the payload is not schema-valid. [Dispatch boundary](#dispatch-boundary) gives the other codes with their conditions.
- Refusals: `input_unreadable`, `dispatch_record_invalid`, `variant_not_registered`, `registry_invalid`.

### Project knowledge result check

For definition 6 delivery publish ordinary artifact slots, close the tester stage where applicable, then submit [`finalize-return`](./RUNTIME_CONTRACT.md#core-return-finalization) with exact evidence pointers. This is the only acceptance path for a core return, reviews included. Evidence written before its state CAS is not a result. A valid failure stays a failure.

For v1 delivery instances, after accepting each implementer or delegated-worker production result, run `python .agents/scripts/check_knowledge_targets.py result --root . --implementation-plan <path> --baseline <dispatch-baseline>` with that dispatch's own baseline in the project knowledge format, remediation included. Nonzero stops further work on that scope until plan revision and user approval; unusable input or evidence is a blocker, not a pass. Keep reported deviations for the final report.

## Dispatch boundary

- **Identity** fields, both digests when assured, equal the record, else `violated`: `identity_mismatch`.
- **Receipt:** a valid receipt or exit 0 never proves the gate ran. Each of these conditions is `not_verified` with its code:
  - `receipt_incomplete`: `context_preflight.status` is not `complete`.
  - `receipt_mismatch`: `repository_root` or `runtime` differs from `agent_config` when it is present, or `role_instruction` is not `.agents/agent_instructions/<agent>.md`.
  - `gate_path_unresolvable`: `authoritative_gate` is neither `not_found` nor the workspace-relative path of a safe existing regular workspace file.
- **Receipt limits:** the model comparison is informational without independent context observation. `gate_paths_read` and ordinals stay `unverified_claim`; only a trusted native observation makes `gate_performed` `evidenced`.
- **Boundary evidence** is written by the orchestrator; the child's claims are not evidence. Supply the fields of the required method. `gate_paths_read` is optional. `actual_changed_paths` and `out_of_scope_paths` contain workspace-relative POSIX strings; a non-string element in either makes the evidence unusable (`not_verified`: `boundary_evidence_missing`):

```json
{ "dispatch_id": "<id>", "method": "tool_history | isolation | baseline_comparison",
  "mutation_observed": false,
  "isolation": { "tool": "<name>", "path_scope": "<path>" },
  "baseline_ref": "<path>", "actual_changed_paths": [], "out_of_scope_paths": [],
  "gate_paths_read": [] }
```

| `write_intent` / `baseline_required` | Method | `verified` when | Otherwise |
|---|---|---|---|
| `none` / `false` | `tool_history` | `mutation_observed` false and `changed_paths` empty | `violated`: `mutation_conflicts_with_write_intent_none` |
| `support_artifacts` / `false` | `isolation` | nonempty `isolation.tool` and `path_scope`; `changed_paths` may be nonempty | `not_verified`: `isolation_evidence_missing` |
| any / `true` | `baseline_comparison` | `changed_paths` equals `actual_changed_paths` as sets and `out_of_scope_paths` is empty | `violated`: `changed_paths_mismatch` or `out_of_scope_paths` |

Evidence that cannot be used is `not_verified`, never `violated`: no usable evidence gives `boundary_evidence_missing`, another `dispatch_id` gives `boundary_evidence_dispatch_mismatch` and another method gives `boundary_evidence_method_mismatch`. A record matching no row is refused as `dispatch_record_invalid`.

## Persistence

Write the dispatch record before the dispatch. After the return write the verbatim result and boundary evidence, run the check with `--output`, and, except for core returns that finalization indexes, publish one index entry to `metadata.raw_context.agent_outputs`. Files under `.agents/orchestration/runtime/<workflow_id>-evidence/results/`: `<dispatch_id>.dispatch.json`, `.result.json` (`.result.txt` for a marker block), `.boundary.json`, `.acceptance.json`.

```json
{ "result_contract": "result-contract/v1", "dispatch_id": "<id>", "agent": "<agent>",
  "variant": "<variant>", "result_ref": "<path>", "acceptance_ref": "<path>" }
```

All six keys are nonempty strings. Entries without `result_contract` are legacy unless they match another kind in [`RUNTIME_CONTRACT.md`](./RUNTIME_CONTRACT.md#metadata-contract).

For an assured dispatch also write the payload object, not the verbatim text, as `handoff.json` in the assurance directory; its success gates and digest bindings still apply. DIRECT runs have no persistence obligation, and a nested result belongs to its parent's handoff. Pruning keeps files that runtime state references; the dispatch record and boundary evidence are candidates once the workflow is terminal.

## Builder path

`check_result_contract.py --dispatch <record> --result <raw-payload> --build-envelope` is a read-only candidate constructor. It fills omitted deterministic identity, rejects conflicting or forbidden identity, missing facts and unknown fields, and returns the candidate with input hashes, boundary `not_verified` and `transition_authorized: false`. Exit 0 means a schema-valid candidate only. Never use it in place of the raw return, as an accepted transport, or with checker output/evidence flags.

`--emit-impact-handoff <file>` writes `result.impact_handoff` unchanged, only on exit 0 and an impact-projection row; `changed_files` must equal `changed_paths` as sets. Pass it to `build_test_execution_plan.py --impact-handoff`. The orchestrator may lower `structural_completeness` (missing means not `complete`) and add `unknowns`, never raise or remove.

### Normalized return projection

- For core finalization of `implementer.prepare`, `implementer.change`, `tester.pre`, `tester.verify` or `reviewer.review`, the core may derive omitted deterministic identity from its exact pinned dispatch after claim and terminal-lifecycle verification. All facts stay mandatory: context receipt, proposed event, changed paths, gaps, result and compile/test claims. Other transports and variants stay strict.
- The projection grants no transition authority. The checker, stage validation, fences and state CAS still govern. Never replace raw evidence with normalized bytes. An eligible schema-valid normalized return is not schema-invalid solely because the standalone checker rejects omitted identity.
- Only when something was normalized, the resolution stores `normalized_return` with shape `knowledge-normalized-return/v3`, including the exact ordinary input snapshots and applicable compile snapshot. Committed transitions, unit closure and historical audit re-derive the envelope from retained bytes without the current registry and compare raw, acceptance, ordinary and envelope evidence. `committed_payload(..., historical=True)` returns `(envelope, [])`; a forged resolution raises `CheckError`.
- Successful preparation may give `result.compile_validation_ref` as exact `{ref, sha256}` instead of inline `compile_validation`. It must equal the canonical compile artifact chosen by the approved manifest and prove a passed, executed compile. Both forms together or a missing, foreign or mismatched pointer is refused; an inline return needs exact compile equality. The projection verifies the compile snapshot against the receipt and retained manifest. Only core finalization resolves the ref.
- Finalization takes `boundary`, `return`, `ordinary_evidence` and, when required, `review_report`. Caller-supplied `acceptance` and `context_observation` are not accepted. Correct invalid manifest or compile evidence only under the existing claim and write authority before acceptance. Never rewrite a historical return.
- For a missing or unacceptable return while its claim is held, main prepares the same work under a new dispatch ID, stores the new boundary and claim record, and submits `claim` with `{boundary,claim}` directly. No arm, terminal or non-delivery step is required. [Replacement](./RUNTIME_RECOVERY_CORRECTION.md#shared-retirement) closes the old attempt as `not_delivered`, or `not_started` only for the exact claim's vetoed native chain, without a return, acceptance or delivery receipt. An integrated attempt keeps its Git receipt, OID and bytes; an unintegrated snapshot is rejected, not imported. Missing delivery alone creates no [integration debt](./RUNTIME_RECOVERY_CORRECTION.md#integration-debt-and-remediation), pass or unit closure. The old child may still run; inspect its workspace and `git diff`.
- A veto closes itself without a return or attempt charge. Optional `non-delivery` takes `attempt_id` and `reason_ref` without a terminal. Late callbacks write nothing. Repeat an unclaimed arm only for the same work with fresh evidence; an open attempt with a terminal needs `reconcile-snapshot` before finalization; an already `integrated/no_delta` reviewer finalizes directly. A legal BLOCKED decision may still cite the latest exact `not_started` or `not_delivered` through `recovery_resolution`, reviews included. Use user-consented `cancel` when no continuation is legal.
- [Ceiling warnings](./RUNTIME_CONTRACT.md#ceiling-warnings) belong to operation results, not the child's return or acceptance evidence. Main relays a new warning verbatim with the affected work and continues without waiting. Re-reading the same attempt does not repeat it. Warnings never replace real testing or review.
- A [successor correction](./RUNTIME_RECOVERY_CORRECTION.md#successor-correction), non-delivery or maintenance action never rewrites accepted evidence, manufactures delivery or launches work. See [capture procedure](../../domain/harness/result-contract-evidence.md#entry-points).
