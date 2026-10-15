"""Spec-first checks for the approved scoped-unittest execution contract."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

from scoped_fixture import SELECTED_FIRST, SELECTED_SECOND, TRAP_THIRD


REPO_ROOT = Path(__file__).resolve().parents[2]
TEST_DIR = REPO_ROOT / ".agents" / "tests"
TEST_SOURCE = ".agents/tests/test_scoped_test_execution.py"
FIXTURE_SOURCE = ".agents/tests/scoped_fixture.py"
FIXTURE_MODULE = "scoped_fixture"
RUNNER = REPO_ROOT / ".agents" / "scripts" / "run_scoped_tests.py"
VALIDATOR = REPO_ROOT / ".agents" / "scripts" / "validate_test_scope_selector.py"
WORKFLOW_ID = "selective-testing-20261015"
WORKFLOW_NAME = "wf_feature_development"
PHASE = "PRE_IMPLEMENT_TESTING"
BASELINE_REF = ".agents/orchestration/runtime/selective-testing-20261015-baseline.json"


class ScopedExecutionBaselineTests(unittest.TestCase):
    """Focused PRE checks that become executable when the approved interfaces exist."""

    def _snapshot(self) -> dict[str, Any]:
        return {
            "ref": BASELINE_REF,
            "files": [
                {
                    "path": TEST_SOURCE,
                    "sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                },
                {
                    "path": FIXTURE_SOURCE,
                    "sha256": hashlib.sha256((TEST_DIR / "scoped_fixture.py").read_bytes()).hexdigest(),
                },
            ],
        }

    def _plan_group(
        self,
        group_id: str,
        case_ids: list[str],
        expected_test_ids: list[str] | None,
    ) -> tuple[Path, Path]:
        temp_dir = tempfile.TemporaryDirectory(dir=TEST_DIR)
        self.addCleanup(temp_dir.cleanup)
        root = Path(temp_dir.name)
        group: dict[str, Any] = {
            "id": group_id,
            "case_ids": case_ids,
            "cwd": ".agents/tests",
            "granularity": "method",
            "test_source": {"module": FIXTURE_MODULE, "file": FIXTURE_SOURCE},
            "input_snapshot": self._snapshot(),
        }
        if expected_test_ids is not None:
            group["expected_test_ids"] = expected_test_ids
        plan = {
            "interface_version": 1,
            "workflow_id": WORKFLOW_ID,
            "workflow_name": WORKFLOW_NAME,
            "phase": PHASE,
            "workspace_root": REPO_ROOT.as_posix(),
            "source_snapshot_ref": BASELINE_REF,
            "groups": [group],
        }
        plan_path = root / "execution-plan.json"
        evidence_path = root / "evidence.json"
        plan_path.write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
        return plan_path, evidence_path

    def _run_runner(
        self, plan_path: Path, group_id: str, evidence_path: Path
    ) -> tuple[subprocess.CompletedProcess[str], Path]:
        if not RUNNER.is_file():
            self.fail(f"planned_missing_contract: approved runner missing at {RUNNER}")
        marker_path = evidence_path.with_suffix(".executed")
        environment = os.environ.copy()
        environment["SCOPED_FIXTURE_MARKER"] = str(marker_path)
        result = subprocess.run(
            [
                sys.executable,
                str(RUNNER),
                "--plan",
                str(plan_path),
                "--group",
                group_id,
                "--output",
                str(evidence_path),
            ],
            cwd=TEST_DIR,
            capture_output=True,
            text=True,
            check=False,
            env=environment,
        )
        return result, marker_path

    def test_runs_only_explicit_methods(self) -> None:
        """VP-01: exact IDs run once and the third fixture method stays untouched."""
        plan_path, evidence_path = self._plan_group(
            "PRE-SEL-001",
            ["R1", "R5", "R7"],
            [SELECTED_FIRST, SELECTED_SECOND],
        )
        result, marker_path = self._run_runner(plan_path, "PRE-SEL-001", evidence_path)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
        self.assertEqual(evidence["expected_test_ids"], [SELECTED_FIRST, SELECTED_SECOND])
        self.assertEqual(evidence["resolved_test_ids"], [SELECTED_FIRST, SELECTED_SECOND])
        self.assertEqual(evidence["executed_test_ids"], [SELECTED_FIRST, SELECTED_SECOND])
        self.assertNotIn(TRAP_THIRD, evidence["executed_test_ids"])
        self.assertEqual(marker_path.read_text(encoding="utf-8").splitlines(), [SELECTED_FIRST, SELECTED_SECOND])

    def test_rejects_missing_explicit_ids_without_file_fallback(self) -> None:
        """VP-02: a file/module hint cannot replace an explicit ID list."""
        plan_path, evidence_path = self._plan_group(
            "PRE-SEL-002",
            ["R2"],
            None,
        )
        result, marker_path = self._run_runner(plan_path, "PRE-SEL-002", evidence_path)
        output = result.stdout + result.stderr
        self.assertNotEqual(result.returncode, 0, output)
        self.assertRegex(output.lower(), r"expected_test_ids|explicit|selection")
        self.assertNotIn("out-of-scope trap method executed", output)
        self.assertFalse(marker_path.exists(), "missing expected_test_ids must fail before test bodies")

    def test_rejects_unknown_method_id_before_running_body(self) -> None:
        """VP-02: an unresolved method ID is rejected before any test body runs."""
        plan_path, evidence_path = self._plan_group(
            "PRE-SEL-003",
            ["R2"],
            [SELECTED_FIRST, f"{FIXTURE_MODULE}.ScopedFixture.test_missing"],
        )
        result, marker_path = self._run_runner(plan_path, "PRE-SEL-003", evidence_path)
        output = result.stdout + result.stderr
        self.assertNotEqual(result.returncode, 0, output)
        self.assertRegex(output.lower(), r"not found|unknown|resolve|selection")
        self.assertNotIn("out-of-scope trap method executed", output)
        self.assertFalse(marker_path.exists(), "unknown method ID must fail before test bodies")

    def test_rejects_mismatched_execution_evidence(self) -> None:
        """VP-05: validator rejects evidence whose executed set differs from its plan."""
        plan_path, evidence_path = self._plan_group(
            "PRE-SEL-004",
            ["R2", "R5", "R7"],
            [SELECTED_FIRST, SELECTED_SECOND],
        )
        evidence_path.write_text(
            json.dumps(
                {
                    "interface_version": 1,
                    "workflow_id": WORKFLOW_ID,
                    "workflow_name": WORKFLOW_NAME,
                    "phase": PHASE,
                    "group_id": "PRE-SEL-004",
                    "case_ids": ["R2", "R5", "R7"],
                    "workspace_root": REPO_ROOT.as_posix(),
                    "test_source": {"module": FIXTURE_MODULE, "file": FIXTURE_SOURCE},
                    "expected_test_ids": [SELECTED_FIRST, SELECTED_SECOND],
                    "resolved_test_ids": [SELECTED_FIRST, SELECTED_SECOND],
                    "executed_test_ids": [SELECTED_FIRST],
                    "outcomes": {SELECTED_FIRST: "passed"},
                    "input_snapshot": self._snapshot(),
                    "exit_code": 1,
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        if not VALIDATOR.is_file():
            self.fail(f"planned_missing_contract: approved validator missing at {VALIDATOR}")
        result = subprocess.run(
            [
                sys.executable,
                str(VALIDATOR),
                "--root",
                str(REPO_ROOT),
                "--execution-plan",
                str(plan_path),
                "--evidence",
                str(evidence_path),
            ],
            cwd=TEST_DIR,
            capture_output=True,
            text=True,
            check=False,
        )
        output = result.stdout + result.stderr
        if result.returncode == 2 and "unrecognized arguments" in output:
            self.fail(
                "planned_missing_contract: validator lacks approved "
                "--execution-plan/--evidence artifact mode"
            )
        self.assertNotEqual(result.returncode, 0, output)
        self.assertRegex(output.lower(), r"mismatch|expected|resolved|executed|evidence")


if __name__ == "__main__":
    unittest.main()
