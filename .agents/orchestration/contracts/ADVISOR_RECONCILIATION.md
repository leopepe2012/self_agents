# Post-Review Advisor Reconciliation Checkpoint (Batch B — Observe Only)

**Scope:** all four workflow variants, after an accepted `code_reviewer` result (`CODE_REVIEW`, `DIFF_REVIEW`, `RE_REVIEW`). This is an additive persisted checkpoint, **not** a new workflow state and **not** a completion permission. Existing ownership, approval, testing, review and remediation transitions remain authoritative.

## Minimal procedure

1. Orchestrator accepts/persists the review report under `.agents/orchestration/runtime/<workflow_id>-evidence/`, then calls:
   ```bash
   node .agents/scripts/advisor-reconcile.mjs sync-dispatches --root . --workflow-id <id>
   node .agents/scripts/advisor-reconcile.mjs review --root . --workflow-id <id>
   node .agents/scripts/advisor-reconcile.mjs summary --root . --workflow-id <id>
   ```
2. Inspect **only** material `outstanding` concerns and `problems` (from prior main/child sessions). Compare each concern to approved production/test/review evidence, not agent assurances. Record a decision only with a workflow-local evidence reference:
   ```bash
   node .agents/scripts/advisor-reconcile.mjs decide --root . --workflow-id <id> --decision <decision.json>
   ```
   Decision JSON: `{"concern_id":"AC-...","status":"resolved","reason":"Evidence-backed explanation","evidence_refs":[{"path":".agents/orchestration/runtime/<id>-evidence/test-report.json"}]}`. Supported statuses: `open`, `needs_evidence`, `resolved`, `invalid`, `superseded`, `deferred`, `informational`. `resolved`/`invalid` require real evidence; `deferred` additionally requires `owner`, `approval_ref` and that approval artifact in `evidence_refs`; `informational` is only for `nit`. No script-created approval or semantic verification.
3. Route outstanding material concerns through **existing** remediation/testing/approval or evidence-verification paths. After code/test changes and re-review, run the checkpoint again; old dispositions requiring revalidation are not silently accepted.
4. Before final completion, run `check` and report its non-pass verdict as an explicit gap. In Batch B, `observe` never authorizes or blocks existing completion; the independent `session_stop` hook only reports gaps.

## Runtime fields and provenance

One ledger: `.agents/orchestration/runtime/<workflow_id>-evidence/advisor-concerns.json` (`advisor-reconciliation/v1`). Opt-in *new* instances by adding:

```yaml
execution:
  advisor_reconciliation:
    mode: observe
    ledger_ref: .agents/orchestration/runtime/<workflow_id>-evidence/advisor-concerns.json
```

`runtime_schema_version: 1` and workflow definition version remain unchanged. Existing instances are not migrated automatically. `validate_runtime_state.py` checks the shape of opted-in records and explicitly rejects unsupported `enforce` mode; legacy or `observe` runtime completion is unaffected. The ledger stores source transcript watermarks, expected dispatch IDs, review report SHA-256, review cycle, approval/testing/reference digests, raw note provenance and evidence-pinned dispositions. The CLI `review` requires an artifact reference present in the persisted runtime state; invoking it **does not prove** that the code review was accepted—the orchestrator performs that check under its existing contract.

## Coverage boundary and no-false-green rule

- Batch A's manual inventory registration remains `unverified`; `sync-dispatches` supplements expected IDs using only validated `result-contract/v1` acceptance records and is **not** an exhaustive task/session inventory. It never manufactures child session paths or delivery evidence.
- Native OMP delivery disposition, nested session ancestry, late-note settlement and working-tree snapshot certification are **not** available in this batch. The collector deliberately returns `incomplete`/`stale` rather than a terminal `pass`.
- A new source of the same note reopens a previously dispositioned concern; a changed review report/review cycle/approval/verification artifact or resolution evidence makes the checkpoint stale. Keep original source refs and historical resolution evidence.
- The hook does not act on `DIRECT` or an unbound main session. It does not spawn agents, mutate code/test artifacts, or block the runtime. Do not toggle `enforce` until Batch C's real OMP probe and end-to-end validation.

## Validation

```bash
node --test .agents/tests/test_advisor_reconciliation*.mjs
python -m unittest discover -s .agents/tests -p 'test_advisor_reconciliation_runtime.py' -v
python .agents/scripts/validate_runtime_state.py
python .agents/scripts/validate_workflow_contracts.py
python .agents/scripts/validate_agent_contracts.py
```
