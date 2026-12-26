"""CR-010 legacy-owner evidence and tester-stage reconcile vectors.

Every fixture is an isolated temporary git root; only the new methods are run.
"""
from __future__ import annotations

import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
SCRIPTS = TESTS.parent / "scripts"
REPO = TESTS.parent.parent
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from check_knowledge_targets import CheckError, digest_bytes  # noqa: E402
from knowledge_bootstrap import canonical_bytes  # noqa: E402
import knowledge_lifecycle as lifecycle  # noqa: E402
import knowledge_recovery as recovery  # noqa: E402


def _remove_git_dir(path):
    def onerror(function, target, _info):
        os.chmod(target, stat.S_IWRITE)
        function(target)
    shutil.rmtree(path, onerror=onerror)


def _git(root, *args):
    result = subprocess.run(
        ["git", "-C", str(root), *args], capture_output=True, text=True,
        encoding="utf-8", check=True)
    return result.stdout


class _Fixture(unittest.TestCase):
    workflow_name = "wf_feature_development"

    def root(self):
        root = Path(tempfile.mkdtemp(prefix="inventory-vector-")).resolve()
        self.addCleanup(_remove_git_dir, root)
        _git(root, "init", "-q")
        source = REPO / ".agents" / "orchestration"
        target = root / ".agents" / "orchestration"
        target.mkdir(parents=True)
        shutil.copytree(source / self.workflow_name, target / self.workflow_name)
        shutil.copy2(source / "runtime-state.common.schema.json",
                     target / "runtime-state.common.schema.json")
        (root / ".gitignore").write_text(".agents/orchestration/runtime/\n", encoding="utf-8")
        return root

    @staticmethod
    def evidence_name(workflow, name):
        return f".agents/orchestration/runtime/{workflow}-evidence/{name}"

    def save(self, root, workflow, name, value):
        ref = self.evidence_name(workflow, name)
        target = root / ref
        target.parent.mkdir(parents=True, exist_ok=True)
        raw = canonical_bytes(value)
        target.write_bytes(raw)
        return {"ref": ref, "sha256": digest_bytes(raw)}


class LegacyOwnerHistoricalTests(_Fixture):
    """CR-010: legacy owner evidence is accepted only for historical audit, not live paths."""

    workflow = "wf-legacy"
    owner = "a" * 64
    other_owner = "b" * 64
    session = "c" * 64

    def lifecycle_fixture(self):
        root = self.root()
        root.joinpath(".git", "info", "exclude").write_text(
            ".agents/orchestration/runtime/\n", encoding="utf-8")
        folder = ".agents/orchestration/runtime/"
        active = {"ref": folder + "boundary.json", "sha256": "1" * 64}
        claim = {"ref": folder + "claim.json", "sha256": "2" * 64}
        boundary = {"workflow_id": self.workflow, "native_owner": self.owner,
                    "dispatch_id": "d-1", "role": "tester", "state": "TESTING",
                    "owner_epoch": "epoch-1"}
        base = {"workflow_id": self.workflow, "boundary": active, "claim": claim,
                "dispatch_id": "d-1", "role": "tester", "state": "TESTING"}
        admission = {**base, "contract": "knowledge-core-native-admission/v1",
                     "owner": self.owner, "tool_call_id": "call-1", "index": 0}
        admission_pointer = self._write_ref(
            root, lifecycle.lifecycle_ref(self.workflow, active, "admitted"),
            canonical_bytes(admission))
        start = {"contract": "knowledge-core-native-start/v1",
                 "admission": admission_pointer, "child_id": "child-1",
                 "session_sha256": self.session}
        start_pointer = self._write_ref(
            root, lifecycle.lifecycle_ref(self.workflow, active, "started"),
            canonical_bytes(start))
        terminal = {"contract": "knowledge-core-native-terminal/v1",
                    "admission": admission_pointer, "started": start_pointer,
                    "child_id": "child-1", "session_sha256": self.session,
                    "status": "completed"}
        self._write_ref(root, lifecycle.lifecycle_ref(self.workflow, active, "terminal"),
                        canonical_bytes(terminal))
        return root, active, claim, boundary

    @staticmethod
    def _write_ref(root, ref, raw):
        target = root / ref
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
        return {"ref": ref, "sha256": digest_bytes(raw)}

    def test_cr010_legacy_owner_lifecycle_historical_audit_only(self):
        root, active, claim, boundary = self.lifecycle_fixture()
        chain = lifecycle.inspect_lifecycle(root, self.workflow, active, boundary, claim,
                                            historical=True)
        self.assertEqual(chain["status"], "completed", chain)
        self.assertEqual(chain["terminal"]["ref"],
                         lifecycle.lifecycle_ref(self.workflow, active, "terminal"))
        # A live inspection refuses owner-only evidence with no attempt record.
        with self.assertRaisesRegex(CheckError, "Native invocation requires the original workflow and attempt"):
            lifecycle.inspect_lifecycle(root, self.workflow, active, boundary, claim,
                                       historical=False)
        with self.assertRaisesRegex(CheckError, "Native invocation requires the original workflow and attempt"):
            lifecycle.verify_retained(root, self.workflow, active, boundary, claim, chain,
                                      historical=False)
        lifecycle.verify_retained(root, self.workflow, active, boundary, claim, chain,
                                  historical=True)

    def test_cr010_mismatched_owner_rejected(self):
        root, active, claim, boundary = self.lifecycle_fixture()
        target = root / lifecycle.lifecycle_ref(self.workflow, active, "admitted")
        admission = json.loads(target.read_text(encoding="utf-8"))
        admission["owner"] = self.other_owner
        target.write_bytes(canonical_bytes(admission))
        with self.assertRaisesRegex(CheckError, "Native admission differs from exact claim or attempt"):
            lifecycle.inspect_lifecycle(root, self.workflow, active, boundary, claim,
                                        historical=True)
        bad = {**boundary, "native_owner": "not-a-digest"}
        with self.assertRaisesRegex(CheckError, "Invalid historical native owner"):
            lifecycle.inspect_lifecycle(root, self.workflow, active, bad, claim,
                                        historical=True)

    def test_cr010_retained_cancel_owner_epoch_mismatch_rejected(self):
        root = self.root()
        workflow = self.workflow
        owner, epoch = self.owner, "epoch-1"
        intent = self.save(root, workflow, "intent.json",
                           {"workflow_id": workflow, "planned_paths": ["src/a.py"]})
        baseline = self.save(root, workflow, "baseline.json",
                             {"contract": "fixture/v1", "head": "d" * 40, "entries": {}})
        boundary = {"workflow_id": workflow, "native_owner": owner,
                    "owner_epoch": epoch, "intent_digest": intent["sha256"],
                    "baseline": baseline}
        boundary_pointer = self.save(root, workflow, "boundary.json", boundary)
        claim = {"ref": ".agents/orchestration/runtime/" + workflow + "-evidence/claim.json",
                 "sha256": "9" * 64}
        resolution = {"boundary": boundary_pointer, "claim": claim,
                      "native_lifecycle": {"status": "completed"}}
        observed_value = {"contract": "fixture/v1", "head": "d" * 40,
                          "entries": {"src/a.py": "e" * 64}}
        partial = self.save(root, workflow, "partial.json", {
            "contract": "knowledge-core-partial-mutation/v1", "workflow_id": workflow,
            "boundary": boundary_pointer, "claim": claim,
            "native_lifecycle": resolution["native_lifecycle"], "baseline": baseline,
            "observed_snapshot": observed_value, "changed_paths": ["src/a.py"]})
        stop = self.save(root, workflow, "stop.json", {
            "contract": "knowledge-core-stop-fence/v1", "workflow_id": workflow,
            "decision": "retain_boundary_and_owner", "native_owner": owner,
            "owner_epoch": epoch, "release_authorized": False,
            "successor_authorized": False, "boundary": boundary_pointer,
            "claim": claim, "intent": intent, "confirmation": {},
            "history_digest": "f" * 64})
        value = recovery.retained_cancel_value(root, workflow, boundary, resolution,
                                               stop, partial, historical=True)
        self.assertIsInstance(value, dict, value)
        self.assertEqual(value["decision"], "retain_for_cancellation", value)
        # Mismatched epoch and mismatched owner are both rejected.
        for replacement in ({"owner_epoch": "epoch-2"}, {"native_owner": self.other_owner}):
            forged = self.save(root, workflow, "stop-forged.json", {
                "contract": "knowledge-core-stop-fence/v1", "workflow_id": workflow,
                "decision": "retain_boundary_and_owner", "native_owner": owner,
                "owner_epoch": epoch, "release_authorized": False,
                "successor_authorized": False, "boundary": boundary_pointer,
                "claim": claim, "intent": intent, "confirmation": {},
                "history_digest": "f" * 64, **replacement})
            with self.assertRaisesRegex(CheckError, "Retained cancellation requires original bound explicit stop authority"):
                recovery.retained_cancel_value(root, workflow, boundary, resolution,
                                               forged, partial, historical=True)


class TesterStageReconcileGateTests(unittest.TestCase):
    """Open tester attempts block all tester-stage mutations until reconciliation."""

    def serve(self, root, method, params):
        import knowledge_operations as operations
        import knowledge_process as process
        root = Path(root).resolve(strict=True)
        capability = "a" * 64
        envelope = {"capability": capability, "root": str(root),
                    "actor": {"kind": "main"}, "method": method, "params": params}
        return operations._serve_request(
            root, process.host_identity(os.getppid()), capability.encode(),
            json.dumps(envelope).encode("utf-8"))

    def test_cr002_unreconciled_attempt_refuses_tester_stage_changes_without_mutation(self):
        from test_runtime_state_publication import (OperationsHost, armed_operations_fixture,
                                                   claim_open_attempt)
        import knowledge_operations as operations
        root, workflow, state_ref = armed_operations_fixture(self)
        host = OperationsHost(root)
        claim_open_attempt(self, operations, root, workflow, state_ref, host=host)
        runtime_dir = root / ".agents" / "orchestration" / "runtime"

        def snapshot_tree():
            return {path.relative_to(root).as_posix(): path.read_bytes()
                    for path in runtime_dir.rglob("*") if path.is_file()}
        before = snapshot_tree()
        cases = (
            ["open", "--workflow-id", workflow],
            ["close", "--workflow-id", workflow],
        )
        for argv in cases:
            with self.subTest(action=argv[0]):
                with self.assertRaises(operations.OperationError) as caught:
                    self.serve(root, "tester-stage", {"argv": argv})
                self.assertEqual(caught.exception.code, "slot_busy")
                self.assertEqual(snapshot_tree(), before)

    def test_cr002_close_after_reconcile_snapshot_integrate_succeeds(self):
        # The unprofiled lifecycle drives reconcile-snapshot integrate and the tester
        # close to completion (run_stages asserts status "completed"); captures prove
        # the tester close point and the terminal state were both reached.
        import test_knowledge_candidate_integration as integration
        captures = integration.core_lifecycle_captures()
        self.assertIn("pre_close_testing", captures)
        self.assertTrue([name for name in captures if name.startswith("terminal_")],
                        "lifecycle did not reach a terminal capture")


if __name__ == "__main__":
    unittest.main()
