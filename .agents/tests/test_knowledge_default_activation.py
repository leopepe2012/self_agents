"""F04 active definition-6 regressions. Real Git/CLI, synthetic runner identity.

The legacy fixture lane tests v5 behavior separately. These tests execute the
unmodified active candidate source, normal validator and ordinary tester CLI.
They do not certify installed OMP lifecycle or provider delivery.
"""
import copy
import json
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

import test_knowledge_candidate_integration as integration
from test_check_knowledge_targets import Workspace, REPO_ROOT, sha256
from knowledge_bootstrap import canonical_bytes, fragment
from knowledge_stage_evidence import demonstrated_passes
from knowledge_transition import model
from workflow_definition import DELIVERY, CURRENT_DEFINITION_VERSION

SCRIPTS=REPO_ROOT/".agents/scripts"
RUNTIME=".agents/orchestration/runtime/"


def _host_publish(root, ref, expected, action, request):
    workflow = Path(ref).stem
    response = integration._submit_request(root, workflow, expected,
        f"{workflow}:{action}-fixture", action, request)
    return response["result"]


class DefaultActivationTests(unittest.TestCase):
    def assert_unprofiled_v6_contract(self):
        """PRE-O-001 / VP-001: delivery v6 is unprofiled; legacy profile registration/reader is gone."""
        import inspect
        import workflow_definition as wd
        import knowledge_bootstrap as kb
        for name in ("S_CONTRACT_PROFILE","HARNESS_CONTRACT_PROFILE","S_PROFILE_WRITER_ENABLED",
                     "HARNESS_ENROLLMENT_ENABLED","s_profile","harness_profile","fresh_core_profile"):
            with self.subTest(legacy_profile_symbol=name):
                self.assertFalse(hasattr(wd,name),name+" must be retired from workflow_definition")
        with self.subTest(legacy_profile_registration="fragment"):
            self.assertNotIn("profile",inspect.signature(kb.fragment).parameters)

    def template(self,root,name):
        raw=(root/".agents/orchestration"/name/"state-model.md").read_text(encoding="utf-8")
        state=json.loads(re.search(r"## Runtime state template[\s\S]*?\x60\x60\x60json\n([\s\S]*?)\n\x60\x60\x60",raw)[1])
        state.update(workflow_id="activation-fixture")
        state["metadata"]["updated_at"]="2026-11-26T00:00:00Z"
        return state

    def workspace(self):
        ws=Workspace(self,index=False)
        root=ws.root
        with (root/".git/info/exclude").open("a",encoding="utf-8") as handle:
            handle.write("\n.agents/orchestration/runtime/\n")
        shutil.copytree(REPO_ROOT/".agents/orchestration",root/".agents/orchestration",
                        ignore=shutil.ignore_patterns("runtime"),dirs_exist_ok=True)
        ws.commit("fixture authoritative v6 contracts")
        return ws

    def cli(self,root,script,*args,ok=True):
        p=subprocess.run([sys.executable,str(SCRIPTS/script),"--root",str(root),*args],
                         cwd=root,capture_output=True,text=True,encoding="utf-8")
        self.assertEqual(p.returncode==0,ok,p.stdout+p.stderr)
        return p

    def save(self,ws,ref,value):
        raw=canonical_bytes(value)
        ws.write(ref,raw.decode("utf-8"))
        return sha256(raw)

    def test_staged_release_boundary_and_definition_kinds(self):
        # Current staged-release checkpoint, not installed OMP certification.
        # Profile pins, writer switches and the profile reader are retired (REQ-001):
        # only the generic v6 definition, phase and lifecycle classification remains.
        import workflow_definition as wd
        self.assertEqual(wd.DELIVERY,frozenset(("wf_feature_development","wf_bug_resolving","wf_quick_update")))
        self.assertEqual(wd.CURRENT_DEFINITION_VERSION,6)
        k=fragment(None)
        before=copy.deepcopy(k)
        state={"workflow_definition_version":6,"workflow_name":"wf_feature_development",
               "current_state":"COMPLETED","execution":{"project_knowledge":k}}
        for phase in ("core-history","core-resolve"):
            with self.subTest(phase=phase), self.assertRaisesRegex(ValueError,"Historical state is read-only"):
                wd.phase_kind(state,phase)
        self.assertEqual(k,before)
        self.assertEqual(wd.lifecycle_kind({"workflow_definition_version":6,
            "workflow_name":"wf_code_review","execution":{}}),"excluded")
        self.assertIsNotNone(wd.definition_error({"workflow_definition_version":5},False))
        self.assertIsNone(wd.definition_error({"workflow_definition_version":5},True))

    def test_current_templates_and_default_bootstrap_all_delivery_routes(self):
        self.assertEqual(CURRENT_DEFINITION_VERSION,6)
        for name in sorted(DELIVERY):
            with self.subTest(name=name):
                ws=self.workspace()
                root=ws.root
                state=self.template(root,name)
                self.assertEqual(state["workflow_definition_version"],6)
                self.assertEqual(state["execution"]["project_knowledge"],fragment(None))
                workflow=state["workflow_id"]
                ref=RUNTIME+workflow+".json"
                expected=self.save(ws,ref,state)
                self.cli(root,"validate_runtime_state.py","--state",ref,ok=False)
                proposal=_host_publish(root, ref, expected, "bootstrap-publish", {})
                self.assertEqual(proposal["outcome"],"ready")
                self.assertEqual(proposal["policy_snapshot"]["policy_mode"],"auto")
                self.assertEqual(proposal["policy_snapshot"]["initial_registry_status"],"missing")
                self.assertFalse((root/".agents/domain/index.md").exists())
                state=json.loads((root/ref).read_text(encoding="utf-8"))
                self.assertNotIn("contract_profile",state["execution"]["project_knowledge"])
                self.assertNotIn("retry_policy",state["execution"]["project_knowledge"])
                self.cli(root,"validate_runtime_state.py","--state",ref)
                self.cli(root,"knowledge_runtime.py","--state",ref,"--phase","verify")
                request_ref=RUNTIME+workflow+"-evidence/missing-scope-request.json"
                self.save(ws,request_ref,{})
                before=sha256((root/ref).read_bytes())
                for operation,field in (("activation-plan","scope_check"),("activation-intent","plan_check")):
                    outputs=[]
                    for phase,extra in ((operation,()),("core-request-preflight",("--preflight-operation",operation))):
                        refusal=self.cli(root,"knowledge_runtime.py","--state",ref,"--phase",phase,
                            *extra,"--core-request",request_ref,ok=False)
                        diagnostic=json.loads(refusal.stdout)
                        self.assertEqual(diagnostic["findings"][0]["code"],"request_field_required")
                        self.assertEqual(diagnostic["findings"][0]["path"],"$."+field)
                        self.assertFalse(diagnostic["state_mutated"])
                        self.assertFalse(diagnostic["transition_authorized"])
                        self.assertEqual(diagnostic["operation_outcome"]["recovery_disposition"],"targeted_correction")
                        self.assertEqual(diagnostic["operation_outcome"]["publication_outcome"],"not_required")
                        self.assertFalse(diagnostic["operation_outcome"]["retry_safe"])
                        self.assertEqual(sha256((root/ref).read_bytes()),before)
                        outputs.append(diagnostic)
                    self.assertEqual(outputs[0],outputs[1])
                for phase in ("core-request-build","core-request-preflight"):
                    refusal=self.cli(root,"knowledge_runtime.py","--state",ref,"--phase",phase,
                        "--preflight-operation","activation-plan","--core-request",request_ref,
                        "--expected-state-sha256","0"*64,ok=False)
                    diagnostic=json.loads(refusal.stdout)
                    self.assertEqual(diagnostic["findings"][0]["code"],"state_precondition_mismatch")
                    self.assertFalse(diagnostic["state_mutated"])
                    self.assertEqual(sha256((root/ref).read_bytes()),before)
                self.cli(root,"knowledge_runtime.py","--state",ref,"--phase","plan",ok=False)
                for flag in ((),("--candidate-v6",)):
                    changed=copy.deepcopy(state)
                    changed["execution"].pop("project_knowledge")
                    self.save(ws,ref,changed)
                    self.cli(root,"validate_runtime_state.py","--state",ref,*flag,ok=False)
                self.save(ws,ref,state)
                journal=RUNTIME+workflow+"-evidence/knowledge-native.json"
                self.save(ws,journal,{"contract":"knowledge-native/v1","workflow_id":workflow,"entries":[]})
                self.cli(root,"validate_runtime_state.py","--state",ref,ok=False)
                for phase in ("verify","scope-plan","activation-plan"):
                    refused=self.cli(root,"knowledge_runtime.py","--state",ref,"--phase",phase,ok=False)
                    self.assertIn("Native enrollment was removed",refused.stdout)
                (root/journal).unlink()
                alias=RUNTIME+"alias.json"
                self.save(ws,alias,state)
                refused=self.cli(root,"knowledge_runtime.py","--state",alias,"--phase","verify",ok=False)
                self.assertIn("canonical state reference",refused.stdout)
                self.cli(root,"validate_runtime_state.py","--state",ref,"--candidate-v6")

    def b_cancel_surface(self,root,workflow,revision,name,payload,*,refused):
        """PRE-O-022 / VP-010,VP-018: B `cancel(user_decision_ref)` through the existing host `submit` path.

        Returns the host result when admitted. An unsupported action is missing Phase 2 behavior, not a refusal."""
        operations=integration._knowledge_operations
        ref=RUNTIME+workflow+".json"
        before=(root/ref).read_bytes()
        try:
            response=integration._submit_request(root,workflow,revision,f"{workflow}:p2-{name}","cancel",payload)
        except operations.OperationError as error:
            if error.code=="invalid_request" and "supported action" in str(error):
                self.fail("Phase 2 behavior missing: 'cancel' is not a supported submit action")
            if not refused:
                self.fail(f"cancel {name} must be admitted, refused with {error.code}: {error}")
            self.assertEqual((root/ref).read_bytes(),before,f"refused cancel {name} must not mutate state")
            return None
        if refused:
            self.fail(f"cancel {name} must be refused")
        return response

    def test_active_early_cancellation_has_real_transition_lineage(self):
        ws=self.workspace()
        root=ws.root
        state=self.template(root,"wf_quick_update")
        workflow=state["workflow_id"]
        ref=RUNTIME+workflow+".json"
        folder=RUNTIME+workflow+"-evidence/"
        expected=self.save(ws,ref,state)
        self.assertEqual(_host_publish(root, ref, expected, "bootstrap-publish", {})["outcome"], "ready")
        state=json.loads((root/ref).read_text(encoding="utf-8"))
        expected=sha256((root/ref).read_bytes())
        decision={"contract":"orchestrator-transition-decision/v1","workflow_id":workflow,
                  "from_state":"QUICK_ANALYSIS","event":"cancelled","to_state":"CANCELLED",
                  "guard":"user_cancelled","rationale":"fixture cancellation",
                  "evidence":[state["execution"]["project_knowledge"]["policy"]]}
        decision_ref=folder+"cancel.json"
        pointer={"ref":decision_ref,"sha256":self.save(ws,decision_ref,decision)}
        # Ordinary transition cannot be used to reach CANCELLED: only the user-authorized `cancel` can.
        bypass=None
        try:
            bypass=_host_publish(root,ref,expected,"transition-publish",
                                 {"event":"cancelled","target":"CANCELLED","decision":pointer})
        except integration._knowledge_operations.OperationError:
            pass
        self.assertIsNone(bypass,"Phase 2 behavior missing: ordinary transition-publish must not reach CANCELLED")
        self.assertEqual(sha256((root/ref).read_bytes()),expected,"refused bypass must not mutate state")
        # `cancel` without a retained user decision is refused and leaves the state untouched.
        self.b_cancel_surface(root,workflow,expected,"cancel-no-consent",
                              {"user_decision_ref":{"ref":folder+"missing-decision.md","sha256":"0"*64}},refused=True)
        self.b_cancel_surface(root,workflow,expected,"cancel-forged-consent",{"user_decision_ref":pointer},refused=True)
        consent=integration._host_request(root,"put-evidence",{
            "workflow_id":workflow,"name_hint":"p2-user-cancel-decision.md",
            "content_text":"User decision: cancel this workflow.\n"})["result"]
        self.b_cancel_surface(root,workflow,expected,"cancel",{"user_decision_ref":consent},refused=False)
        terminal=json.loads((root/ref).read_text(encoding="utf-8"))
        self.assertEqual(terminal["current_state"],"CANCELLED")
        self.assertIn(consent["sha256"],json.dumps(terminal),"cancellation lineage must carry the user decision")
        integration.remove_git_dir(root/".git")  # Windows Git objects are read-only
        self.cli(root,"validate_runtime_state.py","--state",ref)
        self.cli(root,"knowledge_runtime.py","--state",ref,"--phase","verify")

    def test_legacy_active_blocked_terminal_readable_and_code_review_excluded(self):
        ws=self.workspace()
        root=ws.root
        for name in sorted(DELIVERY|{"wf_code_review"}):
            with self.subTest(name=name):
                state=self.template(root,name)
                workflow=state["workflow_id"]
                ref=RUNTIME+workflow+".json"
                legacy=copy.deepcopy(state)
                legacy["execution"].pop("project_knowledge",None)
                legacy["workflow_definition_version"]=5
                self.save(ws,ref,legacy)
                legacy_bytes=(root/ref).read_bytes()
                self.cli(root,"validate_runtime_state.py","--state",ref,ok=False)
                self.assertEqual((root/ref).read_bytes(),legacy_bytes)
                if name in DELIVERY:
                    self.cli(root,"knowledge_runtime.py","--state",ref,"--phase","native-enrollment-check",ok=False)
                    self.assertEqual((root/ref).read_bytes(),legacy_bytes)
                terminal="CANCELLED"
                agent,approval_required,_=model(root,name)[0][terminal]
                legacy.update(current_state=terminal,active_agent=agent,status="cancelled")
                legacy["approval"]["required"]=approval_required
                self.save(ws,ref,legacy)
                terminal_bytes=(root/ref).read_bytes()
                self.cli(root,"validate_runtime_state.py","--state",ref)
                self.assertEqual((root/ref).read_bytes(),terminal_bytes)
                if name=="wf_code_review":
                    self.assertNotIn("project_knowledge",state["execution"])
                    self.save(ws,ref,state)
                    self.cli(root,"validate_runtime_state.py","--state",ref)
                    self.cli(root,"knowledge_runtime.py","--state",ref,"--phase","bootstrap",ok=False)
                    state["execution"]["project_knowledge"]=fragment(None)
                    self.save(ws,ref,state)
                    self.cli(root,"validate_runtime_state.py","--state",ref,ok=False)
        # Historical reads do not depend on current Git.
        integration.remove_git_dir(root/".git")
        legacy["execution"].pop("project_knowledge",None)
        self.save(ws,ref,legacy)
        self.cli(root,"validate_runtime_state.py","--state",ref)


    def test_active_feature_with_preparation(self):
        self.assert_unprofiled_v6_contract()
        integration.CandidateIntegrationTests.run_stages(self,lifecycle=True,preparation=True,active_v6=True)


    def test_w05a2b3_default_normalized_lifecycle(self):
        integration.CandidateIntegrationTests.run_stages(self,lifecycle=True,active_v6=True,
                                                          preparation=True,remediation="production",closure_unindexed="default")

    def test_w05c_nonprotected_tester_delivery_lifecycle(self):
        integration.CandidateIntegrationTests.run_stages(self,lifecycle=True,active_v6=True,
            closure_unindexed="default",tester_facade=True)

    def test_w05d_explicit_planning_trace_lifecycle(self):
        integration.CandidateIntegrationTests.run_stages(self,lifecycle=True,active_v6=True,
            closure_unindexed="default",planning_trace=True)

    def test_w05d_explicit_planning_trace_unit_lifecycle(self):
        integration.CandidateIntegrationTests.run_stages(self,lifecycle=True,active_v6=True,
            closure_unindexed="default",planning_trace=True,trace_units=True)

    def test_w05c_legacy_sealed_tester_lifecycle(self):
        integration.CandidateIntegrationTests.run_stages(self,lifecycle=True,active_v6=True,
            closure_unindexed="default",legacy_tester_seal=True)

    def test_active_bug(self):
        self.assert_unprofiled_v6_contract()
        integration.CandidateIntegrationTests.run_stages(self,lifecycle=True,workflow_name="wf_bug_resolving",active_v6=True)

    def test_active_quick(self):
        self.assert_unprofiled_v6_contract()
        integration.CandidateIntegrationTests.run_stages(self,lifecycle=True,workflow_name="wf_quick_update",active_v6=True,capture="no-capture")

    def test_active_greenfield_capture(self):
        integration.CandidateIntegrationTests.run_stages(self,lifecycle=True,active_v6=True,capture="greenfield")

    def test_active_supplied_bug_plan(self):
        integration.CandidateIntegrationTests.run_stages(self,lifecycle=True,workflow_name="wf_bug_resolving",active_v6=True,supplied_plan=True)

    def test_active_direct_pre_revision(self):
        integration.CandidateIntegrationTests.run_stages(self,lifecycle=True,active_v6=True,revision=True)

    def test_active_scope_expanding_remediation(self):
        integration.CandidateIntegrationTests.run_stages(self,lifecycle=True,active_v6=True,remediation="production",expand_scope=True)

    def test_active_legacy_tester_refuses_before_writing_evidence(self):
        import tester_stage
        from unittest.mock import patch
        for version in (None,5):
            state={"workflow_definition_version":version,"workflow_name":"wf_quick_update",
                   "current_state":"TESTING","execution":{}}
            with patch("knowledge_candidate_validation.candidate_errors") as verify:
                for opening in (True,False):
                    with self.assertRaisesRegex(tester_stage.Refusal,"resume is blocked"):
                        tester_stage.verify_candidate_stage(Path("."),state,opening=opening,explicit=False)
                verify.assert_not_called()



    def test_kgf_successful_case_protection_filters_failed_pre_and_ambiguous_mapping(self):
        """VP-012: only successfully demonstrated cases protect the canonical projection."""
        import tempfile
        from unittest.mock import patch
        from check_knowledge_targets import CheckError, digest_bytes
        from knowledge_plan_contract import protected_case_violations, successful_case_ids
        workflow = "wf-demo-1"
        folder = f".agents/orchestration/runtime/{workflow}-evidence/"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # The manifest is read through `pointer`, which accepts only ignored runtime evidence.
            subprocess.run(["git", "init", "-q", tmp], check=True)
            (root / ".gitignore").write_text(".agents/orchestration/runtime/\n", encoding="utf-8")

            def write(name, value):
                ref = folder + name
                raw = value if isinstance(value, bytes) else canonical_bytes(value)
                target = root / ref
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(raw)
                return {"ref": ref, "sha256": digest_bytes(raw)}

            def delivered(did, outcome, report, manifest):
                """A closed PRE record whose receipt keeps the passes its report and manifest showed."""
                passes = demonstrated_passes(root, workflow, "PRE_IMPLEMENT_TESTING", report,
                                             {"manifest": write(f"{did}-manifest.json", manifest)})
                return ({"dispatch_id": did, "role": "tester", "state": "PRE_IMPLEMENT_TESTING"},
                        {"outcome": outcome, "receipt": write(f"{did}-receipt.json", passes)})

            report = ("```yaml\npre_test_report:\n  observations:\n"
                      "    - artifact_id: PRE-O-001\n"
                      "      requirement_or_case_ids: [VP-001]\n"
                      "      observation: passed\n```\n").encode("utf-8")
            report_failed = ("```yaml\npre_test_report:\n  observations:\n"
                             "    - artifact_id: PRE-O-001\n"
                             "      requirement_or_case_ids: [VP-001]\n"
                             "      observation: passed\n"
                             "    - artifact_id: PRE-O-018\n"
                             "      requirement_or_case_ids: [VP-018]\n"
                             "      observation: failed\n```\n").encode("utf-8")
            report_later_failure = ("```yaml\npre_test_report:\n  observations:\n"
                                    "    - artifact_id: PRE-O-001\n"
                                    "      requirement_or_case_ids: [VP-001]\n"
                                    "      observation: expected_red\n```\n").encode("utf-8")
            manifest = {"entries": [{"artifact_id": "PRE-O-001",
                                     "requirement_or_case_ids": ["VP-001"]}]}
            manifest_failed = {"entries": [
                {"artifact_id": "PRE-O-001", "requirement_or_case_ids": ["VP-001"]},
                {"artifact_id": "PRE-O-018", "requirement_or_case_ids": ["VP-018"]}]}
            manifest_later = {"entries": [{"artifact_id": "PRE-O-001",
                                           "requirement_or_case_ids": ["VP-001"]}]}
            records = [delivered("pre-1", "accepted", report, manifest),
                       delivered("pre-2", "failed", report_failed, manifest_failed),
                       delivered("pre-3", "failed", report_later_failure, manifest_later)]
            state = {"workflow_id": workflow, "execution": {"project_knowledge": {}}}

            before = {"VP-001": {"id": "VP-001", "objective": "a"},
                      "VP-018": {"id": "VP-018", "objective": "b"}}
            mapping = [{"pre_obligation_id": "PRE-O-001",
                        "requirement_or_case_ids": ["VP-001"]},
                       {"pre_obligation_id": "PRE-O-018",
                        "requirement_or_case_ids": ["VP-018"]}]
            with patch("knowledge_core.closed", return_value=records):
                self.assertEqual(successful_case_ids(root, state, before, mapping), {"VP-001"})
                changed = copy.deepcopy(before)
                changed["VP-001"]["objective"] = "changed"
                self.assertEqual(protected_case_violations(
                    root, state, (before, mapping), (changed, mapping)), ["VP-001"])
                revisable = copy.deepcopy(before)
                revisable["VP-018"]["objective"] = "changed"
                self.assertEqual(protected_case_violations(
                    root, state, (before, mapping), (revisable, mapping)), [])
                expanded = copy.deepcopy(before)
                expanded["VP-020"] = {"id": "VP-020", "objective": "new"}
                self.assertEqual(protected_case_violations(
                    root, state, (before, mapping), (expanded, mapping)), [])
                remapped = copy.deepcopy(mapping)
                remapped[0]["requirement_or_case_ids"] = ["VP-001", "VP-018"]
                self.assertEqual(protected_case_violations(
                    root, state, (before, mapping), (before, remapped)), ["VP-001"])
                manifest["entries"][0]["requirement_or_case_ids"] = ["VP-999"]
                records[0] = delivered("pre-1", "accepted", report, manifest)
                with self.assertRaisesRegex(CheckError, "Unresolvable accepted-success VP mapping"):
                    successful_case_ids(root, state, before, mapping)


if __name__ == "__main__":
    unittest.main()
