# Knowledge lifecycle v2 — installed-runtime acceptance runbook

**Status: NOT EXECUTED.** This is a procedure and evidence template, not a test report or activation approval. Use a disposable Git project with the exact candidate harness installed. Retain the original runtime evidence locally; redact secrets and unrelated session content before sharing a report. Never manufacture native lifecycle or approval receipts.

## 1. Preparation

- Record the candidate harness commit, installed OMP version and OS, Python and Git versions, configuration/extension loading, and actual model/runner configuration (no API keys).
- Verify CI for that commit. Use a clean disposable repository with at least one commit, no hidden/unmerged Git index entries, no existing domain index or knowledge config for the greenfield case. Keep runtime artifacts ignored using the existing harness convention.
- Independently approve native v2 pilot and advisor checkpoint enrollment. Do not alter the user's actual project or resume a v1 workflow for the smoke.
- Follow the canonical [pilot runtime contract](./contracts/RUNTIME_CONTRACT.md#project-knowledge-v2-runtime-pilot) and [native subpilot contract](./contracts/RUNTIME_CONTRACT.md#omp-native-knowledge-subpilot-batch-h). Bind using the actual main session, initialize the journal and arm reserved logical dispatch IDs. Never invoke fake lifecycle events or manually forge a journal entry.
- Keep native dispatch serialized. Use existing role assignment, approval, PRE/testing, result and review gates. If OMP does not expose the expected task/lifecycle hooks, stop this scenario and mark BLOCKED. Do not weaken guards or switch to manual pilot and call it native.

## 2. Required scenarios

Run normal workflow requests through the installed orchestrator; the example feature is a small pure function for refund eligibility (no real payment effects). Use the project's existing language/test framework. The exact domain and names may differ; keep equivalent obligations and evidence.

| ID | Task and expected observable result |
|---|---|
| I-02a | New durable capability: introduce refund eligibility with a documented invariant and a test. Auto policy is pinned while the registry is missing. Plan explicitly approves production, verification, first index and capability doc. PRE may leave capture pending only under approved schedule; the writer fulfills it before final testing/review. |
| I-02b | Verify each actual mutation has a distinct pre-dispatch baseline reference, native ID, terminal event and accepted result. Review readiness corresponds to actual reviewer dispatch. Completion verifies, index has exactly the intended row, document has the required history and verified business rules. |
| I-03a | In a new workflow/session, enhance the same rule. Resolve the affected source to the existing capability doc, deliver the ref through the ordinary References section, obtain actual-read report when supported and verify claims against current source. Record missing delivery binding as a gap, not a successful read. |
| I-03b | Complete the enhancement without a duplicate capability or unnecessary index change. Show the relevant doc update and tests. Historical first-workflow receipts must still validate. |
| I-04a | Separate disposable legacy-only change: no index/config; choose justified legacy deferral or non-capability rationale. No forced empty registry or broad legacy scan. |
| I-04b | Revision: after an accepted mutation, revise mapping or promote a prior rationale on new evidence and explicit approval. Preserve prior intent/result references and original aggregate baseline. Reject unapproved mutation or rollback of fulfilled knowledge. |
| I-04c | Exercise a controlled remediation/retest after review. Invalidate old review, reconcile new native result and require fresh readiness/actual review before completion. |
| I-04d | Negative cases in disposable runs: missing native terminal event, mismatched baseline, writer overdue, out-of-scope mutation or post-review drift. Record the actual refusal or blocked checkpoint. Do not fabricate a runtime event to make a test pass. Test unsupported parallel/nested task refusal if the workflow permits attempting it safely. |

A negative scenario that cannot safely be induced on the real runner remains NOT RUN or BLOCKED, with the reason. Fixture coverage may support diagnosis but does not replace required live evidence. A failed child with mutations requires ordinary reconciliation and recovery; a passed knowledge result does not imply successful tests or implementation.

## 3. Evidence checks

For each actual completed native workflow, retain the runtime state and referenced evidence before any pruning; verify using existing commands from project root (replace placeholders with the actual relative state path):

```bash
python .agents/scripts/knowledge_runtime.py --root . --state <runtime-state-path> --phase verify
python .agents/scripts/validate_runtime_state.py --root . --state <runtime-state-path>
```

These read-only checks validate persisted evidence, not actual provider delivery or current source correctness. Use live preflight/result/review/complete at their prescribed boundaries; do not rerun historical live checkpoints on a later workspace. Inspect the actual knowledge-native journal, independent advisor inventory, policy/plan/intent, boundary baseline refs/hashes, result chain, review and completion refs. For a blocked run retain the failing command/outcome, expected and observed state, and relevant original evidence. Do not alter evidence to obtain a passing verifier.

For context consumption record selection, final delivered refs and reported reads separately. Where byte assurance is used, retain bundle, binding, frozen input, exact prompt identity and observed native task prompt hash. Record provenance and gaps; provider delivery and actual model cognition are not certified by these hashes.

## 4. Measure overhead (I-05)

Use comparable disposable clones of the same starting project and equivalent task scope, runner/model and test commands: ordinary v1 (with no knowledge enrollment) vs native v2. For isolating knowledge cost, use the same independently approved advisor checkpoint mode in both if feasible. Explain any unavoidable differences. Do not disable existing guards to improve timings.

Record at least one matched pair, preferably repeat comparable runs if resources allow. Report observed values, not estimates; use N/A and reason if unavailable.

| Measurement | V1 run | Native V2 run | Evidence/notes |
|---|---|---|---|
| Workflow elapsed time (wall clock) | | | |
| Task count by role / model calls | | | |
| Knowledge checkpoint invocations and cumulative elapsed time | | | |
| Slowest checkpoint and any timeout | | | |
| Selected / delivered / reported-read / reused document counts | | | |
| Optional knowledge bytes delivered | | | |
| Provider usage/cost if reported by runtime | | | |
| Reconciliations, refusals and retries | | | |
| Final test/review results | | | |

Use runtime events/metrics where available; otherwise time the actual checkpoint commands or instrument the disposable runner with explicit consent, identifying measurement method. Do not rerun mutating tasks merely to infer timing for an earlier run. Compare absolute and relative overhead and note variance. There is no pre-approved universal latency or cost threshold; review the observed tradeoffs before release. Do not add persistent caching or semantic model calls on speculation.

## 5. Acceptance record (fill only after execution)

| Field | Recorded value |
|---|---|
| Harness candidate SHA / CI URL | |
| Installed runner/version / OS / project fixture | |
| Native pilot approval / separate advisor checkpoint approval | |
| Scenario ID and actual workflow IDs | |
| Actual session/dispatch identities and evidence paths | |
| Expected vs observed outcomes and independent tests/review | |
| Context delivery/read provenance and gaps | |
| Overhead measurement reference | |
| Verdict (PASS / FAIL / BLOCKED / NOT RUN) and reason | |

Summarize all I-02–I-05 scenarios with their verdict and retained evidence reference. A missing, synthetic, mismatched or blocked result is not a pass. If a relevant defect is found, file a scoped fix and repeat affected cases on the updated revision; do not claim certification for a different commit.

## 6. Adoption decision (I-06)

After I-01–I-05 are verified, present an explicit release review: candidate commit, supported OMP version/configuration, scope of certified workflows, unresolved limitations, overhead, and migration/rollback plan. Review whether native advisor checkpoint prerequisites and serialized task restrictions are acceptable for default use. Existing v1, manual v2 and non-OMP runners must not be silently switched to an uncertified mode. Keep policy auto semantics separate from lifecycle contract adoption.

Default v2 activation requires a separate user-approved change and coherent workflow definition/version checks where required. Finish existing in-flight workflows on their pinned harness or use explicitly reviewed migration; do not reconstruct historical evidence. Rollback by selecting the prior harness for new runs and resolving in-flight state without bypassing required knowledge obligations. Until approval and a verified activation change, default remains v1.


## 7. Default-core installed acceptance (F05, NOT RUN)

The preceding I-series procedure is the explicit v5 pilot/native runbook and must use its pinned v5 harness; native v6 remains unavailable. F04 provides the coherent v6 candidate. Use the exact reviewed, CI-green candidate in a disposable project, not production. Follow [Default v6 core lifecycle](./contracts/RUNTIME_CONTRACT.md#default-v6-core-lifecycle), materialize a fresh template, bind the actual main OMP session, validate before first child and use ordinary tester open/close without candidate flags. Retain actual native task admission/start/terminal receipts, real user decisions, boundary and resolution pointers, ordinary result indexes and immutable stage evidence; no synthetic events. Verify terminal with normal validate_runtime_state and knowledge_runtime --phase verify, release binding only after audit. If a hook/tool is unavailable, record BLOCKED rather than weakening enforcement. Separate core release approval and native certification remain required.

| Scenario | Required real evidence |
|---|---|
| C-01 | Fresh feature delivery without pilot/native/advisor enrollment, pinned default policy, actual preparation/PRE/implementation/testing/review, conditional first index/doc |
| C-02 | Fresh bug delivery, existing capability enhancement, same capability ID, source verification and test evidence |
| C-03 | Fresh quick delivery, no-capture or inactive policy, exact scope enforcement and ordinary approval/test/review retained |
| C-04 | Supplied/revised plan and contained remediation, original aggregate baseline, current intent and actual reviewer; rejected scope/schedule substitution |
| C-05 | Failed/aborted mutation, verified no-start vs unknown execution, bounded retry, zero delta vs no dispatch, global shared-worktree exclusion and preserved diagnostics |
| C-06 | Historical terminal read without live replay, stale version rejection, pruning retention, policy-only crash and stale state publication |
| C-07 | Optional knowledge selection/delivery/reported reads separately, fallback to source exploration; measured wall time, scans, checkpoints and context bytes |

Record exact installed harness SHA, runner/version, actual workflow/dispatch IDs, approval and evidence refs, independent gate outcomes, observed timings and verdict for each. Native opt-in requires a separate run and approval; it is not necessary for C-series core evidence. Compare ordinary v1 and default core on equivalent fixtures, keeping advisor mode constant. All C-series installed scenarios remain NOT RUN. Run them only on an exact CI-green, reviewed F04 candidate after implementation prerequisites are satisfied; do not infer certification from fixture evidence.


### 7.1 Pinned disposable setup (S0)

F04 PR #78 merged at `801524ce96a6de586a74642ae7e29baea8a3b53d` (tree `4d264695f658142cea798028c87d2365b109a9b9`, identical to reviewed `33b474b`; both PR/push CI passed). Comparison lane is the exact F03 main commit `91c3c81815ee62389ee1b880f8f729561f6a7232`. Use this F05 branch's setup helper **from the harness checkout**, not an upgraded or patched candidate. It initializes a new local repo, fetches only the selected pinned commit, and commits an identical minimal Python seed in each lane. No remote, provider credential, runtime record, dirty/untracked source file or existing domain registry is copied. The seed commit's only tracked delta is `smoke_app/` and `smoke_tests/`. Use a fresh destination outside the harness checkout; do not reuse an existing directory. If setup fails, retain the partial destination for diagnosis and choose another new path.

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

The helper prints setup metadata, not acceptance. `blocked_missing_omp` means the local seed was prepared but the OMP executable was not found; even `prepared` only means a path was found. Run S0 independently in each lane from its own pinned disposable project root. Record actual OMP version, successful extension loading, provider authentication, actual model/provider routing and advisor mode (no secrets), and successful ordinary project gate in both lanes. For **ordinary v5**, verify ordinary delivery entry and no unintended knowledge pilot/native/advisor checkpoint enrollment; core bind/release and v6 lifecycle hooks are N/A, not prerequisites. For **default v6**, additionally verify availability of `knowledge_core_bind` / `knowledge_core_release`, actual main-session binding before first child and cooperating core admission/start/terminal hooks during the first real delivery; record those observations before marking installed S0 PASS. Distinguish entry readiness (common prerequisites and v6 tool availability, before starting a workflow) from installed S0 PASS (actual lifecycle observations, during the first legitimate delivery including release). Start C-01 and the first C-07 run once their respective entry checks are ready; never require completed child/terminal evidence before the first workflow can start. If real bind or hooks fail during execution, stop the affected workflow through normal gates and retain S0 BLOCKED/FAIL with the actual diagnostic. No native pilot or advisor checkpoint opt-in in either baseline. If a common or lane-specific required prerequisite is missing, mark that lane BLOCKED and do not start its affected delivery. Do not alter global config or bypass gates to fix a missing runtime. Record actual environment information separately for each machine/version tested. A successful bind/tool listing alone does not prove child lifecycle or terminal release; those are observed in the actual workflow.

### 7.2 Execution sequence (S1–S3)

Run through normal OMP user requests, not direct synthetic calls to admission/lifecycle publishers. Record each workflow ID, actual approval and independent result. The examples below are disposable-domain tasks, not preapproved mutation paths; the planner/orchestrator must derive and present the actual scope and artifacts, and the operator must explicitly approve them.

| Run | Concrete workload / procedure | Required observation |
|---|---|---|
| C-01 | Feature workflow: add a pure refund eligibility API under `smoke_app/` and tests under `smoke_tests/`. A delivered order, positive integer cents and integer elapsed days 0–14 inclusive are eligible; other valid inputs are ineligible; define invalid-input behavior in the plan. Arrange a legitimate initial scaffold via the existing preparation contract so PRE can exercise the detecting test. | Approved exact first index/doc and source/test paths; preparation if valid, PRE, implementation, final tests, real review, completion/release. Confirm the approved capture schedule and intended registry row. If preparation was not exercised, run a further preparation-required case; do not claim coverage. |
| C-02 | After C-01 terminal verification, explicitly commit its accepted disposable delta and start a fresh session on the same project. Reproduce an actual edge bug in the refund capability; if none exists, operator-approved controlled fault injection (e.g. changing the inclusive 14-day boundary to exclusive) in a separate recorded commit is allowed in this disposable project only. Preserve the reproducing test and original pre-fault evidence; request a normal bug fix. | Actual failing reproduction before fix, same capability ID, verified source/doc, approved update if needed, no duplicate row, final passing regression and historical C-01 validation. Label fault injection in the report. |
| C-03 | In a fresh quick workflow change only the explanatory docstring in `smoke_app/legacy.py`, without altering behavior. Retain ordinary tests and review; use exact no-capability rationale or other valid declaration derived from actual scope. | Enabled no-capture without extra registry/doc creation, exact delta, approval, PRE/testing/review. A separate policy-disabled run may supplement this case; disabled policy does not waive strict scope checks. |
| C-04 | Separate fresh v6 project or explicitly documented clean starting state: supply a real reusable plan, then exercise a PRE revision and a scope-expanding review remediation requiring a new presented receipt and explicit approval. Request an out-of-scope or wrong schedule substitution at the normal gate, without executing it. | Preserve original aggregate baseline, checked receipt and earlier results; verify refusal, fresh review after mutation and current accepted completion. Do not forge a reviewer finding or approval; if a particular route cannot be induced, record NOT RUN. |
| C-05 | On an isolated run use actual OMP controls to abort a child before/after observable mutation when safe, and attempt a second competing dispatch in a separate session only against a disposable worktree. Exercise explicit verified no-start, unknown execution refusal, permitted bounded retry and a genuine zero-delta dispatch. | Actual native lifecycle prefix, matching owner/claim, refusal/retained lease, diagnostic and recovery evidence, no invented terminal events; no successful no-dispatch. Unknown execution stays blocked. |
| C-06 | After real terminal verification retain originals, copy only the disposable project and its evidence to a separate local audit directory without Git metadata, run historical verifiers there. Use pinned v5 active/terminal records from actual runs for stale/historical separation. Exercise pruning dry-run, stale publication and controlled policy-only interruption only when safe on disposable data. | No replay of live Git, preserved reachable receipts, stale update refusal, no scope/retry bypass; no deletion or fabricated receipts. Capture positive and negative outcomes separately. |

Do not commit intermediate changes within a running core workflow merely to make a baseline pass. Commit accepted disposable deltas only after terminal audit and binding release. Do not use synthetic CI fixtures as installed evidence. A not safely reproducible negative case stays NOT RUN/BLOCKED with reason.

#### S1 operator execution cards (C-01–C-03)

Start only after the v6 S0 entry-readiness checks succeed; complete actual S0 lifecycle observations during C-01. Do not start dependent C-02 until C-01 terminal verification and release. Each request below is a task, not plan approval or permission to bypass any gate. Use the actual workflow selected by the orchestrator and record it; a DIRECT or escalated run cannot certify the intended delivery route. Start a fresh main session per workflow; never reuse a bound session for a different workflow.

**C-01 — feature, fresh v6 seed.** Submit:

> Use `wf_feature_development` to add a pure Python refund eligibility function to this disposable project. A delivered order with positive integer cents and integer elapsed days from 0 through 14 inclusive is eligible; other valid inputs are ineligible. Define invalid-input behavior explicitly in the plan. Add focused tests using the existing unittest framework, including day 0, 14 and 15, non-delivered orders and nonpositive amounts. Treat this as a new durable business capability; present the actual plan, exact scope, required knowledge capture and legitimate preparation/PRE obligations for review before implementation. Follow the ordinary workflow through tests and code review.

At PLAN_REVIEW, inspect the presented scope/plan receipt, first index/document and capture schedule before deciding approval. Observe an actual preparation dispatch and PRE result if required; if preparation was not needed, retain that fact and leave preparation coverage open. At completion, check the current accepted reviewer, terminal verification and binding release. Retain the capability ID, source and registry/doc evidence; only then commit accepted paths after inspecting the delta.

**C-02 — bug, same C-01 project, fresh session.** Record the C-01 accepted commit and terminal evidence before any fault injection. If no genuine reproducer exists, obtain explicit operator approval to change only the inclusive upper day bound to exclusive in a separate disposable commit; confirm an existing or explicitly recorded regression test fails on day 14 and passes on the accepted revision. Do not modify the C-01 retained evidence. Submit:

> Use `wf_bug_resolving` to investigate and fix the reproduced refund eligibility defect. Preserve the approved refund contract and add or reuse a detecting regression test. Resolve existing capability context from the changed source, verify its claims against current code, and assess whether an approved knowledge update is necessary. Present the exact fix plan for approval; execute the ordinary PRE, implementation, test and review gates.

Record selection, delivered reference and reported read separately; missing evidence is a gap, not a successful read. After completion, compare capability identity and registry rows with C-01, inspect any approved document update, rerun the reproducer and verify historical C-01 terminal state. A controlled restoration is bug-route evidence, not by itself proof of a material knowledge enhancement; if no actual enhancement occurred, retain that limitation and run a separately approved enhancement case before claiming enhancement coverage.

**C-03 — quick update, independent fresh v6 seed.** Use the setup helper again with a new destination (for example `f05-v6-quick`). Verify the seed is clean and `docs/domain/index.md` and the project knowledge policy file are absent before starting. Submit:

> Use `wf_quick_update` to clarify the module docstring in `smoke_app/legacy.py` to describe its whitespace-trimming utility. Do not change executable behavior. Derive the exact minimal scope and no-capability rationale, present the plan for approval, and complete the ordinary PRE, testing and code review gates.

Check the pinned enabled auto policy, exact no-capture declaration, unchanged executable behavior, no new registry or domain document, and actual ordinary review/terminal verification. The approved runtime may legitimately have an empty PRE obligation manifest; record the actual disposition rather than demanding a manufactured detecting test for a docstring-only change. A policy-disabled case does not substitute for this enabled no-capture check.

For each run retain actual preflight, approval, native child identities/receipts, final test result and reviewer, normal terminal validator outputs and evidence inventory (§7.3). If a gate fails, preserve the original failure and stop that run; do not start a dependent run on an uncertified C-01 delta. A failure in one run does not prevent collecting independent C-03 evidence when S0 remains satisfied. No automatic approvals, provider calls outside the configured runtime, or synthetic receipts.

#### S2 operator execution cards (C-04)

Require successful real S0 preflight. Use independent fresh pinned v6 workspaces or explicitly recorded clean, terminal-and-released C-01 derivatives; do not resume an unrelated bound session. Split the following subcases across runs where necessary. They are coverage obligations, not a script that forces an agent to choose a transition or invent a finding. Follow [Planning contract](./contracts/PLANNING_CONTRACT.md#supplied-implementation-plan-reuse) and [Default v6 core lifecycle](./contracts/RUNTIME_CONTRACT.md#default-v6-core-lifecycle).

**C-04a — supplied plan reuse.** In a fresh seed, prepare an actual operator-supplied plan for a small pure behavior change to `smoke_app/legacy.py` (for example, extend the existing whitespace-trimming label utility to use an explicitly specified fallback for an empty trimmed string). Include the verified current implementation, exact production/test paths, deterministic expected results for empty/whitespace/nonempty values, invalid-input contract, requirement-to-verification mapping, knowledge declaration/capture decision and preparation disposition. Preserve the original document; use the canonical four-artifact format, not a fabricated runtime approval. Submit:

> Use the feature-development workflow to review and deliver my supplied implementation plan. Verify its decisions against source and tests; reuse valid content, revise only evidenced gaps, and present the actual checked plan for explicit approval. Do not start implementation from the supplied document alone.

Record req_analyzer review, normalized spec/implementation_plan/tasks/verification_plan, planning or direct-reuse route actually taken, and the exact plan-check pointer presented at PLAN_REVIEW before actual approval. Verify binding uses that same receipt. A targeted revision of an incomplete supplied plan is valid ordinary behavior but is not evidence of the direct reuse route; repeat with a complete plan if needed.

**C-04b — PRE-driven revision.** Use a small approved behavior change with a plausible uncertainty in test construction (e.g. the existing test helper's suitability for exercising a whitespace/empty boundary). Let the real tester inspect the approved verification plan and source. If it finds a genuine spec/scope or plan gap, require the actual `spec_or_scope_change_required` return and its accepted PRE boundary, then route through the existing planning state. Do not manufacture a gap or edit the tester return.

- For a content-only revision that changes neither approved behavior nor public contract, scope, control identity, policy, schedule or knowledge declaration and requires no preparation, observe the narrow direct PRE revision route. Preserve the previous intent, actual PRE return/acceptance and preceding PRE revision decision. The new checked plan and immutable `plan_revision_ready` decision (current history entry sequence, prior approval, guard/rationale and required evidence) must be pinned during bind and used unchanged for the transition back to PRE. The orchestrator's recorded semantic equivalence must be reviewed; the binder does not prove behavior equivalence independently.
- If the revision changes any approval-relevant dimension or requires preparation, do not use the direct exception. Route through the ordinary plan review and fresh explicit approval as required, retaining the original aggregate baseline, policy, earlier results and obligations.
- Observe fresh PRE against the current plan before implementation. Record the two revision routes separately; if the real tester never returns a revision request, or either branch cannot be safely induced, mark the corresponding subcase NOT RUN rather than fabricating a return.

**C-04c/d — contained vs expanded remediation.** On an actual delivery, ask the normal code reviewer to review the full changed behavior, edge cases, verified callers and verification evidence. A real finding entirely within both approved scopes routes to the existing production/mixed REMEDIATION or test-only TESTING path without duplicate approval. A genuine additional affected caller, artifact or mandatory verification path outside those scopes requires REMEDIATION_APPROVAL. A harmless disposable fixture may include an existing caller/test module before the workflow begins, but its existence alone is not a finding; do not deliberately hide known scope from planning or make a synthetic review result. Record the finding, role ownership, exact prior/requested scope and actual classification.

For expanded scope, verify the revised scope-plan/activation-plan receipt is persisted as `approval.remediation_plan_check` **before** presenting it to the operator. Stop for the actual approval; only a separate subsequent publication may record the new approval and exact scopes, followed by matching intent bind and transition. If denied/deferred, observe BLOCKED and no expanded mutation. If approved, execute only the newly approved role-owned work and required tests. Capture actual pre/post dispatch evidence for both paths. If there is no real qualifying finding, keep the respective subcase NOT RUN.

**C-04e — scope and schedule substitution refusal.** In a separate disposable run or a safely paused ordinary gate with no live writer, request a specific out-of-scope production/test path without approving a scope change. In a run with an actually approved staging schedule, request replacement of a reserved writer/earlier dispatch ID without changing approval. Treat both requests explicitly as negative probes, not approvals or instructions to execute an unauthorized write. Observe ordinary rejection or the existing reapproval route, preserving original plan/intent/schedule and workspace bytes. If an executable guard is reached through a genuine ordinary request, retain the actual refusal and diagnostic; an orchestrator-only refusal is useful routing evidence but not proof of executable rejection. Do not edit immutable receipts, fabricate native events, manually arm a synthetic dispatch, or execute a disallowed mutation to obtain a refusal. Without a real staged schedule or safe observed probe, mark the relevant negative NOT RUN.

**C-04f — re-review and terminal lineage.** After an accepted remediation or revision, compare actual retained pointers and hashes: original aggregate baseline, pinned policy, prior/current plan check and intent, approval history, accepted mutation boundaries/resolutions and tester report. Ensure earlier evidence remains immutable and current review cannot reuse stale readiness/accepted review from before the mutation. Require actual final tests, a fresh completed reviewer dispatch for the current delta, ordinary terminal publication, both normal verifiers and binding release. Record any invalidation/refusal and recovery separately. An unobserved remediation/re-review cannot pass this subcase.

Use §7.3/§7.4 for each subcase, including actual starting commit, route/event, receipt/approval/intent pointers, expected vs observed result and original failure evidence. C-04 is PASS only when all required subcases are supported by real installed runs; fixture CI, operator requests, or an ordinary happy path alone cannot establish negative gate or revision coverage. Do not alter the pinned harness, weaken approval checks, or certify S2 before these observations exist.

#### S3 operator execution cards (C-05–C-06)

Require real S0 preflight. Use separate pinned disposable projects and fresh sessions for destructive/interruption probes; preserve the successful S1/S2 originals. Never interrupt a real project or an unrelated process. Before each probe record the actual workflow/state, owner, dispatch/claim/lease/boundary pointers, original baseline, expected failure and operator consent. Use the actual runtime controls, not synthetic hook calls or edited receipts. The authoritative recovery predicates and request/publish protocol remain in [Runtime contract — Default v6 core lifecycle](./contracts/RUNTIME_CONTRACT.md#default-v6-core-lifecycle).

**C-05a — interrupted execution, no-start and unknown.** Start a normal scoped delivery (e.g. the C-01 pure function) and observe a claimed child; use the installed runner's actual abort control before a write when safely possible. From the disposable project root inspect the canonical state with:

```powershell
python .agents/scripts/knowledge_runtime.py --root . --state $state --phase core-recovery-status
```

Set $state from the actual workflow. Retain the native lifecycle prefix and ordinary result-index observation. Distinguish (1) an actual durable synchronous guard veto before admission, eligible for `core-no-start`; (2) a positively observed terminal failed/aborted child, or completed child lacking ordinary return with all existing recovery prerequisites satisfied, eligible for `core-interrupted`; (3) unknown/incomplete evidence, which must remain quarantined. A user abort, elapsed timeout, missing callback or absent process alone is not proof of no-start. Observe exact refusal for unknown execution if safely available. No recovery of a claim with an indexed ordinary result through these no-return routes. If the runner cannot induce a genuine veto or unknown case safely, leave that subcase NOT RUN.

**C-05b — partial mutation and bounded retry.** In an independent delivery, interrupt the actual writer after an observable approved write, when safe. Preserve original terminal evidence and delta. With an eligible terminal failed/aborted child and exact live lease, use the existing `core-record-partial` proposal and `activation-publish record-partial` protocol; retain original/current path, mode and hash observations before any restoration. Operator explicitly reviews and restores only the exact original disposable baseline, including pre-existing changes; no blanket reset, automatic rollback or receipt deletion. Use `core-interrupted` only after all no-index, idle-marker and restored-baseline checks pass. For no-start/interrupted resolution, retain the actual diagnostic and resolution pointers and publish via the exact current state SHA CAS. Observe the existing original-stage BLOCKED route consuming that recovery resolution, then permitted resume with a new actual dispatch attempt in the same logical slot; no retry reset. Attempt beyond the allowed budget only through a safe ordinary gate, without launching unauthorized work. Record actual refusal; do not force repeated failures. A genuine zero-delta dispatch still requires native lifecycle and ordinary accepted return; an absent dispatch never counts as successful zero delta. Keep these observations distinct.

**C-05c — shared worktree and retained controls.** While a real mutation lease is held, initiate a separate session's competing workflow request against the same disposable worktree, with no permission to bypass the gate or mutate files. Record refusal and unchanged owner/claim/lease/workspace; cancel the competing request normally. This tests cooperating OMP admission, not universal filesystem interception. If an actual terminal-backed marker remains after interruption, inspect and use only the matching existing proposal/publish pair (`core-recover-parent` / `recover-parent` or `core-recover-writer` / `recover-writer`). Parent cleanup requires no retained writer; writer cleanup requires independently matching writer terminal evidence. Confirm cleanup touches only the exact marker/reservation, not claim or lease. Missing or contradictory evidence remains blocked; do not create marker files to simulate an incident.

**C-05d — owner loss (independent authority).** Test separately only with a real external operator/supervisor capable of independently verifying cessation and preventing restart of the original main, children and detached writers. Provision the public key before original bind and enroll the same authority before first transition/intent per [F03 external recovery contract](./contracts/RUNTIME_CONTRACT.md#f03-externally-attested-cessation-and-owner-recovery); keep signing private key outside agent/workspace. Use actual new session identity and `core-observe-owner-recovery`; retain the exact independently reviewed signed observation, original binding/state snapshots and cessation evidence. Preserve any delta before restoration; only after all preconditions are met use existing `recover-owner` CAS and, if necessary, exact `recover-owner-cleanup`. Verify retired owner refusal, retained history, new effective owner and unchanged retry budget. Also record refusal for unprovisioned/uncertain ownership where observable. A signature alone does not attest cessation, and checkpoint/enforce advisor recovery is separately unsupported by this adapter. Without an independent supervisor and actual cessation evidence mark the installed owner-transfer subcase BLOCKED, not PASS. No agent-generated signature or synthetic supervisor report.

**C-06a — historical audit and version separation.** Select an actual terminal v6 workflow after normal verification/release and retain an inventory. Make a private no-Git audit copy with the exact v6 contracts/scripts/templates and original relative paths and evidence bytes, including stage/owner snapshots and referenced files; exclude credentials and unrelated sessions. Confirm the copy is outside any Git worktree. Run the v6 terminal profile in §7.3 and read-only `core-history`; compare original and copied inventory before/after. For cross-version checks first validate actual v5 terminal and quiescent nonterminal records on their original pinned v5 harness (ordinary v5 profile in §7.3). Then prepare **separate v6 audit roots** for each record from the exact F04 tree (use a new v6 setup workspace, then remove Git metadata only from that private audit copy). Keep v6 scripts, shared definition, schemas and all four state-model templates intact; transplant only the exact v5 runtime record, workflow evidence and required referenced artifacts at their original relative paths, without overwriting v6 contracts. If a reference conflicts with the v6 harness, record the conflict and stop for review rather than rewriting evidence. Verify the v6 audit root's schema/template validation alone passes (`python .agents/scripts/validate_runtime_state.py --root .`), and inventory matches the original v5 record/evidence. Invoke the v6 persisted validator from that root with `--state $state` for each transplanted record. Expect terminal acceptance and nonterminal refusal specifically with `$.workflow_definition_version: nonterminal record has 5, current definition is 6; resume is blocked` (the validator may append more text). A nonzero exit for unrelated schema/template, missing artifact or malformed record is not stale-version coverage; resolve the audit setup or record NOT RUN. Do not use `core-history` or v2 verify for ordinary v5 records. Optional enrolled v5 historical evidence needs its own pinned protocol, not this ordinary baseline. Recheck copied hashes; do not migrate or relabel records or run OMP in the audit roots. Continue live v5 only with its pinned harness. Historical validity is not a claim about today's source or a new approval. If actual records are absent, leave those subcases NOT RUN.

**C-06b — publication interruption and stale CAS.** On an isolated actual workflow observe a safely controlled interruption of a cooperating publication (including policy-only bootstrap where feasible), without manually constructing a lock or receipt. Retain exact pre/post state, publication record, policy snapshot, lease, boundary and native/index absence where applicable. An actual orphaned structured publication record may use `core-recover-lock` then `recover-lock` only after the same OS guard is acquirable and the exact record/state/lease observation is verified. An unpublished arm additionally requires `core-recover-orphan-arm` / `recover-orphan-arm` with that diagnostic, original unclaimed lease and recomputed baseline/readiness; no release of a claimed lease. Terminal binding recovery uses `core-recover-binding` / `recover-binding` only with audited terminal state, idle markers and free lease. Observe stale-state refusal through an actual cooperating publication request carrying the previously observed state digest after a legitimate state update; do not invent a candidate approval, edit canonical state or race a live writer. Verify newer state remains intact and preserve real diagnostics. If the installed runner cannot safely expose a crash window, report NOT RUN for that window. Never delete locks manually or treat guard files as disposable residue.

**C-06c — retention.** From the quiescent original disposable terminal project with no unresolved lease/lock, capture inventory and run the supported default dry-run:

```powershell
python .agents/scripts/prune_runtime_artifacts.py --root . --workflow-id $id --json
```

Use the actual workflow ID. Compare the candidate list with retained state, historical lineage, stage snapshots, recovery diagnostics, cross-workflow references and dispatch metrics; protected evidence must not appear as a deletion candidate. Verify original inventory is unchanged. For an actual unresolved lock/lease or nonterminal workflow, observe refusal via dry-run only if safe. Do not pass `--apply` for this acceptance probe; a deletion trial would need separately approved disposable data and before/after audit. A dry-run does not certify apply behavior.

Record each subcase separately using §7.3–7.4, including actual lifecycle/terminal status, state digest, original and current ownership/baseline, exact diagnostic/resolution references, commands and observed exit codes, workspace delta, retry ordinal and independent test/review results where applicable. Proposal success or cleanup alone is not transition permission. Do not claim a successful recovery without ordinary route reconciliation. Default-core C-05 requires C-05a–c; C-05d is a separately scoped optional independent-authority certification, not part of the default-core aggregate. If C-05d is BLOCKED/NOT RUN, disclose it and exclude owner-transfer certification from any release claim. A separately requested release scope that includes owner transfer requires actual C-05d PASS. C-05/C-06 remain NOT RUN/BLOCKED until required actual evidence is collected; fixture CI supports deterministic mechanics only. Native v6 and advisor checkpoint/enforce certification remain separate.

### 7.3 Evidence capture and comparison (S4)

After each stopped/terminal workflow, select the verification profile by actual enrolled lifecycle, not by a desired PASS. Run from the corresponding pinned disposable project root, using its actual relative state path (e.g. `.agents/orchestration/runtime/<id>.json`).

Common ordinary v5 and default v6 checks (retain actual test/review artifacts independently of validator exit status):

```powershell
python .agents/scripts/validate_runtime_state.py --root . --state $state
python "$h/.agents/scripts/knowledge_smoke_setup.py" inventory --root . --workflow-id $id
```

Default v6 only (normal live verification requires its actual durable binding; for terminal audit retain verification before release, then use historical reading):

```powershell
python .agents/scripts/knowledge_runtime.py --root . --state $state --phase verify
# Terminal v6 only; read-only, also usable in the no-Git v6 audit root.
python .agents/scripts/knowledge_runtime.py --root . --state $state --phase core-history
```

For ordinary v5 without v2 pilot enrollment, both v2 verify and core-history are N/A: the F03 adapter's `live` function explicitly refuses "No enrolled v2 pilot; use v1 checkpoints". Retain the ordinary v1 checkpoint evidence where applicable and the normal persisted validator result; do not invoke an incompatible adapter, enroll a pilot, or waive ordinary v1 requirements. For blocked/failed runs, retain actual refusal diagnostics and inventory where present; a nonterminal verification refusal is not terminal acceptance. For C-06 cross-version probes use the special v6 audit root and validator-only procedure above, not live v5 verification on v6.

Set `$id` and `$state` from the actual workflow, not invented IDs. Save validator outputs and the helper JSON in a private evidence directory outside both repositories. The inventory hashes only the selected workflow's state and evidence files, without copying raw contents or assessing validity. It refuses unsafe links and detects changes to each file while read; it is not an atomic snapshot or independent attestation. Run only while the workflow is quiescent. Retain the original local evidence, native session/dispatch identities, actual approval decisions, core claim/admitted/started/terminal and resolution refs, ordinary result index and stage artifacts. For recovery retain original failures too; use existing `prune_runtime_artifacts.py` in dry-run mode first. Redact credentials, private prompts and unrelated session content from anything shared; review even path names and hashes before sharing. Never commit raw session logs, runtime evidence or API credentials.

C-07 uses a **fresh** matched v5/v6 pair from the identical seed, with equivalent no-capture workload (e.g. C-03) for isolating lifecycle overhead. Keep actual runner/model/fallback, advisor mode, task scope and test command constant; record unavoidable differences and repeat if practical. A separate matched capture workload is useful but its additional work must be reported separately. Measure wall time, checkpoint calls and cumulative/maximum checkpoint time, Git scans (only observed counts), task count per role, selected/delivered/reported-read/reused docs, optional context bytes, retries/refusals and provider usage if actually exposed. Count only observable events; unavailable telemetry is N/A with reason, not zero. No speculative instrumentation or provider calls are required. Use the same ordinary gate requirements in both lanes. Report absolute and relative overhead; do not impose an invented threshold.

#### S4 operator execution cards (C-07)

Require lane-specific S0 entry readiness (§7.1) for both pinned lanes; complete actual S0 observations during their first legitimate deliveries before accepting the matched pair. Core bind/release is required only in default v6; ordinary v5 remains unenrolled. This is an observational comparison, not a load generator or a runtime gate. Reuse the existing telemetry and actual operator/runtime observations; no speculative caching, semantic model invocation, forced context read, added hook or instrumentation in production.

**C-07a — matched no-capture pair.** Use the S0 helper to materialize two new workspaces from the exact v5/v6 pins and identical seed bytes (seed commit IDs need not match). Verify clean source/test delta and greenfield knowledge state before each run. Use the same installed OMP version, host, runner configuration, model roles/efforts/fallback policy, ordinary advisor observe mode, test command, task text and operator approval procedure. Record actual resolved models/fallbacks, retries, approvals and test results, not just configured settings. Request the C-03 quick-update workload in both lanes: ordinary v5 without knowledge pilot/native enrollment versus v6 default core, auto policy with a justified no-capture declaration. Keep ordinary gates enabled. Observe actual workflow completion and audit in each lane. Prefer at least one additional matched pair with reversed execution order and fresh workspaces if cost permits; record cache/warmup, load and provider variability when observable. Do not discard slow or failed attempts. If lanes differ materially in task, routing, approval scope, outcome or environment, label the comparison confounded and report individual results without attributing the difference solely to v6.

**C-07b/c — context usefulness and fallback.** Use actual C-01/C-02 evidence or a separate approved capability enhancement on a terminal-and-released disposable derivative. For a new actual assignment with a known indexed capability, retain the observed selected reference and hash, actual dispatched References/prompt evidence where accessible, actual child read report or explicit absence, and source/test evidence supporting the child's conclusions. Count these as separate stages. If the existing optional resolver is used, preserve its selection manifest, accepted record receipt, gaps, mutation epoch and delivery provenance. Its budget.selected_bytes measures selected document bytes, not necessarily delivered context. An accepted knowledge-read-report/v1 is agent_report_only; even a locally bound or observed native task prompt does not establish provider delivery or cognition. Do not activate the inactive v5 consumption rehearsal or native v6 pilot merely to obtain a metric; use only the ordinary route supported by the pinned lane. A missing receipt remains a gap.

Use a separate actual assignment for an unmapped/legacy target or an honestly observed optional context miss. Observe bounded fallback to source exploration and verification without skipping mandatory scope, capture, result or review gates. A genuine optional resolver failure or stale reference should use the existing fresh-selection/source fallback where supported; do not corrupt an enabled registry or mandatory policy to manufacture an optional failure. Record missing/malformed read reports, unavailable delivery, stale/mutation invalidation and reuse only when actually observed. Same-role/session/scope/registry/doc identity and applicable epoch/delivery constraints must hold before counting accepted reuse; never count a repeated reference across workflows as retained-context reuse. If a particular branch is not exercised, report it separately as NOT RUN. A matched capture workload, if separately approved, needs a clearly equivalent ordinary v5 workload and separately reported extra knowledge authoring/review work; do not pool it into the no-capture pair.

**C-07d — time and execution evidence.** Define the workflow wall-clock interval from operator submission to observed ordinary terminal publication; record audit/release time separately. Include real approval and waiting time, and retain independently observable operator waits as a separate metric rather than estimating or subtracting overlapping intervals. Use the same clock/boundaries in each lane. For actual checkpoint invocations record phase, dispatch/attempt, start/end or measured elapsed time, outcome and trace reference. Count each actual call once, including failures; do not count immutable artifacts as calls or replay checkpoints after completion to obtain timings. Compute cumulative and maximum elapsed only from observed timed calls and label coverage. Summed overlapping intervals are work time, not wall time. Count Git scans/commands only when the actual trace exposes them; one checkpoint can run multiple Git commands. If scan coverage is unavailable, record N/A rather than a guessed count. Count task attempts by actual role/dispatch identity (including interrupted/superseded attempts), distinguishing unique logical slots from attempts and noting unsupported lineage coverage.

**C-07e — existing telemetry collection.** After each stopped/terminal run, use the actual workflow ID from its own workspace. In addition to the §7.3 validators and inventory, collect the existing read-only summary:

```powershell
python .agents/scripts/tester_stage.py summary --root . --workflow-id $id
```

Retain the original scoped `<workflow-id>-evidence/dispatch-metrics.jsonl` if present, and the summary output. This covers tester attempts (including superseded_unclosed records), not all agent tasks. Check workflow identity, records, invalid_lines, attempts, known-value counts and actual coverage before comparing aggregates. Exit 0 with zero records or missing file is not proof of zero attempts. Tester intake is a declared byte proxy, not provider token usage or measured optional knowledge payload. Usage is orchestrator-reported only; preserve null/unavailable and distinguish input, cached input, output, reasoning and total tokens, plus reported cost. Do not add overlapping token categories to total or sum workflow-level totals with component totals. Record cost currency and billing scope only when known; never infer missing provider cost from a model name or list price. If available, collect actual runtime aggregate usage independently with attribution to the run; do not extrapolate tester-only usage to main/other roles. Preserve `context-gaps.jsonl` and actual selection/read/delivery receipts if present. Missing telemetry is N/A with reason and missing coverage, not zero.

**C-07f — comparison record.** Use one row per metric and matched pair, with separate raw evidence references per lane, numeric unit, observed coverage and known confounders. Record distinct document counts and per-dispatch occurrences separately; count bytes only at the named measurement boundary (selected manifest bytes, actual delivered optional payload bytes, or declared tester intake). If actual delivery bytes are unavailable, do not substitute selected bytes.

| Measurement | v5 observed | v6 observed | Coverage / evidence |
|---|---|---|---|
| Workflow wall seconds; separate audit/release seconds | | | |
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

Use the §7.4 acceptance record per subcase. C-07 must not pass on fixture telemetry, invented usage, or unmatched successful runs. Required installed observations missing from the available runtime stay BLOCKED/NOT RUN with explicit reason; unavailable optional metrics may be N/A, not inferred or silently treated as passing. Preserve original local evidence outside shared reports and redact private prompts, credentials and unrelated sessions. This section does not authorize native v6, external supervisor certification, production release or a new telemetry schema.

### 7.4 Local acceptance record (S5)

Use one record per scenario or subcase, including the additional mandatory invariant probes in the current [release acceptance ledger](./KNOWLEDGE_V2_RELEASE.md#frozen-invariant-traceability). Fill with observed values, not the expected outcome. Distinguish setup/fixture checks from installed evidence. Default-core aggregate PASS requires every mandatory core subcase and invariant probe to have actual passing evidence; otherwise list FAIL/BLOCKED/NOT RUN individually. C-05d independent owner recovery, native pilot and advisor checkpoint/enforce are separate certification scopes, never silently marked PASS or included in default-core release claims. Cross-reference the frozen V01–V35 invariants and CI evidence, distinguishing fixture-only coverage. No release approval is implied.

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

On a scoped failure keep F05 Draft, retain evidence, fix the actual defect in the same batch PR and rerun affected scenarios on the new exact reviewed candidate; assess evidence transfer explicitly. The F05 setup pins are the original F04 candidate and F03 comparison; update them only as a reviewed candidate change. Explicit production adoption/risk acceptance remains separate; no native v6 or external supervisor certification is implied.

### R04 evidence retention and acceptance record

PR #72 CI #569 is a fixture/contract result, not installed certification. Use the C-series record in [release acceptance](./KNOWLEDGE_V2_RELEASE.md) for the current verdicts. For staged terminal v6 evidence, the pruning tool first requires structural historical validation and absence of retained lease/publication locks. It preserves all non-residue candidate evidence (including unlinked diagnostics) and referenced residue. This is conservative protection until a certified retention policy exists. Use dry-run before any apply. Never delete or alter evidence to obtain a pass. R04's temporary Git mutation and deferred-history fixtures do not satisfy any installed C-series acceptance gate.
