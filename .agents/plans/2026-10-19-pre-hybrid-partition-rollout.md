# PRE Hybrid Partition — staged rollout (2026-10-19)

Status: **Stages 1–4 merged (PR #7–#10); Stage 5 implementation in review; live OMP certification pending.** Approved design: **Planner-Proposed → Orchestrator Bounded Adjustment → Jev Advisory Judge → Two isolated testers → Deterministic aggregation**.

## Requirements / invariants
- Planner owns optional PRE partition proposal based on approved core verification mappings; orchestrator owns effective assignment, isolation proof and final decision; judge never authorizes dispatch.
- Preserve existing four-artifact planning approval, current PRE/POST lifecycle, test-only mutation ownership and final `tests_passed` semantics.
- A mapping entry is an atomic PRE obligation. It can map multiple VP/requirement IDs; a VP may map to several obligations. Multiple related obligations should be co-located by default.
- Zero obligation and legacy plans retain single-tester behavior. Jev failure or unsafe parallel runtime falls back conservatively, never skips PRE.
- Scope or expected-result changes return to existing planner/approval paths; no dynamic queue or expanded regression in PRE.
- **Per-stage process:** revise this plan → targeted implementation → self-review and relevant acceptance tests → commit to feature branch → PR → CI/merge readiness → **user-approved merge only** → post-merge final review. Never automatically merge. Do not proceed to the next stage without reviewing its new base.

## Stage 1 — Planner proposal + normalized mapping identities
Scope: `planner.md`, `PLANNING_CONTRACT.md`, optional `pre_obligation_id`, optional `pre_test_partition_proposal`, `validate_pre_partition_proposal.py`, its unit tests and CI step.
Acceptance: legacy/no proposal defaults to sequential; two partition proposal still cannot authorize runtime; multi-ID mapping atomic; exact-once obligation ownership; unknown/duplicate IDs and unsafe shared mutable checks rejected; no scope changes.
Gate: tests + existing CI green; PR merged; no PRE dispatch behavior change.

## Stage 2 — PRE partition assessment policy + Jev advisory
Scope: new `PRE_TEST_PARTITIONER.md` and `evaluate_pre_partition_policy.py`; precise PRE/POST boundary in `TESTING_CONTRACT.md` / `TEST_SCOPE_SELECTOR.md`; `ORCHESTRATOR.md` loading trigger; new deterministic policy acceptance tests, Jev README and CI. No runtime parallel dispatch changes.
Design: hard structural constraints → bounded per-VP `jev_judge_batch` → raw outcome → policy reducer → at most two targeted revisions → final deterministic validation.
Acceptance: false-positive/negative judge advice cannot override deterministic evidence; corroborated structural edges permit bounded reassignments of whole obligations; malformed/unavailable Jev must degrade to deterministic safety; stale revision/snapshot invalidates judge; unresolved structural unknown or unresolved model concern → sequential; no code in Stage 2 authorizes parallel dispatch.

## Stage 3 — Isolated two-tester dispatch
Scope: `DISPATCH_CONTRACT.md`, `tester.md`, `RUNTIME_CONTRACT.md`, `TESTING_CONTRACT.md`, `ORCHESTRATOR.md`, optional runtime trace, `validate_pre_partition_dispatch.py`, focused filesystem/contract tests and CI. Do not change workflow states or implement Stage 4 canonical result aggregation.
Design: two sibling canonical testers, each with exclusive test-only paths, effective pre-implementation snapshot and unique partial outputs; tested real provider capability required. Runtime incapable or isolation not verified → single-tester PRE.
Acceptance: no shared write attribution; dirty/untracked source snapshot faithfully materialized; no nested tester agents; correct per-partition context gate.

## Stage 4 — Integration barrier, evidence and recovery
Scope: PRE subsection of `TESTING_CONTRACT.md`, thin tester integration profile, deterministic `validate_pre_partition_aggregation.py` (prepare/finalize), focused tests, CI, and concise shared references in four workflow descriptions.
Design: prepare barrier validates complete per-obligation partial coverage, observations, postflight and freshness; tester-owned integration applies test-only deltas and resolves collisions; finalize validates canonical manifest/report plus actual integrated workspace changes, re-execution evidence for altered integrated artifacts and transition readiness. Failed or stale workers return a targeted recovery recommendation; no implicit rerun or scope expansion.
Acceptance: exact-once obligation coverage, unique artifact observation mapping, preserved approved expected results, all worker preflight receipts, no stale source/partial identities, no unexpected mutable conflicts, source delta confined to approved tests, integration reruns when needed, blocker precedence, no partial `baseline_ready`, same PRE state machine and legacy single tester.

## Stage 5 — Real runtime calibration + rollout review
Scope: `validate_pre_partition_pilot.py`, 4-workflow + remediation pilot evidence protocol, negative scenarios, real operator runbook and reproducible performance metrics; CI test fixtures and minimal shared contract entrypoints. No automatic runtime enablement.
Acceptance: script and CI accept correctly correlated multi-workflow evidence only; real same-role two-tester OMP probe, isolation and wall-time/cost comparison must be supplied and externally verified before activation. Missing genuine live trace => **not certified / single-tester PRE**; preserve POST selector and approval/transition rules.

## Stage 1 revision record
- Change: translate agreed `verification_mapping` multi-ID issue into atomic normalized obligations; give planner **proposal only**, never runtime dispatch authority.
- Specific backwards-compatibility guard: `PRE-LEGACY-NNN` is ephemeral and valid only under mapping fingerprint; do not silently rewrite approved historical plans.
- Validation boundary: JSON projection validator is **not** a YAML/Markdown parser, dependency graph, semantic judge or isolation validator. Runtime must still do a full pre-dispatch safety check in later stages.
- Rollback: revert Stage 1 proposal fields/validator/CI invocation; no persisted workflow state, model routing or transitions change.

## Stage 2 revision record (2026-10-19)
- Stage 1 baseline: PR #7 merged at `e0031990b02e966159effe2ef050a682ebe84ccc`; GitHub Actions post-merge passed.
- Judge ownership: only orchestrator calls `jev_judge_batch` with shared bounded state; keyed one question per VP-to-partition assignment (or PRE obligation when mapping has no VP). Native `choice` criteria is passed as JSON-encoded string; raw responses are stored as advisory provenance.
- Safety reducer: deterministic mapping/dependency checks run before semantic challenge. Model `no_concern` cannot clear a structural conflict or unknown; model `potential_dependency` without refuting evidence triggers investigation/sequential fallback, not automatic reassignment.
- Bounded adjustment: at most two revisions; only evidence-corroborated edges may move atomic PRE obligations. Revised proposal invalidates old judgments, requiring new revision-bound assessment before candidate acceptance.
- Pure policy evaluator: read-only normalized JSON input/output, no Jev network call or dispatch. Any two-partition result is a **candidate**, never a parallel execution authorization. Isolation and actual sibling tester dispatch are reserved for Stage 3.
- PRE vs POST: preserve no Jev for PRE impact-scope selection, permit separately approved orchestrator-only PRE partition advice. Tester never calls Jev; existing PRE lifecycle and POST narrowing rules are unchanged.
- Review gate: after commit and PR creation, verify GitHub CI and diff; **stop before merge until the user explicitly authorizes it**.

## Stage 3 revision record (2026-10-19)
- Baseline: Stage 2 PR #8 merged at `7b335cf57e1bfb5deab00daa3d21ec6b51afc910`; perform all Stage 3 work on a fresh feature branch.
- Runtime shape: orchestrator spawns exactly **two sibling canonical `tester` sessions**, not nested tester agents. Each gets explicit assigned PRE obligations, bounded approved paths, distinct output references, independent context preflight and `test_only` mutation baseline.
- Isolation boundary: distinct nonoverlapping workspace roots are necessary but insufficient; pre-dispatch filesystem validator verifies full declared inventory hashes and working-tree origin (`tracked`, `modified`, `untracked`) across both worker copies. Exclude symlinked source paths, path traversal and writable hardlink aliasing. Require an independently verified complete source/test inventory, not just commit SHA; a missing dirty/untracked file defeats equivalence.
- Capability evidence: `task.maxConcurrency` is not proof of same-role concurrent dispatch or isolated `cwd`; require provider-specific runtime probe evidence and unique worker session IDs. If unavailable or unverified, single-tester PRE is mandatory.
- Runtime evidence: validate a frozen dispatch envelope (same `plan_fingerprint`, `source_snapshot_fingerprint`, partition revision, approved scope, PRE source, exact coverage, resource isolation) before dispatch; do not pass Jev raw probabilities to tester. Keep optional partition metadata under extensible runtime fields only, retain one canonical PRE owner/state.
- Staged responsibility: Stage 3 may create **partial** PRE worker artifacts and track their evidence refs, but must not issue `baseline_ready` from either worker result. Stage 4 will implement aggregate barrier and tester-owned integration.
- Rollout remains fail-closed on unverified isolation and unverified provider capability; this PR does not claim a successful live OMP two-tester pilot (Stage 5). Stage 3 provides a **read-only preflight + worker handoff contract**, not activation in normal workflow; Stage 4 integration barrier and Stage 5 verified live runtime pilot are prerequisites to enable two-worker PRE.
- Original source and both workers must have byte-equivalent declared complete non-Git inventories; labels for modified/untracked are recorded provenance, not independently verified Git status by the validator. The orchestrator must separately authenticate source origin, runtime probe and permitted test paths.
- Merge policy: create PR and stop. **User must explicitly approve merge**; no automatic merge.

## Stage 3 review revision — script-first guards (2026-10-19)

- Review finding: Stage 3 duplicated normative schema/constraint descriptions across dispatch, tester and runtime instructions. Replace with **thin instruction entrypoints** pointing to one executable guard; keep role/approval/transition boundaries in their canonical owners.
- `validate_pre_partition_dispatch.py` is the executable pre-dispatch policy for snapshot equivalence, exclusive paths, static scope/approval correlation, resource claims and capability-record shape. It cannot authenticate a provider probe or enforce concurrent execution.
- Extend the guard with a **post-worker delta audit** using frozen hashes captured during successful preflight. The audit checks the original workspace has not changed and each tester introduced changes only under its exclusive allowed test paths. Return structured errors and no transition permission.
- CI tests must prove both positive and negative preflight/postflight behavior; tests and guard are not a substitute for authenticated runtime capability or the Stage 4 integration barrier.
- Keep PR #9 open, commit review changes onto the existing feature branch, rerun CI and request explicit user permission before merge.

## Stage 4 revision (2026-10-19)
- Base: Stage 3 PR #9 merged into `main` at `29c9031a41e65ee47b785694cd39e5e158f1e769`.
- Implement **two-phase executable gate**. Prepare: validate Stage 3 successful pre/post worker guard output against actual worker files, exact worker/obligation assignment, complete partial manifests and observation/readiness classifications. Finalize: validate tester-owned canonical artifacts, actual source/test deltas, preservation of approved expected results and integration rerun evidence.
- Canonical checks consume **normalized JSON projections**; tester still owns the existing JSON manifest and Markdown-with-YAML PRE report. The orchestrator must verify serializations match validated projections; do not mistake JSON projection validation for parsing arbitrary Markdown.
- Recovery stays orchestration-owned: failed worker must return targeted worker retry/reassessment only when untouched sibling evidence and snapshot are still valid; stale, changed scope, ambiguous ownership or conflict causes sequential PRE fallback or existing blocked/spec revision routing. No partial worker may emit `baseline_ready`.
- Script-first contracts: single new aggregation validator holds machine-readable rules; minimal references in tester, testing, dispatch, runtime and four workflow docs; no references to rollout Stage numbers in canonical orchestrator operating rules.
- Preserve schema/workflow definition versions and POST selector. User approval remains required to merge PR; deliver exactly one squashed stage commit.

## Stage 5 revision — runtime certification boundary (2026-10-19)
- Base: Stage 4 PR #10 merged to main at `9708c539aa1c168dea041dba7edcef192f110902`.
- Add executable, read-only pilot evidence evaluator. A fixture/CI pass validates schema and safety reduction, **not** that OMP actually launched concurrent tester sessions.
- Live evidence protocol: for each supported workflow with PRE (feature, bug, quick, code-review remediation), collect matched single vs two-tester runs from the same approved plan/source snapshot with different session IDs; check observed timing overlap, distinct workspaces, child context receipts, Stage 3 pre/postflight and Stage 4 finalize outputs, canonical PRE/event evidence, plus model/cost/latency provenance.
- Include failure probes for unavailable Jev, unverified isolation and provider concurrency; result must stay sequential/blocked with no partial baseline event. All existing approval and POST final-evidence boundaries remain authoritative.
- The evaluator emits `pilot_evidence_structurally_complete` (or `not_ready`) but **never auto-enables** parallel PRE. A human operator must independently inspect provider traces/actual artifacts, approve rollout, and verify tool/runtime enforcement; otherwise default remains single tester.
- Do not guess OMP CLI invocation syntax or claim CI fixtures are provider certification. Real runtime trial is an external acceptance dependency. No workflow/schema/model routing change and **no automatic merge**. Deliver one squashed commit and PR.
