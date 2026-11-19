# Post-Review Advisor Reconciliation Checkpoint (Batch C — Guarded Enforcement)

**Scope:** all four workflow variants, after an accepted `code_reviewer` result (`CODE_REVIEW`, `DIFF_REVIEW`, `RE_REVIEW`). This is an additive persisted checkpoint, **not** a new workflow state and **not** a completion permission. Existing ownership, approval, testing, review and remediation transitions remain authoritative.

## Minimal procedure

1. **One shot per completed `code_reviewer` result:** After the orchestrator accepts and persists the reviewer report (regardless of whether the verdict is `review_accepted` or has actionable findings), and **before** routing the review event to `COMPLETED`/remediation/testing, run exactly one command:
   ```bash
   node .agents/scripts/advisor-reconcile.mjs reconcile --root . --workflow-id <id>
   ```
   The command performs the accepted-dispatch hint sync, one bounded advisor transcript collection, review artifact binding and workspace fingerprint in one persisted checkpoint. Its event key is SHA-256 of `(workflow_id, review_state, execution.review_cycle, report_ref, report_sha256)`. The orchestrator **must advance `execution.review_cycle` for every new reviewer completion**, even if two reports have identical contents. A repeated invocation for the same event returns `already_reconciled` **without scanning or writing**. Reconciliation is not a background/polling task and is never triggered by `session_stop`. The legacy `review` CLI spelling is an idempotent alias, not a second pass.
2. Inspect **only** material `outstanding` concerns and `problems` (from prior main/child sessions). Compare each concern to approved production/test/review evidence, not agent assurances. Record a decision only with a workflow-local evidence reference:
   ```bash
   node .agents/scripts/advisor-reconcile.mjs decide --root . --workflow-id <id> --decision <decision.json>
   ```
   Decision JSON: `{"concern_id":"AC-...","status":"resolved","reason":"Evidence-backed explanation","evidence_refs":[{"path":".agents/orchestration/runtime/<id>-evidence/test-report.json"}]}`. Supported statuses: `open`, `needs_evidence`, `resolved`, `invalid`, `superseded`, `deferred`, `informational`. `resolved`/`invalid` require real evidence; `deferred` additionally requires `owner`, `approval_ref` and that approval artifact in `evidence_refs`; `informational` is only for `nit`. No script-created approval or semantic verification.
3. Route outstanding material concerns through **existing** remediation/testing/approval or evidence-verification paths. After remediation, only a **new completed code-review/re-review cycle** triggers another one-shot checkpoint. Existing dispositions requiring revalidation are not silently accepted.
4. Before final completion, run the **read-only** `check` and report its non-pass verdict as an explicit gap. It verifies the existing receipt; it does not collect notes or rerun reconciliation. `observe` never authorizes or blocks existing completion. An explicitly opted-in `enforce` terminal candidate is checked independently and denied unless all required evidence is verified; activation is not recommended until real OMP runtime certification (below).

## Runtime fields and provenance

One ledger: `.agents/orchestration/runtime/<workflow_id>-evidence/advisor-concerns.json` (`advisor-reconciliation/v1`). Opt-in *new* instances by adding:

```yaml
execution:
  advisor_reconciliation:
    mode: observe
    ledger_ref: .agents/orchestration/runtime/<workflow_id>-evidence/advisor-concerns.json
```

`runtime_schema_version: 1` and workflow definition version remain unchanged. Existing instances are not migrated automatically. `validate_runtime_state.py` checks opted-in shape, invokes the same JS `check` engine for terminal `enforce` records, and rejects a non-pass receipt. Legacy or `observe` runtime completion is unaffected. The ledger stores source transcript watermarks, expected dispatch IDs, review report SHA-256, review cycle, approval/testing/reference digests, raw note provenance and evidence-pinned dispositions. The CLI `reconcile` requires an artifact reference present in the persisted runtime state while the review state is active; invoking it **does not prove** the code review was accepted—the orchestrator performs that check under its existing contract. Only the completed reviewer-result event authorizes one automatic invocation; manual `collect` is diagnostic/recovery and invalidates the receipt until explicitly reconciled again.

## Coverage boundary and no-false-green rule

- Batch A's manual inventory registration remains `unverified`; `sync-dispatches` supplements expected IDs using only validated `result-contract/v1` acceptance records and is **not** an exhaustive task/session inventory. It never manufactures child session paths or delivery evidence.
- Native OMP delivery disposition, nested session ancestry, late-note settlement and working-tree snapshot certification are **not** available in this batch. The collector deliberately returns `incomplete`/`stale` rather than a terminal `pass`.
- A new source of the same note found in a subsequent one-shot run reopens a previously dispositioned concern; a changed review report/review cycle/approval/verification artifact or resolution evidence makes the checkpoint stale. Keep original source refs and historical resolution evidence.
- The hook does not act on `DIRECT` or an unbound main session. It does not spawn agents, mutate code/test artifacts, or block the runtime. Do not enable production `enforce` until a real installed OMP probe and end-to-end certification are available. This repository patch intentionally cannot manufacture a runtime-certified `pass`.

## Validation

```bash
node --test .agents/tests/test_advisor_reconciliation*.mjs
python -m unittest discover -s .agents/tests -p 'test_advisor_reconciliation_runtime.py' -v
python .agents/scripts/validate_runtime_state.py
python .agents/scripts/validate_workflow_contracts.py
python .agents/scripts/validate_agent_contracts.py
```

## V3.1 Stage 1 — native reviewer event marker (observe-only)

The existing OMP extension now tracks verified main-session `task` calls that explicitly spawn `code_reviewer` and correlates `task:subagent:lifecycle` terminal events using the native `parentToolCallId`. For a uniquely bound workflow ledger it persists one small `pending_review: { invocation_key, review_state, state }` marker. A duplicate completion is a no-op; a second distinct unacknowledged completion is marked `conflict`, not silently replaced. Failed/aborted reviewers are marked `failed`, never treated as completed. Missing or ambiguous session binding and incomplete native identity produce diagnostics, not a fabricated clean receipt. This does not scan transcripts or mark advice as delivered.

**Stage 1 is intentionally observe-only.** It requires a previously registered main-session-to-workflow ledger binding. It does not yet acknowledge `pending_review` in the CLI, introduce `checkpoint` mode, or block downstream dispatch. These are Stage 2/3 changes and require installed OMP smoke validation. To probe: start a workflow with its main session explicitly registered in the advisor ledger, dispatch `code_reviewer` via native `task` (batch and flat separately), inspect `pending_review` under `.agents/orchestration/runtime/<workflow_id>-evidence/advisor-concerns.json`, then repeat completion/redispatch and test unbound sessions. Do not interpret a missing marker as zero advisor concerns.

## V3.1 Stage 2 — Review-bound checkpoint (guard not enabled yet)

The existing `reconcile` command now requires a verified `pending_review.state: pending` when the workflow opts into `execution.advisor_reconciliation.mode: checkpoint`. Its native reviewer invocation key and original dispatch `execution.review_cycle` are recorded by the existing OMP hook. The orchestrator must persist the accepted reviewer report and advance the cycle **exactly once** before invoking `reconcile`. In `checkpoint` mode, missing/failed/conflicting events, missing dispatch-cycle provenance, skipped review cycles or mismatched review states **refuse reconciliation without collecting or writing**. The report SHA and review-event identity are pinned to the marker in the **same atomic ledger write** as the existing receipt. A same-event retry returns `already_reconciled` without rescanning. A genuinely new reviewer invocation, even with unchanged report content, requires a new native marker and review-cycle increment.

The new `check` branch for `checkpoint` is read-only: it validates marker/receipt identity, current review evidence, transcript watermarks, workspace fingerprint and material concern dispositions. **Known** missing or malformed advisor transcripts/dispatch records are blocking defects; **unknown complete OMP session ancestry, advisor delivery and async settlement** are returned as `coverage_warnings`, never described as certified coverage. An unresolved material concern returns `needs_resolution` (route to existing remediation/testing in the workflow); `pass` means only *known one-shot review checkpoint and triage passed*. Native OMP attestation remains outside this mode. Existing `enforce` behavior and its no-false-green certification blocker remain unchanged.

The persisted runtime validator permits `checkpoint` only with the canonical ledger reference. It invokes the same shared `check` CLI for terminal `COMPLETED` candidates, refusing missing/stale receipts; nonterminal and legacy/`observe` workflows are unchanged. **The dispatch and `session_stop` checkpoint guards are not enabled in Stage 2**: they belong to Stage 3, after trusted binding and installed OMP smoke tests. Do not activate production `checkpoint` solely from unit tests; currently native main-session binding still needs explicit registration.

Example opt-in for a **new verified-bound** workflow instance only:
```yaml
execution:
  advisor_reconciliation:
    mode: checkpoint
    ledger_ref: .agents/orchestration/runtime/<workflow_id>-evidence/advisor-concerns.json
```

Validation:
```bash
node --test .agents/tests/test_advisor_reconciliation*.mjs .agents/tests/test_advisor_review_lifecycle.mjs
python -m unittest discover -s .agents/tests -p test_advisor_reconciliation_runtime.py -v
python .agents/scripts/validate_runtime_state.py
```

## Batch C: Independent terminal enforcement (activation gated)

**Observe remains default.** An opted-in workflow may declare `execution.advisor_reconciliation.mode: enforce` with the exact canonical `ledger_ref`; this causes final `COMPLETED` persistence to be checked by `validate_runtime_state.py`, which invokes the **same** JS `check` engine (no shell, Windows subprocess hidden, timeout). For a bound main OMP session, `session_stop` performs **no collection or persistence**; it returns `{decision: "block", reason}` only if an opted-in terminal enforce receipt check fails; it does not block `DIRECT`, unrelated, legacy, or nonterminal sessions. There is no ledger write on session stop. Neither path edits code/test artifacts, applies approvals, or grants a transition.

The pure read-only terminal preflight verifies current workflow binding, bounded transcript-file watermarks (detecting append, truncation, rewrites, new/missing files), review/report/test evidence freshness, source snapshot change, material outstanding concerns, expected dispatch mapping, and collector gaps. `reconcile` records a Git working-tree fingerprint (via bounded, shell-free Git subprocess calls): HEAD, tracked diff/index and bounded untracked file bytes. Internal generated workflow runtime evidence is excluded to avoid self-invalidating receipts. A missing/oversized/unavailable snapshot is **unknown**, not clean. `check` and `session_stop` never write the ledger. Late notes invalidate the snapshot at terminal verification instead of initiating an automatic rescan. An explicit, operator-controlled recovery may use `collect` and rerun `reconcile`; this is not periodic reconciliation and must not silently bypass unresolved evidence.

**Deployment gate remains CLOSED:** The current OMP extension API and available persisted transcripts do not independently certify every advisor's *delivered* advice, complete ancestry across nested/redispatched sessions, or fully settled asynchronous work. Because of that, no user-authored ledger flag can make `check` return a certified `pass` in this release; it always reports `omp_runtime_certification_not_implemented`. This is an intentional fail-closed safety boundary, **not** a production-ready enforce switch. Use `observe` until an installed OMP runtime probe confirms the required native signals and a follow-up reviewed patch implements a trusted proof writer. Do not advise a user to toggle the field merely to test normal workflows; completion will be denied.

### Recovery and verification

```bash
# Run ONCE after each completed/persisted code-review result, before state transition:
node .agents/scripts/advisor-reconcile.mjs reconcile --root . --workflow-id <id>
# Optional read-only report, only when action is required:
node .agents/scripts/advisor-reconcile.mjs summary --root . --workflow-id <id>

# Read-only terminal check; exit 3 means not verified, exit 2 means tooling error:
node .agents/scripts/advisor-reconcile.mjs check --root . --workflow-id <id>
python .agents/scripts/validate_runtime_state.py --state .agents/orchestration/runtime/<id>.json
```

**Required real-runtime acceptance before production activation:** install/run the project OMP release; capture sanitized main, implementer, tester, repeated dispatch and nested transcripts; independently reconcile dispatch ancestry and advisor enablement; verify `advise` emitted vs accepted/delivered semantics and absence of outstanding async advisor work; exercise session stop/COMPLETE persistence, DIRECT exclusion and Windows process spawning; then remove the explicit certification blocker only after a trusted runtime proof contract and negative tests exist. The source `docs/extensions.md` states main-only `session_stop` can explicitly block; `docs/advisor-watchdog.md` states `syncBacklog` is capped and accepted advice can be suppressed. Tests with mocked hook contexts establish contract behavior, **not an installed OMP guarantee**.

### Batch C unit tests

```bash
node --test .agents/tests/test_advisor_reconciliation*.mjs
python -m unittest discover -s .agents/tests -p test_advisor_reconciliation_runtime.py -v
```
