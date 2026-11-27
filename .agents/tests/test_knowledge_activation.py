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
    def test_b2_final_delivery_outcomes_and_partial_observations(self):
        from knowledge_stage_evidence import verify_final_report
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"source.md").write_text("fixture source",encoding="utf-8")
            (root/"evidence.log").write_text("fixture failure",encoding="utf-8")
            state={"artifacts":{"verification_plan":"verification.md","test_execution_plan":"plan.json"},
                   "testing":{"source_state":"IMPLEMENTATION"}}
            plan={"source_change_ref":"source.md","selected_cases":{"required":["VP1","VP2"]}}
            report={"status":"failed","verification_plan_ref":"verification.md",
                    "test_execution_plan_ref":"plan.json","source_change_ref":"source.md",
                    "testing_source_state":"IMPLEMENTATION",
                    "case_results":[{"case_id":"VP1","result":"failed","evidence_mode":"executed",
                                     "evidence_refs":["evidence.log"]}],
                    "failures":[{"case_id":"VP1","classification":"production_code","probable_cause":"assertion failed"}],
                    "conclusion":{"result":"failed","blocking_failures":["VP1"]}}
            self.assertEqual(verify_final_report(root,state,plan,report,require_success=False),{"production_code"})
            with self.assertRaises(CheckError):
                verify_final_report(root,state,plan,report)
            blocked={**report,"status":"blocked","case_results":[],
                     "failures":[{"classification":"environment_or_tooling","probable_cause":"runner unavailable"}],
                     "conclusion":{"result":"blocked","blocking_failures":["runner unavailable"]}}
            self.assertEqual(verify_final_report(root,state,plan,blocked,require_success=False),{"environment_or_tooling"})
            second={**report["case_results"][0],"case_id":"VP2"}
            with self.assertRaisesRegex(CheckError,"Failed cases lack classified diagnostics: VP2"):
                verify_final_report(root,state,plan,{**report,"case_results":[*report["case_results"],second]},require_success=False)
            with self.assertRaisesRegex(CheckError,"Failed cases lack classified diagnostics: VP1"):
                verify_final_report(root,state,plan,{**report,"failures":blocked["failures"]},require_success=False)
            both={**report,"case_results":[*report["case_results"],second],
                  "failures":[*report["failures"],{"case_id":"VP2","classification":"unknown","probable_cause":"unclassified assertion"}]}
            self.assertEqual(verify_final_report(root,state,plan,both,require_success=False),{"production_code","unknown"})
            for invalid in (
                {**blocked,"failures":[]},
                {**report,"failures":[{"case_id":"VP3","classification":"production_code","probable_cause":"unknown case"}]},
                {**report,"case_results":[{**report["case_results"][0],"result":"passed"}]},
                {**report,"case_results":[{**report["case_results"][0],"evidence_mode":"reused"}]},
                {**report,"status":"passed","conclusion":{"result":"passed","blocking_failures":[]}},
            ):
                with self.subTest(invalid=invalid), self.assertRaises(CheckError):
                    verify_final_report(root,state,plan,invalid,require_success=False)

    def test_tester_mixed_classification_requires_conservative_block(self):
        from knowledge_stage_evidence import tester_allowed_events
        for phase,blocked,examples in (
            ("TESTING","testing_blocked",[
                ({"production_code"},{"production_failure"}),
                ({"test_artifact"},{"test_artifact_failure"}),
                ({"production_code","unknown"},{"testing_blocked"}),
                ({"test_artifact","environment_or_tooling"},{"testing_blocked"}),
                ({"production_code","test_artifact"},{"testing_blocked"}),
                ({"verification_plan_gap","unknown"},{"testing_blocked"})]),
            ("PRE_IMPLEMENT_TESTING","pre_testing_blocked",[
                ({"test_artifact"},{"test_artifact_failure"}),
                ({"verification_plan_gap"},{"spec_or_scope_change_required"}),
                ({"test_artifact","verification_plan_gap"},{"pre_testing_blocked"}),
                ({"verification_plan_gap","unknown"},{"pre_testing_blocked"})])):
            for classes,expected in examples:
                with self.subTest(phase=phase,classes=classes):
                    self.assertEqual(tester_allowed_events(phase,"failed",classes),expected)
            self.assertEqual(tester_allowed_events(phase,"failed",set()),set())
            self.assertEqual(tester_allowed_events(phase,"failed",{"foreign"}),set())
            self.assertEqual(tester_allowed_events(phase,"ready" if phase.startswith("PRE") else "passed",{"unknown"}),set())

    def test_b2_pre_blocked_delivery_without_fabricated_manifest(self):
        from knowledge_stage_evidence import verify_pre_report
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"source.json").write_text("{}",encoding="utf-8")
            state={"artifacts":{"verification_plan":"verification.md","pre_test_execution_plan":"pre-plan.json",
                                "base_spec_test_manifest":None}}
            plan={"verification_plan_ref":"verification.md","source_snapshot_ref":"source.json"}
            raw=b"\x60\x60\x60yaml\npre_test_report:\n  status: blocked\n  cycle_token: token\n  pre_test_execution_plan_ref: pre-plan.json\n  manifest_ref: null\n  source_snapshot_ref: source.json\n  observations: []\n  blockers:\n    - classification: environment_or_tooling\n      detail: runner unavailable\n\x60\x60\x60\n"
            result={"cycle_token":"token","manifest_ref":None}
            self.assertEqual(verify_pre_report(root,state,plan,raw,result,require_success=False),{"environment_or_tooling"})
            with self.assertRaises(CheckError):
                verify_pre_report(root,state,plan,raw,result)
            with self.assertRaises(CheckError):
                verify_pre_report(root,state,plan,raw.replace(b"environment_or_tooling",b"production_code"),result,require_success=False)
            with self.assertRaises(CheckError):
                verify_pre_report(root,state,plan,raw,{**result,"cycle_token":"stale"},require_success=False)

    def test_preparation_parser_uses_prospective_scope_and_reports_independent_errors(self):
        from knowledge_stage_evidence import parse_preparation_declaration
        raw=b"""\x60\x60\x60yaml
preparation_targets:
  - surface_id: s1
    path: src/a.py
    kind: method
    signature: public method
    task_ids: [T1]
    obligation_ids: [O1]
\x60\x60\x60
"""
        self.assertEqual(list(parse_preparation_declaration(raw,["src/a.py"])),["s1"])
        bad=raw.replace(b"kind: method",b"kind: invalid").replace(b"signature: public method",b"signature: >-")
        with self.assertRaises(CheckError) as caught:
            parse_preparation_declaration(bad,["src/b.py"])
        for message in ("outside checked scope","invalid preparation target kind","signature"):
            self.assertIn(message,str(caught.exception))

    def test_explicit_unknown_profile_is_not_legacy(self):
        from workflow_definition import core_contract_profile, B1_CONTRACT_PROFILE, plan_check_contract, profile_history_required
        self.assertIsNone(core_contract_profile({}))
        self.assertEqual(plan_check_contract({}),"knowledge-plan-check/v2")
        pinned={"contract_profile":B1_CONTRACT_PROFILE}
        self.assertEqual(plan_check_contract(pinned),"knowledge-plan-check/v3")
        with patch("workflow_definition.CURRENT_DEFINITION_VERSION",5):
            self.assertTrue(profile_history_required(pinned))
        for value in (None,"unknown"):
            with self.assertRaisesRegex(ValueError,"Unsupported explicit"):
                core_contract_profile({"contract_profile":value})

    def test_pinned_preparation_projection_and_legacy_receipt(self):
        from knowledge_plan_contract import preparation_identity, verify_plan_contract, verify_live_plan
        from workflow_definition import B1_CONTRACT_PROFILE
        from check_knowledge_targets import digest_bytes
        raw=b"\x60\x60\x60yaml\npreparation_targets: []\nno_preparation_rationale: Existing surfaces\n\x60\x60\x60\n"
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"plan.md").write_bytes(raw)
            from check_knowledge_targets import canonical_digest
            scope={"contract":"knowledge-scope-check/v1","workflow_id":"w","plan_ref":"plan.md",
                   "plan_digest":digest_bytes(raw),"scope_digest":canonical_digest(["src/a.py"]),
                   "planned_paths":["src/a.py"],"policy_digest":"a"*64}
            k={"contract_profile":B1_CONTRACT_PROFILE}
            plan={**scope,"contract":"knowledge-plan-check/v3","preparation":preparation_identity(raw,scope["planned_paths"])}
            verify_live_plan(root,k,plan,scope)
            for bad in ({"contract":"knowledge-plan-check/v2"}, {"preparation":{**plan["preparation"],"declaration_digest":"0"*64}}):
                with self.assertRaises(CheckError):
                    verify_plan_contract(k,{**plan,**bad},scope)
            with self.assertRaises(CheckError):
                verify_plan_contract({},plan,scope)
            (root/"plan.md").write_bytes(raw+b"changed")
            verify_plan_contract(k,plan,scope)
            with self.assertRaises(CheckError):
                verify_live_plan(root,k,plan,scope)

    def test_publication_observation_does_not_attribute_concurrent_change(self):
        from knowledge_request_validation import publication_observation
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            path=root/"state.json"
            path.write_bytes(b"before")
            before=digest_bytes(b"before")
            self.assertFalse(publication_observation(root,"state.json",before)["state_mutated"])
            path.write_bytes(b"after")
            observed=publication_observation(root,"state.json",before)
            self.assertIsNone(observed["state_mutated"])
            self.assertTrue(observed["state_bytes_changed"])
            self.assertTrue(publication_observation(root,"state.json",before,
                            confirmed_sha=digest_bytes(b"after"))["state_mutated"])

    def test_reconciliation_cannot_cover_unaccounted_new_target(self):
        from knowledge_stage_evidence import verify_preparation_accounting
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"report.md").write_text("Reconciliation evidence",encoding="utf-8")
            manifest={"reconciliation_report_ref":{"path":"report.md","fragment":"cleanup"}}
            with self.assertRaisesRegex(CheckError,"New preparation target"):
                verify_preparation_accounting(root,{"new":{"path":"src/a.py"}},manifest,[],profiled=True)
            target={"path":"src/a.py","disposition":"cleanup","report_ref":"report.md"}
            verify_preparation_accounting(root,{"old":target},manifest,[],profiled=True)
            with self.assertRaisesRegex(CheckError,"report differs"):
                verify_preparation_accounting(root,{"old":{**target,"report_ref":"other.md"}},manifest,[],profiled=True)
            with self.assertRaisesRegex(CheckError,"fragment differs"):
                verify_preparation_accounting(root,{"old":{**target,"report_fragment":"other"}},manifest,[],profiled=True)

    def test_request_builder_does_not_create_evidence(self):
        from knowledge_request_validation import build_request
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            state={"workflow_id":"w"}
            ptr={"ref":"existing","sha256":"a"*64}
            result=build_request(root,state,"activation-plan",{"fields":{"scope_check":ptr}})
            self.assertEqual(result,{"request":{"scope_check":ptr},"request_complete":True})
            self.assertEqual(list(root.iterdir()),[])
            with self.assertRaises(CheckError):
                build_request(root,state,"activation-plan",{"fields":{},"evidence_refs":{}})
            with self.assertRaises(CheckError):
                build_request(root,state,"activation-plan",{"decision_fields":{}})

    def test_request_validation_is_typed(self):
        from knowledge_request_validation import validate_request
        with self.assertRaises(CheckError) as misplaced:
            validate_request("transition-publish",{"target":"TESTING","completion":None})
        self.assertEqual(misplaced.exception.path,"$.completion")
        self.assertEqual(misplaced.exception.code,"request_field_invalid")
        with self.assertRaises(CheckError) as caught:
            validate_request("activation-plan",{})
        self.assertEqual(caught.exception.code,"request_field_required")
        self.assertEqual(caught.exception.path,"$.scope_check")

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
