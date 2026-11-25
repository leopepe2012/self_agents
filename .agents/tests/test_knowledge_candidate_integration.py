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


if __name__ == "__main__":
    unittest.main()
