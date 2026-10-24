"""Tests for check_stage_clock.py wall-clock SLO verdicts on synthetic runtime states."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check_stage_clock.py"
BASE_NOW = "2026-10-24T12:00:00+00:00"


def minutes_ago(minutes: float) -> str:
    from datetime import datetime, timedelta, timezone

    moment = datetime.fromisoformat(BASE_NOW) - timedelta(minutes=minutes)
    return moment.isoformat()


def build_state(
    current_state: str,
    stage_clock: dict | None = None,
    history: list[dict] | None = None,
) -> dict:
    execution = {
        "retry_count": 0,
        "review_cycle": 0,
        "max_review_cycles": 3,
        "blocker": None,
    }
    if stage_clock is not None:
        execution["stage_clock"] = stage_clock
    return {
        "runtime_schema_version": 1,
        "workflow_definition_version": 3,
        "workflow_id": "wf-test",
        "workflow_name": "wf_test",
        "status": "running",
        "current_state": current_state,
        "previous_state": None,
        "active_agent": "tester",
        "execution": execution,
        "history": history or [],
    }


class StageClockTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.runtime_dir = self.root / ".agents" / "orchestration" / "runtime"
        self.runtime_dir.mkdir(parents=True)
        self.state_path = self.runtime_dir / "wf-test.json"

    def run_check(self, *extra_args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(SCRIPT), "--root", str(self.root), "--workflow-id", "wf-test",
             "--now", BASE_NOW, "--json", *extra_args],
            capture_output=True,
            text=True,
            encoding="utf-8",
        )

    def write_state(self, state: dict) -> None:
        self.state_path.write_text(json.dumps(state), encoding="utf-8")

    def verdict(self, result: subprocess.CompletedProcess) -> dict:
        return json.loads(result.stdout)


class WithinSloTests(StageClockTestCase):
    def test_pre_within_default_slo(self) -> None:
        self.write_state(build_state(
            "PRE_IMPLEMENT_TESTING",
            stage_clock={"state": "PRE_IMPLEMENT_TESTING",
                         "dispatched_at": minutes_ago(25), "slo_minutes": None},
        ))
        result = self.run_check()
        self.assertEqual(result.returncode, 0, result.stderr)
        verdict = self.verdict(result)
        self.assertEqual(verdict["status"], "within_slo")
        self.assertEqual(verdict["effective_slo_minutes"], 30)
        self.assertEqual(verdict["start_source"], "stage_clock")

    def test_testing_within_default_slo(self) -> None:
        self.write_state(build_state(
            "TESTING",
            stage_clock={"state": "TESTING", "dispatched_at": minutes_ago(15)},
        ))
        result = self.run_check()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.verdict(result)["effective_slo_minutes"], 20)

    def test_valid_scope_extension_raises_effective_slo(self) -> None:
        self.write_state(build_state(
            "TESTING",
            stage_clock={"state": "TESTING", "dispatched_at": minutes_ago(35),
                         "slo_minutes": 45,
                         "slo_scope_reason": "approved VP-001..VP-012 verification scope"},
        ))
        result = self.run_check()
        self.assertEqual(result.returncode, 0, result.stderr)
        verdict = self.verdict(result)
        self.assertEqual(verdict["status"], "within_slo")
        self.assertEqual(verdict["effective_slo_minutes"], 45)
        self.assertEqual(verdict["recorded_slo_minutes"], 45)


class ExceededTests(StageClockTestCase):
    def test_pre_exceeded(self) -> None:
        self.write_state(build_state(
            "PRE_IMPLEMENT_TESTING",
            stage_clock={"state": "PRE_IMPLEMENT_TESTING",
                         "dispatched_at": minutes_ago(31)},
        ))
        result = self.run_check()
        self.assertEqual(result.returncode, 0, result.stderr)
        verdict = self.verdict(result)
        self.assertEqual(verdict["status"], "exceeded")
        self.assertEqual(verdict["default_slo_minutes"], 30)
        self.assertIn("surface_to_user", verdict["recommendation"])

    def test_testing_exceeded(self) -> None:
        self.write_state(build_state(
            "TESTING",
            stage_clock={"state": "TESTING", "dispatched_at": minutes_ago(21)},
        ))
        result = self.run_check()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.verdict(result)["status"], "exceeded")

    def test_below_default_recording_is_ignored(self) -> None:
        self.write_state(build_state(
            "TESTING",
            stage_clock={"state": "TESTING", "dispatched_at": minutes_ago(25),
                         "slo_minutes": 10, "slo_scope_reason": "small fix"},
        ))
        result = self.run_check()
        self.assertEqual(result.returncode, 0, result.stderr)
        verdict = self.verdict(result)
        self.assertEqual(verdict["status"], "exceeded")
        self.assertEqual(verdict["effective_slo_minutes"], 20)
        self.assertTrue(any("below the default" in warning for warning in verdict["warnings"]))

    def test_scope_extension_without_reason_warns(self) -> None:
        self.write_state(build_state(
            "TESTING",
            stage_clock={"state": "TESTING", "dispatched_at": minutes_ago(21),
                         "slo_minutes": 45},
        ))
        result = self.run_check()
        self.assertEqual(result.returncode, 0, result.stderr)
        verdict = self.verdict(result)
        self.assertEqual(verdict["status"], "within_slo")
        self.assertTrue(
            any("slo_scope_reason" in warning for warning in verdict["warnings"])
        )

    def test_elapsed_uses_returned_at_when_present(self) -> None:
        self.write_state(build_state(
            "TESTING",
            stage_clock={"state": "TESTING", "dispatched_at": minutes_ago(60),
                         "returned_at": minutes_ago(15)},
        ))
        result = self.run_check()
        self.assertEqual(result.returncode, 0, result.stderr)
        verdict = self.verdict(result)
        self.assertEqual(verdict["status"], "exceeded")
        self.assertEqual(verdict["elapsed_minutes"], 45.0)


class FallbackTests(StageClockTestCase):
    def test_history_fallback_when_stage_clock_missing(self) -> None:
        self.write_state(build_state(
            "TESTING",
            history=[{"at": minutes_ago(21), "from": "IMPLEMENTATION",
                      "event": "implementation_ready", "to": "TESTING"}],
        ))
        result = self.run_check()
        self.assertEqual(result.returncode, 0, result.stderr)
        verdict = self.verdict(result)
        self.assertEqual(verdict["status"], "exceeded")
        self.assertEqual(verdict["start_source"], "history")

    def test_history_fallback_uses_newest_matching_entry(self) -> None:
        self.write_state(build_state(
            "TESTING",
            history=[
                {"at": minutes_ago(120), "from": "IMPLEMENTATION",
                 "event": "implementation_ready", "to": "TESTING"},
                {"at": minutes_ago(5), "from": "TESTING",
                 "event": "test_artifact_failure", "to": "TESTING"},
            ],
        ))
        result = self.run_check()
        self.assertEqual(result.returncode, 0, result.stderr)
        verdict = self.verdict(result)
        self.assertEqual(verdict["status"], "within_slo")
        self.assertEqual(verdict["elapsed_minutes"], 5.0)

    def test_no_clock_and_no_history_is_unknown(self) -> None:
        self.write_state(build_state("TESTING"))
        result = self.run_check()
        self.assertEqual(result.returncode, 0, result.stderr)
        verdict = self.verdict(result)
        self.assertEqual(verdict["status"], "unknown")
        self.assertEqual(verdict["start_source"], None)

    def test_timezone_offsets_are_compared_correctly(self) -> None:
        # 18:30+07:00 == 11:30 UTC, so 30 minutes before BASE_NOW.
        self.write_state(build_state(
            "PRE_IMPLEMENT_TESTING",
            stage_clock={"state": "PRE_IMPLEMENT_TESTING",
                         "dispatched_at": "2026-10-24T18:30:00+07:00"},
        ))
        result = self.run_check()
        self.assertEqual(result.returncode, 0, result.stderr)
        verdict = self.verdict(result)
        self.assertEqual(verdict["status"], "within_slo")
        self.assertEqual(verdict["elapsed_minutes"], 30.0)

    def test_naive_timestamp_assumes_utc_with_warning(self) -> None:
        self.write_state(build_state(
            "TESTING",
            stage_clock={"state": "TESTING", "dispatched_at": "2026-10-24T11:50:00"},
        ))
        result = self.run_check()
        self.assertEqual(result.returncode, 0, result.stderr)
        verdict = self.verdict(result)
        self.assertEqual(verdict["status"], "within_slo")
        self.assertTrue(any("assuming UTC" in warning for warning in verdict["warnings"]))


class UnmonitoredTests(StageClockTestCase):
    def test_implementation_state_is_unmonitored(self) -> None:
        self.write_state(build_state("IMPLEMENTATION"))
        result = self.run_check()
        self.assertEqual(result.returncode, 0, result.stderr)
        verdict = self.verdict(result)
        self.assertEqual(verdict["status"], "unmonitored")
        self.assertFalse(verdict["monitored"])

    def test_terminal_state_is_unmonitored(self) -> None:
        self.write_state(build_state("COMPLETED"))
        result = self.run_check()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.verdict(result)["status"], "unmonitored")


class RefusalAndErrorTests(StageClockTestCase):
    def test_missing_state_file_refuses(self) -> None:
        result = self.run_check()
        self.assertEqual(result.returncode, 2)
        self.assertIn("refused", result.stderr)

    def test_unsafe_workflow_id_refuses(self) -> None:
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "--root", str(self.root),
             "--workflow-id", "../escape", "--now", BASE_NOW, "--json"],
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("refused", result.stderr)

    def test_unparseable_state_refuses(self) -> None:
        self.state_path.write_text("{not json", encoding="utf-8")
        result = self.run_check()
        self.assertEqual(result.returncode, 2)
        self.assertIn("refused", result.stderr)

    def test_invalid_now_refuses(self) -> None:
        self.write_state(build_state("TESTING"))
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "--root", str(self.root),
             "--workflow-id", "wf-test", "--now", "not-a-timestamp", "--json"],
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        self.assertEqual(result.returncode, 2)

    def test_malformed_dispatched_at_is_data_error(self) -> None:
        self.write_state(build_state(
            "TESTING",
            stage_clock={"state": "TESTING", "dispatched_at": "yesterday-ish"},
        ))
        result = self.run_check()
        self.assertEqual(result.returncode, 1)
        verdict = self.verdict(result)
        self.assertEqual(verdict["status"], "unknown")

    def test_negative_elapsed_is_data_error(self) -> None:
        self.write_state(build_state(
            "TESTING",
            stage_clock={"state": "TESTING", "dispatched_at": minutes_ago(-30)},
        ))
        result = self.run_check()
        self.assertEqual(result.returncode, 1)
        verdict = self.verdict(result)
        self.assertEqual(verdict["status"], "unknown")
        self.assertTrue(any("negative elapsed" in error for error in verdict["errors"]))


if __name__ == "__main__":
    unittest.main()
