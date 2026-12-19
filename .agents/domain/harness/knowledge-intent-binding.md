# Knowledge intent binding

## Purpose

Bind approved capability obligations to the registry snapshot actually pinned at initialization, without silently accepting a registry that appeared later.

## Business rules and invariants

- Initial activation-plan and bind compare the current registry status and bytes with the verified initialization snapshot, including null when the pinned registry was missing. The conflict is detected during the existing registry inspection, before prospective interpretation, stale plan comparison or aggregate baseline rejection can obscure it. Disabled policy still does not inspect the registry; malformed or unsafe registry input keeps its original refusal.
- A mismatch returns exit 1 and `registry_conflict`, with `expected_registry_digest`, `expected_registry_status`, `observed_registry_digest`, `observed_registry_status`, the exact `policy_snapshot` ref/digest, `path: .agents/domain/index.md` and `recovery: successor_reapproval`.
- The failure writes no intent and never rewrites, re-pins or deletes the policy snapshot. The runtime adapter preserves the exact conflict fields and exposes `operation_outcome.action: successor_reapproval`, `retry_safe: false` and `successor_requires_explicit_approval: true`; diagnostics do not authorize a new workflow or establish prior publication status.
- For pinned harness plans, enabled v2 capability targets require an approved staging schedule. `activation-plan` reports `staging_schedule_required` when the targets are nonempty and scope-plan supplied no staging ref.
- With any bound schedule, every profile refuses pending unscheduled PRE admission outside IMPLEMENTATION/REMEDIATION before baseline capture; `pending_schedule_missing` names the dispatch and reservation/amendment recovery. Existing no-schedule semantics remain, including harness refusal. Effective schedule replay and ordering live in core admission; final TESTING/review/completion never accept pending.
- New exact controls pin `worktree_plan` SHA-256/mode with null index metadata, regardless of tracking or partial staging. Only declared/pinned safe controls may be staged. Old control and receipt shapes retain their serialized metadata; current verification checks content, not today's index. HEAD and non-control changes remain significant.
- All surviving profiles use `knowledge-plan-check/v2` and ordinary scope controls. Planner registration, window recovery and bound planner snapshots grant no authority. Protected paths, exact slot ownership, case/symlink/ignore checks and ignored-runtime exception remain.
- VP control exemption requires the exact authoritative verification-plan path, a deterministic visible diff and separate exact user revision approval, followed by ordinary new plan approval. Drafts are `verification_revision_approval_required`, not successful receipts. Bind rechecks presented bytes/mode; unrelated prior deltas remain unapproved.
- New receipts retain versioned original verification bytes/mode for every profile. Old workflows need provable retained original identity before using revision; edited bytes never establish the original.
- The revision pins before/after normalized JSON projections (`source` path/SHA, full `cases` and `verification_mapping`). The guard reuses the existing projection loader to bind exact original/proposed source bytes and compare canonical objects. **The orchestrator/planner producing projections owns their faithfulness to Markdown; source hash binding is not proof of semantic equivalence.** No YAML/Markdown parser is added.
- Successful executed or legitimate successfully reused case evidence in an indexed, resolved, accepted-lineage report protects its full case and associated mapping projection, including individual successes in mixed reports. Failed/expected-red PRE, not-executed, provisional or unresolved evidence does not. Later failures never erase protection. Any protected-case semantic edit/removal, including strengthening, refuses by VP ID; add a new case. Unresolvable accepted-success mappings fail closed.
- Failed/malformed/draft plan receipts refuse before required-field lookup in PLAN_REVIEW, remediation and bind. Successful receipts still recompute exactly. Unreconciled paths are sorted; opaque snapshots disclose unavailable detail rather than guessed paths.

- S unit plans: activation's `plan_check`, `bind_checked`/`retain_source`, binding (`bind_intent(unit_chain=)`), live `context` and historical provenance pass the verified S profile into `projection(chain=)`, so a fresh S plan with handover chains is admitted and retained. The projection shape is unchanged; retained bytes are recomputed from the original profile, never from today's switch or a caller flag. Revision, migration, standalone reader/bind/reconcile and partial-frontier observation remain closed for S (H-1).
- S effective authority is rederived, never inherited from legacy publication. Every S receipt (decision, grant, replacement, correction request) states the current frontier frame: prior head, settled prefix digest, stage entry, intent, slot, roots and stops; a mismatch is `correction_frontier_stale`. Boundaries, claims and transition provenance bind `correction_head`, so a decision published against an older head cannot authorize later work. All routes leave `transition_authorized=false`.

## Reasons and decisions

A newly appearing registry changes the approval input, even if the resulting rows look useful. Recovery needs a new workflow ID in an authorized linked worktree, fresh bootstrap, plan check and approval; the old pin is evidence, not mutable configuration. See DEC-004 and DEC-010 in the approved plan.

## Known pitfalls

Do not retry by changing the snapshot or treating a conflict as permission to register content. A diagnostic is not approval, a transition authorization or a no-start receipt.

Content-stable stage/unstage is not a scope change, but a control byte/mode edit outside its declared window is. `make_scope_check` retains `registration=None` for existing callers and rejects every other value. Nonignored plan history requires a relative planning-folder link, even when uncommitted; ignored plans require the whole workflow-ID token.

## Entry points

- `.agents/scripts/check_knowledge_targets.py`: `bind_intent`, structured finding serialization.
- `.agents/scripts/knowledge_activation.py`: `plan_check` and binding publication.
- `.agents/scripts/knowledge_core.py`: pending admission preflight.
- `.agents/tests/test_check_knowledge_targets.py`: initial-bind conflict assertions.
- `.agents/scripts/knowledge_plan_controls.py`: ordinary path and content identity. `knowledge_diagnostics.py` reports unsafe paths without a planner-window recovery route.
- `knowledge_stage_evidence.verify_preparation_accounting(..., profiled=True)` retains standalone strict checks only. It does not select a runtime profile.
- `.agents/scripts/knowledge_plan_contract.py`: successful receipt validation, retained verification identity, approved diff and evidence-bearing projection protection.
- S units: `knowledge_execution_units.projection_receipt`, `verify_source`, `retain_source`, `require_supported_execution`; `PLANNING_CONTRACT.md` ("Sequential execution unit projection") states the planning rules.
- S: `knowledge_activation.py` routes `record-correction-decision`, `extend-retry-budget` and `replace-decision`; `knowledge_return_correction.py` binds the head into correction boundaries.

## Not yet surveyed

Unrelated registry revisions, capability migrations and general knowledge capture semantics are not changed here. Harness schedule enforcement is staged while enrollment is off.

## Change history

- [Preserved ordinary controls and removed planner-only authority](../../../.agents/plans/2026-12-16-retire-b-f/).

- Added profile-aware unit projection and binding for fresh S plans: [slice-3b plan](../../../.agents/plans/2026-12-12-flexible-guards/slice-3b/implementation-plan.md).

- Added S frontier-bound publication authority: [approved slice-3 plan](../../../.agents/plans/2026-12-12-flexible-guards/slice-3/implementation-plan.md).

- Cleanup traceability review: all indexed sources matched the last substantive document revision `1c28a4405e`; the only subsequent indexed-source edit in this cleanup is the historical-plan/verification-plan reference in the [test module docstring](https://github.com/chiendao1808/self_agents/blob/e0d62205064eead282021f21687238eab5b64b83/.agents/tests/test_check_knowledge_targets.py#L5-L9). No checker behavior, assertion, test coverage, or contract meaning changed. This is a scoped static review, not runtime acceptance.

- Added actionable immutable-pin conflict diagnostics and harness schedule prerequisites: [approved implementation plan](https://github.com/chiendao1808/self_agents/blob/5f450355a524fa38ec27f15dbbf7fe57792ecd81/.agents/plans/2026-12-01-harness-runtime-blockers/implementation-plan.md).
- Added content controls and separate VP diff/projection approval with successful-case evidence protection: [approved plan](https://github.com/chiendao1808/self_agents/blob/5f450355a524fa38ec27f15dbbf7fe57792ecd81/.agents/plans/2026-12-06-knowledge-guard-fixes/implementation-plan.md). Projection-input addition was separately user-approved for this workflow.
