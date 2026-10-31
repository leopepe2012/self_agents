#!/usr/bin/env python3
"""Focused regression checks for the dispatch artifact validator."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from validate_subagent_dispatch import validate

class DispatchTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.refs = {"spec":"plan/spec.md", "implementation_plan":"plan/implementation.md",
                     "tasks":"plan/tasks.md", "verification_plan":"plan/verification.md"}
        for name,path in self.refs.items():
            target = self.root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text({"spec":"REQ-001", "implementation_plan":"REQ-001",
                               "tasks":"TASK-001 REQ-001", "verification_plan":"VP-001 REQ-001"}[name])
        self.runtime = {"workflow_id":"wf-1", "workflow_name":"wf_feature_development",
                        "current_state":"IMPLEMENTATION", "active_agent":"implementer",
                        "status":"active", "artifacts":dict(self.refs),
                        "approval":{"status":"approved","approved_scope":["src/x.py"]}}
        self.dispatch = {"workflow_id":"wf-1", "workflow_name":"wf_feature_development",
                         "current_state":"IMPLEMENTATION", "agent":"implementer",
                         "artifacts":dict(self.refs),
                         "assignments":{"requirement_ids":["REQ-001"],"task_ids":["TASK-001"]}}

    def check(self): return validate(self.root, self.runtime, self.dispatch)

    def test_valid_implementer(self): self.assertEqual(self.check(), [])

    def test_valid_prepare_codebase_implementer(self):
        self.runtime["current_state"] = self.dispatch["current_state"] = "PREPARE_CODEBASE"
        self.runtime["active_agent"] = self.dispatch["agent"] = "implementer"
        self.dispatch["assignments"] = {"requirement_ids":["REQ-001"], "task_ids":["TASK-001"]}
        self.assertEqual(self.check(), [])

    def test_missing_spec(self):
        self.dispatch["artifacts"]["spec"] = "plan/missing.md"
        self.assertTrue(self.check())
    def test_different_runtime_path(self):
        self.runtime["artifacts"]["spec"] = "plan/other.md"
        self.assertIn("artifacts.spec", str(self.check()))
    def test_path_traversal(self):
        self.dispatch["artifacts"]["tasks"] = "../tasks.md"
        self.assertIn("unsafe", str(self.check()))
    def test_unknown_task(self):
        self.dispatch["assignments"]["task_ids"] = ["TASK-999"]
        self.assertTrue(self.check())
    def test_wrong_role_state(self):
        self.dispatch["agent"] = "tester"
        self.assertTrue(self.check())
    def test_approval_missing(self):
        self.runtime["approval"] = {"status":"pending"}
        self.assertIn("approval", str(self.check()))
    def test_valid_pre_tester(self):
        self.runtime["current_state"] = self.dispatch["current_state"] = "PRE_IMPLEMENT_TESTING"
        self.runtime["active_agent"] = self.dispatch["agent"] = "tester"
        self.dispatch["assignments"] = {"requirement_ids":["REQ-001"], "case_ids":["VP-001"]}
        self.refs["pre_test_execution_plan"] = "plan/pre.json"
        (self.root / "plan/pre.json").write_text('{"case_ids":["VP-001"]}')
        self.dispatch["artifacts"]["pre_test_execution_plan"] = "plan/pre.json"
        self.dispatch["cycle_token"] = "cycle-20261025-pre-1"
        self.assertEqual(self.check(), [])
    def test_valid_post_tester(self):
        self.runtime["current_state"] = self.dispatch["current_state"] = "TESTING"
        self.runtime["active_agent"] = self.dispatch["agent"] = "tester"
        self.dispatch["assignments"] = {"requirement_ids":["REQ-001"], "case_ids":["VP-001"]}
        (self.root / "plan/post.json").write_text('{"case_ids":["VP-001"]}')
        (self.root / "plan/report.md").write_text("Changed x.py")
        self.dispatch["artifacts"].update({"test_execution_plan":"plan/post.json",
            "implementation_or_remediation_report":"plan/report.md"})
        self.dispatch["testing_source_state"] = "IMPLEMENTATION"
        self.dispatch["cycle_token"] = "cycle-20261025-post-1"
        self.assertEqual(self.check(), [])
    def test_tester_phase_is_validated_against_runtime_state(self):
        self.runtime["current_state"] = "PRE_IMPLEMENT_TESTING"
        self.dispatch["current_state"] = "TESTING"
        self.runtime["active_agent"] = self.dispatch["agent"] = "tester"
        self.dispatch["assignments"] = {"requirement_ids": ["REQ-001"], "case_ids": ["VP-001"]}
        self.dispatch["cycle_token"] = "cycle-20261031-1"
        self.assertTrue(any("current_state: does not match runtime" in error for error in self.check()))

    def test_tester_unknown_or_missing_phase_is_not_defaulted_to_final(self):
        self.runtime["current_state"] = "TESTING"
        self.runtime["active_agent"] = self.dispatch["agent"] = "tester"
        self.dispatch["assignments"] = {"requirement_ids": ["REQ-001"], "case_ids": ["VP-001"]}
        self.dispatch["cycle_token"] = "cycle-20261031-2"
        for state in (None, "", "REMEDIATION"):
            with self.subTest(state=state):
                self.dispatch["current_state"] = state
                self.assertTrue(any("agent/current_state: invalid role-state pairing" in e for e in self.check()))

    def test_tester_requires_cycle_token_and_valid_handle(self):
        self.runtime["current_state"] = self.dispatch["current_state"] = "TESTING"
        self.runtime["active_agent"] = self.dispatch["agent"] = "tester"
        self.dispatch["assignments"] = {"requirement_ids":["REQ-001"], "case_ids":["VP-001"]}
        (self.root / "plan/post.json").write_text('{"case_ids":["VP-001"]}')
        (self.root / "plan/report.md").write_text("Changed x.py")
        self.dispatch["artifacts"].update({"test_execution_plan":"plan/post.json",
            "implementation_or_remediation_report":"plan/report.md"})
        self.dispatch["testing_source_state"] = "IMPLEMENTATION"
        self.assertTrue(any("cycle_token" in error for error in self.check()))
        self.dispatch["cycle_token"] = "   "
        self.assertTrue(any("cycle_token" in error for error in self.check()))
        self.dispatch["cycle_token"] = "cycle-20261025-post-2"
        self.assertEqual(self.check(), [])
        self.dispatch["handle"] = "carrier_pigeon"
        self.assertTrue(any("handle" in error for error in self.check()))
        self.dispatch["handle"] = "resumed_turn"
        self.assertEqual(self.check(), [])

if __name__ == "__main__":
    unittest.main()
