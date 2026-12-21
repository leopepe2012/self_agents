#!/usr/bin/env python3
"""Knowledge runtime default-v6 enrollment and verified-scope checks (no pilot enrollment)."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import unittest

from test_check_knowledge_targets import Workspace, REPO_ROOT, PLAN, WORKFLOW_ID

SCRIPTS = REPO_ROOT / ".agents/scripts"
VALIDATOR = SCRIPTS / "validate_runtime_state.py"


class KnowledgeRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.ws = Workspace(self, index=False)
        self.root = self.ws.root
        # Runtime control artifacts are ignored, as in the deployed harness.
        with (self.root / ".git/info/exclude").open("a", encoding="utf-8") as handle:
            handle.write(".agents/orchestration/runtime/\n")
        source = REPO_ROOT / ".agents/orchestration"
        target = self.root / ".agents/orchestration"
        shutil.copytree(source, target, ignore=shutil.ignore_patterns("runtime"))
        self.ws.commit("install harness contracts")
        self.workflow = WORKFLOW_ID
        self.load_template("wf_feature_development")

    def persist(self):
        self.ws.write(self.state_ref, json.dumps(self.state, sort_keys=True))

    def load_template(self, workflow_name):
        """Start from the authoritative unprofiled v6 template; no pilot marker or pilot knowledge."""
        model = (self.root / ".agents/orchestration" / workflow_name / "state-model.md").read_text(encoding="utf-8")
        self.state = json.loads(re.search(r"## Runtime state template[\s\S]*?"+r"\x60\x60\x60json\n([\s\S]*?)\n\x60\x60\x60", model)[1])
        self.state_ref = f".agents/orchestration/runtime/{self.workflow}.json"
        self.state["workflow_id"] = self.workflow
        self.state["metadata"]["updated_at"] = "2026-11-24T00:00:00Z"
        self.state["artifacts"]["implementation_plan"] = PLAN
        self.persist()

    def validate_state(self, expected=0):
        self.persist()
        result = subprocess.run([sys.executable, str(VALIDATOR), "--root", str(self.root), "--state", self.state_ref],
                                capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        return result.stdout + result.stderr

    def test_marker_without_state_blocks(self):
        self.state["execution"].pop("project_knowledge")
        self.assertIn("project_knowledge", self.validate_state(1))

    def test_pilot_enrollment_is_rejected_on_delivery_v6(self):
        # PRE-O-004: the legacy pilot enrollment (mode + note marker) has no accepted route on v6.
        self.state["metadata"]["additional_context"]["notes"].append("project_knowledge=v2_pilot; approval_ref=pilot-approval")
        self.state["execution"]["project_knowledge"] = {
            "mode": "knowledge-v2-pilot", "adoption_ref": "pilot-approval", "policy": None, "plan_check": None,
            "intent": None, "results": [], "review": None, "completion": None}
        self.assertIn("project_knowledge", self.validate_state(1))

    def test_native_testing_tier_uses_only_verified_production_scope(self):
        from test_runtime_state_schema import materialize_v6_policy
        from tester_stage import pre_micro_reasons

        text = (self.root / ".agents/orchestration/wf_feature_development/state-model.md").read_text(encoding="utf-8")
        state = json.loads(re.search(r"## Runtime state template[\s\S]*?```json\n([\s\S]*?)\n```", text).group(1))
        state["workflow_id"] = self.workflow
        materialize_v6_policy(self.root, state)
        self.assertIn("knowledge_scope_unverified", pre_micro_reasons(self.root, state, {}, self.root))

if __name__ == "__main__":
    unittest.main()
