# Knowledge lifecycle v2 — release acceptance

Status: **F04 definition-6 activation candidate, production release withheld**. The candidate branch implements the version switch; the production release still requires F05 installed-runtime evidence and explicit review. Git/CLI and synthetic runner fixtures are not installed OMP execution.

## Rehearsal and release checklist

| ID | Scenario | Evidence to retain |
|---|---|---|
| E-01 | CI contract/runtime regression | Green push and PR checks; knowledge checker, resolver, runtime adapter and legacy lifecycle tests |
| E-02 | New durable capability in a disposable project with no index/config | Actual OMP session/dispatch identities, user pilot and plan approval, pinned auto policy, plan/intent, preparation/PRE/implementer/tester results, index and first capability doc, accepted review/completion |
| E-03 | Second workflow extends the same capability | Actual resolver selection, delivered reference, agent read report and tool/session evidence where available, code verification; no duplicate capability |
| E-04 | Legacy-only bug fix, mechanical/no-capture, invalid mapping, scope revision, staged pending, post-review drift | Actual outcome, blocker or re-review route; no empty index, no mandatory legacy survey; never bypass failed v2 checks |
| E-05 | Compatibility and release | Independent gates, advisor reconciliation, byte assurance (where used), existing testing workflow, scope and permission boundaries, runtime overhead, supported runner evidence |

## Pilot execution

Use a newly created delivery workflow, not a resumed v1 instance. Ask the user to explicitly enroll that run in the knowledge-v2 pilot; follow [runtime pilot contract](./contracts/RUNTIME_CONTRACT.md#project-knowledge-v2-runtime-pilot). In an isolated project, request a small new durable feature with a concrete test, then a second task modifying it. Keep normal user approvals and role boundaries. Repeat the negative and legacy cases without changing unrelated files. Collect original evidence from the actual runtime; do not construct synthetic agent/session receipts for release certification.

Record per scenario: harness commit and installed runtime version, project fixture identity, workflow IDs, actual dispatch/session IDs, gate commands/outcomes, relevant paths, approval refs, accepted review cycle, final report, selected vs actually reported reads, gaps, and observed elapsed time/context overhead. A selection alone does not establish consumption. If a runtime/tool adapter cannot carry a required gate or reference, mark that scenario blocked; do not relax enforcement. Use actual source verification and tests as normal.

## Adoption and migration

Existing workflow definition v5 and runtime schema v1 remain unchanged for this additive opt-in pilot. Missing enrollment continues v1. Enrolled runs cannot switch back to v1 on failure. No automatic migration, no repository-wide scan/backfill, no new role or state.

Default production activation (including projects with no existing index) is a separate release decision after actual installed-runtime evidence is reviewed. At that point update all affected shared workflow definition/version checks coherently, explicitly migrate or finish in-flight v1 instances, and preserve approval/history/baseline evidence. Do not invent PRE or knowledge receipts for historical runs. If certification fails, leave default routing unchanged, repair the pilot, and rerun affected smoke cases.

No installed-runtime evidence is supplied by the implementation batches. CI fixtures and simulated approval/read reports prove deterministic plumbing only.

## Batch F optional optimization

F-01 scoped audit and F-02 exact-scope freshness are manual/read-only diagnostics. They do not change pilot enrollment or release criteria. Review the actual pilot traces before considering F-03 semantic capability resolution. Measure unresolved exact paths/IDs, whether ordinary exploration identified an existing capability, incremental useful selections, false matches, latency, context bytes and provider cost. Do not call a decision model merely because a path is unmapped (it may be a new capability or legacy deferral). No live evidence in this release establishes incremental benefit. F-03 remains deferred; a future bounded, opt-in shadow evaluation must use verified candidate IDs, abstention, frozen evidence and baseline-preserving behavior, with separate user approval before any Jev/provider call. Never let semantic suggestions modify the registry, waive capture, or satisfy approval/enforcement guards.

## Batch G enforcement hardening

New v2 pilots use the metadata-aware sparse baseline and explicit revision lineage. Existing v1 behavior is unchanged. Pre-G nonterminal pilots must finish with their pinned harness or restart; never fabricate historical baseline/lineage data. Verify mode-only mutation, hidden index flags, pre-existing deletion, registry extension after an accepted result, explicit rationale promotion, revision rollback, and pending writer deadlines in CI. Batch H adds the serialized native subpilot and conditional context binding; actual runtime certification remains outstanding. Default activation is still withheld.

## Batch H runtime assurance

Verify the serialized OMP native subpilot with real main/child session binding, task IDs, native lifecycle, separate baselines, pending deadline, review readiness and completion. Fixture tests are not installed OMP certification. Existing advisor checkpoint must be independently approved; no implicit routing change. Unsupported parallel/nested tasks and absent lifecycle events block this subpilot. Validate byte-assured context against the actual native task prompt where available; do not claim provider delivery or read proof. Verify conservative mutation epoch invalidation and PRE production-only size calculation. The adapter reuses the already loaded intent and avoids duplicate comparison for identical baseline refs; historical receipt walks and full aggregate comparison remain for integrity. Measure cost before attempting more aggressive caching in Batch I. Default activation is withheld.


## Batch I — final release acceptance

Use [the installed-runtime runbook](./KNOWLEDGE_V2_SMOKE.md) to collect real evidence on the exact candidate revision. The multi-dispatch regression exercises separate pre-mutation baselines, PRE pending, writer deadline, final testing, failed mutating return, remediation/retest, a fresh review cycle and tampered historical evidence. The cross-workflow regression now completes an enhancement using the same capability without changing its index row. These are simulated journal/approval fixtures, not installed-runtime certification.

| Gate | Acceptance |
|---|---|
| I-01 | Full CI on the candidate revision, including multi-dispatch and actual second-workflow enhancement fixtures |
| I-02 | Real installed OMP native greenfield run, first index/doc and accepted native completion |
| I-03 | Real second workflow, delivered/reported knowledge use with source verification and unchanged capability identity |
| I-04 | Real legacy and negative revision/remediation cases, independent approval/test/review guards intact |
| I-05 | Measured baseline vs native-pilot overhead, including checkpoint counts, context bytes and failures |
| I-06 | Explicit reviewed release decision on exact certified runner/version/revision and migration scope |

I-02 through I-05 remain unverified until actual evidence is collected. Green CI alone cannot satisfy them. I-06 is a separate adoption decision, not implied by merging Batch I or by the pilot policy being auto. Native mode currently requires independently approved advisor checkpoint enrollment and serialized tasks; other runners and parallel/nested dispatch are not certified by an OMP-only smoke. Do not change the default for uncertified runners or silently migrate existing state. F-03 remains deferred.


## Default v6 candidate — implementation status and release hold

This section is a release record, not an active orchestration contract. The F04 candidate implements definition **6**, runtime schema 1, default core for new delivery and excluded standalone code review; the pinned F03 baseline remains definition 5. Earlier batch entries and blocker registers record historical findings, not independent authority to run a workflow. Native v6 execution remains refused. Do not infer production release approval or installed certification from CI or a merged prerequisite PR.

### Durable target decisions (not active instructions)

The frozen design and implementation history are retained in [PR #62](https://github.com/chiendao1808/self_agents/pull/62), [#63](https://github.com/chiendao1808/self_agents/pull/63), [#64](https://github.com/chiendao1808/self_agents/pull/64), [#65](https://github.com/chiendao1808/self_agents/pull/65), [#66](https://github.com/chiendao1808/self_agents/pull/66), and [#67](https://github.com/chiendao1808/self_agents/pull/67). The full frozen specification is also retained at the [pre-consolidation baseline](https://github.com/chiendao1808/self_agents/blob/b7bae022dd2deacab1f17122b0bd46663e6c5dab/.agents/orchestration/KNOWLEDGE_V2_ACTIVATION_DESIGN.md). The design remains a target and must be reconciled with code before activation.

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

Target version switch is atomic across all four workflow definitions and live/persisted consumers; only feature, bug and quick delivery enroll. Historical terminals remain readable without replay; active old runs finish on pinned harness or separately approved migration/restart. No silent downgrade. Rollback preserves domain documents, registry and in-flight evidence. Existing approval, PRE, test, result, review, advisor and permission guards remain independent.

### Staged implementation inventory

| Batch | Retained implementation | Limitation |
|---|---|---|
| B01 | Canonical UTF-8/LF policy snapshot, raw SHA-256, immutable hard-link publication, stale-state check, atomic replacement; partial publication retry only with identical bytes | Ignored runtime prerequisite, cooperating writer, crash-retained lock, unsupported hard link and cross-platform durability remain explicit constraints; no empty registry |
| B02 | Exact scope and tracked control content/mode/index pinning, canonical ignored untracked own runtime evidence, raw schedule hash and ordered dispatch IDs, original aggregate baseline, strict receipt pairing | Strict candidate blocks staged changes and gitlinks; sparse checkout blocks v2 comparisons; dirty unstaged supported. No broad directory exemption or verification/domain/policy exemption; .agents tracked planning controls restricted to .agents/plans. Actual role/order/deadline must be proved |
| B03 | Core prepare/arm/resolve/commit, reviewer readiness/cycle, result-contract/v1 identity, immutable boundary_history resolution pointers | No-start and failed reviewer recovery, full history checks and global serialization incomplete. Ordinary success is distinct from accepted delta. No synthetic result/no-dispatch success |
| B04 | Combined semantic/scope plan receipt, checked intent binding and per-state CAS publication | Cooperating lock covers state update only, not child lifetime. Supplied-plan, direct revision, contained remediation, optional selection and live workflow wiring incomplete |
| B05 | Separate proposed native and advisor approval references; canonical knowledge-native.json and advisor-concerns.json, existing advisor extension registration, fail-closed native v6 | Approval provenance and actual native execution/terminal behavior incomplete; no automatic journal or advisor opt-in; no takeover of core evidence |

Policy target: absent/auto enables conditional approved capture, disabled skips registry inspection, missing opt_in remains inactive until explicit approved initialization. Invalid config/unsafe enabled registry blocks; inactive capture never waives ordinary scope/Git checks. Selection is bounded and optional, not authority; source verification remains required. No semantic/Jev expansion, backfill, speculative caching, new roles or new states.

### Unresolved release blockers

These are open engineering obligations, not accepted risks. B06 reconciliation preserves them rather than closing them by documentation cleanup.

| ID | Gate | Required evidence or remediation |
|---|---|---|
| CR-B01-01–03 | Core | Verify ignored/untracked runtime publication, hard-link and atomic durability on supported platforms, actual stale-writer contract; retain crash diagnostics |
| CR-B01-04 / CR-B03-05 | Core | Full historical v6 immutable lineage and terminal verification, retention/pruning regression without live Git replay |
| CR-B01-05 / CR-B04-03 | Core | Atomic version/template switch and audit all consumers; mandatory default enrollment and no fallback |
| CR-B02-03 / CR-B04-01 | Core | Actual semantic check and approval provenance binding, ordinary transitions for all three routes including supplied/revised plans, PRE and contained remediation |
| CR-B02-04–05 | Core | Verify writer role, actual ordered dispatches, deadline/retry identities and strict Git before every capture |
| CR-B02-06 / CR-B03-02 | Core | Retain rejected diagnostics; verified no-start and failed reviewer recovery; original-state BLOCKED routing, no blind redispatch |
| CR-B03-01 | Core | Integrate CAS publication before every real dispatch and on reconciliation/terminal transition; protect stale state across all cooperating writers |
| CR-B03-03 | Core | Shared-worktree ownership across workflow instances and child lifetimes; serialize potentially interfering support writes |
| CR-B03-04 | Core | Actual ordinary failure/return acceptance, role scope and bounded recovery/revision; no accepted knowledge receipt substitutes for ordinary success |
| CR-B03-06 / CR-B04-02 | Core | Positive CLI and actual installed workflow tests, optional context selection delivery/fallback and overhead |
| CR-B05-01–03 (remaining native work) | Native | Actual independent approval provenance, unbound-session handling, native lifecycle and terminal verification, positive installed certification |

Core and native release decisions are independent; native remains withheld if not certified. Core blockers must be resolved before a default version switch. No risk acceptance has been recorded. A future activation change must update existing canonical contracts and state models in the same coherent change as the version switch, rather than introducing parallel instructions.

### B07 acceptance and documentation hygiene (KLV2-701–706)

Run full CI on the exact candidate SHA and review the complete V01–V35 matrix from the frozen design. Collect actual installed core evidence for all three delivery routes, first index/doc and second-workflow enhancement, no-capture, failure/recovery, revision, review invalidation, and measured overhead. Native certification is separate. See the installed runbook below. Record PASS/FAIL/BLOCKED/NOT RUN per scenario with original evidence references; absent evidence is not a pass.

KLV2-706: verify no temporary batch notes or intermediate activation ADR remain in active orchestration, no dangling references or conflicting instructions, all canonical contracts match actual behavior, no unnecessary mandatory context, all unresolved concerns resolved or explicitly accepted where safe, and documentation/contract CI passes. Implementation history belongs in PRs. This gate does not permit activation with unresolved correctness blockers.

Current consolidated status: B00–B05 merged; B03–B05 partial staged implementation. B06 is cleanup, not runtime remediation. B07 release decision is withheld pending the blockers above and installed evidence. Roadmap remains eight batches, 39 tasks; KLV2-605–608 cover inventory, consolidation, concern reconciliation and cleanup. No installed certification is claimed.


### B07 verification record — release withheld

Baseline after B06: 977bbfdd803de5f638d5e05819d555d1e4cc553c; PR #68 CI run 552 succeeded. Candidate B07 hardens staged initial aggregate baseline freshness, ordinary approval shape/status, immutable mutation resolution linkage and rejects irrelevant legacy flags on staged operations. Adds real temporary-Git planning/intent/CAS integration fixtures for all three delivery workflow names. These fixtures are not actual dispatch, recovery or installed OMP verification. Candidate CI must be checked against its own final SHA.

| Task | Verdict |
|---|---|
| KLV2-701 | Baseline CI PASS; candidate CI pending; full acceptance matrix not verified |
| KLV2-702 | BLOCKED: default routing not activated, installed core runs unavailable |
| KLV2-703 | BLOCKED: recovery, global serialization, historical and native assurance incomplete |
| KLV2-704 | NOT RUN: no comparable installed traces; no invented measurements |
| KLV2-705 | WITHHELD: no activation/release approval or safe version switch |
| KLV2-706 | Structural hygiene implemented; candidate CI and semantic audit pending; unresolved correctness blockers prevent final gate pass |

Remaining blocker register above remains authoritative. No automatic activation, migration, native certification or risk acceptance. Further engineering remediation is required before closing the original activation objective.


### Remediation phase — R01 core enforcement

B07 merged baseline 194f0f1f484f6c4a5dc8f83a6b4bb8a09d8ad1b6; CI #555 passed. R01 adds a durable, ignored/untracked per-worktree lease for cooperating staged CAS arm/commit operations, shared across workflow IDs and held through child lifetime until resolution publication. Failed/uncertain publication retains the lease; no timeout or stealing. This does not intercept arbitrary writes, legacy/native runners, or unintegrated support dispatches. Binding checks lease absence but is not a worktree-wide transactional reservation. Recovery of crash-retained leases is deferred to R02. Actual return resolution now requires a unique ordinary result-contract/v1 index entry and hash-pinned checker acceptance matching recomputation; unverified ordinary boundaries/events retain outstanding state. This is local evidence integrity, not proof of actual runner execution or ordinary transition acceptance. Existing staged receipts missing new acceptance linkage are not migrated. No live routing or version bump. Regression fixtures exercise real Git lease exclusion, owner mismatch, failed resolution retention, and ordinary index mismatch; installed evidence and full workflow integration remain open. CR-B03-01/03/04 partially addressed, not closed. R02 recovery/history, R03 default activation, R04 acceptance, and independent R05 native assurance remain. No new temporary documentation.


### R02 recovery and historical integrity

R01 merged baseline 3dcf440991e4bbe273a8e52a1162df25467f92bf; CI #558 passed. R02 stages explicit no-start declaration checks (exact original boundary, owner, no indexed return, unchanged baseline/readiness), no synthetic mutation receipt, CAS publication and lease release; already committed matching latest resolution can release a retained lease under the existing state lock. Unknown execution and interrupted arm without committed resolution remain blocked. The no-start declaration is a cooperating owner assertion, not authenticated runner proof; actual provenance and interrupted-arm recovery must be wired before activation. Verified ordinary reviewer blocked events retain failure resolution rather than an accepted review. Historical core audit reads hash-pinned resolution and intent lineage without current Git checks; it is not full semantic historical validation, does not enable normal v6 verification, and lacks full pruning/terminal coverage. Slot reservation and bypass-proof retry accounting remain open. New CLI core-history/core-no-start and publication no-start/recover-lease are staged only. No version switch, no native certification, no new temporary note. Candidate CI and installed tests pending.


### R03 candidate routing integration

Baseline 9cc299996a512c5ee3bc0669ff8f3cafef9446c9; R02 CI #562 passed. R03 adds checked bootstrap publication at the executable adapter, durable one-time pre-spawn dispatch claim under the existing state CAS/worktree lease, actual return and history claim linkage, completion receipt pinning, and optional selection binding to the pinned policy/intent with conservative epoch invalidation during outstanding work. A claim records attempted dispatch, not proof of child start; claimed no-start remains blocked absent authenticated evidence. Completion publication pins the receipt only; ordinary terminal transition remains separate. These entry points are staged, not automatically invoked by the installed orchestrator or OMP task hook. No version/template switch, native certification, historical validator activation or active-contract changes. Remaining blockers include mandatory actual routing, retry reservation, interrupted arm/claimed recovery, independent transition and terminal atomicity, support dispatch exclusion and installed validation. This batch is partial, not default activation approval. No temporary note.


R03 follow-up in the same PR: existing OMP advisor extension invokes an independent core task admission guard before advisor-ledger lookup. A present staged worktree lease requires exactly one main task with the matching role and exact line `KNOWLEDGE_CORE_BOUNDARY <dispatch_id> <boundary-sha256>`; the hook publishes the existing claim by CAS before permitting the call, verifies persisted claim, and blocks other/nested task calls while leased. No lease and no explicit marker preserves legacy/DIRECT behavior. No advisor opt-in or native journal is required. This is a conservative lease-scoped hook, not a session-to-workflow authenticated binding, full support-write interception, or child lifecycle attestation; other hook refusals after claim remain uncertain and fail closed. Slot identity now derives from persisted stage entry, preserving self-loop/BLOCKED resume and requiring a new approved intent or genuine new stage entry for a new slot; ordered earlier dispatches cannot run backwards. A rejected arm before publication releases its own lease only if the original state is unchanged; process death still requires explicit recovery. Candidate fixtures cover hook admission/replay/refusal and slot identity; no installed runner or full workflow success proof. Active definition stays 5. Remaining release blockers are not closed.

The R03 candidate integration test now exercises a real temporary Git feature mutation from checked intent through arm, CLI claim, ordinary result-contract checker, indexed acceptance and CAS resolution. It uses a synthetic child result, not an installed agent. Derived slot/attempt are returned by prepare; caller may omit them or supply exact matches. Other delivery names retain checked-intent fixtures.


### R04 acceptance record — release still withheld

R03 PR #72 merged at c6e530a84808c9da095aee8076a91c5887bb48f5; final PR head 1a9af7f18c184b88322c9da4967eb62ee796aef6, CI #569 (45562384588) succeeded. The job confirms the staged candidate integration, OMP task hook fixture, recovery, scope, bootstrap, delivery, pruning, documentation and ordinary contract suites; it is not installed OMP evidence. R04 extends the real-Git ordinary-checker mutation fixture to all three delivery names, including the bug fix event, and audits deferred fixture history without Git metadata. The terminal fixture is not an authorized ordinary transition or completed workflow. R04 corrects residue overriding the reachable keep set; candidate v6 terminal pruning requires a valid structural historical audit, matching terminal state/status, no lease/publication lock, and safe scope paths. It retains all non-residue candidate evidence, including unlinked diagnostics, and only prunes unreferenced residue. This conservative retention choice is not final certified pruning policy. Tests exercise hash tampering, refusal before deletion, retained diagnostics and referenced residue. Candidate CI pending.

| Acceptance scenario | Installed verdict | Evidence/remaining prerequisite |
|---|---|---|
| C-01 feature greenfield | BLOCKED | Only inactive-policy fixture; actual default bootstrap/routing and capture not active |
| C-02 bug enhancement | BLOCKED | Mutation fixture does not demonstrate actual existing capability enhancement |
| C-03 quick no-capture | BLOCKED | Inactive-policy fixture only; real ordinary route/PRE/testing/review unavailable |
| C-04 revision/remediation | BLOCKED | Mandatory actual orchestration, approval provenance and review transitions incomplete |
| C-05 recovery/serialization | BLOCKED | Actual child identity, no-start proof and interrupted-arm/claimed recovery incomplete |
| C-06 history/retention | BLOCKED | Structural deferred fixture and conservative retention only; normal terminal validator still rejects v6 |
| C-07 context/overhead | NOT RUN | No matched installed v1/v2 runs or trace measurements |

All C-series installed cases are unexecuted; no performance figures or release approval inferred from fixture CI. Native I-series remains independent and unexecuted. Core blockers above remain open; active definition is 5. A safe coherent activation and installed evidence are prerequisites to reconsidering release. Do not close R03/R04 acceptance solely by merging this PR.


### R05 native assurance — independent pilot hardening

R04 PR #73 merged at 984f5cd019e43256f60107f7dfdd6f2ac1f8c348; final head cba50e36209b2ebe97f3116d0750e16e72a8d951, CI #574 succeeded. R05 hardens the existing explicit native pilot: arm pins worktree/state/intent, refuses duplicate pending arms, rechecks main-session binding at dispatch, and refuses known armed-session binding loss without guessing DIRECT sessions. Lifecycle callbacks require matching persisted advisor inventory dispatch ID, child ID/role/session path/status and no related inventory gap before updating the native journal. Journal writes use exclusive per-journal lock and expected raw SHA compare-and-replace, fsync file bytes, no automatic lock stealing. v6 native enrollment rejects active core dispatch claims in both classifiers. Tests exercise actual local inventory registration, uncorroborated/wrong child callbacks, conflict/lock retention, an intervening journal write, stale arm and known outstanding binding loss; no installed runner evidence. Native v6 remains explicitly staged and refused; opaque approval references still do not establish authenticated user approval provenance. Unbound sessions without prior explicit arm are not inferred; warm/revived child session-level status ambiguity remains fail-closed. No provider attestation, cross-platform crash durability, global native worktree serialization or installed certification claimed. Core activation/release remain withheld; no version, role, advisor mode or permission change. Existing CI suite reused; no temporary note.


### F01 ordinary result coverage
Baseline 70e10a29be734d91c2d87d121cc726920226bb4e; R05 CI #578 passed. Add four explicit delivery-stage result variants under the existing envelope/registry/checker; keep v5 declaration policy unchanged. Core admission rejects unregistered rows before arm; core success cannot contradict compile evidence or blocking gaps; stage projections bind current report refs and tester cycle token. Actual checker tests and real temporary-Git candidate fixture cover verified failure and success for all six core stages (synthetic child and stage entries, not actual ordinary transition authority or installed OMP). New result projections are not independent verification of canonical reports or approval/transition predicates; those remain F02/F03. Candidate CI pending; definition 5 and release hold unchanged. No temporary note.


### F02 mandatory lifecycle enforcement — candidate work in progress

F01 PR #75 merged at 3579b01913705ea1a5c5864bf1da4f42b5f6e209; CI #582 passed. F02 adds independent explicit OMP `knowledge_core_bind` (actual main session file identity, canonical Git worktree and ignored durable binding, checked pristine bootstrap before bind). The guard refuses unbound valid live v6 candidate records and leases without guessing an owner; bound core stages cannot omit arm/marker, other sessions cannot claim the lease, and legacy/DIRECT with no candidate remains unchanged. One worktree/one bound session; support restricted to current role, post-intent explorer writes refused pending isolation. No implicit unbind/reassignment; restart with same real session identity reads retained binding. Malformed unbound runtime records cannot be classified. This is OMP task admission, not arbitrary write or independent runner interception. Bootstrap, core publication and tester stage open/close share the core-update lock and raw-state CAS, retaining original ordinary validation. Normal v6 tester validation remains staged/refused; no actual atomic terminal transition or mandatory approval routing claimed. Existing v5 tester writers now refuse stale state. F02 remains draft until ordinary state transition authority and full integration are addressed. No definition switch, no native/advisor enrollment change, no temporary notes. Candidate CI pending.

F02 follow-up: explicit staged candidate validator (normal v6 validation still refused), tester open/close opt-in with core context and lease checks, phase-correct canonical report hash pinned on close, explicit same-owner terminal binding release after historical audit under shared state lock. Structural validation and token delivery do not independently establish all ordinary guard predicates. Candidate tests pending.

F02 follow-up: transition-publish uses authoritative Markdown topology, explicit orchestrator ordinary decision and actual resolved stage evidence; candidate schema/knowledge validation before and after under shared CAS. Completion verifies final selected cases and current accepted reviewer, then publishes completion pointer and terminal fields together. This does not authenticate ordinary semantic decisions or arbitrary direct writes. Actual OMP admission requires decision lineage for core stages. Full positive lifecycle tests and remaining compatibility review pending.

F02 positive fixture reuses the real Git F01 setup, uses actual tester_stage open/close in PRE/final TESTING, and exercises approved/no-preparation → PRE → implementation → TESTING → CODE_REVIEW → atomic COMPLETED using authoritative transition rows. Child results and ordinary semantic decisions remain fixtures. Read-only support is restricted to the existing enforced thinker/uiux_designer roles outside leases; delegated writer admission remains blocked. No installed run claimed.

F02 adds ordinary-publish for guarded same-state evidence updates and blocks native OMP write/edit of bound runtime/binding/lease/lock; actual tester admission requires current stage-open envelope/token. This is not universal filesystem interception or delegated-writer authorization. Candidate integration tests include same-state update and rejected state substitution. Await exact-head CI; draft hold remains until review of executable guards and remaining issues.

F02 CR07–09 follow-up: completed-review cycle advances in review CAS; verified structured return matches current report, and ordinary publication cannot mutate review_cycle. Explicit fresh advisor opt-in may coexist with bootstrap. Tester execution plan pinned at open, checked through arm/claim/resolution and transition/completion; PRE canonical report and manifest coverage, final selected cases and reference consistency checked. Stage-specific approval mapping, production failure source and test-only remediation source handled; resume requires recorded target. Existing semantic approval/freshness and actual native checkpoint provenance remain separate. Fixtures extended; final CI pending. No version switch.

F02 CR10 follow-up reuses nested-delegation guard with actual started main-child correlation, pinned parent claim/lease, exact parent scope containment and existing worker admission/tool checks; supports read-only nested delegation, planner isolated ignored support writes and parent-owned implementer worker writes. Late/missing/foreign lifecycle is fail-closed; retained parent marker is a recovery blocker. Route updates preserve initial approval when entering REMEDIATION_APPROVAL, use canonical resume_target, enforce blocker presence and increment final testing cycle with existing limit. New tests exercise lifecycle correlation and scope containment. Installed compatibility still unverified.

F02 follow-up validates approval preparation routing and current manifest/compile references, refuses a retained live-parent marker before core publication/transition/pruning, and reuses advisor check before completed review transitions (allow unresolved material concerns only on findings routes). Real Git candidate fixture now includes preparation-required path; independent advisor bootstrap fixture verifies opt-in preservation without ledger creation. Full revision/remediation/resume and installed native evidence remain distinct from fixture results.

F02 added positive real-Git fixtures for both production remediation and test-only review findings followed by final TESTING/re-review/atomic completion, plus negative plan mutation before arm and reviewer projection mismatch. Preparation-required route also verifies target and compile identities. Candidate-only semantic guard decisions are fixtures, not installed agent provenance. Exact-head verification remains required.

F02 delegated worker lifetime follow-up: one exclusive writer reservation at existing nested spawn admission; worker tool calls require matching reservation and live parent; matching terminal event releases, foreign events cannot. Core arm/resolution/transition/pruning/release refuse retained parent or writer marker. New fixture covers wrong/duplicate reservation and terminal correlation; no installed lifecycle claim.

F02 CR11–15 targeted follow-up: advisor-only findings routing checks fresh checkpoint outstanding IDs and immutable decision evidence without rewriting reviewer return; native-completed blocked reviewer can acknowledge advisor marker with failed resolution and matching report. Core precheck is read-only until advisor admission/inventory succeeded. While delegated production writer reserved all other sessions limited to explicit read-only tools. Stage dependencies pinned and checked at ordinary transition/completion; PRE not_executed requires reason. Review/test cycle limits protected, bug/quick lifecycle and targeted negative fixtures added. Exact-head CI pending; revision/rebind, resume and installed advisor collection remain unverified. No active definition switch.

F02 targeted regressions now cover actual extension rejection of a pending advisor reviewer before claim/evidence writes, mocked external checkpoint verdict with real advisor-only core routing/negative stale check, blocked reviewer marker classification, review budget and PRE/preparation dependent-byte substitution. Mocked verdict does not certify actual collection or installed lifecycle. Revision/rebind and full scope-expanding approval routes remain unverified.

F02 further route fixtures exercise blocked implementation/resume with original slot retry, direct PRE revision and rebind preserving original aggregate baseline, and scope-expanding remediation approval/rebind with a new production path. Exact-head CI required; ordinary user decisions remain synthetic. Malformed writer reservation is fail-closed. No F03 recovery or installed certification claimed.

CI #611 failed only the direct PRE revision/rebind fixture: comparing the entire tracked control record forced a new approval even on plan-content-only revision. Fix: narrowly allow same-approval plan content digest change only through staged activation with exact ordinary PRE revision decision, actual reconciled PRE return, unchanged control identity/scope/schedule, no preparation or supersession, and unchanged knowledge declaration. Bind pins decision/current intent/entry until matching `plan_revision_ready` transition. Added negative missing/stale/mismatched decision and control-identity checks; no changes to existing standalone approval enforcement. Exact replacement CI pending.

F03 initial implementation: independent immutable native admission/start/terminal receipts, live bound resolution correlation, explicit recovery classification and zero-delta interrupted closure with no fabricated ordinary return; historical exact predecessor result and retry slot validation, normal terminal validator integration. Fixtures for wrong/absent lifecycle and modified historical chain. Remaining F03 work: authenticated no-start and retained parent/writer/session/lock recovery, durable rejection diagnostics, approval/schedule provenance, full historical semantic/retention matrix and installed evidence. Draft acceptance hold; exact-head CI pending. Active v5 unchanged.

F03 follow-up: canonical global binding storage verified independently of workflow-scoped refs, durable observed lifecycle-rejection diagnostics, exact terminal-backed retained-parent cleanup under shared state lock (no lease release), real-Git interrupted fixture with active binding, unknown/admitted/started refusal, parent cleanup, delta refusal, interrupted CAS, bounded retry and historical tamper rejection after Git removal. Still no authenticated no-start after claim or arbitrary orphan-lock/binding transfer; no installed claim. Exact-head CI pending.

F03 historical follow-up: compare retained dispatch and ordinary acceptance identities, role/scope/approval, indexed return, phase/result/predecessor receipts, pending deadline and current review/completion lineage without Git replay. Negative rehashed semantic acceptance substitution fixture. Exact-head CI pending; full provenance, schedule graph and recovery closure remain open.


F03 recovery follow-up: cooperating synchronous admission veto after durable claim supplies positive no-start evidence; absent callbacks remain unknown. Writer terminal evidence precedes reservation cleanup; explicit exact retained-writer recovery requires terminal parent and matching reservation/terminal. Publication failure observations are retained without granting authority. Dispatch boundaries now retain role-specific approval snapshot and history prefix length; historical audit derives the logical slot and checks stage ordering and approved schedule. These are staged cooperative records, not user/runner cryptographic authentication. Remaining acceptance hold: complete per-intent approval/revision provenance, unknown/partial mutation closure beyond verified baseline restoration, orphan lock/session recovery, extended negative/retention matrix and exact-head CI. No activation or installed certification.


F03 remaining recovery candidate: immutable per-intent role-specific approval snapshots, checked-plan and direct-revision decision history, derived logical slots and native owner binding; explicit captured partial-mutation recovery requires terminal failed/aborted child, no indexed return/live delegation, retained before-restoration byte/mode snapshot and exact original baseline restoration before interrupted CAS. Staged v6 publishers hold a stable OS advisory guard plus a structured no-clobber publication record; explicit recover-lock may clear only the exact abandoned cooperating publication record, never claim or lease. A separate unpublished-arm recovery validates recovered pre-CAS arm evidence and recomputes original boundary under the guard. Verified terminal binding recovery uses the same publication protocol and does not transfer live ownership. Legacy/unattributable locks, genuinely unknown execution and live foreign binding without trustworthy cessation evidence remain blocked. Full exact-head CI and installed assurance remain acceptance gates. F04/F05 not activated.


F03 final hardening preview: immutable stage artifact bytes, ordinary transition provenance, exact same-session callback reconstruction, terminal-without-return interrupted closure, explicit recovery BLOCKED routing, publisher diagnostics and guarded retention, Windows regression job. Unknown execution with no positive cessation evidence remains blocked by the frozen recovery design. A lost live owner can be resumed only as the original session, or after verified recovery follow the existing ordinary BLOCKED/cancellation path and recover the terminal binding; live cross-session transfer and installed runner cessation attestation are not implemented. Exact-head Linux/Windows CI and final review required; no F04/F05 activation.


F03 independent owner recovery follow-up: opt-in public key pin at original OMP bind, one-time authority enrollment before first transition/intent, signed external retirement observation with exact state/claim/native prefix/marker/delta/history evidence, restored baseline or unchanged reviewer readiness, atomic interrupted resolution and effective owner epoch, exact post-CAS control cleanup/retry, historic signature and ownership lineage checks. The original binding is retained as the authority anchor until terminal cleanup; retired main native task/mutation admission is refused. This does not implement the external supervisor's actual cessation verification or provision production keys; independent authority must be supplied and remain outside the agent. Unprovisioned workflow, contradictory evidence, unresolved advisor ownership and absent cessation confirmation fail closed. Regression fixtures use ephemeral test keys only. Exact-head CI and final review required; no F04/F05 activation.

Final review hardening: preserve exact original binding and signed pre-retirement state bytes under content-addressed owner evidence; verify authority pin, prior transfer/resolution prefixes, intent, claim and history from the retained snapshots after terminal binding cleanup. Negative regressions cover corruption of the original binding and both active/idle pre-retirement state snapshots.

### F04 activation preparation — shared lifecycle routing (draft)

F03 PR #77 merged at `91c3c81815ee62389ee1b880f8f729561f6a7232`; squashed head `736aad51d518feff47e78eca71c3c77ade6d534e`, CI #650 passed. F04 initial increments centralize structured lifecycle classification and phase routing in the existing workflow definition module. Default core, legacy/pilot, excluded and separate uncertified native enrollment cannot substitute for one another. The normal validator and tester open/close reuse the core reader when the shared definition is switched; normal live core verification requires the durable binding, and the explicit candidate flag cannot bypass that requirement after the switch. Bootstrap and exact terminal recovery controls remain separate. Staged explicit fixture APIs still refuse ordinary v6 resume under definition 5. Historical core verification is read-only and legacy active records are refused once the shared version becomes 6. Regression matrix covers the pre/post-switch selector, missing/contradictory identity, excluded code review, no legacy checkpoint fallback, and binding refusal. These increments deliberately do not change the active version or templates. The final F04 candidate still requires coherent version/template/consumer and canonical instruction updates, migration/rollback review, full regression and independent F05 installed acceptance before default release. No automatic migration, native certification, risk acceptance, new roles or states.

### F04 coherent definition switch — implementation candidate

The F04 branch aligns all four authoritative Markdown headers/templates with the shared definition 6 constant; only the three delivery templates contain the exact default core placeholder. The normal persisted validator, ordinary tester open/close, phase router and OMP core hook enforce bootstrap and binding, no legacy fallback, current scope/intent, preapproval plan-check identity and immutable ordinary transition publication. The historical verifier reads retained v5 v1/pilot/native and v6 evidence without Git replay. Nonterminal v5 records require the pinned old harness or a separately approved restart/migration; no automated migration or receipt reconstruction. Native v6 remains fail-closed, advisor opt-in and role/routing/topology unchanged.

Verification lanes: the active candidate CI uses unmodified v6 source/templates, including fresh bootstrap and synthetic bound real-Git lifecycle cases for feature, bug and quick-update, ordinary tester CLI, and historical version separation. The existing legacy fixture suites are executed in a distinct disposable checkout with the current implementation except the definition selector fixed at 5 and exact pinned F03 version-specific contracts/templates. This is compatibility fixture coverage, not active-v6 coverage or permission to resume v5 on the released harness. Windows publication/hook fixtures remain separate. All final exact-head jobs and final source review are required. No F05 C-series actual installed run, supervisor verification, native certification, measured overhead, or release risk acceptance is claimed.

### F04 implementation closure additions (pre-review)

The active-definition lane covers the supplied-plan review route, direct PRE revision and expanded-scope remediation, plus enabled automatic policy with greenfield index/doc capture and enabled mechanical no-capture. These are real-Git/ordinary-checker fixtures with synthetic native runner receipts, not actual installed execution. The exact preapproval receipt is checked at intent binding as well as transition publication; stale v5 tester entry is refused before generating any stage evidence. Routing unit tests execute in both lanes with explicit selector modes. Earlier R04 C-series blocker table describes that historical batch, not the current implementation status: all seven installed scenarios remain NOT RUN and require F05 on the exact reviewed candidate. Native v6 certification, independent supervisor and advisor recovery limitations remain separate. No final review, squash, merge, or risk acceptance is implied by this increment.


### F04 merge closure and F05 setup (in progress)

F04 PR #78 merged at `801524ce96a6de586a74642ae7e29baea8a3b53d`; reviewed squashed head `33b474b895848d4519ccadb46c718e02d390845f` had six successful push/PR checks (runs [45745743326](https://github.com/chiendao1808/self_agents/actions/runs/45745743326) and [45745747704](https://github.com/chiendao1808/self_agents/actions/runs/45745747704)). The merged and reviewed tree is identical (`4d264695f658142cea798028c87d2365b109a9b9`). FR-F04-01–04 closed by exact-head CI and source review. This closes F04 implementation, not production certification.

F05 adds only setup/evidence tooling and the installed runbook, not a new lifecycle, provider, role, state or approval rule. The exact pinned F03/v5 and F04/v6 disposable fixtures use the same minimal Python seed; the helper never executes agents or emits a PASS verdict. Linux/Windows CI exercises tooling and pinned checkout, not installed OMP. S0 actual runtime remains BLOCKED in the available execution environment (OMP executable absent; actual installed operator runtime not inspected); setup and operator-side preflight are documented in [SMOKE §7](./KNOWLEDGE_V2_SMOKE.md#7-default-core-installed-acceptance-f05-not-run). C-01–C-07 remain NOT RUN. No production activation, native certification, external supervisor evidence, measured overhead or risk acceptance. Keep the production harness pinned to F03 for new runs until explicit release approval; complete existing workflows on their own pinned harness.

### F05 S5 — installed acceptance and release decision (preparation complete; evidence pending)

This is the current C-series decision record, not a new runtime contract. The exact candidate remains F04 merge `801524ce96a6de586a74642ae7e29baea8a3b53d` (tree `4d264695f658142cea798028c87d2365b109a9b9`); the production hold/comparison pin is F03 `91c3c81815ee62389ee1b880f8f729561f6a7232` (tree `270d783b7393a7b5418f66b24d3e07ec319fa8ac`). F05 PR #79 is tooling and documentation only. Exact pre-S5 head `2d917c11a7205d719b5173897fc9c14eec2d7180` passed [CI #704](https://github.com/chiendao1808/self_agents/actions/runs/45753229681); replacement-head CI and final independent review are still required. The available environment has no installed OMP/operator provider setup; real S0 is BLOCKED. S1–S4 execution cards and S5 acceptance framework are ready; zero installed scenarios are certified. No release or early-risk approval has been given.

#### Current acceptance ledger

Use [SMOKE §7](./KNOWLEDGE_V2_SMOKE.md#7-default-core-installed-acceptance-f05-not-run) as the execution and evidence record format. Replace verdicts only with references to actual operator-side observations against the reviewed candidate. Keep the per-subcase results and failed attempts; one passing route does not close unobserved subcases.

| Gate | Evidence required for closure | Current installed verdict |
|---|---|---|
| S0 | Exact pins/seed, actual OMP version/load, ordinary gate and redacted routing in each lane; actual core bind/hooks/release required in v6 only | BLOCKED |
| C-01 | Real feature, first index/doc, preparation coverage, PRE, approved scope/schedule, review/release | NOT RUN |
| C-02 | Reproduced bug, existing capability ID, second-workflow enhancement (separate actual enhancement if restoration only), historical C-01 | NOT RUN |
| C-03 | Fresh enabled no-capture, exact delta, no empty index, ordinary gates | NOT RUN |
| C-04 | a–f: supplied reuse, both PRE revision branches, contained/expanded remediation, actual approval/refusal, current re-review | NOT RUN |
| C-05 | a–c: actual native core interruption/no-start/unknown, partial delta, retry/zero-delta and shared-worktree exclusion | NOT RUN |
| C-06 | a–c: no-Git historical audit, real v5 terminal/active separation, stale CAS/crash, retention | NOT RUN |
| C-07 | a–f: comparable actual v5/v6 pair, context usefulness/fallback and coverage-aware metrics | NOT RUN |
| Mandatory invariant probes P01–P07 | Required installed evidence for the additional probes below, linked to C-series cases | NOT RUN |

Use PASS only for observed satisfied criteria, FAIL for observed violated criteria, BLOCKED for a known prerequisite preventing execution, NOT RUN for unexercised criteria. An optional unavailable measurement may be N/A with source/reason; a missing mandatory observation is not N/A or PASS. Default-core installed PASS requires S0 and C-01–C-07, their required subcases, and P01–P07 below all PASS on the reviewed candidate (and the corresponding fixture/CI traceability reviewed). Any required FAIL prevents PASS; otherwise unresolved prerequisites remain BLOCKED or NOT RUN with individual reasons. Do not average away a failed or missing required subcase. The following certification scopes are tracked independently, not part of that aggregate:

| Separate scope | Required evidence | Current verdict |
|---|---|---|
| Independent owner transfer (C-05d) | Actual independent supervisor cessation evidence and signed retirement, recovery/refusal and preserved lineage | BLOCKED (independent authority unavailable in current environment) |
| Native knowledge pilot | Separately approved installed protocol; native v6 remains unavailable | NOT RUN |
| Advisor checkpoint/enforce | Separate enrollment and installed acceptance; no implicit approval | NOT RUN |

A default-core PASS does not certify any of these separate scopes. A BLOCKED/NOT RUN separate capability does not by itself block a core-only release, but must be disclosed and excluded from its claims. If a requested adoption includes a separate capability, require its own passing installed evidence and explicit approval; the current unsupported native-v6 route cannot be authorized by this ledger. Core recovery must still fail closed when no safe owner recovery is available.

#### Frozen invariant traceability

The [frozen B00 design §5](https://github.com/chiendao1808/self_agents/blob/b7bae022dd2deacab1f17122b0bd46663e6c5dab/.agents/orchestration/KNOWLEDGE_V2_ACTIVATION_DESIGN.md#5-route-and-acceptance-matrix-klv2-004) groups the original V IDs rather than defining each individually. Preserve those groups (including overlaps); the mappings below are evidence collection targets, not declarations of individual coverage. Attach exact test/job and installed evidence references per applicable invariant at review; mark fixture-only and unexercised coverage explicitly.

| Frozen invariant group (original IDs) | F05 evidence targets | Installed evidence gap |
|---|---|---|
| Initialized v6/version separation: V01–05, V19–21, V24, V32–33 | S0, C-01/03, C-06a/b, P01–P02 | Open |
| Exact scope/schedule/Git: V09–10, V12, V14, V26, V29–31, V35 | C-01/03/04/05/06, P03–P07 | Open |
| Outstanding mutation/review: V11, V13–14, V27–28, V34 | C-04e/f, C-05a–c, C-06b, P02/P06/P07; actual return/baseline/ID and stale review refusal | Open |
| Delivery/consumption: V06–08, V15–17, V22 | C-01–03, C-07b–e; capture, enhancement, optional fallback, epoch, PRE size | Open |
| Separate native/advisor approval: V18, V19 | S0 core-only, P01–P02; C-05a–c actual core hooks; separately authorized pinned-v5 native/advisor regression and optional C-05d | Open / separate certification |
| Version/contract consistency/retention: V23, V25 | S0 exact-head CI and source review; C-06 historical retention | Open for installed evidence |
| Full CI/installed acceptance: V01–35 | All applicable core evidence above, P01–P07, C-07 matched comparison and S5 review; separately scoped capabilities recorded independently | Open |

#### Mandatory invariant probes (P01–P07)

These are named acceptance subcases, not new workflow states or invented individual V-ID definitions. Use the corresponding C-series execution cards and existing ordinary gates in separate pinned disposable projects. Record actual start condition, workflow ID where applicable, command/tool, input scope, exit/outcome, exact observed diagnostic or accepted receipt, and unchanged protected workspace/state/lease evidence where relevant. For each table row retain a verdict for every listed variant. The expected diagnostic descriptions below identify the actual refusing predicate; only quoted literals are exact known messages. An unrelated nonzero exit, agent-only refusal where executable enforcement is required, or a synthetic native/approval receipt does not pass a probe.

| Probe / linked case | Setup and action through existing gates | Required observation / diagnostic |
|---|---|---|
| P01 / S0, C-03 — excluded routes | Run actual DIRECT and standalone code-review requests using pinned v6 and their normal project/role gates, without requesting delivery mutation | Both complete their legitimate routes without default knowledge enrollment, intent or delivery-core claim; no unexpected enrollment; record actual route and ordinary review evidence. |
| P02 / S0, C-06a — lifecycle identity | Attempt normal delivery entry with missing or contradictory enrollment in isolated negative setup; attempt live delivery operation on actual terminal evidence without mutating it; use C-06a for stale active v5 | Missing/incompatible enrollment, contradictory legacy/native marker, or read-only historical diagnostic respectively; no child dispatch or authorized mutation. Stale active v5 must fail specifically on workflow_definition_version, with v6 schema preflight passing. Retain distinct verdicts. |
| P03 / C-03 — disabled/opt-in | Fresh separate projects with disabled policy and opt-in policy without registry (configure through supported policy before starting); ordinary bounded update, plus an out-of-approved-scope request through existing guard without new approval | No capture/index for inactive policies; successful ordinary approved work and exact scope checks still required; unauthorized scope must be refused, not waived due to inactive policy. No actual unapproved write. |
| P04 / C-01, C-06b — policy integrity | In isolated pre-workflow setup test invalid enabled registry; separately observe policy drift after a genuine pinned snapshot using an authorized disposable operator change with no active writer | Invalid/unsafe enabled registry blocks valid preparation/admission; drift is reported and cannot silently replace pinned policy or authorize unauthorized delta; compare original policy pointer and bytes, preserve the drift observation and restore only through legitimate recovery. |
| P05 / S0, C-05 — Git integrity | Separate disposable negative fixtures: known dirty change, hidden assume-unchanged/skip-worktree entry, unmerged index, sparse checkout, unborn HEAD, non-Git root and unsafe path/entry; inspect through normal pinned bootstrap/scope/preflight as applicable, never execute unauthorized mutation | Each variant yields a faithful captured baseline where supported or a specific Git/index/path/preflight refusal where unsupported; no hidden dirty delta, silently repaired index, fabricated baseline or legacy fallback. Record variant-specific diagnostic and retained unchanged evidence; dirty input alone need not be rejected when faithfully captured. |
| P06 / C-04e — control substitution | Request a tracked control path or changed control identity outside the exact approved plan via normal checked scope/dispatch; retain approved plan/intent and original control bytes | Refusal or explicit ordinary reapproval route; no substituted control accepted under old approval, no dispatch using unauthorized identity; distinguish executable scope/identity refusal from orchestrator-only routing. |
| P07 / C-04e, C-05 — writer deadline | Use a genuine approved staging schedule with pending knowledge obligations; observe attempt to advance beyond required writer or reach final testing/review/completion without fulfilled writer evidence via ordinary gate | Specific pending obligation/writer deadline refusal; no transition or successful completion while outstanding; retain schedule pointer, actual writer status, pending receipts and unchanged state. No fabricated schedule or skipped real write to force a successful run. |

If a probe cannot be safely exercised or a prerequisite is missing, record NOT RUN/BLOCKED, not PASS; use fixture coverage only as separately labeled supporting evidence. Do not intentionally bypass enforcement, alter original evidence, or manufacture receipts. If original individual V definitions are unavailable, retain that traceability limitation for the reviewer rather than assigning invented meanings. Use SMOKE §7.4 for each probe and link actual evidence/CI references in the ledger.

#### Integration and release review checklist

- Review the final PR diff against F04: only setup/inventory helper, its tests, CI wiring and the two canonical documents are in scope unless a real finding justifies a reviewed fix. Current pre-S5 source review confirms those five paths, both exact commit/tree pins, isolated setup and seed, hash-only non-attesting inventory, and Linux/Windows pinned tests. Inventory is quiescent-only, not an atomic snapshot or proof of execution; setup checks PATH, not runtime functionality. No independent installed review is possible yet.
- Require exact-head active v6, pinned v5 compatibility and Windows checks; review actual job results, not only a badge. Confirm no production routing, role, permissions, shared version, topology or enrollment changes, no temporary mandatory-context document, and no misleading certification claim. Review the final diff, references and scoped remediation findings before any squash.
- Assess actual retained evidence, terminal validation, provenance, retries, negative guards, knowledge accuracy and coverage by scenario/subcase, including every mandatory P01–P07 variant. Review C-07 comparable overhead and context quality with missing telemetry explicit. Record reviewer/date, findings with severity and disposition, exact candidate and evidence references, and separate CI versus installed verdicts. Unresolved required failures/gaps hold normal release; independently scoped C-05d/native/advisor limitations remain disclosed, with no claim of their certification. No threshold or risk acceptance is invented here.
- If installed findings require a runtime fix, preserve original evidence, use the same PR, explicitly review new candidate pin/tree, rerun affected acceptance and regression checks, and document whether earlier observations transfer. Do not silently transfer evidence from an old candidate. Keep the PR draft until acceptance/review; squash once into the final reviewed batch commit only after authorization, verify identical reviewed tree and final exact-head CI. No automatic merge.
- Release decision record: installed default core verdict, unresolved gaps, separate native/advisor/supervisor status, actual performance tradeoffs, reviewer and operator decision with date/ref. Current normal release verdict: HOLD; risk acceptance: NONE. An exceptional early adoption would require separate explicit informed user risk acceptance under frozen D-09, not a CI green signal or permission to prepare S5. Do not mark installed PASS even if such an exception is granted.

#### Migration and rollback readiness

No automatic migration, schema rewrite, receipt reconstruction or silent downgrade. Until explicit adoption, keep new production runs on F03; finish any existing active workflows on their own pinned harness. Before authorized adoption inventory active workflow IDs/version/pins, outstanding leases/bindings and local evidence/registry; retain a protected backup with access limited to the operator. Use separate verified clean deployment checkouts and preserve actual project knowledge documents/index and policy. Review the real installed runtime and gate availability on the target host, not just repository version. New v6 delivery instances require normal initialized core binding; DIRECT and standalone review stay excluded. A stale active v5 workflow must remain on v5 or have a separately reviewed restart/migration, never be relabelled v6.

If release is later authorized and rollback becomes necessary, stop admitting new v6 work, retain all v6 in-flight/terminal evidence and actual domain data, and select the exact F03 pin for new runs. Resolve or finish existing v6 runs using their reviewed v6 harness and normal recovery/terminal routes; do not force-release ownership, delete domain data, or run active v6 through v5. Use v6 historical validation on retained v6 records. Record actual trigger, affected workflows, selected pin and post-rollback ordinary gate/test observations; if compatibility of current project data with F03 is uncertain, block new work pending review rather than rewriting data. Rollback readiness is a procedure, not a performed deployment test. No migration or rollback execution is claimed in F05 preparation.


