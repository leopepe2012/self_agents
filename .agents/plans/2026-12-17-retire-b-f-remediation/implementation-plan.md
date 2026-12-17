# Retire B/F remediation implementation plan

**Goal:** restore the [specified](spec.md) S correction path without changing who may dispatch or what the guard sends. Python owns authority under the publication lock. Node already commits a distinct correction claim and correlates callbacks (`knowledge-core-task-guard.mjs:470–490,790–805,837–893,1194–1212`); changing the wire format or inferring identity from the submitted record would be unsafe. Start and terminal do not even contain a direct boundary.

```json
{
 "planning_trace_version":1,
 "change_map":[
  {"id":"CHG-001","action":"modify","requirement_refs":["REQ-001"],"paths":[".agents/scripts/knowledge_worktree.py"],"symbols":["publish_flex_native"],"intent":"RV-001: select and verify the correct S publication pair for lifecycle and claimed parent creation; protect exact terminal cleanup and keep delegation ordinary-only."},
  {"id":"CHG-002","action":"modify","requirement_refs":["REQ-005"],"paths":[".agents/orchestration/contracts/RUNTIME_CONTRACT.md"],"intent":"RV-005: correct the serialized control name in the single sentence at lines 576–577."}
 ]
}
```

```yaml
preparation_targets: []
no_preparation_rationale: Review remediation has no PRE stage, new callable surface or scaffold to reconcile.
```

## Native identity and failure boundaries

- Keep `publish_flex_native` and its receipt shape. Inside `publication_guard`, after retained-lock refusal, `read_expected_state` CAS, live S and binding checks, use one selection rule for lifecycle and claimed `parent`. When neither correction field is present and there is no unresolved child, retain ordinary dispatch/review selection and the sanctioned idle-planner branch. An armed-but-unclaimed child is not ordinary authority. Refuse missing, null, malformed, mixed or stale correction data, including an unresolved tail without its active pair. Settled history alone is not active.
- Require exactly one original mutation `outstanding_boundary` or reviewer `expected_review`. Read immutable pointers via `knowledge_core.pointer`, check workflow and matching boundary contract, and use `require_claim` for the exact retained `dispatch_claim`. Match current state, active role and bound native owner. Check `entry_sequence == len(state['history'])` and, with recovery authority, `owner_epoch == len(k.get('owner_transfers', []))` **on this parent only**. Neither correction constructor includes those fields.
- Follow `knowledge_return_correction.py:657–673,900–912,916–959,1236–1288`: require `knowledge-core-correction-boundary/v1`, same workflow, exact `parent_boundary`, `parent_claim`, `parent_dispatch_id`, inherited role/state/intent digest/slot/native owner and current `correction_head` (including the legitimate initial empty head). Require the unique unresolved last row of `correction_lineage[parent_dispatch_id]`, exact boundary pointer, null resolution and one-based index equal to row position; dispatch is `<parent_dispatch_id>-c<index>`. Earlier rows must be settled. Require the owner's completed `inspect_lifecycle` chain identical to `parent_lifecycle`. Verify the immutable child claim against the exact dispatch-claim/v1 shape (workflow, child boundary, child dispatch ID, intent digest). Do not rerun proposal or workspace-baseline checks after child work starts. Never write state, re-claim, settle or repair evidence here.
- Derive every `lifecycle_ref` from the selected boundary SHA, including veto. Validate retained child records with `knowledge_lifecycle.inspect_lifecycle` and the selected owner and claim. Admission/veto are mutually exclusive; start needs exact admission and no veto/terminal; terminal needs exact admission and start pointers, matching child ID/session digest and an allowed status. Keep immutable byte comparison, original JS encoding, ignored storage checks and exact receipts. Refuse contradictions before writing. Repeated identical admissible records are inert; no start after terminal.
- For implementer/reviewer correction `parent`, require this selected pair, matching started child/session, admission call ID, owner, role, state and entry. Tester gets no parent. On `parent-terminal`, keep absent-marker idempotence and compare the retained bytes and parsed value before unlink. Verify the marker’s own recorded pair and terminal chain, owner/workflow, call and started child/session; reject a foreign pair relative to the active correction, including an original-parent marker substituted for the child. Never delete a replaced marker. Preserve ordinary cleanup and the separate unclaimed idle-planner checks. Do not route `writer` or `writer-terminal` through child selection or grant correction delegation; keep ordinary live-parent, scope and reservation checks.

## Sentence and release boundaries

Replace only “Preserve original metadata for supported `tracked_plan`/`untracked_plan` controls.” with “Preserve original metadata for supported `tracked_plan`/`worktree_plan` controls.” Preserve the line break and all surrounding bytes by replacing just the second token there. Use the current pre-edit bytes, **not HEAD**, as baseline. `read_scope_check` and `validate_control` already agree; nonignored untracked Markdown has null `index_entry`. No new class or reader. `docs/domain/harness/core-admission.md` already describes serialized publication, charged lineage and S reviewer correction; no knowledge sentence changes.

The native guard starts a Python subprocess per publication. This patch takes effect on the next call for pinned live S only; none exist per intake and S creation stays disabled. No restart for this Python change. Do not restart OMP or waive the prior retirement guard's restart prerequisite before future reliance on changed JS. If live S work appears, hold rollout rather than change authority mid-flight. Roll back only these scoped hunks against their pre-edit bytes with S still held; do not restore whole files, delete claims or rewrite runtime history.

[Tasks](tasks.md) delimit all writes. Test-only findings are traced via tester-owned cases, not production changes. Completion requires implementer compile evidence, [fresh verification](verification-plan.md) and re-review of all six findings.
