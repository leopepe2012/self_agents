# Knowledge intent binding

## Purpose

Bind approved capability obligations to the registry snapshot actually pinned at initialization, without silently accepting a registry that appeared later.

## Business rules and invariants

- Initial activation-plan and bind compare the current registry status and bytes with the verified initialization snapshot, including null when the pinned registry was missing. The conflict is detected during the existing registry inspection, before prospective interpretation, stale plan comparison or aggregate baseline rejection can obscure it. Disabled policy still does not inspect the registry; malformed or unsafe registry input keeps its original refusal.
- A mismatch returns exit 1 and `registry_conflict`, with `expected_registry_digest`, `expected_registry_status`, `observed_registry_digest`, `observed_registry_status`, the exact `policy_snapshot` ref/digest, `path: .agents/domain/index.md` and `recovery: successor_reapproval`.
- The failure writes no intent and never rewrites, re-pins or deletes the policy snapshot. The runtime adapter preserves the exact conflict fields and exposes `operation_outcome.action: successor_reapproval`, `retry_safe: false` and `successor_requires_explicit_approval: true`; diagnostics do not authorize a new workflow or establish prior publication status.
- Bind refuses an approval under which no implementer could write every declared document and, with registry changes, the index (`verify_knowledge_writer`). Whether they are written is judged only at [completion](../../orchestration/contracts/RUNTIME_CONTRACT.md#knowledge-completeness).
- Registry conflicts refuse at once; only unfinished approved rows wait. `verify_dispatch_registry` also compares a result with its own preflight, because a retry may start from rows that the previous result never saw. Replay repeats this check.
- New exact controls pin `worktree_plan` SHA-256/mode with null index metadata, regardless of tracking or partial staging. Among approved paths only declared/pinned safe controls may be staged. Old control and receipt shapes retain their serialized metadata; current verification checks content, not today's index. Bind compares only the approved paths, on a revision also the declared PRE `inputs`; HEAD alone is no identity.
- Default v6 delivery uses `knowledge-plan-check/v2` and ordinary scope controls. Planner registration, window recovery and bound planner snapshots grant no authority. Protected paths, exact slot ownership, case/symlink/ignore checks and ignored-runtime exception remain.
- VP control exemption requires the exact authoritative verification-plan path, a deterministic visible diff and separate exact user revision approval, followed by ordinary new plan approval. Drafts are `verification_revision_approval_required`, not successful receipts. Bind rechecks presented bytes/mode. A revision cannot legitimize an earlier change to a path it newly approves.
- New receipts retain versioned original verification bytes/mode. Old workflows need provable retained original identity before using revision; edited bytes never establish the original.
- The revision pins before/after normalized JSON projections (`source` path/SHA, full `cases` and `verification_mapping`). The guard reuses the existing projection loader to bind exact original/proposed source bytes and compare canonical objects. **The orchestrator/planner producing projections owns their faithfulness to Markdown; source hash binding is not proof of semantic equivalence.** No YAML/Markdown parser is added.
- Successful case evidence, a historical `reused` one included, in an indexed, resolved, accepted-lineage report protects its full case and associated mapping projection, including individual successes in mixed reports. Failed/expected-red PRE, not-executed, provisional or unresolved evidence does not. Later failures never erase protection. Any protected-case semantic edit/removal, including strengthening, refuses by VP ID; add a new case. Unresolvable accepted-success mappings fail closed.
- Failed/malformed/draft plan receipts refuse before required-field lookup in PLAN_REVIEW, remediation and bind. Successful receipts still recompute exactly. Unreconciled paths are sorted; opaque snapshots disclose unavailable detail rather than guessed paths.

- A verified same-approval direct PRE revision advances one plan digest in the approved manifest, atomically with the intent; [RUNTIME_CONTRACT](../../orchestration/contracts/RUNTIME_CONTRACT.md) ("Direct plan digest") states the rule. Ordinary publication never does. Provenance keeps the pre-bind manifest, and replay derives the later one from it.
- Replay never trusts a manifest because it is self-consistent. It holds the preimage to the slots of the previous plan check and to the previous effective package, and the derived package to the new slots and every dispatch snapshot. Only an absent field with a sole implementation plan falls back; an explicit null does not. A later explicit approval starts a new package. Ordinary history and owner-only records from before checked slots gain no new proof obligation.
- A changed-intent retry relies on the committed bind and the transition after it, not on the intent chain alone ([effective work](../../orchestration/contracts/RUNTIME_RECOVERY_CORRECTION.md#effective-work)).

- Unit plans: activation's `plan_check`, `retain_source`, binding, live `context` and historical provenance use the unprofiled `projection`; there is no profile-selected chain projection. Correction decisions, retry-budget extensions and decision replacement are not publication routes.

## Reasons and decisions

The direct bind already proves the revision decision and unchanged scope. Without the matching digest, publication would refuse the plan that decision authorizes. A separate pin write could survive a failed bind, so both share one reservation and CAS.

A newly appearing registry changes the approval input, even if the resulting rows look useful. Recovery needs a new workflow ID in an authorized linked worktree, fresh bootstrap, plan check and approval; the old pin is evidence, not mutable configuration. See DEC-004 and DEC-010 in the approved plan.

## Known pitfalls

A bind that finishes a pending plan publication commits under the resuming operation ID, while its provenance names the reserving one. Match both through the operation records, never by a similar name.

Do not retry by changing the snapshot or treating a conflict as permission to register content. A diagnostic is not approval, a transition authorization or a no-start receipt.

Content-stable stage/unstage is not a scope change, but a control byte/mode edit outside its declared window is. `make_scope_check` retains `registration=None` for existing callers and rejects every other value. Nonignored plan history requires a relative planning-folder link, even when uncommitted; ignored plans require the whole workflow-ID token.

## Entry points

- `.agents/scripts/check_knowledge_targets.py`: `bind_intent`, structured finding serialization.
- `.agents/scripts/knowledge_activation.py`: `plan_check` and binding publication.
- `.agents/scripts/knowledge_operations.py`: `publish_approval`, `_advance_direct_plan`; `knowledge_provenance.verify` and `_direct_package` replay the derived manifest.
- `.agents/scripts/knowledge_core.py`: reconciliation at preflight, result, review and completion.
- `.agents/tests/test_check_knowledge_targets.py`: initial-bind conflict assertions.
- `.agents/scripts/knowledge_plan_controls.py`: ordinary path and content identity. `knowledge_diagnostics.py` reports unsafe paths without a planner-window recovery route.
- `knowledge_stage_evidence.verify_preparation_accounting(..., profiled=True)` retains standalone strict checks only. It does not select a runtime profile.
- `.agents/scripts/knowledge_plan_contract.py`: successful receipt validation, retained verification identity, approved diff and evidence-bearing projection protection.
- Units: `knowledge_execution_units.projection_receipt`, `verify_source`, `retain_source`, `require_supported_execution`; `PLANNING_CONTRACT.md` ("Sequential execution unit projection") states the planning rules.

## Not yet surveyed

Unrelated registry revisions, capability migrations and general knowledge capture semantics are not changed here.

## Change history

- [Bind and revision compare only the approved scope](../../plans/2026-12-26-guard-simplification-s5/).
- [Declared knowledge judged at completion, writer check at bind, registry drift within a dispatch](../../plans/2026-12-26-guard-simplification-s4/).

- [Direct packages rebuilt from checked slots and dated binds](../../plans/2026-12-22-review-remediation/).

- [Direct revision advances the approved plan digest](../../plans/2026-12-22-host-python-phase2-ci/).

- [Retired Harness schedule prerequisite, S chain projection and S publication routes](../../plans/2026-12-20-sessionless-phase2/).

- [Preserved ordinary controls and removed planner-only authority](../../../.agents/plans/2026-12-16-retire-b-f/).

- Added profile-aware unit projection and binding for fresh S plans: [slice-3b plan](../../../.agents/plans/2026-12-12-flexible-guards/slice-3b/implementation-plan.md).

- Added S frontier-bound publication authority: [approved slice-3 plan](../../../.agents/plans/2026-12-12-flexible-guards/slice-3/implementation-plan.md).

- Cleanup traceability review: all indexed sources matched the last substantive document revision `1c28a4405e`; the only subsequent indexed-source edit in this cleanup is the historical-plan/verification-plan reference in the [test module docstring](https://github.com/chiendao1808/self_agents/blob/e0d62205064eead282021f21687238eab5b64b83/.agents/tests/test_check_knowledge_targets.py#L5-L9). No checker behavior, assertion, test coverage, or contract meaning changed. This is a scoped static review, not runtime acceptance.

- Added actionable immutable-pin conflict diagnostics and harness schedule prerequisites: [approved implementation plan](https://github.com/chiendao1808/self_agents/blob/5f450355a524fa38ec27f15dbbf7fe57792ecd81/.agents/plans/2026-12-01-harness-runtime-blockers/implementation-plan.md).
- Added content controls and separate VP diff/projection approval with successful-case evidence protection: [approved plan](https://github.com/chiendao1808/self_agents/blob/5f450355a524fa38ec27f15dbbf7fe57792ecd81/.agents/plans/2026-12-06-knowledge-guard-fixes/implementation-plan.md). Projection-input addition was separately user-approved for this workflow.
