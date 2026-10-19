"""Stage-4 normalized partial/canonical PRE aggregation acceptance tests."""
from __future__ import annotations

import copy
import shutil
import sys
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import test_pre_partition_dispatch as prior_fixtures
from validate_pre_partition_dispatch import validate_post
from validate_pre_partition_aggregation import prepare, finalize, digest


class PrePartitionAggregationTests(unittest.TestCase):
    def setUp(self):
        fx = prior_fixtures.PrePartitionDispatchTests()
        fx.setUp()
        self.addCleanup(fx.doCleanups)
        self.fx = fx
        self.plan, self.policy, self.dispatch = fx.plan, fx.policy, fx.dispatch
        for m in self.plan["verification_mapping"]:
            m["expected_result"] = f"approved expectation for {m['pre_obligation_id']}"
        # A mapping change changes the fingerprint; repin all matching identities.
        from validate_pre_partition_proposal import validate as norm
        fingerprint = norm(self.plan)[0]["mapping_fingerprint"]
        self.policy["plan_fingerprint"] = fingerprint
        self.dispatch["plan_fingerprint"] = fingerprint
        self.dispatch["source_snapshot_ref"] = "wf-pre-demo-pre-baseline.json"
        self.preflight = fx.check()
        self.assertTrue(self.preflight["preflight_passed"], self.preflight["errors"])
        self.entries = []
        self.partials = {"workflow_id": self.dispatch["workflow_id"],
                         "plan_fingerprint": fingerprint,
                         "source_snapshot_fingerprint": self.dispatch["source_snapshot_fingerprint"],
                         "partition_revision": 0,
                         "pre_test_execution_plan_ref": self.dispatch["pre_test_execution_plan_ref"],
                         "workers": []}
        for i, worker in enumerate(self.dispatch["workers"], 1):
            relative = f"tests/owned_{i}/test_spec.py"
            target = Path(worker["workspace_root"]) / relative
            target.parent.mkdir(parents=True)
            target.write_text(f"def test_case_{i}(): pass\n")
            oid = worker["obligation_ids"][0]
            vp = self.plan["verification_mapping"][i-1]["requirement_or_case_ids"]
            entry = {"artifact_id": f"PRE-A{i}", "obligation_ids": [oid],
                     "requirement_or_case_ids": list(vp),
                     "path": relative, "command": f"python -m unittest tests.owned_{i}.test_spec",
                     "cwd": ".", "surface": "unit",
                     "expected_result": self.plan["verification_mapping"][i-1]["expected_result"],
                     "assertion_refs": [f"assertion:{oid}"], "spec_ref": "approved:spec"}
            self.entries.append(entry)
            observation = {"artifact_id": f"PRE-A{i}", "requirement_or_case_ids": list(vp),
                           "observation": "expected_red", "reason": "behavioral_mismatch",
                           "diagnostic": f"unimplemented behavior {i}", "command": entry["command"],
                           "exit_code": 1, "evidence_refs": [f"run:worker-{i}"]}
            self.partials["workers"].append({
                "worker_id": worker["worker_id"],
                "partition_id": worker["partition_id"],
                "obligation_ids": [oid], "status": "ready",
                "source_snapshot_fingerprint": self.dispatch["source_snapshot_fingerprint"],
                "plan_fingerprint": fingerprint, "partition_revision": 0,
                "pre_test_execution_plan_ref": self.dispatch["pre_test_execution_plan_ref"],
                "context_preflight": {"verified": True, "evidence_ref": f"gate-{i}"},
                "partial_outputs": copy.deepcopy(worker["partial_outputs"]),
                "manifest_entries": [entry], "observations": [observation],
                "artifact_changes": [{"path": relative, "action": "create",
                                      "reason": "approved spec baseline"}], "blockers": [],
            })
        self.postflight = validate_post(self.plan, self.policy, self.dispatch, self.preflight)
        self.assertTrue(self.postflight["postflight_passed"], self.postflight["errors"])

    def call_prepare(self, live=True):
        return prepare(self.plan, self.policy, self.dispatch, self.preflight,
                       self.postflight, self.partials, verify_live=live)

    def assert_prepare_rejected(self, contains=None):
        result = self.call_prepare()
        self.assertEqual(result["status"], "not_ready", result)
        self.assertIsNone(result["transition_candidate"])
        if contains:
            self.assertIn(contains, " | ".join(result["errors"]))
        return result

    def integrate(self):
        prepared = self.call_prepare()
        self.assertEqual(prepared["status"], "ready_for_tester_integration", prepared)
        for record in self.partials["workers"]:
            for entry in record["manifest_entries"]:
                relative = entry["path"]
                src = Path(self.dispatch["workers"][int(record["partition_id"][-2:])-1]["workspace_root"]) / relative
                target = self.fx.source / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, target)
        flat_entries = copy.deepcopy(self.entries)
        obs = [copy.deepcopy(record["observations"][0]) for record in self.partials["workers"]]
        canonical = {
            "workflow_id": self.dispatch["workflow_id"],
            "partition_revision": 0,
            "plan_fingerprint": self.dispatch["plan_fingerprint"],
            "source_snapshot_fingerprint": self.dispatch["source_snapshot_fingerprint"],
            "manifest_ref": "canonical-base-spec-manifest.json",
            "report_ref": "canonical-pre-test-report.md",
            "manifest": {"workflow_id": self.dispatch["workflow_id"],
                         "verification_plan_ref": self.dispatch["verification_plan_ref"],
                         "source_snapshot_ref": self.dispatch["source_snapshot_ref"],
                         "zero_obligation_rationale": None,
                         "entries": flat_entries},
            "pre_test_report": {"status": "ready",
                                "pre_test_execution_plan_ref": self.dispatch["pre_test_execution_plan_ref"],
                                "manifest_ref": "canonical-base-spec-manifest.json",
                                "source_snapshot_ref": self.dispatch["source_snapshot_ref"],
                                "observations": obs, "artifact_changes": [],
                                "blockers": []},
            "integration": {"performed_by": "tester",
                            "context_preflight": {"verified": True, "evidence_ref": "gate-integration"},
                            "integration_evidence_ref": "integration:change-record",
                            "artifact_changes": [
                                {"path": e["path"], "action": "create"} for e in flat_entries
                            ],
                            "reruns": []},
            "transition_guard": {"current_state": "PRE_IMPLEMENT_TESTING",
                                 "source_state": "implementation",
                                 "baseline_ready_events_for_cycle": 0},
        }
        return prepared, canonical

    def call_finalize(self, prepared, canonical):
        return finalize(self.plan, self.policy, self.dispatch, self.preflight,
                        self.postflight, self.partials, prepared, canonical)

    def assert_finalize_rejected(self, prepared, canonical, contains):
        result = self.call_finalize(prepared, canonical)
        self.assertEqual(result["status"], "not_ready", result)
        self.assertIn(contains, " | ".join(result["errors"]))
        self.assertFalse(result["baseline_ready"])
        self.assertFalse(result["transition_authorized"])

    def test_prepare_valid_not_baseline_ready(self):
        result = self.call_prepare()
        self.assertEqual(result["status"], "ready_for_tester_integration", result)
        self.assertFalse(result["baseline_ready"])
        self.assertIsNone(result["transition_candidate"])
        self.assertEqual(result["approved_obligation_ids"], ["PRE-O-001", "PRE-O-002"])

    def test_prepare_supports_wrapped_verification_plan(self):
        self.plan = {"verification_plan": self.plan}
        result = self.call_prepare()
        self.assertEqual(result["status"], "ready_for_tester_integration", result)

    def test_prepare_rejects_malformed_obligation_ids(self):
        self.partials["workers"][0]["obligation_ids"] = [{"bad": "object"}]
        self.assert_prepare_rejected("assigned obligations mismatch")

    def test_prepare_rejects_malformed_entry_obligation_ids(self):
        self.partials["workers"][0]["manifest_entries"][0]["obligation_ids"] = [{"bad": "object"}]
        self.assert_prepare_rejected("invalid obligation ownership")

    def test_prepare_rejects_malformed_preflight_baseline(self):
        self.preflight["baseline"] = None
        self.assert_prepare_rejected("preflight identity invalid")

    def test_prepare_rejects_boolean_as_pass_exit_code(self):
        observation = self.partials["workers"][0]["observations"][0]
        observation["observation"] = "passed"
        observation["exit_code"] = False
        self.assert_prepare_rejected("passed PRE observation missing")

    def test_prepare_rejects_missing_obligation_mapping(self):
        self.partials["workers"][0]["manifest_entries"] = []
        self.assert_prepare_rejected("missing per-obligation coverage")

    def test_prepare_rejects_extra_obligation(self):
        self.partials["workers"][0]["manifest_entries"][0]["obligation_ids"] = ["PRE-O-002"]
        self.assert_prepare_rejected("invalid obligation ownership")

    def test_prepare_rejects_wrong_expected_result(self):
        self.partials["workers"][0]["manifest_entries"][0]["expected_result"] = "weaker"
        self.assert_prepare_rejected("expected result/trace altered")

    def test_prepare_rejects_untraced_assertion(self):
        self.partials["workers"][0]["manifest_entries"][0]["assertion_refs"] = []
        self.assert_prepare_rejected("missing assertion references")

    def test_prepare_rejects_duplicate_manifest_id(self):
        self.partials["workers"][1]["manifest_entries"][0]["artifact_id"] = "PRE-A1"
        self.assert_prepare_rejected("duplicate/invalid artifact_id")

    def test_prepare_rejects_missing_observation(self):
        self.partials["workers"][1]["observations"] = []
        self.assert_prepare_rejected("invalid observation correlation")

    def test_prepare_rejects_observation_case_trace_mismatch(self):
        self.partials["workers"][0]["observations"][0]["requirement_or_case_ids"] = ["VP-OTHER"]
        self.assert_prepare_rejected("observation trace/command mismatch")

    def test_prepare_rejects_observation_command_mismatch(self):
        self.partials["workers"][1]["observations"][0]["command"] = "unapproved command"
        self.assert_prepare_rejected("observation trace/command mismatch")

    def test_prepare_rejects_fake_pass(self):
        self.partials["workers"][1]["observations"][0]["observation"] = "passed"
        self.assert_prepare_rejected("passed PRE observation missing execution evidence")

    def test_prepare_accepts_planned_missing_contract(self):
        obs = self.partials["workers"][0]["observations"][0]
        obs["reason"] = "planned_missing_contract"
        obs["exit_code"] = None
        self.assertEqual(self.call_prepare()["status"], "ready_for_tester_integration")

    def test_prepare_rejects_bogus_expected_red(self):
        self.partials["workers"][0]["observations"][0]["diagnostic"] = ""
        self.assert_prepare_rejected("invalid expected_red rationale")

    def test_prepare_rejects_unexplained_not_executed(self):
        obs = self.partials["workers"][0]["observations"][0]
        obs.update({"observation": "not_executed", "diagnostic": ""})
        self.assert_prepare_rejected("not_executed requires")

    def test_prepare_rejects_stale_snapshot(self):
        self.partials["workers"][1]["source_snapshot_fingerprint"] = "stale"
        self.assert_prepare_rejected("stale partial worker evidence")

    def test_prepare_rejects_stale_postflight_worker_delta(self):
        self.postflight["worker_deltas"][0]["changed_paths"] = []
        self.assert_prepare_rejected("recorded postflight differs")

    def test_prepare_rejects_new_original_source_changes(self):
        (self.fx.source / "app.py").write_text("modified after workers\n")
        self.assert_prepare_rejected("live postflight failed")

    def test_prepare_rejects_context_preflight_missing(self):
        self.partials["workers"][0]["context_preflight"]["verified"] = False
        self.assert_prepare_rejected("context-preflight receipt")

    def test_prepare_rejects_cross_owner_artifact_delta(self):
        self.partials["workers"][0]["artifact_changes"][0]["path"] = "tests/owned_2/x.py"
        self.assert_prepare_rejected("out-of-scope partial artifact change")

    def test_prepare_rejects_unattributed_filesystem_delta(self):
        self.partials["workers"][0]["artifact_changes"] = []
        self.assert_prepare_rejected("unattributed worker filesystem delta")

    def test_prepare_rejects_missing_worker_partial(self):
        self.partials["workers"] = self.partials["workers"][:1]
        self.assert_prepare_rejected("exactly two complete")

    def test_prepare_retry_only_failed_worker_when_test_artifact_blocker(self):
        failed = self.partials["workers"][0]
        failed["status"] = "failed"
        failed["blockers"] = [{"classification": "test_artifact", "detail": "invalid assertion",
                               "evidence_ref": "run-1"}]
        result = self.call_prepare()
        self.assertEqual(result["recovery"], "targeted_worker_retry")
        self.assertEqual(result["retry_worker_id"], "worker-1")

    def test_prepare_spec_gap_returns_revision(self):
        self.partials["workers"][0]["status"] = "blocked"
        self.partials["workers"][0]["blockers"] = [
            {"classification": "verification_plan_gap", "detail": "missing behavior",
             "evidence_ref": "spec:issue"}]
        self.assertEqual(self.call_prepare()["recovery"], "spec_revision")

    def test_prepare_environment_blocker(self):
        self.partials["workers"][1]["status"] = "blocked"
        self.partials["workers"][1]["blockers"] = [
            {"classification": "environment_or_tooling", "detail": "db missing",
             "evidence_ref": "runtime:db"}]
        self.assertEqual(self.call_prepare()["recovery"], "pre_testing_blocked")

    def test_finalize_canonical_ready_only_as_candidate(self):
        prepared, canonical = self.integrate()
        result = self.call_finalize(prepared, canonical)
        self.assertEqual(result["status"], "canonical_ready_for_orchestrator_gate", result)
        self.assertEqual(result["transition_candidate"], "baseline_ready")
        self.assertFalse(result["transition_authorized"])
        self.assertFalse(result["baseline_ready"])

    def test_finalize_rejects_fake_canonical_pass(self):
        prepared, canonical = self.integrate()
        canonical["pre_test_report"]["observations"][0]["observation"] = "passed"
        self.assert_finalize_rejected(prepared, canonical, "changed observation missing integration rerun")

    def test_finalize_rejects_unapproved_expected_result(self):
        prepared, canonical = self.integrate()
        canonical["manifest"]["entries"][0]["expected_result"] = "weaker"
        self.assert_finalize_rejected(prepared, canonical, "canonical manifest differs")

    def test_finalize_rejects_missing_one_artifact(self):
        prepared, canonical = self.integrate()
        canonical["manifest"]["entries"].pop()
        self.assert_finalize_rejected(prepared, canonical, "canonical manifest differs")

    def test_finalize_rejects_duplicated_observation(self):
        prepared, canonical = self.integrate()
        canonical["pre_test_report"]["observations"].append(
            copy.deepcopy(canonical["pre_test_report"]["observations"][0]))
        self.assert_finalize_rejected(prepared, canonical, "canonical observations not one-to-one")

    def test_finalize_rejects_orchestrator_owned_integration(self):
        prepared, canonical = self.integrate()
        canonical["integration"]["performed_by"] = "orchestrator"
        self.assert_finalize_rejected(prepared, canonical, "tester-owned")

    def test_finalize_rejects_original_production_delta(self):
        prepared, canonical = self.integrate()
        (self.fx.source / "app.py").write_text("prod mutation\n")
        self.assert_finalize_rejected(prepared, canonical, "outside approved tests")

    def test_finalize_rejects_missing_integrated_worker_artifact(self):
        prepared, canonical = self.integrate()
        (self.fx.source / self.entries[1]["path"]).unlink()
        self.assert_finalize_rejected(prepared, canonical, "actual integrated source delta differs")

    def test_finalize_rejects_reconciliation_without_rerun(self):
        prepared, canonical = self.integrate()
        (self.fx.source / self.entries[0]["path"]).write_text("reconciled assertion\n")
        self.assert_finalize_rejected(prepared, canonical, "require rerun of all PRE checks")

    def test_finalize_allows_reconciliation_with_complete_reruns(self):
        prepared, canonical = self.integrate()
        (self.fx.source / self.entries[0]["path"]).write_text("reconciled assertion\n")
        canonical["integration"]["reruns"] = [
            {"artifact_id": o["artifact_id"], "observation": o,
             "evidence_refs": [f"integration-rerun-{o['artifact_id']}"]}
            for o in canonical["pre_test_report"]["observations"]]
        result = self.call_finalize(prepared, canonical)
        self.assertEqual(result["status"], "canonical_ready_for_orchestrator_gate", result)

    def test_finalize_rejects_worker_artifact_changed_after_prepare(self):
        prepared, canonical = self.integrate()
        worker = self.dispatch["workers"][0]
        (Path(worker["workspace_root"]) / self.entries[0]["path"]).write_text("tampered after prepare\\n")
        self.assert_finalize_rejected(prepared, canonical, "worker output changed after prepare")

    def test_finalize_rejects_unmerged_worker_artifact_even_if_report_claims_none(self):
        prepared, canonical = self.integrate()
        missing = self.fx.source / self.entries[0]["path"]
        missing.unlink()
        canonical["integration"]["artifact_changes"] = [canonical["integration"]["artifact_changes"][1]]
        self.assert_finalize_rejected(prepared, canonical, "worker artifact omitted from canonical integration")

    def test_finalize_rejects_dispatch_scope_change_after_prepare(self):
        prepared, canonical = self.integrate()
        self.dispatch["approved_test_paths"] = ["tests", "src"]
        self.assert_finalize_rejected(prepared, canonical, "stale/missing verified prepare barrier")

    def test_finalize_rejects_policy_reassignment_after_prepare(self):
        prepared, canonical = self.integrate()
        self.policy["effective_partitions"][0]["obligation_ids"] = ["PRE-O-001", "PRE-O-002"]
        self.assert_finalize_rejected(prepared, canonical, "stale/missing verified prepare barrier")

    def test_finalize_rejects_preflight_baseline_change_after_prepare(self):
        prepared, canonical = self.integrate()
        self.preflight["baseline"]["source_files"]["app.py"] = "0" * 64
        self.assert_finalize_rejected(prepared, canonical, "stale/missing verified prepare barrier")

    def test_finalize_rejects_stale_prepare(self):
        prepared, canonical = self.integrate()
        prepared["partials_digest"] = "invalidated"
        self.assert_finalize_rejected(prepared, canonical, "stale/missing verified prepare barrier")

    def test_finalize_rejects_duplicate_ready_transition(self):
        prepared, canonical = self.integrate()
        canonical["transition_guard"]["baseline_ready_events_for_cycle"] = 1
        self.assert_finalize_rejected(prepared, canonical, "duplicate baseline event")

    def test_finalize_rejects_wrong_snapshot_artifact_ref(self):
        prepared, canonical = self.integrate()
        canonical["manifest"]["source_snapshot_ref"] = self.dispatch["source_snapshot_fingerprint"]
        self.assert_finalize_rejected(prepared, canonical, "canonical PRE identity/status")

    def test_finalize_rejects_unapproved_status(self):
        prepared, canonical = self.integrate()
        canonical["pre_test_report"]["status"] = "failed"
        self.assert_finalize_rejected(prepared, canonical, "canonical PRE identity/status")

    def test_finalize_rejects_unknown_rerun_artifact(self):
        prepared, canonical = self.integrate()
        canonical["integration"]["reruns"] = [{"artifact_id": "unknown", "observation": {},
                                                 "evidence_refs": ["source"]}]
        self.assert_finalize_rejected(prepared, canonical, "unknown integration rerun")


if __name__ == "__main__":
    unittest.main()
