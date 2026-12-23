# Host Python and Phase 2 CI — implementation plan

**Goal:** restore legitimate workflow progress without replaying fresh work or bypassing approval. [Spec](spec.md) · [Tasks](tasks.md) · [Verification](verification-plan.md). Retain the handoff's order. Python v6 core, existing immutable evidence pointers and host publication CAS; no new service, profile or runtime state slot.

```json
{"planning_trace_version":1,"change_map":[
  {"id":"CHG-001","action":"modify","requirement_refs":["REQ-002"],"paths":[".agents/scripts/knowledge_transition.py",".agents/scripts/knowledge_transition_history.py"],"symbols":["build_decision","proposal","decision_facts","validate_decision","verify_entry"],"intent":"Publish and replay scoped production failure in the verified transition; keep ordinary route provenance authoritative."},
  {"id":"CHG-002","action":"modify","requirement_refs":["REQ-002"],"paths":[".agents/scripts/knowledge_projection.py",".agents/scripts/knowledge_core.py",".agents/scripts/knowledge_recovery.py",".agents/scripts/knowledge_execution_units.py",".agents/scripts/tester_stage.py"],"symbols":["fold","_attempt_views","logical_slot","boundary_work","check_retry_predecessor","_admission_frontier","historical_stage","dispatch_fields","satisfied_receipts","aggregate","open_pre_unit","close_pre_unit"],"intent":"Derive one effective work view at each frontier for arm, claim, historical validation and carry-forward; retain PRE observations and separate occurrences from spend."},
  {"id":"CHG-003","action":"modify","requirement_refs":["REQ-003"],"paths":[".agents/scripts/knowledge_activation.py",".agents/scripts/knowledge_operations.py",".agents/scripts/knowledge_provenance.py"],"symbols":["bind_fragment","_publish_update","publish_approval","approved_artifacts","capture","verify"],"intent":"Bind the one authorized digest substitution to checked revision provenance and the existing plan publication transaction."},
  {"id":"CHG-004","action":"modify","requirement_refs":["REQ-002","REQ-003","REQ-006"],"paths":[".agents/orchestration/contracts/RUNTIME_RECOVERY_CORRECTION.md",".agents/orchestration/contracts/PLANNING_CONTRACT.md",".agents/orchestration/contracts/RUNTIME_CONTRACT.md"],"intent":"Specify DEC-001 through DEC-003 at the occurrence, PRE, POST repair, attempt accounting and direct revision sections. Reconcile Main operations with OMP scoped admission in RUNTIME_CONTRACT for DEC-004."},
  {"id":"CHG-005","action":"modify","requirement_refs":["REQ-002","REQ-003","REQ-006"],"paths":[".agents/domain/index.md",".agents/domain/harness/core-admission.md",".agents/domain/harness/core-owner-recovery.md",".agents/domain/harness/knowledge-intent-binding.md"],"intent":"Extend admission source coverage for the projection; capture route-specific validity, replay cutoffs, the direct bind exception and main-only checkpoint boundary in existing capabilities."},
  {"id":"CHG-006","action":"modify","requirement_refs":["REQ-006"],"paths":[".agents/scripts/knowledge-core-task-guard.mjs"],"symbols":["classifyMainEffect","shellRuntime"],"intent":"Recognize DEC-004 as a whole literal main shell invocation without bypassing bridge, caller or path checks. Both OMP hooks consume this classifier."}
]}
```

## P1 — effective work, not last outcome

`knowledge_core.py:565–593` conflates an accepted return with a current result. `fold` currently records successor corrections but lacks ordinary invalidation. Extend that projection, not a second authority ledger. Prepare/arm and claim share `_admission_frontier`; recovery `:1077` supplies its verified closed prefix. Use a single ordered fold or prefix cursor per replay, not a fresh full history scan per work.

**Frontier.** For live admission use the committed prefix; recheck at claim and refuse drift. For replay use the first publication carrying the exact arm dispatch pointer, admitting only preceding closed results, applicable grants, corrections, transition facts and observations available by that point, never the arm's later result. Join transition decision pointers to the matching published transition and validated history/provenance, not arbitrary earlier evidence uses. Restrict boundary history, resolutions, attempts and settlements as well as publication groups. For pre-log evidence preserve provable existing lineage only; absent cutoff evidence cannot authorize an exception. No current checkout, mutable report aliases or later decisions in replay.

**Predicate.** Derive workflow/role/phase/unit-or-default/approval generation from pinned authority. Require correct work, role, state, unit, approved intent lineage, schedule, dependency closure, path/baseline and stage guards. Nearest prior attempt must be retired; open effects, fences and blocking debt still deny. Attempt is charged spend + 1, at most 5 plus verified grants at this frontier; proven no-start is free but requires `check_prestart` (relevant change, handled cause or user decision). Keep non-admitting evidence-builder semantics. A fresh effective accepted head refuses (`retry_predecessor_invalid`) even after BLOCKED/resume or changed intent. With no head, admit first work, or a resolved unsuccessful retry in the still-authorized occurrence. Failed attempts never restore an older shadowed success. Across intents require the verified revision/reapproval chain covering this work, not equality or inequality alone. A new occurrence needs a verified re-entry with absent/withdrawn/stale head, or in-phase PRE staleness. Honor effective successor invalidation/revert, rewind and stale cutoffs, not physical deletion. Retrying an unresolved result is never allowed.

Derive occurrence grouping from these same openings, including `fold`'s `_attempt_views`; do not compare `entry_sequence` to decide eligibility or occurrence changes. Retain ordinary sequence integrity checks and independent stage-entry ordering. Each cause applies only to the older head it references: a new accepted result on that basis is fresh. Preserve current-entry attempt shadowing and required actual current-entry success for exit. Replace `PLANNING_CONTRACT.md:553–555`'s per-entry accounting with **charged attempts, ordinals and grants cumulative per approved work across all entries and occurrences**. An approved genuinely new generation alone starts separate spend.

### DEC-001 — direct repair authority

At `TESTING → production_failure → IMPLEMENTATION` with explicit units, main declares the exact directly affected set from the verified failed tester report and records its reasoning in the existing ordinary decision. Add `failure_scope` to that immutable decision only: `{resolution: EvidencePointer, intent: EvidencePointer, projection_digest: sha256, unit_ids: [approved ID, ...]}`. Cite the two pointers in decision evidence. Verify the latest failed production resolution, source state, workflow, plan check/intent and preceding implementation aggregate from existing transition provenance; require the exact approved projection digest and a nonempty sorted distinct subset of completed aggregate units. Derive work identities/generations and targeted prior receipt heads from that aggregate, never caller-provided slots. The host checks identity and membership, not human causal judgment. Unknown scope requires clarification before publishing. Refuse missing, stale, duplicate, foreign or extra scope, including scope on other routes, before CAS. Recheck during verified history replay. Existing unscoped multi-unit history may be read under its original restrictions but cannot establish a repair exception. A verified default IMPLEMENTATION or REMEDIATION target has exactly one work: invalidate its prior head from the route, no scope field.

Invalidate only named heads; exclude them from carry and exit until replaced. An independent fresh unit stays refused. A dependent cannot run while its prerequisite lacks a fresh receipt; once the replacement is accepted, its old dependency receipt is superseded, so admit a new delivery (including transitive dependents in order). Retain file freshness, ordered shared ownership, staged/migrated repair proof, writer/debt settlement and opt-in constraints. Zero delta requires the existing eligible same-intent POST revalidation lane, prior receipt, superseded dependency, matching snapshot and pinned baseline plus new verified return and compile; no new lane. `_repair_proof` alone identifies no direct set. Reject a second scope log, diagnostic file inference and blanket re-entry: they duplicate authority or permit fresh work.

### DEC-002 — changed bases

- A verified review `findings_found → TESTING` (test-only) supersedes the reviewed test basis immediately. For `findings_found → REMEDIATION` or via approved `REMEDIATION_APPROVAL`, reopen remediation for that new findings decision, then supersede the prior testing basis only on the matching accepted `remediation_ready → TESTING`. Include validated advisor-only findings on an accepted reviewer return; never use an unchecked advisor flag. A production failure returning to REMEDIATION also starts a repair basis. A successful repaired implementation returning to TESTING supplies its new aggregate. Bind these routes to the cited review/test resolutions and intervening approved lineage; a new execution-plan file alone is not authority.
- `tests_passed → CODE_REVIEW` with a newer accepted tester resolution on that cycle supersedes the old review basis, including previously accepted advisor-only reviews. Ordinary failed findings still require the new passing tester basis before review. No reopening PREPARE_CODEBASE or any unrelated role on a generic history change.
- A failed PRE `spec_or_scope_change_required` may return through verified `plan_revision_ready` or new explicit approval of the revised check; preserve work/spend and authorize the missing result, not a blanket reset. A changed unit declaration requires its approved ledger reset; unchanged declarations retain valid results. For named PRE use the first unskipped nonfresh unit from the pinned ordered plan. Derive a distinct PRE boundary identity from `dispatch_return.pre_unit`, **not** the implementation-only `execution_unit_id` completion path. Validate the unit, selector/vector declaration digest and exact tester write scope at arm and claim; use the unit ID with approval generation for core slot, predecessor, grants and replay. Keep legacy default PRE unchanged.
- Seal the existing post-integration close observation (unit, occurrence, vectors, checkout OID, inputs hash, publication position) with the declaration digest, cycle and boundary identity in the tester publication; correlate to accepted delivery before treating it as a head. Preserve the first observation on repeated close. Pin the host-computed pre-arm observations for the ordered prefix through the selected unit to its retained boundary, including prior result/skip pointers, declaration digest and current input fingerprints. Verify against live ledger and checkout before claim; replay by verified sealed pointers and the prefix, never recomputing from today's files. Own delta is already in the baseline. A later changed declared input fingerprint (including missing/add/delete), or any subsequent PRE write when inputs are omitted, stales the head without debt, revert or re-entry. Use verified write history for the latter even if bytes are restored. Unrelated writes leave declared-input work fresh. Test-artifact retry stays in the occurrence; recorded optional skip is not success and cannot rerun. Aggregate only fresh results. Refuse missing or inconsistent observations rather than infer freshness.

## P2 — DEC-003

The observed failure is `knowledge_operations.py:221` via `:257`; `:256` is the separate ordinary publication guard. Only the authenticated **bind** with the verified request `revision_decision` matching the newly bound `direct_revision` decision, intent and route may advance the old pin. Validate the old manifest against prior checked identities and exact approval before replacement. Preserve pre-bind provenance captured at `knowledge_activation.py:501`. In the proposed state change only the sha256 of the existing same-path implementation-plan entry to the new checked digest. Require exact `planning_slots` against that result, unchanged other paths/digests, approval, graph, modes, policy, controls, scope, schedule and knowledge declarations. Keep sole-plan fallback as-is. No exception in ordinary-publish, even with a retained direct marker. The subsequent transition must cite that exact decision.

`publish_approval` must reserve the revised manifest and proposed state together under the existing lock and CAS. No independent pin write. `knowledge_snapshot.py` (inspect only) `publish_plan` checks bytes; `recover_plan` and `_recover_plan` finish only the originally reserved proposal, never substitute newer pins. Preserve stale-revision refusal and reply-loss idempotence. `_claim` (:1138) must provision from the committed manifest; `_writer_event` (:2697) must still verify both parent candidate and target. Provenance verification derives each effective post-bind manifest from its immutable preimage, checked plan and authorized delta, comparing the corresponding subsequent approval snapshot, not today's pins. Later explicit approval is a distinct boundary.

## P3 — DEC-004: main checkpoint boundary

`RUNTIME_CONTRACT.md:517–534` requires CLI checks but `:604–606` and `shellRuntime` currently deny every literal runtime hit. There is no host action for the missing plan checks. Amend the blanket sentence, not host authority. Keep `bridgeDenied` first. In `classifyMainEffect` (`:334–356`) make one narrow exception to the runtime-hit refusal for actual main `bash` only. Do not put it in general `shellMutates`, `bridgeCommand` or the shared tester path (`:607–612`, `knowledge-scope-guard.mjs:346–349`). Both `enforce-agent-boundaries.mjs:250` and `guardWrite` use the same decision. No new child permission.

Recognize the **entire original command** at the attached checkout root: literal `python .agents/scripts/<exact-script>.py`, separate full flags and literal values. Accept simple quoted data paths including spaces, not shell evaluation. Check raw syntax before `shellSegments` discards separators/comments/quotes; never allow on a substring, basename, first segment or joined argv. Fail closed on mixed command/args, wrappers, interpreter switches, shell operators (including attached redirects), substitutions, escapes, comments, extra words, abbreviations, duplicate singleton flags or unknown options. Preserve current inventory and physical-path checks. Require canonical root-local script and state, same-workflow evidence only in designated input slots (`check_knowledge_targets.py:1511–1524`); reject aliases, traversal, linked roots, symlinks/junctions, extra runtime hits and runtime cwd. Keep non-runtime plan, control and proposed paths distinct from evidence. Leave semantic identity, pinned bytes and authorization to the validators and host. This is a cooperative literal classifier, not a sandbox.

**Closed allowlist and write audit** (line anchors at baseline). Only stdout/stderr proposals or verdicts; no workflow, evidence, plan or checkout publication. Retain via `put_evidence`, mutate only through registered tools. For `knowledge_runtime.py` require `--root . --state <canonical-ref> --phase <name>` plus the following phase-specific arguments (`:397–458`):

| Phase | Additional inputs and read-only endpoint |
|---|---|
| `scope-plan` | `--implementation-plan`, one or more `--planned-path`, optional repeated `--control-path`, optional `--staging-ref` and `--verification-revision` (contract :770). `:577–603` returns `make_scope_check` (path/control validation and hashes). |
| `activation-plan`, `activation-intent` | One `--core-request` evidence ref. `:518–530` computes `plan_check` or `bind_checked` (`knowledge_activation.py:87,355–469`); retention starts separately in `bind_fragment`. |
| `core-prepare`, `core-review-prepare` | One `--core-request`. `knowledge_core.prepare:831–933` returns boundary + baseline/preflight or readiness, not `arm`. |
| `core-complete`, `core-history` | No request. `knowledge_core.complete:1580` audits and reconciles a receipt; `knowledge_recovery.historical:994–1153` reads retained history. Neither publishes. |
| `core-request-build`, `core-request-preflight` | One `--core-request`, one `--preflight-operation`, optional exact `--expected-state-sha256`. `:459–517` builds fields/hashes or validates in-memory proposals, not publishers. Both support transition-publish, ordinary-publish, activation-plan, activation-intent, core-prepare and core-review-prepare (contract :900,968); preflight alone also permits amend-staging-schedule (:742, schedule `proposal`). No parser-only extensions. |

None of these nine phase branches writes persistent results. Exclude every other phase, even parser-supported previews, optional recovery diagnostics and `verify`; no host flags, arm, resolve, commit, bootstrap or direct publication. Operation names inside a validated preview are not executable phases.

| Other required command | Decision and source |
|---|---|
| `validate_runtime_state.py --state <canonical-ref>` | Admit one state only, no candidate mode. Contract :37,67; validator :699–738 validates and prints. |
| `validate_subagent_dispatch.py --root . --runtime <canonical-ref> --dispatch <envelope>` | Admit. `DISPATCH_CONTRACT.md:151–158`; validator :181–195 reads both inputs and prints non-authorizing verdict. |
| `check_stage_clock.py`, `check_dispatch_return.py` | No exception. Contract :350,373 requires `--root . --workflow-id <id> --json`, no runtime path. Keep ordinary execution; no path overrides. |
| `check_knowledge_targets.py reconcile` | Admit only `ORCHESTRATOR.md:72–76` result form: `--contract v2 --root . --workflow-id`, `--phase result`, intent and dispatch-baseline refs with matching SHA flags, `--dispatch-id`, optional `--allow-pending`, paired previous-result or schedule-state ref/SHA as documented. `reconcile_intent:2174` computes findings, not indexing. |
| `build_test_execution_plan.py` | Admit stdout-only live draft (`ORCHESTRATOR.md:69`, `TESTING_CONTRACT.md:110`): `--root .`, `--plan`, `--source-change-ref`, `--testing-source-state`, `--runtime-state` and `--runtime-state-sha256`; optional `--verification-plan-ref`, `--impact-handoff`, `--trigger-evaluation`. Use authoritative delta, no caller substitution. `:309–321,418–455` checks pins; **exclude `--output` and all abbreviations** because that branch writes bytes. |

## Self-hosting and recovery

- **Before review:** on 2026-12-22 the user authorized main, for this workflow only, to run these read-only `knowledge_runtime.py` phases through `eval`: `scope-plan`, `activation-plan`, `activation-intent`, `core-prepare`, `core-review-prepare`, `core-request-build`, `core-request-preflight`, `core-history` and `core-complete`. Retain every output with `put_evidence`; publish only through `submit`. TASK-002 fixes P3. This interim route does not approve the permanent allowlist or cover the four other runtime-naming commands; obtain the user's separate answer at PLAN_REVIEW under [DEC-004](spec.md).
- **At integration:** new CLI processes immediately import integrated files, as do per-call Python hook helpers (`knowledge-scope-guard.mjs:61` inventory, `nested-delegation-guard.mjs:293–295` validator). The JS hooks themselves stay loaded. `advisor-reconciliation-gate.mjs:9,25–27,150–163` imports the guard and opens one host channel per main session; `knowledge_operations.host_server:3130–3144` loops over that pipe. Loaded Python modules do not reload; late imports can see new files. Integration therefore gives **no coherent live cutover**. Never rely on mixed publishers/readers.
- **Earlier history:** retain ordinary bind/approval snapshots and the original default PRE slot, attempt and close without new observations. Omit `pre_units` and `--unit-id` for this workflow (`tester_stage.py:798–812`); the former PRE-001 scheduling label is retired, not a new named ledger. Require new observations only for new named-unit authority, never retroactively for default history. Unproven legacy named evidence cannot grant a fresh exception. No backfill or reinterpretation of prior spend.
- **Restart:** after TASK-002 integrates, settle native attempts, reconcile and finalize under compatible authority; if uncertain, hold for recovery. Before relying on the new behavior, the user must quiesce writers and restart OMP once from the project root with the matching reviewed set (`RUNTIME_CONTRACT.md:687,798–800`). Reinspect original operations, history and approvals; use fresh operation IDs for new work, never transfer live reservations. Follow fresh-instance cutover where required, not an in-place migration.
- **If blocked earlier:** inspect original operation and refusal, preserve evidence and use only the applicable guarded BLOCKED edge with blocker and resume target where publishable (`state-model.md:265–302`). For P2, before any ambiguous/pending bind, return through `plan_ready` and explicit reapproval with fresh pins if eligible instead of direct revision. Reconcile pending reservations first. For P1 do not retry unchanged work, reset spend or fake re-entry. If no lawful route remains, hold for separate user-authorized compatible repair and restart; resume only on verified authority or obtain explicit consent for host cancellation/settlement and a separately approved fresh workflow. No automatic restart, cancellation or duplicate dispatch.

## Delivery controls

```yaml
preparation_targets: []
no_preparation_rationale: Existing transition, dispatch, bind and tester interfaces allow spec-first checks without scaffolding or cleanup.
```

```yaml
knowledge_bootstrap: false
knowledge_targets:
  - capability: harness.core-admission
    doc: .agents/domain/harness/core-admission.md
    operation: update
    capture_class: new_behavior
    tasks: [TASK-002]
  - capability: harness.core-owner-recovery
    doc: .agents/domain/harness/core-owner-recovery.md
    operation: update
    capture_class: new_behavior
    tasks: [TASK-002]
  - capability: harness.knowledge-intent-binding
    doc: .agents/domain/harness/knowledge-intent-binding.md
    operation: update
    capture_class: new_behavior
    tasks: [TASK-002]
knowledge_registry_changes:
  - capability: harness.core-admission
    doc: .agents/domain/harness/core-admission.md
    operation: extend_sources
    sources: [.agents/scripts/knowledge_projection.py]
    tasks: [TASK-002]
no_knowledge_rationale:
  - capability: harness.advisor-reconciliation
    code: no_behavior_change
    capture_class: mechanical
    paths: [.agents/tests/test_advisor_reconciliation_f1.mjs]
    note: Restricts the existing Windows alias assertion to its supported platform.
  - capability: unmapped
    code: no_capability
    capture_class: mechanical
    paths: [.agents/tests/test_knowledge_candidate_routing.py, .agents/tests/test_runtime_state_publication.py]
    note: Fixture identity and stale assertions only; no new capability behavior in these tests.
```

Ship producer, readers, contracts and knowledge together after approval. Main reserves PRE IDs and knowledge staging through the implementation writer before bind; no explicit implementation-unit schedule needed here. On incompatible or uncertain evidence hold and reconcile; never rewrite past decisions, reset spend or let older readers resume newly extended history. Roll back the coherent release only with compatible histories, otherwise fix forward. Completion requires the separate tester and review gates.
