"""R03 candidate dispatch publication and selection regression (not runner certification)."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import knowledge_core as core
import knowledge_delivery as delivery
import knowledge_activation as activation
from knowledge_bootstrap import canonical_bytes
from check_knowledge_targets import CheckError, digest_bytes


class CandidateRoutingTests(unittest.TestCase):
    def test_slot_is_stable_across_self_loop_and_blocked_resume(self):
        state = {"workflow_id": "w", "current_state": "IMPLEMENTATION", "history": [
            {"sequence": 1, "from_state": "PLAN_REVIEW", "to_state": "IMPLEMENTATION"}]}
        slot = core.logical_slot(state, "a"*64)
        state["history"].extend([
            {"sequence": 2, "from_state": "IMPLEMENTATION", "to_state": "IMPLEMENTATION"},
            {"sequence": 3, "from_state": "IMPLEMENTATION", "to_state": "BLOCKED"},
            {"sequence": 4, "from_state": "BLOCKED", "to_state": "IMPLEMENTATION"}])
        self.assertEqual(core.logical_slot(state, "a"*64), slot)
        self.assertNotEqual(core.logical_slot(state, "b"*64), slot)
        state["history"][3]["sequence"] = 8
        with self.assertRaises(CheckError):
            core.logical_slot(state, "a"*64)

    def test_claim_rejects_duplicate_and_return_without_claim(self):
        k = {"outstanding_boundary": {"ref": "boundary"}, "dispatch_claim": {"ref": "claim"}}
        with patch.object(core, "context", return_value=(k, {}, "w")), patch.object(core, "closed"):
            with self.assertRaises(CheckError):
                core.claim_dispatch(Path("."), {}, {})
        with self.assertRaises(CheckError):
            core.require_claim(Path("."), "w", {}, {}, {})

    def test_claim_publication_keeps_worktree_lease(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ref = ".agents/orchestration/runtime/w.json"
            target = root / ref
            target.parent.mkdir(parents=True)
            boundary = {"ref": "boundary"}
            k = {"outstanding_boundary": boundary}
            raw = canonical_bytes({"execution": {"project_knowledge": k}})
            target.write_bytes(raw)
            with patch.object(activation, "candidate", return_value=(k, "w")), \
                    patch.object(activation, "ignored_runtime_ref"), \
                    patch.object(activation.worktree, "require_owner") as owner, \
                    patch.object(activation.worktree, "release") as release, \
                    patch.object(activation, "claim_dispatch", return_value={
                        "outcome": "claimed", "project_knowledge": {**k, "dispatch_claim": {"ref": "claim"}}}):
                result = activation.publish_update(root, ref, digest_bytes(raw), "claim", {"boundary": boundary})
                owner.assert_called_once_with(root, "w", boundary)
                release.assert_not_called()
                self.assertFalse(result["transition_authorized"])
                self.assertIn(b'"dispatch_claim"', target.read_bytes())

    def test_core_epoch_unavailable_during_armed_dispatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ref = ".agents/orchestration/runtime/w.json"
            target = root / ref
            target.parent.mkdir(parents=True)
            for key in ("outstanding_boundary", "expected_review", "dispatch_claim"):
                state = {"workflow_id": "w", "workflow_definition_version": 6,
                         "execution": {"project_knowledge": {key: {"ref": "x"}, "results": []}}}
                target.write_bytes(canonical_bytes(state))
                with patch("knowledge_bootstrap.verify_default_policy"), patch.object(delivery, "journal", return_value=None):
                    self.assertIsNone(delivery.runtime_epoch(root, ref, "w")[1])


if __name__ == "__main__":
    unittest.main()
