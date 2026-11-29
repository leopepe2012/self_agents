# B4 implementation handoff — planning artifact and testing input model

Baseline: merged B3 e6778d92f0feb9aa8fd42e2994f9728c940c859f. Design V3 D06/D08/D09/D13, G06.

## First slice: H13 level-one normalization (staged draft builder)

- Separate verified actual delta from matching frontier and preserve legacy semantic gaps.
- Reuse existing knowledge-baseline/v2 comparison with paired hash. The caller must supply the authoritative pre-dispatch boundary baseline, not a retrospective capture. Without it, no structural exclusions based on unverified delta.
- Exact consumer path verification uses regular workspace file and Git membership (or verified current delta), not string heuristics. Unresolved symbols/relationships and unverified legacy inputs downgrade completeness. No new Jev authority.
- Preserve draft contract and existing case selection precedence. Added regression fixtures with real Git delta, deleted path, unchanged consumer, spaces, mismatch, unsafe input and unresolved symbol.
- Pending: connect authoritative baseline selection to workflow caller; Level 2 symbol mapping and source-change freshness/reuse lineage; H6 declaration ownership and approved-plan snapshots; H11 typed binding lifecycle; G05/G06 matrix and CI. No new persisted profile writer or B3 activation.


## Second slice: accepted source integration and Level 2 evidence

- Optional runtime-state ref/hash selects only the latest accepted implementer
  mutation for current TESTING source. Core context and closed lineage validate
  identity, and retained ordinary diagnostic is compared with the original
  dispatch baseline and current workspace. No old retry or pending boundary
  substitution. Standalone baseline path remains available for draft use.
- Source change identity and ordered mutation lineage are reported separately
  from current matching frontier. Unknown/rejected/interrupted entries cannot
  certify reuse; existing reuse validation remains mandatory.
- Level 2 consumes exact `symbol_mappings` entries with symbol + evidence pointer.
  Evidence contract `impact-symbol-evidence/v1` carries producer
  (explorer/lsp/index/implementer), source_change_digest, symbol, path,
  file_sha256, line (1-based), line_sha256 (raw line without newline). It checks
  current repository path, exact file/line bytes and token witness. Semantic
  relationship/producer truth still belongs to the orchestrator and evidence
  producer; no automatic discovery or signature claim. Stale/foreign/ambiguous
  mappings downgrade completeness.
- Current runtime adapter intentionally handles settled implementer production
  sources; TEST_REMEDIATION / delegated workers and later tester mutations need
  their own verified source adapter or conservative unresolved draft.
- Updated orchestrator guidance and added freshness regression. Runtime fixture
  coverage and CI remain pending. No H6/H11 persisted changes in this slice.


## Third slice — H6 staged planning-control primitives

- Pre-write declaration requires actual planning state and planner role,
  exact eligible existing control slots (implementation_plan/spec/tasks),
  original pre-write v2 baseline and history prefix. Verification plan is
  planner-writable but not a control exemption. Initial pre-existing untracked
  files cannot be retroactively registered. Exact path and index checks reject
  case aliases, symlinks, protected harness paths and scope overlaps.
- Registration compares declared slot identity, planner-only delta and
  content/mode/index provenance. No blanket exclusion or baseline reset.
  Tracking changes, missing artifacts and slot replacement fail closed.
- Snapshot primitive retains exact bytes via existing content-addressed
  store and binds approval and intent. Historical snapshot verification
  does not follow the mutable plan. Mechanical content-only comparison
  does not authorize direct revision.
- Important G06 limitation: current planner dispatch is outside the
  production core lifecycle; its existing assurance helper only verifies
  approved implementer/tester boundaries. Do not treat a caller-created
  declaration or raw planner return as verified pre-write provenance.
  These primitives are staged, not yet integrated into scope-plan/bind.
  Authoritative CAS declaration, correlated planner return and profile-aware
  reader integration remain required before enabling untracked controls.
- Regression tests added for the above; CI pending.


## Fourth slice — staged CAS publication and native planner lifecycle

- B4 explicit profile reader inherits B3 typed retry and B2 delivery semantics.
  B4 writer switch remains false; B3 writer remains false; no migration.
- New activation-publication operations declare-plan-controls and
  register-plan-controls use the existing state CAS, idle-worktree and
  bound-main-session checks. Declaration pins exact slots, baseline, proposed
  scope, history and dispatch ID before native planner task admission.
- Native OMP hook requires the exact KNOWLEDGE_PLAN_CONTROL marker for a
  staged B4 planner invocation and retains distinct immutable admission,
  start and terminal receipts. Registration accepts only the matching
  completed native invocation; failed/absent/ambiguous lifecycle stays blocked.
  Ordinary mutation, transition and unrelated core publication cannot consume
  or clear an outstanding window. This is cooperating hook evidence, not an
  OS sandbox or authenticated user approval.
- Initial registration is staged; scope exemption, approved snapshot lineage,
  bound-intent revisions and explicit uncertain-window recovery are not yet
  integrated. Bound-intent declaration therefore fails closed. No activation.


## Fifth slice — checked scope v2 and approved snapshot lineage

- B4 plan-check uses knowledge-scope-check/v2, with a pointer to the exact
  latest CAS-owned native planner registration. Legacy scope v1 shape and
  tracked eligibility remain unchanged; mixed profile/scope is refused.
- Typed controls pin owner, content/mode and index; exact registered membership
  is required, no path/whole-directory expansion. Binding retains plan bytes
  before state CAS and associates snapshot with intent provenance, including
  previous snapshot and old/new control identities. Historical verification
  reads retained bytes and native receipts, not mutable plan files or Git.
- Revision declaration checks old bound snapshot and current approved control
  bytes before the planner may edit. The existing aggregate baseline,
  old_delta - prior.control_paths invariant, ordinary approval gates and
  actual PRE-only direct revision authorization stay in force; typed
  content-only comparison is mechanical, not semantic permission.
- Remaining: exact runtime fixtures for bind and PRE revision, supported
  supplied-plan/no-write route and explicit uncertain-window recovery,
  full profile-consumer audit, installed OMP certification and CI.
  B4 writer stays disabled. No activation or migration.


## Sixth slice — publication and snapshot regression fixtures

- Added real Git/state-lock CAS fixture with synthetic native lifecycle,
  stale publication rejection, incomplete/failed native completion,
  typed scope, first approved snapshot and same-path revision, retained
  historical replay without Git and predecessor snapshot tampering.
- Added native JS planner admission/start/terminal regression using exact
  task marker and actual fixture session paths; foreign child, missing
  start and duplicate admission fail closed.
- B4 binding now retains both snapshot and provenance before validating
  candidate context; current readers require exact coverage, not a +1
  intermediate state. Fixtures do not certify installed OMP or the actual
  PRE direct revision transition. Existing writer switches remain false.


## H6 R01–R04 follow-up

Baseline a3e47fd passed both CI runs (46097033346 and 46097029951).
- R01: parameterized the existing active-v6 delivery integration fixture
  for B4, with actual publication/binding and PRE scope-change/revision
  routing, then normal delivery/history. Added supplied-plan lane.
- R02: initial supplied/no-write path uses an explicit retained review
  receipt and exact tracked clean plan controls; no invented native planner
  completion, no retroactive untracked admission, no prior-intent bypass.
- R03: recovery publication closes only exact pending window, with verified
  failed/aborted terminal or independently signed cessation, restored original
  workspace and full Git index identity, and exact live-parent cleanup if
  applicable. Recovery preserves immutable receipt/state and never registers
  controls or grants approval. Delegated writer must be reconciled separately.
  JS hook can restore expected planner events from retained admission.
- R04: B4 inherits typed retry, verifies all approved plan predecessors,
  rejects mixed profile recovery fields, prevents owner-transfer bypass,
  checks pending-window identity from candidate validator and exposes
  read-only planner recovery observation. Added synthetic recovery fixture.
- Exact new HEAD CI, signed-cessation integrated fixture, compatibility
  matrix and installed OMP evidence remain unverified. B4 and B3 writer
  switches remain false. Supplied untracked plans without pre-write
  provenance fail closed; no silent migration of active instances.


### R04 additional consumer audit

Native task admission now queries the authoritative Python live writer
selector and exact state/window hash through read-only recovery status.
JS receipt reading alone does not authorize a staged writer. Old profile
fields (including recovery receipts) remain rejected. Regression fixtures
cover disabled native admission, mixed profile fields, independently signed
unknown cessation and historical tamper rejection. The supplied/no-write
route remains deliberately limited to tracked clean controls, and recovery
uses pre-provisioned authority (no private key or automatic recovery).


## H6 final review checkpoint — admission freshness and historical eligibility

Verified baseline 2d61b6c passed both CI runs 46098732687 and 46098728499.
Final source review against D06/S03/D13 found a pre-admission gap: a plan
could appear after declaration CAS but before native admission. The native
writer check now additionally requires exact original workspace, index,
declared slot identity and actual bound owner; recovery diagnostics remain
readable even when that check fails. Added a negative pre-write fixture.
Historical registration checks exact slot membership and protected names
without today's Git, binds each registration to the approved intent
predecessor, and verifies retained recovery baseline bytes. Existing
aggregate baseline / PRE routing / approval guards unchanged. These are
cooperating harness checks, not an atomic filesystem sandbox; installed
OMP ordering and deployment quiescence remain activation evidence.


### Recovery crash consistency

An interrupted recovery between parent marker unlink and state CAS now
retains a deterministic no-clobber archive keyed by exact window hash.
A retry verifies and references the same archived marker; historical
recovery also verifies the recorded prefix of previous recovery receipts.
Regression injects a failed state replacement after marker retirement,
then retries and checks the original marker archive survives. No automatic
cleanup or dispatch retry. Pending new-head CI.

## H11 first staged slice — logical slot shape and current-cycle destination

- Add a bounded D08 reference validator and derive PRE/final execution plan
  input pointers plus canonical output destinations from actual workflow phase.
  Output absence is permitted; unsafe/foreign targets and missing inputs fail.
  The B4 tester-open envelope carries a read-only binding projection; existing
  state plan/input pins and core lifecycle remain authoritative. Existing core
  tester-plan checks re-derive the destination rather than trust the envelope.
- Explicit report reference shape is validated but does not yet resolve source
  lineage or authorize reuse. Approved plan bindings, plan declaration intake,
  verification-plan approval pin, sealed revision resolution and H13 freshness
  remain pending. Existing physical references and profiles are unchanged.
- Focused unit cases are in test_knowledge_core.py. CI pending; B4/B3 switches
  stay disabled. This is a partial H11 slice, not T16/T35/T36/T46 acceptance.

## H11 C2 — prospective approved verification-plan identity

- New B4 plan checks use knowledge-plan-check/v4, pinning the exact verification-plan path and bytes before approval. Binding rechecks the presented receipt and retains original bytes in the existing core-artifact store. Existing intent provenance pins the receipt. No H6 control exemption is added.
- B4 v3 remains readable for history, not new mutation authority. V2/V3 earlier profiles are unchanged. Same approval cannot silently change verification-plan identity outside the existing direct-revision route.
- Current tester envelope projects approved planning inputs with current-cycle execution plan and output target. Existing physical dependency pins remain unchanged.
- Focused retention tests and B4 lifecycle fixture assertions added; CI pending. Typed declaration intake and explicit historical report resolution remain pending; H13 freshness/reuse remains out of this slice.

## H11 C3 — explicit evidence and runtime requirement intake

- Resolve exact accepted committed tester delivery by source workflow, dispatch, cycle, revision ordinal and immutable pointer using existing closed lineage and B2 revision chain. Foreign sources require completed verified terminal history; canceled/deferred, missing, uncommitted or mismatched sources fail. Read retained original bytes even if canonical report changes. Identity only, not freshness or reuse authority.
- Carry typed case requirements through the deterministic final draft builder and validate selected execution-plan requirements in B4 tester inputs. Current-cycle output does not need existing bytes; approved and explicit inputs remain pointer-only dependencies, no new ledger. Reject foreign runtime physical aliases. Legacy valid physical paths unchanged.
- Explicit evidence input currently requires fresh execution (final phase); typed reuse remains blocked until H13. PRE explicit historical input transport and full approved Markdown projection coverage remain pending. C3 source identity tests extend actual B4 lifecycle fixtures. CI pending; no activation.

## H11 C4 — approved declaration reconciliation and explicit input boundary

- Constrained reserved JSON declaration in approved verification Markdown; exact phase/case requirements, reject duplicate/malformed/unsupported declarations and missing/changed selected projections. Final builder derives declarations without rewriting the plan. PRE/final stage checks run against the approved hash. Legacy plans without declarations remain valid.
- PRE and final explicit historical input supported with fresh-execute intent; optional historical_input alongside the approved evidence requirement. Report evidence cannot use historical input pointer or canonical tester report as fresh proof; untyped immutable reuse origins blocked pending H13. Existing same-instance physical references remain subject to the existing reuse contract.
- H11-04 remains BLOCKED by H13-02 (source-change lineage/freshness). H11-05 remains partial until actual integrated acceptance incl. full cross-instance reuse and installed gate; tests added for approved projection, PRE explicit input, and B4 runtime refusal of omitted declaration. No activation or migration. CI pending.

## H13 C5 — staged authoritative mutation adapters

- Existing B4 mutation receipt carries versioned impact-mutation-delta/v1: exact pre-dispatch baseline, verified changed paths, post-workspace digest and optional source report pointer; existing artifact retention covers source report. Read-only resolution proposal is recomputed by existing CAS. Old receipts remain readable, cannot synthesize missing pins.
- Current source requires canonical TESTING state/hash, actual entry provenance, current committed resolution, free lease and idle parent/delegated writer. Settled implementer parent includes delegated mutation; do not accept separate mutable worker index as source. Later tester mutation uses current testing slot, including actual failed return with verified delta; interrupted/rejected remains unknown. TEST_REMEDIATION before correction uses conservative unknown, not old production delta.
- Compare current report/workspace digest and exact delta to settlement; unknown/missing pin downgrades coverage. Source identity and ordered mutation lineage remain separate from matching frontier. H13-02 freshness and positive cross-instance execution reuse remain pending. No writer activation or topology change. C5 CI pending.

C5 regression extension: actual staged B4 production/test-only remediation routes, settled tester source binding to retained execution-plan source, same-path and source-report drift refusal, contradictory changed-file declaration, and unresolved delegated-writer refusal. The delegated marker is only a refusal fixture, not fabricated completion. Full installed OMP delegated execution certification remains a release gate.

## H13 C6 — explicit freshness gate (staged)

- Narrow positive supported subset: approved exact static-check policy, existing stdlib allowlist, original fresh cycle-bound wrapper witness + retained executed log, selected committed final report, identical approved verification bytes, exact current source entry/receipt, full ordered zero-delta mutation lineage and whole strict workspace/fingerprint equality. No current matching frontier substitution. Unknown/failed/unpinned or changed snapshots require execution; no PRE, first direct, test remediation, chained reuse or environment-dependent execution reuse. Existing legacy cache remains same-instance only.
- Revalidate in existing tester input and report checks, retaining the exact foreign report/witness/log pointers via existing dependencies, not a new ledger. Report explicitly cites the original executed log. Writer switches unchanged. Integrated positive/negative fixtures and release acceptance pending.

C6 regression extension: actual staged two-instance fixture in one unchanged Git workspace, original static validator executed by the existing wrapper, consumer uses exact retained original log, stale source bytes and mismatched cycle refusal. First-post base obligations are checked against retained PRE plan, not only current selection label. Origin and consumer source reports are tied to exact actual production entry. CI pending, no installed-agent claim.

C6 hardening: strict witness fingerprint uses the legacy domain and encoding but refuses unreadable/nonregular/reparse inputs and checks stable coverage twice; legacy normal cache remains unchanged. Reconcile same-instance legacy rule with narrow explicit static exception. Actual committed nonempty mutation is rejected even when the current workspace digest matches its post-settlement snapshot. CI pending.

## C6 CI repair and release-invariant audit (staged)

- C6 HEAD 663c5c06d146020f47b8781d903e68c6cbf215a9: push run 46254557234 and PR run 46254561373 failed the v5 compatibility job at test_all_six_core_stages_accept_verified_success_and_failure. The new fixture evaluated implementation_report in the non-lifecycle path before its conditional report construction. CODE_REVIEW refusal and 8/12 boundary count were downstream symptoms. d92b849c4b2698597fead2decf4fc7b02813fc9c restores the original non-lifecycle shape without changing production gates or assertions.
- Source audit against minor main 17d928a20b660963a0524341336a56da775d659d: no changed state-model/schema, role instructions, routing extension, retry policy, Jev resolver or workflow topology. workflow_definition.py changes only the B4 plan-check selector (v4); B1–B4 fresh enrollment switches remain False. B3/B4 live writer refusal retained; B1/B2 compatible existing pinned writers are not disabled merely by their fresh-enrollment flags. Existing v6 enrollment is unchanged. No migration, merge or activation.
- Add release regression assertions for no fresh profile enrollment, supported historical profiles, v2/v3/v4 plan-check matrix, unknown profile refusal, terminal read-only state, B3/B4 staged live mutation refusal, excluded workflow and old definition resume refusal. CI is required on the exact updated HEAD; this does not certify G05/G06.
- Remaining release blockers: complete C6/C7 acceptance on exact HEAD, mixed-version reader/writer and cross-language selector audit, installed OMP lifecycle and delegated execution evidence, verified quiescence of incompatible writers, independent observer/authority deployment as applicable, reviewed rollback/activation plan and explicit user authorization. No source-only test can establish deployment quiescence or replace actual installed-session evidence. Do not activate a writer to repair a fixture.

## C7.1 — integrated normalization and approved-source hardening

- Rebased source baseline: minor main a48cc8a181b22cfedb6a0c8b6716d8a7587eb78e; C6 rebased head 90334d47bbaad3522e3abdbdb5e7e2439b7487e6. All B4 source/test blobs equal successful pre-rebase PR head 7f2065332cf5896d46aff8cb6744ebe42a36d8de (PR run 46255865976); only the two Actions trigger files changed. Rebased run 46258255964 was cancelled, not a fresh pass. PR-only branch CI now expected.
- 8299185942f353375820d9bff18c97b8f5bcae3c: runtime draft projection must match exact approved verification path/hash; recheck state/plan/report/workspace before emitting draft. Explicit empty delta differs from omission; prior downgraded completeness preserved; malformed selector arrays unresolved; foreign runtime symbol witnesses and bad hashes downgraded. Malformed reserved declarations fail closed; physical source safety checked before reading.
- Actual staged remediation builder fixture exercises settled production and unknown test-only routes, verified unchanged consumer and local symbol witness, foreign mapping refusal, independent delta and cumulative lineage, direct/active trigger selection despite untrusted disabled semantic annotations, same-byte wrong approved path refusal. Existing focused tests cover deletion, spaces, stale token witness and unsafe paths. Risk/expansion remains the orchestrator's decision under the existing contract, not a newly invented policy reducer.

## C7.2 — G05/G06 source/fixture reconciliation (not an activation receipt)

| Pinned profile | Live plan-check writer | Retained reader | Delivery/retry semantics | Release status |
|---|---|---|---|---|
| Legacy v5 / pilot | Existing definition and explicit migration rules | Existing legacy history | Existing | No adoption changes |
| Unprofiled v6 | v2 | v2 | Existing core | Active baseline |
| B1 | v3 | v3 | B1 preparation / existing core | Fresh enrollment off; compatible existing pinned writer unchanged |
| B2 | v3 | v3 | Immutable delivery revision and accepted candidate lineage | Fresh enrollment off; compatible existing pinned writer unchanged |
| B3 | v3 | v3 | B2 + pinned retry policy | Fresh enrollment and staged live writer off |
| B4 | v4 | v4 plus supported H6 v3 historical receipts | B3 + H6/H11/H13 | Fresh enrollment and staged live writer off |
| Unknown/mixed unsupported | Refuse | Refuse unsupported profile/contract, no synthesis | No downgrade or mutation | Block |

G05 anchors: workflow_definition.py owns definition/adoption/terminal/profile selectors and fresh enrollment; core_contract_profile refuses unsupported combinations, plan_check_contract selects B4 v4 without rewriting history; knowledge_plan_contract separates live version equality from the narrow B4 v3 historical allowance. knowledge_provenance, knowledge_recovery and knowledge_transition_history preserve original evidence/hash and pinned policy. knowledge-core-task-guard.mjs liveCandidate pins definition 6 and delivery set; pinnedPolicy recognizes supported profiles and validates pinned policy/retry snapshot and planning-field compatibility. verifyPlannerWindow delegates live admission to Python recovery-status, verifyTerminal delegates core-history, Python claim/CAS remains authoritative. knowledge-native-guard.mjs retains independent native adoption and no new B4 route. No JS or global selector change needed for this additive B4 contract; installed mixed-version guard behavior still requires real session evidence. Regression: test_staged_release_boundary_and_profile_reader_compatibility, existing JS guard tests, active v6 and v5 compatibility CI.

G06 anchors: H6 declare/register/bind controls in knowledge_plan_controls and actual PRE-entry direct revision in knowledge_activation/transition; H11 approved plan check, typed slot bindings and exact explicit retained source in knowledge_stage_evidence/knowledge_artifact_history/knowledge_delivery_revision; H13 authoritative settled parent/tester delta and conservative source gaps in impact_handoff_normalization, separate exact-input static freshness reader in knowledge_reuse_freshness. Draft builder remains nonauthoritative; no new state or ledger. No unsupported general behavioral reuse or automatic migration.

| Acceptance | Evidence anchor / test | Current status |
|---|---|---|
| T12/T22/T32 / S03 | Existing H6 plan-control and direct revision tests; staged actual bind PRE revision and supplied plan; path/tracked-state ownership and approval constraints | Previous source CI; rerun exact C7 head |
| T16/T35 | LogicalArtifactBindingTests; actual B4 lifecycle envelope, absent output, missing/foreign input, selected revision and original historical bytes | Previous source CI; rerun |
| T36 | test_b4_explicit_static_reuse_across_completed_instances, original wrapper witness, stale bytes/cycle, cancelled source, legacy path tests | Narrow static positive and negative fixtures; previous C6 CI; rerun |
| T17/T37 | test_b4_delta_and_consumer_frontier_are_distinct, test_b4_source_bound_symbol_mapping_freshness, actual remediation builder fixture | C7 source/fixture pending CI |
| T38 | Builder partial/unknown, malformed/unsafe paths, exact delta disagreement, active trigger/direct selection, actual test-remediation unknown source, committed mutation freshness refusal; selector contract risk/Jev precedence | C7 source/fixture pending CI; risk/expansion remains contract/orchestrator judgment, not installed semantic execution certification |
| T18 | Existing state lease/CAS and publication regression; no changes to publication ownership | Rerun all lanes |
| T46 | Historical v3/v4 plan checks, retained evidence original bytes, unknown profile and terminal read-only assertions, JS guard tests | Previous C6 CI; rerun exact head |
| T47/T48 / S02 | No automatic migration; source selector matrix and staged refusal, existing reader preservation | Release plan only; actual migration/rollback and incompatible writer quiescence not certified |

Release ordering: review final B4 diff and all exact-head CI, record unresolved concerns, require explicit user review and merge authority. Deployment separately inventories installed compatible readers/writers and live sessions; quiesce incompatible writers before any new-profile writes, validate installed OMP planner/implementer/delegated/tester/reviewer and recovery/observer prerequisites, then obtain explicit activation approval. Rollback before any B4 writes can leave enrollment off; after B4 writes retain compatible historical/live readers, block incompatible old writers and require separate recovery/migration review for active B4 records; never strip profile, reset retries/baselines or synthesize evidence. No activation now, no new rollout change. G05/G06 source reconciliation is documented; exact-head CI, independent review and operational gates remain open. C7 does not certify installed OMP or general environment-dependent freshness.

## C7 final source review — temporary CI mirror

- Exact original C7 HEAD 587a2f82937e9eefff2f8f1e7cfff5b79ead0169 and tree f0cd483edce42c8f579f45c4f8ef9f7ddf5eac4e verified unchanged on temporary repository leopepe2012/self_agents PR 1. CI run 46259888364 completed successfully (validate, v5-compatibility-fixtures, windows-knowledge-publication). Prior minor CI no-log failures were quota-related per operator report. This is source/fixture evidence only.
- Final self-review residuals addressed: witness output preflight (ignored/untracked, no links, duplicate immutable witness refusal before log/cache mutation); typed current-cycle decision/report execution-mode consistency; draft snapshot glob reads validate exact safe workspace paths. Focused regressions added. No legacy cache rewrite, no new role/state or activation.
- Operator will synchronize this branch to the temporary CI repository and manage PRs. Do not alter the mirror or primary repository. Final acceptance remains conditional on exact updated head CI, independent review and operational prerequisites; no writer enablement or migration. G07 installed OMP feasibility remains separate from source-only exploration.
