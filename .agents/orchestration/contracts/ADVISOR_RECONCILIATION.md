# Post-Review Advisor Reconciliation Checkpoint (Batch C — Guarded Enforcement)

**Scope:** all four workflow variants, after an accepted `code_reviewer` result (`CODE_REVIEW`, `DIFF_REVIEW`, `RE_REVIEW`). This is an additive persisted checkpoint, **not** a new workflow state and **not** a completion permission. Existing ownership, approval, testing, review and remediation transitions remain authoritative.

## Minimal procedure

1. **One shot per completed `code_reviewer` result:** After the orchestrator accepts and persists the reviewer report (regardless of whether the verdict is `review_accepted` or has actionable findings), and **before** routing the review event to `COMPLETED`/remediation/testing, run exactly one command:
   ```bash
   node .agents/scripts/advisor-reconcile.mjs reconcile --root . --workflow-id <id>
   ```
   F3 first validates the accepted-review identity, optionally syncs accepted-result dispatch hints, and performs one bounded advisor transcript collection. It then distinguishes **`collection_incomplete` (non-zero CLI exit, no receipt, `pending_review` remains `pending`)** from **`reconciled` (known sources collected, receipt written atomically with `acknowledged`)**. Fix a reported gap and explicitly rerun the same pending event; only a successful receipt makes same-event replay return `already_reconciled` without reading transcripts or rewriting the ledger. Its event key is SHA-256 of `(workflow_id, review_state, execution.review_cycle, report_ref, report_sha256)`. The orchestrator **must advance `execution.review_cycle` exactly once for every new reviewer completion**, even if two reports have identical contents. Collection does not run at `session_stop` or on each dispatch. The legacy `review` spelling is an alias, not a second pass.
2. **Do not advance the workflow on `collection_incomplete`.** Inspect `collection.known_gaps`, `scan_issues` and `dispatch_gaps`. Repair the inventory/session/late transcript or malformed accepted-result evidence; run `reconcile` explicitly again while the existing native reviewer obligation remains pending. A returned `outstanding: []` with `collection.status: incomplete` is **not** evidence of zero advisor concerns. Inspect **only** material `outstanding` concerns and `problems` (from prior main/child sessions) after successful collection. Compare each concern to approved production/test/review evidence, not agent assurances. Record a decision only with a workflow-local evidence reference:
   ```bash
   node .agents/scripts/advisor-reconcile.mjs decide --root . --workflow-id <id> --decision <decision.json>
   ```
   Decision JSON: `{"concern_id":"AC-...","status":"resolved","reason":"Evidence-backed explanation","evidence_refs":[{"path":".agents/orchestration/runtime/<id>-evidence/test-report.json"}]}`. Supported statuses: `open`, `needs_evidence`, `resolved`, `invalid`, `superseded`, `deferred`, `suppressed`, `informational`. `resolved`/`invalid` require real evidence; both `deferred` and `suppressed` require explicit `owner`, `approval_ref`, and that approval artifact in `evidence_refs`. An approved suppression is **not** a fix and is never silently inferred from no notes. The approval reference is checked for workflow-local existence and pinned SHA-256; the semantic legitimacy of that approval remains the orchestration approval contract's responsibility, not a fabricated claim by this CLI. `informational` is only for `nit`. No script-created approval or semantic verification.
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

**Stage 1 was observe-only when introduced.** Stage 2/3 subsequently added receipt acknowledgement, checkpoint validation, and narrow guards; the original milestone behavior is retained here for historical traceability. To probe: start a workflow with its main session explicitly registered in the advisor ledger, dispatch `code_reviewer` via native `task` (batch and flat separately), inspect `pending_review` under `.agents/orchestration/runtime/<workflow_id>-evidence/advisor-concerns.json`, then repeat completion/redispatch and test unbound sessions. Do not interpret a missing marker as zero advisor concerns.

## V3.1 Stage 2 — Review-bound checkpoint (guard not enabled yet)

The existing `reconcile` command now requires a verified `pending_review.state: pending` when the workflow opts into `execution.advisor_reconciliation.mode: checkpoint`. Its native reviewer invocation key and original dispatch `execution.review_cycle` are recorded by the existing OMP hook. The orchestrator must persist the accepted reviewer report and advance the cycle **exactly once** before invoking `reconcile`. For default v6 delivery the core review-commit CAS owns this increment; do not increment it independently. Standalone code review and pinned-v5 paths keep their existing owner. In `checkpoint` mode, missing/failed/conflicting events, missing dispatch-cycle provenance, skipped review cycles or mismatched review states **refuse reconciliation without collecting or writing**. The report SHA and review-event identity are pinned to the marker in the **same atomic ledger write** as the existing receipt. A same-event retry returns `already_reconciled` without rescanning. A genuinely new reviewer invocation, even with unchanged report content, requires a new native marker and review-cycle increment.

The new `check` branch for `checkpoint` is read-only: it validates marker/receipt identity, current review evidence, transcript watermarks, workspace fingerprint and material concern dispositions. **Known** missing or malformed advisor transcripts/dispatch records are blocking defects; **unknown complete OMP session ancestry, advisor delivery and async settlement** are returned as `coverage_warnings`, never described as certified coverage. An unresolved material concern returns `needs_resolution` (route to existing remediation/testing in the workflow); `pass` means only *known one-shot review checkpoint and triage passed*. Native OMP attestation remains outside this mode. Existing `enforce` behavior and its no-false-green certification blocker remain unchanged.

The persisted runtime validator permits `checkpoint` only with the canonical ledger reference. It invokes the same shared `check` CLI for terminal `COMPLETED` candidates, refusing missing/stale receipts; nonterminal and legacy/`observe` workflows are unchanged. **Stage 2 delivered the read-only checkpoint verdict only.** Stage 3 adds opt-in dispatch and terminal hooks (see below). Do not declare production readiness solely from synthetic tests; native OMP hook identity and actual workflow initialization still require installed-runtime smoke verification.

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

## V3.1 Stage 3 — Narrow dispatch + terminal guards

**Main-session binding (no guessing):** The existing extension listens for a successful top-level native `write`/`edit` result to the exact `.agents/orchestration/runtime/<id>.json` file. If that persisted runtime is active, opted into `checkpoint`, and has the canonical ledger reference, it binds the current actual OMP session file in the existing `advisor-concerns.json` ledger. Duplicate writes do not rebind or reset receipts; a session already bound to another workflow is rejected. The main advisor is marked `enabled` only when an actual advisor transcript file is discoverable, otherwise `unknown` (never silently `disabled`). This is **main-session provenance only**, not proof of complete descendant inventory, note delivery or advisor settlement. F1 adds an explicit OMP `advisor_checkpoint_bind` tool for Bash/Python/MCP workflow JSON; the old manual `register --inventory` is now a diagnostic/recovery path, not the preferred bootstrap.

**Narrow pre-dispatch gate:** On a verified bound main session in `checkpoint` mode, `tool_call(task)` refuses a downstream task while the latest native reviewer marker is `pending`, `failed` or `conflict`, or if its acknowledged one-shot receipt does not match review invocation, cycle or current report digest. Mixed `code_reviewer` + other-agent task batches are refused. A failed reviewer may be redispatched; a completed but unaccepted reviewer must be addressed explicitly before another run. The first pre-review tasks are unaffected. An acknowledged checkpoint with unresolved material concerns permits tasks **only in an existing remediation/testing/triage/verification state**; the normal workflow approval and mutation gates still apply. This dispatcher performs only bounded ledger/report reads—**no transcript collect, Git status, polling, ledger writes or background job**.

**Terminal gate:** Main-only `session_stop` now uses the existing `checkpointVerdict` on a bound `COMPLETED` checkpoint workflow and returns an explicit block on `incomplete` or `needs_resolution`. Existing `enforce` remains the stricter, uncertified full coverage mode. The Python persisted-state validator independently rejects opted-in terminal checkpoint records with a non-pass result. The stop hook is read-only and does **not** run reconciliation a second time; no legacy `observe` or DIRECT session is blocked.

**Scope/activation boundary:** Native successful `write`/`edit` is a positively observed binding surface, not a general interception of runtime mutations. A workflow created entirely through bash/Python/MCP needs explicit binding. An unbound DIRECT or unrelated session is never guessed from an active workflow; in particular the OMP stop hook cannot block a workflow it cannot bind. Manual state edits/forced exit are outside the narrow guard; the opt-in persisted-state validator is a separate check, but does not transform manual writes into a transactional engine. `checkpoint pass` certifies **known receipt + triage**, not exhaustive advisor coverage. `enforce` remains activation-gated. **Real installed-OMP smoke on Windows and Linux is required before enabling checkpoint for production workflows.**

Focused verification:
```bash
node --test .agents/tests/test_advisor_reconciliation*.mjs .agents/tests/test_advisor_review_lifecycle.mjs
python -m unittest discover -s .agents/tests -p test_advisor_reconciliation_runtime.py -v
python .agents/scripts/validate_runtime_state.py
python .agents/scripts/validate_workflow_contracts.py
```

## V3.1.1 Hotfix F1 — Reliable main-session bootstrap (opt-in)

**Action:** after a *new* managed workflow runtime has been persisted with explicit
`execution.advisor_reconciliation: {mode: checkpoint, ledger_ref: .agents/orchestration/runtime/<workflow_id>-evidence/advisor-concerns.json}`, the main orchestrator invokes the existing extension tool:

```text
advisor_checkpoint_bind({ "workflow_id": "<workflow_id>" })
```

This is an **OMP tool invocation**, not a command to paste into a shell. The tool's sole model-supplied input is `workflow_id`; its execution context provides `cwd`, `agent.kind: main` and the *actual* main session file via `sessionManager.getSessionFile()`. It uses the existing `bindCheckpointMainSession()` validator, registers exactly one main session in the existing ledger, and returns `bound` or `already_bound`. Repeating it for the same workflow/session does not rewrite the ledger or reset evidence. The tool rejects missing/malformed/cross-workflow state, non-running or non-checkpoint workflows, subagents, missing session identity and reuse of one session by a different workflow. A failure **must prevent further managed workflow dispatch** until corrected (contract-level setup requirement; an unbound session cannot be distinguished safely from DIRECT by a generic task hook).

Native `write`/`edit` still auto-binds the main session. Calling the tool afterwards confirms the binding and is idempotent. The explicit invocation works after runtime JSON created through Bash, Python or MCP, without a model-authored `register --inventory` manifest. `loadMode: essential` makes this one bootstrap tool available to the orchestrator without a separate discovery step. It does not change workflow state or execution mode; **new instances must opt into checkpoint before binding**, while DIRECT/legacy/`observe` remain unchanged.

**F1 is main-session bootstrap only.** F2 subsequently adds correlated child-session inventory; F3 will make failed collection non-acknowledgeable. Neither this tool nor native `write`/`edit` scans transcripts, certifies delivery/settlement, or makes `enforce` pass. Do not enable checkpoint by default until F2/F3 and installed OMP runtime acceptance pass.

Focused tests are picked up by the existing reconciliation Node CI glob: `.agents/tests/test_advisor_reconciliation_f1.mjs`. Real-runtime acceptance must confirm `pi.registerTool`, main `ToolContext`, Windows session paths, explicit tool availability and cleanup under the installed OMP version.

## V3.1.1 Hotfix F2 — Native child-session inventory

**F2 preserves the existing ledger and the F1 bootstrap.** On each `task` pre-dispatch in a verified main session (or a previously bound native child session), the existing extension appends deterministic, workflow-scoped `native_<sha>` entries to `inventory.expected_dispatch_ids`, derived from trusted `toolCallId`, batch index and agent definition name. This is an **observed tool-call intent**, not a certified successful spawn. A later hook/approval denial or a vanished lifecycle event leaves a missing-dispatch gap rather than fabricating coverage. DIRECT/unbound/`observe` sessions are unchanged. Malformed task identity prevents the checkpoint task dispatch before any ledger write.

OMP's **parent** `task:subagent:lifecycle` events are correlated with that recorded task call, index and agent role. `started` and `completed/failed/aborted` extend one `inventory.sessions` record per *physical native child session*, with one or more `dispatch_ids` for a warm/revived agent. Duplicate events are idempotent and late `started` events cannot downgrade a terminal status. Unmatched/missing/unsafe file or reused agent identity is never guessed: the expected dispatch remains unmatched or a `native_gaps` entry is persisted. An async completion after the `task` result is valid while the original parent hook is active; if the process restarts and loses the in-memory call correlation, the durable expectation remains and will be reported as a gap.

**Child source directories:** native OMP may write subagent JSONL files under its `artifactsDir`, outside the main `sessions_root`. F2 therefore records a canonical `source_root` **per child** from a correlated native lifecycle event, while keeping the original main `sessions_root`. It never widens the main root to the filesystem root or trusts an LLM-provided child path. The collector and read-only transcript-drift verification use the canonical per-child root; invalid/symlinked/non-regular sources are rejected by the existing checked-file rules.

**Nested task calls:** because OMP emits child lifecycle on the immediate parent's event bus, F2 also accepts a native subagent `tool_call(task)` **only after its `ctx.agent.id` and actual session file match a previously observed child** in the persisted ledger. Its lifecycle adds grandchild sessions to the same inventory. Calls with unavailable parent session identity, a missing `started` correlation or an unobserved parent remain gaps/unknown coverage; F2 does not claim exhaustive OMP ancestry.

**Advisor state:** existing `enabled` is used only where an actual `__advisor*.jsonl` source exists; absence of an advisor transcript leaves `unknown`, **not** `disabled`. F2 does not certify delivery/settlement or automatically rescan. `result-contract/v1` accepted dispatch hints still merge into the expected set and do not override native expectations or imply exhaustive coverage.

**F2 alone still permitted a completed attempt despite known gaps. F3 now distinguishes `collection_incomplete` from a successful receipt and refuses acknowledgement/terminal authorization for incomplete collections.** Neither F1 nor F2 activates `checkpoint` by default or makes `enforce` pass. Installed-runtime acceptance must verify flat/batch/nested/async event identity, whether session files appear before `started`, Windows path canonicalization and unavailable advisor files.

Focused Node coverage: `.agents/tests/test_advisor_reconciliation_f2.mjs` (existing CI glob). No new agent, service, extension, workflow state machine or event journal.

## V3.1.1 Hotfix F3 — One-shot collection success versus incomplete attempt

A known incomplete collection **never acknowledges** an opted-in review. The reconciler persists scan watermarks, concerns observed so far, a diagnostic `checkpoint.collection` summary and explicit known gaps, but **does not create** `checkpoint.reconciliation.completed: true` or move `pending_review` to `acknowledged`. The CLI returns `status: collection_incomplete` with a **nonzero exit code (3)** for `reconcile`/`review` and the review remains pending. This includes absent inventory, unmapped F2 native dispatch, unsafe/missing child sources, unknown advisor state, malformed JSONL, submitted invalid result-contract evidence, transcript drift and (for checkpoint mode) unavailable Git workspace snapshot. Operators may repair the source and rerun the same pending event; the retry scans only newly available or unconsumed source bytes using the existing bounded watermarks and deduplicating concern fingerprints. No periodic watcher, new agent, new workflow state or extra durable ledger is introduced.

Only when `known_gaps` is empty does the CLI **atomically** store `checkpoint.collection: {status: complete, sessions_scanned, known_gaps: []}`, a receipt bearing `collection_status: complete` and zero scan/dispatch-gap counts, and the matching `pending_review.state: acknowledged`. A same-event call then returns `already_reconciled` without rescanning. Subsequent late transcript changes are detected read-only by `check` and the existing terminal guard; they do not auto-collect.

The existing manual `collect` remains an **explicit diagnostic/recovery operation**. It invalidates the prior receipt, and for a currently acknowledged checkpoint with matching invocation, reopens the same reviewer obligation as pending so a new `reconcile` can be attempted; no synthetic reviewer event is created. A legacy pre-F3 completed receipt without `collection_status: complete` **cannot** pass checkpoint verification or downstream dispatch verification. It requires explicit recovery rather than silent automatic migration.

At the accepted-review boundary, the collector upgrades `advisor_state: unknown` to `enabled` **only** when an actual validated advisor JSONL transcript appears; absence never implies `disabled`. Missing `metadata.raw_context.agent_outputs` is an optional accepted-result hint omission, not a verified-native-dispatch gap, while *malformed* supplied result-contract records remain blocking. F2 native expected dispatch IDs are not cleared or certified exhaustive.

`check` now includes `mode`, `collection`, and `coverage_certified: false` to distinguish:
- `observe`: diagnostic, no completion enforcement;
- `checkpoint`: may return `pass` only with a current successful known-source receipt and evidence-backed triage; **does not certify exhaustive native OMP coverage**;
- `enforce`: still refuses a certified `pass` with `omp_runtime_certification_not_implemented`.

CI covers negative and recovery paths as well as existing regression suites. **Runtime smoke on the user's installed OMP version is still required** to certify hook delivery/timing and advise emission/settlement. No historical workflow is silently migrated to checkpoint, and checkpoint is not automatically enabled by this patch.

## Advisor Reconciliation Report — standalone HTML snapshot (human-readable, non-authoritative)

The one-shot CLI writes a **single latest offline HTML report** in the workflow evidence directory:

```text
.agents/orchestration/runtime/<workflow_id>-evidence/advisor-reconciliation-report.html
```

This is a deterministic, versioned `advisor-reconciliation-report/v1` **presentation projection** derived from persisted `advisor-concerns.json` and workflow runtime. It uses a checked-in vanilla HTML/CSS/JavaScript template with embedded, safely escaped JSON. It opens via Chrome/Edge `file://` without a local server, CDN, network fetch, bundler, or LLM generation. The browser cannot write ledger/runtime data or change a disposition.

After ledger persistence, the CLI automatically generates the latest HTML on completed/incomplete `reconcile`/`review`, accepted `decide`, or explicit diagnostic `collect`. Each response preserves `report_ref` and `report_status`. Same-event `already_reconciled` never rescans or rewrites either artifact. Explicit exports do not trigger collection:

```bash
node .agents/scripts/advisor-reconcile.mjs report --root . --workflow-id <id>
node .agents/scripts/advisor-reconcile.mjs report --root . --workflow-id <id> --format html
node .agents/scripts/advisor-reconcile.mjs report --root . --workflow-id <id> --format md
```

`--format md` is only valid with `report`; it produces legacy `advisor-reconciliation-report.md` on demand and does not modify the latest HTML. Existing Markdown artifacts from earlier runs need not be deleted.

**View contents.** Workflow identity/state/review cycle; generation timestamp and persisted-ledger SHA-256; registered/scanned known sources; collection gaps; reviewer obligation; receipt **recorded/invalidated** flags; status totals; material outstanding count; every concern with original advisor note, source `record_key`, severity, target, impact, proposed action, decision reason/owner, approval reference, evidence path/hash, and revalidation state. Status labels `RESOLVED`, `SUPPRESSED`, `NEEDS_REVALIDATION`, `DEFERRED`, etc. are derived using the existing ledger disposition/outstanding rules. `SUPPRESSED` is a recorded waiver, **not a fix or independently certified approval**.

**Coverage and authority boundary.** The projection always has `coverage_certified: false`, scope `registered_known_sources_only`, and `authorization: not_evaluated_in_report`. Incomplete/unverified collection with zero concerns is explicitly **not a clean result**; a recorded receipt does not prove current checkpoint eligibility. Only the authoritative ledger and read-only `check`/guard verify current completion rules. The report is not a checkpoint input and changes no workflow state, approval rules, OMP lifecycle, schema, or dispatch routing.

**Raw source policy.** Snapshot embeds extracted plain-text notes and references, never complete JSONL/Markdown transcripts or unrestricted runtime fields. A source `record_key` is a provenance identifier, not a filesystem path. Verified top-level workflow evidence may have a safe local link; other sources require explicit user-selected File Picker input and viewer previews only first 128 KiB as inert text. If HTML is copied, source links may not remain available. There is no background refresh; re-run `report` to see newer persisted ledger data.

**Failure and retention.** A renderer/template/permission failure **after successful ledger persistence** returns `report_status: failed` with a diagnostic without changing reconciliation/decision result or exit code. An explicit `report` exporter failure exits nonzero and can be retried without rescanning. HTML replacement uses a workflow-local lock, persisted-ledger refresh, bounded stale-input retries, temp-file cleanup, and atomic rename; latest canonical HTML is explicitly retained by terminal manual prune, while unrelated HTML and temporary files remain prune-eligible. A `check` or `summary` command never loads the template or writes the report.

Browser `file://` behavior and local security restrictions should be smoke-tested on the installed Chrome/Edge version; Node contract tests alone cannot certify installed-browser acceptance.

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
