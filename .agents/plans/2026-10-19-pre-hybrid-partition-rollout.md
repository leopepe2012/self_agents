# PRE Hybrid Partition — staged rollout (2026-10-19)

Status: **Stage 1 candidate; subsequent stages gated.** Approved design: **Planner-Proposed → Orchestrator Bounded Adjustment → Jev Advisory Judge → Two isolated testers → Deterministic aggregation**.

## Requirements / invariants
- Planner owns optional PRE partition proposal based on approved core verification mappings; orchestrator owns effective assignment, isolation proof and final decision; judge never authorizes dispatch.
- Preserve existing four-artifact planning approval, current PRE/POST lifecycle, test-only mutation ownership and final `tests_passed` semantics.
- A mapping entry is an atomic PRE obligation. It can map multiple VP/requirement IDs; a VP may map to several obligations. Multiple related obligations should be co-located by default.
- Zero obligation and legacy plans retain single-tester behavior. Jev failure or unsafe parallel runtime falls back conservatively, never skips PRE.
- Scope or expected-result changes return to existing planner/approval paths; no dynamic queue or expanded regression in PRE.
- **Per-stage process:** revise this plan → targeted implementation → self-review and relevant acceptance tests → commit to feature branch → PR → CI/merge readiness → merge → post-merge final review. Do not proceed to the next stage without reviewing its new base.

## Stage 1 — Planner proposal + normalized mapping identities
Scope: `planner.md`, `PLANNING_CONTRACT.md`, optional `pre_obligation_id`, optional `pre_test_partition_proposal`, `validate_pre_partition_proposal.py`, its unit tests and CI step.
Acceptance: legacy/no proposal defaults to sequential; two partition proposal still cannot authorize runtime; multi-ID mapping atomic; exact-once obligation ownership; unknown/duplicate IDs and unsafe shared mutable checks rejected; no scope changes.
Gate: tests + existing CI green; PR merged; no PRE dispatch behavior change.

## Stage 2 — PRE partition assessment policy + Jev advisory
Scope: new `PRE_TEST_PARTITIONER.md`; precise PRE/POST boundary in `TESTING_CONTRACT.md` / `TEST_SCOPE_SELECTOR.md`; `ORCHESTRATOR.md` loading trigger; extend proposal validator/policy tests.
Design: hard structural constraints → bounded per-VP `jev_judge_batch` → raw outcome → policy reducer → at most two targeted revisions → final deterministic validation.
Acceptance: false-positive/negative judge advice cannot override deterministic evidence, malformed or unavailable Jev does not block PRE, stale revision cannot authorize dispatch, unresolved unknown → sequential.

## Stage 3 — Isolated two-tester dispatch
Scope: `DISPATCH_CONTRACT.md`, `tester.md`, `RUNTIME_CONTRACT.md`, orchestration flow and minimal optional runtime trace.
Design: two sibling canonical testers, each with exclusive test-only paths, effective pre-implementation snapshot and unique partial outputs; tested real provider capability required. Runtime incapable or isolation not verified → single-tester PRE.
Acceptance: no shared write attribution; dirty/untracked source snapshot faithfully materialized; no nested tester agents; correct per-partition context gate.

## Stage 4 — Integration barrier, evidence and recovery
Scope: PRE subsection of `TESTING_CONTRACT.md`, tester integration profile, aggregation validator and focused tests, four workflow references.
Design: tester-owned integration, orchestrator-owned policy validation, canonical manifest/report; per-worker retry with snapshot invalidation; exactly one `baseline_ready`.
Acceptance: full coverage, no stale or conflicting artifacts, correct PRE observation semantics and blocker routing; existing lifecycle unchanged.

## Stage 5 — Real runtime calibration + rollout review
Scope: feature/quick/bug/remediation pilot fixtures; CI and runtime parity; operational guidance and trace docs.
Acceptance: actual same-role two-worker OMP smoke, isolation and overhead measurement, conservative no-judge/no-isolation fallback; POST selector unchanged. Only enable safe parallel mode with provider evidence.

## Stage 1 revision record
- Change: translate agreed `verification_mapping` multi-ID issue into atomic normalized obligations; give planner **proposal only**, never runtime dispatch authority.
- Specific backwards-compatibility guard: `PRE-LEGACY-NNN` is ephemeral and valid only under mapping fingerprint; do not silently rewrite approved historical plans.
- Validation boundary: JSON projection validator is **not** a YAML/Markdown parser, dependency graph, semantic judge or isolation validator. Runtime must still do a full pre-dispatch safety check in later stages.
- Rollback: revert Stage 1 proposal fields/validator/CI invocation; no persisted workflow state, model routing or transitions change.
