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


### R04 evidence retention and acceptance record

PR #72 CI #569 is a fixture/contract result, not installed certification. Use the C-series record in [release acceptance](./KNOWLEDGE_V2_RELEASE.md) for the current verdicts. For staged terminal v6 evidence, the pruning tool first requires structural historical validation and absence of retained lease/publication locks. It preserves all non-residue candidate evidence (including unlinked diagnostics) and referenced residue. This is conservative protection until a certified retention policy exists. Use dry-run before any apply. Never delete or alter evidence to obtain a pass. R04's temporary Git mutation and deferred-history fixtures do not satisfy any installed C-series acceptance gate.
