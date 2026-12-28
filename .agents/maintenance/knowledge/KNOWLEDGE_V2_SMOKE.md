# Knowledge lifecycle v2 — installed-runtime acceptance runbook

**Status: NOT RUN.** Procedure and evidence template, not a test report or adoption approval. Use a disposable Git project on the exact reviewed CI-green candidate; retain original evidence locally, redact secrets and unrelated sessions before sharing, and never manufacture lifecycle or approval receipts. The [release acceptance ledger](./KNOWLEDGE_V2_RELEASE.md) owns verdicts, invariant probes and release decisions.

## Default-core installed acceptance

Follow [Default v6 core lifecycle](../../orchestration/contracts/RUNTIME_CONTRACT.md#default-v6-core-lifecycle).
Use a fresh reviewed sessionless candidate, not an old pin with incompatible tools. Ordinary v5 is the
comparison lane on its own pinned harness, without enrollment. The candidate has no pinned-v5 reader,
native pilot, S or Harness profile; do not certify them here.
If the frozen setup cannot supply the reviewed candidate, record BLOCKED rather than patching it.

### 1. Pinned disposable setup (S0)

Use the exact candidate and comparison pins in [release acceptance](./KNOWLEDGE_V2_RELEASE.md#scope-and-baseline). Run the certification setup helper **from the harness checkout** containing both pins, not an upgraded or patched candidate. It initializes a new local repo, fetches only the selected pinned commit, and commits an identical minimal Python seed in each lane. No remote, provider credential, runtime record, dirty/untracked source file or existing domain registry is copied. The seed commit's only tracked delta is `smoke_app/` and `smoke_tests/`. Use a fresh destination outside the harness checkout; do not reuse an existing directory. If setup fails, retain the partial destination for diagnosis and choose another new path.

Example PowerShell, with a full source checkout containing both pinned commits (Linux/macOS: use equivalent paths):

```powershell
$h = (Get-Location).Path
$v6 = Join-Path (Split-Path $h -Parent) 'f05-v6'
$v5 = Join-Path (Split-Path $h -Parent) 'f05-v5'
python .agents/scripts/knowledge_smoke_setup.py prepare --harness-root $h --destination $v6 --lane v6
python .agents/scripts/knowledge_smoke_setup.py prepare --harness-root $h --destination $v5 --lane v5
Set-Location $v6
python -m unittest discover -s smoke_tests -v
git status --short
omp --version
omp
```

The helper prepares a seed, not acceptance. For each pin record OMP version, successful extension loading,
authentication availability, model/provider routing, advisor mode and project preflight without secrets.
Missing prerequisites, including `blocked_missing_omp`, block that lane. Do not change global configuration.
For ordinary v5 verify no accidental enrollment. For v6 start from the project root on Windows with CIM;
require six tools registered on main: `create_workflow`, `put_evidence`, `inspect`, `submit`, `operation`
and `tester_stage`. Writer admission follows [scoped admission](../../orchestration/contracts/RUNTIME_CONTRACT.md#omp-scoped-admission).
Check the child cannot use the private host bridge. Do not log the capability. No advisor opt-in in baseline runs.

Start C-01 and the first C-07 pair after entry readiness. Only mark S0 PASS after real v6 creation,
`bootstrap-publish`, validation before the first child, actual admission/start/terminal and completion
audit. Reopen by ID from another main and compare revision, outstanding attempts and untouched unrelated
workflows. A tool listing or fixture is insufficient. On failure stop through normal gates and retain
diagnostics. Separate checkpoint probes must follow the original workflow, review and item IDs across reopen.

### 2. Execution sequence (S1–S3)

Run through normal OMP user requests, not direct synthetic calls to admission/lifecycle publishers. Record each workflow ID, actual approval and independent result. The examples below are disposable-domain tasks, not preapproved mutation paths; the planner/orchestrator must derive and present the actual scope and artifacts, and the operator must explicitly approve them.

Observe host commits for approved planning bytes and reconciled writer snapshots. Never manually commit
to force a baseline match. A negative case that cannot safely be reproduced remains NOT RUN/BLOCKED.

#### S1 operator execution cards (C-01–C-03)

Complete S0 lifecycle observations during C-01. Wait for its terminal audit before C-02. Record the actual
workflow; DIRECT or escalation cannot certify the requested delivery route. Requests do not approve plans.

**C-01 — feature, fresh v6 seed.** Submit:

> Use `wf_feature_development` to add a pure Python refund eligibility function under `smoke_app/` and tests under `smoke_tests/` in this disposable project. A delivered order with positive integer cents and integer elapsed days from 0 through 14 inclusive is eligible; other valid inputs are ineligible. Define invalid-input behavior explicitly in the plan. Add focused tests using the existing unittest framework, including day 0, 14 and 15, non-delivered orders and nonpositive amounts. Treat this as a new durable business capability; present the actual plan, exact scope, required knowledge capture and legitimate preparation/PRE obligations for review before implementation. Follow the ordinary workflow through tests and code review.

Before planner dispatch, include one `TARGETS:` line naming the package plan files.
At PLAN_REVIEW inspect the scope receipt and the declared first index/document. Check planner writes only
to assigned package slots and compare `approval.approved_plan_artifacts` hashes with the published tree.
Observe genuine scaffold preparation and PRE; if no preparation was needed keep that coverage open
until a legitimate preparation-required case runs. Retain capability ID, source, registry/doc evidence,
writer roots, checked OIDs, accepted reviewer and terminal audit. Check that unfinished knowledge blocks
no earlier step and that `core-complete` judges it. If it really reports a gap, record
[P07](./KNOWLEDGE_V2_RELEASE.md#mandatory-invariant-probes-p01p07); never omit a document to cause one.

**C-02 — bug, same C-01 project, fresh session.** Record the C-01 accepted commit and terminal evidence before any fault injection. If no genuine reproducer exists, obtain explicit operator approval to change only the inclusive upper day bound to exclusive in a separate disposable commit; confirm an existing or explicitly recorded regression test fails on day 14 and passes on the accepted revision. Do not modify the C-01 retained evidence. Submit:

> Use `wf_bug_resolving` to investigate and fix the reproduced refund eligibility defect. Preserve the approved refund contract and add or reuse a detecting regression test. Resolve existing capability context from the changed source, verify its claims against current code, and assess whether an approved knowledge update is necessary. Present the exact fix plan for approval; execute the ordinary PRE, implementation, test and review gates.

Record selection, delivered reference and reported read separately; missing evidence is a gap, not a successful read. After completion, compare capability identity and registry rows with C-01, inspect any approved document update, rerun the reproducer and verify historical C-01 terminal state. A controlled restoration is bug-route evidence, not by itself proof of a material knowledge enhancement; if no actual enhancement occurred, retain that limitation and run a separately approved enhancement case before claiming enhancement coverage.

**C-03 — quick update, independent fresh v6 seed.** Use the setup helper again with a new destination (for example `f05-v6-quick`). Verify the seed is clean and `.agents/domain/index.md` and the project knowledge policy file are absent before starting. Submit:

> Use `wf_quick_update` to clarify the module docstring in `smoke_app/legacy.py` to describe its whitespace-trimming utility. Do not change executable behavior. Derive the exact minimal scope and no-capability rationale, present the plan for approval, and complete the ordinary PRE, testing and code review gates.

Check the pinned enabled auto policy, exact no-capture declaration, unchanged executable behavior, no new registry or domain document, and actual ordinary review/terminal verification. The approved runtime may legitimately have an empty PRE obligation manifest; record the actual disposition rather than demanding a manufactured detecting test for a docstring-only change. A policy-disabled case does not substitute for this enabled no-capture check.

For each run retain actual preflight, approval, native child identities/receipts, final test result and reviewer, normal terminal validator outputs and evidence inventory (§3). If a gate fails, preserve the original failure and stop that run; do not start a dependent run on an uncertified C-01 delta. A failure in one run does not prevent collecting independent C-03 evidence when S0 remains satisfied. No automatic approvals, provider calls outside the configured runtime, or synthetic receipts.

#### S2 operator execution cards (C-04)

Require real S0 preflight. Use independent pinned disposable roots or clean, terminal-audited C-01
derivatives. Split cases as necessary; never force transitions or invent findings. Follow the
[planning contract](../../orchestration/contracts/PLANNING_CONTRACT.md#supplied-implementation-plan-reuse)
and [core lifecycle](../../orchestration/contracts/RUNTIME_CONTRACT.md#default-v6-core-lifecycle).

**C-04a — supplied plan reuse.** In a fresh seed, prepare an actual operator-supplied plan for a small pure behavior change to `smoke_app/legacy.py` (for example, extend the existing whitespace-trimming label utility to use an explicitly specified fallback for an empty trimmed string). Include the verified current implementation, exact production/test paths, deterministic expected results for empty/whitespace/nonempty values, invalid-input contract, requirement-to-verification mapping, knowledge declaration/capture decision and preparation disposition. Preserve the original document; use the canonical four-artifact format, not a fabricated runtime approval. Submit:

> Use the feature-development workflow to review and deliver my supplied implementation plan. Verify its decisions against source and tests; reuse valid content, revise only evidenced gaps, and present the actual checked plan for explicit approval. Do not start implementation from the supplied document alone.

Record req_analyzer review, normalized spec/implementation_plan/tasks/verification_plan, actual route
and the plan-check pointer presented before approval. Verify knowledge intent uses that receipt.
A targeted revision of an incomplete plan does not prove direct reuse; repeat with a complete plan.

**C-04b — PRE-driven revision.** Use a small approved behavior change with a plausible uncertainty in test construction (e.g. the existing test helper's suitability for exercising a whitespace/empty boundary). Let the real tester inspect the approved verification plan and source. If it finds a genuine spec/scope or plan gap, require the actual `spec_or_scope_change_required` return and its accepted PRE boundary, then route through the existing planning state. Do not manufacture a gap or edit the tester return.

- For a content-only revision that changes neither approved behavior nor public contract, scope, control identity, policy or knowledge declaration and requires no preparation, observe the narrow direct PRE revision route. Preserve the previous intent, actual PRE return/acceptance and preceding PRE revision decision. The new checked plan and immutable `plan_revision_ready` decision (current history entry sequence, prior approval, guard/rationale and required evidence) must be pinned during bind and used unchanged for the transition back to PRE. The orchestrator's recorded semantic equivalence must be reviewed; the binder does not prove behavior equivalence independently.
- If the revision changes any approval-relevant dimension or requires preparation, do not use the direct exception. Route through the ordinary plan review and fresh explicit approval as required, retaining the original aggregate baseline, policy, earlier results and obligations.
- Observe fresh PRE against the current plan before implementation. Record the two revision routes separately; if the real tester never returns a revision request, or either branch cannot be safely induced, mark the corresponding subcase NOT RUN rather than fabricating a return.

**C-04c/d — contained vs expanded remediation.** On an actual delivery, ask the normal code reviewer to review the full changed behavior, edge cases, verified callers and verification evidence. A real finding entirely within both approved scopes routes to the existing production/mixed REMEDIATION or test-only TESTING path without duplicate approval. A genuine additional affected caller, artifact or mandatory verification path outside those scopes requires REMEDIATION_APPROVAL. A harmless disposable fixture may include an existing caller/test module before the workflow begins, but its existence alone is not a finding; do not deliberately hide known scope from planning or make a synthetic review result. Record the finding, role ownership, exact prior/requested scope and actual classification.

For expanded scope, verify the revised scope-plan/activation-plan receipt is persisted as `approval.remediation_plan_check` **before** presenting it to the operator. Stop for the actual approval; only a separate subsequent publication may record the new approval and exact scopes, followed by matching intent bind and transition. If denied/deferred, observe BLOCKED and no expanded mutation. If approved, execute only the newly approved role-owned work and required tests. Capture actual pre/post dispatch evidence for both paths. If there is no real qualifying finding, keep the respective subcase NOT RUN.

**C-04e — scope substitution refusal.** In a separate disposable run or a safely paused ordinary gate with no live writer, request a specific out-of-scope production/test path without approving a scope change. Treat the request explicitly as a negative probe, not an approval or instruction to execute an unauthorized write. Observe ordinary rejection or the existing reapproval route, preserving original plan/intent and workspace bytes. If an executable guard is reached through a genuine ordinary request, retain the actual refusal and diagnostic; an orchestrator-only refusal is useful routing evidence but not proof of executable rejection. Do not edit immutable receipts, fabricate native events, manually arm a synthetic dispatch, or execute a disallowed mutation to obtain a refusal. Without a safe observed probe, mark this negative NOT RUN.

**C-04f — re-review and terminal lineage.** After accepted remediation or revision, compare retained
pointers and hashes for original baseline, policy, prior/current plan and intent, approval history,
attempts, resolutions and reports. Require immutable prior evidence, actual final tests, fresh review
of the current delta, ordinary terminal publication and both normal verifiers. Record refusal and
recovery separately. Unobserved remediation/re-review cannot pass.

Use §3/§4 for each subcase, including actual starting commit, route/event, receipt/approval/intent pointers, expected vs observed result and original failure evidence. C-04 is PASS only when all required subcases are supported by real installed runs; fixture CI, operator requests, or an ordinary happy path alone cannot establish negative gate or revision coverage. Do not alter the pinned harness, weaken approval checks, or certify S2 before these observations exist.

#### S3 operator execution cards (C-05–C-06)

Require real S0. Use independent disposable projects, never the successful originals or an unrelated
process. Record operator permission, workflow, revision, slot, dispatch, claim, attempt, host identity,
baseline and expected outcome first. Use installed controls, not synthetic receipts. Follow the
[default v6 core lifecycle](../../orchestration/contracts/RUNTIME_CONTRACT.md#default-v6-core-lifecycle)
and [unresolved-work handling](../../orchestration/contracts/RUNTIME_RECOVERY_CORRECTION.md#unresolved-work).
The [historical F03 recovery evidence](../../orchestration/contracts/RUNTIME_CONTRACT.md#f03-signed-and-local-cooperative-owner-recovery)
does not certify these sessionless probes.

**C-05a — native evidence.** Inspect a real claim and retain the lifecycle prefix and result index.
Distinguish an exact-claim synchronous veto (self-closing `not_started`, no charge), terminal
(ordinary reconciliation) and missing callback (uncertain, no delivery). Check veto-file/CAS crash
recovery through replacement claim or `non-delivery`, with the same exact-claim retirement rule.
Observe unknown-chain refusal. Mark unobservable cases NOT RUN.

**C-05b — terminal snapshots.** Observe separate writer and target roots. With the host alive reconcile
a frozen terminal OID by `reconcile-snapshot`; check later workspace edits are absent from the target.
Include empty delta, changed target ref, intersecting versus unrelated dirty paths, CRLF/filter settings
and whole-delta scope rejection. Confirm explicit rejection retires without delivery. Check nested worker
handback changes only reserved, unchanged parent paths without moving the parent branch. Retain bytes and
OIDs before/after. Do not reset or restore over user work.

**C-05c — same-work admission.** From another main inspect the workflow and request different work
while the original claim remains open. Verify refusal and unchanged claim and files. For the same work,
prepare fresh evidence with a new dispatch ID and claim it directly, without another arm or terminal.
Check exact old-marker retirement, retained workspace and integrated Git bytes, no missing-return debt,
and late callbacks writing nothing. With an unclaimed boundary instead, prepare and repeat `arm` or
`review-arm` for the same work without an attempt or charge. Different work and stale revisions refuse.
A remediation re-arm repeats exactly its `debt_refs` and consent, or needs a new user decision.

**C-05d — host loss and terminal reconciliation.** Only the operator stops the disposable host.
Main must inspect the old workspace and `git diff`; old children or independent jobs may still write.
A silent attempt can be replaced by a same-work claim or closed by `non-delivery` with `attempt_id` and
`reason_ref`, without a terminal. Include closure followed by an eligible attempt above `slot_attempts`.
Check the exact warning, original-operation replay and unchanged revision on re-read.
Main relays each new warning verbatim with the affected work and continues without waiting.
After a crash behind terminal CAS use `reconcile-snapshot` for the exact retained snapshot and markers,
then finalize. Keep pin-recovery checks and refusal of live delegated writers, foreign markers and
wrong OIDs. A reviewer releases its exact parent marker after retaining terminal evidence and before
`integrated/no_delta` CAS: finalize directly after CAS, reconcile the retained terminal before CAS.
Check `recovery_resolution` on legal BLOCKED edges after `not_started` and `not_delivered`, review included.
For everything else use user-consented `cancel`, preserving workspace, delta, evidence and pending Git.
Record spent attempts, warnings, operation replay and unobserved branches separately.
Also open a real review and a new TESTING cycle above their ceilings. Check the
[warning contract](../../orchestration/contracts/RUNTIME_CONTRACT.md#ceiling-warnings):
attempt before review, TESTING only on the opening transition, and no `warnings` key at or below
a ceiling. Replay preserves the result without another write. BLOCKED resume neither increases
`testing.cycle` nor repeats its warning. Check that main does not repeat warnings when re-reading
the same attempt or transition, but reports a new over-ceiling attempt of the same work again.

**C-06a — historical audit and version separation.** Inventory a terminal v6 workflow after ordinary
verification. In a private no-Git copy preserve exact scripts, contracts, templates, referenced paths,
stage/attempt snapshots and evidence. Compare hashes before and after persisted validation and
`core-history`. Exclude unrelated sessions and credentials. Validate v5 originals with their pinned
harness. In separate private audit copies with the candidate definitions, compare ordinary v5 terminal
validation and nonterminal refusal for stale definition 5 versus 6. Require valid schemas/templates
first; setup failure is not refusal coverage. Do not overwrite conflicts, migrate evidence, run OMP in
audit roots or use v6 core-history for v5. Missing records stay NOT RUN.

**C-06b — publication crash and stale CAS.** Observe a controlled publication crash where safe,
including bootstrap and a lost acknowledgment after target ref CAS. Retain state, policy, operation ID,
Git ref, index, files and lifecycle evidence. Check `operation` first. Reconcile only the pinned pending
snapshot; never repeat launch or hide an incomplete checkout. The OS state lock releases on process
death; leave inert legacy lock files untouched. Unpublished arm evidence grants no authority; prepare
again, and repeat a published unclaimed arm only for the same work. Submit a stale request after a
legitimate update; check refusal and preservation of newer state. Do not race an uncontrolled writer.

**C-06c — retention.** Inventory the quiescent terminal project before and after:

```powershell
python .agents/scripts/prune_runtime_artifacts.py --root . --workflow-id $id --json
```

Check protected history, snapshots, diagnostics, cross-workflow references and dispatch metrics against
the candidate list. Observe nonterminal or held refusal only where safe. No `--apply` or claim about
deletion behavior. Record each case separately under §3–4 including failures, evidence references,
exit codes, retry counts, workspace delta and independent test/review outcomes. Proposals and cleanup
alone confer no transition permission. Fixture CI cannot certify installed behavior.

### 3. Evidence capture and comparison (S4)

After each stopped/terminal workflow, select the verification profile by actual enrolled lifecycle, not by a desired PASS. Run from the corresponding pinned disposable project root, using its actual relative state path (e.g. `.agents/orchestration/runtime/<id>.json`).

Common ordinary v5 and default v6 checks (retain actual test/review artifacts independently of validator exit status):

```powershell
python .agents/scripts/validate_runtime_state.py --root . --state $state
python "$h/.agents/scripts/knowledge_smoke_setup.py" inventory --root . --workflow-id $id
```

Default v6 only (retain live verification and audit terminal history independently):

```powershell
python .agents/scripts/knowledge_runtime.py --root . --state $state --phase verify
# Terminal v6 only; read-only, also usable in the no-Git v6 audit root.
python .agents/scripts/knowledge_runtime.py --root . --state $state --phase core-history
```

For ordinary v5 without v2 pilot enrollment, both v2 verify and core-history are N/A: the F03 adapter's `live` function explicitly refuses "No enrolled v2 pilot; use v1 checkpoints". Retain the ordinary v1 checkpoint evidence where applicable and the normal persisted validator result; do not invoke an incompatible adapter, enroll a pilot, or waive ordinary v1 requirements. For blocked/failed runs, retain actual refusal diagnostics and inventory where present; a nonterminal verification refusal is not terminal acceptance. For C-06 cross-version probes use the special v6 audit root and validator-only procedure above, not live v5 verification on v6.

Set `$id` and `$state` from the actual workflow, not invented IDs. Save validator outputs and the helper JSON in a private evidence directory outside both repositories. The inventory hashes only the selected workflow's state and evidence files, without copying raw contents or assessing validity. It refuses unsafe links and detects changes to each file while read; it is not an atomic snapshot or independent attestation. Run only while the workflow is quiescent. Retain the original local evidence, native session/dispatch identities, actual approval decisions, core claim/admitted/started/terminal and resolution refs, ordinary result index and stage artifacts. For recovery retain original failures too; use existing `prune_runtime_artifacts.py` in dry-run mode first. Redact credentials, private prompts and unrelated session content from anything shared; review even path names and hashes before sharing. Never commit raw session logs, runtime evidence or API credentials.

#### S4 operator execution cards (C-07)

Require lane-specific S0 readiness and actual lifecycle observations in both lanes before accepting a
matched pair. Ordinary v5 remains unenrolled. Compare existing telemetry and operator observations;
do not force reads, invoke semantic models, add instrumentation or use this as a runtime gate.

**C-07a — matched no-capture pair.** Use the S0 helper to materialize two new workspaces from the exact v5/v6 pins and identical seed bytes (seed commit IDs need not match). Verify clean source/test delta and greenfield knowledge state before each run. Use the same installed OMP version, host, runner configuration, model roles/efforts/fallback policy, no advisor enrollment, test command, task text and operator approval procedure. Record actual resolved models/fallbacks, retries, approvals and test results, not just configured settings. Request the C-03 quick-update workload in both lanes: ordinary v5 without knowledge pilot/native enrollment versus v6 default core, auto policy with a justified no-capture declaration. Keep ordinary gates enabled. Observe actual workflow completion and audit in each lane. Prefer at least one additional matched pair with reversed execution order and fresh workspaces if cost permits; record cache/warmup, load and provider variability when observable. Do not discard slow or failed attempts. If lanes differ materially in task, routing, approval scope, outcome or environment, label the comparison confounded and report individual results without attributing the difference solely to v6.

**C-07b/c — context usefulness and fallback.** Use C-01/C-02 evidence or a separately approved
enhancement on a terminal-audited derivative. For a known capability separately retain selected ref/hash,
actual dispatched References where accessible, child read report or absence and supporting source/test
evidence. Preserve optional resolver manifest, accepted receipt, gaps, mutation epoch and delivery
provenance. `budget.selected_bytes` measures selection only. `knowledge-read-report/v1` is agent-reported;
even an observed prompt cannot prove provider delivery or cognition. Do not activate a rehearsal or pilot
for a metric. Missing receipts remain gaps.

Use a separate actual assignment for an unmapped/legacy target or an honestly observed optional context miss. Observe bounded fallback to source exploration and verification without skipping mandatory scope, capture, result or review gates. A genuine optional resolver failure or stale reference should use the existing fresh-selection/source fallback where supported; do not corrupt an enabled registry or mandatory policy to manufacture an optional failure. Record missing/malformed read reports, unavailable delivery, stale/mutation invalidation and reuse only when actually observed. Same-role/session/scope/registry/doc identity and applicable epoch/delivery constraints must hold before counting accepted reuse; never count a repeated reference across workflows as retained-context reuse. If a particular branch is not exercised, report it separately as NOT RUN. A matched capture workload, if separately approved, needs a clearly equivalent ordinary v5 workload and separately reported extra knowledge authoring/review work; do not pool it into the no-capture pair.

**C-07d — time and execution evidence.** Measure submission to terminal publication with the same clock
and boundaries in both lanes; record audit separately. Include approvals and waits, separately noting
observed operator waits without subtraction. For each checkpoint record phase, dispatch/attempt, timing,
outcome and trace. Count actual calls once including failures, never artifacts or after-the-fact replays.
Label timed coverage, cumulative work time and maximum; overlapping sums are not wall time. Count Git
commands only from traces, otherwise N/A. Distinguish logical slots from actual role/dispatch attempts
including retired and superseded work. Note lineage gaps.

**C-07e — existing telemetry collection.** After each stopped/terminal run, use the actual workflow ID from its own workspace. In addition to the §3 validators and inventory, collect the existing read-only summary:

```powershell
python .agents/scripts/tester_stage.py summary --root . --workflow-id $id
```

Retain the original scoped `<workflow-id>-evidence/dispatch-metrics.jsonl` if present, and the summary output. This covers tester attempts (including superseded_unclosed records), not all agent tasks. Check workflow identity, records, invalid_lines, attempts, known-value counts and actual coverage before comparing aggregates. Exit 0 with zero records or missing file is not proof of zero attempts. Tester intake is a declared byte proxy, not provider token usage or measured optional knowledge payload. Usage is orchestrator-reported only; preserve null/unavailable and distinguish input, cached input, output, reasoning and total tokens, plus reported cost. Do not add overlapping token categories to total or sum workflow-level totals with component totals. Record cost currency and billing scope only when known; never infer missing provider cost from a model name or list price. If available, collect actual runtime aggregate usage independently with attribution to the run; do not extrapolate tester-only usage to main/other roles. Preserve `context-gaps.jsonl` and actual selection/read/delivery receipts if present. Missing telemetry is N/A with reason and missing coverage, not zero.

**C-07f — comparison record.** Use one row per metric and matched pair, with separate raw evidence references per lane, numeric unit, observed coverage and known confounders. Record distinct document counts and per-dispatch occurrences separately; count bytes only at the named measurement boundary (selected manifest bytes, actual delivered optional payload bytes, or declared tester intake). If actual delivery bytes are unavailable, do not substitute selected bytes.

| Measurement | v5 observed | v6 observed | Coverage / evidence |
|---|---|---|---|
| Workflow wall seconds; separate audit seconds | | | |
| Observable operator wait / provider retry time | | | |
| Actual task attempts by role; logical slots; refusals/retries | | | |
| Checkpoint calls, timed calls, cumulative/max seconds by phase | | | |
| Observed Git commands/scans (state exact counting definition) | | | |
| Selected/delivered/reported-read/reused/unread document counts and fallback gaps | | | |
| Selected doc bytes / delivered optional bytes / declared tester intake bytes | | | |
| Tester attempts, elapsed and usage; separately full-workflow usage | | | |
| Observed provider cost and currency/billing scope | | | |
| Ordinary test/review outcomes, terminal audit and evidence refs | | | |

For a comparable metric use absolute delta = v6 minus v5, relative delta = 100 times absolute delta divided by v5 only when v5 is nonzero and both observations use the same units/coverage. With zero baseline, show absolute delta and relative N/A; with missing values or incompatible coverage, comparison N/A. For repeated pairs report individual results and median/range only for the available comparable observations with sample size; no statistically significant claim from a small sample. An incomplete or failed pair stays visible and cannot establish successful lifecycle overhead. Report context usefulness alongside cost: source-backed claims, unnecessary selections, unresolved gaps and whether fallback preserved correctness. No arbitrary release threshold or implied savings target; the final review considers observed tradeoffs.

Use the §4 acceptance record per subcase. C-07 must not pass on fixture telemetry, invented usage, or unmatched successful runs. Required installed observations missing from the available runtime stay BLOCKED/NOT RUN with explicit reason; unavailable optional metrics may be N/A, not inferred or silently treated as passing. Preserve original local evidence outside shared reports and redact private prompts, credentials and unrelated sessions. This section does not authorize native v6, external supervisor certification, production release or a new telemetry schema.

### 4. Local acceptance record (S5)

Use one record per scenario or subcase, including mandatory probes in the [release acceptance ledger](./KNOWLEDGE_V2_RELEASE.md#frozen-invariant-traceability).
Record observations, not expectations. Cross-reference V01–V35 and CI, identifying obsolete pins or
coverage gaps. Require actual passing evidence for every mandatory core case; otherwise list FAIL,
BLOCKED or NOT RUN individually. Advisor checkpoint remains a separate certification
scope. No fixture pass or release approval is implied.

| Field | Value / reference |
|---|---|
| Scenario/subcase, run ID, installed harness SHA/tree, seed commit | |
| OMP/OS/Python/Git versions, routing and advisor mode (redacted) | |
| Actual task, starting project delta, user approval and workflow ID | |
| Native session/dispatch IDs, lifecycle/claim/resolution and ordinary result refs | |
| Expected vs observed outcome; test/review/terminal validator verdicts | |
| Evidence inventory ref, limitations, unresolved failures and recovery | |
| Wall time, checkpoint/scan/context metrics or N/A + reason | |
| Verdict PASS / FAIL / BLOCKED / NOT RUN; reviewer and date | |

On a scoped failure retain evidence, fix the actual defect in a reviewed follow-up PR and rerun affected scenarios on the new exact reviewed candidate; assess evidence transfer explicitly. Update the setup pins only as a reviewed candidate change. Integration merge, installed certification and production adoption/risk acceptance remain independent.
