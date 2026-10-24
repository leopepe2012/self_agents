#!/usr/bin/env python3
"""Regression tests for the impact-aware test-scope selector contract validator."""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / ".agents" / "scripts"

FIXTURE_PATHS = (
    ".agents/agent_instructions/planner.md",
    ".agents/agent_instructions/implementer.md",
    ".agents/agent_instructions/tester.md",
    ".agents/orchestration/contracts/TESTING_CONTRACT.md",
    ".agents/orchestration/contracts/DISPATCH_CONTRACT.md",
    ".agents/orchestration/contracts/TEST_SCOPE_SELECTOR.md",
    ".agents/orchestration/contracts/archived/SEMANTIC_SELECTOR_RESOLVER.md",
    ".agents/orchestration/wf_feature_development/WORKFLOW.md",
    ".agents/orchestration/wf_bug_resolving/WORKFLOW.md",
    ".agents/orchestration/wf_quick_update/WORKFLOW.md",
    ".agents/orchestration/wf_code_review/WORKFLOW.md",
    ".omp/extensions/jev/index.ts",
    ".omp/extensions/jev/README.md",
)


class TestScopeSelectorContractTests(unittest.TestCase):
    def make_fixture(self) -> Path:
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        root = Path(temp_dir.name)

        for relative in FIXTURE_PATHS:
            source = REPO_ROOT / relative
            target = root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)

        return root

    def run_validator(self, root: Path) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [
                sys.executable,
                str(SCRIPTS_DIR / "validate_test_scope_selector.py"),
                "--root",
                str(root),
            ],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )

    def assert_passes(self, root: Path) -> None:
        result = self.run_validator(root)
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, output)
        self.assertIn("Test-scope selector contract validation passed", output)

    def assert_fails(self, root: Path, expected: str) -> None:
        result = self.run_validator(root)
        output = result.stdout + result.stderr
        self.assertNotEqual(result.returncode, 0, output)
        self.assertIn(expected, output)

    def replace_once(self, root: Path, relative: str, old: str, new: str) -> None:
        path = root / relative
        content = path.read_text(encoding="utf-8")
        self.assertIn(old, content, f"fixture mutation anchor missing in {relative}")
        path.write_text(content.replace(old, new, 1), encoding="utf-8")

    def replace_all(self, root: Path, relative: str, old: str, new: str) -> None:
        path = root / relative
        content = path.read_text(encoding="utf-8")
        self.assertIn(old, content, f"fixture mutation anchor missing in {relative}")
        path.write_text(content.replace(old, new), encoding="utf-8")

    def test_accepts_current_selector_contract_tree(self) -> None:
        self.assert_passes(self.make_fixture())

    def test_rejects_missing_canonical_dispatch_contract(self) -> None:
        root = self.make_fixture()
        (root / ".agents/orchestration/contracts/DISPATCH_CONTRACT.md").unlink()
        self.assert_fails(root, "dispatch contract must carry the complete current test execution plan")

    def test_rejects_workflow_without_shared_selector_reference(self) -> None:
        root = self.make_fixture()
        self.replace_once(
            root,
            ".agents/orchestration/wf_quick_update/WORKFLOW.md",
            "[`TEST_SCOPE_SELECTOR.md`](../contracts/TEST_SCOPE_SELECTOR.md)",
            "`TEST_SCOPE_SELECTOR.md`",
        )
        self.assert_fails(root, "workflow must reference the shared test-scope selector contract")

    def test_rejects_shadow_rollout_drift(self) -> None:
        root = self.make_fixture()
        self.replace_all(
            root,
            ".agents/orchestration/contracts/archived/SEMANTIC_SELECTOR_RESOLVER.md",
            "The initial operational mode is `disabled`.",
            "The initial operational mode is `shadow`.",
        )
        self.assert_fails(root, "archived resolver must keep disabled as the initial semantic-selector mode")

    def test_rejects_shadow_without_calibration_guard(self) -> None:
        root = self.make_fixture()
        self.replace_once(
            root,
            ".agents/orchestration/wf_feature_development/WORKFLOW.md",
            "shadow only for a recorded calibration objective",
            "shadow only for a calibration objective",
        )
        self.assert_fails(root, "workflow must limit shadow to recorded calibration")

    def test_rejects_missing_decision_provenance(self) -> None:
        root = self.make_fixture()
        self.replace_once(
            root,
            ".agents/orchestration/contracts/TESTING_CONTRACT.md",
            "selection_source:",
            "selection_origin:",
        )
        self.assert_fails(root, "test execution decisions must expose selection provenance")

    def test_rejects_missing_implementer_impact_evidence_field(self) -> None:
        root = self.make_fixture()
        self.replace_once(
            root,
            ".agents/agent_instructions/implementer.md",
            "verification_relevant_gaps:",
            "verification_gaps:",
        )
        self.assert_fails(root, "implementer impact_handoff missing verification_relevant_gaps")

    def test_rejects_tester_semantic_resolver_ownership_drift(self) -> None:
        root = self.make_fixture()
        path = root / ".agents/agent_instructions/tester.md"
        content = path.read_text(encoding="utf-8")
        # Anchor on the frozen post-TESTING selector-trace sentence; the PRE-profile sentence
        # ("Do not call Jev or another semantic resolver.") must not satisfy the check alone.
        marker = "Do not call Jev or another semantic resolver, reinterpret its probability/outcome"
        self.assertEqual(content.count(marker), 1, "frozen post-TESTING anchor must be unique")
        self.replace_once(
            root,
            ".agents/agent_instructions/tester.md",
            marker,
            "Call Jev when semantic evidence is unclear",
        )
        self.assert_fails(root, "tester must not invoke semantic resolver independently")

    def test_rejects_missing_jev_batch_registration(self) -> None:
        root = self.make_fixture()
        self.replace_once(
            root,
            ".omp/extensions/jev/index.ts",
            'name: "jev_judge_batch"',
            'name: "jev_batch_disabled"',
        )
        self.assert_fails(root, "jev_judge_batch tool must be registered")

    def test_rejects_batch_network_before_validation(self) -> None:
        root = self.make_fixture()
        path = root / ".omp/extensions/jev/index.ts"
        content = path.read_text(encoding="utf-8")
        batch = content.find('name: "jev_judge_batch"')
        parse = content.find("batchParameterSchema.parse(params)", batch)
        client = content.find("getClient().systemOne", batch)
        self.assertGreaterEqual(batch, 0)
        self.assertGreater(parse, batch)
        self.assertGreater(client, parse)
        mutated = content[:parse] + content[parse:client].replace(
            "batchParameterSchema.parse(params)",
            "params",
            1,
        ) + content[client:]
        path.write_text(mutated, encoding="utf-8")
        self.assert_fails(root, "batch validation/build must precede TypeSafe client/network invocation")

    def test_rejects_missing_shadow_telemetry_contract(self) -> None:
        root = self.make_fixture()
        self.replace_all(
            root,
            ".agents/orchestration/contracts/archived/SEMANTIC_SELECTOR_RESOLVER.md",
            "Shadow Calibration Telemetry",
            "Calibration Notes",
        )
        self.assert_fails(root, "missing shadow calibration telemetry contract")

    def test_active_selector_is_free_of_resolver_pins(self) -> None:
        """The active selector doc must not carry resolver vocabulary.

        The resolver markers are pinned to the archived contract only; this proves
        the split keeps the active deterministic selector independent of Jev.
        """
        root = self.make_fixture()
        content = (
            root / ".agents/orchestration/contracts/TEST_SCOPE_SELECTOR.md"
        ).read_text(encoding="utf-8")
        for marker in (
            "strong_impact",
            "narrowing_eligible",
            "unexpectedly_broad",
            "Shadow Calibration Telemetry",
        ):
            self.assertNotIn(marker, content)
        self.assert_passes(root)

    def test_rejects_resolver_marker_drift_in_archive(self) -> None:
        root = self.make_fixture()
        self.replace_all(
            root,
            ".agents/orchestration/contracts/archived/SEMANTIC_SELECTOR_RESOLVER.md",
            "strong_impact",
            "redacted",
        )
        self.assert_fails(root, "missing normalized semantic outcomes")

    # VP-007: pre-phase selector exclusion and freshness markers.

    def test_rejects_missing_vp007_selector_markers(self) -> None:
        """VP-007: removing any pre-phase selector marker from TEST_SCOPE_SELECTOR.md fails."""
        cases = [
            (
                "Pre-implementation phase is outside this selector",
                "missing pre-phase selector exclusion",
            ),
            (
                "Jev is not invoked in `PRE_IMPLEMENT_TESTING`",
                "missing no-Jev-in-PRE declaration",
            ),
            (
                "the first post-implementation cycle fresh-runs every direct base obligation",
                "missing initial post-cycle fresh-run rule for direct base obligations",
            ),
            (
                "pre-implementation evidence is not reusable by `TESTING`",
                "missing pre-evidence non-reuse rule",
            ),
            (
                "`implementation_feedback` is not reusable",
                "missing implementation_feedback non-reuse rule",
            ),
            (
                "rerun the check that exposed the repaired defect",
                "missing detecting-check rerun rule",
            ),
            (
                "Always rebuild impact assessment from the **current remediation delta**",
                "missing remediation-delta selection rule",
            ),
        ]
        for marker, expected_msg in cases:
            with self.subTest(marker=marker):
                root = self.make_fixture()
                self.replace_once(
                    root,
                    ".agents/orchestration/contracts/TEST_SCOPE_SELECTOR.md",
                    marker,
                    "",
                )
                self.assert_fails(root, expected_msg)



if __name__ == "__main__":
    unittest.main()
