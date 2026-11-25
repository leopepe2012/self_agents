"""Real Git/CLI candidate planning and intent publication, not installed OMP."""
import json
import subprocess
import sys
import unittest
from pathlib import Path

from test_check_knowledge_targets import Workspace, REPO_ROOT, WORKFLOW_ID, sha256
sys.path.insert(0, str(REPO_ROOT / ".agents/scripts"))
from check_knowledge_targets import capture_v2_baseline, make_scope_check, status_preview
from knowledge_bootstrap import canonical_bytes, fragment
from knowledge_activation import plan_check, bind_checked, publish_update
from knowledge_core import context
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


if __name__ == "__main__":
    unittest.main()
