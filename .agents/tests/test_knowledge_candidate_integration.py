"""Real Git/CLI candidate planning and intent publication, not installed OMP."""
import json
import re
import copy
import shutil
import subprocess
import sys
import unittest
from unittest.mock import patch
from pathlib import Path

from test_check_knowledge_targets import Workspace, REPO_ROOT, WORKFLOW_ID, sha256
sys.path.insert(0, str(REPO_ROOT / ".agents/scripts"))
from check_knowledge_targets import capture_v2_baseline, make_scope_check, status_preview, direct_plan_content_only
from knowledge_bootstrap import canonical_bytes, fragment
from knowledge_activation import plan_check, bind_checked, publish_update
from knowledge_core import context, prepare, resolve, CLAIM, complete, completed_blocked_review
from knowledge_transition import model, publish as publish_transition
from check_result_contract import build_report
from test_check_result_contract import build_dispatch, build_result, build_evidence, DATA_REL, GATE
from knowledge_worktree import require_free, require_owner
from knowledge_recovery import historical
from check_knowledge_targets import CheckError
import argparse


class CandidateIntegrationTests(unittest.TestCase):
    def test_direct_revision_control_exception_is_content_only(self):
        plan=".agents/plans/fixture/implementation.md"
        base={"planned_paths":["src/a.py"],"plan_ref":plan,"plan_digest":"a"*64,"policy_digest":"b"*64,
              "staging_ref":None,"staging_digest":None,"staging_schedule":None,
              "controls":{plan:{"kind":"tracked_plan","entry":{"sha256":"a"*64,"mode":0o644},
                                "index_entry":"100644 "+"c"*40+" 0"}}}
        revised=copy.deepcopy(base)
        revised["plan_digest"]=revised["controls"][plan]["entry"]["sha256"]="d"*64
        self.assertTrue(direct_plan_content_only(base,revised))
        for key,value in (("planned_paths",["src/a.py","src/b.py"]),("staging_ref","new-schedule"),
                          ("staging_digest","e"*64),("staging_schedule",{"writer":"different"}),
                          ("plan_ref","other.md"),("policy_digest","f"*64)):
            with self.subTest(key=key):
                bad=copy.deepcopy(revised);bad[key]=value
                self.assertFalse(direct_plan_content_only(base,bad))
        for key,value in (("kind","ignored_runtime"),("index_entry","100644 "+"e"*40+" 0")):
            bad=copy.deepcopy(revised);bad["controls"][plan][key]=value
            self.assertFalse(direct_plan_content_only(base,bad))
        bad=copy.deepcopy(revised);bad["controls"][plan]["entry"]["mode"]=0o755
        self.assertFalse(direct_plan_content_only(base,bad))
        bad=copy.deepcopy(revised);bad["controls"]["another.md"]=copy.deepcopy(bad["controls"][plan])
        self.assertFalse(direct_plan_content_only(base,bad))

    def test_disabled_checked_intent_all_delivery_names(self):
        for name in ("wf_feature_development", "wf_bug_resolving", "wf_quick_update"):
            with self.subTest(workflow=name):
                ws = Workspace(self, index=False)
                root = ws.root
                with (root / ".git/info/exclude").open("a", encoding="utf-8") as handle:
                    handle.write("\n.agents/orchestration/runtime/\n")
                workflow = WORKFLOW_ID
                folder = f".agents/orchestration/runtime/{workflow}-evidence/"
                def save(ref, value):
                    raw = canonical_bytes(value)
                    ws.write(ref, raw.decode("utf-8"))
                    return {"ref": ref, "sha256": sha256(raw)}
                plan = ".agents/plans/b07/implementation.md"
                source = "src/refund/new.py"
                ws.write(plan, "# mechanical change\n")
                shutil.copytree(REPO_ROOT / DATA_REL, root / DATA_REL, dirs_exist_ok=True)
                (root / GATE).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(REPO_ROOT / GATE, root / GATE)
                subprocess.run(["git", "add", "-f", "--", plan], cwd=root, check=True, capture_output=True)
                ws.commit("plan fixture")
                ws.write(".agents/project-knowledge.json", '{"mode":"disabled"}')
                status = {}
                status_preview(root, argparse.Namespace(policy_snapshot=None), status)
                policy = save(folder+"knowledge-policy.json", status["policy_snapshot"])
                artifacts = {"implementation_plan": plan}
                state = {"workflow_id": workflow, "workflow_name": name, "workflow_definition_version": 6,
                         "current_state": "PLAN_REVIEW", "artifacts": artifacts,
                         "approval": {"status": "approved", "knowledge_approval_ref": "fixture-approval",
                                      "approved_scope": [source], "approved_verification_scope": []},
                         "execution": {"project_knowledge": fragment(policy)}}
                scope = save(folder+"scope.json", make_scope_check(root, workflow, plan, policy["sha256"],
                             [source], artifacts, [plan], None))
                semantic = plan_check(root, state, {"scope_check": scope})
                self.assertEqual(semantic["outcome"], "not_enabled")
                checked = save(folder+"plan-check.json", semantic)
                baseline = save(folder+"aggregate.json", capture_v2_baseline(root))
                req = {"plan_check": checked, "baseline": baseline}
                intent = bind_checked(root, state, req)
                self.assertEqual(intent["outcome"], "not_enabled")
                req["intent"] = save(folder+"intent.json", intent["knowledge_intent"])
                state_ref = f".agents/orchestration/runtime/{workflow}.json"
                original = save(state_ref, state)
                result = publish_update(root, state_ref, original["sha256"], "bind", req)
                self.assertFalse(result["transition_authorized"])
                persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                self.assertEqual(persisted["current_state"], "PLAN_REVIEW")
                self.assertEqual(context(root, persisted)[1], intent["knowledge_intent"])
                # Real Git + actual ordinary result checker for all delivery names; the child return
                # is a fixture, never a claim of installed agent execution.
                persisted.update(current_state="IMPLEMENTATION", active_agent="implementer", status="running",
                                 history=[{"sequence": 1, "from_state": "PLAN_REVIEW", "to_state": "IMPLEMENTATION"}])
                persisted["metadata"] = {"raw_context": {"agent_outputs": []}}
                event = "fix_ready" if name == "wf_bug_resolving" else "implementation_ready"
                dispatch = build_dispatch(workflow_id=workflow,
                                          allowed_events=[event, "compile_failed", "blocked"])
                dispatch["agent_config"]["repository_root"] = str(root)
                dispatch_ref = save(folder+"dispatch.json", dispatch)
                request = {"dispatch": dispatch_ref, "allowed_paths": [source]}
                original = save(state_ref, persisted)
                prepared = prepare(root, persisted, request)
                self.assertEqual(prepared["boundary"]["attempt"], 1)
                request["baseline"] = save(folder+"dispatch-baseline.json", prepared["baseline"])
                request["preflight"] = save(folder+"preflight.json", prepared["preflight"])
                boundary = {**prepared["boundary"], "baseline": request["baseline"], "preflight": request["preflight"]}
                request["boundary"] = save(folder+"boundary.json", boundary)
                armed = publish_update(root, state_ref, original["sha256"], "arm", request)
                require_owner(root, workflow, request["boundary"])
                claim = save(folder+"claim.json", {"contract": CLAIM, "workflow_id": workflow,
                             "boundary": request["boundary"], "dispatch_id": dispatch["dispatch_id"],
                             "intent_digest": req["intent"]["sha256"]})
                claim_req = save(folder+"claim-request.json", {"boundary": request["boundary"], "claim": claim})
                proc = subprocess.run([sys.executable, str(REPO_ROOT / ".agents/scripts/knowledge_runtime.py"),
                    "--root", str(root), "--state", state_ref, "--phase", "activation-publish",
                    "--publish-operation", "claim", "--expected-state-sha256", armed["state_sha256"],
                    "--core-request", claim_req["ref"]], capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(proc.returncode, 0, proc.stdout+proc.stderr)
                claimed = json.loads(proc.stdout)
                self.assertEqual(claimed["outcome"], "claimed")
                self.assertFalse(claimed["transition_authorized"])
                ws.write(source, "approved fixture mutation\n")
                payload = build_result(root, workflow_id=workflow, changed_paths=[source],
                                       proposed_event=event)
                payload["result"]["impact_handoff"]["changed_files"] = [source]
                ret = save(folder+"return.json", payload)
                ordinary = save(folder+"ordinary.json", build_evidence(
                    baseline_ref=request["baseline"]["ref"], actual_changed_paths=[source],
                    gate_paths_read=[GATE]))
                code, report, _ = build_report(argparse.Namespace(dispatch=dispatch_ref["ref"], result=ret["ref"],
                                boundary_evidence=ordinary["ref"]), root)
                self.assertEqual(code, 0, report)
                acceptance = save(folder+"acceptance.json", report)
                persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                persisted["metadata"]["raw_context"]["agent_outputs"].append({
                    "result_contract": "result-contract/v1", "dispatch_id": dispatch["dispatch_id"],
                    "agent": dispatch["agent"], "variant": dispatch["variant"],
                    "result_ref": ret["ref"], "acceptance_ref": acceptance["ref"]})
                before = save(state_ref, persisted)
                request = {"return": ret, "ordinary_evidence": ordinary, "acceptance": acceptance}
                proposal = resolve(root, persisted, request)
                request["receipt"] = save(folder+"receipt.json", proposal["receipt"])
                resolution = {**proposal["resolution"], "receipt": request["receipt"]}
                request["resolution"] = save(folder+"resolution.json", resolution)
                committed = publish_update(root, state_ref, before["sha256"], "commit", request)
                self.assertTrue(committed["ordinary_success"])
                self.assertFalse(committed["transition_authorized"])
                require_free(root)
                persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                self.assertIsNone(persisted["execution"]["project_knowledge"]["outstanding_boundary"])
                self.assertNotIn("dispatch_claim", persisted["execution"]["project_knowledge"])
                self.assertEqual(persisted["current_state"], "IMPLEMENTATION")

                # Explicit terminal fixture only: this does not simulate an ordinary
                # authorized transition or certify a completed delivery workflow.
                persisted.update(current_state="DEFERRED", status="deferred")
                save(state_ref, persisted)
                self.assertEqual(historical(root, persisted)["resolution_count"], 1)
                # Remove only this disposable fixture's Git metadata. Historical
                # verification must use retained hashes, not current Git replay.
                shutil.rmtree(root / ".git")
                self.assertEqual(historical(root, persisted)["intent_count"], 1)
                if name == "wf_feature_development":
                    diagnostic = folder+"unlinked-diagnostic.json"
                    save(diagnostic, {"reason": "retained until certification"})
                    residue = folder+".venv/cache.txt"
                    ws.write(residue, "unreferenced disposable residue")
                    protected = {ref: (root / ref).read_bytes() for ref in (
                        diagnostic, claim["ref"], request["receipt"]["ref"], request["resolution"]["ref"],
                        ordinary["ref"], acceptance["ref"], ret["ref"])}
                    prune = subprocess.run([sys.executable, str(REPO_ROOT / ".agents/scripts/prune_runtime_artifacts.py"),
                        "--root", str(root), "--workflow-id", workflow, "--apply", "--json"],
                        capture_output=True, text=True, encoding="utf-8")
                    self.assertEqual(prune.returncode, 0, prune.stderr+prune.stdout)
                    self.assertEqual(json.loads(prune.stdout)["retention_mode"], "v6_candidate_conservative")
                    self.assertFalse((root / residue).exists())
                    for ref, raw in protected.items():
                        self.assertEqual((root / ref).read_bytes(), raw)
                    self.assertEqual(historical(root, persisted)["resolution_count"], 1)
                    (root / claim["ref"]).write_bytes(b"{}")
                    with self.assertRaises(CheckError):
                        historical(root, persisted)
                    ws.write(residue, "must survive refusal")
                    refused = subprocess.run([sys.executable, str(REPO_ROOT / ".agents/scripts/prune_runtime_artifacts.py"),
                        "--root", str(root), "--workflow-id", workflow, "--apply"],
                        capture_output=True, text=True, encoding="utf-8")
                    self.assertEqual(refused.returncode, 2, refused.stderr)
                    self.assertTrue((root / residue).exists())


    def test_all_six_core_stages_accept_verified_success_and_failure(self):
        self.run_stages(lifecycle=False)

    def test_candidate_approval_to_atomic_completion_with_actual_tester_open_close(self):
        self.run_stages(lifecycle=True)

    def test_candidate_preparation_to_atomic_completion(self):
        self.run_stages(lifecycle=True, preparation=True)

    def test_candidate_review_findings_and_production_remediation(self):
        self.run_stages(lifecycle=True, remediation="production")

    def test_candidate_review_findings_and_test_only_remediation(self):
        self.run_stages(lifecycle=True, remediation="test")

    def test_candidate_bug_lifecycle(self):
        self.run_stages(lifecycle=True, workflow_name="wf_bug_resolving")

    def test_candidate_quick_lifecycle(self):
        self.run_stages(lifecycle=True, workflow_name="wf_quick_update")

    def test_candidate_advisor_only_findings_route(self):
        # Mock only the external checkpoint verdict; actual core result,
        # topology, transition publication, retest and completion are exercised.
        self.run_stages(lifecycle=True, remediation="production", advisor_only=True)

    def test_candidate_blocked_reviewer_requires_native_marker(self):
        ws=Workspace(self,index=False)
        root=ws.root
        workflow=WORKFLOW_ID
        ref=f".agents/orchestration/runtime/{workflow}-evidence/advisor-concerns.json"
        state={"workflow_id":workflow,"execution":{"advisor_reconciliation":{"mode":"checkpoint","ledger_ref":ref}}}
        boundary={"cycle":2}
        marker={"invocation_key":"native-invocation","review_state":"CODE_REVIEW","dispatch_cycle":2,"state":"pending"}
        def persist():
            ws.write(ref,json.dumps({"workflow_id":workflow,"pending_review":marker}))
        persist()
        self.assertTrue(completed_blocked_review(root,state,boundary))
        marker["state"]="failed"
        persist()
        self.assertFalse(completed_blocked_review(root,state,boundary))
        marker["state"]="conflict"
        persist()
        with self.assertRaises(CheckError):
            completed_blocked_review(root,state,boundary)
        marker.update(state="pending",dispatch_cycle=1)
        persist()
        with self.assertRaises(CheckError):
            completed_blocked_review(root,state,boundary)

    def test_candidate_blocked_implementation_resume(self):
        self.run_stages(lifecycle=True, resume=True)

    def test_candidate_pre_revision_and_rebind(self):
        self.run_stages(lifecycle=True, revision=True)

    def test_candidate_scope_expanding_remediation_approval(self):
        self.run_stages(lifecycle=True, remediation="production", expand_scope=True)

    def run_stages(self, *, lifecycle, preparation=False, remediation=None, workflow_name="wf_feature_development", advisor_only=False,
                   resume=False, revision=False, expand_scope=False):
        # Real Git and checker; fixture child returns (not installed agents).
        # This is not an authorized workflow transition or installed agent test.
        name = workflow_name
        ws = Workspace(self, index=False)
        root = ws.root
        with (root / ".git/info/exclude").open("a", encoding="utf-8") as handle:
            handle.write("\n.agents/orchestration/runtime/\n")
        workflow = WORKFLOW_ID
        folder = f".agents/orchestration/runtime/{workflow}-evidence/"
        def save(ref, value):
            raw = canonical_bytes(value)
            ws.write(ref, raw.decode("utf-8"))
            return {"ref": ref, "sha256": sha256(raw)}
        plan = ".agents/plans/b07/implementation.md"
        source = "src/refund/new.py"
        expanded_source = "src/refund/additional.py"
        verification = "tests/test_refund.py"
        plan_text="# mechanical change\nREQ-001 VP-001 TASK-001\n"
        if preparation:
            plan_text+="\n\x60\x60\x60yaml\npreparation_targets:\n  - surface_id: fixture-surface\n    path: "+source+"\n    kind: file\n    signature: fixture surface\n    task_ids: [TASK-001]\n    obligation_ids: [VP-001]\n\x60\x60\x60\n"
        ws.write(plan,plan_text)
        if lifecycle:
            orch = root / ".agents/orchestration"
            shutil.copytree(REPO_ROOT / ".agents/orchestration" / name, orch / name, dirs_exist_ok=True)
            shutil.copy2(REPO_ROOT / ".agents/orchestration/runtime-state.common.schema.json", orch)
            for slot in ("spec", "tasks", "verification_plan"):
                ws.write(f".agents/plans/b07/{slot}.md", "REQ-001 VP-001 TASK-001\n")
            ws.write(".agents/plans/b07/implementation-report.md", "fixture actual implementation report\n")
        shutil.copytree(REPO_ROOT / DATA_REL, root / DATA_REL, dirs_exist_ok=True)
        (root / GATE).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO_ROOT / GATE, root / GATE)
        subprocess.run(["git", "add", "-f", "--", plan], cwd=root, check=True, capture_output=True)
        ws.commit("plan fixture")
        ws.write(".agents/project-knowledge.json", '{"mode":"disabled"}')
        status = {}
        status_preview(root, argparse.Namespace(policy_snapshot=None), status)
        policy = save(folder+"knowledge-policy.json", status["policy_snapshot"])
        artifacts = {"implementation_plan": plan}
        state = {"workflow_id": workflow, "workflow_name": name, "workflow_definition_version": 6,
                 "current_state": "PLAN_REVIEW", "artifacts": artifacts,
                 "approval": {"status": "approved", "knowledge_approval_ref": "fixture-approval",
                              "approved_scope": [source], "approved_verification_scope": [verification]},
                 "execution": {"project_knowledge": fragment(policy)}}
        if lifecycle:
            model_text = (root / ".agents/orchestration" / name / "state-model.md").read_text(encoding="utf-8")
            template = json.loads(re.search(r"## Runtime state template[\s\S]*?```json\n([\s\S]*?)\n```",model_text).group(1))
            template.update(workflow_id=workflow,workflow_definition_version=6,current_state="PLAN_REVIEW",
                            active_agent=model(root,name)[0]["PLAN_REVIEW"][0],status="running")
            template["approval"].update(state["approval"],required=True)
            template["execution"].update(state["execution"])
            template["metadata"]["updated_at"]="2026-10-24T12:00:00+00:00"
            template["artifacts"].update(artifacts)
            for slot in ("spec","tasks","verification_plan"):
                template["artifacts"][slot]=f".agents/plans/b07/{slot}.md"
            template["artifacts"]["implementation_report"]=".agents/plans/b07/implementation-report.md"
            template["artifacts"]["pre_test_execution_plan"]=folder+"pre-plan.json"
            template["artifacts"]["test_execution_plan"]=folder+"test-plan.json"
            save(folder+"pre-baseline.json",[])
            save(folder+"pre-plan.json",{"verification_plan_ref":template["artifacts"]["verification_plan"],
                "source_snapshot_ref":folder+"pre-baseline.json",
                "obligations":[{"requirement_or_case_ids":["REQ-001","VP-001"],"expected_result":"fixture"}]})
            save(folder+"test-plan.json",{"selected_cases":{"direct":["VP-001"],"impacted_regression":[],"conditional":[]},"unresolved_cases":[],
                "source_change_ref":template["artifacts"]["implementation_report"]})
            state=template
            artifacts=state["artifacts"]
        scope = save(folder+"scope.json", make_scope_check(root, workflow, plan, policy["sha256"],
                     [source, verification], artifacts, [plan], None))
        semantic = plan_check(root, state, {"scope_check": scope})
        self.assertEqual(semantic["outcome"], "not_enabled")
        checked = save(folder+"plan-check.json", semantic)
        baseline = save(folder+"aggregate.json", capture_v2_baseline(root))
        req = {"plan_check": checked, "baseline": baseline}
        intent = bind_checked(root, state, req)
        self.assertEqual(intent["outcome"], "not_enabled")
        req["intent"] = save(folder+"intent.json", intent["knowledge_intent"])
        state_ref = f".agents/orchestration/runtime/{workflow}.json"
        original = save(state_ref, state)
        result = publish_update(root, state_ref, original["sha256"], "bind", req)
        self.assertFalse(result["transition_authorized"])
        persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
        self.assertEqual(persisted["current_state"], "PLAN_REVIEW")
        self.assertEqual(context(root, persisted)[1], intent["knowledge_intent"])
        stages = [
            ("PREPARE_CODEBASE", "implementer", "implementer.prepare", "codebase_prepared", "preparation_blocked"),
            ("PRE_IMPLEMENT_TESTING", "tester", "tester.pre", "baseline_ready", "pre_testing_blocked"),
            ("IMPLEMENTATION", "implementer", "implementer.change", "fix_ready" if name=="wf_bug_resolving" else "implementation_ready", "compile_failed"),
            ("REMEDIATION", "implementer", "implementer.change", "remediation_ready", "compile_failed"),
            ("TESTING", "tester", "tester.verify", "tests_passed", "testing_blocked"),
            ("CODE_REVIEW", "code_reviewer", "reviewer.review", "review_accepted", "blocked"),
        ]
        if not lifecycle:
            persisted.update(status="running", history=[], metadata={"raw_context": {"agent_outputs": []}})
        persisted["execution"]["review_cycle"] = 1
        previous = "PLAN_REVIEW"
        def advance(event,target,completion=None,advisor_check=None,revision_decision=None):
            nonlocal persisted
            source_state=persisted["current_state"]
            _,edges=model(root,name)
            edge=next(e for e in edges if (e[0],e[1],e[3])==(source_state,event,target))
            # Fixture orchestrator decision, not an authenticated user event.
            decision_value={
                "contract":"orchestrator-transition-decision/v1","workflow_id":workflow,
                "from_state":source_state,"event":event,"to_state":target,"guard":edge[2],
                "rationale":"fixture ordinary evaluation","evidence":[checked],
                "approval_ref":persisted["approval"].get("remediation_approval_ref") if source_state=="REMEDIATION_APPROVAL" else persisted["approval"].get("knowledge_approval_ref")}
            if advisor_check is not None:
                check=save(folder+"advisor-check.json",advisor_check)
                decision_value.update(advisor_check=check,advisor_concern_ids=advisor_check["outstanding"])
                decision_value["evidence"].append(check)
            decision=revision_decision or save(folder+f"decision-{len(persisted['history'])+1}.json",decision_value)
            request={"event":event,"target":target,"decision":decision}
            if completion is not None:
                request["completion"]=completion
            before=save(state_ref,persisted)
            result=publish_transition(root,state_ref,before["sha256"],request)
            self.assertFalse(result["transition_authorized"])
            persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
            self.assertEqual(persisted["current_state"],target)
        def rebind(*, expanded=False):
            nonlocal persisted, req, checked, intent
            previous=req["intent"]
            ws.write(plan,plan_text+"\n# Revised fixture plan\n")
            paths=[source,verification]+([expanded_source] if expanded else [])
            scope=save(folder+"revised-scope.json",make_scope_check(root,workflow,plan,policy["sha256"],
                paths,persisted["artifacts"],[plan],None))
            semantic=plan_check(root,persisted,{"scope_check":scope})
            self.assertEqual(semantic["outcome"],"not_enabled")
            checked=save(folder+"revised-plan-check.json",semantic)
            req={"plan_check":checked,"baseline":baseline}
            if not expanded:
                # The original behavior must still reject unchanged approval
                # without a specific ordinary revision decision.
                with self.assertRaisesRegex(CheckError,"requires new explicit approval"):
                    bind_checked(root,persisted,req)
                edge=next(e for e in model(root,name)[1] if
                          (e[0],e[1],e[3])==(persisted["current_state"],"plan_revision_ready","PRE_IMPLEMENT_TESTING"))
                revision_value={"contract":"orchestrator-transition-decision/v1","workflow_id":workflow,
                    "from_state":persisted["current_state"],"event":"plan_revision_ready",
                    "to_state":"PRE_IMPLEMENT_TESTING","guard":edge[2],"entry_sequence":len(persisted["history"]),
                    "approval_ref":persisted["approval"]["knowledge_approval_ref"],
                    "rationale":"fixture same approved behavior, public contract and scope; no preparation",
                    "evidence":[previous,checked,persisted["execution"]["project_knowledge"]["boundary_history"][-1],
                                persisted["history"][-1]["ordinary_decision"]]}
                stale=save(folder+"stale-revision-decision.json",{**revision_value,"entry_sequence":0})
                with self.assertRaisesRegex(CheckError,"exact ordinary revision decision"):
                    bind_checked(root,persisted,{**req,"revision_decision":stale})
                req["revision_decision"]=save(folder+"direct-revision-decision.json",revision_value)
            intent=bind_checked(root,persisted,req)
            self.assertEqual(intent["outcome"],"not_enabled")
            self.assertEqual(intent["knowledge_intent"]["previous_intent_digest"],previous["sha256"])
            req["intent"]=save(folder+"revised-intent.json",intent["knowledge_intent"])
            before=save(state_ref,persisted)
            publish_update(root,state_ref,before["sha256"],"bind",req)
            persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
            self.assertEqual(context(root,persisted)[1],intent["knowledge_intent"])

        def ordinary_update(candidate,label):
            nonlocal persisted
            before=save(state_ref,persisted)
            publish_transition(root,state_ref,before["sha256"],{"candidate":save(folder+label+".json",candidate)},update=True)
            persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))

        def stage_tool(action, *args):
            proc=subprocess.run([sys.executable,str(REPO_ROOT/".agents/scripts/tester_stage.py"),action,
                    "--root",str(root),"--workflow-id",workflow,"--candidate-v6",*args],
                    capture_output=True,text=True,encoding="utf-8")
            self.assertEqual(proc.returncode,0,proc.stdout+proc.stderr)
            return json.loads(proc.stdout)
        if lifecycle:
            rem_stage=next(stage for stage in stages if stage[0]=="REMEDIATION")
            test_stage=next(stage for stage in stages if stage[0]=="TESTING")
            review_stage=next(stage for stage in stages if stage[0]=="CODE_REVIEW")
            stages=[stage for stage in stages if stage[0]!="REMEDIATION" and (preparation or stage[0]!="PREPARE_CODEBASE")]
            if remediation:
                if not advisor_only:
                    stages[-1]=("CODE_REVIEW","code_reviewer","reviewer.review","findings_found","blocked")
                stages+=([rem_stage] if remediation=="production" else [])+[test_stage,review_stage]
            if resume:
                idx=next(n for n,stage in enumerate(stages) if stage[0]=="IMPLEMENTATION")
                stages.insert(idx,("IMPLEMENTATION","implementer","implementer.change","blocked","compile_failed"))
            if revision:
                idx=next(n for n,stage in enumerate(stages) if stage[0]=="PRE_IMPLEMENT_TESTING")
                stages.insert(idx,("PRE_IMPLEMENT_TESTING","tester","tester.pre","spec_or_scope_change_required","pre_testing_blocked"))
            before=save(state_ref,persisted)
            invalid=copy.deepcopy(persisted)
            invalid["current_state"]="IMPLEMENTATION"
            req_update={"candidate":save(folder+"invalid-update.json",invalid)}
            with self.assertRaisesRegex(CheckError,"cannot change"):
                publish_transition(root,state_ref,before["sha256"],req_update,update=True)
            self.assertEqual((root/state_ref).read_bytes(),canonical_bytes(persisted))
            for key in ("cycle","max_cycles"):
                invalid=copy.deepcopy(persisted)
                invalid["testing"][key]+=1
                with self.assertRaisesRegex(CheckError,"testing cycle or budget"):
                    publish_transition(root,state_ref,before["sha256"],{"candidate":save(folder+"invalid-budget-"+key+".json",invalid)},update=True)
            ordinary=copy.deepcopy(persisted)
            ordinary["metadata"]["additional_context"]["notes"].append("fixture ordinary update")
            req_update={"candidate":save(folder+"ordinary-update.json",ordinary)}
            result=publish_transition(root,state_ref,before["sha256"],req_update,update=True)
            self.assertEqual(result["outcome"],"ordinary_updated")
            persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
            advance("approved","PREPARE_CODEBASE" if preparation else "PRE_IMPLEMENT_TESTING")
        visits={}
        for stage, agent, variant, passed_event, failed_event in stages:
            visits[stage]=visits.get(stage,0)+1
            with self.subTest(stage=stage):
                review = agent == "code_reviewer"
                if not lifecycle:
                    persisted.update(current_state=stage, active_agent=agent)
                    persisted["history"].append({"sequence": len(persisted["history"])+1,
                                                 "from_state": previous, "to_state": stage})
                    previous = stage
                else:
                    self.assertEqual(persisted["current_state"],stage)
                attempts=(2,) if lifecycle and resume and stage=="IMPLEMENTATION" and visits[stage]==2 else ((1,) if lifecycle else (1,2))
                for attempt in attempts:
                    success = lifecycle or attempt == 2
                    did = f"{stage.lower()}-{visits[stage]}-{attempt}"
                    prefix = folder+did+"-"
                    event = passed_event if success else failed_event
                    if lifecycle and event in ("blocked","spec_or_scope_change_required"):
                        success=False
                    dispatch = build_dispatch(workflow_id=workflow, dispatch_id=did, current_state=stage,
                        agent=agent, variant=variant, allowed_events=[passed_event, failed_event],
                        mutation_boundary={"ownership": "review_reports" if review else "test_only" if agent == "tester" else "approved_production",
                            "write_intent": "none" if review else "test_artifacts" if agent == "tester" else "production",
                            "baseline_required": not review})
                    dispatch["agent_config"]["repository_root"] = str(root)
                    dispatch_ref = save(prefix+"dispatch.json", dispatch)
                    request = {"dispatch": dispatch_ref}
                    if not review:
                        request["allowed_paths"] = [verification if agent == "tester" else (
                            expanded_source if expand_scope and stage=="REMEDIATION" else source)]
                    token=did
                    if agent == "tester":
                        if lifecycle:
                            save(state_ref,persisted)
                            extra=["--testing-source-state",persisted["testing"]["source_state"],"--report",persisted["artifacts"]["implementation_report"]] if stage=="TESTING" else []
                            opened=stage_tool("open","--case-id","VP-001","--requirement-id","REQ-001",*extra)
                            token=opened["cycle_token"]
                            persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                            # A stage-open plan cannot be silently rewritten before arm.
                            plan_slot="pre_test_execution_plan" if stage=="PRE_IMPLEMENT_TESTING" else "test_execution_plan"
                            plan_path=root/persisted["artifacts"][plan_slot]
                            original_bytes=plan_path.read_bytes()
                            plan_path.write_bytes(original_bytes+b" ")
                            try:
                                with self.assertRaisesRegex(CheckError,"execution plan differs"):
                                    prepare(root,persisted,request)
                            finally:
                                plan_path.write_bytes(original_bytes)
                        else:
                            persisted["execution"]["dispatch_return"] = {"cycle_token": did}
                    before = save(state_ref, persisted)
                    if stage == "PREPARE_CODEBASE" and attempt == 1:
                        bad_dispatch = save(prefix+"wrong-variant.json", {**dispatch, "variant": "implementer.change"})
                        with self.assertRaises(CheckError):
                            prepare(root, persisted, {**request, "dispatch": bad_dispatch})
                    if lifecycle and review:
                        exhausted=copy.deepcopy(persisted)
                        exhausted["execution"]["review_cycle"]=exhausted["execution"]["max_review_cycles"]
                        with self.assertRaisesRegex(CheckError,"Review cycle limit exhausted"):
                            prepare(root,exhausted,request,review=True)
                    proposal = prepare(root, persisted, request, review=review)
                    self.assertEqual(proposal["boundary"]["attempt"], attempt)
                    for key in ("readiness",) if review else ("baseline", "preflight"):
                        request[key] = save(prefix+key+".json", proposal[key])
                    boundary = dict(proposal["boundary"])
                    boundary.update({key: request[key] for key in ("readiness",) if review})
                    if not review:
                        boundary.update(baseline=request["baseline"], preflight=request["preflight"])
                    active = save(prefix+"boundary.json", boundary)
                    request["boundary"] = active
                    armed = publish_update(root, state_ref, before["sha256"], "review-arm" if review else "arm", request)
                    claim = save(prefix+"claim.json", {"contract": CLAIM, "workflow_id": workflow,
                        "boundary": active, "dispatch_id": did, "intent_digest": req["intent"]["sha256"]})
                    publish_update(root, state_ref, armed["state_sha256"], "claim", {"boundary": active, "claim": claim})
                    changed = []
                    if success and not review:
                        target = verification if agent == "tester" else (
                            expanded_source if expand_scope and stage=="REMEDIATION" else source)
                        ws.write(target, did+"\n")
                        changed = [target]
                    payload = build_result(root, workflow_id=workflow, dispatch_id=did, agent=agent,
                        executor_agent=agent, current_state=stage, variant=variant, proposed_event=event, changed_paths=changed)
                    payload["context_preflight"]["role_instruction"] = f".agents/agent_instructions/{agent}.md"
                    if variant == "implementer.prepare":
                        manifest = save(prefix+"manifest.json", {"targets": []}) if success else None
                        payload["result"] = {"codebase_preparation_manifest_ref": manifest["ref"] if manifest else None,
                            "compile_validation": {"commands": ["fixture compile"] if success else [],
                                                   "result": "passed" if success else "blocked", "mode": "executed"}}
                        if lifecycle:
                            compile=save(prefix+"compile.json",payload["result"]["compile_validation"])
                            identity={"path":plan,"sha256":intent["knowledge_intent"]["plan_digest"]}
                            manifest=save(prefix+"manifest.json",{"workflow_id":workflow,"implementation_plan_ref":identity,
                                "entries":[{"surface_id":"fixture-surface","path":source,"signature":"fixture surface"}],"gaps":[],
                                "compile_validation_ref":{"path":compile["ref"],"plan_snapshot_ref":identity}})
                            payload["result"]["codebase_preparation_manifest_ref"]=manifest["ref"]
                    elif variant == "tester.pre":
                        manifest = save(prefix+"manifest.json", {"entries": []}) if success else None
                        if lifecycle:
                            ref=folder+"pre-test-report.md"
                            manifest=save(prefix+"manifest.json",{"workflow_id":workflow,
                                "verification_plan_ref":persisted["artifacts"]["verification_plan"],
                                "source_snapshot_ref":folder+"pre-baseline.json",
                                "entries":[{"artifact_id":"A1","requirement_or_case_ids":["REQ-001","VP-001"]}]})
                            ws.write(ref,"\x60\x60\x60yaml\npre_test_report:\n  status: "+("ready" if success else "failed")+"\n  cycle_token: "+token+
                                "\n  pre_test_execution_plan_ref: "+folder+"pre-plan.json\n  manifest_ref: "+manifest["ref"]+
                                "\n  source_snapshot_ref: "+folder+"pre-baseline.json\n  observations:\n    - artifact_id: A1\n      requirement_or_case_ids: [REQ-001, VP-001]\n      observation: passed\n  blockers: []\n\x60\x60\x60\n")
                            report={"ref":ref}
                        else:
                            report = save(prefix+"pre-report.json", {"status": "ready"}) if success else None
                        payload["result"] = {"pre_test_report": {"status": "ready" if success else ("failed" if lifecycle else "blocked"),
                            "cycle_token": token, "report_ref": report["ref"] if report else None,
                            "manifest_ref": manifest["ref"] if manifest else None}}
                    elif variant == "tester.verify":
                        report = save(folder+"test-report.json",{"status":"passed","cycle_token":token,
                            "verification_plan_ref":persisted["artifacts"]["verification_plan"],
                            "test_execution_plan_ref":folder+"test-plan.json",
                            "source_change_ref":persisted["artifacts"]["implementation_report"],
                            "testing_source_state":persisted["testing"]["source_state"],
                            "case_results":[{"case_id":"VP-001","result":"passed","evidence_mode":"executed",
                                             "evidence_refs":[persisted["artifacts"]["implementation_report"]]}],
                            "conclusion":{"result":"passed","blocking_failures":[]},"failures":[]}) if lifecycle else (
                                save(prefix+"test-report.json", {"status": "passed"}) if success else None)
                        payload["result"] = {"test_report": {"status": "passed" if success else "blocked",
                            "cycle_token": token, "report_ref": report["ref"] if report else None}}
                    elif review:
                        payload["result"] = {"review_summary": {"assessment": "no blocking findings" if success else "block"},
                            "review_findings": [], "documentation_comment_findings": []}
                        if event=="findings_found":
                            payload["result"]["review_summary"]["assessment"]="needs changes"
                            payload["result"]["review_findings"]=[{"id":"CR-001","level":"High","title":"Fixture finding",
                                "issue_description":"fixture issue","side_effect":"fixture", "position":verification if remediation=="test" else (expanded_source if expand_scope else source),
                                "evidence":"fixture evidence","fix_suggestion":"fixture repair","confidence":"high",
                                "suggested_owner":"tester" if remediation=="test" else "implementer"}]
                    else:
                        payload["result"]["compile_validation"]["result"] = "passed" if success else "failed"
                        payload["result"]["impact_handoff"]["changed_files"] = changed
                    ret = save(prefix+"return.json", payload)
                    ordinary = save(prefix+"ordinary.json", build_evidence(dispatch_id=did,
                        method="tool_history" if review else "baseline_comparison", mutation_observed=False,
                        baseline_ref=None if review else request["baseline"]["ref"], actual_changed_paths=changed,
                        gate_paths_read=[GATE]))
                    code, report, _ = build_report(argparse.Namespace(dispatch=dispatch_ref["ref"], result=ret["ref"],
                        boundary_evidence=ordinary["ref"]), root)
                    self.assertEqual(code, 0, report)
                    acceptance = save(prefix+"acceptance.json", report)
                    persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                    persisted["metadata"]["raw_context"]["agent_outputs"].append({"result_contract":"result-contract/v1",
                        "dispatch_id": did, "agent": agent, "variant": variant,
                        "result_ref": ret["ref"], "acceptance_ref": acceptance["ref"]})
                    resolution_request = {"return": ret, "ordinary_evidence": ordinary, "acceptance": acceptance}
                    if success and variant == "implementer.prepare":
                        persisted["artifacts"]["codebase_preparation_manifest"] = payload["result"]["codebase_preparation_manifest_ref"]
                    elif (success or lifecycle) and variant == "tester.pre":
                        persisted["artifacts"]["pre_test_report"] = payload["result"]["pre_test_report"]["report_ref"]
                        persisted["artifacts"]["base_spec_test_manifest"] = payload["result"]["pre_test_report"]["manifest_ref"]
                    elif success and variant == "tester.verify":
                        persisted["artifacts"]["test_report"] = payload["result"]["test_report"]["report_ref"]
                    if agent == "tester" and success:
                        wrong_token = {**persisted, "execution": {**persisted["execution"],
                                       "dispatch_return": {"cycle_token": "superseded"}}}
                        with self.assertRaisesRegex(CheckError, "cycle token"):
                            resolve(root, wrong_token, resolution_request)
                        require_owner(root, workflow, active)
                    if review and event!="blocked":
                        report_ptr = save(prefix+"review-report.json", payload["result"])
                        persisted["artifacts"]["review_report"] = report_ptr["ref"]
                        resolution_request["review_report"] = report_ptr
                    before = save(state_ref, persisted)
                    if lifecycle and agent=="tester":
                        closed_stage=stage_tool("close")
                        self.assertTrue(closed_stage["delivered"])
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        before=save(state_ref,persisted)
                    if lifecycle and review and event!="blocked":
                        bad=save(prefix+"wrong-review-report.json",{"review_findings":[]})
                        wrong=copy.deepcopy(persisted)
                        wrong["artifacts"]["review_report"]=bad["ref"]
                        with self.assertRaisesRegex(CheckError,"differs from actual structured return"):
                            resolve(root,wrong,{**resolution_request,"review_report":bad},review=True)
                    resolved = resolve(root, persisted, resolution_request, review=review)
                    resolution = dict(resolved["resolution"])
                    if not review:
                        resolution_request["receipt"] = save(prefix+"receipt.json", resolved["receipt"])
                        resolution["receipt"] = resolution_request["receipt"]
                    resolution_request["resolution"] = save(prefix+"resolution.json", resolution)
                    old_cycle=persisted["execution"]["review_cycle"]
                    result = publish_update(root, state_ref, before["sha256"],
                        "review-commit" if review else "commit", resolution_request)
                    self.assertIs(result["ordinary_success"], success and event!="findings_found")
                    self.assertFalse(result["transition_authorized"])
                    require_free(root)
                    persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                    self.assertEqual(persisted["current_state"], stage)
                    if review:
                        self.assertEqual(persisted["execution"]["review_cycle"],old_cycle+(1 if event!="blocked" else 0))
                        with self.assertRaises(CheckError):
                            publish_update(root,state_ref,before["sha256"],"review-commit",resolution_request)
                if lifecycle:
                    targets={"PREPARE_CODEBASE":"PRE_IMPLEMENT_TESTING","PRE_IMPLEMENT_TESTING":"IMPLEMENTATION","IMPLEMENTATION":"TESTING","TESTING":"CODE_REVIEW","CODE_REVIEW":"COMPLETED","REMEDIATION":"TESTING"}
                    target=targets[stage]
                    if resume and passed_event=="blocked" and stage=="IMPLEMENTATION":
                        ordinary=copy.deepcopy(persisted)
                        ordinary["execution"]["blocker"]={"resume_target":"IMPLEMENTATION","reason":"fixture resolved blocker"}
                        ordinary_update(ordinary,"record-blocker")
                        advance("blocked","BLOCKED")
                        with self.assertRaisesRegex(CheckError,"recorded blocker resume_target"):
                            advance("resume_testing","TESTING")
                        advance("resume_implementation","IMPLEMENTATION")
                    elif revision and passed_event=="spec_or_scope_change_required":
                        advance(passed_event,"PLANNING")
                        old_approval=persisted["approval"]["knowledge_approval_ref"]
                        rebind()
                        self.assertEqual(intent["knowledge_intent"]["approval_ref"],old_approval)
                        with self.assertRaisesRegex(CheckError,"exact decision used for rebind"):
                            advance("plan_revision_ready","PRE_IMPLEMENT_TESTING")
                        advance("plan_revision_ready","PRE_IMPLEMENT_TESTING",revision_decision=req["revision_decision"])
                    elif advisor_only and review and visits[stage]==1:
                        check={"workflow_id":workflow,"mode":"checkpoint","status":"needs_resolution",
                               "problems":[],"outstanding":["advisor-concern-1"]}
                        with patch("knowledge_transition.verify_advisor_after_review",return_value=check):
                            with self.assertRaisesRegex(CheckError,"differs from proposed event"):
                                advance("findings_found","REMEDIATION")
                            # A mismatched current check cannot authorize remediation.
                            stale={**check,"outstanding":["stale"]}
                            with self.assertRaisesRegex(CheckError,"differs from current checkpoint"):
                                advance("findings_found","REMEDIATION",advisor_check=stale)
                            advance("findings_found","REMEDIATION",advisor_check=check)
                        self.assertEqual(payload["proposed_event"],"review_accepted")
                    elif passed_event=="findings_found":
                        target="REMEDIATION_APPROVAL" if expand_scope else ("REMEDIATION" if remediation=="production" else "TESTING")
                        advance(passed_event,target)
                        if expand_scope:
                            ordinary=copy.deepcopy(persisted)
                            ordinary["approval"].update(remediation_status="approved",requested_remediation_scope=[expanded_source],
                                approved_remediation_scope=[expanded_source],remediation_approval_ref="fixture-remediation-approval",
                                knowledge_approval_ref="fixture-remediation-approval")
                            ordinary_update(ordinary,"scope-expansion-approval")
                            rebind(expanded=True)
                            advance("approved","REMEDIATION")
                        if remediation=="test":
                            self.assertEqual(persisted["testing"]["source_state"],"TEST_REMEDIATION")
                    elif review:
                        completion=save(folder+"completion.json",complete(root,persisted))
                        advance(passed_event,target,completion)
                    else:
                        if stage=="PRE_IMPLEMENT_TESTING":
                            manifest=root/persisted["artifacts"]["base_spec_test_manifest"]
                            original=manifest.read_bytes()
                            manifest.write_bytes(original+b" ")
                            try:
                                with self.assertRaisesRegex(CheckError,"Tester evidence differs"):
                                    advance(passed_event,target)
                            finally:
                                manifest.write_bytes(original)
                        if stage=="PREPARE_CODEBASE":
                            manifest=root/persisted["artifacts"]["codebase_preparation_manifest"]
                            original=manifest.read_bytes()
                            manifest.write_bytes(original+b" ")
                            try:
                                with self.assertRaisesRegex(CheckError,"Preparation dependencies changed"):
                                    advance(passed_event,target)
                            finally:
                                manifest.write_bytes(original)
                        advance(passed_event,target)
        expected_count=len(stages) if lifecycle else 12
        self.assertEqual(len(persisted["execution"]["project_knowledge"]["boundary_history"]),expected_count)
        self.assertIsNotNone(persisted["execution"]["project_knowledge"]["review"])
        if lifecycle:
            self.assertEqual(persisted["status"],"completed")
            self.assertEqual(persisted["current_state"],"COMPLETED")
            self.assertEqual(persisted["execution"]["project_knowledge"]["completion"],completion)
            self.assertEqual(historical(root,persisted)["resolution_count"],expected_count)
            self.assertEqual(persisted["execution"]["review_cycle"],3 if remediation else 2)

if __name__ == "__main__":
    unittest.main()
