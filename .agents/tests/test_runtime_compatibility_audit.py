#!/usr/bin/env python3
"""Regression tests for the cross-runtime compatibility audit."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
AUDITOR = REPO_ROOT / ".agents" / "scripts" / "audit_runtime_compatibility.py"

FIXTURE_PATHS = (
    ".agents/runtime-compatibility.json",
    ".claude",
    ".codex",
    ".omp",
)


class RuntimeCompatibilityAuditTests(unittest.TestCase):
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

        # Keep the fixture valid when verified evidence moves from ignored runtime
        # output to a versioned durable evidence directory.
        manifest = json.loads(
            (root / ".agents/runtime-compatibility.json").read_text(encoding="utf-8")
        )
        for spec in manifest.get("runtimes", {}).values():
            evidence = (spec.get("project_gate_bootstrap") or {}).get("evidence") or {}
            source_value = evidence.get("source")
            if not isinstance(source_value, str) or not source_value:
                continue
            source_path = (REPO_ROOT / source_value).resolve()
            try:
                source_path.relative_to(REPO_ROOT.resolve())
            except ValueError:
                continue
            if source_path.is_file():
                target = root / source_value
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source_path, target)

        return root

    def run_audit(
        self,
        root: Path,
        *extra: str,
        path_override: str | None = None,
    ) -> subprocess.CompletedProcess[str]:
        env = os.environ.copy()
        if path_override is not None:
            env["PATH"] = path_override

        return subprocess.run(
            [sys.executable, str(AUDITOR), "--root", str(root), *extra],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=False,
            env=env,
        )

    def assert_passes(self, root: Path, *extra: str, path_override: str | None = None) -> str:
        result = self.run_audit(root, *extra, path_override=path_override)
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, output)
        self.assertIn("Runtime compatibility audit: PASSED", output)
        return output

    def assert_fails(
        self,
        root: Path,
        expected: str,
        *extra: str,
        path_override: str | None = None,
    ) -> str:
        result = self.run_audit(root, *extra, path_override=path_override)
        output = result.stdout + result.stderr
        self.assertNotEqual(result.returncode, 0, output)
        self.assertIn(expected, output)
        return output

    def replace_once(self, path: Path, old: str, new: str) -> None:
        text = path.read_text(encoding="utf-8")
        self.assertIn(old, text, f"mutation anchor missing in {path}")
        path.write_text(text.replace(old, new, 1), encoding="utf-8")

    def test_static_audit_accepts_current_runtime_contracts(self) -> None:
        root = self.make_fixture()
        output = self.assert_passes(root)
        self.assertIn("[PASS] claude/hook_wiring", output)
        self.assertIn("[PASS] codex/sandbox_profiles", output)
        self.assertIn("[PASS] omp/extension_contract", output)

    def test_manifest_schema_drift_is_rejected(self) -> None:
        root = self.make_fixture()
        path = root / ".agents/runtime-compatibility.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["schema_version"] = 2
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

        self.assert_fails(root, "schema_version must be 1")

    def test_claude_boundary_hook_unwiring_is_rejected(self) -> None:
        root = self.make_fixture()
        path = root / ".claude/settings.json"
        self.replace_once(
            path,
            "enforce-agent-boundaries.js",
            "disabled-agent-boundaries.js",
        )

        self.assert_fails(root, "PreToolUse missing hooks")

    def test_registered_bootstrap_without_verified_delivery_is_rejected(self) -> None:
        """VP-006: static registration cannot imply verified child delivery."""
        root = self.make_fixture()
        path = root / ".codex/hooks.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data.setdefault("hooks", {})["SubagentStart"] = [
            {
                "hooks": [
                    {
                        "type": "command",
                        "command": "node .agents/scripts/project-gate-bootstrap.mjs --runtime codex",
                    }
                ]
            }
        ]
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

        self.assert_fails(
            root,
            "registered bootstrap requires verified delivery status",
        )

    def test_verified_bootstrap_with_missing_local_evidence_source_is_rejected(self) -> None:
        """VP-006: verified delivery must retain a local evidence source."""
        root = self.make_fixture()
        path = root / ".agents/runtime-compatibility.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        evidence = data["runtimes"]["omp"]["project_gate_bootstrap"]["evidence"]
        evidence["source"] = ".agents/evidence/runtime-compatibility/implementer-bootstrap/evidence/missing-probe.json"
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

        self.assert_fails(
            root,
            "verified project_gate_bootstrap evidence source",
        )

    def test_claude_child_preflight_drift_is_rejected(self) -> None:
        root = self.make_fixture()
        path = root / ".claude/CLAUDE.md"
        self.replace_once(
            path,
            "A spawned Claude subagent runs as an independent context.",
            "A spawned Claude subagent may reuse parent context.",
        )

        self.assert_fails(root, "catalog missing child-preflight anchors")

    def test_codex_planner_sandbox_regression_is_rejected(self) -> None:
        root = self.make_fixture()
        path = root / ".codex/agents/planner.toml"
        self.replace_once(
            path,
            'sandbox_mode = "workspace-write"',
            'sandbox_mode = "read-only"',
        )

        self.assert_fails(
            root,
            "planner: expected sandbox_mode='workspace-write'",
        )

    def test_omp_default_factory_contract_drift_is_rejected(self) -> None:
        root = self.make_fixture()
        path = root / ".omp/extensions/enforce-agent-boundaries.mjs"
        self.replace_once(
            path,
            "export default function enforceAgentBoundaries(pi) {",
            "function enforceAgentBoundaries(pi) {",
        )

        self.assert_fails(root, "missing default-exported extension factory")

    def test_omp_agent_identity_contract_drift_is_rejected(self) -> None:
        root = self.make_fixture()
        path = root / ".omp/extensions/enforce-agent-boundaries.mjs"
        self.replace_once(
            path,
            "ctx?.agent?.name",
            "ctx?.legacyAgentName",
        )

        self.assert_fails(root, "missing resolved agent identity")

    def test_omp_reviewer_write_surface_regression_is_rejected(self) -> None:
        root = self.make_fixture()
        path = root / ".omp/agents/code_reviewer.md"
        self.replace_once(
            path,
            "  - bash\n  - lsp",
            "  - bash\n  - write\n  - lsp",
        )

        self.assert_fails(
            root,
            "code_reviewer must be return-only with guarded bash and no edit/write",
        )

    def test_live_audit_warns_when_runtimes_are_missing(self) -> None:
        root = self.make_fixture()
        output = self.assert_passes(root, "--live", path_override="")
        self.assertIn("[WARN] claude/live_probe", output)
        self.assertIn("[WARN] codex/live_probe", output)
        self.assertIn("[WARN] omp/live_probe", output)

    def test_strict_live_audit_fails_when_runtimes_are_missing(self) -> None:
        root = self.make_fixture()
        output = self.assert_fails(
            root,
            "'claude' is not installed on PATH",
            "--strict-live",
            path_override="",
        )
        self.assertIn("'codex' is not installed on PATH", output)
        self.assertIn("'omp' is not installed on PATH", output)

    def test_json_output_is_machine_readable(self) -> None:
        root = self.make_fixture()
        result = self.run_audit(root, "--json")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual(payload["status"], "pass")
        self.assertEqual(payload["failures"], 0)
        self.assertIsInstance(payload["findings"], list)
        self.assertGreater(len(payload["findings"]), 0)


if __name__ == "__main__":
    unittest.main()
