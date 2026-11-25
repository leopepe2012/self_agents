# Knowledge lifecycle v2 default activation — frozen implementation specification (B00)

Status: design only; **not an active runtime contract or release approval**.
Baseline: `ede00c388a91895e25f51e2aa56c6958f89315db`.
Inputs: design draft v0.1, review DR-01–09, consolidated Final v1.0 (2026-11-25), and subsequent delivery instruction: one batch, one PR, one final commit. This ADR freezes B00 (KLV2-001–004). Existing v5 runtime contracts remain authoritative until the corresponding implementation and release gates are satisfied.

## 1. Decision and non-goals (KLV2-001, KLV2-004)

| Decision | Frozen direction |
|---|---|
| D-01 | Core v2 default for new feature, bug and quick-update delivery workflows only. |
| D-02 | Mode `knowledge-v2`; adoption ref `workflow-definition:6/default-knowledge-v2`, not user approval. |
| D-03 | Shared workflow definition 6 for all four definitions; runtime schema 1 only if additive compatibility is verified. |
| D-04 | Read-only bootstrap output; orchestrator owns immutable publication and atomic runtime updates. |
| D-05 | Persist expected mutation and reviewer boundaries before dispatch; retain lineage. |
| D-06 | Serialize potentially mutating operations in one worktree; allow parallel read-only and attributable parent-owned delegation. |
| D-07 | Native OMP separately approved; advisor checkpoint separately approved; no routing/permission changes. |
| D-08 | No automatic migration or evidence reconstruction. |
| D-09 | CI, installed core smoke, native certification and release approval are independent. |
| D-10 | Defer semantic/Jev resolution, speculative caching and backfill. |
| D-11 | Exact approved artifact and schedule identity; no blanket exemptions. |
| D-12 | Original boundary retained; one bounded retry per logical slot after reconciliation (stricter existing limits win); no synthetic receipts or successful no-dispatch route. |
| D-13 | Inactive v2 retains strict ordinary scope/Git integrity. |

No new workflow state or role, no empty index, no additional provider calls, no default native or advisor enrollment, no permission expansion. DIRECT and standalone code review are excluded from knowledge activation; code review gets definition version alignment only. Preserve existing PRE, preparation, test, reviewer, advisor and approval guards.

## 2. Version, lifecycle and bootstrap (KLV2-001)

One shared resolver must be called by persisted validation AND live adapter entry before any phase. A v6 delivery instance requires the default identity and initialized policy pointer even for cancelled/deferred after initialization and inactive policy. Reject absent, contradictory or legacy enrollment. Use structured identity as authority; no free-text marker required for default (if retained, only consistent observability, never a fake approval marker). V5 terminal v1 and pilot/native remain readable with their original receipt shape, no Git replay. V5 active records (including code review) are blocked under definition 6; finish on pinned harness or separately approve restart/migration. Reject live execution of historical terminals. Excluded workflows have no default enrollment or delivery knowledge gate. Legacy standalone CLI remains diagnostic/pinned-v1 only, never v6 authorization.

Default state fragment (placeholders are template-only; initialized state must have real pointers):
```json
{"mode":"knowledge-v2","adoption_ref":"workflow-definition:6/default-knowledge-v2","policy":null,"plan_check":null,"intent":null,"results":[],"outstanding_boundary":null,"expected_review":null,"review":null,"completion":null}
```
Located at `execution.project_knowledge`. Native opt-in adds `native_guard` and distinct `native_adoption_ref`; no core journal. Preserve historical v5 native shape. Core and native procedures are mutually exclusive boundary owners; do not synthesize native events.

Bootstrap before first child: validate canonical workflow path/ID, initial state/version, no prior dispatch, approval, mutation or incompatible enrollment. Reuse policy resolver/status. Emit exact snapshot bytes as JSON string and raw SHA-256 using UTF-8, no BOM, Python json.dumps(sort_keys=True, ensure_ascii=True, separators=(",", ":"), allow_nan=False) plus LF. Hash exact bytes, not enclosing output. Use this serialization for new evidence; historical raw hashes remain unchanged. Policy path `.agents/orchestration/runtime/<id>-evidence/knowledge-policy.json`. All pointers exactly {ref, sha256}, canonical relative paths and lowercase raw SHA-256, safe regular file and ancestors.

Single orchestrator writer; publish fully written temp file with flush/fsync and atomic no-clobber mechanism; verify collision bytes. If unsupported, block. Runtime state same-directory temp, flush/fsync and atomic replace with stale-update protection; directory durability where supported. Ensure canonical runtime storage ignored; do not alter project ignore/config automatically. Two files are not one transaction: policy-only crash may retry same reserved ID and pristine initial state only with identical current policy/registry identity and canonical bytes. Initialized runtime validates existing pinned snapshot without re-resolution. Missing/tampered pinned evidence blocks, never overwrite. Setup failure is external diagnostic, not initialized terminal evidence. Validate persisted record before first child. No fictitious approval.

Policy matrix: absent/auto + missing registry => enabled, conditional first index/doc only with approved capture; auto + existing valid registry => enabled, reuse capability. Disabled => not_enabled without registry inspection; missing opt_in => inactive until explicitly approved initialization; existing valid opt_in registry => enabled. Invalid config/unsafe enabled registry => blocker. Drift reported; pinned policy authoritative, no silent reset. Inactive capture/selection does not waive strict baseline/index/scope checks. Dirty workspace, hidden/unmerged index, sparse checkout, non-Git/unborn HEAD and unsafe entries must produce correct evidence or precise blocker; no repair or v1 fallback.

## 3. Core boundary and receipt contract (KLV2-002)

The following is the target v6 additive contract; no implementation in B00. Existing receipt contracts can retain IDs if historical readers remain compatible. Exact pointer keys are ref and sha256. Use immutable per-attempt evidence names, never overwrite; runtime references pin raw bytes. Core outstanding mutation and expected reviewer are single nullable pointers; at most one live mutation or reviewer boundary in a shared worktree.

Mutation boundary payload, exact required keys (nullable only where stated):
```yaml
contract: knowledge-core-boundary/v1
workflow_id: <id>
dispatch_id: <unique actual logical dispatch correlation id>
slot_id: <approved logical slot>
attempt: <positive integer, first=1>
role: <actual assigned role>
ownership: <existing mutation ownership class>
state: <actual dispatch state>
intent_digest: <sha256>
approval_ref: <actual approved decision>
scope_digest: <canonical digest of sorted exact approved path union>
preflight: {ref: <path>, sha256: <hash>}
baseline: {ref: <path>, sha256: <hash>}
staging_slot: <approved dispatch id or null>
```
Preflight must be current and successful (ready or legitimate not_enabled); baseline independent per attempt, captured before execution. Use existing dispatch IDs and actual result contract; no additional task counter. Role/state/ownership and exact per-role scope checked against authoritative dispatch envelope and approved intent. Persist pointer before spawning; reject mismatch between caller and pinned baseline. Result reconciliation derives baseline from pointer; actual ordinary return/failure identity must match. Extend accepted v6 result evidence with boundary pointer and immutable ordinary return evidence pointer; retain existing intent/latest-result lineage. Append result and clear outstanding pointer in one runtime update only after successful reconciliation; failure keeps pointer and diagnostic evidence. An accepted delta reconciliation is not successful role/test/compile outcome. No next mutation, revision, reviewer or successful completion while unresolved. A verified no-start resolution retains boundary and diagnostic evidence in reachable history without an accepted mutation receipt. Unknown start/return cannot be assumed no-start.

Reviewer payload:
```yaml
contract: knowledge-core-review-boundary/v1
workflow_id: <id>
dispatch_id: <expected reviewer dispatch id>
role: code_reviewer
state: CODE_REVIEW
intent_digest: <sha256>
cycle: <expected existing review cycle>
latest_result_sha256: <hash>
readiness: {ref: <path>, sha256: <hash>}
snapshot_digest: <hash>
```
Reserve existing review cycle before dispatch; never invent a second counter. Readiness must precede actual reviewer execution. Acceptance pins actual result/report/cycle plus expected boundary pointer in review lineage; clear expected pointer atomically. Failed reviewer attempt requires recorded resolution before retry, not synthetic review. Invalidate accepted review and completion on new mutation or intent revision. Completion live while in CODE_REVIEW, no outstanding pointers, current nonpending accepted result, writer obligations satisfied, current actual accepted review and unchanged snapshot, independent guards pass. Persist completion receipt and COMPLETED atomically. Historical verification uses retained immutable evidence without current workspace replay.

Recovery: failed/aborted mutation may reconcile actual delta but ordinary role failure remains. Retry at most once per slot after reconciliation, distinct attempt/dispatch ID; schedule must have reserved retry identity when applicable. Crash before state update: verify already published receipt against original boundary, current applicable evidence and expected predecessor, then idempotently persist; never blindly dispatch or recapture original baseline. Rejected/unavailable reconciliation or uncertain execution retains outstanding pointer and blocks. If original scope cannot prove safe recovery, require explicit recovery approval and verified correction, preserving actual delta and original aggregate baseline; no retroactive authorization. Where existing BLOCKED/resume routes cannot represent the original boundary safely, stop for manual resolution; never manufacture a transition or change state merely to satisfy a gate. B03 must test this with actual current state routes. Actual zero-delta dispatched result is valid if independent guards pass; no dispatch means no mutation receipt. No new successful no-dispatch completion route; legitimate cancellation/defer only as existing topology permits.

## 4. Scope, schedule, concurrency and retention (KLV2-003)

| Class | Owner and rule |
|---|---|
| Preapproval support/planning | Existing analyzer/explorer/planner write/role/baseline rules. No circular dependency on intent. Aggregate delivery baseline after legitimate preapproval writes and before first approved mutation. |
| Approved delivery/test/knowledge | Exact approved production, verification and knowledge path union, restricted by role; per-dispatch boundary. Index/doc writes by designated approved implementer, not tester. |
| Postapproval control | Canonical ignored runtime evidence; tracked control refs only exact eligible owned artifacts pinned with approval, separate permitted-content/purpose validation. No exemption for production, policy, verification or domain docs. New tracked refs require explicit authorized update. |

Keep aggregate baseline immutable across revision; preserve prior intent/result chain and fulfilled obligations. Never subtract broad directories or unapproved path lists. Support writes during an outstanding baseline are prohibited if they can contaminate attribution; serialize all potentially mutating operations in same worktree. Parallel read-only remains permitted. Parent-owned delegated group requires explicit approved role/scope and verified attribution inside one boundary; overlapping child deltas cannot have independent receipts. No isolated worktree feature in this release.

At plan check bind staging schedule exact ref, raw hash and normalized writer/allowed-before dispatch IDs (or all null); intent must match all three. IDs unique, reserve writer/earlier attempts and approved retry IDs before review, validate role/state and actual execution order. Pending permitted only on approved earlier dispatch IDs, never final testing/review/completion or after writer deadline. Failed writer not a successful writer solely because knowledge reconciliation passed; ordinary result and actual fulfilled obligations required. Retry not covered by schedule requires explicit recovery approval and fresh plan check before execution, not mutation of old schedule. Revision requires no unresolved mutation; preserve original approval/scope lineage; changed schedule/scope/knowledge decisions need explicit approval. Existing direct plan_revision_ready or contained remediation can retain prior approval only if no changed approved identity and all new v2 checks hold; otherwise use existing approval route.

Evidence retention: policy, plan-check, schedule, all intent predecessors, aggregate and dispatch baselines, preflight, mutation and reviewer boundaries, actual returns, accepted and rejected/recovery diagnostics, review/report and completion references must be reachable from retained runtime/evidence lineage. B02/B03 must specify exact immutable recovery-history reference location without widening legacy schema; pruning must follow references and not delete live or historical required evidence. Retained failed diagnostics are not accepted receipts.

## 5. Route and acceptance matrix (KLV2-004)

Guard order (not new state machine): bootstrap -> analysis/exploration/planning -> checked plan incl supplied/revision -> ordinary approval -> aggregate baseline/intent -> preparation if required -> PRE -> implementation -> final testing -> readiness/real review -> completion. At each actual mutating dispatch reconcile before transition/redispatch, including failed preparation, PRE, test-only, remediation and delegated writer. Recheck revision, direct plan_revision_ready, remediation approval and contained remediation. Preserve tester PRE ordering and independent gates. Select bounded knowledge refs on known exact paths/IDs with pinned policy/intent, before prompt binding; no full-doc injection or mandatory freshness; optional failure falls back to ordinary source exploration, not enforcement waiver. No agent added.

| Invariant | Negative/positive acceptance (original V IDs) | Batch |
|---|---|---|
| Required initialized v6 and historical version separation | V01–05, V19–21, V24, V32–33: missing enrollment, stale live entry, partial publication, excluded routes | B01 |
| Exact scope, immutable schedule, Git integrity | V09–10, V12, V14, V26, V29–31, V35: substitution, overdue writer, dirty/hidden index, control and overlap | B02–03 |
| Outstanding mutation and actual review provenance | V11, V13–14, V27–28, V34: skipped result, wrong baseline/ID, failure, old review, actual zero delta vs no dispatch | B03 |
| Actual delivery and selective consumption | V06–08, V15–17, V22: first index/doc, second-workflow enhancement, no capture, optional fallback, epoch invalidation, PRE size metric | B04 |
| Separate native and advisor approval | V18, V19: native regression and actual approval separation | B05 |
| Version/contract consistency and retention | V23, V25: all consumers/anchors, historical immutable evidence, pruning | B01–06 |
| Full CI and installed acceptance | V01–35 plus ordinary installed greenfield, second workflow, no-capture, negative/revision, overhead | B07 |

Release gates: candidate CI and full review; installed core smoke on exact candidate in disposable Git project without pilot/native/advisor opt-in; actual greenfield first index/doc and second workflow enhancement; no-capture and recovery/revision; measure repeated strict baseline/index scans and reconciliation overhead, context bytes and latency. Native installed certification separate; fixtures not live attestation. Any early activation without live core evidence requires explicit user risk acceptance. Rollback selects prior pinned harness for new runs, preserves real domain docs/index and in-flight evidence; no silent downgrade of v6 or deletion of data.

## 6. Implementation sequence, hold points and unresolved feasibility

One batch = one PR = one final commit; base next batch on accepted predecessor. Do not merge automatically. B00 docs only; B01 version/bootstrap foundation; B02 scope/schedule/evidence; B03 core mutation/review boundary; B04 workflow routing/consumption; B05 native compatibility; B06 active contract cleanup/audit; B07 full verification/release. B01–03 must not advertise default activation before B04; if intermediate merged code cannot keep ordinary v5 behavior coherent, stage the version switch atomically at B04 rather than release an unusable intermediate harness (requires explicit review of sequencing).

Remaining implementation checks, not claims of completed verification:
- B01: actual platform-safe no-clobber publication and stale writer protection, schema 1 compatibility and all shared version consumers.
- B02/B03: exact additive recovery history retention key/receipt schema, actual dispatch-return pointer mapping, existing reviewer cycle increment semantics and BLOCKED recovery from original state. If no safe existing route, keep blocked and obtain design review rather than inventing state or approval.
- B04: verify all supplied-plan/revision/PRE paths and normal default bootstrap end-to-end; no successful no-dispatch route.
- B05: native hook and historical readers accept appropriate versions without conflating approvals.
- B07: no installed runtime or tests executed at B00; release remains unapproved.

B00 source review: pinned knowledge_runtime.py (pilot-only FIELDS, live entry, mutating states), validate_runtime_state.py (shared definition 5), DISPATCH_CONTRACT.md (role ownership/baselines), three delivery state models (revision/approval and BLOCKED resume routes), prune_runtime_artifacts.py (reference resolution). Existing contracts are unchanged. This ADR is the target specification, not proof of executable enforcement.

## 7. Temporary documentation lifecycle (approved follow-up)

Batch notes are temporary, non-authoritative handoff material, never mandatory context or active instructions. B06 adds KLV2-605 inventory of temporary notes/ADR; KLV2-606 consolidate durable decisions into existing canonical runtime, dispatch, planning, workflow, smoke and release contracts; KLV2-607 reconcile outstanding concerns; KLV2-608 remove temporary notes and check dangling/duplicate references. B07 adds KLV2-706 final documentation hygiene gate (no temporary notes, conflicting instructions, stale activation rules or unresolved unaccepted concerns; verify CI and mandatory context). Eight batches, 39 tasks. Development history stays in PRs. The ADR itself is reviewed for removal at B06 after durable content is consolidated.
