"""R01 real-Git lease and ordinary acceptance identity regression."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import knowledge_worktree as lease
import knowledge_core as core
import knowledge_activation as activation
from check_knowledge_targets import CheckError, digest_bytes
from knowledge_bootstrap import canonical_bytes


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

    def test_cross_workflow_exclusion_and_owner(self):
        lease.acquire(self.root, "w1", self.first)
        with self.assertRaises(CheckError):
            lease.acquire(self.root, "w2", self.second)
        with self.assertRaises(CheckError):
            lease.release(self.root, "w2", self.second)
        with self.assertRaises(CheckError):
            lease.require_free(self.root)
        lease.require_owner(self.root, "w1", self.first)
        lease.release(self.root, "w1", self.first)
        lease.acquire(self.root, "w2", self.second)
        lease.release(self.root, "w2", self.second)
        lease.require_free(self.root)

    def test_corrupt_lease_is_never_stolen(self):
        target = self.root / lease.REF
        target.write_bytes(b"partial")
        with self.assertRaises(CheckError):
            lease.acquire(self.root, "w1", self.first)
        with self.assertRaises(CheckError):
            lease.release(self.root, "w1", self.first)
        self.assertEqual(target.read_bytes(), b"partial")

    def test_publication_keeps_lease_through_resolution(self):
        ref = ".agents/orchestration/runtime/w1.json"
        state = {"execution": {"project_knowledge": {}}, "current_state": "IMPLEMENTATION"}
        (self.root / ref).write_bytes(canonical_bytes(state))
        def candidate(root, value):
            return value["execution"]["project_knowledge"], "w1"
        armed = {"outstanding_boundary": self.first}
        with patch.object(activation, "candidate", side_effect=candidate), \
                patch.object(activation, "pointer"), \
                patch.object(activation, "arm", return_value={"project_knowledge": armed}):
            out = activation.publish_update(self.root, ref, digest_bytes(canonical_bytes(state)),
                                            "arm", {"boundary": self.first})
        lease.require_owner(self.root, "w1", self.first)
        with patch.object(activation, "candidate", side_effect=candidate), \
                patch.object(activation, "commit_resolution", side_effect=CheckError("fixture", "failed")):
            with self.assertRaises(CheckError):
                activation.publish_update(self.root, ref, out["state_sha256"], "commit", {})
        lease.require_owner(self.root, "w1", self.first)
        with patch.object(activation, "candidate", side_effect=candidate), \
                patch.object(activation, "commit_resolution", return_value={"project_knowledge": {"outstanding_boundary": None}}):
            activation.publish_update(self.root, ref, out["state_sha256"], "commit", {})
        lease.require_free(self.root)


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


if __name__ == "__main__":
    unittest.main()
