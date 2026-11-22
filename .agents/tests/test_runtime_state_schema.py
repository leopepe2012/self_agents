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

    HUB_WORKFLOW_ID = "fixture-wf_feature_development"

    @classmethod
    def hub_record(cls, record_id: str = "exp_001", question_id: str = "q_paths", **changes) -> dict:
        """A valid DEC-001 explorer-evidence/v1 record; a None change deletes that field."""
        record = {
            "context_hub": "explorer-evidence/v1", "record_id": record_id, "workflow_id": cls.HUB_WORKFLOW_ID,
            "producer_role": "explorer",
            "dispatch": {"token": record_id, "question_id": question_id, "origin": "root",
                         "state": "CODEBASE_EXPLORATION"},
            "handoff_ref": f".agents/orchestration/runtime/{cls.HUB_WORKFLOW_ID}-evidence/handoffs/{record_id}.md",
            "handoff_sha256": "a" * 64, "head_commit": "b" * 40,
            "cited_sources": [{"path": "src/a.py", "sha256": "c" * 64}],
            "accepted_by": "orchestrator", "supersedes": [], "producer_gaps": [],
        }
        record.update(changes)
        return {key: value for key, value in record.items() if value is not None}

    def test_vp002_hub_records_and_legacy_markers_validate_together_without_schema_bump(self) -> None:
        root = self.make_fixture()
        entries = [
            "legacy text", {"agent": "x", "ref": "y"}, {"context_hub": "old-value", "note": "legacy"},
            self.index_entry(), self.hub_record(),
            self.hub_record("exp_002", cited_sources=[], producer_gaps=["multi\nline | gap \u00e9"],
                            head_commit="d" * 64, unknown_authority_key={"approved": True}),
            self.hub_record("exp_003", question_id="q_paths", supersedes=["exp_001", "exp_002"]),
            self.hub_record("exp_004", question_id="q_other"),
        ]
        path = self.agent_outputs_state(root, entries)
        self.assertEqual(json.loads((root / path).read_text(encoding="utf-8"))["runtime_schema_version"], 1)
        self.assert_passes(root, path)

    def test_vp002_hub_shape_ignores_live_source_freshness(self) -> None:
        root = self.make_fixture()
        # Cited path does not exist in the fixture workspace; shape validation must not read or require it.
        record = self.hub_record(cited_sources=[{"path": "vanished/file.py", "sha256": "e" * 64}])
        self.assert_passes(root, self.agent_outputs_state(root, [record]))

    def test_vp002_exact_marker_hub_records_reject_invalid_shape_and_relations(self) -> None:
        h = self.hub_record
        wf = self.HUB_WORKFLOW_ID
        cases = {
            "wrong type record_id": [h(record_id=7)],
            "unsafe record_id": [h("bad id!")],
            "overlong record_id": [h("x" * 81)],
            "wrong type dispatch": [h(dispatch=["exp_001"])],
            "empty question_id": [h(dispatch={"token": "exp_001", "question_id": "", "origin": "root",
                                              "state": "CODEBASE_EXPLORATION"})],
            "empty dispatch state": [h(dispatch={"token": "exp_001", "question_id": "q", "origin": "root",
                                                 "state": ""})],
            "nested origin": [h(dispatch={"token": "exp_001", "question_id": "q", "origin": "nested",
                                          "state": "CODEBASE_EXPLORATION"})],
            "dispatch token differs from record_id": [h(dispatch={"token": "exp_999", "question_id": "q",
                                                                  "origin": "root",
                                                                  "state": "CODEBASE_EXPLORATION"})],
            "wrong producer_role": [h(producer_role="planner")],
            "wrong accepted_by": [h(accepted_by="main")],
            "workflow_id differs from enclosing state": [h(workflow_id="other-workflow")],
            "unsafe workflow_id": [h(workflow_id="a/b")],
            "short handoff hash": [h(handoff_sha256="a" * 63)],
            "uppercase handoff hash": [h(handoff_sha256="A" * 64)],
            "non-hex handoff hash": [h(handoff_sha256="g" * 64)],
            "short head": [h(head_commit="b" * 39)],
            "uppercase head": [h(head_commit="B" * 40)],
            "non-hex head": [h(head_commit="z" * 40)],
            "absolute handoff_ref": [h(handoff_ref="/abs/exp_001.md")],
            "traversal handoff_ref": [h(handoff_ref=f"../{wf}-evidence/handoffs/exp_001.md")],
            "backslash handoff_ref": [h(handoff_ref=f".agents\\orchestration\\runtime\\{wf}-evidence\\handoffs\\exp_001.md")],
            "handoff_ref for another record": [h(handoff_ref=f".agents/orchestration/runtime/{wf}-evidence/handoffs/exp_009.md")],
            "handoff_ref outside workflow evidence": [h(handoff_ref="docs/exp_001.md")],
            "cited_sources not a list": [h(cited_sources={"path": "a", "sha256": "c" * 64})],
            "cited source not an object": [h(cited_sources=["src/a.py"])],
            "cited source uppercase digest": [h(cited_sources=[{"path": "src/a.py", "sha256": "C" * 64}])],
            "absolute cited path": [h(cited_sources=[{"path": "/etc/passwd", "sha256": "c" * 64}])],
            "drive cited path": [h(cited_sources=[{"path": "C:/x.py", "sha256": "c" * 64}])],
            "uri cited path": [h(cited_sources=[{"path": "file://x.py", "sha256": "c" * 64}])],
            "backslash cited path": [h(cited_sources=[{"path": "src\\a.py", "sha256": "c" * 64}])],
            "traversal cited path": [h(cited_sources=[{"path": "src/../a.py", "sha256": "c" * 64}])],
            "dot cited path": [h(cited_sources=[{"path": "./a.py", "sha256": "c" * 64}])],
            "duplicate cited source path": [h(cited_sources=[{"path": "src/a.py", "sha256": "c" * 64},
                                                             {"path": "src/a.py", "sha256": "d" * 64}])],
            "producer_gaps not a list": [h(producer_gaps="gap")],
            "producer_gaps with non-string": [h(producer_gaps=[1])],
            "supersedes not a list": [h("exp_002", supersedes="exp_001")],
            "supersedes itself": [h(supersedes=["exp_001"])],
            "supersedes unknown record": [h(supersedes=["exp_404"])],
            "supersedes later record (forward reference)": [h("exp_001", supersedes=["exp_002"]), h("exp_002")],
            "supersedes a different question": [h("exp_001", question_id="q_a"),
                                                h("exp_002", question_id="q_b", supersedes=["exp_001"])],
            "duplicate record_id": [h(), h()],
        }
        for field in ("record_id", "workflow_id", "producer_role", "dispatch", "handoff_ref", "handoff_sha256",
                      "head_commit", "cited_sources", "accepted_by", "supersedes", "producer_gaps"):
            cases[f"missing {field}"] = [h(**{field: None})]
        for name, entries in cases.items():
            with self.subTest(case=name):
                root = self.make_fixture()
                self.assert_fails(root, "agent_outputs", self.agent_outputs_state(root, entries))

    def test_vp002_result_contract_key_takes_precedence_over_hub_marker(self) -> None:
        # Valid result index entry carrying malformed Hub fields still follows existing result validation.
        root = self.make_fixture()
        dual = self.index_entry(context_hub="explorer-evidence/v1", record_id=7, handoff_sha256="bad")
        self.assert_passes(root, self.agent_outputs_state(root, [dual]))
        # Invalid result marker or missing result_ref still fails even when the Hub fields are well formed.
        for name, change in (("wrong marker", {"result_contract": "result-contract/v0"}),
                             ("missing result_ref", {"result_ref": None})):
            with self.subTest(case=name):
                root = self.make_fixture()
                entry = {**self.hub_record(), **self.index_entry(**change)}
                self.assert_fails(root, "agent_outputs", self.agent_outputs_state(root, [entry]))

    def test_vp002_nonmatching_marker_values_stay_legacy_unchecked(self) -> None:
        root = self.make_fixture()
        entries = [{"context_hub": value, "record_id": 7, "handoff_sha256": "bad"}
                   for value in ("old-value", "explorer-evidence/v0", "Explorer-Evidence/v1", "", None, 1)]
        self.assert_passes(root, self.agent_outputs_state(root, entries))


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

    def test_vp001_all_templates_have_workflow_definition_version_5(self) -> None:
        """VP-013: each template declares workflow_definition_version: 5 and each header schema_version: 5."""
        root = self.make_fixture()
        for workflow in self.WORKFLOWS:
            with self.subTest(workflow=workflow):
                template = self.load_template(root, workflow)
                self.assertEqual(
                    template.get("workflow_definition_version"),
                    5,
                    f"{workflow}: template must have workflow_definition_version: 5",
                )
                state_model = (
                    root / ".agents" / "orchestration" / workflow / "state-model.md"
                ).read_text(encoding="utf-8")
                self.assertIn("`schema_version: 5`", state_model.splitlines()[2], f"{workflow}: header must be schema_version: 5")

    def test_preparation_schema_and_all_workflow_v4_migration(self) -> None:
        """VP-013: version 5 is global; preparation topology is limited to three workflows."""
        root = self.make_fixture()
        code_review_states = {
            "REVIEW_INTAKE", "CLARIFICATION_REQUIRED", "DIFF_REVIEW", "EVIDENCE_VERIFICATION",
            "REVIEW_TRIAGE", "REMEDIATION_PLANNING", "REMEDIATION_APPROVAL", "PRE_IMPLEMENT_TESTING",
            "REMEDIATION", "TESTING", "RE_REVIEW", "BLOCKED", "COMPLETED", "DEFERRED", "CANCELLED",
        }
        for workflow in self.WORKFLOWS:
            with self.subTest(workflow=workflow):
                template = self.load_template(root, workflow)
                self.assertEqual(template.get("workflow_definition_version"), 5)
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

    def test_vp013_terminal_record_with_definition_version_4_is_valid(self) -> None:
        """VP-013: a terminal record that still carries the retired version 4 stays readable."""
        root = self.make_fixture()
        state = self._base_state()
        state["current_state"] = "COMPLETED"
        state["active_agent"] = "main"
        state["status"] = "completed"
        state["previous_state"] = "CODE_REVIEW"
        state["workflow_definition_version"] = 4
        path = self.persist_state(root, state, "fixture-terminal-version-4")
        self.assert_passes(root, path.relative_to(root))

    def test_vp009c_nonterminal_record_with_definition_version_2_is_blocked(self) -> None:
        """VP-PREP-03/VP-009(c)/VP-013: unmigrated nonterminal v2, v3 and v4 records must fail."""
        for version in (2, 3, 4):
            with self.subTest(version=version):
                root = self.make_fixture()
                state = self._base_state()
                state["workflow_definition_version"] = version
                path = self.persist_state(root, state, f"fixture-version-{version}")
                self.assert_fails(root, "workflow_definition_version", path.relative_to(root))

    def test_vp009d_migrated_record_validates_and_preserves_fields(self) -> None:
        """VP-009(d): migrated record (version 5, legacy_not_run, null pre slots) must pass.

        Per the user amendment: assert that the migrated fixture record validates, preserves
        approval/history/artifacts, carries testing.pre_implementation.status: legacy_not_run
        with the three pre artifact slots null. Migration procedure is NOT re-implemented here.
        """
        root = self.make_fixture()
        state = self._base_state()
        # Simulate post-migration state: currently at IMPLEMENTATION after PLAN_REVIEW approved.
        state["workflow_definition_version"] = 5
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
        self.assertEqual(state["workflow_definition_version"], 5)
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
        state["workflow_definition_version"] = 5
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
        state["workflow_definition_version"] = 5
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
