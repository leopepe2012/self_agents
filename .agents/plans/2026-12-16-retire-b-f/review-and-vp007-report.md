# Review and VP-007 report — wf-review-retire-b-f-20261217

Standalone `wf_code_review` (no knowledge core, no advisor enrollment) over the cancelled workflow `wf-feat-retire-b-f-20261216`. Runtime: `.agents/orchestration/runtime/wf-review-retire-b-f-20261217.json`; evidence: `.agents/orchestration/runtime/wf-review-retire-b-f-20261217-evidence/`. No production, test, contract or docs file was changed; nothing staged or committed. The old workflow's state and evidence were only read (state SHA-256 `d0e5734ee6039bb3bf886317d6c4217d6228fb353db378d904fd38839491fbaf` before and after).

## A. VP-007 — conclusion: **PASS on evidence** (orchestrator read-only audit)

Every `evidence_required` item of VP-007 ("CLI exit, reviewed trace/activation references and actual ordered dispatch/aggregate evidence") has a concrete, hash-matching record. Limits: this audit was done by the orchestrator, not a tester in the cancelled workflow, so it does not retroactively become that workflow's final TESTING evidence. It closes `GAP-VP007-ORCH-RECEIPTS` as an evidence question only.

Paths below are relative to `.agents/orchestration/runtime/wf-feat-retire-b-f-20261216-evidence/` unless they start with `.agents/` or `docs/`.

### A1. CLI step

| Item | Evidence | SHA-256 |
|---|---|---|
| `validate_planning_artifacts.py` on the four files, rerun 2026-12-17, exit 0 | `.agents/orchestration/runtime/wf-review-retire-b-f-20261217-evidence/vp007-validate-planning-artifacts.txt` | `80681f33cb501572f8ed83022a92607d2a1122987cbfea3f726e29b798a72a29` |
| post-1 run of the same step (byte-identical output) | `dispatch-38ba61681706177105d426c1890b083b1c6532e01353a20e55d775e7f0c6e3c6/VP007s1.log` | `80681f33cb501572f8ed83022a92607d2a1122987cbfea3f726e29b798a72a29` |

The CLI output says "no semantic readiness assessment". The trace-graph check (missing IDs, duplicate owners, uncovered changed requirements) is in A2: `planning_trace` in `plan-check-2.json`, outcome `passed`, `findings: []`.

### A2. Plan and scope receipts match the four approved artifacts

| Artifact | Current SHA-256 | Where it is pinned |
|---|---|---|
| `.agents/plans/2026-12-16-retire-b-f/spec.md` | `b1445783e00eaae4e6eff198390e84171b59402c2c7edfad441de639860b6a04` | `scope-check-2.json` `controls` (`worktree_plan`, mode 438); `plan-check-2.json` `planning_trace.sources.spec` |
| `.agents/plans/2026-12-16-retire-b-f/implementation-plan.md` | `1119ca9e3eb63093d32caa6b6e4f6394edb3c228b6b4c47b867cc9f924e5c68d` | `controls`; `plan_digest` in plan/scope check and `knowledge-intent.json`; `planning_trace.sources.implementation_plan` |
| `.agents/plans/2026-12-16-retire-b-f/tasks.md` | `dd6d3e96d59f2e7489502962d2047a0eb35a586893e460a50787cd819ff88b12` | `controls`; `planning_trace.sources.tasks` |
| `.agents/plans/2026-12-16-retire-b-f/verification-plan.md` | `4208e34e20327094879646d61d000fca5e28b14b92018c8558ef04ad8871816b` | Not in `controls` (by design). Pinned by `verification_revision_identity` (`knowledge-verification-identity/v1`, mode 438) and `planning_trace.sources.verification_plan` |

- `plan-check-2.json` `83364ebc56bfe0eb2df7a3e4294bc1f90fad77bf08e8afe60ef3c39b79cfe702`: `contract knowledge-plan-check/v2`, `outcome passed`, `findings []`, `planning_trace.graph_digest 795afe19754b9aa7a5871e80763acfd7770961ce90448583e1199a6f277361ac`. It points to `scope_check` `scope-check-2.json` `13ec349b4b1e1ff4d0f2ae57394f5618a110e5506fad993e89d4c928ff987099`.
- The retained snapshots `core-artifact-<sha>.bin` for all four hashes above re-hash to their names.
- `planned_paths` (76) equals the union of TASK-001/002/003 paths in `tasks.md`, with no difference. `execution_unit_projection.units`: TASK-002 (34 paths, no dependencies) and TASK-003 (26 paths, depends on TASK-002).
- Approval chain: `decisions/user-plan-approval.json` `86c615716bd08cb496df2ed4314d17b701d1d18b7bab9d52c6fea367c8b69e2c` (`user-approval:wf-feat-retire-b-f-20261216/plan-review-2`, `plan_check` = plan-check-2). `decisions/t6-decision.json` cites plan-check-2, approval, intent and `aggregate-baseline.json` `cd5cabbe36fa4096121704788de4e49003141ad0d87e41973d966fa85384fb7c`. `knowledge-intent.json` `24e56a746a4527e14d21de4cc8f8ddab7713f608fdee7ec42372594c0850e353` pins `plan_digest`, `scope_check_digest 13ec349b…`, `staging_digest d6c44a3c…` and the same approval ref. The runtime's `execution.project_knowledge.plan_check` = plan-check-2.

### A3. Staging schedule

`staging-schedule.json` `d6c44a3cd118f20660563beca212035731cce0dae816fff6388529e33b201467` (= `scope-check-2.json` `staging_digest` and intent `staging_digest`):
`{"contract":"knowledge-staging-schedule/v2","writer_unit_id":"TASK-003","allowed_before_writer_units":["TASK-002"],"allowed_before_writer_checkpoints":["PRE_IMPLEMENT_TESTING"],"must_reconcile_by":"IMPLEMENTATION_EXIT"}` — matches all four required values. `plan-check-2.json` `unit_staging_candidate.schedule_digest c1932cc9897ab3951e22f52408265a6421c09e112f39fc3786bb2d7f2bacb7be` equals `unit_debt.schedule_digest` in every receipt below. `pre-2` was reserved only in plan text and the approval question (by design: "dispatch coordination, not extra schedule fields") and was never dispatched.

### A4. Actual dispatch order

Lifecycle records carry no timestamps. Order is proven by `execution.project_knowledge.boundary_history` order, boundary `entry_sequence`/`attempt`, writer-1's `unit_dependency_receipts`, and the receipts' `previous_result` chain. Every boundary, claim and admitted/started/terminal pointer re-hashes to its recorded SHA-256.

| # | Dispatch | Boundary (lifecycle key) | State / entry_seq / slot / attempt | Native terminal | Resolution |
|---|---|---|---|---|---|
| 1 | pre-1 | `715b68d5a352cb25d6b31011e21086c57542e4faa7adb240460af7fe8d87ee8b` | PRE / 6 / `checkpoint:PRE_IMPLEMENT_TESTING` / 1 | completed | accepted, `core-finalization-journaled-resolution-7b1e1527fae73ca1472ec562a2cda48991e7a7f5ab5b7ded9e69eb0e61838cc1.json` |
| 2 | impl-1 | `27015fbac6b632c85f4917c07499d03a4f9270813a2bec194d3c3478eb93db52` | IMPLEMENTATION / 7 / `unit:TASK-002` / 1 | completed | **interrupted**, `results/impl-1.interrupted-resolution.json` `2a2042942d383a14b4b96dd27315b25989ca881d12bf84795e666ca0e1b02df8` |
| 3 | impl-2 | `ac86e62455a2358c2a1c529fe0ec1e6eb066400d284ce3905c9834bfa17b92ec` | IMPLEMENTATION / 7 / `unit:TASK-002` / 2 | completed | accepted, `…-1b94a8973a82c6a9981001044e94c2d703ad192b8584b7676124f47afe286c3a.json` |
| 4 | writer-1 | `70e627b757a94a75585cbe747644829b7b87b8f514137bf7e4a0329fd0b5f4f9` | IMPLEMENTATION / 7 / `unit:TASK-003` / 1; `unit_dependency_receipts.TASK-002` = impl-2 receipt | completed | accepted, `…-05efcda4932c2f3f27150a7ee33f08b094fa8bc413918ad7531e0b5650198d8b.json` |
| 5 | post-1 | `6b983f9ec399f6d51a9eefb9eaa537430694bb8865834285e87ed3facb550ffd` | TESTING / 8 / — / 1 | completed | failed, `…-eb820bf1de0844b56b6f2291d715894fd721be61b88245a3f2a32284f3acadcc.json` |
| 6 | post-2 | `dac5eb1c44584edf6cb918069714363593e4ce7e8d67b3099e5b0dba42bb4028` | TESTING / 10 / — / 2 | **aborted** | **interrupted**, `results/post-2.interrupted-resolution.json` `5433366c1f666fc8d133680dc674e94f8e0e850d1d75cc657b0219d77c47993b` |


### A4a. Native lifecycle files (each recomputed SHA-256 equals the pointer in its resolution)

| Dispatch | Resolution file (SHA-256) | Phase | Lifecycle file | SHA-256 |
|---|---|---|---|---|
| pre-1 | `core-finalization-journaled-resolution-7b1e1527fae73ca1472ec562a2cda48991e7a7f5ab5b7ded9e69eb0e61838cc1.json` (`7b1e1527fae73ca1472ec562a2cda48991e7a7f5ab5b7ded9e69eb0e61838cc1`) | admission | `core-lifecycle-715b68d5a352cb25d6b31011e21086c57542e4faa7adb240460af7fe8d87ee8b-admitted.json` | `3c078b444d7a83f7a1d84d2c69d373187be53ea6efbbc550d90aeb14532a4850` |
| pre-1 | `core-finalization-journaled-resolution-7b1e1527fae73ca1472ec562a2cda48991e7a7f5ab5b7ded9e69eb0e61838cc1.json` (`7b1e1527fae73ca1472ec562a2cda48991e7a7f5ab5b7ded9e69eb0e61838cc1`) | started | `core-lifecycle-715b68d5a352cb25d6b31011e21086c57542e4faa7adb240460af7fe8d87ee8b-started.json` | `a050d0f159a8f696f331422dc4ccd746efbc2648d032326235d0f98ef72b58d1` |
| pre-1 | `core-finalization-journaled-resolution-7b1e1527fae73ca1472ec562a2cda48991e7a7f5ab5b7ded9e69eb0e61838cc1.json` (`7b1e1527fae73ca1472ec562a2cda48991e7a7f5ab5b7ded9e69eb0e61838cc1`) | terminal | `core-lifecycle-715b68d5a352cb25d6b31011e21086c57542e4faa7adb240460af7fe8d87ee8b-terminal.json` | `940769d93355973ac78e4d3b76452b802565914ac994523e336553096d65aea3` |
| impl-1 | `impl-1.interrupted-resolution.json` (`2a2042942d383a14b4b96dd27315b25989ca881d12bf84795e666ca0e1b02df8`) | admission | `core-lifecycle-27015fbac6b632c85f4917c07499d03a4f9270813a2bec194d3c3478eb93db52-admitted.json` | `e4dffb9795de12f0442d707cff36b8ef3e8bf03c24fd18503cf6c26434393f37` |
| impl-1 | `impl-1.interrupted-resolution.json` (`2a2042942d383a14b4b96dd27315b25989ca881d12bf84795e666ca0e1b02df8`) | started | `core-lifecycle-27015fbac6b632c85f4917c07499d03a4f9270813a2bec194d3c3478eb93db52-started.json` | `1fbf2f0df17cb7939c953fcd7ea27a79fe300fcc010ecbad841a3a87d22f35a1` |
| impl-1 | `impl-1.interrupted-resolution.json` (`2a2042942d383a14b4b96dd27315b25989ca881d12bf84795e666ca0e1b02df8`) | terminal | `core-lifecycle-27015fbac6b632c85f4917c07499d03a4f9270813a2bec194d3c3478eb93db52-terminal.json` | `4e4680ac0942661d4b14344c2992c568d2792f8c095144cda8121f1816008aab` |
| impl-2 | `core-finalization-journaled-resolution-1b94a8973a82c6a9981001044e94c2d703ad192b8584b7676124f47afe286c3a.json` (`1b94a8973a82c6a9981001044e94c2d703ad192b8584b7676124f47afe286c3a`) | admission | `core-lifecycle-ac86e62455a2358c2a1c529fe0ec1e6eb066400d284ce3905c9834bfa17b92ec-admitted.json` | `19a1442423f424448aad580d6d59df4540c2deb6351c88b1f5af0161acbdf369` |
| impl-2 | `core-finalization-journaled-resolution-1b94a8973a82c6a9981001044e94c2d703ad192b8584b7676124f47afe286c3a.json` (`1b94a8973a82c6a9981001044e94c2d703ad192b8584b7676124f47afe286c3a`) | started | `core-lifecycle-ac86e62455a2358c2a1c529fe0ec1e6eb066400d284ce3905c9834bfa17b92ec-started.json` | `79b70e709e3f2331dc626dd1f53ed9e28b46bb4933a3afd212ee6f1c9ed9578d` |
| impl-2 | `core-finalization-journaled-resolution-1b94a8973a82c6a9981001044e94c2d703ad192b8584b7676124f47afe286c3a.json` (`1b94a8973a82c6a9981001044e94c2d703ad192b8584b7676124f47afe286c3a`) | terminal | `core-lifecycle-ac86e62455a2358c2a1c529fe0ec1e6eb066400d284ce3905c9834bfa17b92ec-terminal.json` | `5b0d074a9fac62f25c22f866614414d3dd9a1c83b594e386d37fc5dd59945f92` |
| writer-1 | `core-finalization-journaled-resolution-05efcda4932c2f3f27150a7ee33f08b094fa8bc413918ad7531e0b5650198d8b.json` (`05efcda4932c2f3f27150a7ee33f08b094fa8bc413918ad7531e0b5650198d8b`) | admission | `core-lifecycle-70e627b757a94a75585cbe747644829b7b87b8f514137bf7e4a0329fd0b5f4f9-admitted.json` | `826eaadd0bf730927b8471cad110b165abc41c8d30e4f7598dc153e1d7b80045` |
| writer-1 | `core-finalization-journaled-resolution-05efcda4932c2f3f27150a7ee33f08b094fa8bc413918ad7531e0b5650198d8b.json` (`05efcda4932c2f3f27150a7ee33f08b094fa8bc413918ad7531e0b5650198d8b`) | started | `core-lifecycle-70e627b757a94a75585cbe747644829b7b87b8f514137bf7e4a0329fd0b5f4f9-started.json` | `51f4c4687aa107ed3528b2eae3f46496165b14dab068512b3b5ab156de8f95dd` |
| writer-1 | `core-finalization-journaled-resolution-05efcda4932c2f3f27150a7ee33f08b094fa8bc413918ad7531e0b5650198d8b.json` (`05efcda4932c2f3f27150a7ee33f08b094fa8bc413918ad7531e0b5650198d8b`) | terminal | `core-lifecycle-70e627b757a94a75585cbe747644829b7b87b8f514137bf7e4a0329fd0b5f4f9-terminal.json` | `f5cbec8a4ae0bd8b4cf2313671ef3a0a4cbe498b6467b7bc6128867950fe8dee` |
| post-1 | `core-finalization-journaled-resolution-eb820bf1de0844b56b6f2291d715894fd721be61b88245a3f2a32284f3acadcc.json` (`eb820bf1de0844b56b6f2291d715894fd721be61b88245a3f2a32284f3acadcc`) | admission | `core-lifecycle-6b983f9ec399f6d51a9eefb9eaa537430694bb8865834285e87ed3facb550ffd-admitted.json` | `140489c45c12e0dadba4e2ba2507a7cc5af5f494a6b87a924d87abba438b4ac5` |
| post-1 | `core-finalization-journaled-resolution-eb820bf1de0844b56b6f2291d715894fd721be61b88245a3f2a32284f3acadcc.json` (`eb820bf1de0844b56b6f2291d715894fd721be61b88245a3f2a32284f3acadcc`) | started | `core-lifecycle-6b983f9ec399f6d51a9eefb9eaa537430694bb8865834285e87ed3facb550ffd-started.json` | `6000a523351340122816f4fda8301d6dee16af1b6039a3ff37e4fa3a74df9965` |
| post-1 | `core-finalization-journaled-resolution-eb820bf1de0844b56b6f2291d715894fd721be61b88245a3f2a32284f3acadcc.json` (`eb820bf1de0844b56b6f2291d715894fd721be61b88245a3f2a32284f3acadcc`) | terminal | `core-lifecycle-6b983f9ec399f6d51a9eefb9eaa537430694bb8865834285e87ed3facb550ffd-terminal.json` | `e0f0e35b2eb29ce3f3000224e64bb44af56fc9a1c59c182ae9408a463cd8f2cf` |
| post-2 | `post-2.interrupted-resolution.json` (`5433366c1f666fc8d133680dc674e94f8e0e850d1d75cc657b0219d77c47993b`) | admission | `core-lifecycle-dac5eb1c44584edf6cb918069714363593e4ce7e8d67b3099e5b0dba42bb4028-admitted.json` | `d67a7bb370a6d9b9650f18e8b7e9d07f4811532fc14e8e6925aa0eb279947730` |
| post-2 | `post-2.interrupted-resolution.json` (`5433366c1f666fc8d133680dc674e94f8e0e850d1d75cc657b0219d77c47993b`) | started | `core-lifecycle-dac5eb1c44584edf6cb918069714363593e4ce7e8d67b3099e5b0dba42bb4028-started.json` | `eda71d42314750033f2c291a2d6722d56fb54012dd5fdb443f9adc9d6acb50f2` |
| post-2 | `post-2.interrupted-resolution.json` (`5433366c1f666fc8d133680dc674e94f8e0e850d1d75cc657b0219d77c47993b`) | terminal | `core-lifecycle-dac5eb1c44584edf6cb918069714363593e4ce7e8d67b3099e5b0dba42bb4028-terminal.json` | `01c2e63a97462cd137289c3764022235413e52d9abaca8782f1131e1be8d605e` |

_Added 2026-12-17 after report delivery: lists the lifecycle files that A4 summarized by boundary key. No conclusion changed._

History (11 entries): seq 6 `approved → PRE_IMPLEMENT_TESTING` (t6), 7 `baseline_ready` (t7), 8 `implementation_ready → TESTING` (`decisions/t9-decision.json` `3cedb21ef33252beb44a5b7a9adaaf7042929324517d9dc878ecc731d85d4ed5`), 9 `testing_blocked` (t10b), 10 `resume_testing` (t11), 11 `cancelled` (t12). The PRE checkpoint precedes both TASK-002 attempts, and both come before the single writer. Read-only `--phase core-history`: exit 0, `{"findings": [], "intent_count": 1, "outcome": "history_checked", "resolution_count": 6}` (`vp007-core-history.json` `21c43eaf4dfcdf9a2ad4b71c7fa37f66f0958fede716798f8d04361b119bd981`). `--phase core-recovery-status` refuses a terminal record (`Historical state is read-only`, exit 2, `vp007-core-recovery-status.json` `bc95ac264f4e5bb85f966305c2d4b55fd77e925c2c6428f90fa25e139323d6cc`), so it gives no evidence either way.

### A5. Knowledge receipts and implementation-exit aggregate

| Dispatch | Receipt | outcome | pending | ordinary_success | unit_debt.disposition | previous_result |
|---|---|---|---|---|---|---|
| pre-1 | `core-finalization-receipt-a291be103527af7626b245f819dd3761e944b62f598988477ec126d02afbe81e.json` | pending | 12 (5 `registry_operation_pending` on `docs/domain/index.md`, 7 `target_doc_pending`) | true | deferred (`checkpoint:PRE_IMPLEMENT_TESTING`) | null |
| impl-2 | `core-finalization-receipt-3cf9d71e6a84fc4f70aaa671533199255e0fa2d8bd1b50e852b3af36702654c8.json` | pending | the same 12 | true | deferred (`unit:TASK-002`) | pre-1 receipt |
| writer-1 | `core-finalization-receipt-07222cda60210f26417b42aed207735110a662b0f58283ffb2929ba3527e0d2b.json` | **passed** | none | true | **reconciled** (`unit:TASK-003`) | impl-2 receipt |

Implementation exit (t9, history seq 8): `core-transition-provenance-c3707f5b0fba306ee70809917baa080bf3972c921c7f78d6774c697e2c14216c.json` pins `execution_unit_aggregate` with `unit_receipts.TASK-002 = 3cf9d71e…`, `unit_receipts.TASK-003 = 07222cda…`, and `knowledge_writer_receipt` = `knowledge_latest_result` = `07222cda…` (outcome passed, no pending). The intent is `24e56a74…` and the plan_check is plan-check-2. The aggregate was debt-free at IMPLEMENTATION_EXIT, before POST. Only the PRE checkpoint and TASK-002 deferred debt, which the schedule allows.

## B. Code review findings (`RetireBFReviewer`, code_reviewer, return-only)

Raw return, taken verbatim from the subagent transcript archive: `.agents/orchestration/runtime/wf-review-retire-b-f-20261217-evidence/review-1.raw-return.md` `5d82fc41c840118b20b8f2c9f9d719f25f3f7c4e6c3f776ac7b6dd7c96f1ea68`.

- Receipt: `status complete`, runtime omp, model `openai-codex/gpt-6.3-astra`, gate `.codex/AGENTS.md` (correct for a non-Claude model).
- Boundary: `changed_paths []`, `write_intent none`. Proposed event: `findings_found`. Assessment: **needs changes** (0 Critical, 1 High, 2 Medium, 2 Low, 1 Info).
- Coverage: all 76 paths at hunk level. Large deleted blocks were reviewed by symbol inventory (seven listed `skimmed_paths`).
- Delta separation used `delta-classification.json` `8a9a88f48e12139e85c7e08ba8b2fc54020986f1c6987196e620355ab17c74ff`. 49 files were equal to HEAD at group start (`git diff HEAD` = this workflow's delta). 25 TASK-003 files were diffed against `dispatch/pre-group-g3/`. RUNTIME_APPENDIX_S.md is new. `.agents/tests/test_contract_validators.py` is mixed: r4 edits came before G1 and no pre-G1 bytes exist, so it was attributed by content.

### Attributed to this workflow's delta

| ID | Sev | Finding | Position | Owner |
|---|---|---|---|---|
| RV-002 | Medium | The signed infrastructure interruption lifecycle test (`sign_infra`, foreign-dispatch and workspace-mutation negatives, actual `interrupted` publication, replay) was deleted rather than ported to S. VP-004 no longer proves the positive signed non-execution path. | `.agents/tests/test_knowledge_candidate_integration.py:7148` (hunk `@@ -7518,97 +7148 @@`); `test_knowledge_default_activation.py:281-321`; `test_knowledge_operator_recovery.py:433-445` | tester |
| RV-003 | Medium | The native publication race test finds the Python bridge name with a regex over the JS source and calls it directly, bypassing `sNative`. The S Node test uses `commit:false`. This misses the plan's "exercise via native guard entry". | `.agents/tests/test_knowledge_worktree.py:363-366,421-445`; `.agents/tests/test_knowledge_core_task_guard.mjs:617-656,1109-1150` | tester |
| RV-004 | Low | The native retired-profile test asserts only `block === true`, not the unsupported-explicit-profile reason or claim absence. | `.agents/tests/test_knowledge_core_task_guard.mjs:579-597` | tester |
| RV-005 | Low (doc) | RUNTIME_CONTRACT still promises `untracked_plan` controls, but the readers accept only `tracked_plan`/`worktree_plan`. | `.agents/orchestration/contracts/RUNTIME_CONTRACT.md:573-579` vs `check_knowledge_targets.py:1667-1673`, `knowledge_plan_controls.py:48-62` | implementer |

### Pre-existing behavior retained by this workflow (not r4)

| ID | Sev | Finding | Position | Owner |
|---|---|---|---|---|
| RV-001 | High (activation blocker for native S) | In the S correction path, the guard publishes `correction_claim` and requests admission for `correction_boundary` (`knowledge-core-task-guard.mjs:1194-1212`, `expectParent` 790-806). The Python bridge lifecycle branch instead validates against `outstanding_boundary`/`expected_review` and `dispatch_claim`, plus `entry_sequence`. Correction boundaries lack that field. Result: a native S correction can be claimed and then refused before admission. The orchestrator confirmed the static evidence: `writeLifecycle` routes through `sNative` (`knowledge-core-task-guard.mjs:488-490`), and the same bridge line is already at HEAD (`knowledge_worktree.py:285`). Not reproduced at runtime. Dormant while `S_PROFILE_WRITER_ENABLED = False`. | `.agents/scripts/knowledge_worktree.py:284-306` | implementer, then tester |

### Test infrastructure (record only)

| ID | Sev | Finding | Position | Owner |
|---|---|---|---|---|
| RV-006 | Info | Two schema fixtures `shutil.copytree` the whole `.agents/orchestration` (including `runtime/`, all workflows' evidence, including r4) with no ignore filter. This is a plausible cause of the VP-001 step-3 hang, unconfirmed. | `.agents/tests/test_runtime_state_schema.py:53-63,852-857` | tester |

### Retained compatibility interfaces (reviewer verdict: acceptable, clean up in workflow 2)

- `publish_flex_native`: justified by the loaded guard's embedded import. Rename both sides only after an OMP restart.
- `'Protected indexing requires pinned B2 profile'`: S-only gate, misleading text. Change it together with its G1 test.
- `make_scope_check(registration=None)`: a non-null value is rejected, so no authority is restored.
- `verify_preparation_accounting(profiled=)`: remove it together with its fixture callers.
- `tester_cycle_bindings`: current-cycle projection only. Does not restore B4 binding.
- `local_legacy_ref`: keep it (shared reference-membership check).

The reviewer also confirmed:

- Retired identities are removed from the Python/JS allowlists and the schema, and are rejected before retired fields are read.
- `S_PROFILE_WRITER_ENABLED` stays False, and the exact pristine S opt-in still works (writer on, active v6, no Harness).
- The guard's S subprocess path checks errors, exit status, JSON and receipt, with no fallback to ordinary publication.
- RUNTIME_APPENDIX_S.md carries the B/FLEX rules the plan requires. Anchor `#s-flexible-guard-profile-creation-disabled`, `s_validation`, the three state models and the seven doc history links are consistent, apart from RV-005.

The reviewer ran no tests or validators (adapter restriction). Triage: per the user's instruction (no remediation in this workflow; report back for the next-workflow decision), all six findings are deferred to the user. Workflow ended `DEFERRED`.

## C. Work list for workflow 2

1. **RV-001** (implementer, then tester): correction-aware lifecycle validation in the S bridge, exercised through the actual guard. Required before any native S activation.
2. **RV-002, RV-003, RV-004** (tester): restore signed-infrastructure S lifecycle coverage; drive the publication fence through the real guard; assert exact unsupported-profile reason and claim absence.
3. **RV-005** (implementer): fix the `untracked_plan` wording in RUNTIME_CONTRACT.
4. **Retained interfaces cleanup** (after restart): rename `publish_flex_native` on both the JS and Python side; change the B2 literal together with its test; drop `registration=`/`profiled=`; review `tester_cycle_bindings`; keep `local_legacy_ref`.
5. **RV-006 fixture** (tester, separately authorized): exclude `runtime/` from `test_runtime_state_schema.py` copytree. Then rerun VP-001 step 3, which never finished.
6. Outstanding verification from the cancelled workflow: VP-001 step 3, a fresh final TESTING, and tester-proven G2 boundary.
7. **Restart all OMP sessions** at an authorized settled frontier before relying on the edited `knowledge-core-task-guard.mjs`. A restart does not authorize S creation.
8. Separate this delta from r4 before any commit (`delta-classification.json` gives the per-path method; `test_contract_validators.py` needs hunk-level splitting).

## D. Paused-workflow hashes at end

| File | SHA-256 | Changed |
|---|---|---|
| `.agents/orchestration/runtime/dispatch-limit-five-20261209.json` | `17ddab968f0a71479ca9f2b3989ff1a4bb171ec9da93137986eb79901051ba6c` | no |
| `.agents/orchestration/runtime/WF-CI-OPTIMIZE-20261203-F.json` | `1cdeb37416366f206d0027ee6dd600f7b0e638eed895206686297c8d5bb69018` | no |
