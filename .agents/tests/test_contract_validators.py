#!/usr/bin/env python3
"""Regression tests for the repository contract validators."""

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
SCRIPTS_DIR = REPO_ROOT / ".agents" / "scripts"

FIXTURE_PATHS = (
    ".agents/agent_instructions",
    ".agents/orchestration",
    ".claude/agents",
    ".claude/hooks/block-recursive-agent.js",
    ".claude/hooks/enforce-agent-boundaries.js",
    ".claude/settings.json",
    ".claude/CLAUDE.md",
    ".codex/agents",
    ".codex/AGENTS.md",
    ".codex/hooks.json",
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

    def test_testing_efficiency_validator_mutations(self) -> None:
        """VP-013: each new structural or marker violation is rejected."""
        markers = {
            ".agents/orchestration/ORCHESTRATOR.md": [
                'A contract already read in full in the current orchestrator session and byte-identical since that read satisfies "read before action"',
                "A new session, a resumed workflow, context compaction or truncation, or any doubt that the full text is still loaded requires a full read",
            ],
            ".agents/orchestration/contracts/TESTING_CONTRACT.md": [
                "PRE tier eligibility uses only the approved scope and the approved PRE obligations, never an implementation delta",
                "Feedback is selective: run only the manifest commands relevant to the current change, not the whole manifest by default",
                "A plan carrying `draft: true` or a nonempty `unresolved_cases` list is never dispatchable",
            ],
            ".agents/agent_instructions/implementer.md": [
                "Selective feedback: run only the approved manifest commands that cover the behavior you are currently changing",
            ],
            ".agents/orchestration/contracts/RUNTIME_CONTRACT.md": [
                "`tester_stage.py` writes only `execution.stage_clock`, `execution.dispatch_return`, and `metadata.updated_at`",
                "a value the runtime cannot supply is recorded as `null`, never `0`",
            ],
        }
        appendices = ("TESTING_APPENDIX_PRE.md", "TESTING_APPENDIX_SCOPED_UNITTEST.md")

        def fixture():
            root = self.make_fixture()
            for relative, strings in markers.items():
                path = root / relative
                text = path.read_text(encoding="utf-8")
                for marker in strings:
                    if marker not in text:
                        text += "\n" + marker + "\n"
                path.write_text(text, encoding="utf-8")
            orch = root / ".agents/orchestration/ORCHESTRATOR.md"
            core = root / ".agents/orchestration/contracts/TESTING_CONTRACT.md"
            for name in appendices:
                appendix = root / ".agents/orchestration/contracts" / name
                if not appendix.exists():
                    appendix.write_text("# Appendix\n\n**Loading condition:** When applicable.\n\n" +
                                        "Unique appendix content " + name + " " + "x" * 90 + "\n",
                                        encoding="utf-8")
                for path, link in ((orch, f"[{name}](contracts/{name})"),
                                   (core, f"[{name}](./{name})")):
                    text = path.read_text(encoding="utf-8")
                    if name not in text:
                        addition = f"| Appendix | {link} |\n" if path == orch else f"\n{link}\n"
                        path.write_text(text + addition, encoding="utf-8")
            return root

        root = fixture()
        for script, message in (("validate_workflow_contracts.py", "Workflow contract validation passed"),
                                ("validate_agent_contracts.py", "Agent contract validation passed")):
            with self.subTest(mutation="unmutated", script=script):
                self.assert_validator_passes(script, root, message)

        for mutation in ("remove_condition", "double_condition", "remove_row",
                         "remove_link", "duplicate_text"):
            with self.subTest(mutation=mutation):
                root = fixture()
                name = appendices[0]
                appendix = root / ".agents/orchestration/contracts" / name
                orch = root / ".agents/orchestration/ORCHESTRATOR.md"
                core = root / ".agents/orchestration/contracts/TESTING_CONTRACT.md"
                condition = next(line for line in appendix.read_text(encoding="utf-8").splitlines()
                                 if line.startswith("**Loading condition:**"))
                if mutation == "remove_condition":
                    self.replace_once(appendix, condition, "")
                    fragment = "appendix missing single loading condition"
                elif mutation == "double_condition":
                    self.replace_once(appendix, condition, condition + "\n" + condition)
                    fragment = "appendix missing single loading condition"
                elif mutation == "remove_row":
                    row = next(line for line in orch.read_text(encoding="utf-8").splitlines() if name in line)
                    self.replace_once(orch, row, "")
                    fragment = "appendix must be linked exactly once in the loading table"
                elif mutation == "remove_link":
                    text = core.read_text(encoding="utf-8")
                    link = re.search(r"\[[^\]]+\]\([^)]*" + re.escape(name) + r"[^)]*\)", text)
                    self.assertIsNotNone(link)
                    self.replace_once(core, link.group(), "")
                    fragment = "core contract missing appendix link"
                else:
                    line = next(line for line in appendix.read_text(encoding="utf-8").splitlines()
                                if len(line) >= 80 and line not in core.read_text(encoding="utf-8"))
                    core.write_text(core.read_text(encoding="utf-8") + "\n" + line + "\n", encoding="utf-8")
                    fragment = "appendix duplicates core contract text"
                self.assert_validator_fails("validate_workflow_contracts.py", root, fragment)

        for relative, strings in markers.items():
            for marker in strings:
                with self.subTest(marker=marker):
                    root = fixture()
                    self.replace_once(root / relative, marker, "")
                    script = ("validate_workflow_contracts.py" if relative.endswith("ORCHESTRATOR.md")
                              else "validate_agent_contracts.py")
                    fragment = "missing contract reload rule" if script.startswith("validate_workflow") else marker
                    self.assert_validator_fails(script, root, fragment)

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

    def test_agent_contract_validator_rejects_missing_repository_hook_target(self) -> None:
        """VP-005: configured repository hook commands must resolve to files."""
        root = self.make_fixture()
        path = root / ".codex/hooks.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data.setdefault("hooks", {})["SessionStart"] = [
            {
                "hooks": [
                    {
                        "type": "command",
                        "command": "python .agents/scripts/missing-hook-target.py",
                    }
                ]
            }
        ]
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

        self.assert_validator_fails(
            "validate_agent_contracts.py",
            root,
            "configured hook command target does not exist",
        )

    def test_worker_role_requires_writable_omp_adapter(self) -> None:
        root = self.make_fixture()
        path = root / ".omp/agents/worker.md"
        self.replace_once(path, "  - edit\n  - write\n", "")
        self.assert_validator_fails("validate_agent_contracts.py", root, "delegated writer missing required tools")

    def test_worker_codex_approval_drift_is_rejected(self) -> None:
        root = self.make_fixture()
        path = root / ".codex/agents/worker.toml"
        self.replace_once(path, 'approval_policy = "on-request"', 'approval_policy = "never"')
        self.assert_validator_fails("validate_agent_contracts.py", root, "delegated writer requires on-request approval")

    # Workflow contract validator.

    def test_preparation_declaration_readiness_and_provenance_policy(self) -> None:
        """VP-PREP-01/02/05/06: pin agent-operated routing, manifest and provenance rules."""
        root = self.make_fixture()
        testing = (root / ".agents/orchestration/contracts/TESTING_CONTRACT.md").read_text(encoding="utf-8")
        dispatch = (root / ".agents/orchestration/contracts/DISPATCH_CONTRACT.md").read_text(encoding="utf-8")
        pre_tester = (root / ".agents/agent_instructions/playbooks/tester/pre_implementation.md").read_text(encoding="utf-8")

        for marker in (
            "valid nonempty `preparation_targets`",
            "Missing legacy declarations and valid empty declarations use PRE only after required cleanup is absent or complete; malformed declarations return for revision rather than silently bypassing preparation.",
            "A neutral scaffold must be valid for its type, non-null/constructor invariants, and declared PRE usage; it must not invent business behavior, use null merely to compile, or manufacture an expected-red runtime failure.",
            "The canonical `<workflow_id>-evidence/codebase-preparation.json` records current plan identity, entries, gaps, zero-entry rationale, and executed compile evidence. Every target is accounted for by an entry, gap, or approved completed reconciliation disposition.",
            "Only a valid current-revision manifest narrows `planned_missing_contract` to declared gaps.",
            "Partial or zero-entry preparation may proceed when each obligation has valid readiness and current compile evidence; runtime errors are failures/blockers, never expected-red.",
            "Replanning preserves ownership/history: cleanup or replacement requires revised approved scope and fresh baseline, manifest, and PRE snapshots.",
            "the orchestrator derives aggregate workflow context from the trustworthy pre-preparation baseline and accepted reports, excluding preexisting/interleaved user work and net reversions.",
        ):
            with self.subTest(marker=marker):
                self.assertIn(marker, testing)

        self.assertIn("preflight requires current approved target/task references", dispatch)
        self.assertIn("it does not require evidence that cannot exist before dispatch", dispatch)
        self.assertIn("postflight requires current executed compile evidence for the prepared snapshot plus a current manifest accounting for every target", dispatch)
        self.assertIn("Only a genuine legacy/no-preparation route falls back to existing classification", pre_tester)
        self.assertIn("a required or executed preparation with a missing, stale, malformed, or otherwise invalid canonical manifest blocks or repairs before PRE", pre_tester)
        self.assertIn("an empty `preparation_targets` declaration is no-preparation", pre_tester)

    def test_preparation_contract_rejects_pin_owner_slot_guard_and_event_drift(self) -> None:
        """VP-PREP-07: malformed preparation contracts and removed pinned gates fail closed."""
        cases = (
            (
                "owner",
                "validate_workflow_contracts.py",
                lambda root: self.replace_once(
                    root / ".agents/orchestration/wf_feature_development/state-model.md",
                    "| `PREPARE_CODEBASE` | `implementer` | — | — |",
                    "| `PREPARE_CODEBASE` | `planner` | — | — |",
                ),
                "PREPARE_CODEBASE must be a non-approval, non-terminal implementer state",
            ),
            (
                "guard",
                "validate_workflow_contracts.py",
                lambda root: self.replace_once(
                    root / ".agents/orchestration/wf_feature_development/state-model.md",
                    "_and_compile_evidence_valid",
                    "",
                ),
                "PREPARE_CODEBASE",
            ),
            (
                "slot",
                "validate_workflow_contracts.py",
                lambda root: self.replace_once(
                    root / ".agents/orchestration/wf_feature_development/state-model.md",
                    '"codebase_preparation_manifest": null,\n',
                    "",
                ),
                "artifacts.codebase_preparation_manifest",
            ),
            (
                "event",
                "validate_workflow_contracts.py",
                lambda root: self.replace_once(
                    root / ".agents/orchestration/wf_feature_development/state-model.md",
                    "`preparation_blocked`",
                    "`unrecognized_preparation_event`",
                ),
                "PREPARE_CODEBASE",
            ),
            (
                "pinned routing marker",
                "validate_agent_contracts.py",
                lambda root: self.replace_once(
                    root / ".agents/orchestration/contracts/TESTING_CONTRACT.md",
                    "Initial `PLAN_REVIEW --approved-->` enters PRE before the first implementation.",
                    "Initial plan approval enters PRE before implementation.",
                ),
                "missing two-phase testing contract marker (VP-002)",
            ),
        )
        for label, script, mutate, diagnostic in cases:
            with self.subTest(label=label):
                root = self.make_fixture()
                mutate(root)
                self.assert_validator_fails(script, root, diagnostic)

    def test_workflow_validator_rejects_inverted_or_contradictory_preparation_guards(self) -> None:
        """Preparation routing requires the exact, non-contradictory predicate on each route."""
        workflows = ("wf_feature_development", "wf_bug_resolving", "wf_quick_update")
        routes = (
            ("PREPARE_CODEBASE", "preparation_targets_declared", "no_preparation_targets_declared"),
            ("PRE_IMPLEMENT_TESTING", "no_preparation_targets_declared", "preparation_targets_declared"),
        )
        for workflow_name in workflows:
            for target, expected, opposite in routes:
                for mutation in ("inverted", "contradictory"):
                    with self.subTest(workflow=workflow_name, target=target, mutation=mutation):
                        root = self.make_fixture()
                        path = root / ".agents" / "orchestration" / workflow_name / "state-model.md"
                        prefix = (
                            "explicit_user_plan_approval_and_production_and_verification_scope_recorded_and_"
                        )
                        guard = prefix + expected
                        mutated_guard = prefix + opposite if mutation == "inverted" else guard + "_and_" + opposite
                        self.replace_once(
                            path,
                            f"| `PLAN_REVIEW` | `approved` | `{guard}` | `{target}` |",
                            f"| `PLAN_REVIEW` | `approved` | `{mutated_guard}` | `{target}` |",
                        )
                        self.assert_validator_fails(
                            "validate_workflow_contracts.py",
                            root,
                            expected if mutation == "inverted" else opposite,
                        )

    def test_workflow_contract_validator_accepts_current_contract_tree(self) -> None:
        root = self.make_fixture()
        self.assert_validator_passes(
            "validate_workflow_contracts.py",
            root,
            "Workflow contract validation passed",
        )

    def test_workflow_validator_rejects_missing_canonical_testing_contract(self) -> None:
        root = self.make_fixture()
        path = root / ".agents/orchestration/contracts/TESTING_CONTRACT.md"
        path.unlink()

        self.assert_validator_fails(
            "validate_workflow_contracts.py",
            root,
            ".agents/orchestration/contracts/TESTING_CONTRACT.md: missing required file",
        )

    def test_workflow_validator_rejects_missing_reuse_contract_declarations(self) -> None:
        path = ".agents/orchestration/contracts/TESTING_CONTRACT.md"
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
                ".agents/orchestration/contracts/TESTING_CONTRACT.md",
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
            "`explicit_user_plan_approval_and_production_and_verification_scope_recorded_and_preparation_targets_declared`",
            "`plan_approval_and_production_and_verification_scope_recorded_and_preparation_targets_declared`",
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

    def test_workflow_validator_rejects_schema_version_other_than_definition_version(self) -> None:
        """State-model schema_version must equal the workflow definition version (4), not merely be >= 4."""
        for workflow in ("wf_feature_development", "wf_bug_resolving", "wf_quick_update"):
            with self.subTest(workflow=workflow):
                root = self.make_fixture()
                self.mutate_state_model(root, workflow, r"`schema_version: 4`", "`schema_version: 3`")
                self.assert_validator_fails(
                    "validate_workflow_contracts.py",
                    root,
                    "schema_version must equal workflow definition version 4, got 3",
                )

    # VP-002..VP-004 (CR-001): each negative fixture mutates one state-model row and is pinned to
    # the validator's row-specific message (validate_workflow_contracts.py), not a broad substring.

    def mutate_state_model(self, root: Path, workflow: str, pattern: str, replacement: str) -> None:
        path = root / ".agents" / "orchestration" / workflow / "state-model.md"
        text = path.read_text(encoding="utf-8")
        new_text, count = re.subn(pattern, replacement, text, count=1)
        self.assertEqual(count, 1, f"fixture mutation anchor missing in {path}")
        path.write_text(new_text, encoding="utf-8")

    PLAN_REVIEW_APPROVED_ROW = (
        r"(\| `PLAN_REVIEW` \| `approved` \| `[^`]*?)(`) \| `PRE_IMPLEMENT_TESTING` \|"
    )
    PLAN_REVIEW_BYPASS_MESSAGE = (
        "PLAN_REVIEW/approved -> IMPLEMENTATION: initial production mutation must follow PRE_IMPLEMENT_TESTING"
    )

    # VP-002: approval cannot bypass PRE_IMPLEMENT_TESTING.

    def test_workflow_validator_rejects_plan_review_approval_bypassing_pre(self) -> None:
        """VP-002: PLAN_REVIEW/approved -> IMPLEMENTATION is rejected in feature, bug and quick."""
        for workflow in ("wf_feature_development", "wf_bug_resolving", "wf_quick_update"):
            with self.subTest(workflow=workflow):
                root = self.make_fixture()
                self.mutate_state_model(root, workflow, self.PLAN_REVIEW_APPROVED_ROW, r"\1\2 | `IMPLEMENTATION` |")
                self.assert_validator_fails("validate_workflow_contracts.py", root, self.PLAN_REVIEW_BYPASS_MESSAGE)

    def test_workflow_validator_rejects_zero_obligation_approval_bypassing_pre(self) -> None:
        """VP-002: a PLAN_REVIEW/approved row whose guard contains zero_obligation may not route to IMPLEMENTATION."""
        root = self.make_fixture()
        self.mutate_state_model(
            root,
            "wf_feature_development",
            self.PLAN_REVIEW_APPROVED_ROW,
            r"\1_and_zero_obligation_scope_recorded\2 | `IMPLEMENTATION` |",
        )
        self.assert_validator_fails("validate_workflow_contracts.py", root, self.PLAN_REVIEW_BYPASS_MESSAGE)

    def test_workflow_validator_rejects_remediation_approval_to_initial_implementation(self) -> None:
        """Review remediation must use REMEDIATION, not the initial IMPLEMENTATION phase."""
        root = self.make_fixture()
        self.mutate_state_model(
            root,
            "wf_code_review",
            r"(\| `REMEDIATION_APPROVAL` \| `approved` \| `[^`]*production_or_mixed[^`]*` \|) `REMEDIATION` \|",
            r"\1 `IMPLEMENTATION` |",
        )
        self.assert_validator_fails(
            "validate_workflow_contracts.py",
            root,
            "transition target 'IMPLEMENTATION' is not a declared state",
        )

    def test_remediation_approval_requires_authorization_guard(self) -> None:
        """Removing approval authorization must invalidate each remediation route."""
        for workflow, fragment in (
            ("wf_feature_development", "explicit_user_remediation_approval"),
            ("wf_bug_resolving", "explicit_user_remediation_approval"),
            ("wf_quick_update", "explicit_user_remediation_approval"),
            ("wf_code_review", "explicit_user_approval"),
        ):
            with self.subTest(workflow=workflow):
                root = self.make_fixture()
                self.mutate_state_model(
                    root, workflow,
                    rf"(\| `REMEDIATION_APPROVAL` \| `approved` \| `[^`]*?){fragment}",
                    r"\1authorization_removed",
                )
                self.assert_validator_fails(
                    "validate_workflow_contracts.py", root,
                    "guard must contain",
                )

    def test_review_remediation_requires_scope_containment(self) -> None:
        """Direct review CR cannot silently lose its approved-scope guard."""
        for workflow in ("wf_feature_development", "wf_bug_resolving", "wf_quick_update"):
            with self.subTest(workflow=workflow):
                root = self.make_fixture()
                self.mutate_state_model(
                    root, workflow,
                    r"(\| `CODE_REVIEW` \| `findings_found` \| `[^`]*?)approved_production_scope",
                    r"\1unverified_production_scope",
                )
                self.assert_validator_fails(
                    "validate_workflow_contracts.py", root,
                    "guard must contain 'approved_production_scope'",
                )

    # VP-003: baseline_ready, tests_passed routing and PRE agent ownership.

    def test_workflow_validator_rejects_baseline_ready_from_testing(self) -> None:
        """VP-003: baseline_ready emitted from final TESTING is rejected."""
        root = self.make_fixture()
        self.mutate_state_model(
            root,
            "wf_feature_development",
            r"(\| `TESTING` \| `tests_passed` \|[^\n]*\n)",
            r"\1| `TESTING` | `baseline_ready` | `pre_test_report_ready_and_manifest_recorded` | `IMPLEMENTATION` |\n",
        )
        self.assert_validator_fails(
            "validate_workflow_contracts.py",
            root,
            "TESTING/baseline_ready: baseline_ready may only be emitted from PRE_IMPLEMENT_TESTING",
        )

    def test_workflow_validator_rejects_baseline_ready_to_code_review(self) -> None:
        """VP-003: baseline_ready routed to CODE_REVIEW is rejected."""
        root = self.make_fixture()
        self.mutate_state_model(
            root,
            "wf_feature_development",
            r"(\| `PRE_IMPLEMENT_TESTING` \| `baseline_ready` \| `[^`]*pre_source_is_implementation` \|) `IMPLEMENTATION` \|",
            r"\1 `CODE_REVIEW` |",
        )
        self.assert_validator_fails(
            "validate_workflow_contracts.py",
            root,
            "PRE_IMPLEMENT_TESTING/baseline_ready: baseline_ready must route to an implementer-owned state, got CODE_REVIEW",
        )

    def test_workflow_validator_rejects_tests_passed_from_pre_implement_testing(self) -> None:
        """VP-003: tests_passed must not be emitted from PRE_IMPLEMENT_TESTING."""
        root = self.make_fixture()
        path = root / ".agents" / "orchestration" / "wf_feature_development" / "state-model.md"
        self.mutate_state_model(
            root,
            "wf_feature_development",
            r"(\| `PRE_IMPLEMENT_TESTING` \| `baseline_ready` \|[^\n]*\n)",
            r"\1| `PRE_IMPLEMENT_TESTING` | `tests_passed` | `some_guard` | `CODE_REVIEW` |\n",
        )
        # Also add tests_passed to allowed events so the allowed-events parity check passes.
        text = path.read_text(encoding="utf-8")
        new_text = re.sub(
            r"(### `PRE_IMPLEMENT_TESTING`[\s\S]*?- \*\*Allowed events:\*\*[^\n]*)",
            lambda m: m.group(0) + ", `tests_passed`",
            text,
            count=1,
        )
        path.write_text(new_text, encoding="utf-8")
        self.assert_validator_fails(
            "validate_workflow_contracts.py",
            root,
            "PRE_IMPLEMENT_TESTING/tests_passed: tests_passed may only be emitted from final TESTING, never from PRE_IMPLEMENT_TESTING",
        )

    def test_workflow_validator_rejects_pre_implement_testing_with_non_tester_agent(self) -> None:
        """VP-003: PRE_IMPLEMENT_TESTING must be owned by tester; any other agent is rejected."""
        root = self.make_fixture()
        self.mutate_state_model(
            root,
            "wf_feature_development",
            r"(\| `PRE_IMPLEMENT_TESTING` \|) `tester`",
            r"\1 `implementer`",
        )
        self.assert_validator_fails(
            "validate_workflow_contracts.py",
            root,
            "PRE_IMPLEMENT_TESTING must be owned by tester, got 'implementer'",
        )

    # VP-004: required transition rows from PRE_IMPLEMENT_TESTING.

    def test_workflow_validator_rejects_code_review_blocked_missing_resume_pre_testing(self) -> None:
        """VP-004: code_review BLOCKED without the resume_pre_testing row is rejected."""
        root = self.make_fixture()
        self.mutate_state_model(
            root,
            "wf_code_review",
            r"\| `BLOCKED` \| `resume_pre_testing` \|[^\n]*\n",
            "",
        )
        self.assert_validator_fails(
            "validate_workflow_contracts.py",
            root,
            "missing required transition BLOCKED/resume_pre_testing -> PRE_IMPLEMENT_TESTING",
        )

    def test_workflow_validator_rejects_bug_spec_change_missing_planning_mode_guard(self) -> None:
        """VP-004: bug spec_or_scope_change_required guard must include planning_mode."""
        root = self.make_fixture()
        self.mutate_state_model(
            root,
            "wf_bug_resolving",
            r"spec_change_recorded_and_pre_source_is_implementation_and_planning_mode_is_quick_fix",
            "spec_change_recorded_and_pre_source_is_implementation",
        )
        self.assert_validator_fails(
            "validate_workflow_contracts.py",
            root,
            "PRE_IMPLEMENT_TESTING/spec_or_scope_change_required -> QUICK_FIX_PLANNING: "
            "guard must contain 'planning_mode_is_quick_fix'",
        )

    def test_workflow_validator_rejects_bug_provided_plan_missing_planning_mode_recorded(self) -> None:
        """VP-004: bug provided_plan_ready guard must end with _and_planning_mode_recorded."""
        root = self.make_fixture()
        self.mutate_state_model(
            root,
            "wf_bug_resolving",
            r"_and_planning_mode_recorded(` \| `PLAN_REVIEW` \|)",
            r"\1",
        )
        self.assert_validator_fails(
            "validate_workflow_contracts.py",
            root,
            "COMPLEXITY_ASSESSMENT/provided_plan_ready -> PLAN_REVIEW: guard must contain 'planning_mode_recorded'",
        )

    def test_workflow_validator_rejects_quick_plan_revision_missing_eligibility_guard(self) -> None:
        """VP-004: quick_update plan_revision_ready guard must include quick_eligibility_holds.

        Targets the plan_revision_ready row (QUICK_PLANNING) specifically, not the first
        occurrence of _and_quick_eligibility_holds which belongs to context_sufficient.
        """
        root = self.make_fixture()
        self.mutate_state_model(
            root,
            "wf_quick_update",
            r"(\| `QUICK_PLANNING` \| `plan_revision_ready` \| `[^`]*?)_and_quick_eligibility_holds(`)",
            r"\1\2",
        )
        self.assert_validator_fails(
            "validate_workflow_contracts.py",
            root,
            "QUICK_PLANNING/plan_revision_ready -> PRE_IMPLEMENT_TESTING: guard must contain 'quick_eligibility_holds'",
        )

    def test_workflow_validator_rejects_pre_blocker_resumed_via_resume_testing(self) -> None:
        """VP-004: a PRE blocker resumed through resume_testing is rejected."""
        root = self.make_fixture()
        self.mutate_state_model(
            root,
            "wf_feature_development",
            r"(\| `BLOCKED` \| `resume_testing` \| `[^`]*` \|) `TESTING` \|",
            r"\1 `PRE_IMPLEMENT_TESTING` |",
        )
        self.assert_validator_fails(
            "validate_workflow_contracts.py",
            root,
            "BLOCKED/resume_testing: a PRE blocker may only resume through resume_pre_testing",
        )


    # VP-005: Role contract markers for supplied-plan revision and execute-only feedback.

    def test_agent_contract_validator_rejects_missing_vp005_markers(self) -> None:
        """VP-005: removing any two-phase marker for planner revision or execute-only feedback fails."""
        cases = [
            (".agents/agent_instructions/planner.md",
             "lacks a core requirement, behavior, observable interface, or deterministic expected result must not bypass planner revision",
             "VP-005"),
            (".agents/agent_instructions/planner.md",
             "When compile/build validation alone is sufficient, record `zero_obligation_rationale` instead",
             "VP-005"),
            (".agents/agent_instructions/implementer.md",
             "Approved baseline feedback is execute-only local feedback: re-run exactly the commands listed in the approved `base_spec_test_manifest`",
             "VP-005"),
            (".agents/agent_instructions/implementer.md",
             "Record it under `implementation_feedback` as `[] {artifact_id, command, exit_code, result: passed | failed}`",
             "VP-005"),
            (".agents/agent_instructions/implementer.md",
             "`implementation_feedback` is not final evidence, is not reusable by `TESTING`, and is never copied into `test_report.case_results`",
             "VP-005"),
            (".agents/agent_instructions/playbooks/tester/pre_implementation.md",
             "PRE observations are not final evidence: they raise no final coverage counter and cannot satisfy `tests_passed`",
             "VP-005"),
        ]
        for relative, marker, vp_case in cases:
            with self.subTest(marker=marker):
                root = self.make_fixture()
                self.replace_once(root / relative, marker, "")
                self.assert_validator_fails(
                    "validate_agent_contracts.py",
                    root,
                    f"missing two-phase testing contract marker ({vp_case}): {marker!r}",
                )

    # VP-006: PRE classification contract markers.

    def test_agent_contract_validator_rejects_missing_vp006_markers(self) -> None:
        """VP-006: removing any two-phase marker for PRE observation classification fails."""
        cases = [
            (".agents/agent_instructions/playbooks/tester/pre_implementation.md",
             "`expected_red` with reason `behavioral_mismatch`", "VP-006"),
            (".agents/agent_instructions/playbooks/tester/pre_implementation.md",
             "`expected_red` with reason `planned_missing_contract`", "VP-006"),
            (".agents/orchestration/models/pre-test-report.sample.yaml",
             "observation: expected_red | passed | not_executed | blocked", "VP-006"),
            (".agents/agent_instructions/playbooks/tester/pre_implementation.md",
             "a narrow readiness exception with a stated reason; `not_executed` creates no pass evidence",
             "VP-006"),
            (".agents/agent_instructions/playbooks/tester/pre_implementation.md",
             "arbitrary import error, missing tool/service/credential, and harness failure are not red",
             "VP-006"),
            (".agents/orchestration/contracts/TESTING_CONTRACT.md",
             "creates no evidence reusable for `tests_passed`. `planned_missing_contract` is a readiness classification, not a compile pass",
             "VP-006"),
        ]
        for relative, marker, vp_case in cases:
            with self.subTest(marker=marker):
                root = self.make_fixture()
                self.replace_once(root / relative, marker, "")
                self.assert_validator_fails(
                    "validate_agent_contracts.py",
                    root,
                    f"missing two-phase testing contract marker ({vp_case}): {marker!r}",
                )

    # VP-008: Bounded post-design, amendment/retirement and report field markers.

    def test_agent_contract_validator_rejects_missing_vp008_markers(self) -> None:
        """VP-008: removing any two-phase marker for design budget, stop conditions, or report fields fails."""
        cases = [
            (".agents/agent_instructions/playbooks/tester/final_testing.md",
             "`new_harness_or_dependency` (a new harness, framework, dependency, or integration environment is needed)",
             "VP-008"),
            (".agents/agent_instructions/playbooks/tester/final_testing.md",
             "`unverified_behavior_or_consumer` (a new behavior/contract expectation or broader unverified consumer surface appears)",
             "VP-008"),
            (".agents/agent_instructions/playbooks/tester/final_testing.md",
             "`second_batch_required` (a second expanding amendment batch is needed)", "VP-008"),
            (".agents/agent_instructions/playbooks/tester/final_testing.md",
             "`budget_exhausted` (the cycle's finite design budget is used)", "VP-008"),
            (".agents/agent_instructions/playbooks/tester/final_testing.md",
             "1. Setup/fixture/adapter change with unchanged behavior and assertions: allowed within approved verification scope",
             "VP-008"),
            (".agents/agent_instructions/playbooks/tester/final_testing.md",
             "Retire a baseline artifact only when its requirement has an approved retirement or another artifact fully replaces its coverage",
             "VP-008"),
            (".agents/agent_instructions/playbooks/tester/final_testing.md",
             "design budget against actual usage with expansion reasons, runner time separately, and residual risks",
             "VP-008"),
            (".agents/orchestration/models/test-report.sample.yaml", "runner_seconds: 0", "VP-008"),
            (".agents/orchestration/models/test-report.sample.yaml",
             "action: kept | updated | added | retired", "VP-008"),
            (".agents/agent_instructions/playbooks/tester/final_testing.md",
             "Stop and return `gap_report[] {gap_id, requirement_or_case_ids, mandatory, evidence_refs, impacted_obligations, smallest_remaining_scope, estimate_minutes, stop_reason}`",
             "VP-008"),
            (".agents/agent_instructions/tester.md",
             "Never report `passed` while a mandatory `gap_report` entry is unresolved or a mandatory core obligation lacks a concrete assertion",
             "VP-008"),
            (".agents/orchestration/contracts/TESTING_CONTRACT.md",
             "`TESTING` performs one consolidated assessment/amendment batch by default", "VP-008"),
            (".agents/orchestration/contracts/TESTING_CONTRACT.md",
             "Redispatch carries the cumulative design budget, actual usage, and expansion history; never reset it implicitly",
             "VP-008"),
            (".agents/orchestration/contracts/TESTING_CONTRACT.md",
             "runner time (`runner_seconds`) is tracked separately, and required checks are never cut to fit a design estimate",
             "VP-008"),
            (".agents/orchestration/contracts/TESTING_CONTRACT.md",
             "a mandatory gap blocks completion and routes to `BLOCKED`/planning handling", "VP-008"),
        ]
        for relative, marker, vp_case in cases:
            with self.subTest(marker=marker):
                root = self.make_fixture()
                self.replace_once(root / relative, marker, "")
                self.assert_validator_fails(
                    "validate_agent_contracts.py",
                    root,
                    f"missing two-phase testing contract marker ({vp_case}): {marker!r}",
                )


    # VP-TESTER-MODULAR: execute the guard checks against isolated tampered fixtures.

    def test_tester_modular_profiles_preserve_phase_boundary_and_evidence_gates(self) -> None:
        core = ".agents/agent_instructions/tester.md"
        pre = ".agents/agent_instructions/playbooks/tester/pre_implementation.md"
        final = ".agents/agent_instructions/playbooks/tester/final_testing.md"
        cases = (
            (core, "**Only for orchestrated `PRE_IMPLEMENT_TESTING` and final `TESTING`**",
             "tester core missing mandatory guard"),
            (core, "**No PRE/final execution-plan references, `cycle_token`, liveness sidecar, or test-report slot are required for feasibility**",
             "tester core missing mandatory guard"),
            (core, "**Only on a `PRE_IMPLEMENT_TESTING` or `TESTING` stage dispatch with a `cycle_token`**",
             "tester core missing mandatory guard"),
            (core, "**stable interfaces, separate ownership, and a checked execution snapshot**",
             "tester core missing mandatory guard"),
            (core, "**For every selected final case, verify an explicit `execute` or `reuse` decision",
             "tester core missing mandatory guard"),
            (core, "**A selected required case that cannot execute and has no valid passed reuse evidence makes final `test_report.status: blocked`",
             "tester core missing mandatory guard"),
            (pre, "`pre_classification: expected_red`",
             "tester PRE missing mandatory guard"),
            (pre, "`expected_red_reason: behavioral_mismatch`",
             "tester PRE missing mandatory guard"),
            (pre, "`run_scoped_tests.py`",
             "tester PRE missing mandatory guard"),
            (final, "final adopted scoped execution requires post-run input snapshot validation",
             "tester final missing mandatory guard"),
        )
        for relative, marker, expected_error in cases:
            with self.subTest(path=relative, marker=marker):
                root = self.make_fixture()
                self.replace_once(root / relative, marker, "REMOVED_GUARD")
                self.assert_validator_fails("validate_agent_contracts.py", root, expected_error)

    def test_tester_modular_reference_and_report_receipt_are_required(self) -> None:
        core = ".agents/agent_instructions/tester.md"
        model = ".agents/orchestration/models/pre-test-report.sample.yaml"
        for relative, marker, expected_error in (
            (core, "**read in full** `.agents/agent_instructions/playbooks/tester/pre_implementation.md` before PRE actions",
             "tester must load PRE playbook before PRE actions"),
            (core, "**read in full** `.agents/agent_instructions/playbooks/tester/final_testing.md` before final testing actions",
             "tester must load final playbook before final testing actions"),
            (model, "context_preflight:", "PRE report model missing context_preflight:"),
            (model, "bootstrap_gate_sha256:", "PRE report model missing bootstrap_gate_sha256:"),
        ):
            with self.subTest(relative=relative, marker=marker):
                root = self.make_fixture()
                self.replace_once(root / relative, marker, "REMOVED_REFERENCE")
                self.assert_validator_fails("validate_agent_contracts.py", root, expected_error)

    def test_tester_phase_resolution_and_handoff_are_mandatory(self) -> None:
        core = ".agents/agent_instructions/tester.md"
        prompt = ".agents/orchestration/contracts/SUBAGENT_TASK_PROMPT_TEMPLATE.md"
        dispatch = ".agents/orchestration/contracts/DISPATCH_CONTRACT.md"
        cases = (
            (core, "## Phase resolution — before loading any phase playbook",
             "tester phase resolution guard missing"),
            (core, "`current_state: PRE_IMPLEMENT_TESTING` → `pre_implementation`",
             "tester phase resolution guard missing"),
            (core, "`current_state: TESTING` → `post_implementation`",
             "tester phase resolution guard missing"),
            (core, "**Never assume `TESTING` because it is the default profile",
             "tester phase resolution guard missing"),
            (core, "a conflicting profile/runtime state",
             "tester phase resolution guard missing"),
            (core, "do not load both phase playbooks as a default",
             "tester phase resolution guard missing"),
            (prompt, "state the exact `current_state: PRE_IMPLEMENT_TESTING` or `current_state: TESTING` from the validated dispatch envelope",
             "tester prompt must communicate the authoritative dispatch phase"),
            (dispatch, "explicitly echo the validated envelope's `current_state`",
             "tester dispatcher must explicitly pass current_state"),
        )
        for relative, marker, error in cases:
            with self.subTest(path=relative, marker=marker):
                root = self.make_fixture()
                self.replace_once(root / relative, marker, "REMOVED_PHASE_RULE")
                self.assert_validator_fails("validate_agent_contracts.py", root, error)

    def test_tester_final_playbook_rejects_pre_only_evidence_rules(self) -> None:
        root = self.make_fixture()
        target = root / ".agents/agent_instructions/playbooks/tester/final_testing.md"
        with target.open("a", encoding="utf-8") as handle:
            handle.write("\n`pre_classification: expected_red`\n")
        self.assert_validator_fails(
            "validate_agent_contracts.py", root,
            "PRE-only scoped classification must live in PRE playbook",
        )


class ContextHubProcedureContractTests(unittest.TestCase):
    """VP-004 (REQ-020, REQ-021, REQ-008): text obligations of the P1 gap/fallback and reconciliation procedure.

    These assert that the canonical contract states each approved obligation; they do not demonstrate live
    classification accuracy, which stays a manual procedural replay.
    """

    CONTRACT = REPO_ROOT / ".agents/orchestration/contracts/RUNTIME_CONTRACT.md"

    def section(self, heading: str) -> str:
        text = self.CONTRACT.read_text(encoding="utf-8")
        match = re.search(rf"^## {re.escape(heading)}\n(.*?)(?=^## |\Z)", text, re.S | re.M)
        self.assertIsNotNone(match, f"RUNTIME_CONTRACT.md has no '## {heading}' section")
        return match.group(1)

    def test_vp004_metadata_section_defines_gap_and_fallback_lines(self) -> None:
        metadata = self.section("Metadata Contract")
        self.assertIn("context-gaps.jsonl", metadata)
        self.assertIn("<workflow_id>-evidence/", metadata)
        for token in ("dispatch", "quote", '"a"', '"b"', '"c"', '"fallback"'):
            self.assertIn(token, metadata)
        for phrase in ("ordinary uncertainty", "new requirement", "implementation defect"):
            self.assertRegex(metadata, rf"(?i){phrase}")
        self.assertRegex(metadata, r"(?is)fallback.{0,240}(never|not|excluded).{0,160}(gap|numerator)")
        self.assertRegex(metadata, r"(?is)(once|single|one).{0,120}incident|incident.{0,120}(once|single)")
        self.assertRegex(metadata, r"(?i)retrospective")
        self.assertRegex(metadata, r"(?is)(unknown|incomplete).{0,200}zero")

    def test_vp004_contract_pins_the_approved_req020_gap_type_definitions(self) -> None:
        metadata = self.section("Metadata Contract")
        line = next((l for l in metadata.splitlines() if l.startswith("Gap minimum:")), "")
        self.assertTrue(line, "Gap minimum line missing")
        self.assertRegex(line, r'(?i)"a"[^.]{0,40}declared by the child under known gaps')
        self.assertRegex(line, r'(?i)"b"[^.]{0,40}orchestrator redispatch or clarification of the same assignment')
        self.assertRegex(line, r'(?i)"c"[^.]{0,40}reviewer or tester finding caused by evidence that existed but was not given to the child')
        self.assertRegex(line, r"(?i)counts only when attributable to missing context")

    def test_vp004_contract_states_the_measurement_log_has_no_runtime_authority(self) -> None:
        metadata = self.section("Metadata Contract")
        self.assertRegex(metadata, r"(?is)context-gaps\.jsonl.{0,600}(no|never|not).{0,160}(guard|validator|transition|verdict|authority)")

    def test_vp004_no_runtime_state_definition_or_decision_script_consumes_the_log(self) -> None:
        orchestration = REPO_ROOT / ".agents/orchestration"
        referenced = [path.relative_to(REPO_ROOT).as_posix()
                      for pattern in ("*/state-model.md", "*/runtime-state.schema.json", "runtime-state.common.schema.json")
                      for path in orchestration.glob(pattern) if "context-gaps" in path.read_text(encoding="utf-8")]
        self.assertEqual(referenced, [], "no runtime state definition may reference the measurement log")
        # Behavioral: the validator's verdict is identical with an absent, valid-looking or malformed measurement log.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copytree(orchestration, root / ".agents" / "orchestration", ignore=shutil.ignore_patterns("runtime"))
            runtime = root / ".agents" / "orchestration" / "runtime"
            runtime.mkdir()
            template = (root / ".agents/orchestration/wf_feature_development/state-model.md").read_text(encoding="utf-8")
            state = json.loads(re.search(r"## Runtime state template[\s\S]*?```json\n([\s\S]*?)\n```", template).group(1))
            state["workflow_id"] = "wf_gap_log_fixture"
            state["metadata"]["updated_at"] = "2026-11-16T10:00:00+07:00"
            good = runtime / "wf_gap_log_fixture.json"
            good.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
            bad_state = json.loads(json.dumps(state))
            bad_state["current_state"] = "NOT_A_REAL_STATE"
            bad_state["workflow_id"] = "wf_gap_log_bad"
            bad = runtime / "wf_gap_log_bad.json"
            bad.write_text(json.dumps(bad_state, indent=2) + "\n", encoding="utf-8")

            def validate(path: Path) -> tuple[int, str]:
                result = subprocess.run(
                    [sys.executable, str(SCRIPTS_DIR / "validate_runtime_state.py"), "--root", str(root),
                     "--state", str(path.relative_to(root))],
                    cwd=REPO_ROOT, capture_output=True, text=True, encoding="utf-8", check=False)
                return result.returncode, result.stdout + result.stderr

            baseline = {path.name: validate(path) for path in (good, bad)}
            self.assertEqual(baseline[good.name][0], 0, baseline[good.name][1])
            self.assertNotEqual(baseline[bad.name][0], 0, "fixture must exercise a failing verdict too")
            for wf in ("wf_gap_log_fixture", "wf_gap_log_bad"):
                log_dir = runtime / f"{wf}-evidence"
                log_dir.mkdir()
                (log_dir / "context-gaps.jsonl").write_bytes(b'{"dispatch": "d1", "type": "a", "quote": "q"}\n\xff not json {{{\n')
            for path in (good, bad):
                with self.subTest(state=path.name):
                    self.assertEqual(validate(path), baseline[path.name], "the measurement log must not change the verdict")

    def test_vp004_reconciliation_is_validator_triggered_and_not_proactive(self) -> None:
        metadata = self.section("Metadata Contract")
        self.assertRegex(metadata, r"(?is)only (when|after)[^.]{0,120}validator[^.]{0,60}report")
        self.assertRegex(metadata, r"(?i)withdr[ae]w")
        self.assertRegex(metadata, r"(?i)legacy string")
        for sentence in re.split(r"(?<=[.!?])\s+|\n", metadata):
            if re.search(r"(?i)proactive|every resume|each stage|before each stage|per-stage", sentence):
                self.assertRegex(sentence, r"(?i)\b(no|not|never|without)\b",
                                 f"proactive duty must be negated: {sentence!r}")

    def test_vp005_retention_section_names_the_gap_log_exception(self) -> None:
        retention = self.section("Runtime Artifact Retention")
        self.assertRegex(retention, r"context-gaps\.jsonl")
        self.assertIn("dispatch-metrics.jsonl", retention)


if __name__ == "__main__":
    unittest.main()
