# Knowledge lifecycle v2 — release acceptance

**Production release: HOLD. Installed default-core certification: NOT RUN.** This document governs acceptance and release decisions, not live workflow execution. Use the [runtime contract](../../orchestration/contracts/RUNTIME_CONTRACT.md#default-v6-core-lifecycle), [planning contract](../../orchestration/contracts/PLANNING_CONTRACT.md) and [dispatch contract](../../orchestration/contracts/DISPATCH_CONTRACT.md) for active procedures.

## Scope and baseline

| Item | Exact revision / status |
|---|---|
| Default-core candidate (definition 6, schema 1) | `801524ce96a6de586a74642ae7e29baea8a3b53d`, tree `4d264695f658142cea798028c87d2365b109a9b9` |
| Prior production/comparison harness (definition 5) | `91c3c81815ee62389ee1b880f8f729561f6a7232`, tree `270d783b7393a7b5418f66b24d3e07ec319fa8ac` |
| Certification tooling and runbook | [F05 PR #79](https://github.com/chiendao1808/self_agents/pull/79), merged `7ba83d6fd669e27f6852e917a6ccd76c26d4edf2`; tooling/source review complete, not installed evidence |
| Installed environment | S0 BLOCKED in the available certification environment (OMP/operator provider setup unavailable); C-01–C-07 and P01–P07 NOT RUN |
| Production adoption / risk acceptance | HOLD / NONE |

Definition-6 default covers new feature, bug and quick-update delivery only; DIRECT and standalone code review remain excluded. The default adoption marker is not user approval. Scope, schedule, baseline, ordinary approval/PRE/test/review, role permissions and advisor guards remain independent. No native-v6 enrollment, automatic migration, new role/state or implicit advisor opt-in. Preserve original evidence; unknown execution remains blocked without positive recovery evidence. The canonical contracts define these rules.

CI, full source review, actual installed evidence and explicit adoption are independent. CI covers active v6 and a separate pinned-v5 compatibility fixture lane (not live v5 resume on v6), plus Windows publication/hook fixtures and pinned disposable setup. Real-Git fixtures, synthetic child events, approvals and read reports do not certify installed OMP or semantic correctness. The tooling only prepares workspaces and hashes evidence.

## Limitations and deferred work

- Native knowledge v2 pilot is separately approved on the pinned v5 harness; native v6 is unavailable. Its [I-series acceptance runbook](https://github.com/chiendao1808/self_agents/blob/91c3c81815ee62389ee1b880f8f729561f6a7232/.agents/orchestration/KNOWLEDGE_V2_SMOKE.md#1-preparation) remains the pinned procedure. Do not infer native certification from default-core admission/start/terminal hooks. Preserve separate advisor approval; the native protocol remains serialized and unsupported lifecycle/identity is fail-closed. Actual provider delivery and cognition are not proved by prompt hashes or agent read reports.
- Independent owner transfer requires a pre-enrolled external authority with independently verified cessation and restart prevention; signatures authenticate the declaration, not the process tree. Separately, fresh keyless workflows may explicitly choose local operator cooperative recovery with immutable trust-choice provenance; it is unauthenticated and does not resist same-OS forging, console driving or guard bypass. Neither mode supports unresolved independent checkpoint/enforce advisor ownership. Keyless startup needs no enrollment. Local enrollment is never automatic and, until its own installed PASS and release approval, is offered only on explicit user request with NOT RUN disclosed. See the [owner recovery contract](../../orchestration/contracts/RUNTIME_CONTRACT.md#f03-signed-and-local-cooperative-owner-recovery).
- Cooperative publication, admission and lease enforcement are not universal filesystem interception or crash-durability attestation. Unsupported platform operations, unclear ownership and incomplete evidence fail closed. Retention is conservative: preserve referenced and non-residue evidence including unlinked diagnostics; prune only eligible unreferenced residue after terminal historical validation and no retained lease/publication lock. Dry-run first; installed dry-run acceptance does not certify deletion.
- Semantic/Jev resolution, speculative caching and backfill remain deferred. Scoped audit and freshness are advisory, not semantic truth. Before considering semantic resolution, measure unmapped targets, useful selections/false matches, latency, context bytes and provider cost. Any future shadow evaluation is bounded and opt-in, uses verified candidate IDs and abstention, and requires separate approval before provider calls. Suggestions cannot modify registry, waive capture or satisfy approval/enforcement guards. Do not add persistent caching without measured benefit and integrity review.

## Acceptance

### Current acceptance ledger

Use [the installed smoke runbook](./KNOWLEDGE_V2_SMOKE.md#default-core-installed-acceptance) as the execution and evidence record format. Replace verdicts only with references to actual operator-side observations against the reviewed candidate. Keep the per-subcase results and failed attempts; one passing route does not close unobserved subcases.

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
| Local operator cooperative owner transfer | Installed operator-console recovery/refusal and preserved lineage; cooperative, not independent attestation | NOT RUN |
| Native knowledge pilot | Separately approved installed protocol; native v6 remains unavailable | NOT RUN |
| Advisor checkpoint/enforce | Separate enrollment and installed acceptance; no implicit approval | NOT RUN |

A default-core PASS does not certify any of these separate scopes. A BLOCKED/NOT RUN separate capability does not by itself block a core-only release, but must be disclosed and excluded from its claims. If a requested adoption includes a separate capability, require its own passing installed evidence and explicit approval; the current unsupported native-v6 route cannot be authorized by this ledger. Core recovery must still fail closed when no safe owner recovery is available.

### Frozen invariant traceability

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

### Mandatory invariant probes (P01–P07)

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

If a probe cannot be safely exercised or a prerequisite is missing, record NOT RUN/BLOCKED, not PASS; use fixture coverage only as separately labeled supporting evidence. Do not intentionally bypass enforcement, alter original evidence, or manufacture receipts. If original individual V definitions are unavailable, retain that traceability limitation for the reviewer rather than assigning invented meanings. Use [the smoke acceptance record](./KNOWLEDGE_V2_SMOKE.md#4-local-acceptance-record-s5) for each probe and link actual evidence/CI references in the ledger.

### Integration and release review checklist

- Review the final PR diff against F04: only setup/inventory helper, its tests, CI wiring and the two canonical documents are in scope unless a real finding justifies a reviewed fix. Confirm both exact commit/tree pins, isolated setup and seed, hash-only non-attesting inventory, and Linux/Windows pinned tests. Inventory is quiescent-only, not an atomic snapshot or proof of execution; setup checks PATH, not runtime functionality. No independent installed review is possible yet.
- Require exact-head active v6, pinned v5 compatibility and Windows checks; review actual job results, not only a badge. Confirm no production routing, role, permissions, shared version, topology or enrollment changes, no temporary mandatory-context document, and no misleading certification claim. Review the final diff, references and scoped remediation findings before any squash.
- Assess actual retained evidence, terminal validation, provenance, retries, negative guards, knowledge accuracy and coverage by scenario/subcase, including every mandatory P01–P07 variant. Review C-07 comparable overhead and context quality with missing telemetry explicit. Record reviewer/date, findings with severity and disposition, exact candidate and evidence references, and separate CI versus installed verdicts. Unresolved required failures/gaps hold normal release; independently scoped C-05d/native/advisor limitations remain disclosed, with no claim of their certification. No threshold or risk acceptance is invented here.
- If installed findings require a runtime fix, preserve original evidence, use a scoped follow-up PR, explicitly review the new candidate pin/tree, rerun affected acceptance and regression checks, and document whether earlier observations transfer. Do not silently transfer evidence from an old candidate. Review each fix and exact-head CI before authorized integration; integration merge is not production adoption. No automatic merge.
- Release decision record: installed default core verdict, unresolved gaps, separate native/advisor/supervisor status, actual performance tradeoffs, reviewer and operator decision with date/ref. Current normal release verdict: HOLD; risk acceptance: NONE. An exceptional early adoption would require separate explicit informed user risk acceptance under frozen D-09, not a CI green signal or permission to prepare S5. Do not mark installed PASS even if such an exception is granted.

## Migration and rollback readiness

No automatic migration, schema rewrite, receipt reconstruction or silent downgrade. Until explicit adoption, keep new production runs on F03; finish any existing active workflows on their own pinned harness. Before authorized adoption inventory active workflow IDs/version/pins, outstanding leases/bindings and local evidence/registry; retain a protected backup with access limited to the operator. Use separate verified clean deployment checkouts and preserve actual project knowledge documents/index and policy. Review the real installed runtime and gate availability on the target host, not just repository version. New v6 delivery instances require normal initialized core binding; DIRECT and standalone review stay excluded. A stale active v5 workflow must remain on v5 or have a separately reviewed restart/migration, never be relabelled v6.

If release is later authorized and rollback becomes necessary, stop admitting new v6 work, retain all v6 in-flight/terminal evidence and actual domain data, and select the exact F03 pin for new runs. Resolve or finish existing v6 runs using their reviewed v6 harness and normal recovery/terminal routes; do not force-release ownership, delete domain data, or run active v6 through v5. Use v6 historical validation on retained v6 records. Record actual trigger, affected workflows, selected pin and post-rollback ordinary gate/test observations; if compatibility of current project data with F03 is uncertain, block new work pending review rather than rewriting data. Rollback readiness is a procedure, not a performed deployment test. No migration or rollback execution is claimed in F05 preparation.
