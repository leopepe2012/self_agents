"""Focused post-implementation checks for scoped evidence semantics."""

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


REPO_ROOT = Path(__file__).resolve().parents[2]
TEST_DIR = REPO_ROOT / ".agents" / "tests"
RUNNER = REPO_ROOT / ".agents" / "scripts" / "run_scoped_tests.py"
VALIDATOR = REPO_ROOT / ".agents" / "scripts" / "validate_test_scope_selector.py"
WORKFLOW_ID = "selective-testing-20261015"
WORKFLOW_NAME = "wf_feature_development"
SNAPSHOT_REF = ".agents/orchestration/runtime/selective-testing-20261015-implementation-baseline.json"
SCOPED_MODULE = "scoped_fixture"
SCOPED_SOURCE = ".agents/tests/scoped_fixture.py"
OUTCOME_MODULE = "scoped_outcome_fixture"
OUTCOME_SOURCE = ".agents/tests/scoped_outcome_fixture.py"


class ScopedExecutionPostTests(unittest.TestCase):
    def _snapshot(self, paths: list[str]) -> dict[str, Any]:
        return {
            "ref": SNAPSHOT_REF,
            "files": [
                {"path": path, "sha256": hashlib.sha256((REPO_ROOT / path).read_bytes()).hexdigest()}
                for path in paths
            ],
        }

    def _plan(
        self,
        group_id: str,
        phase: str,
        module: str,
        source: str,
        expected: list[str],
        snapshot_paths: list[str],
        case_ids: list[str] | None = None,
    ) -> tuple[Path, Path]:
        temp_dir = tempfile.TemporaryDirectory(dir=TEST_DIR)
        self.addCleanup(temp_dir.cleanup)
        root = Path(temp_dir.name)
        plan = {
            "interface_version": 1,
            "workflow_id": WORKFLOW_ID,
            "workflow_name": WORKFLOW_NAME,
            "phase": phase,
            "workspace_root": REPO_ROOT.as_posix(),
            "source_snapshot_ref": SNAPSHOT_REF,
            "groups": [
                {
                    "id": group_id,
                    "case_ids": case_ids or ["VP-05"],
                    "cwd": Path(source).parent.as_posix(),
                    "granularity": "method",
                    "test_source": {"module": module, "file": source},
                    "expected_test_ids": expected,
                    "input_snapshot": self._snapshot(snapshot_paths),
                }
            ],
        }
        plan_path = root / "execution-plan.json"
        evidence_path = root / "evidence.json"
        plan_path.write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
        return plan_path, evidence_path

    def _run_runner(
        self,
        plan_path: Path,
        group_id: str,
        evidence_path: Path,
        environment: dict[str, str] | None = None,
    ) -> subprocess.CompletedProcess[str]:
        env = os.environ.copy()
        if environment:
            env.update(environment)
        return subprocess.run(
            [sys.executable, str(RUNNER), "--plan", str(plan_path), "--group", group_id, "--output", str(evidence_path)],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=False,
            env=env,
        )

    def _validate(self, plan_path: Path, evidence_path: Path) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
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
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_accepts_green_testing_evidence(self) -> None:
        """VP-05: a valid POST group is accepted by the artifact validator."""
        selected = [
            f"{SCOPED_MODULE}.ScopedFixture.test_selected_first",
            f"{SCOPED_MODULE}.ScopedFixture.test_selected_second",
        ]
        plan_path, evidence_path = self._plan(
            "POST-GREEN-001",
            "TESTING",
            SCOPED_MODULE,
            SCOPED_SOURCE,
            selected,
            [SCOPED_SOURCE, ".agents/tests/test_scoped_test_execution.py", ".agents/scripts/run_scoped_tests.py", ".agents/scripts/validate_test_scope_selector.py"],
            ["VP-01", "VP-05"],
        )
        result = self._run_runner(plan_path, "POST-GREEN-001", evidence_path)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
        self.assertEqual(evidence["outcomes"], {test_id: "passed" for test_id in selected})
        self.assertTrue(evidence["snapshot_match"])
        validation = self._validate(plan_path, evidence_path)
        self.assertEqual(validation.returncode, 0, validation.stdout + validation.stderr)

    def test_pre_distinguishes_assertion_and_runtime_outcomes(self) -> None:
        """PRE accepts assertion mismatch red but rejects runtime and subTest errors."""
        common = [OUTCOME_SOURCE, ".agents/scripts/run_scoped_tests.py", ".agents/scripts/validate_test_scope_selector.py"]
        cases = [
            ("test_assertion_failure", "failed", True),
            ("test_subtest_assertion_failure", "failed", True),
            ("test_runtime_error", "error", False),
            ("test_subtest_runtime_error", "error", False),
        ]
        for method, outcome, validator_passes in cases:
            test_id = f"{OUTCOME_MODULE}.OutcomeFixture.{method}"
            plan_path, evidence_path = self._plan(
                f"PRE-OUTCOME-{method}",
                "PRE_IMPLEMENT_TESTING",
                OUTCOME_MODULE,
                OUTCOME_SOURCE,
                [test_id],
                common,
                ["VP-05"],
            )
            result = self._run_runner(plan_path, f"PRE-OUTCOME-{method}", evidence_path)
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
            self.assertEqual(evidence["outcomes"], {test_id: outcome})
            if validator_passes:
                self.assertEqual(evidence["pre_classification"], "expected_red")
                self.assertEqual(evidence["expected_red_reason"], "behavioral_mismatch")
            else:
                self.assertNotIn("pre_classification", evidence)
            validation = self._validate(plan_path, evidence_path)
            if validator_passes:
                self.assertEqual(validation.returncode, 0, validation.stdout + validation.stderr)
            else:
                self.assertNotEqual(validation.returncode, 0, validation.stdout + validation.stderr)
                self.assertIn("error", (validation.stdout + validation.stderr).lower())

    def test_pre_runtime_error_survives_cleanup_assertion(self) -> None:
        """CR-001: cleanup assertion must not downgrade a runtime body error."""
        test_id = (
            f"{OUTCOME_MODULE}.RuntimeThenCleanupAssertionFixture."
            "test_runtime_error_before_cleanup_assertion"
        )
        plan_path, evidence_path = self._plan(
            "PRE-CR001-CLEANUP-001",
            "PRE_IMPLEMENT_TESTING",
            OUTCOME_MODULE,
            OUTCOME_SOURCE,
            [test_id],
            [OUTCOME_SOURCE, ".agents/scripts/run_scoped_tests.py", ".agents/scripts/validate_test_scope_selector.py"],
            ["CR-001", "VP-05"],
        )
        result = self._run_runner(plan_path, "PRE-CR001-CLEANUP-001", evidence_path)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
        self.assertEqual(evidence["outcomes"], {test_id: "error"})
        self.assertNotIn("pre_classification", evidence)
        validation = self._validate(plan_path, evidence_path)
        self.assertNotEqual(validation.returncode, 0, validation.stdout + validation.stderr)
        self.assertIn("error", (validation.stdout + validation.stderr).lower())

    def test_rejects_incomplete_post_snapshot_evidence(self) -> None:
        """CR-002: adopted evidence needs a complete successful post snapshot."""
        selected = f"{SCOPED_MODULE}.ScopedFixture.test_selected_first"
        plan_path, evidence_path = self._plan(
            "POST-CR002-SNAPSHOT-001",
            "TESTING",
            SCOPED_MODULE,
            SCOPED_SOURCE,
            [selected],
            [SCOPED_SOURCE, ".agents/scripts/run_scoped_tests.py", ".agents/scripts/validate_test_scope_selector.py"],
            ["CR-002", "VP-05"],
        )
        result = self._run_runner(plan_path, "POST-CR002-SNAPSHOT-001", evidence_path)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        baseline = json.loads(evidence_path.read_text(encoding="utf-8"))
        variants = {
            "missing-post-input-snapshot": lambda evidence: evidence.pop("post_input_snapshot"),
            "missing-snapshot-match": lambda evidence: evidence.pop("snapshot_match"),
            "explicit-snapshot-error": lambda evidence: (
                evidence.update({"snapshot_match": False, "snapshot_error": "controlled stale snapshot"})
            ),
        }
        accepted_variants = []
        for suffix, mutate in variants.items():
            variant_path = evidence_path.with_name(f"{suffix}.json")
            variant = json.loads(json.dumps(baseline))
            mutate(variant)
            variant_path.write_text(json.dumps(variant, indent=2) + "\n", encoding="utf-8")
            validation = self._validate(plan_path, variant_path)
            output = validation.stdout + validation.stderr
            if validation.returncode == 0:
                accepted_variants.append(suffix)
            else:
                self.assertRegex(output.lower(), r"snapshot|post_input_snapshot|missing|required")
        self.assertEqual(accepted_variants, [], "validator accepted incomplete variants: " + ", ".join(accepted_variants))

    def test_distinguishes_legacy_static_and_adopted_scoped_validation(self) -> None:
        """VP-09: legacy no-arg static validation is not adopted evidence validation."""
        legacy = subprocess.run(
            [sys.executable, str(VALIDATOR)],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(legacy.returncode, 0, legacy.stdout + legacy.stderr)

        selected = f"{SCOPED_MODULE}.ScopedFixture.test_selected_first"
        plan_path, evidence_path = self._plan(
            "VP09-ADOPTED-GAP-001",
            "TESTING",
            SCOPED_MODULE,
            SCOPED_SOURCE,
            [selected],
            [SCOPED_SOURCE, ".agents/scripts/run_scoped_tests.py", ".agents/scripts/validate_test_scope_selector.py"],
            ["GAP-VP09", "VP-09"],
        )
        adopted_variants = []
        explicit_only = subprocess.run(
            [sys.executable, str(VALIDATOR), "--root", str(REPO_ROOT), "--execution-plan", str(plan_path)],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        adopted_variants.append(("explicit-plan-without-evidence", explicit_only))

        missing_evidence = evidence_path.with_name("adopted-missing-evidence.json")
        missing_file = subprocess.run(
            [
                sys.executable,
                str(VALIDATOR),
                "--root",
                str(REPO_ROOT),
                "--execution-plan",
                str(plan_path),
                "--evidence",
                str(missing_evidence),
            ],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        adopted_variants.append(("adopted-missing-evidence-file", missing_file))

        malformed_evidence = evidence_path.with_name("adopted-empty-evidence.json")
        malformed_evidence.write_text("{}\n", encoding="utf-8")
        malformed = subprocess.run(
            [
                sys.executable,
                str(VALIDATOR),
                "--root",
                str(REPO_ROOT),
                "--execution-plan",
                str(plan_path),
                "--evidence",
                str(malformed_evidence),
            ],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        adopted_variants.append(("adopted-empty-evidence-object", malformed))

        for label, result in adopted_variants:
            output = result.stdout + result.stderr
            self.assertNotEqual(result.returncode, 0, f"{label}: {output}")
            self.assertRegex(output.lower(), r"execution-plan|evidence|missing|required|read")

    def test_rejects_duplicate_and_skipped_scope(self) -> None:
        """VP-02/VP-05: duplicate IDs fail before bodies and skips fail POST acceptance."""
        selected = f"{SCOPED_MODULE}.ScopedFixture.test_selected_first"
        plan_path, evidence_path = self._plan(
            "POST-DUPLICATE-001",
            "TESTING",
            SCOPED_MODULE,
            SCOPED_SOURCE,
            [selected, selected],
            [SCOPED_SOURCE, ".agents/tests/test_scoped_test_execution.py", ".agents/scripts/run_scoped_tests.py"],
            ["VP-02"],
        )
        marker = evidence_path.with_suffix(".marker")
        duplicate = self._run_runner(
            plan_path,
            "POST-DUPLICATE-001",
            evidence_path,
            {"SCOPED_FIXTURE_MARKER": str(marker)},
        )
        self.assertNotEqual(duplicate.returncode, 0, duplicate.stdout + duplicate.stderr)
        self.assertFalse(marker.exists())

        skipped_id = f"{OUTCOME_MODULE}.OutcomeFixture.test_skipped"
        skip_plan, skip_evidence = self._plan(
            "POST-SKIPPED-001",
            "TESTING",
            OUTCOME_MODULE,
            OUTCOME_SOURCE,
            [skipped_id],
            [OUTCOME_SOURCE, ".agents/scripts/run_scoped_tests.py", ".agents/scripts/validate_test_scope_selector.py"],
            ["VP-05"],
        )
        skipped = self._run_runner(skip_plan, "POST-SKIPPED-001", skip_evidence)
        self.assertEqual(skipped.returncode, 1, skipped.stdout + skipped.stderr)
        evidence = json.loads(skip_evidence.read_text(encoding="utf-8"))
        self.assertEqual(evidence["outcomes"], {skipped_id: "skipped"})
        validation = self._validate(skip_plan, skip_evidence)
        self.assertNotEqual(validation.returncode, 0, validation.stdout + validation.stderr)


if __name__ == "__main__":
    unittest.main()
