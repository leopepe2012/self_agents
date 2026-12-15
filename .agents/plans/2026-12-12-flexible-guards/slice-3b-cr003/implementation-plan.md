# Slice 3b CR-003 implementation plan

**Goal:** Preserve the reason a verified S live observation failed without turning failed admission into recovery advice. **Architecture:** Classify where the Python checker knows what it is reading. Reuse the existing `CheckError.observation`, schedule assessment and JSON refusal; no new store, dependency or persisted fields. [Spec and decisions](spec.md) · [Tasks](tasks.md) · [Verification](verification-plan.md)

```json
{
  "planning_trace_version":1,
  "change_map":[
    {"id":"CHG-001","action":"modify","paths":[".agents/scripts/check_knowledge_targets.py"],"requirement_refs":["REQ-001","REQ-003"],"intent":"Classify only designated live operations in reconcile_intent, changed_paths_v2 and review_snapshot; preserve diagnostics and accumulated facts."},
    {"id":"CHG-002","action":"modify","paths":[".agents/scripts/knowledge_core.py"],"requirement_refs":["REQ-001","REQ-002","REQ-003","REQ-004"],"intent":"Pass verified context, remove traceback attribution, handle the early _resolve comparison and correct observation_stop and reconcile comments."},
    {"id":"CHG-003","action":"modify","paths":[".agents/scripts/knowledge_staging_schedule.py",".agents/scripts/knowledge_recovery.py"],"requirement_refs":["REQ-002","REQ-003","REQ-004"],"intent":"Align failed_observation and recovery_status guidance with origin-tagged partial and error-only observations; retain one assessment path and existing authority guards."},
    {"id":"CHG-004","action":"modify","paths":[".agents/orchestration/contracts/RUNTIME_CONTRACT.md","docs/domain/harness/core-admission.md"],"requirement_refs":["REQ-004"],"intent":"Bound public claims to enacted observation origins, refusal semantics and read-only recovery."}
  ]
}
```

Locations refer to the inherited working tree. Keep the checker and core cutover together.

## CHG-001 / CHG-002 — origin rather than stack (DEC-001–003)

`workflow_definition.py:93–107` (read only) distinguishes S from F. In `knowledge_core.reconcile:583–643`, after the exact runtime, boundary and Git checks, pass a keyword-only `observe_live=False` opt-in to `reconcile_intent` only when `s_profile(k)`, verified logical context and phase `preflight` or `result` agree. Keep checker logical, pending, pointer, policy and scope checks first. Forward this context only to the designated live comparisons and final snapshot. Do not change `logical_context` format, helper defaults or caller-visible behavior for inactive paths. Remove the `current_registry` import, traceback walk, obsolete rationale and forwarding-only wrapper. Preserve the independent engine-returned findings branch and ordinary rejection codes. Correct `observation_stop:506–510` and `:619` to distinguish both origins.

Use one narrow checker-local classification boundary around the operations below. Attach `observation` with copies of current `findings` and `pending` on failure only (empty before any facts). Nested live comparisons/snapshot must see the caller's accumulated rows or enrich only an already-classified error on propagation. Never infer origin from an error code, message or traceback. Inactive raw exceptions propagate unchanged. Do not wrap entire routines containing both evidence and live reads.

| Checker location | Include | Keep outside |
|---|---|---|
| `changed_paths_v2:560–589`, callers `:2279–2281` and early settlement | Only live non-control `baseline_entry` in the aggregate/dispatch candidate loop, including path inspection, open, digest and mode. Exclude approved control paths even when present in baseline entries. | Baseline bytes/schema, control validation, root/HEAD, `strict_candidates`, Git safety, baseline capture and control construction. |
| `current_registry:1787–1794` at `:2301` | Live read and parse, preserving malformed table and invalid UTF-8 checker errors. | Normal absence, retained registries, transition evidence and standalone parser calls. |
| `reconcile_intent:2329–2355` | Accuracy and target `read_optional_bytes`, plus only the changed target's `utf-8-sig` decode. | Plan decode/identity, history and Git checks, normal absence, digest mismatch, emptiness, pending, rollback and previous-result comparisons. |
| `review_snapshot:2135–2144` at `:2370` | Ordinary live result snapshot file reads and mode `lstat`. | Overrides, revision/binding, migration-only preflight, inactive opt-in, review/complete and historical paths. |

Do not globally tag `optional_regular_path`, `read_optional_bytes`, `baseline_entry`, `parse_index` or `evidence_bytes`. Limit raw handling to `OSError` at live I/O and `UnicodeDecodeError` at target decoding. Preserve existing live `CheckError` identity. No broad `ValueError` or `Exception` handler.

## CHG-002 / CHG-003 — ordering and stop semantics

- `_resolve:1456–1494,1539–1565` already verifies the armed unit, claim, records and ordinary return. Keep pointer, ordinary baseline and Git checks before the early dispatch comparison. Opt in there only for verified S implementation-unit settlement with logical staging. Resolve the verified effective schedule for that S path without moving non-S checks earlier. Route a tagged comparison failure through `observation_stop` with `result`, that boundary, same-intent records, active pointer and preflight reference, as for later reconciliation. Re-raise untagged or ineligible errors. Do not catch the actual-path mismatch, change allowed scope, defer frontier validation past reconciliation or grant pending permission. Do not retry the failed read.
- Reuse prepare `:964–971`, arm recomputation `:1066–1069` and claim `:1143–1150`. Preserve `post_writer_unit` and `post_writer_stop` (`knowledge_staging_schedule.py:450–518`): exact approved earlier ID including verified repair, accepted same-intent writer, no ordinal inference. `failed_observation` already implements DEC-003; clarify the partial-fact rule rather than replacing it. Keep the JSON assessment in refusal detail, no allocation before arm and no lost reservation or claim afterward.
- `knowledge_recovery.py:403–439,454–471,500–509`: keep first delta diagnostics (`delta_error`, unknown paths) distinct from the independent result observation. Do not manufacture a stop from a delta error alone. Use settlement's checked pending authority and the existing converter; clarify that a tagged live error can accompany facts. Preserve `current_result_observation_issue` and both stop surfaces, including retained preflight evidence. Untagged errors remain issues only, not new debt. No boundary means no reconstructed assessment. Replay remains retained-only.

## CHG-004 — contract and containment

Correct the table at `RUNTIME_CONTRACT.md:760` and capability rule `core-admission.md:46` together: name the live operations, original vs mapped errors, partial vs unavailable observations, admission exclusions, verified-S eligibility, clean preflight distinction, both recovery keys and no new authority. Preserve safe options, retained edits and owner recovery. Add a relative history link to this plan beside `:97` (workflow ID if ignored). No index change.

```yaml
preparation_targets: []
no_preparation_rationale: Mixed code-review remediation has no PRE state, new PRE surface or scaffold reconciliation.
```

Non-enrolled review: no knowledge declaration or binding. No rollout or migration. On contradictory evidence stop with the existing pins, bytes and locks intact; do not revert the inherited delta. Hand off the coordinated delta, compile evidence and documentation/comment coverage only after the checker and consumers agree.
