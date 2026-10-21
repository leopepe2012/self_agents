# PRE behavior-first optimization — sequential live pilot (Batch 5)

**Status:** protocol and measurement tooling prepared; **no authenticated before/after OMP results yet**.

**Goal:** evaluate Batch 1–4 on **sequential** PRE_IMPLEMENT_TESTING (minimal approved main-case verification); do not conflate with the existing [PRE partition/concurrency pilot](2026-10-19-pre-partition-live-pilot-runbook.md). This document does not enable parallel PRE, change any gate, or certify runtime behavior.

## Representative controlled comparisons

| Workflow | Workload | Core question |
| --- | --- | --- |
| wf_quick_update | Small, localized edit | Was exploration limited to the main behavior? |
| wf_bug_resolving | Known failing behavior | Was the bug's detecting assertion preserved? |
| wf_feature_development | Wider feature | Were all distinct core outcomes retained without supporting-helper tests? |

1. **Pin comparable inputs:** one approved verification plan and PRE obligation mapping, production/test snapshot fingerprint, approved scope, model/provider, and OMP version **per before/after pair**. Use distinct baseline (pre-Batch-1) and optimized (post-Batch-4) **policy refs**, with the same scoped source inputs. Historical traces qualify only when these conditions can be independently verified; otherwise use a disposable isolated replay. Never rewrite historical approvals or roll back production work to construct a control.
2. **Run genuine OMP PRE** in both modes, using one canonical tester only. Keep project/context gates, exact four planning artifacts, approval, mutation boundaries, source snapshot, dispatch preflight, PRE observation classification and POST testing unchanged. Use synthetic workflows without production services, secrets or live databases.
3. **Collect provenance:** preserve raw OMP/provider session logs, token usage records, monotonic PRE start/end events, runner duration, existing-check/opened-file trace, initial read targets, test-only artifact diffs, canonical manifest/report and eventual POST/code-review evidence. Store sensitive logs in controlled storage, not the repository; record opaque evidence references in local JSON.
4. **Classify new artifacts:** tag each new test method/file as primary_behavior, direct_component, or supporting_dependency. An existing helper used by the main path is not its own verification objective. A directly changed approved component contract is a valid exception. Compare created methods/files separately and cite each new action's approved PRE obligation, coverage gap and why reuse/extend was insufficient.
5. **Check false negatives:** reconcile *all* approved PRE obligations to valid manifest evidence or honest readiness exceptions; inspect final TESTING and review for missing behavior. Pending POST review is **pending**, never equivalent to no escaped defect.

## Evidence input

Create a local, operator-curated JSON file such as pre-efficiency-evidence.json. Do not commit real traces or private data.

Its top-level object contains:
- protocol_version: 1; origin: live_omp; pilot_id: unique real identifier
- cases: three workflow entries (quick update, bug resolving, feature development)
- each case: workflow and trials with **baseline** and **optimized** objects
- each trial must have run_id, policy_ref, approved_plan_fingerprint, source_snapshot_fingerprint, provider, model, runtime_version, approved_scope_ref, trace_ref, pre_manifest_ref, pre_report_ref, usage_ref, timing_ref, artifact_evidence_ref
- approved_core_ids and accounted_core_ids: unique arrays of atomic PRE IDs (all must be accounted for); pre_status: baseline_ready or blocked
- metrics: input_tokens, output_tokens, wall_ms, runner_ms; **actual nonnegative values or null when unmeasured**
- read_paths and initial_read_targets: unique, provenance-backed file paths (or null when unavailable)
- test_artifact_actions: **each genuinely created test file/method**, represented by identity, kind (file or method), action: create, role, obligation_ids; optimized creations additionally require coverage_gap and why_not_reuse_or_extend. direct_component needs approved_contract_ref.
- post_review: status complete or pending; complete also requires review_ref and defects_linked_to_pre_gap (nonnegative integer).

Use the following shape, with every placeholder replaced by verified facts and **all three workflows provided**:

~~~json
{
  "protocol_version": 1,
  "origin": "live_omp",
  "pilot_id": "<real-operator-pilot-id>",
  "cases": [
    {
      "workflow": "wf_quick_update",
      "trials": {
        "baseline": {
          "run_id": "<actual-OMP-run>", "policy_ref": "<before-policy-commit>",
          "approved_plan_fingerprint": "<hash>", "source_snapshot_fingerprint": "<hash>",
          "provider": "<provider>", "model": "<model>", "runtime_version": "<version>",
          "approved_scope_ref": "<scope-ref>", "trace_ref": "<session-trace-ref>",
          "pre_manifest_ref": "<manifest-ref>", "pre_report_ref": "<report-ref>",
          "usage_ref": "<usage-evidence-ref>", "timing_ref": "<monotonic-evidence-ref>",
          "artifact_evidence_ref": "<test-only-diff-ref>",
          "approved_core_ids": ["PRE-O-001"], "accounted_core_ids": ["PRE-O-001"],
          "pre_status": "baseline_ready",
          "metrics": {"input_tokens": null, "output_tokens": null, "wall_ms": null, "runner_ms": null},
          "read_paths": null, "initial_read_targets": null,
          "test_artifact_actions": [], "post_review": {"status": "pending"}
        },
        "optimized": "<same object shape with actual optimized trial>"
      }
    }
  ]
}
~~~

**The example is deliberately incomplete and cannot be used as evidence.** Complete both trial objects and all three cases. When artifact creation data is unknown, do not use [] to mean unknown: the sample is not ready for comparison. No fabricated zero values or estimated tokens.

## Commands

~~~bash
python .agents/scripts/evaluate_pre_efficiency_pilot.py --evidence pre-efficiency-evidence.json
python .agents/scripts/evaluate_pre_efficiency_pilot.py --evidence pre-efficiency-evidence.json --strict
python -m unittest discover -s .agents/tests -p test_pre_efficiency_pilot.py -v
~~~

The evaluator reports **optimized minus baseline** per workflow for input/output tokens, PRE wall time, runner time, read fanout outside verified initial targets, newly created test methods/files and incidental helper tests. Null means unmeasured, not zero. Comparisons are rejected when plan, snapshot, model, provider, runtime, approved scope or obligation set differ. Missing POST review marks false-negative risk unresolved.

**Trust boundary:** structure checks cannot authenticate trace refs. Even valid JSON returns activation_allowed: false, live_runtime_certified: false and savings_verified: false. Synthetic CI fixtures validate the evaluator only. Operator must independently review raw logs, canonical artifacts, and POST/review quality.

## Acceptance, activation and rollback

Accept the policy only with **three observed, comparable and externally reviewed live pairs**: every mandatory PRE obligation accounted for, **zero** new incidental supporting-method tests, no unapproved scope/test changes, no unacceptable downstream missing behavior, and meaningful observed efficiency gain **or documented evidence-backed explanations for deviations**. Never claim an exact saving percentage without corresponding real usage records. A failed or blocked run remains visible and must not be misreported as improved coverage.

Keep single-tester PRE and existing gates. Activation decisions require separate review/approval; the tool **never** activates anything. If live evidence shows harmful regression, revert the targeted planner/orchestrator/tester instructions (and separately review validator false positives), without rewriting approved plans, historic tests, or evidence.
