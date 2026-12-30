#!/usr/bin/env python3
"""End-to-end smoke tests for workflow lifecycle state handling."""

from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from workflow_smoke_harness import LifecycleError, WorkflowLifecycle, parse_workflow

REPO_ROOT = Path(__file__).resolve().parents[2]


class WorkflowLifecycleSmokeTests(unittest.TestCase):
    def make_fixture(self) -> Path:
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        root = Path(temp_dir.name)
        source = REPO_ROOT / ".agents" / "orchestration"
        target = root / ".agents" / "orchestration"
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(source, target)
        return root

    def assert_lifecycle(
        self,
        workflow: WorkflowLifecycle,
        expected_state: str,
        expected_agent: str,
        expected_history: int,
        *,
        approval_required: bool = False,
        status: str = "running",
    ) -> None:
        self.assertEqual(workflow.state["current_state"], expected_state)
        self.assertEqual(workflow.state["active_agent"], expected_agent)
        self.assertEqual(workflow.state["approval"]["required"], approval_required)
        self.assertEqual(workflow.state["status"], status)
        self.assertEqual(len(workflow.state["history"]), expected_history)
        self.assertIsInstance(workflow.state["metadata"]["updated_at"], str)
        self.assertTrue(workflow.state["metadata"]["updated_at"])

    def test_feature_happy_path_reaches_completed(self) -> None:
        root = self.make_fixture()
        lifecycle = WorkflowLifecycle(root, "wf_feature_development")
        self.assert_lifecycle(lifecycle, "REQUIREMENT_ANALYSIS", "req_analyzer", 0)

        lifecycle.transition("requirements_ready")
        self.assert_lifecycle(lifecycle, "CODEBASE_EXPLORATION", "explorer", 1)

        lifecycle.transition("design_not_required")
        self.assert_lifecycle(lifecycle, "PLANNING", "planner", 2)

        lifecycle.transition("plan_ready")
        self.assert_lifecycle(
            lifecycle,
            "PLAN_REVIEW",
            "main",
            3,
            approval_required=True,
        )

        lifecycle.transition("approved", target="PRE_IMPLEMENT_TESTING", user_approved=True)
        self.assert_lifecycle(lifecycle, "PRE_IMPLEMENT_TESTING", "tester", 4)

        lifecycle.transition("baseline_ready", target="IMPLEMENTATION")
        self.assert_lifecycle(lifecycle, "IMPLEMENTATION", "implementer", 5)

        lifecycle.transition("implementation_ready")
        self.assert_lifecycle(lifecycle, "TESTING", "tester", 6)

        lifecycle.transition("tests_passed")
        self.assert_lifecycle(lifecycle, "CODE_REVIEW", "code_reviewer", 7)

        lifecycle.transition("review_accepted")
        self.assert_lifecycle(
            lifecycle,
            "COMPLETED",
            "main",
            8,
            status="completed",
        )
        self.assertEqual(
            [item["event"] for item in lifecycle.state["history"]],
            [
                "requirements_ready",
                "design_not_required",
                "plan_ready",
                "approved",
                "baseline_ready",
                "implementation_ready",
                "tests_passed",
                "review_accepted",
            ],
        )

    def test_bug_full_planning_happy_path_reaches_completed(self) -> None:
        root = self.make_fixture()
        lifecycle = WorkflowLifecycle(root, "wf_bug_resolving")

        lifecycle.transition("bug_brief_ready")
        lifecycle.transition("impact_mapped")
        lifecycle.transition("evidence_sufficient")
        lifecycle.transition("full_planning_selected")
        self.assert_lifecycle(lifecycle, "FIX_PLANNING", "planner", 4)

        lifecycle.transition("plan_ready")
        self.assert_lifecycle(
            lifecycle,
            "PLAN_REVIEW",
            "main",
            5,
            approval_required=True,
        )

        lifecycle.transition("approved", target="PRE_IMPLEMENT_TESTING", user_approved=True)
        self.assert_lifecycle(lifecycle, "PRE_IMPLEMENT_TESTING", "tester", 6)

        lifecycle.transition("baseline_ready", target="IMPLEMENTATION")
        self.assert_lifecycle(lifecycle, "IMPLEMENTATION", "implementer", 7)

        lifecycle.transition("fix_ready")
        lifecycle.transition("tests_passed")
        lifecycle.transition("review_accepted")

        self.assert_lifecycle(
            lifecycle,
            "COMPLETED",
            "main",
            10,
            status="completed",
        )

    def test_code_review_remediation_happy_path_reaches_completed(self) -> None:
        root = self.make_fixture()
        lifecycle = WorkflowLifecycle(root, "wf_code_review")

        lifecycle.transition("review_scope_ready")
        lifecycle.transition("findings_found")
        lifecycle.transition("direct_remediation")
        self.assert_lifecycle(
            lifecycle,
            "REMEDIATION_APPROVAL",
            "main",
            3,
            approval_required=True,
        )

        lifecycle.transition(
            "approved",
            target="REMEDIATION",
            user_approved=True,
        )
        self.assert_lifecycle(lifecycle, "REMEDIATION", "implementer", 4)

        lifecycle.transition("remediation_ready")
        lifecycle.transition("tests_passed")
        lifecycle.transition("review_accepted")

        self.assert_lifecycle(
            lifecycle,
            "COMPLETED",
            "main",
            7,
            status="completed",
        )

    def test_blocked_resume_cycle_restores_running_state(self) -> None:
        root = self.make_fixture()
        lifecycle = WorkflowLifecycle(root, "wf_feature_development")

        lifecycle.transition("blocked")
        self.assert_lifecycle(
            lifecycle,
            "BLOCKED",
            "main",
            1,
            status="blocked",
        )

        lifecycle.transition("resume_analysis")
        self.assert_lifecycle(
            lifecycle,
            "REQUIREMENT_ANALYSIS",
            "req_analyzer",
            2,
            status="running",
        )

    def test_approval_transition_requires_explicit_user_approval(self) -> None:
        root = self.make_fixture()
        lifecycle = WorkflowLifecycle(root, "wf_feature_development")
        lifecycle.transition("requirements_ready")
        lifecycle.transition("design_not_required")
        lifecycle.transition("plan_ready")

        before = json.dumps(lifecycle.state, sort_keys=True)
        with self.assertRaisesRegex(
            LifecycleError,
            "requires explicit user approval",
        ):
            lifecycle.transition("approved", target="PRE_IMPLEMENT_TESTING")

        self.assertEqual(json.dumps(lifecycle.state, sort_keys=True), before)
        self.assert_lifecycle(
            lifecycle,
            "PLAN_REVIEW",
            "main",
            3,
            approval_required=True,
        )

    def test_unsatisfied_guard_does_not_mutate_runtime_state(self) -> None:
        root = self.make_fixture()
        lifecycle = WorkflowLifecycle(root, "wf_feature_development")

        before = json.dumps(lifecycle.state, sort_keys=True)
        with self.assertRaisesRegex(LifecycleError, "guard .* is not satisfied"):
            lifecycle.transition("requirements_ready", guard_satisfied=False)

        self.assertEqual(json.dumps(lifecycle.state, sort_keys=True), before)
        self.assert_lifecycle(lifecycle, "REQUIREMENT_ANALYSIS", "req_analyzer", 0)

    def test_illegal_transition_is_rejected_without_mutation(self) -> None:
        root = self.make_fixture()
        lifecycle = WorkflowLifecycle(root, "wf_feature_development")

        before = json.dumps(lifecycle.state, sort_keys=True)
        with self.assertRaisesRegex(LifecycleError, "illegal transition"):
            lifecycle.transition("review_accepted")

        self.assertEqual(json.dumps(lifecycle.state, sort_keys=True), before)

    def test_ambiguous_event_requires_explicit_target(self) -> None:
        root = self.make_fixture()
        lifecycle = WorkflowLifecycle(root, "wf_code_review")
        lifecycle.transition("review_scope_ready")
        lifecycle.transition("findings_found")
        lifecycle.transition("direct_remediation")

        with self.assertRaisesRegex(LifecycleError, "ambiguous transition"):
            lifecycle.transition("approved", user_approved=True)

        lifecycle.transition(
            "approved",
            target="TESTING",
            user_approved=True,
        )
        self.assert_lifecycle(lifecycle, "TESTING", "tester", 4)

    def test_implementation_cannot_bypass_testing(self) -> None:
        root = self.make_fixture()
        lifecycle = WorkflowLifecycle(root, "wf_feature_development")
        lifecycle.transition("requirements_ready")
        lifecycle.transition("design_not_required")
        lifecycle.transition("plan_ready")
        lifecycle.transition("approved", target="PRE_IMPLEMENT_TESTING", user_approved=True)
        self.assert_lifecycle(lifecycle, "PRE_IMPLEMENT_TESTING", "tester", 4)

        lifecycle.transition("baseline_ready", target="IMPLEMENTATION")
        self.assert_lifecycle(lifecycle, "IMPLEMENTATION", "implementer", 5)

        before = json.dumps(lifecycle.state, sort_keys=True)
        with self.assertRaisesRegex(LifecycleError, "illegal transition"):
            lifecycle.transition("implementation_ready", target="CODE_REVIEW")

        self.assertEqual(json.dumps(lifecycle.state, sort_keys=True), before)
        self.assert_lifecycle(lifecycle, "IMPLEMENTATION", "implementer", 5)

    def test_testing_cannot_bypass_code_review(self) -> None:
        root = self.make_fixture()
        lifecycle = WorkflowLifecycle(root, "wf_feature_development")
        lifecycle.transition("requirements_ready")
        lifecycle.transition("design_not_required")
        lifecycle.transition("plan_ready")
        lifecycle.transition("approved", target="PRE_IMPLEMENT_TESTING", user_approved=True)
        self.assert_lifecycle(lifecycle, "PRE_IMPLEMENT_TESTING", "tester", 4)

        lifecycle.transition("baseline_ready", target="IMPLEMENTATION")
        lifecycle.transition("implementation_ready")
        self.assert_lifecycle(lifecycle, "TESTING", "tester", 6)

        before = json.dumps(lifecycle.state, sort_keys=True)
        with self.assertRaisesRegex(LifecycleError, "illegal transition"):
            lifecycle.transition("tests_passed", target="COMPLETED")

        self.assertEqual(json.dumps(lifecycle.state, sort_keys=True), before)
        self.assert_lifecycle(lifecycle, "TESTING", "tester", 6)

    def test_terminal_state_rejects_further_transitions(self) -> None:
        root = self.make_fixture()
        lifecycle = WorkflowLifecycle(root, "wf_code_review")
        lifecycle.transition("review_scope_ready")
        lifecycle.transition("review_accepted")

        self.assert_lifecycle(
            lifecycle,
            "COMPLETED",
            "main",
            2,
            status="completed",
        )
        with self.assertRaisesRegex(LifecycleError, "terminal state .* cannot transition"):
            lifecycle.transition("cancelled")

    def test_valid_persisted_state_can_resume_and_continue(self) -> None:
        root = self.make_fixture()
        lifecycle = WorkflowLifecycle(root, "wf_feature_development")
        lifecycle.transition("requirements_ready")

        resumed = WorkflowLifecycle.resume(root, lifecycle.path.relative_to(root))
        self.assert_lifecycle(resumed, "CODEBASE_EXPLORATION", "explorer", 1)

        resumed.transition("design_not_required")
        self.assert_lifecycle(resumed, "PLANNING", "planner", 2)

    def test_corrupted_persisted_state_is_rejected_before_resume(self) -> None:
        root = self.make_fixture()
        lifecycle = WorkflowLifecycle(root, "wf_feature_development")
        lifecycle.transition("requirements_ready")

        corrupted = json.loads(lifecycle.path.read_text(encoding="utf-8"))
        corrupted["active_agent"] = "planner"
        lifecycle.path.write_text(
            json.dumps(corrupted, indent=2) + "\n",
            encoding="utf-8",
        )

        with self.assertRaisesRegex(
            LifecycleError,
            "failed validation before resume",
        ):
            WorkflowLifecycle.resume(root, lifecycle.path.relative_to(root))

    def test_history_records_previous_current_event_and_guard(self) -> None:
        root = self.make_fixture()
        lifecycle = WorkflowLifecycle(root, "wf_feature_development")
        lifecycle.transition("requirements_ready")

        entry = lifecycle.state["history"][0]
        self.assertEqual(entry["sequence"], 1)
        self.assertEqual(entry["from_state"], "REQUIREMENT_ANALYSIS")
        self.assertEqual(entry["event"], "requirements_ready")
        self.assertEqual(entry["to_state"], "CODEBASE_EXPLORATION")
        self.assertEqual(entry["guard"], "goal_scope_and_acceptance_criteria_sufficient")
        self.assertEqual(
            lifecycle.state["previous_state"],
            "REQUIREMENT_ANALYSIS",
        )
        self.assertEqual(entry["at"], lifecycle.state["metadata"]["updated_at"])


    def test_quick_update_direct_context_happy_path_reaches_completed(self) -> None:
        root = self.make_fixture()
        lifecycle = WorkflowLifecycle(root, "wf_quick_update")
        self.assert_lifecycle(lifecycle, "QUICK_ANALYSIS", "req_analyzer", 0)

        lifecycle.transition("analysis_ready")
        self.assert_lifecycle(lifecycle, "CONTEXT_ASSESSMENT", "main", 1)
        lifecycle.transition("context_sufficient")
        self.assert_lifecycle(lifecycle, "QUICK_PLANNING", "planner", 2)
        lifecycle.transition("quick_plan_ready")
        self.assert_lifecycle(lifecycle, "PLAN_REVIEW", "main", 3, approval_required=True)
        lifecycle.transition("approved", target="PRE_IMPLEMENT_TESTING", user_approved=True)
        self.assert_lifecycle(lifecycle, "PRE_IMPLEMENT_TESTING", "tester", 4)

        lifecycle.transition("baseline_ready", target="IMPLEMENTATION")
        self.assert_lifecycle(lifecycle, "IMPLEMENTATION", "implementer", 5)

        lifecycle.transition("implementation_ready")
        lifecycle.transition("tests_passed")
        lifecycle.transition("review_accepted")
        self.assert_lifecycle(lifecycle, "COMPLETED", "main", 8, status="completed")

    def test_quick_update_targeted_exploration_and_remediation_cycle(self) -> None:
        root = self.make_fixture()
        lifecycle = WorkflowLifecycle(root, "wf_quick_update")
        lifecycle.transition("analysis_ready")
        lifecycle.transition("exploration_required")
        self.assert_lifecycle(lifecycle, "TARGETED_EXPLORATION", "explorer", 2)
        lifecycle.transition("context_ready")
        lifecycle.transition("quick_plan_ready")
        lifecycle.transition("approved", target="PRE_IMPLEMENT_TESTING", user_approved=True)
        lifecycle.transition("baseline_ready", target="IMPLEMENTATION")
        lifecycle.transition("implementation_ready")
        lifecycle.transition("tests_passed")
        lifecycle.transition("findings_found", target="REMEDIATION")
        self.assert_lifecycle(lifecycle, "REMEDIATION", "implementer", 9)
        lifecycle.transition("remediation_ready")
        lifecycle.transition("tests_passed")
        lifecycle.transition("review_accepted")
        self.assert_lifecycle(lifecycle, "COMPLETED", "main", 12, status="completed")

    def test_quick_update_can_defer_to_standard_workflow(self) -> None:
        root = self.make_fixture()
        lifecycle = WorkflowLifecycle(root, "wf_quick_update")
        lifecycle.transition("analysis_ready")
        lifecycle.transition("exploration_required")
        lifecycle.transition("escalate_to_standard")
        self.assert_lifecycle(lifecycle, "DEFERRED", "main", 3, status="deferred")

    # VP-010: new tests for PRE_IMPLEMENT_TESTING routing.

    def test_pre_implement_testing_blocked_and_resumed_via_resume_pre_testing(self) -> None:
        """VP-010: PRE_IMPLEMENT_TESTING can block and resume via resume_pre_testing."""
        root = self.make_fixture()
        lifecycle = WorkflowLifecycle(root, "wf_feature_development")
        lifecycle.transition("requirements_ready")
        lifecycle.transition("design_not_required")
        lifecycle.transition("plan_ready")

        lifecycle.transition("approved", target="PRE_IMPLEMENT_TESTING", user_approved=True)
        self.assert_lifecycle(lifecycle, "PRE_IMPLEMENT_TESTING", "tester", 4)

        lifecycle.transition("pre_testing_blocked")
        self.assert_lifecycle(lifecycle, "BLOCKED", "main", 5, status="blocked")

        lifecycle.transition("resume_pre_testing")
        self.assert_lifecycle(lifecycle, "PRE_IMPLEMENT_TESTING", "tester", 6)

        lifecycle.transition("baseline_ready", target="IMPLEMENTATION")
        self.assert_lifecycle(lifecycle, "IMPLEMENTATION", "implementer", 7)

    def test_preparation_declaration_routing(self) -> None:
        """VP-PREP-01: all three production workflows have explicit preparation/no-preparation routes."""
        for workflow_name in ("wf_feature_development", "wf_bug_resolving", "wf_quick_update"):
            with self.subTest(workflow=workflow_name):
                definition = parse_workflow(self.make_fixture(), workflow_name)
                routes = [
                    item for item in definition.transitions
                    if item.source == "PLAN_REVIEW" and item.event == "approved"
                ]
                self.assertEqual(
                    {item.target for item in routes},
                    {"PREPARE_CODEBASE", "PRE_IMPLEMENT_TESTING"},
                )
                guards = {item.target: item.guard for item in routes}
                for target, expected, opposite in (
                    ("PREPARE_CODEBASE", "preparation_targets_declared", "no_preparation_targets_declared"),
                    ("PRE_IMPLEMENT_TESTING", "no_preparation_targets_declared", "preparation_targets_declared"),
                ):
                    with self.subTest(target=target):
                        predicates = guards[target].split("_and_")
                        self.assertEqual(
                            predicates.count(expected),
                            1,
                            f"{target} guard must include exact predicate {expected!r}",
                        )
                        self.assertNotIn(
                            opposite,
                            predicates,
                            f"{target} guard must forbid opposite predicate {opposite!r}",
                        )
                preparation = definition.states["PREPARE_CODEBASE"]
                self.assertEqual(preparation.agent, "implementer")
                self.assertFalse(preparation.approval_required)
                self.assertFalse(preparation.terminal)

    def test_knowledge_predicate_routing(self) -> None:
        """VP-012: delivery workflows hold each knowledge predicate once as an `_and_` element; wf_code_review holds none."""
        declared, reconciled = "knowledge_declaration_valid", "knowledge_targets_reconciled"
        for workflow_name in ("wf_feature_development", "wf_bug_resolving", "wf_quick_update"):
            with self.subTest(workflow=workflow_name):
                definition = parse_workflow(self.make_fixture(), workflow_name)
                approvals = [
                    item for item in definition.transitions
                    if item.source == "PLAN_REVIEW" and item.event == "approved"
                ]
                completions = [item for item in definition.transitions if item.target == "COMPLETED"]
                self.assertTrue(approvals)
                self.assertTrue(completions)
                for item in approvals:
                    with self.subTest(route=item.target):
                        self.assertEqual(item.guard.split("_and_").count(declared), 1)
                for item in completions:
                    with self.subTest(route=f"{item.source}/{item.event}"):
                        self.assertEqual(item.guard.split("_and_").count(reconciled), 1)
        definition = parse_workflow(self.make_fixture(), "wf_code_review")
        for item in definition.transitions:
            with self.subTest(workflow="wf_code_review", route=f"{item.source}/{item.event}->{item.target}"):
                predicates = item.guard.split("_and_")
                self.assertNotIn(declared, predicates)
                self.assertNotIn(reconciled, predicates)

    def test_preparation_blocked_and_resumed(self) -> None:
        """VP-PREP-02: blocker resume returns to preparation before PRE can start."""
        lifecycle = WorkflowLifecycle(self.make_fixture(), "wf_feature_development")
        lifecycle.transition("requirements_ready")
        lifecycle.transition("design_not_required")
        lifecycle.transition("plan_ready")
        lifecycle.transition("approved", target="PREPARE_CODEBASE", user_approved=True)
        self.assert_lifecycle(lifecycle, "PREPARE_CODEBASE", "implementer", 4)

        lifecycle.transition("preparation_blocked")
        self.assert_lifecycle(lifecycle, "BLOCKED", "main", 5, status="blocked")
        lifecycle.transition("resume_codebase_preparation")
        self.assert_lifecycle(lifecycle, "PREPARE_CODEBASE", "implementer", 6)
        lifecycle.transition("codebase_prepared")
        self.assert_lifecycle(lifecycle, "PRE_IMPLEMENT_TESTING", "tester", 7)
        self.assertEqual(
            [entry["event"] for entry in lifecycle.state["history"][-3:]],
            ["preparation_blocked", "resume_codebase_preparation", "codebase_prepared"],
        )

    def test_preparation_revision_requires_no_pending_preparation_for_direct_pre(self) -> None:
        """VP-PREP-06: revision may return directly to PRE only when no preparation remains."""
        for workflow_name in ("wf_feature_development", "wf_bug_resolving", "wf_quick_update"):
            with self.subTest(workflow=workflow_name):
                definition = parse_workflow(self.make_fixture(), workflow_name)
                direct_pre = [
                    item for item in definition.transitions
                    if item.event == "plan_revision_ready" and item.target == "PRE_IMPLEMENT_TESTING"
                ]
                self.assertTrue(direct_pre)
                self.assertTrue(
                    all("no_preparation_or_reconciliation_required" in item.guard for item in direct_pre)
                )
                approved_preparation = [
                    item for item in definition.transitions
                    if item.source == "PLAN_REVIEW" and item.event == "approved" and item.target == "PREPARE_CODEBASE"
                ]
                self.assertEqual(len(approved_preparation), 1)

    def test_review_remediation_missing_check_still_uses_final_testing(self) -> None:
        """Detecting-check absence does not re-enter PRE after review."""
        root = self.make_fixture()
        lifecycle = WorkflowLifecycle(root, "wf_quick_update")
        for event in ("analysis_ready", "context_sufficient", "quick_plan_ready"):
            lifecycle.transition(event)
        lifecycle.transition("approved", target="PRE_IMPLEMENT_TESTING", user_approved=True)
        lifecycle.transition("baseline_ready")
        lifecycle.transition("implementation_ready")
        lifecycle.transition("tests_passed")
        lifecycle.transition("findings_found", target="REMEDIATION")
        self.assert_lifecycle(lifecycle, "REMEDIATION", "implementer", 8)
        lifecycle.transition("remediation_ready")
        self.assert_lifecycle(lifecycle, "TESTING", "tester", 9)
        lifecycle.transition("tests_passed")
        lifecycle.transition("review_accepted")
        self.assert_lifecycle(lifecycle, "COMPLETED", "main", 11, status="completed")

    def test_scope_expanding_review_cr_requires_approval_before_remediation(self) -> None:
        """Scope-expanding findings cannot reach implementer without user approval."""
        root = self.make_fixture()
        lifecycle = WorkflowLifecycle(root, "wf_quick_update")
        for event in ("analysis_ready", "context_sufficient", "quick_plan_ready"):
            lifecycle.transition(event)
        lifecycle.transition("approved", target="PRE_IMPLEMENT_TESTING", user_approved=True)
        lifecycle.transition("baseline_ready")
        lifecycle.transition("implementation_ready")
        lifecycle.transition("tests_passed")
        lifecycle.transition("findings_found", target="REMEDIATION_APPROVAL")
        self.assert_lifecycle(lifecycle, "REMEDIATION_APPROVAL", "main", 8, approval_required=True)
        with self.assertRaisesRegex(LifecycleError, "requires explicit user approval"):
            lifecycle.transition("approved", target="REMEDIATION")
        lifecycle.transition("approved", target="REMEDIATION", user_approved=True)
        lifecycle.transition("remediation_ready")
        self.assert_lifecycle(lifecycle, "TESTING", "tester", 10)
        lifecycle.transition("tests_passed")
        lifecycle.transition("review_accepted")
        self.assert_lifecycle(lifecycle, "COMPLETED", "main", 12, status="completed")

    def test_re_review_remediation_does_not_reenter_pre(self) -> None:
        """Repeated findings return directly to remediation, then final testing."""
        root = self.make_fixture()
        lifecycle = WorkflowLifecycle(root, "wf_code_review")
        for event in ("review_scope_ready", "findings_found", "direct_remediation"):
            lifecycle.transition(event)
        with self.assertRaisesRegex(LifecycleError, "requires explicit user approval"):
            lifecycle.transition("approved", target="REMEDIATION")
        lifecycle.transition("approved", target="REMEDIATION", user_approved=True)
        lifecycle.transition("remediation_ready")
        lifecycle.transition("tests_passed")
        self.assert_lifecycle(lifecycle, "RE_REVIEW", "code_reviewer", 6)
        lifecycle.transition("findings_remain", target="REMEDIATION")
        self.assert_lifecycle(lifecycle, "REMEDIATION", "implementer", 7)
        lifecycle.transition("remediation_ready")
        lifecycle.transition("tests_passed")
        lifecycle.transition("review_accepted")
        self.assert_lifecycle(lifecycle, "COMPLETED", "main", 10, status="completed")

    def test_code_review_test_only_remediation_bypasses_pre(self) -> None:
        """VP-010: code_review test-only remediation goes to TESTING directly, not through PRE.

        This path exists pre-implementation; observation: passed.
        """
        root = self.make_fixture()
        lifecycle = WorkflowLifecycle(root, "wf_code_review")

        lifecycle.transition("review_scope_ready")
        lifecycle.transition("findings_found")
        lifecycle.transition("direct_remediation")
        self.assert_lifecycle(
            lifecycle,
            "REMEDIATION_APPROVAL",
            "main",
            3,
            approval_required=True,
        )

        lifecycle.transition("approved", target="TESTING", user_approved=True)
        self.assert_lifecycle(lifecycle, "TESTING", "tester", 4)

    def test_feature_spec_change_from_pre_routes_through_planning_and_back(self) -> None:
        """VP-010: spec_or_scope_change_required from PRE goes to PLANNING; plan_revision_ready returns."""
        root = self.make_fixture()
        lifecycle = WorkflowLifecycle(root, "wf_feature_development")
        lifecycle.transition("requirements_ready")
        lifecycle.transition("design_not_required")
        lifecycle.transition("plan_ready")

        lifecycle.transition("approved", target="PRE_IMPLEMENT_TESTING", user_approved=True)
        self.assert_lifecycle(lifecycle, "PRE_IMPLEMENT_TESTING", "tester", 4)

        lifecycle.transition("spec_or_scope_change_required", target="PLANNING")
        self.assert_lifecycle(lifecycle, "PLANNING", "planner", 5)

        lifecycle.transition("plan_revision_ready")
        self.assert_lifecycle(lifecycle, "PRE_IMPLEMENT_TESTING", "tester", 6)

if __name__ == "__main__":
    unittest.main()
