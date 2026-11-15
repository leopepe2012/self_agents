#!/usr/bin/env python3
"""Regression tests for machine-readable runtime-state schemas."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
VALIDATOR = REPO_ROOT / ".agents" / "scripts" / "validate_runtime_state.py"


class RuntimeSchemaFixtureMixin:
    """Fixture and validator helpers shared by the runtime-state schema test classes."""

    def make_fixture(self) -> Path:
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        root = Path(temp_dir.name)
        source = REPO_ROOT / ".agents" / "orchestration"
        target = root / ".agents" / "orchestration"
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(source, target)
        return root

    def run_validator(
        self,
        root: Path,
        state_path: Path | None = None,
    ) -> subprocess.CompletedProcess[str]:
        command = [sys.executable, str(VALIDATOR), "--root", str(root)]
        if state_path is not None:
            command.extend(["--state", str(state_path)])
        return subprocess.run(
            command,
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )

    def assert_passes(self, root: Path, state_path: Path | None = None) -> None:
        result = self.run_validator(root, state_path)
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, output)
        self.assertIn("Runtime-state validation passed", output)

    def assert_fails(
        self,
        root: Path,
        expected: str,
        state_path: Path | None = None,
    ) -> None:
        result = self.run_validator(root, state_path)
        output = result.stdout + result.stderr
        self.assertNotEqual(result.returncode, 0, output)
        self.assertIn(expected, output)

    def load_template(self, root: Path, workflow: str) -> dict:
        path = root / ".agents" / "orchestration" / workflow / "state-model.md"
        text = path.read_text(encoding="utf-8")
        match = re.search(
            r"## Runtime state template[\s\S]*?\`\`\`json\n([\s\S]*?)\n\`\`\`",
            text,
        )
        self.assertIsNotNone(match, f"runtime template missing in {path}")
        return json.loads(match.group(1))


class RuntimeStateSchemaTests(RuntimeSchemaFixtureMixin, unittest.TestCase):
    def persist_state(self, root: Path, workflow: str, state: dict) -> Path:
        runtime_dir = root / ".agents" / "orchestration" / "runtime"
        runtime_dir.mkdir(parents=True, exist_ok=True)
        path = runtime_dir / f"{workflow}-fixture.json"
        path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
        return path

    def materialize_valid_state(self, root: Path, workflow: str) -> tuple[dict, Path]:
        state = self.load_template(root, workflow)
        state["workflow_id"] = f"fixture-{workflow}"
        state["metadata"]["updated_at"] = "2026-09-29T10:00:00+07:00"
        path = self.persist_state(root, workflow, state)
        return state, path

    def test_runtime_schema_validator_accepts_current_templates(self) -> None:
        root = self.make_fixture()
        self.assert_passes(root)

    def test_runtime_schema_validator_accepts_valid_persisted_state(self) -> None:
        root = self.make_fixture()
        _, path = self.materialize_valid_state(root, "wf_feature_development")
        self.assert_passes(root, path.relative_to(root))

    def test_runtime_schema_validator_rejects_missing_workflow_schema(self) -> None:
        root = self.make_fixture()
        schema = (
            root
            / ".agents"
            / "orchestration"
            / "wf_code_review"
            / "runtime-state.schema.json"
        )
        schema.unlink()

        self.assert_fails(
            root,
            "missing required JSON file",
        )

    def test_runtime_schema_validator_rejects_state_enum_drift(self) -> None:
        root = self.make_fixture()
        schema = (
            root
            / ".agents"
            / "orchestration"
            / "wf_code_review"
            / "runtime-state.schema.json"
        )
        data = json.loads(schema.read_text(encoding="utf-8"))
        specific = data["allOf"][1]["properties"]
        specific["current_state"]["enum"].remove("EVIDENCE_VERIFICATION")
        schema.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

        self.assert_fails(
            root,
            "current_state enum must exactly match state-model states",
        )

    def test_persisted_state_rejects_runtime_schema_version_drift(self) -> None:
        root = self.make_fixture()
        state, path = self.materialize_valid_state(root, "wf_feature_development")
        state["runtime_schema_version"] = 2
        path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")

        self.assert_fails(
            root,
            "$.runtime_schema_version: expected const 1, got 2",
            path.relative_to(root),
        )

    def test_persisted_state_requires_workflow_id(self) -> None:
        root = self.make_fixture()
        state = self.load_template(root, "wf_feature_development")
        state["metadata"]["updated_at"] = "2026-09-29T10:00:00+07:00"
        path = self.persist_state(root, "wf_feature_development", state)

        self.assert_fails(
            root,
            "$.workflow_id: persisted runtime state requires a non-empty string",
            path.relative_to(root),
        )

    def test_persisted_state_requires_updated_at(self) -> None:
        root = self.make_fixture()
        state = self.load_template(root, "wf_feature_development")
        state["workflow_id"] = "fixture-feature"
        path = self.persist_state(root, "wf_feature_development", state)

        self.assert_fails(
            root,
            "$.metadata.updated_at: persisted runtime state requires a non-empty string",
            path.relative_to(root),
        )

    def test_persisted_state_rejects_active_agent_mismatch(self) -> None:
        root = self.make_fixture()
        state, path = self.materialize_valid_state(root, "wf_feature_development")
        state["active_agent"] = "planner"
        path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")

        self.assert_fails(
            root,
            "$.active_agent: 'planner' does not match 'REQUIREMENT_ANALYSIS' owner 'req_analyzer'",
            path.relative_to(root),
        )

    def test_persisted_state_rejects_approval_flag_mismatch(self) -> None:
        root = self.make_fixture()
        state, path = self.materialize_valid_state(root, "wf_feature_development")
        state["previous_state"] = "PLANNING"
        state["current_state"] = "PLAN_REVIEW"
        state["active_agent"] = "main"
        state["approval"]["required"] = False
        path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")

        self.assert_fails(
            root,
            "$.approval.required: must be True while current_state is 'PLAN_REVIEW'",
            path.relative_to(root),
        )

    def test_persisted_state_accepts_approval_state_when_flag_matches(self) -> None:
        root = self.make_fixture()
        state, path = self.materialize_valid_state(root, "wf_feature_development")
        state["previous_state"] = "PLANNING"
        state["current_state"] = "PLAN_REVIEW"
        state["active_agent"] = "main"
        state["approval"]["required"] = True
        state["approval"]["status"] = "pending"
        path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")

        self.assert_passes(root, path.relative_to(root))

    def test_persisted_terminal_state_requires_terminal_status(self) -> None:
        root = self.make_fixture()
        state, path = self.materialize_valid_state(root, "wf_code_review")
        state["previous_state"] = "RE_REVIEW"
        state["current_state"] = "COMPLETED"
        state["active_agent"] = "main"
        state["status"] = "running"
        path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")

        self.assert_fails(
            root,
            "$.status: terminal state 'COMPLETED' requires status 'completed'",
            path.relative_to(root),
        )

    def agent_outputs_state(self, root: Path, entries: list) -> Path:
        state, path = self.materialize_valid_state(root, "wf_feature_development")
        state["metadata"]["raw_context"]["agent_outputs"] = entries
        path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
        return path.relative_to(root)

    @staticmethod
    def index_entry(**changes) -> dict:
        entry = {"result_contract": "result-contract/v1", "dispatch_id": "impl-001", "agent": "implementer",
                 "variant": "implementer.change", "result_ref": "evidence/results/impl-001.result.json",
                 "acceptance_ref": "evidence/results/impl-001.acceptance.json"}
        entry.update(changes)
        return {key: value for key, value in entry.items() if value is not None}

    def test_vp010_agent_outputs_accepts_mixed_string_legacy_and_index_entries(self) -> None:
        root = self.make_fixture()
        entries = ["legacy text", {"agent": "x", "ref": "y"}, self.index_entry()]
        self.assert_passes(root, self.agent_outputs_state(root, entries))

    def test_vp010_agent_outputs_rejects_invalid_marked_and_untyped_entries(self) -> None:
        cases = {
            "wrong contract version": [self.index_entry(result_contract="result-contract/v0")],
            "missing result_ref": [self.index_entry(result_ref=None)],
            "number entry": [5],
        }
        for name, entries in cases.items():
            with self.subTest(case=name):
                root = self.make_fixture()
                self.assert_fails(root, "agent_outputs", self.agent_outputs_state(root, entries))


class PreImplementTestingSchemaTests(RuntimeSchemaFixtureMixin, unittest.TestCase):
    """VP-001, VP-008, VP-009 contract tests; all expected red pre-implementation."""

    WORKFLOWS = (
        "wf_feature_development",
        "wf_bug_resolving",
        "wf_quick_update",
        "wf_code_review",
    )

    def persist_state(self, root: Path, state: dict, name: str = "fixture") -> Path:
        runtime_dir = root / ".agents" / "orchestration" / "runtime"
        runtime_dir.mkdir(parents=True, exist_ok=True)
        path = runtime_dir / f"{name}.json"
        path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
        return path

    def _base_state(self, workflow: str = "wf_feature_development") -> dict:
        """Minimal valid persisted state for the given workflow."""
        return {
            "runtime_schema_version": 1,
            "workflow_id": "fixture-test",
            "workflow_name": workflow,
            "status": "running",
            "current_state": "REQUIREMENT_ANALYSIS",
            "previous_state": None,
            "active_agent": "req_analyzer",
            "request": {"summary": None, "classification": "new_feature", "source_refs": [], "acceptance_criteria": []},
            "artifacts": {
                "requirement_brief": None, "supplied_implementation_plan": None,
                "plan_review_report": None, "exploration_report": None,
                "design_spec": None, "implementation_plan": None,
                "verification_plan": None, "test_execution_plan": None,
                "implementation_report": None, "documentation_updates": [],
                "comment_coverage": [], "compile_validation": None,
                "test_report": None, "test_artifacts": [], "review_report": None,
            },
            "approval": {
                "required": False, "status": "not_required",
                "requested_scope": [], "approved_scope": [],
                "approved_verification_scope": [], "remediation_status": "not_required",
                "requested_remediation_scope": [], "requested_remediation_verification_scope": [],
                "approved_remediation_scope": [], "approved_remediation_verification_scope": [],
            },
            "testing": {
                "source_state": None, "cycle": 0, "max_cycles": 3,
                "last_result": None, "last_failure_classification": None,
            },
            "execution": {
                "retry_count": 0, "review_cycle": 0, "max_review_cycles": 3, "blocker": None,
            },
            "metadata": {
                "raw_context": {"user_prompt": None, "source_snapshots": [], "agent_outputs": []},
                "additional_context": {
                    "user_clarifications": [], "repository_rules": [], "project_skills": [],
                    "constraints": [], "notes": [], "workflow_selection": {},
                },
                "tags": [], "correlation": {}, "updated_at": "2026-10-10T00:00:00Z",
            },
            "history": [],
        }

    # VP-001: workflow_definition_version and testing.pre_implementation parity.

    def test_vp001_all_templates_have_workflow_definition_version_4(self) -> None:
        """VP-PREP-03: each workflow template must declare workflow_definition_version: 4."""
        root = self.make_fixture()
        for workflow in self.WORKFLOWS:
            with self.subTest(workflow=workflow):
                template = self.load_template(root, workflow)
                self.assertEqual(
                    template.get("workflow_definition_version"),
                    4,
                    f"{workflow}: template must have workflow_definition_version: 4",
                )

    def test_preparation_schema_and_all_workflow_v4_migration(self) -> None:
        """VP-PREP-03: version 4 is global; preparation topology is limited to three workflows."""
        root = self.make_fixture()
        code_review_states = {
            "REVIEW_INTAKE", "CLARIFICATION_REQUIRED", "DIFF_REVIEW", "EVIDENCE_VERIFICATION",
            "REVIEW_TRIAGE", "REMEDIATION_PLANNING", "REMEDIATION_APPROVAL", "PRE_IMPLEMENT_TESTING",
            "REMEDIATION", "TESTING", "RE_REVIEW", "BLOCKED", "COMPLETED", "DEFERRED", "CANCELLED",
        }
        for workflow in self.WORKFLOWS:
            with self.subTest(workflow=workflow):
                template = self.load_template(root, workflow)
                self.assertEqual(template.get("workflow_definition_version"), 4)
                state_model = (
                    root / ".agents" / "orchestration" / workflow / "state-model.md"
                ).read_text(encoding="utf-8")
                schema = json.loads(
                    (
                        root
                        / ".agents"
                        / "orchestration"
                        / workflow
                        / "runtime-state.schema.json"
                    ).read_text(encoding="utf-8")
                )
                states = set(re.findall(r"^\| `([^`]+)` \| `[^`]+` \|", state_model, re.MULTILINE))
                enum = set(schema["allOf"][1]["properties"]["current_state"]["enum"])
                self.assertEqual(states, enum)
                has_preparation = "PREPARE_CODEBASE" in states
                self.assertEqual(
                    has_preparation,
                    workflow != "wf_code_review",
                    f"{workflow}: preparation topology must be present only in feature/bug/quick workflows",
                )
                has_manifest_slot = "codebase_preparation_manifest" in template.get("artifacts", {})
                self.assertEqual(has_manifest_slot, has_preparation)
                if workflow == "wf_code_review":
                    self.assertEqual(states, code_review_states)
        common = json.loads(
            (root / ".agents/orchestration/runtime-state.common.schema.json").read_text(encoding="utf-8")
        )
        self.assertEqual(common["properties"]["runtime_schema_version"]["const"], 1)

    def test_vp001_all_templates_have_pre_implementation_status_not_started(self) -> None:
        """VP-001: each template must have testing.pre_implementation.status: not_started."""
        root = self.make_fixture()
        for workflow in self.WORKFLOWS:
            with self.subTest(workflow=workflow):
                template = self.load_template(root, workflow)
                pre_impl = template.get("testing", {}).get("pre_implementation", {})
                self.assertEqual(
                    pre_impl.get("status"),
                    "not_started",
                    f"{workflow}: testing.pre_implementation.status must be 'not_started'",
                )
                self.assertIsNone(
                    pre_impl.get("source_state"),
                    f"{workflow}: testing.pre_implementation.source_state must be null",
                )

    def test_vp001_feature_schema_enum_includes_pre_implement_testing(self) -> None:
        """VP-001: wf_feature_development schema enum must include PRE_IMPLEMENT_TESTING."""
        root = self.make_fixture()
        schema_path = (
            root
            / ".agents"
            / "orchestration"
            / "wf_feature_development"
            / "runtime-state.schema.json"
        )
        data = json.loads(schema_path.read_text(encoding="utf-8"))
        props = data["allOf"][1]["properties"]
        enum: list = props.get("current_state", {}).get("enum", [])
        self.assertIn("PRE_IMPLEMENT_TESTING", enum)

    def test_vp001_validator_rejects_schema_missing_pre_implement_testing(self) -> None:
        """VP-001: removing PRE_IMPLEMENT_TESTING from schema enum must fail validation."""
        root = self.make_fixture()
        schema_path = (
            root
            / ".agents"
            / "orchestration"
            / "wf_feature_development"
            / "runtime-state.schema.json"
        )
        data = json.loads(schema_path.read_text(encoding="utf-8"))
        props = data["allOf"][1]["properties"]
        enum: list = props.get("current_state", {}).get("enum", [])
        # Requires PRE_IMPLEMENT_TESTING to be present (assertion fails pre-implementation).
        self.assertIn("PRE_IMPLEMENT_TESTING", enum)
        enum.remove("PRE_IMPLEMENT_TESTING")
        schema_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        self.assert_fails(root, "current_state enum must exactly match state-model states")

    # VP-008: design_budget schema constraints.

    def test_vp008_design_budget_used_minutes_negative_fails_schema(self) -> None:
        """VP-008: testing.design_budget.used_minutes must be >= 0."""
        root = self.make_fixture()
        state = self._base_state()
        state["testing"]["design_budget"] = {
            "estimate_minutes": None,
            "used_minutes": -1,
            "batches_used": 0,
            "expansions": [],
        }
        path = self.persist_state(root, state, "fixture-budget-invalid")
        self.assert_fails(root, "used_minutes", path.relative_to(root))

    def test_vp008_design_budget_expansions_not_array_fails_schema(self) -> None:
        """VP-008: testing.design_budget.expansions must be an array."""
        root = self.make_fixture()
        state = self._base_state()
        state["testing"]["design_budget"] = {
            "estimate_minutes": None,
            "used_minutes": 0,
            "batches_used": 0,
            "expansions": "not-an-array",
        }
        path = self.persist_state(root, state, "fixture-expansions-invalid")
        self.assert_fails(root, "design_budget", path.relative_to(root))

    # VP-009: legacy resume policy and migration.

    def test_vp009a_terminal_legacy_record_without_definition_version_is_valid(self) -> None:
        """VP-009(a): terminal record with no workflow_definition_version must be valid."""
        root = self.make_fixture()
        state = self._base_state()
        state["current_state"] = "COMPLETED"
        state["active_agent"] = "main"
        state["status"] = "completed"
        state["previous_state"] = "CODE_REVIEW"
        # No workflow_definition_version: simulates legacy terminal record.
        path = self.persist_state(root, state, "fixture-terminal-legacy")
        self.assert_passes(root, path.relative_to(root))

    def test_vp009b_nonterminal_legacy_record_without_definition_version_is_blocked(self) -> None:
        """VP-009(b): nonterminal record missing workflow_definition_version must fail."""
        root = self.make_fixture()
        state = self._base_state()
        # current_state = REQUIREMENT_ANALYSIS (nonterminal), no workflow_definition_version.
        path = self.persist_state(root, state, "fixture-nonterminal-no-version")
        self.assert_fails(root, "workflow_definition_version", path.relative_to(root))

    def test_vp009c_nonterminal_record_with_definition_version_2_is_blocked(self) -> None:
        """VP-PREP-03/VP-009(c): unmigrated nonterminal v2 and v3 records must fail."""
        for version in (2, 3):
            with self.subTest(version=version):
                root = self.make_fixture()
                state = self._base_state()
                state["workflow_definition_version"] = version
                path = self.persist_state(root, state, f"fixture-version-{version}")
                self.assert_fails(root, "workflow_definition_version", path.relative_to(root))

    def test_vp009d_migrated_record_validates_and_preserves_fields(self) -> None:
        """VP-009(d): migrated record (version 4, legacy_not_run, null pre slots) must pass.

        Per the user amendment: assert that the migrated fixture record validates, preserves
        approval/history/artifacts, carries testing.pre_implementation.status: legacy_not_run
        with the three pre artifact slots null. Migration procedure is NOT re-implemented here.
        """
        root = self.make_fixture()
        state = self._base_state()
        # Simulate post-migration state: currently at IMPLEMENTATION after PLAN_REVIEW approved.
        state["workflow_definition_version"] = 4
        state["current_state"] = "IMPLEMENTATION"
        state["active_agent"] = "implementer"
        state["previous_state"] = "PLAN_REVIEW"
        state["approval"]["status"] = "approved"
        state["approval"]["approved_scope"] = [".agents/orchestration/ORCHESTRATOR.md"]
        state["approval"]["approved_verification_scope"] = [".agents/tests/test_contract_validators.py"]
        state["history"] = [
            {
                "sequence": 1,
                "from_state": "REQUIREMENT_ANALYSIS",
                "event": "requirements_ready",
                "guard": "goal_scope_and_acceptance_criteria_sufficient",
                "to_state": "CODEBASE_EXPLORATION",
                "at": "2026-10-10T00:01:00Z",
            },
            {
                "sequence": 2,
                "from_state": "CODEBASE_EXPLORATION",
                "event": "design_not_required",
                "guard": "implementation_surfaces_identified",
                "to_state": "PLANNING",
                "at": "2026-10-10T00:02:00Z",
            },
        ]
        # Legacy marker: testing.pre_implementation.status = legacy_not_run.
        state["testing"]["pre_implementation"] = {
            "status": "legacy_not_run",
            "source_state": None,
        }
        # The three pre artifact slots must be null.
        state["artifacts"]["pre_test_execution_plan"] = None
        state["artifacts"]["base_spec_test_manifest"] = None
        state["artifacts"]["pre_test_report"] = None
        path = self.persist_state(root, state, "fixture-migrated")
        # Validate and assert key fields are as expected.
        self.assert_passes(root, path.relative_to(root))
        self.assertEqual(state["workflow_definition_version"], 4)
        self.assertEqual(
            state["testing"]["pre_implementation"]["status"], "legacy_not_run"
        )
        self.assertIsNone(state["artifacts"]["pre_test_execution_plan"])
        self.assertIsNone(state["artifacts"]["base_spec_test_manifest"])
        self.assertIsNone(state["artifacts"]["pre_test_report"])
        self.assertEqual(state["approval"]["status"], "approved")
        self.assertEqual(len(state["history"]), 2)

    def test_vp009e_legacy_not_run_with_non_null_pre_report_is_invalid(self) -> None:
        """VP-009(e): legacy_not_run + non-null pre_test_report must fail."""
        root = self.make_fixture()
        state = self._base_state()
        state["workflow_definition_version"] = 4
        state["current_state"] = "IMPLEMENTATION"
        state["active_agent"] = "implementer"
        state["previous_state"] = "PLAN_REVIEW"
        state["testing"]["pre_implementation"] = {
            "status": "legacy_not_run",
            "source_state": None,
        }
        # Pre artifact slot must be null when legacy_not_run; setting non-null is the violation.
        state["artifacts"]["pre_test_execution_plan"] = None
        state["artifacts"]["base_spec_test_manifest"] = None
        state["artifacts"]["pre_test_report"] = ".agents/orchestration/runtime/fake-pre-test-report.md"
        path = self.persist_state(root, state, "fixture-legacy-not-run-invalid")
        self.assert_fails(
            root,
            "$.artifacts.pre_test_report: testing.pre_implementation.status 'legacy_not_run'",
            path.relative_to(root),
        )

    # CR-004 / VP-009: a migrated record (v4) re-entering PRE through a current route.

    def _migrated_pre_entry_state(self, status: str, source_state: str | None) -> dict:
        """Migrated v4 record sitting in PRE_IMPLEMENT_TESTING after the orchestrator recorded
        the pre_test_execution_plan ahead of dispatch (remediation re-entry)."""
        state = self._base_state()
        state["workflow_definition_version"] = 4
        state["current_state"] = "PRE_IMPLEMENT_TESTING"
        state["active_agent"] = "tester"
        state["previous_state"] = "CODE_REVIEW"
        state["testing"]["pre_implementation"] = {"status": status, "source_state": source_state}
        state["artifacts"]["pre_test_execution_plan"] = (
            ".agents/orchestration/runtime/fixture-pre-test-execution.json"
        )
        state["artifacts"]["base_spec_test_manifest"] = None
        state["artifacts"]["pre_test_report"] = None
        return state

    def test_cr004_migrated_record_reentering_pre_with_not_started_and_plan_validates(self) -> None:
        """CR-004: status not_started + source_state remediation + non-null pre_test_execution_plan is valid."""
        root = self.make_fixture()
        state = self._migrated_pre_entry_state("not_started", "remediation")
        path = self.persist_state(root, state, "fixture-migrated-pre-reentry")
        self.assert_passes(root, path.relative_to(root))

    def test_cr004_legacy_not_run_with_non_null_pre_plan_is_rejected(self) -> None:
        """CR-004: the same record left at legacy_not_run with a non-null pre slot is invalid."""
        root = self.make_fixture()
        state = self._migrated_pre_entry_state("legacy_not_run", None)
        path = self.persist_state(root, state, "fixture-migrated-pre-reentry-legacy")
        self.assert_fails(
            root,
            "$.artifacts.pre_test_execution_plan: testing.pre_implementation.status 'legacy_not_run'",
            path.relative_to(root),
        )


if __name__ == "__main__":
    unittest.main()
