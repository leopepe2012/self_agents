#!/usr/bin/env python3
"""Focused regression tests for opt-in planning artifact ID checks."""

from __future__ import annotations

import importlib.util
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / ".agents" / "scripts" / "validate_planning_artifacts.py"
# Match script execution's sibling-module import path for shared validators.
sys.path.insert(0, str(SCRIPT.parent))
spec = importlib.util.spec_from_file_location("validate_planning_artifacts", SCRIPT)
assert spec and spec.loader
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def package() -> dict[str, str]:
    return {
        "spec": "# Scope\n**REQ-001**: Keep a stable response.\n",
        "implementation_plan": "# How it works\n| Change | Target / action / intent | Requirement |\n|---|---|---|\n| CHG-001 | modify adapter for stable response | REQ-001 |\n",
        "tasks": "# Work\n- [ ] **TASK-001**: execute CHG-001 for REQ-001; verify VP-001.\n",
        "verification_plan": "# Checks\nverification_plan:\n  cases:\n    - id: VP-001\n      expected_result: stable response\n",
    }


class PlanningArtifactValidationTests(unittest.TestCase):
    def test_new_package_links_are_valid_without_fixed_headings(self) -> None:
        self.assertEqual(module.validate(package()), [])

    def test_preparation_shape_checked_in_new_package_but_not_legacy(self) -> None:
        files = package()
        files["implementation_plan"] += "\n\x60\x60\x60yaml\npreparation_targets: []\nno_preparation_rationale: >-\n  existing surfaces\n\x60\x60\x60\n"
        errors=module.validate(files)
        self.assertTrue(any("no_preparation_rationale" in e for e in errors),errors)
        self.assertEqual(module.validate(files,profile="legacy"),[])
        files["implementation_plan"]=files["implementation_plan"].replace(">-\n  existing surfaces","Existing surfaces")
        self.assertEqual(module.validate(files),[])

    def test_quick_yaml_change_map_is_valid(self) -> None:
        files = package()
        files["implementation_plan"] = (
            "quick_execution_brief:\n  objective: maintain response\n"
            "  change_map:\n    - id: CHG-001\n      requirement_refs: [REQ-001]\n"
            "      target: response adapter\n      action: modify\n      intent: preserve response\n"
        )
        self.assertEqual(module.validate(files), [])

    def test_missing_requirement_definition_is_rejected(self) -> None:
        files = package()
        files["tasks"] += "- [ ] TASK-002: extra requirement REQ-002.\n"
        errors = module.validate(files)
        self.assertTrue(any("unresolved REQ-002" in e for e in errors), errors)

    def test_unresolved_change_task_and_verification_references(self) -> None:
        files = package()
        files["tasks"] += "- [ ] Implement CHG-002 and verify VP-003.\n"
        files["implementation_plan"] += "See dependent TASK-004 for the review.\n"
        errors = module.validate(files)
        for token in ("CHG-002", "TASK-004", "VP-003"):
            self.assertTrue(any(f"unresolved {token}" in e for e in errors), errors)

    def test_malformed_and_zero_ids_are_rejected(self) -> None:
        files = package()
        files["spec"] += "REQ-1, REQ-000, REQ-0001 and REQ-XYZ are invalid.\n"
        errors = module.validate(files)
        for token in ("REQ-1", "REQ-000", "REQ-0001", "REQ-XYZ"):
            self.assertTrue(any(f"invalid canonical ID {token}" in e for e in errors), errors)

    def test_optional_decision_reference_must_resolve(self) -> None:
        files = package()
        files["tasks"] += "- [ ] Review DEC-001 with the implementer.\n"
        self.assertTrue(any("unresolved DEC-001" in e for e in module.validate(files)))
        files["implementation_plan"] += "\nDEC-001: preserve the existing client behavior.\n"
        self.assertEqual(module.validate(files), [])

    def test_missing_change_or_task_definition_is_rejected(self) -> None:
        files = package()
        files["implementation_plan"] = "No change IDs here; see REQ-001."
        files["tasks"] = "REQ-001 must be addressed."
        errors = module.validate(files)
        for kind in ("CHG", "TASK"):
            self.assertTrue(any(f"missing {kind}-NNN" in e for e in errors), errors)

    def test_no_verification_cases_require_explicit_rationale(self) -> None:
        files = package()
        files["tasks"] = files["tasks"].replace("VP-001", "build-only check")
        files["verification_plan"] = "verification_plan:\n  cases: []\n  zero_obligation_rationale: No behavior changed; static validation only.\n"
        self.assertEqual(module.validate(files), [])
        files["verification_plan"] = files["verification_plan"].replace(
            "No behavior changed; static validation only.", "null"
        )
        self.assertTrue(any("zero_obligation_rationale" in e for e in module.validate(files)))

    def test_legacy_package_does_not_migrate_historical_ids(self) -> None:
        files = package()
        files["spec"] = "# Scope\nR-BOOT-01 is the existing requirement.\n"
        files["implementation_plan"] = "# Legacy plan\nChange needed for R-BOOT-01.\n"
        files["tasks"] = "- [x] T0 for R-BOOT-01 and VP-001.\n"
        self.assertEqual(module.validate(files, profile="legacy"), [])
        self.assertNotEqual(module.validate(files, profile="new"), [])

    def test_historical_repository_package_remains_accepted(self) -> None:
        # Original approved four-file input, retained byte-for-byte as test data.
        # No dependency on the removed development package or network access.
        historical = Path(__file__).parent / "fixtures" / "legacy_planning" / "implementer-bootstrap"
        files = {name: (historical / path).read_text(encoding="utf-8") for name, path in (
            ("spec", "spec.md"),
            ("implementation_plan", "implementation-plan.md"),
            ("tasks", "tasks.md"),
            ("verification_plan", "verification-plan.md"),
        )}
        self.assertEqual(module.validate(files, profile="legacy"), [])

    def test_cli_profiles_are_opt_in(self) -> None:
        files = package()
        with tempfile.TemporaryDirectory() as tmp:
            args = [sys.executable, str(SCRIPT)]
            for name, flag in (("spec", "spec"), ("implementation_plan", "implementation-plan"),
                               ("tasks", "tasks"), ("verification_plan", "verification-plan")):
                path = Path(tmp) / (name + ".md")
                path.write_text(files[name], encoding="utf-8")
                args += ["--" + flag, str(path)]
            run = subprocess.run(args, capture_output=True, text=True, check=False)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            self.assertIn("no semantic readiness assessment", run.stdout)


if __name__ == "__main__":
    unittest.main()
