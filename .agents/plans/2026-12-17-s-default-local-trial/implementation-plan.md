# S-default local trial implementation plan

**Goal:** enable a separately authorized local trial and enrollment-only rollback under the [spec](spec.md). **Architecture:** Python resolves one worktree-local operator decision for fresh bootstrap; live S operations use only writer permission and the existing v6 gate. Node already invokes the rooted CLI and verifies its retained result. **Stack:** existing Python, Git, OMP/Node and Markdown contracts. Follow the [task order](tasks.md) and [verification plan](verification-plan.md) under the bound workflow, not an independent execution or commit flow.

```json
{
 "planning_trace_version":1,
 "change_map":[
  {"id":"CHG-001","action":"modify","requirement_refs":["REQ-001","REQ-002","REQ-004"],"paths":[".agents/scripts/workflow_definition.py",".agents/scripts/knowledge_bootstrap.py"],"symbols":["fresh_core_profile","s_fresh_eligible","require_profile_writer","phase_kind","initial_profile","propose","publish","_publish_checked"],"intent":"Resolve local writer and fresh mode separately. Apply the same fresh selection to read-only proposal, ignored-storage admission and locked publication; retain initialized replay and partial-evidence veto."},
  {"id":"CHG-002","action":"modify","requirement_refs":["REQ-002","REQ-004"],"paths":[".agents/scripts/knowledge_runtime.py",".agents/scripts/knowledge_activation.py",".agents/scripts/knowledge_candidate_validation.py",".agents/scripts/knowledge_core.py",".agents/scripts/knowledge_transition.py"],"symbols":["main","candidate","_candidate_errors","context","build_decision","proposal","ordinary_update"],"intent":"Forward the operation root from main through CHG-001 phase_kind to require_profile_writer, including explicit S before bootstrap, and from every direct require_profile_writer caller in activation, candidate validation, core context and all three transition paths. Never authorize live work from fresh eligibility."},
  {"id":"CHG-003","action":"modify","requirement_refs":["REQ-001","REQ-002","REQ-004"],"paths":[".agents/orchestration/ORCHESTRATOR.md",".agents/orchestration/contracts/RUNTIME_CONTRACT.md",".agents/orchestration/contracts/RUNTIME_APPENDIX_S.md",".agents/orchestration/contracts/RUNTIME_APPENDIX_HARNESS.md",".agents/orchestration/contracts/PLANNING_CONTRACT.md","docs/domain/harness/core-admission.md","docs/domain/harness/contract-loading.md"],"intent":"Document the held baseline, authorized exception and drain procedure. Qualify the unconditional Harness unprofiled and planning fixture-only statements; no change to Harness, unit or approval rules. Capture the new admission behavior and local-control loading condition."}
 ]
}
```

```yaml
preparation_targets: []
no_preparation_rationale: Existing bootstrap, CLI and native bind entry points accept the fixture inputs directly; no new PRE callable or scaffold and no cleanup.
```

```yaml
knowledge_bootstrap: false
knowledge_targets:
  - capability: harness.core-admission
    doc: docs/domain/harness/core-admission.md
    operation: update
    capture_class: new_behavior
    tasks: [TASK-002]
  - capability: harness.contract-loading
    doc: docs/domain/harness/contract-loading.md
    operation: update
    capture_class: new_behavior
    tasks: [TASK-002]
knowledge_registry_changes: []
no_knowledge_rationale:
  - capability: harness.core-owner-recovery
    code: docs_still_accurate
    capture_class: mechanical
    paths: [.agents/scripts/knowledge_core.py]
    note: Root forwarding preserves original binding, confirmed takeover CAS and epochs, interrupted S evidence, partial edits, cleanup and quarantine; emergency inspection still proves neither cessation nor authority.
  - capability: harness.knowledge-intent-binding
    code: docs_still_accurate
    capture_class: mechanical
    paths: [.agents/scripts/knowledge_activation.py, .agents/orchestration/contracts/PLANNING_CONTRACT.md]
    note: Root forwarding and the availability qualifier leave S unit projection and retained binding derived from the verified profile, with revision and migration still closed.
```

The bound auto policy has a ready registry. **Physical staging required** before review: for `s-default-local-trial-20261218d` the orchestrator supplies one ignored workflow-owned `--staging-ref` with `before_writer_dispatch_ids` = `["strialdd-pre-001","strialdd-pre-002","strialdd-pre-003"]` (initial PRE then two bounded retry reservations), followed last by `writer_dispatch_id` = `strialdd-impl-001`. Reservations grant no attempts. Only named PRE may defer the doc; no unscheduled pending PRE. Any added PRE reservation requires the approved pre-writer amendment route; writer and unreserved post-writer retries require reapproval here. No execution-unit declaration or logical staging. The single writer reconciles the retained, unaccepted 13-file delta against CHG-001–003 in place, not from HEAD, including the knowledge doc. Return fresh compile evidence and leave no pending debt. No Git staging. Use exact four controls and the union of task paths for scope-plan and retain activation-plan before review; no activation-intent/bind without actual approval.

## Local decision and trust boundary

- Use `.agents/orchestration/runtime/.s-rollout.local` relative to the operation's actual Git worktree root. It is already ignored and not a workflow JSON name. It is operator input, never workflow evidence, a planned write, a CLI option or an enrollment pin. No environment, cwd search, parent checkout, shared git-dir, tracked retry config, `sitecustomize` or source flip. In `.agents/scripts/knowledge-core-task-guard.mjs`, `bind` checks session selection and `invokeBootstrap` runs `knowledge_runtime.py --root .` in the selected root; no production JS change.
- In `workflow_definition.py` provide one rooted resolver. Use existing `check_knowledge_targets` primitives via local imports: `optional_regular_path` for safe ancestors and leaf, `require_git_root`, `tracked_exact` and Git `check-ignore -q --` for a present file. Require untracked, ignored, single-link regular file, no reparse/symlink, bounded read (at most 1 KiB accepted), `strict_json` with exactly `writer_enabled` (actual boolean) and `mode` (case-sensitive string from the table). Reject unreadable, malformed, duplicate, unknown, oversized, unsafe, ambiguous Git status or invalid combinations; no silent fallback. Do not use workflow-only `ignored_runtime_ref` on the control. Stable, trusted local workspace, not protection against a hostile OS writer. No writes by readers.
- Absence alone uses existing `S_PROFILE_WRITER_ENABLED = False` and `opt_in` (including existing isolated fixture overrides). Check absence before requiring Git so disposable non-Git and disabled baselines continue to work. A present valid control supplies both values, not additive overrides; `closed` requires true and `default` requires true, active v6 and Harness off for fresh selection. False `opt_in` is the shipped hold, never the rollback procedure. Preserve rootless classification calls as static baseline only, never ambient lookup. Pass the resolved root explicitly through `phase_kind` and all production `require_profile_writer` calls. No import-time read or cross-call cache.
- `require_profile_writer` checks only live S writer availability and active definition, not fresh mode or Harness eligibility. Do not consult local rollout for initialized non-S operation, terminal/history reading, raw profile validation or pure replay. Keep existing explicit-S CLI writer checks; do not turn read-only historical replay into a live write or allow a disabled writer. Preserve legacy/v5, excluded and staged routing. The old reader does not understand local selection: quiesce it rather than mixing versions or expecting it to honor `closed`.

## Selection and publication

- Keep `verify_initial`, exact fragment equality and initialized pin verification ahead of fresh selection. For pristine inputs use the spec table, retaining Harness-only selection and mixed-switch refusal. Keep `pin_from_config`, canonical bytes and per-ID evidence paths. Preserve the existing `propose` veto on any non-S selection with retained retry bytes, and exact equality for resumed S. Never reinterpret interrupted evidence as an initialized pin.
- Eliminate independent precheck/reselection: derive one fresh decision (including control presence and byte digest) under `state_lock` for publication. Use that proposal's profile for checked retry-path admission **before any enrollment side effects** (policy and retry snapshots, advisor files and completion policy, state replacement). Retain state/policy checks, direct `publish`'s non-Git fixture contract and checked rejection diagnostics. Share the locked implementation privately, not a caller-supplied profile or bypass. Revalidate the fresh control identity before effects and immediately before state CAS; refuse observed drift, never recompute into a different lane. Keep already-initialized checked S retry-path admission using the raw pin without reading fresh settings. Preserve CAS, post-read verification and immutable partial files on late failure. A read-only preview is not authority for a later publish. No concurrent operator changes are supported.

## Operator procedure and review focus

**Additional writer path requiring approval:** update [contract loading](../../../docs/domain/harness/contract-loading.md) and link this plan in its history. Its pin/explicit-only guidance omits the local control trigger in `ORCHESTRATOR.md:34` and `RUNTIME_APPENDIX_S.md:3`. Load before any attempt with that control, even if the result is ordinary. Preserve the shipped hold and cold-read counting rules. This is path 14, not part of the retained 13-file delta.

Keep the S appendix anchor, `S_PROFILE_WRITER_ENABLED` stays false wording for the shipped constant, identity and replay statements. Align the orchestrator loading row, runtime link and S loading condition: before any attempt with an S pin, explicit S or local rollout control, including implicit default. Put detailed procedure in the S appendix; link it elsewhere. Update [core admission](../../../docs/domain/harness/core-admission.md) against `5d3720e`: qualify held S admission and add local decision pitfalls and entry points. Preserve shared-checkout and session rules, concurrent-edit warnings, existing entry points and history (including shared checkout and publisher admission); add a relative planning-folder history link. Do not restore checkout reservations or identity checks.

Preserve unprofiled prepare, locked arm and claim checks against the effective binding and approval provenance. Keep `finalize-return`'s private provisional index, re-resolution from original state and evidence, delta/review, owner and lifecycle rechecks before atomic CAS of index, resolution, receipt/review and claim closure. Prepared files confer no authority; only exact committed replay is inert.

Preserve `f745341` recovery semantics. Only an interactive main may confirm that the old owner and all children stopped; recheck authority and finish cleanup and explicit binding. An armed S takeover retains partial edits and closes as interrupted (`takeover_cessation`, `not_delivered`), not accepted work, terminal proof or retry credit. For S idle proof only, verified cessation may replace the missing native terminal for that boundary and matching retained delegation without synthesizing a writer terminal. Other unresolved evidence and retained locks still veto idle. Reassess both knowledge rationales if the actual delta changes these or binding semantics.

1. Ship compatible readers and native fence together, held. Obtain separate authorization for isolated installed acceptance and settled restart. Require both installed modes and matching candidate CI before requesting **another explicit authorization** for current-worktree activation. No activation by fixtures, green CI, restart or plan approval alone.
2. Before replacing the worktree-wide control, inventory and quiesce **every nonterminal workflow and launcher sharing the checkout**, all writers and incompatible sessions. Account for each workflow's pins, partial evidence, edits, controls and pending takeover cleanup. Finish cleanup and reconcile edits through the authorized workflow-specific routes; control replacement cannot recover locks. Require a settled frontier with no outstanding operation, unresolved lock, claim, publication or competing writer authority. Confirmed takeover, detach or restart does not settle work or change rollout.
   Confirm the approved candidate bytes, worktree root and ignored untracked destination. An operator alone installs `{"writer_enabled":true,"mode":"default"}` via a new same-directory temporary regular file and atomic replacement after checking prior bytes/absence. Record root, candidate, approval and before/after digest; verify readback and restart compatible OMP sessions at the approved frontier. On this same worktree use a separate eligible main session with no competing core or advisor selection. Bind one new unmarked ID and inspect its retained profile/pin. Never repurpose the delivery session or change its workflow identity.
3. For authorized rollback repeat the entire checkout-wide inventory, quiescence and settled replacement procedure, changing only the mode to `closed`. Keep compatible writer, readers, locks and evidence through drain or quarantine. Never delete the control during drain, switch to `opt_in`, disable the writer, retry an uncertain ID, or auto-close on BLOCKED. Hold on unreadable settings, uncertain settlement, pin mismatch or mixed readers. Removal or downgrade needs separate authorization after drain.
