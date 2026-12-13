# Flexible guards slice 1 implementation plan

**Goal:** Retire a provably undispatched tester cycle and admit an approval-stable bounded POST retry. **Architecture:** extend v6 raw profile, tester CAS, native marker publication and the shared schedule predicate. **Stack:** Python stdlib and OMP Node guard. [Spec](spec.md) · [Design](../design.md) · [Tasks](tasks.md) · [Verification](verification-plan.md)

## Change map

```json
{
  "planning_trace_version":1,
  "change_map":[
    {"id":"CHG-001","action":"modify","requirement_refs":["REQ-006"],"paths":[".agents/scripts/workflow_definition.py",".agents/scripts/knowledge_bootstrap.py",".agents/scripts/knowledge_finalization.py"],"intent":"Pin the opt-in identity at creation, preserve default capabilities, admit its non-protected finalization journals and expose committed-journal verification for the idle proof."},
    {"id":"CHG-002","action":"modify","requirement_refs":["REQ-002","REQ-006","REQ-007"],"paths":[".agents/scripts/knowledge-core-task-guard.mjs",".agents/scripts/knowledge_worktree.py"],"intent":"Admit the raw identity in pinnedPolicy and serialize native parent and delegated-writer evidence with Python state publication."},
    {"id":"CHG-003","action":"modify","requirement_refs":["REQ-001","REQ-002","REQ-003","REQ-007"],"paths":[".agents/scripts/tester_stage.py",".agents/scripts/knowledge_candidate_validation.py",".agents/scripts/knowledge_transition.py"],"intent":"Own abandonment, supersession, durable evidence and envelope fencing; validate live records and share settled-frontier checks with idle stops."},
    {"id":"CHG-004","action":"modify","requirement_refs":["REQ-003","REQ-004","REQ-006","REQ-007"],"paths":[".agents/scripts/knowledge_core.py",".agents/scripts/knowledge_recovery.py"],"intent":"Bind tester tokens, verify abandonment history, extend shared POST eligibility and replay, preserve default refusal exits."},
    {"id":"CHG-005","action":"modify","requirement_refs":["REQ-001","REQ-002","REQ-003","REQ-004","REQ-006","REQ-007"],"paths":[".agents/orchestration/contracts/RUNTIME_CONTRACT.md",".agents/orchestration/contracts/TESTING_CONTRACT.md",".agents/orchestration/ORCHESTRATOR.md","docs/domain/harness/core-admission.md","docs/domain/index.md"],"intent":"Align enrollment, stop/retry instructions, replay and staging exceptions; capture admission behavior and extend its existing registry row."}
  ]
}
```

## DEC-001 — Creation selects the profile, never the reader

Use `knowledge-core/flex-v1` (F), not Harness or a flag inferred at resume. A global switch alone cannot distinguish even a preexisting pristine state. After coordinated rollout the orchestrator creates new eligible non-unit v6 deliveries with the **exact** initial `fragment(None, profile=F)` in `execution.project_knowledge`, before first bind. Document that insertion at creation only; leave the unmarked templates and legacy `fresh_core_profile()` selection intact. This is the activation path, not a migration command. In `propose` and `_publish_checked` use the same pristine selector: validate `verify_initial`, accept only that exact null-policy fragment for fresh F, bind its ordinary immutable policy under bootstrap CAS; exact partial policy replay only. Missing/unmarked stays on the existing path. Initialized records use their pinned profile and exact fragment equality; no switching or downgrade. No retrofit by ordinary update, retries, config, timestamp or inferred history.

Add an exact F predicate and Python/JS allowlist entries. Make `b_family_profile` a positive B1–B4 selection: F uses plan-check v2, default history, no B writer/retry/planning controls, Harness occupant, corrections or native pilot. Keep unknown/mixed identities invalid, including F records on other lanes. Update `verify_committed` non-protected normalized profile admission, not the protected B2+ path. Preserve raw field presence and equality in intent provenance, transition history, indexed holds and journals; these already copy/compare raw identities. Candidate and terminal readers validate F evidence. Include F in default `knowledge_recovery` idle admission code selection, not the wider Harness set. Explicit logical units remain unprofiled-only (`knowledge_execution_units`); use existing unprofiled creation for those deliveries. No change to no-schedule or unit schedule semantics.

## DEC-002 — Explicit abandon, one commit point

`tester_stage.py abandon --root . --workflow-id <id> --cycle-token <token> --expected-state-sha256 <sha>` is orchestrator-only. Use existing CLI success/refusal status, `dispatch_authorized: false`, identify the retired token and next valid operation. Unlike replacing an open in place, this can stop without constructing a valid next execution plan. `close` still requires a real claimed tester. For F, a second `open` on an unconsumed waiting cycle directs the caller to abandon first. Completed cycles and cycles conclusively consumed by a closed recovery resolution follow normal reopen rules, never become abandonment. Legacy repeated opens remain unchanged.

1. Stage and validate the candidate as today. At `commit_candidate`, within `state_lock(..., operation='tester-stage')`, reload strict canonical state and verify raw SHA, profile, running tester role, exact entry/phase, matching nonempty token, waiting return, matching clock, no return/check/delivery/triage or consumed token. Pin F open to the current entry, intent/provenance and plan-check pointers in protected internal state; require the same frontier on abandon. Verify pinned execution-plan/input identities and approval context. No report file, telemetry, missing envelope or CLI error alone proves no dispatch. Reject malformed, partial or contradictory blocks. Recompute the allowed candidate delta from locked bytes before `replace_locked`; no check-then-unlock gap.
2. Reuse `settled_frontier`, `require_unfenced`, `require_parent_idle`, `closed` and `require_unprepared`. No outstanding mutation/review, claim, correction, planner window, partial recovery, lease, bootstrap lock, live parent or delegated marker. Require correct identity/binding and owner epoch. Exclude only this operation's own exact held publication lock. Use the admission-observation evidence classification over this workflow's ignored, untracked evidence tree, by contract and pointer as well as reserved name. Reject orphan armed/claimed/native start, admission, terminal, veto or unresolved writer evidence, unsafe links, ambiguous duplicates, unreadable or malformed authority files. Match historical records to verified closed boundaries/claims and matching lifecycle; a read-only prepare proposal alone is not an arm. Do not classify arbitrary reports, proposals or previous cycles' files as live execution. A stale proposal cannot arm: recomputation includes the exact current token.
3. Check **all** workflow finalization journals, not just active pointers. From verified closed resolutions derive canonical `journal_ref(workflow, resolution.boundary)` and exact `finalization_journal` pointers. Exempt only uniquely matching immutable bytes validated by `verify_committed` against that boundary/resolution and profile; preserve historical non-journal resolutions. Reject unlinked, prepared, mismatched, aliased, unknown-version, malformed or duplicate journal evidence, even with no outstanding pointer. Never delete a journal. Share this F idle proof with cancellation/operational stop so neither bypasses uncertain activity.
4. Native synchronization: `state_lock` already holds `runtime_state_publication.publication_guard` (flock or Windows byte lock). For F, route parent-live creation in `lifecycle` and `reserveCoreWriter` through a narrow Python entry in `knowledge_worktree.py` invoked synchronously by the JS guard. The Python process itself holds that same guard **through exclusive write and fsync**, refuses any retained update lock, reloads the exact observed state SHA, validates pinned F, binding, entry, role, claim/boundary or sanctioned planner context, and live parent and allowed child scope for delegation. Only derive canonical destinations from verified identities; no general file writer. Preserve JS native context checks. Serialize terminal/marker cleanup with the same guard and exact-record comparison; never remove a replacement. Keep immutable lifecycle replay idempotent. A loser refuses or uses existing exact lifecycle reconciliation, never proceeds with an unrecorded writer. `reserveCoreWriter` writes `core-writer-<child hash>.json`, not just the legacy live filename: require each reservation to have its exact `core-writer-terminal-<marker sha>.json` matching reservation, claim, terminal status and closed parent before considering it historical. Unmatched terminals also refuse. Claim-bound lifecycle writes cannot start work from idle; preserve claim checks and refuse orphan evidence. Do not rely on a second existence check or a JS-only mutex.
5. Append an internal `tester_abandonments` record to protected `project_knowledge` in the **same state replacement** that removes the two optional open blocks. No separate side-file transaction. Each versioned `tester-abandonment/v1` row binds workflow/profile, prior raw SHA, phase, entry sequence/history-prefix digest, boundary count/prefix digest, token, prior open clock/return pins, intent/provenance/plan-check and prior-row digest (null first). No change to stage, approvals, history, results, counters or role payloads. Validate exact shape, ordered prefixes, retained provenance, token uniqueness/disjointness with every armed/closed token and prior-row chain in candidate, core context and historical replay. Bind the current chain head to subsequent F tester boundaries; verify at their own prefix. Ordinary publication already protects these fields. Preserve rows at transitions and rebind. A duplicate with the original SHA/token matching the last committed idle operation is a read-only acknowledgment after validation; stale/conflicting requests refuse, never retire a successor.
6. Reuse `attempt_record`/`superseded_unclosed` once best-effort after commit, never as proof. Old envelope is inert without matching state; keep prior bytes until replaced. For F publish the staged open envelope under the same lock **after** state replacement to prevent an older writer overwriting a later envelope. Validate current envelope/token before arm and claim; after an interrupted envelope publication, abandon the exact waiting state and reopen. A crash before CAS changes no authority; after CAS reread state and reconcile exact lock residue before any retry. No synthetic metric, report or return is needed.

## DEC-003 — One eligibility rule, no new budget

Extend `post_retry_eligible` through `check_dispatch_schedule`, not another scheduler. For F pin a unique `tester_cycle_token` on every tester boundary using the existing token check independently of B3 reservations. Reject stale/retired tokens and require actual open phase, execution plan, matching claim and delivery at their existing respective gates. Recompute at prepare, arm (via prepare) and claim. `knowledge_recovery.historical` must rederive F logical slots from each entry prefix as for Harness, replay the effective schedule at that prefix and call the same predecessor/schedule checks with only earlier verified records. Never rely on today's files to authenticate historical bytes.

For a bound non-unit schedule, allow an unreserved F **attempt 2 only** for tester in TESTING, unused dispatch ID, same logical slot/role/state/intent, after the accepted designated IMPLEMENTATION implementer under that intent **before** the immediately preceding same-slot failed tester. Require the existing verified `return`, `acceptance`, `receipt`, `claim`, no rejected disposition or recovery-only resolution. A blocked tester report resolving as genuine `failed` qualifies. Keep Harness's current predicate intact. No pending POST, earlier-ID recycling, writer or PRE exception.

Require the writer, predecessor, current allocation and any intervening abandonment in this slot to agree on the immutable intent, approval provenance, plan-check and scope identity. Pass the current provenance/approval into the live allocation before schedule checks. Compare `scope_identity` for all role scopes, approval reference, checked planned paths and scope pointer, implementation-plan ref/digest and controls, and mandatory `verification_revision_identity` original path/hash, snapshot and mode. Live: reuse `context`, `verify_live_plan`, `check_live`, trusted controls and claim snapshot checks against current bytes/modes. Historical: follow each retained provenance/approval, checked scope/plan and `retained_revision_identity(..., historical=True)` at its prefix, not later intent or mutable reports. Missing, mismatched or replaced evidence refuses; a newly generated per-cycle execution plan is not a revision to the approved verification plan.

Derive `attempt = 1 + count(verified closed records in the derived slot)`; existing predecessor checks and ceiling two remain. An abandoned open has **no boundary**: its replacement is still attempt 1, or still attempt 2 only if the real failed predecessor qualifies. It cannot qualify a previous success, rejection, recovery or exhaustion. No new charge, refund or third attempt; no slice-3 dependency.

## DEC-004 — Guard decision table and exits

First matching safety refusal wins. PRE means PRE_IMPLEMENT_TESTING. All rows preserve user files and existing counters unless an actual ordinary dispatch consumes its existing slot.

| Profile / phase | Evidence and lifecycle | Allowed action or refusal exit | Charge / replay |
|---|---|---|---|
| Non-F / any; F outside tester | Old ownership, unsupported or mixed profile | Existing routes only; unsupported requires compatible reader or isolation | No new authority; replay pinned semantics |
| F / PRE or TESTING | Armed, claimed, executing, live marker, held lock, prepared journal or uncertain chain | Refuse abandon and unsafe stop; exact finalize/recover lock, no-start, interrupted, partial or quarantine/successor as evidence permits | Preserve all attempts; never infer no-start |
| F / PRE or TESTING | Waiting, fully idle, token unused, only verified historical journals | Abandon; then reopen or explicitly cancel | Zero; exact lost acknowledgment no-op, stale token refuses |
| F / PRE or TESTING | Concurrent arm, marker, ordinary CAS or second abandon | Serialized winner only; loser reloads and follows resulting row | No double mutation; stale proposal cannot arm |
| F / PRE | Reopened, bound pending knowledge | Use approved earlier ID or existing eligible amendment/approval route; else cancel when idle | Ordinary derived attempt; no extra reservation |
| F / TESTING | First undispatched open abandoned; unchanged authority | Fresh open and normal dispatch with accepted writer where required | Still 1; replay same prefix |
| F / TESTING | Genuine qualified failure, with or without abandoned retry open | Fresh open and actual unreserved POST retry | Exactly 2, same slot and cycle; replay same predicate |
| F / TESTING | Success, rejection, recovery-only, changed authority, missing writer or exhausted slot | No exception. Use existing valid delivery/recovery, approved revision where supported, restore valid controls or idle cancellation | No reset; conflict remains refused on replay |
| F / either, settled after abandon | Actual explicit user cancellation, or independent qualifying operational failure | Existing confirmed `cancelled → CANCELLED`, or documented operational BLOCKED route only for genuine tooling failure | No tester result; terminal release still independently checked |

Thus the 06/12 pattern has an exit even when retry remains illegal. Build cancellation evidence **after** abandonment with current SHA, history, intent, tail and actual user confirmation; use existing transition publication, not a fabricated BLOCKED edge. Missing confirmation means ask, not cancel. No session detach or reuse of an occupied checkout.

## Delivery controls

```yaml
preparation_targets: []
no_preparation_rationale: Existing Python CLI and native hook are executable black-box PRE surfaces; no typed scaffold, import dependency or prior scaffold cleanup is needed.
```

```yaml
knowledge_bootstrap: false
knowledge_targets:
  - capability: harness.core-admission
    doc: docs/domain/harness/core-admission.md
    operation: update
    capture_class: new_behavior
    tasks: [TASK-002]
knowledge_registry_changes:
  - capability: harness.core-admission
    doc: docs/domain/harness/core-admission.md
    operation: extend_sources
    sources: [.agents/scripts/knowledge_finalization.py, .agents/scripts/knowledge_candidate_validation.py, .agents/orchestration/contracts/TESTING_CONTRACT.md]
    tasks: [TASK-002]
no_knowledge_rationale:
  - capability: harness.core-owner-recovery
    code: docs_still_accurate
    capture_class: new_behavior
    paths: [.agents/scripts/knowledge-core-task-guard.mjs, .agents/scripts/knowledge_core.py, .agents/scripts/knowledge_recovery.py]
    note: Marker serialization and tester retry do not change transfer authority or exact marker retirement; owner recovery already requires settled evidence and separate lock recovery.
```

Keep the seven-section admission doc, distinguish F from Harness and link its change history to `../../../.agents/plans/2026-12-12-flexible-guards/slice-1/implementation-plan.md`. No report grammar change. Use one implementation dispatch (no execution units) since enrollment, evidence and admission must ship together. Proposed immutable staging schedule:

```text
{"writer_dispatch_id":"s-impl-001","before_writer_dispatch_ids":["s-pre-001","s-pre-002"]}
```

Only those ordered PRE IDs may leave pending; the second is reserved, not an extra attempt. The delivering workflow is unprofiled: no self-application of F. Pass the exact task path union to scope-plan and register the four planning files separately as `worktree_plan` controls (bytes/mode, null index entry); preserve design and configuration as prior work. No planner or runtime paths in delivery scope.

**Rollout:** deploy readers and native fence before creating F, quiesce incompatible writers and restart OMP at a settled frontier under orchestrator control. Keep advisor checkpoint only; local tests do not certify installed acceptance. To roll back stop creating F, retain compatible readers/writers through drain and release or quarantine, never strip a profile or delete evidence. Review focus: preexisting pristine states, late native callbacks, journal aliases, interrupted envelope publication and approval drift between arm and claim.
