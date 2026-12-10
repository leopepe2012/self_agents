# Result Contract (`result-contract/v1`)

The single normative text for a child result that is machine-addressable, tied to its real dispatch and checked locally before the orchestrator acts on it. It is independent of the runtime's transport: the same payload and the same check apply on OMP, Claude Code and Codex. Load it when declaring or accepting a `result-contract/v1` result.

The contract adds no workflow state, transition, guard or approval rule. The orchestrator keeps workflow state, transitions and approvals; a child performs only its assigned state and proposes an event. Block A registers one variant, `implementer.change`, for the `implementer` and for a delegated `worker` production dispatch. Four additional delivery-stage variants are registered for the staged default v6 candidate (preparation, PRE, final testing and return-only review). Existing v5 rollout and all other roles/states retain their existing handoffs.

## Declaration and rollout

A dispatch declares the contract by having a **dispatch record**. From landing, a new orchestrated dispatch matching an original `implementer.change` row declares `result-contract/v1`; the four additional rows are mandatory only for core v6 delivery dispatches (currently staged), not an implicit v5 rollout; a workflow instance that began before landing keeps legacy results. No record means legacy: the existing role handoff and the existing acceptance rules apply unchanged. A declared dispatch never falls back: an invalid return is refused under the existing recovery policy, never re-read as legacy. Fresh claim-bound core finalization may construct the complete envelope from deterministic dispatch identity and an explicitly supported factual reference as described below; other transports require the complete original envelope.

Dispatch record keys:

| Key | Rule |
|---|---|
| `result_contract` | `result-contract/v1` |
| `dispatch_id` | `^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$`; for `nested` it is the nested envelope's `delegation_id` |
| `invocation_kind` | `workflow`, `direct` or `nested` |
| `agent`, `variant` | the dispatched role and the registry variant |
| `allowed_events` | the state's allowed events; `[]` outside a workflow |
| `mutation_boundary` | `{ownership, write_intent, baseline_required}` as in `DISPATCH_CONTRACT.md` |
| `workflow_id`, `current_state` | required when `workflow`; forbidden otherwise |
| `parent {role, id}` | required when `nested`; forbidden otherwise |
| `agent_config {runtime, model, repository_root}` | optional; the receipt is compared with it |
| `assurance {bundle_sha256, prompt_sha256}` | optional; present only for an assured dispatch |

The record is a separate file, so neither `validate_subagent_dispatch.py` nor the assurance input changes. For an instance that began before this contract landed, the orchestrator records in `metadata.additional_context.notes` that its remaining dispatches stay legacy.

## Producer discovery (read-only)

Use `python .agents/scripts/check_result_contract.py --root . --dispatch <dispatch-record> --describe-dispatch` when constructing a declared result. It derives exact identity, required/forbidden fields, allowed events, canonical envelope/result schemas and a required factual-field template from the existing registry and schemas. The template contains symbolic actual-value/array markers, not a result to submit. It never asserts that the fresh core transport is eligible, fills facts or grants acceptance; use complete envelopes unless that transport has explicitly been selected. The same checker remains authoritative. Do not copy a second payload schema into role guides.

## Envelope

Flat top-level fields of the complete envelope, a superset of the `handoff.json` shape that `dispatch_assurance.py accept` reads. `envelope.schema.json` sets `additionalProperties: false`. Required deterministic fields in this table are required in the canonical envelope; only the fresh core-finalization path below may derive omitted identity from pinned evidence. Direct, nested, assurance acceptance, legacy and separate indexing retain the complete original transport.

| Field | Rule |
|---|---|
| `result_contract` | Required. Exactly `result-contract/v1`. |
| `variant` | Required. Equals the dispatch record's `variant`. |
| `invocation_kind`, `dispatch_id` | Required. Echo the dispatch record. |
| `agent`, `executor_agent` | Required. Both equal the dispatched agent; a delegated worker returns `worker` in both. |
| `workflow_id`, `current_state` | Required when `workflow`; forbidden otherwise. |
| `parent {role, id}` | Required when `nested`; forbidden otherwise. |
| `bundle_sha256`, `prompt_sha256` | Required when the dispatch record has `assurance`; forbidden otherwise. |
| `status` | Per registry row. |
| `proposed_event` | Per registry row. |
| `context_preflight` | Required. The ten keys of `CONTEXT_GATE.md`; the two list fields are arrays. |
| `changed_paths` | Required array of workspace-relative POSIX paths. |
| `gaps` | Required array of `{detail, blocking}`; may be empty. |
| `result` | Required object, validated by the variant schema. |

A child echoes identity from the dispatch verbatim and never invents it. Presence rules that depend on `invocation_kind`, assurance or the registry row cannot be expressed in the schema keyword subset, so the check enforces them (`identity_field_missing`, `identity_field_forbidden`).

## Registry and variants

`result-contract/registry.json` holds `rows`. A dispatch resolves to exactly one row, by `(variant, agent, invocation_kind, current_state, parent role)`, or is refused. The validator keyword subset is the one `validate_runtime_state.py` supports; there is no `oneOf` and no third-party library.

| `variant` | `agent` | `invocation_kind` | `current_state` | `status` | `proposed_event` | impact projection |
|---|---|---|---|---|---|---|
| `implementer.change` | `implementer` | `workflow` | `IMPLEMENTATION`, `REMEDIATION` | forbidden | required | yes |
| `implementer.change` | `worker` | `workflow` | `IMPLEMENTATION`, `REMEDIATION` | `completed`, `needs_escalation`, `blocked` | forbidden | yes |
| `implementer.change` | `worker` | `direct` | — | same | forbidden | yes |
| `implementer.change` | `worker` | `nested`, `parent.role: implementer` | — | same | forbidden | yes |
| `implementer.prepare` | `implementer` | `workflow` | `PREPARE_CODEBASE` | forbidden | required | no |
| `tester.pre` | `tester` | `workflow` | `PRE_IMPLEMENT_TESTING` | forbidden | required | no |
| `tester.verify` | `tester` | `workflow` | `TESTING` | forbidden | required | no |
| `reviewer.review` | `code_reviewer` | `workflow` | `CODE_REVIEW` | forbidden | required | no |

Where a role has no status vocabulary (`implementer`), `status` is forbidden and the outcome is carried by `result.compile_validation.result` and `proposed_event`. A `blocked` or `needs_escalation` result is schema-valid. Violations are `status_not_allowed`, `proposed_event_missing` and `proposed_event_forbidden`; `executor_agent_mismatch` applies when `executor_agent` differs from the dispatched agent.

`implementer-change.schema.json` describes `result`: required `compile_validation {commands, result: passed | failed | blocked, mode: executed | reused}`, `impact_handoff` (the seven array keys of `implementer.md`; optional `structural_completeness: complete | partial | unknown` and `unknowns`), `documentation_updates` and `comment_coverage`. Other keys the role already returns stay allowed and unconstrained. There is no worker-specific schema.

For the additional core v6 delivery rows, reuse the existing envelope and role-specific authoritative report/acceptance rules:
- `implementer.prepare`: `result.codebase_preparation_manifest_ref` and `compile_validation` (executed only); success requires manifest ref and passed compile with commands.
- `tester.pre`: `result.pre_test_report {status, cycle_token, report_ref, manifest_ref}`; `baseline_ready` requires ready status and both canonical report/manifest refs.
- `tester.verify`: `result.test_report {status, cycle_token, report_ref}`; `tests_passed` requires passed status and canonical report ref.
- `reviewer.review`: `result.review_summary {assessment}`, `review_findings` with the canonical finding fields (including stable id), and `documentation_comment_findings`. Return-only reviewer does not write the report; orchestrator persists actual handoff. `review_accepted` requires nonblocking assessment and no Critical/High findings; `findings_found` requires findings.
A failure may lack artifact references (null); it is schema-valid only with consistent outcome. No success with a blocking gap. These are result projections, not replacement schemas for canonical preparation/test/review artifacts or ordinary guard validation. Core checks supplied artifact references against current runtime slots and tester cycle token against `execution.dispatch_return.cycle_token`. Orchestrator must still validate canonical report contents, actual delivery/evidence, preparation manifest/compile, review findings and independent transition predicates. `stage_result_inconsistent` is a schema error. No transition authorization. New rows do not change the v5 declaration policy.

## Transport

The payload is one JSON object, either a whole JSON file or the only block between `RESULT_CONTRACT_BEGIN` and `RESULT_CONTRACT_END`, each alone on a line, with any prose around it. Both transports give byte-identical check output. No block is `payload_not_found`; two blocks are `payload_ambiguous`; a non-object is `payload_not_object`.

## Acceptance check

```text
python .agents/scripts/check_result_contract.py --root <root> --dispatch <record> --result <file> \
  [--boundary-evidence <file>] [--output <file>] [--emit-impact-handoff <file>]
python .agents/scripts/check_result_contract.py --root <root> --validate-registry
```

Paths are relative to `--root` and must stay inside it. The check reads only the named inputs, the registry and schemas, and tests that the receipt's `authoritative_gate` exists. It runs no Git command, no subprocess and no workspace scan, and never writes runtime state.

It reports three separate outcomes and no aggregate flag (the output has no key named `valid` or `accepted`):

- `schema {outcome: valid | invalid, errors[] {code, path, message}}`
- `dispatch_boundary {outcome: verified | not_verified | violated, reasons[]}`, evaluated only for a schema-valid payload; otherwise `not_verified` with `schema_invalid`.
- `transition {outcome, proposed_event, in_allowed_events}`: `outcome` is always `not_evaluated`; the check reports only membership of `proposed_event` in `allowed_events`. Guard evaluation stays with the orchestrator.

The output also carries `result_contract`, `dispatch_id`, `variant`, `context_preflight {receipt, gate_performed}` and `transition_authorized`, always `false`.

| Exit | Meaning |
|---|---|
| 0 | `schema.outcome: valid` and `dispatch_boundary.outcome: verified`. Never a transition permission. |
| 1 | `schema.outcome: invalid`; or `--validate-registry` found an inconsistency. |
| 3 | `schema.outcome: valid` and `dispatch_boundary.outcome` is `not_verified` or `violated`. |
| 2 | Refusal: `{"refused": true, "errors": [...]}`; nothing is written. |

Codes:

- Schema errors: `payload_not_found`, `payload_ambiguous`, `payload_not_object`, `contract_marker_missing`, `contract_version_mismatch`, `variant_mismatch`, `schema_violation`, `identity_field_missing`, `identity_field_forbidden`, `status_not_allowed`, `proposed_event_missing`, `proposed_event_forbidden`, `executor_agent_mismatch`, `impact_changed_files_mismatch`.
- Boundary reasons: `schema_invalid`, `identity_mismatch`, `receipt_incomplete`, `receipt_mismatch`, `gate_path_unresolvable`, `boundary_evidence_missing`, `boundary_evidence_dispatch_mismatch`, `boundary_evidence_method_mismatch`, `mutation_conflicts_with_write_intent_none`, `isolation_evidence_missing`, `changed_paths_mismatch`, `out_of_scope_paths`.
- Refusals: `input_unreadable`, `dispatch_record_invalid`, `variant_not_registered`, `registry_invalid`.

`--validate-registry` checks that every row names an existing schema and a canonical role and that no two rows match the same dispatch.

### Project knowledge result check

For definition 6 delivery, publish ordinary artifact slots (and close tester stage where applicable), then use [core finalization](./RUNTIME_CONTRACT.md#default-v6-core-lifecycle) via `activation-publish --publish-operation finalize-return` with exact evidence pointers. Do not separately index a new core return; low-level resolve/commit remain compatibility/debug paths. Failure or uncertainty retains the boundary until verified recovery. The remaining v1/pilot procedures are pinned-v5 only.

For v1 instances of `wf_feature_development`, `wf_bug_resolving`, and `wf_quick_update`, after accepting each `implementer.change` result or legacy implementer or delegated-worker production result, run `python .agents/scripts/check_knowledge_targets.py result --root . --implementation-plan <path> --baseline <dispatch-baseline>`. Use that dispatch's own baseline, including for remediation. Exit 0 permits normal routing; a nonzero exit stops acceptance of further work on that scope and requires plan revision and user approval before continuing. Unusable input or evidence is a blocker, not a pass. Keep reported deviations for the final report. The result schema and `documentation_updates` are unchanged; the checker derives deviations from the verified delta instead.

The dispatch baseline must use the [project knowledge baseline format](./RUNTIME_CONTRACT.md#project-knowledge-checkpoints).

For an explicitly enrolled v2 pilot, use the [runtime adapter](./RUNTIME_CONTRACT.md#project-knowledge-v2-runtime-pilot) to apply the [intent/reconcile protocol](./RUNTIME_CONTRACT.md#project-knowledge-v2-enforcement-rehearsal-inactive) to each verified mutating return, including preparation and tester writes. Retain dispatch baseline and receipt identity; pending is phase-specific, never a final pass. V1 instances retain their existing routing; do not substitute v1 checks inside a pilot.

## Dispatch boundary

**Identity.** Result identity fields equal the dispatch record, including both digests when assured; a difference is `violated`: `identity_mismatch`.

**Receipt.** A schema-valid receipt is not proof that the gate ran, and exit 0 is not proof either.

- `context_preflight.status` other than `complete` is `not_verified`: `receipt_incomplete`.
- `repository_root` and `runtime` equal the dispatch `agent_config` when present, and `role_instruction` equals `.agents/agent_instructions/<agent>.md`; a difference is `not_verified`: `receipt_mismatch`. Without independent context observation the configured model comparison remains informational.
- `authoritative_gate` is `not_found` or a safe workspace-relative existing regular file; otherwise `not_verified`: `gate_path_unresolvable`.
- `gate_paths_read` and caller/child ordinals never prove execution: they remain `unverified_claim`/`not_verified`. Only a trusted native context observation can make `context_preflight.gate_performed` `evidenced`.

**Boundary evidence.** The orchestrator, as boundary owner, writes the evidence; the check only reads it and does not treat the child's claims as evidence.

```json
{ "dispatch_id": "<id>", "method": "tool_history | isolation | baseline_comparison",
  "mutation_observed": false,
  "isolation": { "tool": "<name>", "path_scope": "<path>" },
  "baseline_ref": "<path>", "actual_changed_paths": [], "out_of_scope_paths": [],
  "gate_paths_read": [] }
```

Only the fields of the required method are needed; `gate_paths_read` is optional. Evidence path lists (`actual_changed_paths`, `out_of_scope_paths`) hold workspace-relative POSIX path strings; a list with a non-string element is unusable evidence (`boundary_evidence_missing`).

| Dispatch `write_intent` / `baseline_required` | Required method | `verified` when | Otherwise |
|---|---|---|---|
| `none` / `false` | `tool_history` | `mutation_observed` is `false` and `changed_paths` is empty | `violated`: `mutation_conflicts_with_write_intent_none` |
| `support_artifacts` / `false` | `isolation` | `isolation.tool` and `isolation.path_scope` are nonempty; `changed_paths` may be nonempty | `not_verified`: `isolation_evidence_missing` |
| any / `true` | `baseline_comparison` | `changed_paths` and `actual_changed_paths` are equal as sets and `out_of_scope_paths` is empty | `violated`: `changed_paths_mismatch` or `out_of_scope_paths` |

Evidence that cannot be used is `not_verified`, never `violated`: no evidence gives `boundary_evidence_missing`, a different `dispatch_id` gives `boundary_evidence_dispatch_mismatch`, and a method other than the required one gives `boundary_evidence_method_mismatch`. A dispatch record whose `write_intent` and `baseline_required` match no row above is refused as `dispatch_record_invalid`.

## Persistence

Before a declared dispatch the orchestrator writes the dispatch record. After the return it writes the verbatim result, the boundary evidence, runs the check with `--output`, and publishes one index entry to `metadata.raw_context.agent_outputs`. For pinned B2 core dispatches this is the dedicated protected indexing operation below, not an ordinary append. Files live under `.agents/orchestration/runtime/<workflow_id>-evidence/results/`:

`<dispatch_id>.dispatch.json`, `.result.json` (or `.result.txt` for a marker block), `.boundary.json`, `.acceptance.json`.

```json
{ "result_contract": "result-contract/v1", "dispatch_id": "<id>", "agent": "<agent>",
  "variant": "<variant>", "result_ref": "<path>", "acceptance_ref": "<path>" }
```

An `agent_outputs` item is a string or an object. An object is a new-contract entry only when it carries `result_contract`; `validate_runtime_state.py` then requires the value `result-contract/v1` and non-empty strings for the other five keys. Entries without the key are legacy and unchecked unless they match another explicitly defined kind in [`RUNTIME_CONTRACT.md`](./RUNTIME_CONTRACT.md#metadata-contract). There is no version change.

For an assured dispatch the orchestrator also writes the payload object (the JSON file content, or the content of the single marker block) as `handoff.json` in the assurance evidence directory, not the verbatim text; `dispatch_assurance.py` stays unchanged and its success gates and digest bindings stay in force. DIRECT runs have no persistence obligation, and a nested child's result belongs to its parent's handoff. The check writes only the files named by `--output` and `--emit-impact-handoff`.

`prune_runtime_artifacts.py` keeps files that runtime state references, directly or through a referenced JSON file. The index entry references `result_ref` and `acceptance_ref`; the dispatch record and boundary evidence are not referenced and are pruning candidates once the workflow is terminal.

## Builder path

`check_result_contract.py --dispatch <record> --result <raw-payload> --build-envelope` is a read-only candidate constructor. It derives contract, variant, invocation, dispatch, agent/executor, workflow/state or parent, and applicable assurance identity from the named dispatch. Omitted deterministic fields are filled; conflicting or forbidden supplied identities, missing factual fields and unknown envelope fields are rejected. It returns the candidate only after the existing schema checks, with exact input byte hashes, `dispatch_boundary.outcome: not_verified` and `transition_authorized: false`. It does not write any file, verify a native claim, manufacture context/compile/test facts, or authorize publication; do not use the candidate in place of the original raw return. This first builder slice is not a new accepted transport. The ordinary CLI checker and standalone indexing still require all existing mandatory fields in the original return. Only the explicitly supported fresh core-finalization lanes below accept deterministic identity omission. Exit 0 here means schema-valid candidate only, not verified dispatch boundary. Do not combine this mode with checker outputs or evidence flags.


With `--emit-impact-handoff <file>` the check writes `result.impact_handoff` unchanged, only on exit 0 and only for a row with impact projection. It adds, removes and defaults nothing, so a missing `structural_completeness` stays missing and the builder treats it as not `complete`. The orchestrator passes the file to `build_test_execution_plan.py --impact-handoff`; it may lower `structural_completeness` and add `unknowns` from its own assessment, never raise or remove. The check also requires `result.impact_handoff.changed_files` to equal `changed_paths` as sets (`impact_changed_files_mismatch`), as `dispatch_assurance.py` does.

### Staged B2 protected indexing

For pinned `knowledge-core/b2-v1`, `activation-publish --publish-operation index-result` consumes the exact `return`, `acceptance`, and `ordinary_evidence` pointers after native terminal and tester close (when a report is delivered). It reuses the existing checker and retains raw candidate, checker and boundary-evidence bytes. The added `candidate` pointer references the immutable record; superseded and committed records retain their own snapshots and do not require the old ordinary raw/checker/boundary aliases to remain live. Committed resolutions retain original pointer identities for provenance; historical readers resolve only exact path-and-digest pairs to verified retained copies, including ordinary decision evidence. Missing or tampered retained bytes fail closed even when the original alias exists. Live provisional eligibility and commit still verify original bytes. Committed tester receipts pin the entire selected delivery dependency projection. A matching candidate is idempotent; conflicting candidates require controlled supersession. Ordinary publication cannot append, delete or replace the protected result index. Non-core context records retain their existing semantics. Index entries express provisional eligibility only; transitions depend on committed resolution. Unprofiled/B1 records retain their legacy interpretation. Fresh B2 profile enrollment remains disabled.

### Versioned finalization projection

Fresh protected B2-family `finalize-return` retains `knowledge-normalized-return/v1` inside `knowledge-core-finalization-journal/v2`, derived from the pinned dispatch and immutable candidate raw snapshot, bound to the exact persisted claim. The original return, acceptance, ordinary evidence, candidate and factual payload remain unchanged. The existing checker, stage validation, lifecycle fences, journal replay and state CAS still govern eligibility; the projection grants no independent transition authority. Historical verification reconstructs the versioned projection from retained evidence without applying the current registry. Prepared v1 journals and previously indexed reconciliation retain their original encoding; complete non-protected envelopes retain v1, while the explicitly supported fresh normalization paths below use v4. For fresh protected B2-family finalization of PREPARE_CODEBASE (`implementer.prepare`), IMPLEMENTATION/REMEDIATION (`implementer.change`), PRE_IMPLEMENT_TESTING (`tester.pre`), TESTING (`tester.verify`) or CODE_REVIEW (`reviewer.review`), without caller-supplied acceptance or a previously prepared v1 journal, the core can derive omitted deterministic identity from its exact pinned dispatch after claim and terminal-lifecycle verification. All facts, including context receipt, proposed event, changed paths, gaps, result and compile/test claims, remain mandatory per existing schemas and guards. The same fresh core lanes in default unprofiled, B1 and Harness-v1 may omit deterministic identity or use the explicit preparation compile reference: journal v4 retains all three exact ordinary input snapshots and a versioned projection without adding a protected candidate or changing profile/index shape. Complete original envelopes keep v1. Harness-v1 still requires exact native context observation; settled correction lineage and existing prepared/indexed reconciliation remain on their strict original path. Standalone indexing, indexed reconciliation and unsupported variants remain strict. The rejection path must not classify a schema-valid normalized fresh return as schema-invalid solely because the legacy checker rejects omitted identity; use finalization or retain the exact boundary for evidence review. Committed transitions, unit closure and historical audit use the verified versioned projection; legacy records still read original raw payloads. Do not replace raw evidence with normalized bytes.

Successful fresh core preparation may report `result.compile_validation_ref` as an exact `{ref, sha256}` pointer instead of inline `result.compile_validation`. The pointer must equal the canonical compile artifact selected by the approved manifest; compile facts are read from those bytes and validated as the same strict factual schema. Supplying both forms, missing/foreign/mismatched pointers, non-passed or non-executed evidence is refused. Protected journal v3 (or non-protected journal v4) retains a versioned normalized projection with the exact compile snapshot and verifies it against the receipt and retained manifest. Inline legacy returns still require exact compile equality. The standalone checker/builder does not resolve factual references; use core finalization. Correct invalid manifest/compile evidence under the existing claim and artifact write authority before journal preparation; retry exact original valid evidence, never rewrite prepared journal or historical raw returns. Older runtimes that do not recognize the retained journal version are not certified for downgrade.

### Staged B2 explicit rejected-return resolution

`core-reject-return` is a read-only proposal; `activation-publish --publish-operation reject-return` commits its exact diagnostic and resolution pointers under the existing CAS/lease. The conservative lane accepts exact schema-invalid raw returns, schema-valid returns whose checker reports only unverified context-preflight receipt/gate findings, or verified ordinary returns with deterministic artifact mismatch (sealed report/dependency byte drift, tester return projection mismatch, reviewer report projection mismatch). Record a correction-unavailability reason; require native terminal, idle delegation, no scope/integrity violation, and original baseline restored (mutation) or unchanged review readiness. A rejected previously indexed return must identify its exact current provisional `candidate` and prove artifact mismatch; the index entry is withdrawn in the same state CAS as the rejected resolution. The immutable candidate and its raw/checker/ordinary evidence snapshots remain reachable via `rejected_candidate`. A valid candidate without proven mismatch cannot be revoked; a committed resolution cannot be reopened. Prefer eligible mechanical redelivery; historical replay verifies retained mismatch bytes and correction accounting. Boundary evidence is independently checked even when the checker short-circuits on invalid schema. Independent advisor-enrolled review requires separate reconciliation. Raw bytes and checker evidence are retained; `knowledge-core-resolution/v2` records `outcome: failed`, `return_disposition: rejected` with no ordinary return, acceptance, successful receipt or completed review cycle. Valid unsuccessful ordinary returns have `return_disposition: accepted`. B2 no-start/interruption records explicitly carry `not_delivered` using resolution v2; unprofiled/B1 records retain their original v1 meaning. A sealed delivery contradicts no-start. Explicit interrupted recovery may retain the exact sealed revision with `not_delivered` only when the ordinary return is unavailable and the boundary is reconciled; see the runtime contract. Rejection does not imply an infrastructure exemption or approval. Foreign identity, ambiguous lifecycle, scope/integrity violations and unresolved workspace delta remain fail-closed. No automatic correction of semantic claims is supported.

## Harness model-gate evidence and correction

Pinned `knowledge-core/harness-v1` dispatches require `receipt_policy: model-gate/v1` and `agent_config`. After native terminal the orchestrator runs `capture_context_observation.py` on the exact child's native JSONL and passes `--context-observation` to this checker. The observation binds dispatch, boundary, native lifecycle, canonical session identity and session digest; each model epoch records its selected gate, completed read and first task action. Matching toolResult completion must precede the first action's assistant record; same-record call batches have no internal order. Native model fallback is `model_fallback`, not an automatic mismatch. Receipt actual model/gate must match the final epoch; any earlier invalid epoch remains `violated` even after revalidation. Missing/ambiguous evidence is `not_verified`. Legacy undeclared dispatches keep informational receipt behavior and exit codes; declared strict dispatches never downgrade.

Harness `core-resolve` and bounded correction require an `evidenced` observation pointer. A certain completed invalid-preflight return is uncorrectable; unavailable transcript follows existing interruption rules or remains held. The correction protocol in [RUNTIME_CONTRACT](./RUNTIME_CONTRACT.md#harness-profile-admission-and-correction) permits only mechanical artifact repair, not new facts or retroactive gate compliance. It adds no B2 indexing or delivery revisions. See [capture procedure](../../../docs/domain/harness/result-contract-evidence.md#entry-points).

