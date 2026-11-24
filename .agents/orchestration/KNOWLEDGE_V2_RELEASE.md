# Knowledge lifecycle v2 — Batch E pilot acceptance

Status: **pilot integration, default activation withheld**. The Git/CLI smoke suite is automated; it is not evidence of actual installed OMP agent execution.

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

No installed-runtime evidence is supplied by this PR. CI fixtures and simulated approval/read reports prove deterministic plumbing only.

## Batch F optional optimization

F-01 scoped audit and F-02 exact-scope freshness are manual/read-only diagnostics. They do not change pilot enrollment or release criteria. Review the actual pilot traces before considering F-03 semantic capability resolution. Measure unresolved exact paths/IDs, whether ordinary exploration identified an existing capability, incremental useful selections, false matches, latency, context bytes and provider cost. Do not call a decision model merely because a path is unmapped (it may be a new capability or legacy deferral). No live evidence in this release establishes incremental benefit. F-03 remains deferred; a future bounded, opt-in shadow evaluation must use verified candidate IDs, abstention, frozen evidence and baseline-preserving behavior, with separate user approval before any Jev/provider call. Never let semantic suggestions modify the registry, waive capture, or satisfy approval/enforcement guards.

## Batch G enforcement hardening

New v2 pilots use the metadata-aware sparse baseline and explicit revision lineage. Existing v1 behavior is unchanged. Pre-G nonterminal pilots must finish with their pinned harness or restart; never fabricate historical baseline/lineage data. Verify mode-only mutation, hidden index flags, pre-existing deletion, registry extension after an accepted result, explicit rationale promotion, revision rollback, and pending writer deadlines in CI. Native dispatch identity, actual baseline provenance, context delivery binding and runtime efficiency remain Batch H. Default activation is still withheld.

## Batch H runtime assurance

Verify the serialized OMP native subpilot with real main/child session binding, task IDs, native lifecycle, separate baselines, pending deadline, review readiness and completion. Fixture tests are not installed OMP certification. Existing advisor checkpoint must be independently approved; no implicit routing change. Unsupported parallel/nested tasks and absent lifecycle events block this subpilot. Validate byte-assured context against the actual native task prompt where available; do not claim provider delivery or read proof. Verify conservative mutation epoch invalidation and PRE production-only size calculation. The adapter reuses the already loaded intent and avoids duplicate comparison for identical baseline refs; historical receipt walks and full aggregate comparison remain for integrity. Measure cost before attempting more aggressive caching in Batch I. Default activation is withheld.
