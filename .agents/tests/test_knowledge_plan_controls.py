"""Ordinary plan-control protections through the default scope APIs, in a real temporary Git workspace."""
import copy
import unittest

import test_knowledge_scope as scope
from check_knowledge_targets import CheckError, make_scope_check, verify_scope_controls
from knowledge_plan_controls import path_identity, validate_path_name


class PlanControlTests(unittest.TestCase):
    setUp=scope.ScopeEvidenceTests.setUp
    git=scope.ScopeEvidenceTests.git
    save=scope.ScopeEvidenceTests.save
    check=scope.ScopeEvidenceTests.check
    kgf_accept=scope.ScopeEvidenceTests.kgf_accept

    def checked_plan(self,plan):
        """Pin one control through the ordinary default-lane scope check."""
        self.artifacts["implementation_plan"]=plan
        return make_scope_check(self.root,self.workflow,plan,"a"*64,[self.source],self.artifacts,[plan],None)

    def test_valid_control_pins_content_and_refuses_drift_or_deletion(self):
        plan=".agents/plans/b02/new-plan.md"
        self.ws.write(plan,"# first approved plan\n")
        checked=self.kgf_accept("untracked control scope",self.checked_plan,plan)
        control=checked["controls"][plan]
        self.assertEqual(control["kind"],"worktree_plan")
        self.assertIsNone(control["index_entry"])
        self.assertEqual(control["entry"]["sha256"],scope.sha256((self.root/plan).read_bytes()))
        self.kgf_accept("untouched control verification",verify_scope_controls,self.root,checked)
        # Staging or committing identical bytes never changes the pinned content identity.
        self.git("add","-f","--",plan)
        self.kgf_accept("staged control verification",verify_scope_controls,self.root,checked)
        self.ws.commit("tracked replacement")
        self.kgf_accept("control verification after control-only commit",verify_scope_controls,self.root,checked)
        self.ws.write(plan,"# revised plan\n")
        with self.assertRaises(CheckError):
            verify_scope_controls(self.root,checked)
        self.ws.write(plan,"# first approved plan\n")
        self.kgf_accept("restored control verification",verify_scope_controls,self.root,checked)
        (self.root/plan).unlink()
        with self.assertRaises(CheckError):
            verify_scope_controls(self.root,checked)

    def test_protected_overlapping_and_case_alias_controls_are_refused(self):
        plan=".agents/plans/b02/new-plan.md"
        for protected in (".omp/AGENTS.md",".github/plan.md",".agents/domain/plan.md","AGENTS.md","docs/AGENTS.md"):
            with self.subTest(path=protected),self.assertRaises(CheckError):
                validate_path_name(protected)
        with self.subTest(path=self.verification),self.assertRaises(CheckError):
            make_scope_check(self.root,self.workflow,self.plan,"a"*64,[self.source],self.artifacts,[self.verification],None)
        with self.subTest(overlap="planned path as control"),self.assertRaises(CheckError):
            make_scope_check(self.root,self.workflow,self.plan,"a"*64,[self.plan],self.artifacts,[self.plan],None)
        with self.subTest(duplicate="case-alias control references"),self.assertRaises(CheckError):
            make_scope_check(self.root,self.workflow,self.plan,"a"*64,[self.source],self.artifacts,
                             [self.plan,self.plan.upper()],None)
        with self.subTest(alias="on-disk case spelling"),self.assertRaises(CheckError):
            path_identity(self.root,".agents/plans/b02/Implementation.md")
        self.ws.write(plan,"# new\n")
        self.kgf_accept("canonical control spelling",path_identity,self.root,plan)

    def test_ordinary_scope_pins_staged_or_untracked_controls_without_planner_ownership(self):
        plan=".agents/plans/b02/supplied-plan.md"
        self.ws.write(plan,"# supplied plan\n")
        untracked=self.kgf_accept("untracked supplied control",self.checked_plan,plan)["controls"][plan]
        self.git("add","--",plan)
        staged=self.kgf_accept("staged supplied control",self.checked_plan,plan)["controls"][plan]
        self.assertEqual(copy.deepcopy(untracked),staged)
        self.assertEqual(staged["kind"],"worktree_plan")
        self.assertIsNone(staged["index_entry"])
        self.assertNotIn("owner",staged)
        checked={"controls":{plan:staged}}
        self.ws.write(plan,"# changed during no-write review\n")
        with self.assertRaises(CheckError):
            verify_scope_controls(self.root,checked)


if __name__=="__main__":
    unittest.main()
