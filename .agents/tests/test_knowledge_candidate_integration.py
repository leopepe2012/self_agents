"""Real Git/CLI candidate planning and intent publication, not installed OMP."""
import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

from test_check_knowledge_targets import Workspace, REPO_ROOT, WORKFLOW_ID, sha256
sys.path.insert(0, str(REPO_ROOT / ".agents/scripts"))
from check_knowledge_targets import capture_v2_baseline, make_scope_check, status_preview
from knowledge_bootstrap import canonical_bytes, fragment
from knowledge_activation import plan_check, bind_checked, publish_update
from knowledge_core import context, prepare, resolve, CLAIM
from check_result_contract import build_report
from test_check_result_contract import build_dispatch, build_result, build_evidence, DATA_REL, GATE
from knowledge_worktree import require_free, require_owner
from knowledge_recovery import historical
from check_knowledge_targets import CheckError
import argparse


class CandidateIntegrationTests(unittest.TestCase):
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
        # Real Git and checker; deliberate synthetic ordinary stage entries.
        # This is not an authorized workflow transition or installed agent test.
        name = "wf_feature_development"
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
        verification = "tests/test_refund.py"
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
                              "approved_scope": [source], "approved_verification_scope": [verification]},
                 "execution": {"project_knowledge": fragment(policy)}}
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
            ("IMPLEMENTATION", "implementer", "implementer.change", "implementation_ready", "compile_failed"),
            ("REMEDIATION", "implementer", "implementer.change", "remediation_ready", "compile_failed"),
            ("TESTING", "tester", "tester.verify", "tests_passed", "testing_blocked"),
            ("CODE_REVIEW", "code_reviewer", "reviewer.review", "review_accepted", "blocked"),
        ]
        persisted.update(status="running", history=[], metadata={"raw_context": {"agent_outputs": []}})
        persisted["execution"]["review_cycle"] = 1
        previous = "PLAN_REVIEW"
        for stage, agent, variant, passed_event, failed_event in stages:
            with self.subTest(stage=stage):
                review = agent == "code_reviewer"
                persisted.update(current_state=stage, active_agent=agent)
                persisted["history"].append({"sequence": len(persisted["history"])+1,
                                             "from_state": previous, "to_state": stage})
                previous = stage
                for attempt in (1, 2):
                    success = attempt == 2
                    did = f"{stage.lower()}-{attempt}"
                    prefix = folder+did+"-"
                    event = passed_event if success else failed_event
                    dispatch = build_dispatch(workflow_id=workflow, dispatch_id=did, current_state=stage,
                        agent=agent, variant=variant, allowed_events=[passed_event, failed_event],
                        mutation_boundary={"ownership": "review_reports" if review else "test_only" if agent == "tester" else "approved_production",
                            "write_intent": "none" if review else "test_artifacts" if agent == "tester" else "production",
                            "baseline_required": not review})
                    dispatch["agent_config"]["repository_root"] = str(root)
                    dispatch_ref = save(prefix+"dispatch.json", dispatch)
                    request = {"dispatch": dispatch_ref}
                    if not review:
                        request["allowed_paths"] = [verification if agent == "tester" else source]
                    if agent == "tester":
                        persisted["execution"]["dispatch_return"] = {"cycle_token": did}
                    before = save(state_ref, persisted)
                    if stage == "PREPARE_CODEBASE" and attempt == 1:
                        bad_dispatch = save(prefix+"wrong-variant.json", {**dispatch, "variant": "implementer.change"})
                        with self.assertRaises(CheckError):
                            prepare(root, persisted, {**request, "dispatch": bad_dispatch})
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
                        target = verification if agent == "tester" else source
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
                    elif variant == "tester.pre":
                        manifest = save(prefix+"manifest.json", {"entries": []}) if success else None
                        report = save(prefix+"pre-report.json", {"status": "ready"}) if success else None
                        payload["result"] = {"pre_test_report": {"status": "ready" if success else "blocked",
                            "cycle_token": did, "report_ref": report["ref"] if report else None,
                            "manifest_ref": manifest["ref"] if manifest else None}}
                    elif variant == "tester.verify":
                        report = save(prefix+"test-report.json", {"status": "passed"}) if success else None
                        payload["result"] = {"test_report": {"status": "passed" if success else "blocked",
                            "cycle_token": did, "report_ref": report["ref"] if report else None}}
                    elif review:
                        payload["result"] = {"review_summary": {"assessment": "no blocking findings" if success else "block"},
                            "review_findings": [], "documentation_comment_findings": []}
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
                    elif success and variant == "tester.pre":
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
                    if review and success:
                        report_ptr = save(prefix+"review-report.json", payload["result"])
                        persisted["artifacts"]["review_report"] = report_ptr["ref"]
                        resolution_request["review_report"] = report_ptr
                    before = save(state_ref, persisted)
                    resolved = resolve(root, persisted, resolution_request, review=review)
                    resolution = dict(resolved["resolution"])
                    if not review:
                        resolution_request["receipt"] = save(prefix+"receipt.json", resolved["receipt"])
                        resolution["receipt"] = resolution_request["receipt"]
                    resolution_request["resolution"] = save(prefix+"resolution.json", resolution)
                    result = publish_update(root, state_ref, before["sha256"],
                        "review-commit" if review else "commit", resolution_request)
                    self.assertIs(result["ordinary_success"], success)
                    self.assertFalse(result["transition_authorized"])
                    require_free(root)
                    persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                    self.assertEqual(persisted["current_state"], stage)
        self.assertEqual(len(persisted["execution"]["project_knowledge"]["boundary_history"]), 12)
        self.assertIsNotNone(persisted["execution"]["project_knowledge"]["review"])

if __name__ == "__main__":
    unittest.main()
