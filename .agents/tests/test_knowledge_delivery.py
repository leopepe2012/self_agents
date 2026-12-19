#!/usr/bin/env python3
"""Knowledge context delivery checks; no provider delivery attestation."""
import argparse
import json
import hashlib
import tempfile
import shutil
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from knowledge_delivery import bound_references, runtime_epoch
from check_knowledge_targets import CheckError
from dispatch_assurance import record_digest


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.directory = ".agents/orchestration/runtime/wf-test-evidence/assurance"
        self.doc = ".agents/domain/refund.md"
        self.args = argparse.Namespace(workflow_id="wf-test", role="implementer", dispatch_id="d1",
                                       assurance_dir=self.directory, assurance_input=self.directory + "/input.json",
                                       binding_sha256=None)
        self.dispatch = {"workflow_id": "wf-test", "agent": "implementer"}
        self.doc_hash = self.write(self.doc, b"Refund rules")
        self.prompt_hash = self.write(self.directory + "/prompt.txt", b"Bound prompt")
        self.input = {"dispatch_id": "d1", "dispatch": self.dispatch,
                      "references": [{"path": self.doc, "category": "evidence", "active": True},
                                     {"path": ".agents/domain/other.md", "category": "evidence", "active": False}]}
        self.bind()

    def write(self, path, data):
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        if not isinstance(data, bytes):
            data = json.dumps(data).encode()
        target.write_bytes(data)
        return hashlib.sha256(data).hexdigest()

    def bind(self):
        input_hash = self.write(self.args.assurance_input, self.input)
        bundle = {"dispatch_id": "d1", "dispatch": self.dispatch, "agent": "implementer",
                  "frozen": {self.args.assurance_input: input_hash, self.doc: self.doc_hash},
                  "prompt_sha256": self.prompt_hash}
        bundle["bundle_sha256"] = record_digest(bundle, "bundle_sha256")
        self.write(self.directory + "/bundle.json", bundle)
        binding = {"bundle_sha256": bundle["bundle_sha256"], "prompt_sha256": self.prompt_hash,
                   "prompt_bytes_checked": True}
        binding["binding_sha256"] = record_digest(binding, "binding_sha256")
        self.write(self.directory + "/binding.json", binding)
        self.args.binding_sha256 = binding["binding_sha256"]

    def test_bound_active_refs_only_and_tampered_input(self):
        refs, provenance = bound_references(self.root, self.args, {}, None)
        self.assertEqual(refs, {self.doc: self.doc_hash})
        self.assertEqual(provenance, "local_bound_prompt")
        self.input["references"][0]["active"] = False
        self.write(self.args.assurance_input, self.input)
        with self.assertRaises(CheckError):
            bound_references(self.root, self.args, {}, None)

    def test_native_prompt_mismatch(self):
        journal_ref = ".agents/orchestration/runtime/wf-test-evidence/knowledge-native.json"
        state = {"workflow_id": "wf-test", "execution": {"project_knowledge": {"native_guard": journal_ref}}}
        entry = {"dispatch_id": "d1", "native_id": "native_" + "1" * 32,
                 "role": "implementer", "phase": "result", "intent_digest": "2" * 64,
                 "state": "IMPLEMENTATION", "baseline": {"ref": self.directory.rsplit("/", 1)[0] + "/native-b.json", "sha256": "3" * 64},
                 "readiness": None, "status": "completed", "prompt_sha256": "4" * 64}
        journal = {"contract": "knowledge-native/v1", "workflow_id": "wf-test", "entries": [entry]}
        self.write(journal_ref, journal)
        with self.assertRaises(CheckError):
            bound_references(self.root, self.args, {}, state)
        entry["prompt_sha256"] = self.prompt_hash
        self.write(journal_ref, journal)
        self.assertEqual(bound_references(self.root, self.args, {}, state)[1], "native_task_prompt_bound")

    def test_mutation_epoch_changes_without_git(self):
        # A real accepted core mutation changes the epoch without Git replay:
        # the same live v6 lifecycle, snapshotted at PRE open (no accepted
        # mutation yet) and at TESTING open (the implementer commit closed).
        # The epoch digests retained evidence; git is only the ignored-evidence
        # membership precondition, never replayed into the epoch.
        from test_check_knowledge_targets import WORKFLOW_ID
        from test_knowledge_candidate_integration import core_lifecycle_captures, remove_git_dir
        captures = core_lifecycle_captures()
        epochs, later = [], None
        for point in ("pre_open_pre_implement_testing", "pre_open_testing"):
            root = Path(tempfile.mkdtemp(prefix="mutation-epoch-"))
            self.addCleanup(remove_git_dir, root)
            shutil.copytree(captures[point], root, dirs_exist_ok=True)
            state_ref = f".agents/orchestration/runtime/{WORKFLOW_ID}.json"
            state, epoch = runtime_epoch(root, state_ref, WORKFLOW_ID)
            self.assertIsNotNone(epoch)
            epochs.append(epoch)
            later = state
        self.assertNotEqual(epochs[0], epochs[1])
        knowledge = later["execution"]["project_knowledge"]
        self.assertEqual([entry["dispatch_id"] for entry in knowledge["results"]],
                         ["pre_implement_testing-1-1", "implementation-1-1"])
        self.assertEqual(len(knowledge["boundary_history"]), 2)
        resolution = json.loads((root / knowledge["boundary_history"][1]["ref"]).read_text(encoding="utf-8"))
        self.assertEqual(resolution["dispatch_id"], "implementation-1-1")
        self.assertEqual(resolution["outcome"], "accepted")


if __name__ == "__main__":
    unittest.main()
