"""Synthetic protocol fixtures ONLY. These do not certify live OMP concurrency."""
from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from validate_pre_partition_pilot import validate, WORKFLOWS


def trial(wf: str, mode: str) -> dict:
    is_parallel = mode == "parallel"
    begin, end = 100_000_000, 300_000_000 if is_parallel else 500_000_000
    run = f"{wf}-{mode}"
    workers = []
    specs = [(120_000_000, 235_000_000), (135_000_000, 255_000_000)] if is_parallel else [(120_000_000, 400_000_000)]
    for i, (start, stop) in enumerate(specs):
        workers.append({
            "session_id": f"{run}-tester-{i}",
            "role": "tester",
            "parent_session_id": wf,
            "workspace_root": f"/tmp/{run}-workspace-{i}",
            "started_ns": start,
            "ended_ns": stop,
            "timebase_id": f"{run}-clock",
            "context_preflight_ref": f"context:{run}-{i}",
            "provider_trace_ref": f"trace:{run}-{i}",
        })
    evidence = {
        "source_snapshot_ref": f"snapshot-ref:{wf}",
        "approval_ref": f"approval:{wf}",
        "effective_scope_ref": f"scope:{wf}",
        "context_gate_ref": f"gate:{wf}",
        "runtime_probe_ref": f"probe:{wf}",
        "final_tests_passed_from_pre": False,
        "post_selector_unchanged": True,
        "canonical_artifacts_serialization_checked": True,
        "baseline_ready_event_count": 1,
    }
    if is_parallel:
        evidence.update({
            "preflight_status": "dispatch_preflight_passed",
            "postflight_status": "partial_worker_deltas_validated",
            "prepare_status": "ready_for_tester_integration",
            "finalize_status": "canonical_ready_for_orchestrator_gate",
            "stage3_dispatch_authorized": False,
            "stage4_transition_authorized": False,
            "verified_isolation_ref": f"isolation:{wf}",
        })
    return {
        "run_id": run,
        "mode": mode,
        "workflow_id": wf,
        "snapshot_fingerprint": f"fingerprint:{wf}",
        "plan_fingerprint": f"plan:{wf}",
        "approved_plan_ref": f"verified-plan:{wf}",
        "provider": "omp",
        "runtime_version": "fixture-omp",
        "timebase_id": f"{run}-clock",
        "runtime_trace_ref": f"trace:{run}",
        "canonical_manifest_ref": f"manifest:{run}",
        "canonical_report_ref": f"report:{run}",
        "started_ns": begin,
        "ended_ns": end,
        "workers": workers,
        "evidence": evidence,
        "usage": {
            "input_tokens": 1000,
            "output_tokens": 300,
            "api_calls": 6 if is_parallel else 4,
            "cost_usd": "0.13" if is_parallel else "0.10",
            "usage_evidence_ref": f"usage:{run}",
        },
    }


def example():
    return {
        "protocol_version": 1,
        "origin": "live_omp",
        "pilot_id": "synthetic-protocol-only",
        "source_revision": "fixture-only",
        "external_review": {
            "provider_trace_inspected": True,
            "canonical_artifacts_inspected": True,
            "operator": "fixture-author",
            "review_ref": "fixture-non-authentic-review",
        },
        "cases": [
            {"workflow": wf, "pre_source_state": source,
             "trials": {"single": trial(wf, "single"),
                        "parallel": trial(wf, "parallel")}}
            for wf, source in WORKFLOWS.items()
        ],
        "failure_probes": [
            {"condition": name, "fallback": "single_tester_pre",
             "parallel_workers_started": False,
             "partial_baseline_ready_emitted": False,
             "raw_trace_ref": f"negative-fixture:{name}"}
            for name in sorted(("judge_unavailable", "workspace_isolation_missing",
                                "provider_concurrency_missing"))
        ],
    }


class PilotAcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.pilot = example()

    def check(self):
        return validate(self.pilot)

    def assert_failure(self, phrase):
        outcome = self.check()
        self.assertEqual(outcome["status"], "not_ready")
        self.assertFalse(outcome["activation_allowed"])
        self.assertTrue(any(phrase in msg for msg in outcome["errors"]), outcome["errors"])

    def test_schema_complete_but_never_runtime_certified(self):
        r = self.check()
        self.assertEqual(r["status"], "pilot_evidence_structurally_complete", r["errors"])
        self.assertFalse(r["runtime_certified"])
        self.assertFalse(r["activation_allowed"])
        self.assertFalse(r["dispatch_authorized"])
        self.assertFalse(r["baseline_ready"])
        self.assertTrue(r["requires_external_trace_review"])

    def test_metrics_calculated_from_trial_clock_and_recorded_cost(self):
        result = self.check()
        metric = result["metrics"]["wf_feature_development"]
        self.assertEqual(metric["single_wall_ms"], 400)
        self.assertEqual(metric["parallel_wall_ms"], 200)
        self.assertEqual(metric["speedup"], 2)
        self.assertEqual(metric["cost_delta_usd"], "0.03")

    def test_fixture_origin_is_not_live_evidence(self):
        self.pilot["origin"] = "fixture"
        self.assert_failure("not real runtime certification")

    def test_missing_external_review_rejected(self):
        self.pilot["external_review"]["provider_trace_inspected"] = False
        self.assert_failure("external raw-trace")

    def test_missing_workflow_rejected(self):
        self.pilot["cases"].pop()
        self.assert_failure("four supported workflow")

    def test_duplicate_workflow_rejected(self):
        self.pilot["cases"][1] = copy.deepcopy(self.pilot["cases"][0])
        self.assert_failure("duplicate workflow")

    def test_code_review_requires_remediation_source(self):
        self.pilot["cases"][3]["pre_source_state"] = "implementation"
        self.assert_failure("invalid PRE source state")

    def test_snapshot_drift_between_matched_trials(self):
        self.pilot["cases"][0]["trials"]["parallel"]["snapshot_fingerprint"] = "other"
        self.assert_failure("identical approved input")

    def test_plan_drift_between_matched_trials(self):
        self.pilot["cases"][0]["trials"]["parallel"]["plan_fingerprint"] = "other"
        self.assert_failure("identical approved input")

    def test_approved_scope_drift_between_control_and_parallel(self):
        self.pilot["cases"][0]["trials"]["parallel"]["evidence"]["effective_scope_ref"] = "different"
        self.assert_failure("identical approved input")

    def test_approval_drift_between_control_and_parallel(self):
        self.pilot["cases"][0]["trials"]["parallel"]["evidence"]["approval_ref"] = "different"
        self.assert_failure("identical approved input")

    def test_cross_trial_reused_tester_session_rejected(self):
        p = self.pilot["cases"][0]["trials"]
        p["parallel"]["workers"][0]["session_id"] = p["single"]["workers"][0]["session_id"]
        self.assert_failure("session reused between pilot trials")

    def test_provider_drift_between_control_and_parallel(self):
        self.pilot["cases"][0]["trials"]["parallel"]["runtime_version"] = "different"
        self.assert_failure("provider/runtime changed")

    def test_missing_second_sibling_rejected(self):
        self.pilot["cases"][0]["trials"]["parallel"]["workers"].pop()
        self.assert_failure("expected 2 canonical tester")

    def test_sequential_worker_timing_rejected(self):
        first, second = self.pilot["cases"][0]["trials"]["parallel"]["workers"]
        first["ended_ns"] = 135_000_000
        second["started_ns"] = 150_000_000
        self.assert_failure("no observed overlap")

    def test_identical_worker_session_id_rejected(self):
        p = self.pilot["cases"][0]["trials"]["parallel"]["workers"]
        p[1]["session_id"] = p[0]["session_id"]
        self.assert_failure("duplicate session ID")

    def test_wrong_parent_not_sibling_rejected(self):
        self.pilot["cases"][0]["trials"]["parallel"]["workers"][1]["parent_session_id"] = "nested"
        self.assert_failure("not a direct sibling")

    def test_child_context_gate_missing(self):
        self.pilot["cases"][0]["trials"]["parallel"]["workers"][1]["context_preflight_ref"] = ""
        self.assert_failure("child context gate")

    def test_worker_clock_domain_not_shared(self):
        self.pilot["cases"][0]["trials"]["parallel"]["workers"][0]["timebase_id"] = "foreign-clock"
        self.assert_failure("clock domain differs")

    def test_workspace_collision(self):
        w = self.pilot["cases"][0]["trials"]["parallel"]["workers"]
        w[1]["workspace_root"] = w[0]["workspace_root"]
        self.assert_failure("workspace collision")

    def test_missing_postflight_rejected(self):
        self.pilot["cases"][0]["trials"]["parallel"]["evidence"]["postflight_status"] = "not_verified"
        self.assert_failure("guarded artifact chain")

    def test_missing_integration_rejected(self):
        self.pilot["cases"][0]["trials"]["parallel"]["evidence"]["finalize_status"] = "not_ready"
        self.assert_failure("guarded artifact chain")

    def test_pre_does_not_count_as_final_test_evidence(self):
        self.pilot["cases"][0]["trials"]["parallel"]["evidence"]["final_tests_passed_from_pre"] = True
        self.assert_failure("PRE/POST evidence boundary")

    def test_duplicate_baseline_ready_rejected(self):
        self.pilot["cases"][0]["trials"]["single"]["evidence"]["baseline_ready_event_count"] = 2
        self.assert_failure("exactly-once PRE event")

    def test_missing_canonical_serialization_review(self):
        self.pilot["cases"][0]["trials"]["parallel"]["evidence"]["canonical_artifacts_serialization_checked"] = False
        self.assert_failure("canonical artifacts")

    def test_parallel_cannot_claim_stage3_execution_permission(self):
        self.pilot["cases"][0]["trials"]["parallel"]["evidence"]["stage3_dispatch_authorized"] = True
        self.assert_failure("guarded artifact chain")

    def test_missing_isolation_provenance(self):
        self.pilot["cases"][0]["trials"]["parallel"]["evidence"]["verified_isolation_ref"] = ""
        self.assert_failure("workspace isolation")

    def test_unsafe_negative_probe(self):
        self.pilot["failure_probes"][0]["parallel_workers_started"] = True
        self.assert_failure("unsafe or unaudited fallback")

    def test_missing_negative_probe(self):
        self.pilot["failure_probes"].pop()
        self.assert_failure("missing mandatory")

    def test_nonfinite_cost_rejected(self):
        self.pilot["cases"][0]["trials"]["single"]["usage"]["cost_usd"] = "NaN"
        self.assert_failure("cost_usd")

    def test_missing_token_usage_provenance(self):
        self.pilot["cases"][0]["trials"]["parallel"]["usage"]["usage_evidence_ref"] = ""
        self.assert_failure("token/cost provenance")

    def test_malformed_bool_timestamp_rejected(self):
        self.pilot["cases"][0]["trials"]["parallel"]["started_ns"] = True
        self.assert_failure("monotonic wall-clock interval")

    def test_malformed_root_evidence_rejected(self):
        self.assertEqual(validate([])["status"], "not_ready")

    def test_reused_trial_run_id_rejected(self):
        p = self.pilot["cases"][0]["trials"]
        p["parallel"]["run_id"] = p["single"]["run_id"]
        self.assert_failure("run_id reused")


if __name__ == "__main__":
    unittest.main()
