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
from knowledge_bootstrap import canonical_bytes
import knowledge_lifecycle as lifecycle
import knowledge_result_lineage as lineage


class IndexedReturnRoutingTests(unittest.TestCase):
    def test_legacy_index_routes_only_to_original_evidence_reconciliation(self):
        dispatch = {"dispatch_id": "d1", "result_contract": "result-contract/v1",
                    "agent": "tester", "variant": "tester.pre"}
        row = {**dispatch, "result_ref": "original.md", "acceptance_ref": "acceptance.json"}
        state = {"workflow_id": "w", "execution": {"project_knowledge": {}},
                 "metadata": {"raw_context": {"agent_outputs": [row]}}}
        boundary = {"dispatch_id": "d1", "dispatch": {"ref": "dispatch.json"}}
        with patch.object(recovery, "pointer", return_value=dispatch):
            status = recovery.indexed_return_status(Path("."), state, {}, boundary)
            self.assertEqual(status["action"], "reconcile_indexed_return")
            self.assertTrue(status["requires_original_evidence"])
            self.assertFalse(status["retry_safe"])
            self.assertNotIn("request", status)
            state["metadata"]["raw_context"]["agent_outputs"].append(dict(row))
            self.assertEqual(recovery.indexed_return_status(Path("."), state, {}, boundary)["action"],
                             "hold_or_quarantine_successor")

    def test_protected_candidate_routes_exact_pins_or_holds(self):
        dispatch = {"dispatch_id": "d1", "result_contract": "result-contract/v1",
                    "agent": "tester", "variant": "tester.pre"}
        active = {"ref": "boundary.json", "sha256": "a"*64}
        ref = {"ref": "candidate.json", "sha256": "b"*64}
        state = {"workflow_id": "w", "execution": {"project_knowledge": {
                    "contract_profile": "knowledge-core/flex-v2"}},
                 "metadata": {"raw_context": {"agent_outputs": [{**dispatch, "candidate": ref}]}}}
        boundary = {"dispatch_id": "d1", "dispatch": {"ref": "dispatch.json"},
                    "role":"tester","state":"PRE_IMPLEMENT_TESTING","contract":core.MUTATION}
        request = {key: {"ref": key + ".json", "sha256": "c"*64}
                   for key in ("return", "ordinary_evidence", "acceptance")}
        with patch.object(recovery, "pointer", return_value=dispatch), \
                patch.object(lineage, "verified_record", return_value={"boundary": active, **request}), \
                patch.object(lineage, "selected_candidate", return_value=ref):
            status = recovery.indexed_return_status(Path("."), state, active, boundary)
            self.assertEqual(status["request"], request)
            self.assertEqual(status["operation"],"finalize-return")
            self.assertEqual(status["boundary"],active)
            self.assertFalse(status["completed_review_requires_original_review_report"])
            self.assertFalse(status["transition_authorized"])
        with patch.object(recovery, "pointer", return_value=dispatch), \
                patch.object(lineage, "verified_record", side_effect=CheckError("evidence_unusable", "changed")):
            status = recovery.indexed_return_status(Path("."), state, active, boundary)
            self.assertEqual(status["action"], "hold_or_quarantine_successor")
            self.assertNotIn("request", status)


class RetainedArtifactSnapshotTests(unittest.TestCase):
    def setup(self, tmp):
        root = Path(tmp)
        subprocess.run(["git", "init", "-q"], cwd=root, check=True)
        (root / ".git/info/exclude").write_text(".agents/orchestration/runtime/\n")
        folder = root / ".agents/orchestration/runtime/w-evidence"
        folder.mkdir(parents=True)
        old = b'{"report":"old"}\n'
        original = {"ref": ".agents/orchestration/runtime/w-evidence/test-report.json", "sha256": digest_bytes(old)}
        snap = {"ref": f".agents/orchestration/runtime/w-evidence/core-artifact-{digest_bytes(old)}.bin",
                "sha256": digest_bytes(old)}
        (root / original["ref"]).write_bytes(b'{"report":"new"}\n')  # canonical slot overwritten
        (root / snap["ref"]).write_bytes(old)
        return root, original, snap, [({}, {"artifact_snapshots": [{"original": original, "snapshot": snap}]})]

    def test_overwritten_canonical_report_resolves_to_retained_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, original, snap, records = self.setup(tmp)
            retained = lineage.committed_evidence_map(root, "w", records, historical=True)
            self.assertEqual(lineage.retained_evidence_pointer(original, retained), snap)
            self.assertEqual(core.pointer(root, "w", lineage.retained_evidence_pointer(original, retained),
                                          json=False, historical=True), b'{"report":"old"}\n')
            # A different digest at the same path is never mapped by pathname.
            other = {"ref": original["ref"], "sha256": "c" * 64}
            self.assertEqual(lineage.retained_evidence_pointer(other, retained), other)

    def test_tampered_or_misnamed_snapshot_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, original, snap, records = self.setup(tmp)
            (root / snap["ref"]).write_bytes(b"tampered\n")
            with self.assertRaises(CheckError):
                lineage.committed_evidence_map(root, "w", records, historical=True)
        with tempfile.TemporaryDirectory() as tmp:
            root, original, snap, records = self.setup(tmp)
            records[0][1]["artifact_snapshots"][0]["snapshot"] = {"ref": original["ref"], "sha256": original["sha256"]}
            with self.assertRaises(CheckError):
                lineage.committed_evidence_map(root, "w", records, historical=True)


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
                patch.object(recovery, "closed", return_value=[]):
            with self.assertRaises(CheckError):
                recovery.committed_owner(Path("."), {}, active)
        with patch.object(recovery, "context", return_value=({}, {}, "w")), \
                patch.object(recovery, "closed", return_value=[({}, {"boundary": {"ref": "other", "sha256": "c"}})]):
            with self.assertRaises(CheckError):
                recovery.committed_owner(Path("."), {}, active)
        with patch.object(recovery, "context", return_value=({}, {}, "w")), \
                patch.object(recovery, "closed", return_value=[({}, {"boundary": active})]):
            self.assertEqual(recovery.committed_owner(Path("."), {}, active)["outcome"], "lease_already_released")

    def test_outstanding_blocks_committed_lease_recovery(self):
        with patch.object(recovery, "context", return_value=({"expected_review": {"ref": "a"}}, {}, "w")):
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
                patch.object(recovery, "pointer", side_effect=[boundary, {"outcome": "unknown"}]):
            with self.assertRaises(CheckError):
                recovery.no_start(Path("."), state, {"diagnostic": {}})


class RecoveryOwnerEpochTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        (self.root / ".git/info/exclude").write_text(".agents/orchestration/runtime/\n", encoding="utf-8")
        (self.root / ".agents/orchestration/runtime/w-evidence").mkdir(parents=True)
        self.state = {"workflow_id": "w", "current_state": "CODE_REVIEW",
                      "execution": {"project_knowledge": {"results": []}},
                      "metadata": {"raw_context": {"agent_outputs": []}}}

    def write_boundary(self, **overrides):
        value = {"contract": "knowledge-core-review-boundary/v1", "workflow_id": "w",
                 "dispatch_id": "d1", "role": "code_reviewer", "state": "CODE_REVIEW",
                 "intent_digest": "a"*64, "native_owner": "1"*64, "owner_epoch": 1, **overrides}
        ref = ".agents/orchestration/runtime/w-evidence/b.json"
        raw = canonical_bytes(value)
        (self.root / ref).write_bytes(raw)
        self.active = {"ref": ref, "sha256": digest_bytes(raw)}
        self.state["execution"]["project_knowledge"]["outstanding_boundary"] = self.active
        return value

    def write_chain(self, boundary, owner):
        claim = {"ref": ".agents/orchestration/runtime/w-evidence/c.json", "sha256": "b"*64}
        self.state["execution"]["project_knowledge"]["dispatch_claim"] = claim

        def put(phase, value):
            ref = lifecycle.lifecycle_ref("w", self.active, phase)
            raw = canonical_bytes(value)
            (self.root / ref).write_bytes(raw)
            return {"ref": ref, "sha256": digest_bytes(raw)}

        admission = put("admitted", {"contract": "knowledge-core-native-admission/v1", "workflow_id": "w",
            "boundary": self.active, "claim": claim, "dispatch_id": "d1", "role": "code_reviewer",
            "state": "CODE_REVIEW", "owner": owner, "tool_call_id": "call-1", "index": 0})
        start = put("started", {"contract": "knowledge-core-native-start/v1", "admission": admission,
            "child_id": "child-1", "session_sha256": "d"*64})
        put("terminal", {"contract": "knowledge-core-native-terminal/v1", "admission": admission,
            "started": start, "child_id": "child-1", "session_sha256": "d"*64, "status": "completed"})
        return claim

    def ownership(self, epoch, owner="1"*64):
        return {"mode": "not_enrolled", "owner_epoch": epoch, "binding_owner": owner,
                "external_recovery_available": False, "local_recovery_available": False}

    def status(self, ownership):
        k = self.state["execution"]["project_knowledge"]
        with patch.object(recovery, "context", return_value=(k, {}, "w")), \
                patch("knowledge_owner_recovery.owner_status", return_value=ownership):
            return recovery.recovery_status(self.root, self.state)

    def test_vp007_recovery_status_refuses_mismatched_boundary_owner(self):
        for name, value, epoch, owner in (
                ("owner_epoch", {"owner_epoch": 0, "native_owner": "1"*64}, 1, "1"*64),
                ("native_owner", {"owner_epoch": 1, "native_owner": "2"*64}, 1, "1"*64)):
            with self.subTest(field=name):
                boundary = self.write_boundary(**value)
                self.write_chain(boundary, boundary["native_owner"])
                with self.assertRaises(CheckError) as refused:
                    self.status(self.ownership(epoch, owner))
                self.assertEqual(str(refused.exception), "Outstanding boundary differs from verified owner epoch")
                self.assertEqual(refused.exception.code, "core_recovery_invalid")

    def test_vp007_not_enrolled_owner_does_not_raise_the_epoch_refusal(self):
        boundary = self.write_boundary()
        self.write_chain(boundary, boundary["native_owner"])
        result = self.status(self.ownership(None))
        self.assertEqual(result["outcome"], "recovery_status")
        self.assertFalse(result["transition_authorized"])
        self.assertEqual(result["status"], "completed")


if __name__ == "__main__":
    unittest.main()
