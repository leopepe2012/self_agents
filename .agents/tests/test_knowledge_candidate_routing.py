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
import workflow_definition as definitions
import knowledge_runtime as runtime
import tester_stage


class CandidateRoutingTests(unittest.TestCase):
    def test_shared_lifecycle_route_matrix_before_and_after_switch(self):
        from copy import deepcopy
        from knowledge_bootstrap import fragment
        for name in sorted(definitions.DELIVERY):
            state={"workflow_definition_version":6,"workflow_name":name,"current_state":"PLAN_REVIEW",
                   "execution":{"project_knowledge":fragment({"ref":"policy","sha256":"a"*64})}}
            self.assertEqual(definitions.lifecycle_kind(state),"core")
            self.assertEqual(definitions.phase_kind(state,"core-prepare"),"core")
            with self.assertRaisesRegex(ValueError,"legacy checkpoint"):
                definitions.phase_kind(state,"plan")
            with patch.object(definitions,"CURRENT_DEFINITION_VERSION",5):
                with self.assertRaisesRegex(ValueError,"staged"):
                    definitions.phase_kind(state,"verify")
            with patch.object(definitions,"CURRENT_DEFINITION_VERSION",6):
                self.assertEqual(definitions.phase_kind(state,"verify"),"core")
                old={**state,"workflow_definition_version":5,"execution":{}}
                with self.assertRaisesRegex(ValueError,"resume is blocked"):
                    definitions.phase_kind(old,"verify")
                old["current_state"]="CANCELLED"
                self.assertEqual(definitions.phase_kind(old,"verify"),"legacy")
                with self.assertRaisesRegex(ValueError,"Historical"):
                    definitions.phase_kind(old,"result")
            for value in (None,{"mode":"knowledge-v2-pilot"},{"mode":"knowledge-v2","adoption_ref":"fake"}):
                broken=deepcopy(state)
                broken["execution"]["project_knowledge"]=value
                with self.assertRaises(ValueError):
                    definitions.phase_kind(broken,"core-prepare")
            missing=deepcopy(state)
            missing["execution"].pop("project_knowledge")
            self.assertEqual(definitions.phase_kind(missing,"bootstrap"),"core")
            with self.assertRaises(ValueError):
                definitions.phase_kind(missing,"verify")
            marked=deepcopy(state)
            marked["metadata"]={"additional_context":{"notes":["project_knowledge=v2_pilot; approval_ref=legacy"]}}
            with self.assertRaisesRegex(ValueError,"legacy knowledge enrollment"):
                definitions.phase_kind(marked,"core-prepare")
            native=deepcopy(state)
            native["execution"]["project_knowledge"]["native_guard"]="native"
            with self.assertRaisesRegex(ValueError,"ownership are separate"):
                definitions.phase_kind(native,"core-prepare")
        excluded={"workflow_definition_version":6,"workflow_name":"wf_code_review","current_state":"CODE_REVIEW","execution":{}}
        self.assertEqual(definitions.lifecycle_kind(excluded),"excluded")
        with self.assertRaises(ValueError):
            definitions.phase_kind(excluded,"bootstrap")
        excluded["execution"]["project_knowledge"]={}
        with self.assertRaisesRegex(ValueError,"Excluded"):
            definitions.lifecycle_kind(excluded)

    def test_normal_core_validator_uses_same_candidate_reader_after_switch(self):
        from knowledge_bootstrap import fragment
        state={"workflow_id":"routing-fixture","workflow_definition_version":6,"workflow_name":"wf_quick_update","current_state":"QUICK_ANALYSIS",
               "execution":{"project_knowledge":fragment({"ref":"policy","sha256":"a"*64})}}
        with patch.object(runtime,"verify_default_policy"), patch.object(runtime,"native_enrollment"), patch.object(runtime,"journal",return_value=None), patch("knowledge_candidate_validation.candidate_errors",return_value=["fixture refusal"]) as verify:
            with patch.object(definitions,"CURRENT_DEFINITION_VERSION",5):
                self.assertIn("staged",runtime.knowledge_runtime_errors(Path("."),state)[0])
            verify.assert_not_called()
            with patch.object(definitions,"CURRENT_DEFINITION_VERSION",6):
                self.assertEqual(runtime.knowledge_runtime_errors(Path("."),state),["fixture refusal"])
            verify.assert_called_once_with(Path("."),state,require_binding=True)

    def test_normal_tester_routes_core_when_definition_switches(self):
        from knowledge_bootstrap import fragment
        state={"workflow_definition_version":6,"workflow_name":"wf_quick_update","current_state":"TESTING",
               "execution":{"project_knowledge":fragment({"ref":"policy","sha256":"a"*64})}}
        with patch.object(definitions,"CURRENT_DEFINITION_VERSION",5):
            with self.assertRaisesRegex(tester_stage.Refusal,"candidate-v6"):
                tester_stage.verify_candidate_stage(Path("."),state,opening=True,explicit=False)
        with patch.object(definitions,"CURRENT_DEFINITION_VERSION",6), patch("knowledge_candidate_validation.candidate_errors",return_value=[]) as verify, patch("knowledge_worktree.require_free"):
            self.assertTrue(tester_stage.verify_candidate_stage(Path("."),state,opening=True,explicit=False))
            verify.assert_called_once_with(Path("."),state,require_binding=True)
        with self.assertRaisesRegex(tester_stage.Refusal,"claimed core boundary"):
            with patch("knowledge_candidate_validation.candidate_errors",return_value=[]):
                tester_stage.verify_candidate_stage(Path("."),state,opening=False,explicit=True)

    def test_candidate_flag_does_not_bypass_active_binding(self):
        from knowledge_bootstrap import fragment
        from knowledge_candidate_validation import candidate_errors
        state={"workflow_definition_version":6,"workflow_name":"wf_quick_update",
               "workflow_id":"w","current_state":"QUICK_ANALYSIS",
               "execution":{"project_knowledge":fragment({"ref":"policy","sha256":"a"*64})}}
        with patch.object(definitions,"CURRENT_DEFINITION_VERSION",6), patch("knowledge_candidate_validation.verify_default_policy"), patch("knowledge_candidate_validation.ignored_runtime_ref"), patch("knowledge_lifecycle.current_binding",return_value=None):
            self.assertIn("durable actual main-session binding",candidate_errors(Path("."),state)[0])
            with self.assertRaisesRegex(tester_stage.Refusal,"durable actual main-session binding"):
                tester_stage.verify_candidate_stage(Path("."),state,opening=True,explicit=True)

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
                from knowledge_bootstrap import fragment
                state = {"workflow_id": "w", "workflow_definition_version": 6,
                         "workflow_name":"wf_quick_update","current_state":"IMPLEMENTATION",
                         "execution": {"project_knowledge": {**fragment({"ref":"policy","sha256":"a"*64}),
                                                             key: {"ref": "x"}}}}
                target.write_bytes(canonical_bytes(state))
                binding = dict(session_sha256="b" * 64)
                with (
                    patch("knowledge_bootstrap.verify_default_policy"),
                    patch.object(delivery, "journal", return_value=None),
                    patch("knowledge_lifecycle.current_binding", return_value=binding),
                ):
                    self.assertIsNone(delivery.runtime_epoch(root, ref, "w")[1])


if __name__ == "__main__":
    unittest.main()
