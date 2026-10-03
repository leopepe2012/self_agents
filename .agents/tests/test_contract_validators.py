#!/usr/bin/env python3
"""Regression tests for the repository contract validators."""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / ".agents" / "scripts"

FIXTURE_PATHS = (
    ".agents/agent_instructions",
    ".agents/orchestration",
    ".claude/agents",
    ".claude/hooks/enforce-agent-boundaries.js",
    ".claude/settings.json",
    ".claude/CLAUDE.md",
    ".codex/agents",
    ".codex/AGENTS.md",
    ".omp/agents",
    ".omp/extensions/enforce-agent-boundaries.mjs",
    ".omp/AGENTS.md",
    ".omp/config.yml",
)


class ContractValidatorTests(unittest.TestCase):
    def make_fixture(self) -> Path:
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        root = Path(temp_dir.name)

        for relative in FIXTURE_PATHS:
            source = REPO_ROOT / relative
            target = root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            if source.is_dir():
                shutil.copytree(source, target)
            else:
                shutil.copy2(source, target)

        return root

    def run_validator(self, script_name: str, root: Path) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [
                sys.executable,
                str(SCRIPTS_DIR / script_name),
                "--root",
                str(root),
            ],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )

    def assert_validator_passes(self, script_name: str, root: Path, expected: str) -> None:
        result = self.run_validator(script_name, root)
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, output)
        self.assertIn(expected, output)

    def assert_validator_fails(self, script_name: str, root: Path, expected: str) -> None:
        result = self.run_validator(script_name, root)
        output = result.stdout + result.stderr
        self.assertNotEqual(result.returncode, 0, output)
        self.assertIn(expected, output)

    def replace_once(self, path: Path, old: str, new: str) -> None:
        text = path.read_text(encoding="utf-8")
        self.assertIn(old, text, f"fixture mutation anchor missing in {path}")
        path.write_text(text.replace(old, new, 1), encoding="utf-8")

    def remove_state_section(self, path: Path, state: str) -> None:
        text = path.read_text(encoding="utf-8")
        pattern = re.compile(
            rf"^### `{re.escape(state)}`\n[\s\S]*?(?=^### `|^## Transitions)",
            re.MULTILINE,
        )
        updated, count = pattern.subn("", text, count=1)
        self.assertEqual(count, 1, f"state section {state} not found in {path}")
        path.write_text(updated, encoding="utf-8")

    # Agent contract validator.

    def test_agent_contract_validator_accepts_current_contract_tree(self) -> None:
        root = self.make_fixture()
        self.assert_validator_passes(
            "validate_agent_contracts.py",
            root,
            "Agent contract validation passed",
        )

    def test_agent_contract_validator_rejects_missing_adapter(self) -> None:
        root = self.make_fixture()
        (root / ".codex/agents/thinker.toml").unlink()

        self.assert_validator_fails(
            "validate_agent_contracts.py",
            root,
            ".codex/agents/thinker.toml: missing required file",
        )

    def test_agent_contract_validator_rejects_orphan_adapter(self) -> None:
        root = self.make_fixture()
        orphan = root / ".omp/agents/orphan.md"
        orphan.write_text("---\nname: orphan\n---\n", encoding="utf-8")

        self.assert_validator_fails(
            "validate_agent_contracts.py",
            root,
            "orphan adapters without canonical roles: ['orphan']",
        )

    def test_agent_contract_validator_rejects_missing_playbook(self) -> None:
        root = self.make_fixture()
        playbook = root / ".agents/agent_instructions/review_playbooks/api.md"
        playbook.unlink()

        self.assert_validator_fails(
            "validate_agent_contracts.py",
            root,
            "references missing playbook .agents/agent_instructions/review_playbooks/api.md",
        )

    def test_agent_contract_validator_rejects_orphan_playbook(self) -> None:
        root = self.make_fixture()
        orphan = root / ".agents/agent_instructions/review_playbooks/orphan.md"
        orphan.write_text("# orphan playbook\n", encoding="utf-8")

        self.assert_validator_fails(
            "validate_agent_contracts.py",
            root,
            "playbook is not referenced by any canonical role instruction",
        )

    def test_agent_contract_validator_rejects_read_only_sandbox_drift(self) -> None:
        root = self.make_fixture()
        path = root / ".codex/agents/thinker.toml"
        self.replace_once(
            path,
            'sandbox_mode = "read-only"',
            'sandbox_mode = "workspace-write"',
        )

        self.assert_validator_fails(
            "validate_agent_contracts.py",
            root,
            "sandbox_mode must be 'read-only'",
        )

    def test_agent_contract_validator_rejects_codex_reviewer_write_sandbox(self) -> None:
        root = self.make_fixture()
        path = root / ".codex/agents/code_reviewer.toml"
        self.replace_once(
            path,
            'sandbox_mode = "read-only"',
            'sandbox_mode = "workspace-write"',
        )

        self.assert_validator_fails(
            "validate_agent_contracts.py",
            root,
            "sandbox_mode must be 'read-only'",
        )

    def test_agent_contract_validator_preserves_codex_planner_write_scope(self) -> None:
        root = self.make_fixture()
        path = root / ".codex/agents/planner.toml"
        self.replace_once(
            path,
            'sandbox_mode = "workspace-write"',
            'sandbox_mode = "read-only"',
        )

        self.assert_validator_fails(
            "validate_agent_contracts.py",
            root,
            "sandbox_mode must be 'workspace-write'",
        )

    def test_agent_contract_validator_rejects_omp_return_only_write_tool(self) -> None:
        root = self.make_fixture()
        path = root / ".omp/agents/code_reviewer.md"
        self.replace_once(
            path,
            "  - bash\n  - lsp",
            "  - bash\n  - write\n  - lsp",
        )

        self.assert_validator_fails(
            "validate_agent_contracts.py",
            root,
            "return-only OMP role exposes workspace write tools: ['write']",
        )

    def test_agent_contract_validator_rejects_omp_extension_without_default_factory(self) -> None:
        root = self.make_fixture()
        path = root / ".omp/extensions/enforce-agent-boundaries.mjs"
        self.replace_once(
            path,
            "export default function enforceAgentBoundaries(pi) {",
            "function enforceAgentBoundaries(pi) {",
        )

        self.assert_validator_fails(
            "validate_agent_contracts.py",
            root,
            "OMP boundary extension must default-export a factory function",
        )

    def test_agent_contract_validator_rejects_unwired_omp_boundary_extension(self) -> None:
        root = self.make_fixture()
        path = root / ".omp/config.yml"
        self.replace_once(
            path,
            "./.omp/extensions/enforce-agent-boundaries.mjs",
            "./.omp/extensions/disabled-agent-boundaries.js",
        )

        self.assert_validator_fails(
            "validate_agent_contracts.py",
            root,
            "OMP boundary extension is not wired through project config",
        )

    def test_agent_contract_validator_rejects_read_only_tool_metadata_drift(self) -> None:
        root = self.make_fixture()
        path = root / ".claude/agents/thinker.md"
        self.replace_once(
            path,
            "disallowedTools: Edit, Write, NotebookEdit",
            "disallowedTools: Edit, NotebookEdit",
        )

        self.assert_validator_fails(
            "validate_agent_contracts.py",
            root,
            "read-only role must deny ['Write']",
        )

    def test_agent_contract_validator_rejects_missing_boundary_hook_wiring(self) -> None:
        root = self.make_fixture()
        path = root / ".claude/settings.json"
        self.replace_once(
            path,
            "enforce-agent-boundaries.js",
            "enforce-agent-boundaries-disabled.js",
        )

        self.assert_validator_fails(
            "validate_agent_contracts.py",
            root,
            "read-only boundary hook is not wired under hooks.PreToolUse",
        )

    # Workflow contract validator.

    def test_workflow_contract_validator_accepts_current_contract_tree(self) -> None:
        root = self.make_fixture()
        self.assert_validator_passes(
            "validate_workflow_contracts.py",
            root,
            "Workflow contract validation passed",
        )

    def test_workflow_validator_rejects_missing_reuse_contract_declarations(self) -> None:
        path = ".agents/orchestration/ORCHESTRATOR.md"
        cases = (
            ("freshness_policy", "orchestrator missing reuse/freshness declaration"),
            ("original executed evidence", "orchestrator missing reuse origin declaration"),
            ("Reuse is invalid", "orchestrator missing reuse invalidation declaration"),
        )

        for marker, diagnostic in cases:
            with self.subTest(marker=marker):
                root = self.make_fixture()
                self.replace_once(root / path, marker, "")
                self.assert_validator_fails(
                    "validate_workflow_contracts.py",
                    root,
                    diagnostic,
                )

    def test_workflow_validator_rejects_missing_mapping_and_handoff_declarations(self) -> None:
        cases = (
            (
                ".agents/agent_instructions/planner.md",
                "verification_mapping:",
                2,
                "missing verification mapping declaration",
            ),
            (
                ".agents/orchestration/ORCHESTRATOR.md",
                "verification_handoff:",
                1,
                "orchestrator missing verification handoff declaration",
            ),
        )

        for relative, marker, expected_count, diagnostic in cases:
            with self.subTest(marker=marker):
                root = self.make_fixture()
                path = root / relative
                text = path.read_text(encoding="utf-8")
                self.assertEqual(text.count(marker), expected_count)
                path.write_text(text.replace(marker, "", expected_count), encoding="utf-8")
                self.assert_validator_fails(
                    "validate_workflow_contracts.py",
                    root,
                    diagnostic,
                )

    def test_workflow_validator_rejects_missing_state_section(self) -> None:
        root = self.make_fixture()
        path = root / ".agents/orchestration/wf_code_review/state-model.md"
        self.remove_state_section(path, "EVIDENCE_VERIFICATION")

        self.assert_validator_fails(
            "validate_workflow_contracts.py",
            root,
            "states missing detailed sections: ['EVIDENCE_VERIFICATION']",
        )

    def test_workflow_validator_rejects_allowed_event_transition_drift(self) -> None:
        root = self.make_fixture()
        path = root / ".agents/orchestration/wf_feature_development/state-model.md"
        self.replace_once(
            path,
            "- **Allowed events:** `requirements_ready`, `clarification_needed`, `blocked`, `cancelled`",
            "- **Allowed events:** `requirements_ready`, `clarification_needed`, `blocked`, `cancelled`, `ghost_event`",
        )

        self.assert_validator_fails(
            "validate_workflow_contracts.py",
            root,
            "REQUIREMENT_ANALYSIS: allowed events without transitions: ['ghost_event']",
        )

    def test_workflow_validator_rejects_invalid_transition_target(self) -> None:
        root = self.make_fixture()
        path = root / ".agents/orchestration/wf_code_review/state-model.md"
        self.replace_once(
            path,
            "| `REVIEW_INTAKE` | `review_scope_ready` | `review_target_and_scope_defined` | `DIFF_REVIEW` |",
            "| `REVIEW_INTAKE` | `review_scope_ready` | `review_target_and_scope_defined` | `MISSING_STATE` |",
        )

        self.assert_validator_fails(
            "validate_workflow_contracts.py",
            root,
            "transition target 'MISSING_STATE' is not a declared state",
        )

    def test_workflow_validator_rejects_unreachable_state(self) -> None:
        root = self.make_fixture()
        path = root / ".agents/orchestration/wf_code_review/state-model.md"
        self.replace_once(
            path,
            "| `DIFF_REVIEW` | `uncertain_findings` | `material_findings_require_additional_codebase_evidence` | `EVIDENCE_VERIFICATION` |",
            "| `DIFF_REVIEW` | `uncertain_findings` | `material_findings_require_additional_codebase_evidence` | `DIFF_REVIEW` |",
        )

        self.assert_validator_fails(
            "validate_workflow_contracts.py",
            root,
            "state 'EVIDENCE_VERIFICATION' is unreachable from 'REVIEW_INTAKE'",
        )

    def test_workflow_validator_requires_explicit_user_approval_guard(self) -> None:
        root = self.make_fixture()
        path = root / ".agents/orchestration/wf_feature_development/state-model.md"
        self.replace_once(
            path,
            "`explicit_user_plan_approval_and_production_and_verification_scope_recorded`",
            "`plan_approval_and_production_and_verification_scope_recorded`",
        )

        self.assert_validator_fails(
            "validate_workflow_contracts.py",
            root,
            "PLAN_REVIEW/approved must require explicit user approval in the guard",
        )

    def test_workflow_validator_rejects_implementer_bypassing_testing(self) -> None:
        root = self.make_fixture()
        path = root / ".agents/orchestration/wf_feature_development/state-model.md"
        self.replace_once(
            path,
            "| `IMPLEMENTATION` | `implementation_ready` | `approved_changes_applied_with_required_documentation_complete_and_comment_coverage_assessed_and_compile_evidence_valid` | `TESTING` |",
            "| `IMPLEMENTATION` | `implementation_ready` | `approved_changes_applied_with_required_documentation_complete_and_comment_coverage_assessed_and_compile_evidence_valid` | `CODE_REVIEW` |",
        )

        self.assert_validator_fails(
            "validate_workflow_contracts.py",
            root,
            "implementer-owned IMPLEMENTATION may not transition directly to CODE_REVIEW",
        )

    def test_workflow_validator_rejects_tests_bypassing_reviewer(self) -> None:
        root = self.make_fixture()
        path = root / ".agents/orchestration/wf_feature_development/state-model.md"
        self.replace_once(
            path,
            "| `TESTING` | `tests_passed` | `selected_verification_satisfied_with_valid_evidence_and_test_report_passed` | `CODE_REVIEW` |",
            "| `TESTING` | `tests_passed` | `selected_verification_satisfied_with_valid_evidence_and_test_report_passed` | `COMPLETED` |",
        )

        self.assert_validator_fails(
            "validate_workflow_contracts.py",
            root,
            "TESTING/tests_passed must route to a code_reviewer-owned state",
        )

    def test_workflow_validator_requires_test_execution_plan_artifact(self) -> None:
        root = self.make_fixture()
        path = root / ".agents/orchestration/wf_feature_development/state-model.md"
        self.replace_once(
            path,
            '    "test_execution_plan": null,\n',
            "",
        )

        self.assert_validator_fails(
            "validate_workflow_contracts.py",
            root,
            "workflow with tester states must expose artifacts.test_execution_plan",
        )

    def test_workflow_validator_rejects_malformed_runtime_template(self) -> None:
        root = self.make_fixture()
        path = root / ".agents/orchestration/wf_feature_development/state-model.md"
        self.replace_once(
            path,
            '"status": "running",',
            '"status": "running",,',
        )

        self.assert_validator_fails(
            "validate_workflow_contracts.py",
            root,
            "invalid runtime state template JSON",
        )

    def test_workflow_validator_rejects_inconsistent_runtime_template(self) -> None:
        root = self.make_fixture()
        path = root / ".agents/orchestration/wf_feature_development/state-model.md"
        self.replace_once(
            path,
            '"active_agent": "req_analyzer",',
            '"active_agent": "planner",',
        )

        self.assert_validator_fails(
            "validate_workflow_contracts.py",
            root,
            "runtime active_agent 'planner' != initial-state agent 'req_analyzer'",
        )


if __name__ == "__main__":
    unittest.main()
