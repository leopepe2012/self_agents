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


class RuntimeStateSchemaTests(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
