"""B04 candidate integration: CAS and plan gate negative fixtures."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import knowledge_activation as activation
from check_knowledge_targets import CheckError, digest_bytes
from knowledge_bootstrap import canonical_bytes


class ActivationTests(unittest.TestCase):
    def test_plan_refuses_unresolved_boundary(self):
        with patch.object(activation, "candidate", return_value=({"outstanding_boundary": {"ref": "x"}}, "w")):
            with self.assertRaises(CheckError):
                activation.plan_check(Path("."), {"current_state": "PLANNING"}, {})

    def test_plan_refuses_ordinary_mutation_state(self):
        with patch.object(activation, "candidate", return_value=({}, "w")):
            with self.assertRaises(CheckError):
                activation.plan_check(Path("."), {"current_state": "IMPLEMENTATION"}, {})

    def test_publish_cas_and_no_transition(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ref = ".agents/orchestration/runtime/w.json"
            target = root / ref
            target.parent.mkdir(parents=True)
            state = {"execution": {"project_knowledge": {}}, "current_state": "PLANNING"}
            raw = canonical_bytes(state)
            target.write_bytes(raw)
            with patch.object(activation, "candidate", return_value=({}, "w")), \
                    patch.object(activation, "ignored_runtime_ref"), \
                    patch.object(activation.worktree, "require_free"), \
                    patch.object(activation, "bind_fragment", return_value={"outcome": "bound", "project_knowledge": {"intent": "fixture"}}):
                out = activation.publish_update(root, ref, digest_bytes(raw), "bind", {})
                self.assertFalse(out["transition_authorized"])
                self.assertIn(b'"current_state":"PLANNING"', target.read_bytes())
                self.assertIn(b'"intent":"fixture"', target.read_bytes())
                with self.assertRaises(CheckError):
                    activation.publish_update(root, ref, digest_bytes(raw), "bind", {})

    def test_existing_lock_not_removed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ref = ".agents/orchestration/runtime/w.json"
            target = root / ref
            target.parent.mkdir(parents=True)
            raw = canonical_bytes({"execution": {"project_knowledge": {}}})
            target.write_bytes(raw)
            lock = target.parent / "w-core-update.lock"
            lock.write_bytes(b"owner")
            with patch.object(activation, "candidate", return_value=({}, "w")), \
                    patch.object(activation, "ignored_runtime_ref"):
                with self.assertRaises(FileExistsError):
                    activation.publish_update(root, ref, digest_bytes(raw), "bind", {})
            self.assertEqual(lock.read_bytes(), b"owner")
            self.assertEqual(target.read_bytes(), raw)


if __name__ == "__main__":
    unittest.main()
