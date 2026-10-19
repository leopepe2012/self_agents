"""Stage 3: actual-file PRE partition dispatch preflight acceptance tests."""
from __future__ import annotations
import hashlib
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from validate_pre_partition_dispatch import validate, validate_post
from validate_pre_partition_proposal import validate as normalize


class PrePartitionDispatchTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        parent = Path(self.temp.name)
        self.source = parent / "origin"
        self.source.mkdir()
        (self.source / "app.py").write_text("def main(): return 0\n")
        (self.source / "tests").mkdir()
        (self.source / "tests" / "a.py").write_text("def test_a(): pass\n")
        (self.source / "tests" / "b.py").write_text("def test_b(): pass\n")
        (self.source / "UNTRACKED.txt").write_text("pre-existing untracked note\n")
        self.roots = [parent / "worker-a", parent / "worker-b"]
        for root in self.roots:
            shutil.copytree(self.source, root)
        self.plan = {"verification_mapping": [
            {"pre_obligation_id": "PRE-O-001", "requirement_or_case_ids": ["VP-001"],
             "artifact_action": "reuse"},
            {"pre_obligation_id": "PRE-O-002", "requirement_or_case_ids": ["VP-002"],
             "artifact_action": "reuse"}],
            "pre_test_partition_proposal": {
                "partitions": [{"id": "PRE-P01", "obligation_ids": ["PRE-O-001"]},
                               {"id": "PRE-P02", "obligation_ids": ["PRE-O-002"]}]}}
        self.fingerprint = normalize(self.plan)[0]["mapping_fingerprint"]
        files = []
        for relative, origin in (("app.py", "modified"), ("tests/a.py", "tracked"),
                                 ("tests/b.py", "tracked"), ("UNTRACKED.txt", "untracked")):
            files.append({"path": relative,
                          "sha256": hashlib.sha256((self.source / relative).read_bytes()).hexdigest(),
                          "origin": origin})
        canonical = json.dumps(sorted(files, key=lambda item: item["path"]),
                               sort_keys=True, separators=(",", ":"))
        self.snapshot_id = hashlib.sha256(canonical.encode()).hexdigest()
        self.policy = {"status": "two_partition_candidate",
                       "dispatch_authorized": False, "scope_modified": False,
                       "plan_fingerprint": self.fingerprint,
                       "source_snapshot_fingerprint": self.snapshot_id,
                       "partition_revision": 0,
                       "effective_partitions": self.plan["pre_test_partition_proposal"]["partitions"]}
        self.dispatch = {"workflow_id": "wf-pre-demo", "phase": "PRE_IMPLEMENT_TESTING",
                         "source_state": "implementation",
                         "verification_plan_ref": "approved-vp-ref",
                         "approved_scope_ref": "approval-1",
                         "pre_test_execution_plan_ref": "pre-execution-ref",
                         "plan_fingerprint": self.fingerprint,
                         "source_snapshot_fingerprint": self.snapshot_id,
                         "partition_revision": 0,
                         "source_root": str(self.source),
                         "approved_test_paths": ["tests"],
                         "source_snapshot": {"fingerprint": self.snapshot_id,
                                             "complete": True,
                                             "includes_preexisting_changes": True,
                                             "untracked_inventory_complete": True,
                                             "files": files},
                         "runtime_capability": {
                             "provider": "omp",
                             "runtime_version": "fixture-runtime",
                             "same_role_concurrency": "verified",
                             "workspace_isolation": "verified",
                             "probe_evidence_ref": "fixture-only-runtime-probe",
                             "checked_snapshot_fingerprint": self.snapshot_id},
                         "workers": []}
        for index, root in enumerate(self.roots, 1):
            wid, pid, oid = f"worker-{index}", f"PRE-P{index:02}", f"PRE-O-{index:03}"
            self.dispatch["workers"].append({
                "worker_id": wid, "agent_type": "tester",
                "profile": "pre_partition_worker", "parent_state": "PRE_IMPLEMENT_TESTING",
                "partition_id": pid, "obligation_ids": [oid],
                "workspace_root": str(root),
                "source_state": "implementation",
                "source_snapshot_fingerprint": self.snapshot_id,
                "pre_test_execution_plan_ref": "pre-execution-ref",
                "context_gate": {"repository_root": str(root),
                                 "required": True, "inherit_parent_gate": False,
                                 "receipt_required": True},
                "mutation_boundary": {"ownership": "test_only",
                                      "write_intent": "test_artifacts",
                                      "baseline_required": True,
                                      "approved_scope_ref": "approval-1",
                                      "workspace_baseline_ref": f"baseline-{index}",
                                      "allowed_test_paths": [f"tests/owned_{index}"]},
                "partial_outputs": {"manifest_ref": f"partial-{index}-manifest",
                                    "report_ref": f"partial-{index}-report"},
                "resource_inventory_complete": True,
                "resources": [{"id": "shared-test-db", "access": "mutable",
                               "isolation_ref": f"test-db-namespace-{index}"}]})

    def check(self):
        return validate(self.plan, self.policy, self.dispatch)

    def assert_fallback(self, snippet):
        result = self.check()
        self.assertFalse(result["preflight_passed"])
        self.assertFalse(result["dispatch_authorized"])
        self.assertTrue(any(snippet in message for message in result["errors"]),
                        result["errors"])

    def test_valid_snapshot_but_still_not_dispatch_authority(self):
        result = self.check()
        self.assertEqual(result["status"], "dispatch_preflight_passed", result["errors"])
        self.assertTrue(result["preflight_passed"])
        self.assertFalse(result["dispatch_authorized"])
        self.assertNotIn("baseline_ready", json.dumps(result))

    def test_missing_dirty_file_from_worker(self):
        (self.roots[0] / "UNTRACKED.txt").unlink()
        self.assert_fallback("workspace snapshot diverges")

    def test_original_source_changed_after_capture(self):
        (self.source / "app.py").write_text("modified after snapshot\n")
        self.assert_fallback("original effective source snapshot diverges")

    def test_additional_untracked_worker_file_rejected(self):
        (self.roots[1] / "unexpected.tmp").write_text("surprise")
        self.assert_fallback("workspace snapshot diverges")

    def test_modified_worker_file_rejected(self):
        (self.roots[1] / "tests" / "b.py").write_text("changed")
        self.assert_fallback("workspace snapshot diverges")

    def test_snapshot_does_not_claim_untracked_completeness(self):
        self.dispatch["source_snapshot"]["untracked_inventory_complete"] = False
        self.assert_fallback("pre-existing modified/untracked state")

    def test_missing_inventory_origin(self):
        self.dispatch["source_snapshot"]["files"][0]["origin"] = None
        self.assert_fallback("missing tracked/modified/untracked origin")

    def test_overlapping_workspace_roots(self):
        self.dispatch["workers"][1]["workspace_root"] = str(self.roots[0])
        self.dispatch["workers"][1]["context_gate"]["repository_root"] = str(self.roots[0])
        self.assert_fallback("workspace roots overlap")

    def test_shared_hardlinks_rejected(self):
        target = self.roots[1] / "app.py"
        target.unlink()
        os.link(self.roots[0] / "app.py", target)
        self.assert_fallback("share hardlinked file inode")

    def test_symlinked_source_file_rejected(self):
        target = self.roots[1] / "app.py"
        target.unlink()
        try:
            target.symlink_to(self.roots[0] / "app.py")
        except OSError:
            self.skipTest("symlink creation unsupported")
        self.assert_fallback("symlink or special source file")

    def test_write_ownership_collision_rejected(self):
        self.dispatch["workers"][1]["mutation_boundary"]["allowed_test_paths"] = ["tests/owned_1/shared"]
        self.assert_fallback("test write path overlap")

    def test_outside_approved_test_path_rejected(self):
        self.dispatch["workers"][0]["mutation_boundary"]["allowed_test_paths"] = ["src/runtime.py"]
        self.assert_fallback("out-of-scope allowed test path")

    def test_tampered_inventory_fingerprint_rejected(self):
        self.dispatch["source_snapshot"]["files"][0]["origin"] = "tracked"
        self.assert_fallback("fingerprint does not match manifest")

    def test_worker_hardlinked_to_original_rejected(self):
        target = self.roots[0] / "app.py"
        target.unlink()
        os.link(self.source / "app.py", target)
        self.assert_fallback("shares source hardlinked inode")

    def test_production_write_scope_not_allowed(self):
        self.dispatch["workers"][0]["mutation_boundary"]["ownership"] = "approved_production"
        self.assert_fallback("missing test_only baseline/approval")

    def test_context_gate_missing_receipt_rejected(self):
        self.dispatch["workers"][1]["context_gate"]["receipt_required"] = False
        self.assert_fallback("independent context gate")

    def test_duplicate_worker_artifact_ref(self):
        self.dispatch["workers"][1]["partial_outputs"]["report_ref"] = "partial-1-report"
        self.assert_fallback("non-unique/missing partial output")

    def test_unverified_provider_capability_forces_fallback(self):
        self.dispatch["runtime_capability"]["same_role_concurrency"] = "not_verified"
        self.assert_fallback("provider same-role concurrency")

    def test_runtime_proof_cannot_be_omitted(self):
        self.dispatch["runtime_capability"]["probe_evidence_ref"] = ""
        self.assert_fallback("provider same-role concurrency")

    def test_shared_mutable_database_without_namespace_rejected(self):
        self.dispatch["workers"][1]["resources"][0]["isolation_ref"] = "test-db-namespace-1"
        self.assert_fallback("shared mutable resource")

    def test_read_only_shared_resource_allowed(self):
        for w in self.dispatch["workers"]:
            w["resources"][0]["access"] = "read_only"
            w["resources"][0]["isolation_ref"] = None
        self.assertTrue(self.check()["preflight_passed"])

    def test_missing_obligation_worker_assignment_rejected(self):
        self.dispatch["workers"][1]["obligation_ids"] = []
        self.assert_fallback("obligation ownership mismatch")

    def test_stale_policy_revision_rejected(self):
        self.dispatch["partition_revision"] = 1
        self.assert_fallback("stale partition revision")

    def test_only_stage2_candidate_eligible(self):
        self.policy["status"] = "reassessment_required"
        self.assert_fallback("not a two_partition_candidate")

    def test_unapproved_extra_obligation_rejected(self):
        self.policy["effective_partitions"][0]["obligation_ids"].append("PRE-O-003")
        self.assert_fallback("unapproved obligation")

    def test_missing_worktree_root_rejected(self):
        self.dispatch["workers"][0]["workspace_root"] = "/missing/nonexistent/project"
        self.assert_fallback("workspace invalid")

    def test_unsafe_relative_path_rejected(self):
        self.dispatch["workers"][0]["mutation_boundary"]["allowed_test_paths"] = ["../src"]
        self.assert_fallback("unsafe allowed test path")


    def audit(self):
        return validate_post(self.plan, self.policy, self.dispatch, self.check())

    def test_postflight_allows_exclusive_test_only_changes(self):
        p = self.check()
        self.assertTrue(p["preflight_passed"], p["errors"])
        target = self.roots[0] / "tests" / "owned_1"
        target.mkdir()
        (target / "test_new.py").write_text("assert True\\n")
        outcome = validate_post(self.plan, self.policy, self.dispatch, p)
        self.assertTrue(outcome["postflight_passed"], outcome["errors"])
        self.assertFalse(outcome["dispatch_authorized"])
        self.assertFalse(outcome["baseline_ready"])
        self.assertEqual(outcome["worker_deltas"][0]["changed_paths"],
                         ["tests/owned_1/test_new.py"])

    def test_postflight_rejects_worker_production_edit(self):
        p = self.check()
        (self.roots[1] / "app.py").write_text("changed illegally\\n")
        outcome = validate_post(self.plan, self.policy, self.dispatch, p)
        self.assertFalse(outcome["postflight_passed"])
        self.assertTrue(any("out-of-scope delta: app.py" in x for x in outcome["errors"]))

    def test_postflight_rejects_cross_worker_test_write(self):
        p = self.check()
        target = self.roots[0] / "tests" / "owned_2"
        target.mkdir()
        (target / "cross_write.py").write_text("cross write")
        outcome = validate_post(self.plan, self.policy, self.dispatch, p)
        self.assertTrue(any("out-of-scope delta" in x for x in outcome["errors"]))

    def test_postflight_rejects_original_workspace_delta(self):
        p = self.check()
        (self.source / "app.py").write_text("changed by another process\\n")
        outcome = validate_post(self.plan, self.policy, self.dispatch, p)
        self.assertTrue(any("original effective source modified" in x for x in outcome["errors"]))

    def test_postflight_rejects_invalid_preflight(self):
        p = self.check()
        p["preflight_passed"] = False
        self.assertFalse(validate_post(self.plan, self.policy, self.dispatch, p)["postflight_passed"])

    def test_postflight_rejects_stale_plan_fingerprint(self):
        p = self.check()
        p["baseline"]["plan_fingerprint"] = "wrong"
        self.assertTrue(any("stale postflight identity" in x
                            for x in validate_post(self.plan, self.policy, self.dispatch, p)["errors"]))

    def test_postflight_rejects_changed_write_scope(self):
        p = self.check()
        self.dispatch["workers"][0]["mutation_boundary"]["allowed_test_paths"] = ["tests"]
        outcome = validate_post(self.plan, self.policy, self.dispatch, p)
        self.assertTrue(any("scope changed" in x for x in outcome["errors"]))

    def test_postflight_rejects_renamed_hardlink_to_original(self):
        p = self.check()
        folder = self.roots[0] / "tests" / "owned_1"
        folder.mkdir()
        os.link(self.source / "app.py", folder / "alias.py")
        outcome = validate_post(self.plan, self.policy, self.dispatch, p)
        self.assertFalse(outcome["postflight_passed"])
        self.assertTrue(any("original/worker hardlink collision" in x
                            for x in outcome["errors"]))

    def test_postflight_rejects_renamed_hardlink_between_workers(self):
        p = self.check()
        folder = self.roots[1] / "tests" / "owned_2"
        folder.mkdir()
        os.link(self.roots[0] / "tests" / "a.py", folder / "alias.py")
        outcome = validate_post(self.plan, self.policy, self.dispatch, p)
        self.assertFalse(outcome["postflight_passed"])
        self.assertTrue(any("sibling hardlink collision" in x
                            for x in outcome["errors"]))

    def test_postflight_rejects_worker_symlink(self):
        p = self.check()
        target = self.roots[1] / "tests" / "owned_2"
        target.mkdir()
        link = target / "external"
        try:
            link.symlink_to(self.source / "app.py")
        except OSError:
            self.skipTest("symlink creation unavailable")
        outcome = validate_post(self.plan, self.policy, self.dispatch, p)
        self.assertTrue(any("workspace invalid" in x for x in outcome["errors"]))

    def test_postflight_rejects_unfrozen_worker(self):
        p = self.check()
        self.dispatch["workers"][0]["worker_id"] = "new-worker"
        outcome = validate_post(self.plan, self.policy, self.dispatch, p)
        self.assertTrue(any("not present in frozen baseline" in x for x in outcome["errors"]))


if __name__ == "__main__":
    unittest.main()
