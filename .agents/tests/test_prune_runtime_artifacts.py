"""Tests for the terminal-only runtime artifact prune script."""

from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "prune_runtime_artifacts.py"
RUNTIME_REL = Path(".agents") / "orchestration" / "runtime"


def run_prune(root: Path, workflow_id: str, *extra: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--root", str(root), "--workflow-id", workflow_id, *extra],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def build_workspace(root: Path, workflow_id: str = "wf-1", current_state: str = "COMPLETED") -> Path:
    """Create a runtime tree with canonical artifacts, intermediates, and residue."""
    runtime = root / RUNTIME_REL
    evidence = runtime / f"{workflow_id}-evidence"
    (evidence / ".venv" / "Scripts").mkdir(parents=True)
    (evidence / "evidence.json").write_text(
        json.dumps({"group_id": "G1", "expected_test_ids": ["mod.Tests.test_a"], "exit_code": 0}),
        encoding="utf-8",
    )
    (evidence / "test-report.json").write_text(
        json.dumps(
            {
                "status": "passed",
                "scoped_execution": [
                    {
                        "group_id": "G1",
                        "evidence_ref": f".agents/orchestration/runtime/{workflow_id}-evidence/evidence.json",
                    }
                ],
                "failures": [],
            }
        ),
        encoding="utf-8",
    )
    (evidence / "cycle1-selector.log").write_text("stale selector output", encoding="utf-8")
    (evidence / ".venv" / "Scripts" / "python.exe").write_bytes(b"binary residue")
    (runtime / f"{workflow_id}-flat-stale.log").write_text("stale flat intermediate", encoding="utf-8")
    (runtime / f"{workflow_id}-extra-evidence.json").write_text("{}", encoding="utf-8")
    (runtime / f"{workflow_id}.json").write_text(
        json.dumps(
            {
                "workflow_id": workflow_id,
                "current_state": current_state,
                "status": "completed",
                "artifacts": {
                    "test_report": f".agents/orchestration/runtime/{workflow_id}-evidence/test-report.json",
                    "extra": f".agents/orchestration/runtime/{workflow_id}-extra-evidence.json",
                },
                "history": [],
            }
        ),
        encoding="utf-8",
    )
    return runtime


class PruneRuntimeArtifactsTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name).resolve()
        self.addCleanup(self._tmp.cleanup)

    def test_terminal_apply_prunes_intermediates_and_residue_keeps_referenced(self) -> None:
        workflow_id = "wf-1"
        runtime = build_workspace(self.root, workflow_id)
        result = run_prune(self.root, workflow_id, "--apply")
        self.assertEqual(result.returncode, 0, result.stderr)
        evidence = runtime / f"{workflow_id}-evidence"
        # Pruned: unreferenced intermediates and environment residue.
        self.assertFalse((evidence / "cycle1-selector.log").exists())
        self.assertFalse((evidence / ".venv").exists())
        self.assertFalse((runtime / f"{workflow_id}-flat-stale.log").exists())
        # Kept: state file, slot artifacts, and their referenced evidence chain.
        self.assertTrue((runtime / f"{workflow_id}.json").exists())
        self.assertTrue((evidence / "test-report.json").exists())
        self.assertTrue((evidence / "evidence.json").exists())
        self.assertTrue((runtime / f"{workflow_id}-extra-evidence.json").exists())

    def test_reachable_residue_is_not_deleted(self) -> None:
        runtime = build_workspace(self.root)
        evidence = runtime / "wf-1-evidence"
        pinned = evidence / ".venv" / "Scripts" / "python.exe"
        state_path = runtime / "wf-1.json"
        state = json.loads(state_path.read_text(encoding="utf-8"))
        state["artifacts"]["retained_binary"] = pinned.relative_to(self.root).as_posix()
        state_path.write_text(json.dumps(state), encoding="utf-8")
        before = pinned.read_bytes()
        result = run_prune(self.root, "wf-1", "--apply", "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(pinned.read_bytes(), before)
        self.assertNotIn(pinned.relative_to(self.root).as_posix(), json.loads(result.stdout)["deleted"])

    def test_v6_candidate_refuses_unverified_history(self) -> None:
        runtime = build_workspace(self.root)
        state_path = runtime / "wf-1.json"
        state = json.loads(state_path.read_text(encoding="utf-8"))
        state.update(workflow_definition_version=6, workflow_name="wf_quick_update")
        state_path.write_text(json.dumps(state), encoding="utf-8")
        candidate = runtime / "wf-1-evidence" / "cycle1-selector.log"
        result = run_prune(self.root, "wf-1", "--apply")
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertTrue(candidate.exists())

    def test_v6_cancelled_label_without_a_committed_cancel_deletes_nothing(self) -> None:
        sys.path.insert(0, str(SCRIPT.parent))
        self.addCleanup(sys.path.remove, str(SCRIPT.parent))
        import knowledge_runtime
        import prune_runtime_artifacts as prune

        runtime = build_workspace(self.root, current_state="CANCELLED")
        state_path = runtime / "wf-1.json"
        state = json.loads(state_path.read_text(encoding="utf-8"))
        state.update(workflow_definition_version=6, workflow_name="wf_quick_update", status="cancelled",
                     execution={"project_knowledge": {"dispatch_claim": {"ref": "held"}}})
        state_path.write_text(json.dumps(state), encoding="utf-8")
        candidate = runtime / "wf-1-evidence" / "cycle1-selector.log"
        # Enrollment checks are not under test here: only the terminal label is forged over open work.
        with patch.object(knowledge_runtime, "knowledge_runtime_errors", return_value=[]), \
                redirect_stderr(io.StringIO()) as stderr:
            code = prune.main(["--root", str(self.root), "--workflow-id", "wf-1", "--apply"])
        self.assertEqual(code, 2, stderr.getvalue())
        self.assertIn("host cancellation entry is missing", stderr.getvalue())
        self.assertTrue(candidate.exists())

    def test_candidate_prune_imports_leave_no_script_bytecode(self) -> None:
        # Isolate the script directory so earlier tests cannot hide an import
        # side effect. Exercise the v6 branch even when history is refused.
        runtime = build_workspace(self.root)
        state_path = runtime / "wf-1.json"
        state = json.loads(state_path.read_text(encoding="utf-8"))
        state.update(workflow_definition_version=6, workflow_name="wf_quick_update")
        state_path.write_text(json.dumps(state), encoding="utf-8")
        scripts = self.root / "isolated-scripts"
        shutil.copytree(SCRIPT.parent, scripts, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        env = {key: value for key, value in os.environ.items()
               if key not in ("PYTHONDONTWRITEBYTECODE", "PYTHONPYCACHEPREFIX")}
        result = subprocess.run(
            [sys.executable, str(scripts / SCRIPT.name), "--root", str(self.root),
             "--workflow-id", "wf-1", "--apply"],
            env=env, capture_output=True, text=True, encoding="utf-8",
        )
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("v6 candidate retention", result.stderr)
        self.assertEqual(list(scripts.rglob("*.pyc")), [])
        self.assertTrue((runtime / "wf-1-evidence" / "cycle1-selector.log").exists())

    def test_nonterminal_workflow_is_refused(self) -> None:
        workflow_id = "wf-1"
        runtime = build_workspace(self.root, workflow_id, current_state="TESTING")
        result = run_prune(self.root, workflow_id, "--apply")
        self.assertEqual(result.returncode, 2)
        self.assertIn("not terminal", result.stderr)
        self.assertTrue((runtime / f"{workflow_id}-evidence" / "cycle1-selector.log").exists())

    def test_missing_state_file_is_refused(self) -> None:
        build_workspace(self.root, "wf-1")
        result = run_prune(self.root, "wf-unknown")
        self.assertEqual(result.returncode, 2)
        self.assertIn("not found", result.stderr)

    def test_default_is_dry_run_and_deletes_nothing(self) -> None:
        workflow_id = "wf-1"
        runtime = build_workspace(self.root, workflow_id)
        result = run_prune(self.root, workflow_id)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((runtime / f"{workflow_id}-evidence" / "cycle1-selector.log").exists())
        self.assertTrue((runtime / f"{workflow_id}-evidence" / ".venv" / "Scripts" / "python.exe").exists())
        self.assertIn("cycle1-selector.log", result.stdout)
        self.assertIn("[residue prune]", result.stdout)

    def test_references_outside_runtime_are_informational_never_deleted(self) -> None:
        workflow_id = "wf-1"
        build_workspace(self.root, workflow_id)
        outside = self.root / "outside-secret.txt"
        outside.write_text("must survive", encoding="utf-8")
        runtime = self.root / RUNTIME_REL
        state_path = runtime / f"{workflow_id}.json"
        state = json.loads(state_path.read_text(encoding="utf-8"))
        state["artifacts"]["escape"] = "outside-secret.txt"
        state_path.write_text(json.dumps(state), encoding="utf-8")
        result = run_prune(self.root, workflow_id, "--apply")
        # An existing workspace file outside runtime is scanned read-only and
        # ignored; it is neither kept, deleted, nor an error.
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(outside.exists())
        summary = json.loads(run_prune(self.root, workflow_id, "--json").stdout)
        self.assertNotIn(
            (self.root / "outside-secret.txt").as_posix(),
            [str(path) for path in summary["deleted"]],
        )
        self.assertGreaterEqual(summary["ignored_outside_references"], 1)

    def test_evidence_referenced_only_from_workspace_doc_is_kept(self) -> None:
        workflow_id = "wf-1"
        runtime = build_workspace(self.root, workflow_id)
        evidence = runtime / f"{workflow_id}-evidence"
        orphan = evidence / "summary-evidence.json"
        orphan.write_text("{}", encoding="utf-8")
        bridge = self.root / "final-summary.md"
        bridge.write_text(
            "see [evidence](.agents/orchestration/runtime/"
            f"{workflow_id}-evidence/summary-evidence.json)\n",
            encoding="utf-8",
        )
        state_path = runtime / f"{workflow_id}.json"
        state = json.loads(state_path.read_text(encoding="utf-8"))
        state["artifacts"]["final_report"] = "final-summary.md"
        state_path.write_text(json.dumps(state), encoding="utf-8")
        result = run_prune(self.root, workflow_id, "--apply")
        self.assertEqual(result.returncode, 0, result.stderr)
        # The evidence file is referenced only by a document outside runtime;
        # the read-only workspace scan must keep it.
        self.assertTrue(orphan.exists())

    def test_legacy_flat_layout_without_evidence_dir(self) -> None:
        workflow_id = "wf-flat"
        runtime = self.root / RUNTIME_REL
        runtime.mkdir(parents=True)
        (runtime / f"{workflow_id}-test-report.md").write_text("# report\n", encoding="utf-8")
        (runtime / f"{workflow_id}-cycle1-selector.log").write_text("stale", encoding="utf-8")
        (runtime / f"{workflow_id}.json").write_text(
            json.dumps(
                {
                    "workflow_id": workflow_id,
                    "current_state": "CANCELLED",
                    "status": "cancelled",
                    "artifacts": {"test_report": f".agents/orchestration/runtime/{workflow_id}-test-report.md"},
                }
            ),
            encoding="utf-8",
        )
        result = run_prune(self.root, workflow_id, "--apply")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((runtime / f"{workflow_id}-test-report.md").exists())
        self.assertTrue((runtime / f"{workflow_id}.json").exists())
        self.assertFalse((runtime / f"{workflow_id}-cycle1-selector.log").exists())

    def test_dispatch_metrics_file_is_never_a_prune_candidate_and_survives_apply(self) -> None:
        # CR-005: no runtime state references per-attempt telemetry, so the tool must keep it explicitly.
        workflow_id = "wf-1"
        runtime = build_workspace(self.root, workflow_id)
        metrics = runtime / f"{workflow_id}-evidence" / "dispatch-metrics.jsonl"
        metrics.write_text('{"cycle_token": "test-x"}\n', encoding="utf-8")
        relative = metrics.relative_to(self.root).as_posix()
        dry = run_prune(self.root, workflow_id, "--json")
        self.assertEqual(dry.returncode, 0, dry.stderr)
        summary = json.loads(dry.stdout)
        self.assertNotIn(relative, [item["path"] for item in summary["prune_candidates"]])
        self.assertIn(relative, summary["kept"])
        applied = run_prune(self.root, workflow_id, "--apply", "--json")
        self.assertEqual(applied.returncode, 0, applied.stderr)
        self.assertNotIn(relative, json.loads(applied.stdout)["deleted"])
        self.assertEqual(metrics.read_text(encoding="utf-8"), '{"cycle_token": "test-x"}\n')
        self.assertFalse((runtime / f"{workflow_id}-evidence" / "cycle1-selector.log").exists())

    def hub_state_with_handoff(self, runtime: Path, workflow_id: str, current_state: str) -> str:
        """Reference a saved Hub handoff by its full workspace-relative path; never reference the gap log."""
        handoff_ref = f".agents/orchestration/runtime/{workflow_id}-evidence/handoffs/exp_001.md"
        state_path = runtime / f"{workflow_id}.json"
        state = json.loads(state_path.read_text(encoding="utf-8"))
        state["current_state"] = current_state
        state["metadata"] = {"raw_context": {"agent_outputs": [{
            "context_hub": "explorer-evidence/v1", "record_id": "exp_001", "workflow_id": workflow_id,
            "producer_role": "explorer", "handoff_ref": handoff_ref}]}}
        state_path.write_text(json.dumps(state), encoding="utf-8")
        return handoff_ref

    def test_vp005_context_gap_log_and_referenced_handoff_survive_dry_run_and_apply(self) -> None:
        # REQ-022 / REQ-003: the gap log is unreferenced by any runtime state, yet must be kept like the metrics log.
        workflow_id = "wf-1"
        runtime = build_workspace(self.root, workflow_id)
        evidence = runtime / f"{workflow_id}-evidence"
        handoff_ref = self.hub_state_with_handoff(runtime, workflow_id, "COMPLETED")
        handoff = self.root / handoff_ref
        handoff.parent.mkdir(parents=True)
        handoff.write_bytes("exact \u00e9\r\nbytes\n".encode("utf-8"))
        gaps = evidence / "context-gaps.jsonl"
        gaps.write_text('{"dispatch": "planner-1", "type": "a", "quote": "q"}\n', encoding="utf-8")
        metrics = evidence / "dispatch-metrics.jsonl"
        metrics.write_text('{"cycle_token": "test-x"}\n', encoding="utf-8")
        protected = {path: path.read_bytes() for path in (handoff, gaps, metrics)}
        relatives = [path.relative_to(self.root).as_posix() for path in protected]
        obsolete = (evidence / "cycle1-selector.log").relative_to(self.root).as_posix()
        self.assertNotIn("context-gaps.jsonl", (runtime / f"{workflow_id}.json").read_text(encoding="utf-8"))

        dry = run_prune(self.root, workflow_id, "--json")
        self.assertEqual(dry.returncode, 0, dry.stderr)
        summary = json.loads(dry.stdout)
        candidates = [item["path"] for item in summary["prune_candidates"]]
        for relative in relatives:
            self.assertNotIn(relative, candidates)
            self.assertIn(relative, summary["kept"])
        self.assertIn(obsolete, candidates)

        applied = run_prune(self.root, workflow_id, "--apply", "--json")
        self.assertEqual(applied.returncode, 0, applied.stderr)
        deleted = json.loads(applied.stdout)["deleted"]
        for relative in relatives:
            self.assertNotIn(relative, deleted)
        for path, content in protected.items():
            self.assertEqual(path.read_bytes(), content)
        self.assertFalse((evidence / "cycle1-selector.log").exists())

    def test_vp005_nonterminal_workflow_with_hub_artifacts_is_still_refused(self) -> None:
        workflow_id = "wf-1"
        runtime = build_workspace(self.root, workflow_id, current_state="TESTING")
        evidence = runtime / f"{workflow_id}-evidence"
        handoff = self.root / self.hub_state_with_handoff(runtime, workflow_id, "TESTING")
        handoff.parent.mkdir(parents=True)
        handoff.write_text("handoff\n", encoding="utf-8")
        gaps = evidence / "context-gaps.jsonl"
        gaps.write_text("{}\n", encoding="utf-8")
        result = run_prune(self.root, workflow_id, "--apply")
        self.assertEqual(result.returncode, 2)
        self.assertIn("not terminal", result.stderr)
        for path in (handoff, gaps, evidence / "cycle1-selector.log"):
            self.assertTrue(path.exists())


    def test_latest_advisor_html_is_kept_but_unrelated_html_is_prune_eligible(self) -> None:
        workflow_id = "wf-1"
        runtime = build_workspace(self.root, workflow_id)
        evidence = runtime / f"{workflow_id}-evidence"
        latest = evidence / "advisor-reconciliation-report.html"
        other = evidence / "old-report.html"
        latest.write_text("<html>latest</html>", encoding="utf-8")
        other.write_text("<html>old</html>", encoding="utf-8")
        relative_latest = latest.relative_to(self.root).as_posix()
        relative_other = other.relative_to(self.root).as_posix()
        dry = run_prune(self.root, workflow_id, "--json")
        self.assertEqual(dry.returncode, 0, dry.stderr)
        result = json.loads(dry.stdout)
        self.assertIn(relative_latest, result["kept"])
        self.assertNotIn(relative_latest, [item["path"] for item in result["prune_candidates"]])
        self.assertIn(relative_other, [item["path"] for item in result["prune_candidates"]])
        applied = run_prune(self.root, workflow_id, "--apply", "--json")
        self.assertEqual(applied.returncode, 0, applied.stderr)
        self.assertEqual(latest.read_text(encoding="utf-8"), "<html>latest</html>")
        self.assertFalse(other.exists())



if __name__ == "__main__":
    unittest.main()
