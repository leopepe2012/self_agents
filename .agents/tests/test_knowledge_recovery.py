"""Recovery and historical audit regressions; no real runner attestation."""
import sys
import json
import tempfile
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import knowledge_core as core
import knowledge_recovery as recovery
from check_knowledge_targets import CheckError, digest_bytes
import knowledge_lifecycle as lifecycle


class RecoveryTests(unittest.TestCase):
    def test_native_lifecycle_correlates_exact_claim_and_child(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            subprocess.run(["git","init","-q"],cwd=root,check=True)
            (root/".git/info/exclude").write_text(".agents/orchestration/runtime/\n")
            workflow="w"
            folder=root/".agents/orchestration/runtime/w-evidence"
            folder.mkdir(parents=True)
            boundary={"ref":".agents/orchestration/runtime/w-evidence/b.json","sha256":"a"*64}
            claim={"ref":".agents/orchestration/runtime/w-evidence/c.json","sha256":"b"*64}
            b={"dispatch_id":"d","role":"tester","state":"TESTING"}
            def put(phase,value):
                ref=lifecycle.lifecycle_ref(workflow,boundary,phase)
                raw=(json.dumps(value)+"\n").encode()
                (root/ref).write_bytes(raw)
                return {"ref":ref,"sha256":digest_bytes(raw)}
            def inspect():
                return lifecycle.inspect_lifecycle(root,workflow,boundary,b,claim)
            self.assertEqual(inspect()["status"],"unknown")
            veto=put("vetoed",{"contract":"knowledge-core-native-veto/v1","workflow_id":"w",
                 "boundary":boundary,"claim":claim,"dispatch_id":"d","role":"tester","state":"TESTING",
                 "owner":"c"*64,"tool_call_id":"call","index":0,"reason":"own admission veto"})
            chain=inspect()
            self.assertEqual(chain,{"status":"vetoed","veto":veto})
            lifecycle.verify_retained(root,workflow,boundary,b,claim,chain,historical=True)
            (root/veto["ref"]).unlink()
            admission=put("admitted",{"contract":"knowledge-core-native-admission/v1","workflow_id":"w",
                 "boundary":boundary,"claim":claim,"dispatch_id":"d","role":"tester","state":"TESTING",
                 "owner":"c"*64,"tool_call_id":"call","index":0})
            self.assertEqual(inspect()["status"],"admitted")
            start=put("started",{"contract":"knowledge-core-native-start/v1","admission":admission,
                                  "child_id":"actual","session_sha256":"d"*64})
            self.assertEqual(inspect()["status"],"started")
            terminal={"contract":"knowledge-core-native-terminal/v1","admission":admission,"started":start,
                      "child_id":"foreign","session_sha256":"d"*64,"status":"failed"}
            put("terminal",terminal)
            with self.assertRaises(CheckError):
                inspect()
            terminal["child_id"]="actual"
            put("terminal",terminal)
            chain=inspect()
            self.assertEqual(chain["status"],"failed")
            lifecycle.verify_retained(root,workflow,boundary,b,claim,chain,historical=True)
            terminal["status"]="completed"
            put("terminal",terminal)
            with self.assertRaises(CheckError):
                lifecycle.verify_retained(root,workflow,boundary,b,claim,chain,historical=True)

    def test_historical_pointer_needs_no_git_but_checks_hash(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ref = ".agents/orchestration/runtime/w-evidence/e.json"
            target = root / ref
            target.parent.mkdir(parents=True)
            target.write_bytes(b'{}')
            p = {"ref": ref, "sha256": digest_bytes(b'{}')}
            self.assertEqual(core.pointer(root, "w", p, historical=True), {})
            target.write_bytes(b'{"changed":true}')
            with self.assertRaises(CheckError):
                core.pointer(root, "w", p, historical=True)

    def test_recover_requires_matching_committed_boundary(self):
        active = {"ref": "a", "sha256": "b"}
        with patch.object(recovery, "context", return_value=({}, {}, "w")), \
                patch.object(recovery.worktree, "require_owner"), \
                patch.object(recovery, "closed", return_value=[]):
            with self.assertRaises(CheckError):
                recovery.committed_owner(Path("."), {}, active)
        with patch.object(recovery, "context", return_value=({}, {}, "w")), \
                patch.object(recovery.worktree, "require_owner") as owner, \
                patch.object(recovery, "optional_regular_path", return_value=Path("lease.json")), \
                patch.object(recovery, "closed", return_value=[({}, {"boundary": active})]):
            self.assertEqual(recovery.committed_owner(Path("."), {}, active)["outcome"], "lease_recovered")
            owner.assert_called_once_with(Path("."), "w", active)
        with patch.object(recovery, "context", return_value=({}, {}, "w")), \
                patch.object(recovery.worktree, "require_free") as free, \
                patch.object(recovery.worktree, "require_owner") as owner, \
                patch.object(recovery, "optional_regular_path", return_value=None), \
                patch.object(recovery, "closed", return_value=[({}, {"boundary": active})]):
            self.assertEqual(recovery.committed_owner(Path("."), {}, active)["outcome"], "lease_already_released")
            free.assert_called_once_with(Path("."))
            owner.assert_not_called()

    def test_outstanding_blocks_committed_lease_recovery(self):
        with patch.object(recovery, "context", return_value=({"expected_review": {"ref": "a"}}, {}, "w")), \
                patch.object(recovery.worktree, "require_owner"):
            with self.assertRaises(CheckError):
                recovery.committed_owner(Path("."), {}, {})

    def test_no_start_requires_outstanding(self):
        with patch.object(recovery, "context", return_value=({}, {}, "w")), \
                patch.object(recovery, "closed", return_value=[]):
            with self.assertRaises(CheckError):
                recovery.no_start(Path("."), {}, {})

    def test_no_start_rejects_unknown_execution(self):
        active = {"ref": "a"}
        k = {"outstanding_boundary": active, "intent": {"sha256": "i"}}
        state = {"current_state": "IMPLEMENTATION", "active_agent": "implementer"}
        boundary = {"contract": core.MUTATION, "workflow_id": "w", "state": "IMPLEMENTATION",
                    "role": "implementer", "intent_digest": "i", "dispatch_id": "d"}
        with patch.object(recovery, "context", return_value=(k, {}, "w")), \
                patch.object(recovery, "closed", return_value=[]), \
                patch.object(recovery.worktree, "require_owner"), \
                patch.object(recovery, "pointer", side_effect=[boundary, {"outcome": "unknown"}]):
            with self.assertRaises(CheckError):
                recovery.no_start(Path("."), state, {"diagnostic": {}})


if __name__ == "__main__":
    unittest.main()
