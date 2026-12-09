"""Legacy worktree-lease identity reader, per-record CAS and ordinary acceptance identity regression."""
import stat
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import knowledge_worktree as lease
import knowledge_core as core
import knowledge_activation as activation
from check_knowledge_targets import CheckError, digest_bytes
from knowledge_bootstrap import canonical_bytes
from workflow_definition import default_live_enabled


class WorktreeLeaseTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        (self.root / ".git/info/exclude").write_text(".agents/orchestration/runtime/\n", encoding="utf-8")
        self.runtime = self.root / ".agents/orchestration/runtime"
        self.runtime.mkdir(parents=True)
        self.first = {"ref": ".agents/orchestration/runtime/w1-evidence/boundary.json", "sha256": "a"*64}
        self.second = {"ref": ".agents/orchestration/runtime/w2-evidence/boundary.json", "sha256": "b"*64}

    def test_require_parent_idle_is_per_workflow(self):
        lease.require_parent_idle(self.root, "w1")
        marker = self.runtime / "w1-evidence/core-parent-live.json"
        marker.parent.mkdir(parents=True)
        marker.write_text("{}", encoding="utf-8")
        with self.assertRaises(CheckError):
            lease.require_parent_idle(self.root, "w1")
        lease.require_parent_idle(self.root, "w2")

    def test_identity_is_exact_and_stale_state_publish_is_rejected(self):
        self.assertEqual(lease.identity("w1", self.first),
                         {"contract": "knowledge-core-worktree-lease/v1", "workflow_id": "w1", "boundary": self.first})
        with self.assertRaises(CheckError):
            lease.identity("w1", self.second)
        for retired in ("acquire", "release", "require_owner", "require_free"):
            self.assertFalse(hasattr(lease, retired), retired)
        ref = ".agents/orchestration/runtime/w1.json"
        state = {"execution": {"project_knowledge": {}}, "current_state": "IMPLEMENTATION"}
        raw = canonical_bytes(state)
        (self.root / ref).write_bytes(raw)
        def candidate(root, value):
            return value["execution"]["project_knowledge"], "w1"
        armed = {"outstanding_boundary": self.first}
        with patch.object(activation, "candidate", side_effect=candidate), \
                patch.object(activation, "pointer"), \
                patch.object(activation, "arm", return_value={"project_knowledge": armed}):
            out = activation.publish_update(self.root, ref, digest_bytes(raw), "arm", {"boundary": self.first})
            published = (self.root / ref).read_bytes()
            with self.assertRaises(CheckError):
                activation.publish_update(self.root, ref, digest_bytes(raw), "arm", {"boundary": self.first})
            self.assertEqual((self.root / ref).read_bytes(), published)
        self.assertEqual(digest_bytes((self.root / ref).read_bytes()), out["state_sha256"])
        # A publication neither creates nor requires a worktree-wide lease.
        self.assertFalse((self.root / lease.REF).exists())


@unittest.skipUnless(default_live_enabled(), "Harness occupant tests require active v6")
class HarnessOccupantTests(unittest.TestCase):
    """Exercise the real shared guard and exact owner checks without a live OMP session."""
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        (self.root / ".git/info/exclude").write_text(".agents/orchestration/runtime/\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(self.root), "-c", "user.name=Fixture",
                        "-c", "user.email=fixture@example.invalid", "commit", "--allow-empty",
                        "-qm", "anchor"], check=True)
        linked = self.root / "linked"
        subprocess.run(["git", "-C", str(self.root), "worktree", "add", "--detach", str(linked)],
                       check=True, capture_output=True)
        self.root = linked
        self.runtime = linked / ".agents/orchestration/runtime"
        self.runtime.mkdir(parents=True)

    def state_for(self, workflow):
        identity = lease.identity_pointer(self.root, workflow)
        lease.enroll(self.root, workflow, identity)
        state = {"workflow_id": workflow, "current_state": "COMPLETED",
                 "workflow_definition_version": 6, "workflow_name": "wf_feature_development",
                 "execution": {"project_knowledge": {"contract_profile": "knowledge-core/harness-v1",
                                                     "worktree_identity": identity}}}
        (self.runtime / (workflow + ".json")).write_bytes(canonical_bytes(state))
        return state

    def save_binding(self, workflow):
        ref = f".agents/orchestration/runtime/{workflow}-evidence/core-session-binding.json"
        path = self.root / ref
        path.write_bytes(canonical_bytes({"contract": "knowledge-core-session-binding/v1",
            "workflow_id": workflow, "state_ref": f".agents/orchestration/runtime/{workflow}.json",
            "workspace": str(self.root.resolve()), "session_sha256": "a"*64}))
        return path

    def save_diagnostic(self, workflow, diagnostic):
        ref = f".agents/orchestration/runtime/{workflow}-evidence/binding-recovery.json"
        raw = canonical_bytes(diagnostic)
        (self.root / ref).write_bytes(raw)
        return {"diagnostic": {"ref": ref, "sha256": digest_bytes(raw)}}

    def test_foreign_occupant_refused_after_terminal_cleanup_crash(self):
        from knowledge_recovery_control import retained_binding, recover_binding
        first = self.state_for("w1")
        first_pin = lease.expected_occupant(self.root, first)
        binding = self.save_binding("w1")
        before = binding.read_bytes()
        ref = ".agents/orchestration/runtime/w1.json"
        expected = digest_bytes((self.root / ref).read_bytes())
        with patch("knowledge_recovery_control.historical"):
            diagnostic = retained_binding(self.root, first, {})["diagnostic"]
            request = self.save_diagnostic("w1", diagnostic)
            # Simulate the crash after occupant unlink but before binding unlink.
            lease.remove_occupant(self.root, first_pin)
            second = self.state_for("w2")
            second_pin = lease.expected_occupant(self.root, second)
            with self.assertRaisesRegex(CheckError, "occupant replaced"):
                retained_binding(self.root, first, {})
            with self.assertRaisesRegex(CheckError, "occupant replaced"):
                recover_binding(self.root, ref, expected, request)
            self.assertEqual(binding.read_bytes(), before)
            self.assertEqual(lease.occupant_pointer(self.root), second_pin)

            # A retained diagnostic naming the successor is not cleanup authority,
            # even after the original binding has disappeared.
            binding.unlink()
            request = self.save_diagnostic("w1", {**diagnostic, "occupant": second_pin})
            with self.assertRaisesRegex(CheckError, "does not identify"):
                recover_binding(self.root, ref, expected, request)
            self.assertEqual(lease.occupant_pointer(self.root), second_pin)

    def test_exact_binding_recovery_is_idempotent(self):
        from knowledge_recovery_control import retained_binding, recover_binding
        state = self.state_for("w1")
        binding = self.save_binding("w1")
        ref = ".agents/orchestration/runtime/w1.json"
        expected = digest_bytes((self.root / ref).read_bytes())
        with patch("knowledge_recovery_control.historical"):
            request = self.save_diagnostic("w1", retained_binding(self.root, state, {})["diagnostic"])
            self.assertEqual(recover_binding(self.root, ref, expected, request)["outcome"], "binding_recovered")
            self.assertFalse(binding.exists())
            self.assertIsNone(lease.occupant_pointer(self.root))
            self.assertEqual(recover_binding(self.root, ref, expected, request)["outcome"], "binding_already_recovered")

    def test_retained_cancellation_refuses_same_worktree_successor_after_release(self):
        state = self.state_for("w1")
        original_pin = lease.expected_occupant(self.root, state)
        resolution_ref = ".agents/orchestration/runtime/w1-evidence/retained-resolution.json"
        raw = canonical_bytes({"outcome": "interrupted",
                               "retained_disposition": {"ref": "retained.json", "sha256": "a"*64}})
        (self.root / resolution_ref).write_bytes(raw)
        state["current_state"] = "CANCELLED"
        state["status"] = "cancelled"
        state["execution"]["project_knowledge"]["boundary_history"] = [
            {"ref": resolution_ref, "sha256": digest_bytes(raw)}]
        state_path = self.runtime / "w1.json"
        state_path.write_bytes(canonical_bytes(state))
        before = state_path.read_bytes()
        lease.remove_occupant(self.root, original_pin)
        self.assertIsNone(lease.occupant_pointer(self.root))
        with self.assertRaisesRegex(CheckError, "Worktree quarantined by retained cancellation"):
            lease.enroll(self.root, "w2", lease.identity_pointer(self.root, "w2"))
        self.assertEqual(state_path.read_bytes(), before)
        self.assertEqual((self.root / resolution_ref).read_bytes(), raw)
        self.assertIsNone(lease.occupant_pointer(self.root))
        self.assertFalse((self.runtime / "w2-evidence").exists())

    def test_vp038_competing_process_cannot_take_held_occupant_guard(self):
        import sys
        from runtime_state_publication import publication_guard
        state = self.state_for("w1")
        pin = lease.expected_occupant(self.root, state)
        scripts = str(Path(lease.__file__).parent)
        code = """
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from knowledge_worktree import enroll, identity_pointer
root = Path(sys.argv[2])
try:
    enroll(root, "w2", identity_pointer(root, "w2"))
except FileExistsError:
    sys.exit(73)
sys.exit(0)
"""
        with publication_guard(self.root / lease.OCCUPANT):
            proc = subprocess.run([sys.executable, "-c", code, scripts, str(self.root)],
                                  capture_output=True, text=True, timeout=30)
            self.assertEqual(proc.returncode, 73, proc.stdout + proc.stderr)
            self.assertEqual(lease.occupant_pointer(self.root), pin)
        self.assertTrue(lease.remove_occupant(self.root, pin))
        proc = subprocess.run([sys.executable, "-c", code, scripts, str(self.root)],
                              capture_output=True, text=True, timeout=30)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(lease.occupant_pointer(self.root)["sha256"],
                         digest_bytes(lease.occupant_bytes("w2", lease.identity_pointer(self.root, "w2"))))

    def test_shared_guard_excludes_enrollment_and_cleanup(self):
        from runtime_state_publication import publication_guard
        state = self.state_for("w1")
        pin = lease.expected_occupant(self.root, state)
        with publication_guard(self.root / lease.OCCUPANT):
            with self.assertRaises(FileExistsError):
                lease.remove_occupant(self.root, pin)
            with self.assertRaises(FileExistsError):
                lease.enroll(self.root, "w2", lease.identity_pointer(self.root, "w2"))
        self.assertEqual(lease.occupant_pointer(self.root), pin)
        self.assertTrue(lease.remove_occupant(self.root, pin))
        self.assertFalse(lease.remove_occupant(self.root, pin))
        second = self.state_for("w2")
        with self.assertRaisesRegex(CheckError, "occupant replaced"):
            lease.remove_occupant(self.root, pin)
        self.assertEqual(lease.occupant_pointer(self.root), lease.expected_occupant(self.root, second))


class OrdinaryIndexTests(unittest.TestCase):
    def test_acceptance_requires_unique_matching_index_and_report(self):
        dispatch = {"dispatch_id": "d", "agent": "implementer", "variant": "v"}
        request = {"return": {"ref": "result"}, "acceptance": {"ref": "acceptance"}}
        entry = {"result_contract": "result-contract/v1", **dispatch,
                 "result_ref": "result", "acceptance_ref": "acceptance"}
        state = {"metadata": {"raw_context": {"agent_outputs": [entry]}}}
        report = {"schema": {"outcome": "valid"}}
        with patch.object(core, "pointer", return_value=report):
            core.indexed_acceptance(Path("."), state, "w", dispatch, request, report)
            state["metadata"]["raw_context"]["agent_outputs"].append(entry)
            with self.assertRaises(CheckError):
                core.indexed_acceptance(Path("."), state, "w", dispatch, request, report)
        state["metadata"]["raw_context"]["agent_outputs"] = [entry]
        with patch.object(core, "pointer", return_value={}):
            with self.assertRaises(CheckError):
                core.indexed_acceptance(Path("."), state, "w", dispatch, request, report)



class SameDirectoryParityTests(unittest.TestCase):
    @staticmethod
    def stat(ino, dev=7, mode=stat.S_IFDIR):
        return types.SimpleNamespace(st_mode=mode, st_ino=ino, st_dev=dev)

    def same(self, left, right, *, name="nt", values=None):
        fake = types.SimpleNamespace(name=name, stat=lambda path: values[path])
        with patch.object(lease, "os", fake):
            return lease.same_directory(left, right)

    def test_vp016_matches_js_identity_rule(self):
        with tempfile.TemporaryDirectory() as left, tempfile.TemporaryDirectory() as right:
            zero = {left: self.stat(0), right: self.stat(0)}
            equal = {left: self.stat(5), right: self.stat(5)}
            file_leaf = {left: self.stat(5), right: self.stat(5, mode=stat.S_IFREG)}
            self.assertFalse(self.same(left, right, values=zero))
            self.assertTrue(self.same(left, right, values=equal))
            self.assertFalse(self.same(left, "relative", values=equal))
            self.assertFalse(self.same(None, right, values=equal))
            self.assertFalse(self.same(left, right, values=file_leaf))
            self.assertFalse(self.same(left, right, name="posix", values=equal))
            self.assertTrue(self.same(left, left, values=zero))


if __name__ == "__main__":
    unittest.main()
