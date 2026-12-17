# Emergency inspection of one workflow snapshot

Source: approved `knowledge-core-cooperative-design.md` §4 only; `wf-feature-core-status-20261217` evidence `requirements-brief-2f5f76d0d7d0bb6b.md` and `exploration-report-355ae60acb5bfe45.md`. The interface below is a planning decision for review, not a new recovery protocol.

```json
{
  "planning_trace_version": 1,
  "requirements": [
    {"id":"REQ-001","disposition":"change_required","acceptance":"A named snapshot is inspectable without the original session or working runtime imports. Digest and observations come from exactly the same bytes, without side effects."},
    {"id":"REQ-002","disposition":"change_required","acceptance":"Expose only safe recorded facts, retain independent facts under uncertainty, and never infer liveness, success or authority. Document this distinction for operators."},
    {"id":"REQ-003","disposition":"change_required","acceptance":"Refuse invalid invocation, unsafe paths, unavailable, malformed or foreign state with a bounded diagnostic, no data leakage or mutation."},
    {"id":"REQ-004","disposition":"regression_only","acceptance":"Existing rich status, consumers, scope restrictions, ownership and transition guards remain unchanged."}
  ]
}
```

## Invocation and read boundary

From the trusted checkout root run `python -I -B .agents/scripts/knowledge_emergency_status.py --workflow-id ID`. Accept exactly these two script arguments in this order. No discovery, alternate path/root, implicit ID, extra options or stdin. The current directory is the root; no Git or session requirement. Inspect only `.agents/orchestration/runtime/<ID>.json`. Require ASCII full match `[A-Za-z0-9][A-Za-z0-9._-]*`, at most 250 characters (255 with suffix), no trailing period or Windows device basename (first dot-delimited component, case-insensitive CON, PRN, AUX, NUL, COM0–9, LPT0–9). Reject symlinks/reparse points on every descendant component, non-directory ancestors and non-regular final files before reading. Treat root as trusted; target cooperative local operation, not protection against hostile concurrent filesystem replacement.

Read once in binary. Parse strict UTF-8 JSON (optional leading BOM); reject duplicate keys at any depth, nonstandard constants, decoding, syntax or parser-limit failures and non-object roots. Require exact case-sensitive `workflow_id` equality, not a filename-derived identity. Never normalize or reserialize before computing SHA-256, or re-read to check freshness. Never follow, stat or verify referenced artifacts, bindings, markers or history.

## Closed output contract

One newline-terminated JSON object on stdout; stderr empty. Field order and whitespace immaterial. Both outcomes include exactly these common fields:

- `writer_state: "not_assessed"`, `authority: "none"`, `transition_authorized: false`.
- `guidance: "Inspect and reconcile; try full core-recovery-status if available. Involve an operator to establish cessation or isolate. No dispatch, retry, release, transition or binding bypass."`

**Exit 0** adds only `outcome: "recorded_snapshot"`, `state_sha256` (64 lowercase hexadecimal digits over all bytes including BOM/line endings), and `recorded` with exactly the following keys. JSON `null` means unknown, never absence of work. The report describes the read revision only, not a current-state check or publication token.

- `workflow_id` is the matching ID. `current_state` is the recorded ASCII token `[A-Z][A-Z0-9_]{0,127}`; `status` is one of `running`, `blocked`, `completed`, `deferred`, `cancelled`. Evaluate independently; no stage graph, completion or test verdict. Invalid or missing fields become null individually.
- `outstanding_boundary`, `expected_review`, `dispatch_claim` mirror only same-named fields in `execution.project_knowledge`. Each is null or exactly `{ref, sha256}` with lowercase 64-hex digest and a case-exact POSIX ref under `.agents/orchestration/runtime/<ID>-evidence/` (maximum 1024 characters total; one or more slash-separated components each matching the ID safety rules, last ending in `.json`). No extra keys. Absent, malformed, unsafe, wrong-workflow or inaccessible-through-wrong-container fields become null. These are recorded pointers, not verified files. Never derive a dispatch ID from a filename, results, a marker or a boundary payload.
- `active_boundary` is the source key string (`outstanding_boundary` or `expected_review`) only if one safe pointer is present and its sibling absent/null; otherwise null. Keep individually safe observations when both slots are populated but never choose between them. If the same ref has conflicting valid digests, null all involved slots and the affected selection. A lone safe claim remains recorded without implying a matching dispatch. `dispatch_id` is null: the actual pending ID lives behind the boundary, not in a supported snapshot slot.

**Exit 2** adds only `outcome: "refused"` and one `code`: `usage` (argument shape), `unsafe_id`, `unsafe_path` (links, reparse or wrong kind), `state_unavailable` (missing or I/O failure), `invalid_state` (parse/root failure), `identity_mismatch` (missing, invalid or different identity), in that check order. No echoed input, raw content, exception, path, partial observations or digest. Fixed refusal output under 1 KiB.

No runtime imports, shell, subprocesses, clock, Git, lock, writes, retries, replay, policy validation, new records or operational integration. Existing authorization, bindings, guard profiles including S, schema, topology and rich status remain untouched. No blocking questions.
