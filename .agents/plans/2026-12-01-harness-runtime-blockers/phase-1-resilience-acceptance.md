# Phase 1 workflow blocking resilience — G acceptance checkpoint

Date: 2026-12-02. PR [#84](https://github.com/chiendao1808/self_agents/pull/84), draft. Basis: Phase 1 Workflow Blocking Resilience Design r2 and Tasks r2, V01–V25 and INV-01–09. This is a new acceptance report, not a rewrite of the original R3 incident's final-report.md.

- Baseline: `0cd3e3ca60d1c48e12b94fac143f0dfc67366735`.
- Evaluated code checkpoint: `b0afaed` (a squash of `14079dac`; tree identity not verified; supersedes `3441d26caee1ba347dc5274e5a55ab622c23fbde`). CI run 46902303236, cited by that commit's message, is unverified (HTTP 404); no CI pass is claimed.
- Status: **PARTIAL / CI BLOCKED / PENDING_USER installed OMP**. Neither repository acceptance nor release readiness is certified. User elected to verify installed OMP through actual workflows; this is not a waiver of repository failures or safety gates. Open residual risks from the `b0afaed` review (remediation package `2026-12-02-b0afaed-review-remediation`, VP references below are qualified by that package; coverage PENDING, not executed): RC-001, RC-002, PG-001, PG-002, PG-003, DOC-002.
- No new runtime profile, state, schema, framework, routing, authority, enrollment or migration; no test removal. Scope is PR #84, not Phase 2.

## G.1 — Consolidated CI audit

Observed GitHub Actions results, not inferred from test names:

| Checkpoint | Run | Observed result |
|---|---|---|
| B01/B03 | 46830569833 | success |
| B02/B04 | 46837298900 | success |
| C01 | 46837940527 | failure |
| C02 | 46840509805 | failure |
| C03 | 46842734195 | success |
| C04 | 46851583348 | success |
| D01 | 46852274470 | success |
| D02 | 46853775330 | success |
| D03 | 46856797672 | success |
| D04 | 46857308739 | success |
| D05 | 46889094147 | success |
| E01 | 46889656620 | success |
| E02 | 46890747406 | failure in v5 compatibility candidate integration; other 3 jobs success |
| E03 | 46891864571 | same failed step; other 3 jobs success |
| E04 | 46894041692 | same error confirmed from logs; other 3 jobs success |
| F01 | 46896258666 | in progress at observation |
| F02 | 46897213442 | in progress at observation |
| F03 | 46899417046 | failure, all 4 jobs reported no steps; log fetch unavailable; cause unconfirmed |
| G01 | [46900802185](https://github.com/chiendao1808/self_agents/actions/runs/46900802185) | attempt 2: completed/failure; harness-profile-validation=failure (0 steps); windows-knowledge-publication=failure (0 steps); v5-compatibility-fixtures=failure (0 steps); validate=failure (0 steps) |

C01/C02 historical failures precede later passing checkpoints; no assertion that their exact failures were individually triaged. E02–E04 concrete failure: `test_interrupted_native_execution_recovery_and_retry` in `test_knowledge_candidate_integration.py`, `CheckError: Unpublished arm baseline/readiness changed` (v5 fixture). E04 log job 143505512203, E03 143497821660. The E03 failing suite ran 32 tests, 1 error, 16 skipped. These are not final HEAD results. G01 rerun requested once; do not loop on runner/setup failures with no evidence of progress. F03 and G01 failure cause not established (zero steps is not proof of billing or runner outage). No authenticated local checkout was available in the execution environment; Python/Node test commands were not run locally.

## G.2 — Concrete remediation and integration acceptance

E02 removed unconditional live-policy drift observation from bound reconciliation; old bool telemetry is valid while new receipts use null. The existing arm/claim/commit readers allow only this difference using `same_reconciliation(current, retained)`. Orphan-arm recovery still compared all fields literally, rejecting an unchanged operation and preventing recovery.

G01 patch:
- `knowledge_recovery_control.orphan_arm` uses the existing comparison for preflight/readiness only, after verified pointer reads. Baseline remains exact equality and candidate boundary equality, guard token, original state SHA, lifecycle, no indexed return, idle parent and existing recovery authority remain unchanged.
- Existing real Git/process-exit fixture already supplies old bool preflight and attempts exact lock/orphan recovery. Added negative controls (changed telemetry type/value, changed enforcement outcome, baseline difference), asserting exact state and boundary bytes remain unchanged. Actual old-preflight positive path retained. No claim of installed child execution.
- No new helper, no duplicate recovery loop, no broad comparator relaxation. Review-arm uses the same existing receipt-specific comparison; separate review-arm crash fixture not added.
- Git commit parent and two-file diff verified. Execution of new test remains NOT RUN/CI BLOCKED.

### V01–V25 traceability

The following are source-mapped candidate regressions, not certified PASS. All suite names are relative to `.agents/tests/`. `PENDING` means identified coverage but final execution not verified; `PARTIAL` means the scenario requires more evidence/coverage or an unresolved design exception; `FAIL → PENDING` means observed historical failure, patch applied, retest unverified. No final scenario is marked PASS solely from older CI. Verify persisted state/evidence bytes, owner/approval, dispatch/attempt counts and side effects wherever applicable.

| ID | Existing tests / evidence to retain | Final disposition |
|---|---|---|
| V01 | test_runtime_state_publication.py: shared lock/stale writer, retry no-progress; C04 disables automatic replay without durable equivalence budget | PARTIAL: bounded successful automatic retry not implemented; safe hold only |
| V02 | test_runtime_state_publication.py: changed state not overwritten; test_harness_admission.py: V23 claim recheck | PENDING |
| V03 | test_runtime_state_publication.py: confirmed commit survives cleanup failure; test_knowledge_operator_recovery.py: verified retirement reconciliation | PENDING |
| V04 | test_knowledge_return_correction_lifecycle.py: VP031 format-only PRE correction; test_knowledge_candidate_integration.py: VP031/032/040 correction/drain | PENDING fixture; original incident replay absent. Open residual risk RC-002 (correction child edit to the pinned PRE manifest); package `2026-12-02-b0afaed-review-remediation` VP-004..VP-006 in test_knowledge_return_correction_lifecycle.py, PENDING |
| V05 | package `2026-12-02-b0afaed-review-remediation` VP-001..VP-003 (test_knowledge_return_correction_lifecycle.py) and VP-002 (test_knowledge_return_correction.py): certain-missing evidence settles as ineligible, other held classes stay held; test_knowledge_core.py: historical accepted result protection; test_knowledge_candidate_integration.py: receipt violation | PENDING. Open residual risks RC-001, DOC-002; the former "missing evidence refusal" mapping pinned the defective classification |
| V06 | test_knowledge_candidate_integration.py: disabled checked intent, no live policy/registry/optional selector call; test_resolve_knowledge_context.py: unavailable registry read report | PARTIAL: paired enabled optional failure through actual unrelated transition not demonstrated |
| V07 | test_check_knowledge_targets.py: required registry retained, unplanned mapping rejected; test_harness_admission.py: missing pending schedule | PENDING |
| V08 | test_knowledge_operator_recovery.py: idle recovery single CAS and epoch; test_knowledge_candidate_integration.py: external owner retirement and crash cleanup | PENDING fixture, installed user verification |
| V09 | test_knowledge_candidate_integration.py: external unknown execution and idle owner transfer; test_knowledge_operator_recovery.py: unenrolled quarantine, retired/new owner refusal | PENDING fixture, installed user verification |
| V10 | test_workflow_lifecycle_smoke.py: illegal transition and approval guard; test_knowledge_candidate_integration.py: VP011 out-of-scope | PENDING |
| V11 | test_knowledge_core.py: history cannot drop accepted result; test_knowledge_recovery.py: historical pointer hash and snapshot tamper; test_knowledge_operator_recovery.py: audit records | PENDING |
| V12 | test_workflow_lifecycle_smoke.py: four happy paths and remediation/retest; test_knowledge_default_activation.py: feature/bug/quick and scope-expanding remediation; test_advisor_reconciliation*.mjs and test_advisor_reconciliation_runtime.py | PARTIAL: separate suites mapped; full final execution and end-to-end advisor cross-boundary trace unverified |
| V13 | test_knowledge_default_activation.py: legacy active/blocked/terminal and staged profile matrix; v5-compatibility-fixtures CI; test_knowledge_activation.py: unknown and mixed profile rejection | FAIL → PENDING G01 retest |
| V14 | test_runtime_state_publication.py: unverified durable budget never resets across calls | PARTIAL: automatic CAS replay suspended; no durable logical-operation counter |
| V15 | test_runtime_state_publication.py: semantic drift and no-progress refusal | PENDING |
| V16 | test_knowledge_candidate_integration.py: interrupted native execution recovery and retry; test_knowledge_operator_recovery.py: pre-CAS orphan records | FAIL → PENDING G01 retest |
| V17 | test_runtime_state_publication.py: confirmed commit survives cleanup failure; test_knowledge_candidate_integration.py: external owner retirement crash cleanup; test_knowledge_worktree.py: idempotent exact binding recovery | PENDING |
| V18 | test_knowledge_return_correction_lifecycle.py: VP031 format-only PRE, original parent; test_knowledge_default_activation.py: B3 redelivery/review | PENDING. Open residual risk RC-002 (manifest edit case not covered by VP031); see V04 |
| V19 | test_resolve_knowledge_context.py: optional freshness/registry failure; test_evaluate_jev_optional_dispatch.py: optional decision fallback | PARTIAL: actual optional resolver timeout + legal transition integration not demonstrated |
| V20 | test_knowledge_candidate_integration.py: initial registry conflict survives activation adapter; test_check_knowledge_targets.py: removal and byte drift require successor | PENDING |
| V21 | test_knowledge_core_task_guard.mjs: D05 read-only bypass does not repair corrupt occupant or authorize writes; VP012 foreign sessions | PENDING. Open residual risks PG-002 (owner-lineage refusals untested), PG-001 (guard re-verification cost), PG-003 (Python/JS directory-identity parity) |
| V22 | test_harness_admission.py: V22 schedule parity, VP001 retry; test_knowledge_candidate_integration.py: VP001/029 real POST retry/history | PENDING |
| V23 | test_harness_admission.py: V23 claim allocation recheck; test_knowledge_return_correction_lifecycle.py: cycle/input pins | PENDING |
| V24 | test_knowledge_bootstrap.py: checked replay pinned not fresh; test_tester_stage.py: attempt/summary capability parity; test_knowledge_default_activation.py: staged reader matrix | PENDING |
| V25 | test_runtime_state_publication.py: conservative failure outcome; test_check_knowledge_targets.py: bound reconciliation keeps required registry; package `2026-12-02-b0afaed-review-remediation` VP-001..VP-003 (test_knowledge_return_correction_lifecycle.py), VP-002 (test_knowledge_return_correction.py) | PARTIAL: complete required-operation consumption inventory and paired integration unverified. Open residual risks RC-001, DOC-002; the former "missing evidence refusal" mapping pinned the defective classification |

### Incident evidence

Repository tree contains `fixtures/pre_incident_n4/pre-test-report.md`. Existing synthetic correction and PRE diagnostics suites are candidates for replay, but the complete real incident state/session/dispatch/evidence bundle (including the user's installed PRE incident) was not available here. No original incident replay or measured restart reduction is claimed. Do not reconstruct missing evidence or fabricate terminal outcomes. Keep the prior R3 final report and its blocked status intact.

## G.3 — Workflow and compatibility regression

Use the existing CI workflow `.github/workflows/agent-contracts.yml`; it already exercises active default v6, harness profile, Windows publication and isolated v5 fixture. No new CI framework or synthetic fixture duplication needed for the mapped cases.

| Workflow | Source coverage | Final execution |
|---|---|---|
| wf_feature_development | lifecycle happy path, blocked/resume, approval, PRE, mandatory test/review; active feature with preparation | NOT RUN/CI BLOCKED |
| wf_bug_resolving | full planning lifecycle; active bug and supplied plan | NOT RUN/CI BLOCKED |
| wf_quick_update | direct/targeted exploration, remediation, scope-expanding approval; active quick | NOT RUN/CI BLOCKED |
| wf_code_review | remediation/re-review, test-only remediation, terminal refusal; advisor lifecycle suites | NOT RUN/CI BLOCKED |

Run the existing jobs on a clean checkout of the code checkpoint (or its documentation-only successor). Representative targeted commands from repository root (bash):
```sh
python -m unittest discover -s .agents/tests -p 'test_workflow_lifecycle_smoke.py' -v
PYTHONPATH=.agents/tests python -m unittest -v test_knowledge_candidate_integration.CandidateIntegrationTests.test_interrupted_native_execution_recovery_and_retry
python -m unittest discover -s .agents/tests -p 'test_runtime_state_publication.py' -v
python -m unittest discover -s .agents/tests -p 'test_knowledge_default_activation.py' -v
python -m unittest discover -s .agents/tests -p 'test_knowledge_bootstrap.py' -v
python -m unittest discover -s .agents/tests -p 'test_tester_stage.py' -v
python -m unittest discover -s .agents/tests -p 'test_knowledge_operator_recovery.py' -v
python -m unittest discover -s .agents/tests -p 'test_knowledge_return_correction_lifecycle.py' -v
python -m unittest discover -s .agents/tests -p 'test_harness_admission.py' -v
node --test .agents/tests/test_knowledge_core_task_guard.mjs .agents/tests/test_knowledge_native_guard.mjs
node --test .agents/tests/test_advisor_reconciliation*.mjs .agents/tests/test_advisor_review_lifecycle.mjs
```
These are instructions, not execution records. Active and pinned-v5 environments must follow CI setup, including `prepare_v5_compatibility_fixture.py` in the isolated checkout only. Do not change installed release switches to obtain a pass.

| Profile | Required compatibility |
|---|---|
| v5 legacy | Supported historical / fixture paths; no automatic upgrade |
| v6 unprofiled | Fresh default delivery; pinned state replays without fresh flags |
| B1 | Pinned identity and preparation |
| B2 | Protected result index and delivery revision |
| B3 | Typed reservations, retry accounting, legacy bool receipt compatibility |
| B4 | B3 capabilities plus planning controls |
| harness v1 | Harness-specific correction/recovery/owner lineage; not B-family; enrollment-off drain |
| unknown/mixed | Fail-closed, no identity/authority changes |

Source flags in workflow_definition.py: CURRENT_DEFINITION_VERSION=6, DEFAULT_DEFINITION_VERSION=6, B1/B2/B3/B4 writers False, HARNESS_ENROLLMENT_ENABLED=False. No flag changes in G. Final V13/V24 cross-runtime parity and installed smoke not certified.

## G.4 — Simplification, invariant and recovery inventory

Source-level comparison only:
- F01 consolidated state/transition row extraction. Prior checkpoint measured identical rows for all models (bug 18 states/73 edges, review 15/47, feature 17/59, quick 17/66). Preserved ambiguity refusals and semantic/live guards.
- F02 removed one duplicate intent content read per context and one repeated transfer-chain verification per local owner audit pass; added count assertions. No cross-call cache. Counts are intended source-path savings, final test execution unverified.
- E02 avoids unconditional live policy resolution in bound reconciliation; pinned approved intent and mandatory registry/evidence remain required; bool/null drift telemetry comparison now also covers orphan arm in G01.
- C04 deliberately keeps automatic CAS retries disabled until durable equivalent operation and budget exist.
- Production diff vs baseline (not performance): 43 changed files, +2202/-346 lines, 19 commits at evaluated code checkpoint. Added report is excluded from these counts. Line count is not a simplification target.

| Metric | Baseline | Final |
|---|---|---|
| Recoverable restart count/rate | NOT MEASURED | NOT MEASURED |
| Validation failures by code/stage; auto-reconcile success | NOT MEASURED | NOT MEASURED |
| Dispatch/replayed stages/wasted tests; attempts per logical operation | NOT MEASURED | NOT MEASURED |
| Validation/tool calls and wall-clock; token use | NOT MEASURED | NOT MEASURED |
| Historical replay / intent read counts | Source-level duplicate paths identified | Source-level removals above; execution NOT RUN |
| Hard invariant regressions / duplicate recovery mutation | NOT MEASURED | NOT MEASURED; final tests blocked |

Do not report the directional 80–90% restart reduction target as a result. No comparable real workload/sample or timing was available.

| Invariant | Retained owner / boundary | Required regressions |
|---|---|---|
| INV-01 | Native/Python owner, role, worktree and publication guard | V02,08,09,10,23 |
| INV-02 | Approval, scope, intent, schedule and remediation checks | V02,07,10,20,23 |
| INV-03 | runtime_state_publication CAS/locking, exact stale-write refusal | V01,02,03,14,16,17 |
| INV-04 | Canonical workflow model + live mandatory transition guards | V10,12,23,25 |
| INV-05 | Actual result/checker, stage dependencies, correction and freshness | V04,05,11,18 |
| INV-06 | Digest-verified immutable pointers, history, raw profile and approval | V05,11,16,18,20,24 |
| INV-07 | Reconcile exact durable commit/lifecycle before retry; safe hold | V01,03,04,09,14–18,22 |
| INV-08 | Existing signed/local enrollment and owner transfer policy | V08,09,13,24 |
| INV-09 | Mandatory test, review, advisor and knowledge obligations | V05,07,12,25 |

Recovery inventory (not an exhaustive error-code audit):
- Mutable state CAS conflict: reread/reconcile; hold automatic replay if durable operation budget/equivalence unknown. Immutable evidence mismatch: refuse, retain bytes.
- Confirmed publication with cleanup failure: observe durable result, exact idempotent cleanup only. Orphan arm: exact lock and no child/index evidence, recompute boundary, compare verified receipts, retain pins.
- Valid execution but mechanically malformed unsealed return: existing constrained correction; sealed delivery: existing revision route. Missing/unsafe execution evidence: refuse/hold, require genuine evidence; never fabricate successful testing.
- Owner/session loss: enrolled original authority and verified retirement/epoch plus existing idle checks; unknown execution, foreign or unenrolled authority: quarantine/hold.
- Optional knowledge unavailable/stale: explicit defer/mandatory-only source fallback; mandatory registry or approved intent conflict: refuse affected operation, explicit successor reapproval only, no repin.
- Read-only permission: independent applicable read guards; no mutation authority from diagnostics or profile telemetry.

## G.5 — Handoff and release constraints

Changed-file inventory at code checkpoint (from Git compare, exact paths; report-only successor adds this report):
- `.agents/orchestration/ORCHESTRATOR.md` (+1/-0)
- `.agents/orchestration/contracts/DISPATCH_CONTRACT.md` (+1/-1)
- `.agents/orchestration/contracts/RUNTIME_CONTRACT.md` (+64/-2)
- `.agents/scripts/check_knowledge_targets.py` (+32/-16)
- `.agents/scripts/knowledge-core-task-guard.mjs` (+99/-18)
- `.agents/scripts/knowledge_activation.py` (+20/-16)
- `.agents/scripts/knowledge_bootstrap.py` (+13/-8)
- `.agents/scripts/knowledge_core.py` (+115/-30)
- `.agents/scripts/knowledge_delivery_revision.py` (+3/-1)
- `.agents/scripts/knowledge_lifecycle.py` (+2/-1)
- `.agents/scripts/knowledge_operator_recovery.py` (+12/-4)
- `.agents/scripts/knowledge_owner_recovery.py` (+101/-12)
- `.agents/scripts/knowledge_provenance.py` (+5/-1)
- `.agents/scripts/knowledge_recovery.py` (+64/-32)
- `.agents/scripts/knowledge_recovery_control.py` (+8/-5)
- `.agents/scripts/knowledge_return_correction.py` (+176/-12)
- `.agents/scripts/knowledge_return_rejection.py` (+2/-2)
- `.agents/scripts/knowledge_runtime.py` (+62/-8)
- `.agents/scripts/knowledge_transition.py` (+104/-39)
- `.agents/scripts/knowledge_worktree.py` (+31/-8)
- `.agents/scripts/resolve_knowledge_context.py` (+35/-6)
- `.agents/scripts/runtime_state_publication.py` (+155/-8)
- `.agents/scripts/tester_stage.py` (+25/-10)
- `.agents/scripts/validate_runtime_state.py` (+11/-21)
- `.agents/scripts/validate_workflow_contracts.py` (+13/-47)
- `.agents/scripts/workflow_definition.py` (+43/-1)
- `.agents/tests/test_check_knowledge_targets.py` (+65/-0)
- `.agents/tests/test_evaluate_jev_optional_dispatch.py` (+3/-0)
- `.agents/tests/test_harness_admission.py` (+46/-0)
- `.agents/tests/test_knowledge_activation.py` (+49/-6)
- `.agents/tests/test_knowledge_bootstrap.py` (+47/-0)
- `.agents/tests/test_knowledge_candidate_integration.py` (+177/-7)
- `.agents/tests/test_knowledge_core.py` (+81/-0)
- `.agents/tests/test_knowledge_core_task_guard.mjs` (+24/-8)
- `.agents/tests/test_knowledge_default_activation.py` (+30/-10)
- `.agents/tests/test_knowledge_operator_recovery.py` (+61/-0)
- `.agents/tests/test_knowledge_recovery.py` (+42/-0)
- `.agents/tests/test_knowledge_return_correction.py` (+26/-0)
- `.agents/tests/test_knowledge_return_correction_lifecycle.py` (+25/-0)
- `.agents/tests/test_resolve_knowledge_context.py` (+39/-0)
- `.agents/tests/test_runtime_state_publication.py` (+233/-3)
- `.agents/tests/test_tester_stage.py` (+54/-0)
- `docs/domain/harness/knowledge-intent-binding.md` (+3/-3)

Phase 2 must preserve the V01–V25/INV-01–09 coverage and all above safety boundaries; use the actual accepted final SHA, not this provisional checkpoint, if more fixes are required. No test may be removed without equivalent coverage. Source-level audit is partial: complete validator/error-code and mandatory consumer inventory remain open; no claim of exhaustive cross-language reader/writer audit. Unresolved V01/V14 (durable retry budget), V06/V19/V25 paired integration and V12 integrated advisor lifecycle require explicit disposition or verified closure. CI blocked means the new G01 regression fix is not validated. Additional gaps: original incident bytes, actual runtime smoke, comparable baseline measurements. Do not mark Phase 1 complete.

Rollback: branch is draft and unmerged; keep baseline and every commit reachable. Prefer reviewed revert of the specific defective commit(s), rerun required gates; no force push or rewriting runtime evidence. Already-pinned workflows must drain using compatible readers. Do not downgrade an active profile or transfer authority to make rollback convenient. No automatic release or enrollment.

User runtime verification (existing real workflows; no extra runtime machinery):
1. Record workflow ID, raw profile, commit/installed extension version and relevant release flags. Check source/installed parity; don't enable staged profiles just for smoke.
2. Exercise normal feature/quick/bug/review lifecycle as naturally applicable; retain approval, PRE/POST, review/remediation/retest, advisor reconciliation evidence.
3. If an actual recoverable failure occurs, retain exact error, state before/after, guard/lock/owner/cycle and dispatch IDs, evidence pointers, elapsed time, retry/dispatch counts. No manual SHA or state edits. Verify same workflow resumes only where supported, no duplicate mutation/test dispatch; if mandatory evidence missing, verify correct refusal.
4. Report PASS/FAIL/NOT RUN per applicable case; attach evidence with secrets redacted. Unknown outcomes are not success. Installed OMP acceptance remains PENDING_USER.

Exit gate: full final repository CI/targeted scenario evidence + explicit disposition of partial coverage and accepted exceptions + user runtime verification. This checkpoint is not release-ready.
