# Runtime — Harness

**Loading condition:** Pinned Harness, proposed admission, observation or correction.

Orchestrator only. Apply with [RUNTIME](./RUNTIME_CONTRACT.md). No fresh enrollment. Harness correction limits
do not apply to S.

## Harness profile admission and correction

`knowledge-core/harness-v1` is a separate raw profile, distinct from [S](./RUNTIME_APPENDIX_S.md#s-flexible-guard-profile-creation-disabled). `HARNESS_ENROLLMENT_ENABLED` remains false. Fresh unmarked workflows stay unprofiled as shipped; the [local S trial](./RUNTIME_APPENDIX_S.md#local-trial-and-drain) never enables Harness. Existing pinned harness instances continue every prepare/arm/claim/resolve/commit/correction/refusal/transition/complete/release/recovery operation when enrollment is off. R0 readers/diagnostics are staged only: installed acceptance/restart (TASK-013) and explicit default activation/restart (TASK-017) need separate authorization. Rollback switches enrollment off and drains/releases existing instances before downgrading below this reader. Never delete old evidence to downgrade.

Independent workflows may share a primary or linked Git checkout. Bootstrap and replay use workflow locks,
not linked topology, occupancy scans or cancellation quarantine. Preserve legacy state pins and evidence;
never consult, replace or delete a checkout occupant, lease or Git identity file for admission or release.
A cancelled workflow's edits remain in the tree. Sharing does not isolate concurrent edits or establish attribution.

One main session selects one workflow. Bind and terminal release verify the actual session and effective
owner; see [confirmed takeover](./RUNTIME_APPENDIX_RECOVERY.md#confirmed-main-session-takeover).
Route corrections by selected parent or registered dispatch, exact boundary, claim, admission and started
child identity. Ambiguity, nested execution and writes outside the correction allocation refuse.

Harness POST tester attempt 2 may use an unreserved ID only in TESTING after an accepted designated writer
preceding a genuine failed ordinary return under the same slot/intent/role/state. Enabled nonempty harness
v2 targets without a staging ref produce `staging_schedule_required`.

`core-correction-prepare` requires the completed parent native chain, original bytes, bounded unchanged delta,
no indexed/sealed/delivered result, and a recoverable mechanical failure. `correction-arm` atomically sets
`correction_boundary` and appends a charged unresolved lineage index; `HARNESS_CORRECTION_LIMIT` is two per
parent attempt. Exact arm/commit replay is idempotent; no counter resets. The guard claims one exact same-role
correction dispatch. Apply [producer constraints](./DISPATCH_CONTRACT.md#result-contract-declaration).

`core-correction-resolve` proposes `corrected`, `correction_failed` or `correction_not_started`; `correction-commit`
settles the charged index and clears the correction boundary. Completed bounded invalid output, invalid context
or forbidden execution is a certain failed correction. A correction child's edit to an allowed, pinned artifact
(for example the PRE manifest) is that attempt's own output, not drift: it settles as `correction_failed`.
Afterwards, pinned evidence that still holds exactly the retained bytes of that settled failed attempt (matching
its `attempt_snapshots`) is certain ineligibility: retry `core-correction-prepare` refuses `correction_ineligible`
and `core-uncorrectable` may settle. Any other pinned-evidence drift stays held. Exact pre-start veto or
claim-less no-start requires an empty correction delta. Missing terminal, lifecycle conflict, foreign delta
or changed remaining workspace stays held for existing parent interrupted/partial/quarantine-successor recovery.
Tester close, new arm and `core-uncorrectable` refuse while held. A successful correction resumes ordinary
flow under the same parent claim, slot, attempt and tester cycle; the resolution carries full lineage. Exhaustion/certain
ineligibility after completed parent execution may consume that attempt as `uncorrectable_return`, only for
its stage BLOCKED edge with the blocker recorded. No S result index/revision or fabricated native terminal
is created.

For an unindexed pinned harness boundary, inspect the existing `core-correction-prepare` route with the original
context observation and exact correction dispatch; pass the returned `originals` as optional `preseal_originals`
to bind preparation/arm to those exact bytes. All existing correction eligibility and settlement checks still
apply.

PRE/POST correction eligibility distinguishes mechanical normalization (in-memory PRE flow-row normalization
passes full delivery validation), targeted producer correction (known missing PRE reason or exact pinned
POST reference repair, with final evidence-preserving checks), certain-ineligible original evidence, and
invalid/stale or unproved evidence. Certain-ineligible evidence is an unpinned reference in a field the delivery
validator always resolves, whose raw value is not a workspace-relative POSIX path or names an absent path;
no correction can supply it, so `core-correction-prepare` refuses `correction_ineligible` and `core-uncorrectable`
settles the parent as `uncorrectable_return` through its stage BLOCKED edge with the blocker recorded. Unsafe
(symlink, reparse point, non-regular), unreadable, unclassified or otherwise unproved evidence holds the
parent (`correction_uncertain`, diagnostic `unclassified_or_unproved`); its only exit is existing parent
recovery: `core-recovery-status`, then `core-record-partial` and exact baseline restoration when `unreconciled_paths`
is nonempty, then `core-interrupted`, or quarantine-successor when ownership cannot be verified. No redispatch
or new execution route exists from a held, claimed tester boundary. `core-correction-prepare` can report
`correction_policy` without changing persisted boundary schema. No automatic report edits, inferred assertions,
or test verdict changes. Tester correction revalidates current phase/cycle, pinned plan, inputs and original
referenced evidence at claim, resolution and corrected selection; drift refuses rather than settling an invalid
correction as an execution result, except that pinned artifacts the correction child may edit are judged
by the correction's own fact check. Existing profile-specific freshness/reuse validators remain authoritative;
no extension of S redelivery or unprofiled correction permissions.

Harness correction applies only to mutation boundaries.
Review boundaries have no baseline/allowed paths; `core-correction-prepare` refuses `correction_not_applicable_review_boundary`
and preserves existing review/rejected-return routes. No reviewer boundary schema is widened. S alone adds
the return-only reviewer correction described in the [S section](./RUNTIME_APPENDIX_S.md#capacity-and-corrections).
