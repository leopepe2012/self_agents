"""Legacy worktree-lease identity reader, per-record CAS and ordinary acceptance identity regression."""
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
