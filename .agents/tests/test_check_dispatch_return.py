"""Tests for check_dispatch_return.py stage-return verdicts on synthetic runtime states."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check_dispatch_return.py"
BASE_NOW = "2026-10-24T12:00:00+00:00"


def minutes_ago(minutes: float) -> str:
    from datetime import datetime, timedelta, timezone

    moment = datetime.fromisoformat(BASE_NOW) - timedelta(minutes=minutes)
    return moment.isoformat()


def build_state(
    current_state: str,
    dispatch_return: dict | None = None,
    stage_clock: dict | None = None,
) -> dict:
    execution = {
        "retry_count": 0,
        "review_cycle": 0,
        "max_review_cycles": 3,
        "blocker": None,
    }
    if dispatch_return is not None:
        execution["dispatch_return"] = dispatch_return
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
        "history": [],
    }


def dispatch_return_block(token: str = "tok-1", **overrides) -> dict:
    block = {
        "cycle_token": token,
        "handle": "tracked_task",
        "wait_started_at": minutes_ago(5),
        "status": "waiting",
    }
    block.update(overrides)
    return block


def sidecar(token: str, phase: str = "running", updated_minutes_ago: float = 3.0) -> dict:
    return {
        "cycle_token": token,
        "phase": phase,
        "updated_at": minutes_ago(updated_minutes_ago),
    }


class DispatchReturnTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.runtime_dir = self.root / ".agents" / "orchestration" / "runtime"
        self.runtime_dir.mkdir(parents=True)
        self.state_path = self.runtime_dir / "wf-test.json"
        self.evidence_dir = self.runtime_dir / "wf-test-evidence"
        self.evidence_dir.mkdir()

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

    def write_evidence(self, name: str, payload) -> None:
        if isinstance(payload, str):
            (self.evidence_dir / name).write_text(payload, encoding="utf-8")
        else:
            (self.evidence_dir / name).write_text(json.dumps(payload), encoding="utf-8")

    def verdict(self, result: subprocess.CompletedProcess) -> dict:
        return json.loads(result.stdout)


class DeliveredTests(DispatchReturnTestCase):
    def test_delivered_via_test_report_json(self) -> None:
        self.write_state(build_state("TESTING", dispatch_return=dispatch_return_block("tok-1")))
        self.write_evidence("test-report.json", {"status": "passed", "cycle_token": "tok-1"})
        result = self.run_check()
        self.assertEqual(result.returncode, 0, result.stderr)
        verdict = self.verdict(result)
        self.assertEqual(verdict["verdict"], "delivered")
        self.assertEqual(verdict["report"]["delivered_by"], "test-report.json")
        self.assertIn("proceed", verdict["recommendation"])

    def test_delivered_via_pre_report_fenced_yaml(self) -> None:
        self.write_state(build_state(
            "PRE_IMPLEMENT_TESTING", dispatch_return=dispatch_return_block("tok-2")))
        self.write_evidence("pre-test-report.md", (
            "# Pre test report\n\n"
            "```yaml\n"
            "pre_test_report:\n"
            "  status: ready\n"
            "  cycle_token: tok-2\n"
            "  observations: []\n"
            "```\n"
        ))
        result = self.run_check()
        self.assertEqual(result.returncode, 0, result.stderr)
        verdict = self.verdict(result)
        self.assertEqual(verdict["verdict"], "delivered")
        self.assertEqual(verdict["report"]["delivered_by"], "pre-test-report.md")

    def test_report_wins_over_stale_sidecar(self) -> None:
        self.write_state(build_state("TESTING", dispatch_return=dispatch_return_block("tok-3")))
        self.write_evidence("cycle-state.json", sidecar("tok-old"))
        self.write_evidence("test-report.json", {"status": "blocked", "cycle_token": "tok-3"})
        result = self.run_check()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.verdict(result)["verdict"], "delivered")

    def test_superseded_identical_report_is_not_delivered(self) -> None:
        # The incident shape: the round-1 report is still on disk with different
        # identity; mtime/content similarity must never count as delivery.
        self.write_state(build_state("TESTING", dispatch_return=dispatch_return_block("tok-4")))
        self.write_evidence("test-report.json", {
            "status": "blocked",
            "failures": [{"classification": "environment_or_tooling"}],
            "cycle_token": "tok-round1",
        })
        result = self.run_check()
        self.assertEqual(result.returncode, 3, result.stderr)
        verdict = self.verdict(result)
        self.assertEqual(verdict["verdict"], "stale_leftover")
        self.assertIn("superseded", verdict["recommendation"].lower())


class PreTokenSpellingTests(DispatchReturnTestCase):
    """PRE-O-017 / VP-011: the PRE scalar is compared decoded, never by prefix."""

    def check_lines(self, *lines: str) -> subprocess.CompletedProcess:
        self.write_state(build_state("PRE_IMPLEMENT_TESTING", dispatch_return=dispatch_return_block("tok-2")))
        body = "".join(f"  {line}\n" for line in lines)
        self.write_evidence("pre-test-report.md", f"```yaml\npre_test_report:\n  status: ready\n{body}```\n")
        return self.run_check()

    def test_pre_o_017_current_token_spellings_deliver(self) -> None:
        for spelling in ("tok-2", "'tok-2'", '"tok-2"', "tok-2 # cycle", "'tok-2' # cycle", '"tok-2"  # cycle'):
            with self.subTest(spelling=spelling):
                result = self.check_lines(f"cycle_token: {spelling}")
                self.assertEqual(self.verdict(result)["verdict"], "delivered", result.stdout)
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_pre_o_017_old_missing_or_malformed_tokens_never_deliver(self) -> None:
        with self.subTest(case="quoted prior token"):
            report = self.check_lines('cycle_token: "tok-1"')
            self.assertEqual(self.verdict(report)["verdict"], "stale_leftover", report.stdout)
        cases = {"missing": [], "conflicting": ["cycle_token: tok-2", "cycle_token: tok-1"],
                 "unclosed": ['cycle_token: "tok-2'], "junk suffix": ["cycle_token: tok-2 junk"],
                 "junk after quote": ['cycle_token: "tok-2" junk'],
                 "malformed plus valid": ["cycle_token: tok-2", 'cycle_token: "tok-2'],
                 "suffixed plus valid": ["cycle_token: tok-2", "cycle_token: tok-2 junk"]}
        for label, lines in cases.items():
            with self.subTest(case=label):
                result = self.check_lines(*lines)
                self.assertNotEqual(self.verdict(result)["verdict"], "delivered", result.stdout)
                self.assertEqual(result.returncode, 3, result.stderr)
                self.assertEqual(json.loads(self.state_path.read_text(encoding="utf-8"))
                                 ["execution"]["dispatch_return"]["cycle_token"], "tok-2")

    def check_fences(self, *bodies: str) -> subprocess.CompletedProcess:
        self.write_state(build_state("PRE_IMPLEMENT_TESTING", dispatch_return=dispatch_return_block("tok-2")))
        self.write_evidence("pre-test-report.md", "".join(
            f"```yaml\npre_test_report:\n  status: ready\n{body}```\n" for body in bodies))
        return self.run_check()

    def test_cr_015_a_tokenless_fence_beside_a_valid_one_never_delivers(self) -> None:
        token = "  cycle_token: tok-2\n"
        for label, bodies in (("tokenless first", ("", token)), ("tokenless last", (token, ""))):
            with self.subTest(order=label):
                result = self.check_fences(*bodies)
                self.assertNotEqual(self.verdict(result)["verdict"], "delivered", result.stdout)
                self.assertEqual(result.returncode, 3, result.stderr)
        result = self.check_fences(token, token)
        self.assertEqual(self.verdict(result)["verdict"], "delivered", result.stdout)

    def test_pre_o_017_json_token_comparison_is_unchanged(self) -> None:
        self.write_state(build_state("TESTING", dispatch_return=dispatch_return_block("tok-2")))
        self.write_evidence("test-report.json", {"cycle_token": "'tok-2'"})
        self.assertEqual(self.verdict(self.run_check())["verdict"], "stale_leftover")
        self.write_evidence("test-report.json", {"cycle_token": "tok-2"})
        self.assertEqual(self.verdict(self.run_check())["verdict"], "delivered")


class WaitingTests(DispatchReturnTestCase):
    def test_in_progress_fresh_sidecar(self) -> None:
        self.write_state(build_state("TESTING", dispatch_return=dispatch_return_block("tok-5")))
        self.write_evidence("cycle-state.json", sidecar("tok-5", "running", 3.0))
        result = self.run_check()
        self.assertEqual(result.returncode, 3, result.stderr)
        verdict = self.verdict(result)
        self.assertEqual(verdict["verdict"], "in_progress")
        self.assertTrue(verdict["sidecar"]["fresh"])
        self.assertEqual(verdict["sidecar"]["phase"], "running")

    def test_in_progress_stale_sidecar_flags_stale(self) -> None:
        self.write_state(build_state("TESTING", dispatch_return=dispatch_return_block("tok-6")))
        self.write_evidence("cycle-state.json", sidecar("tok-6", "running", 30.0))
        result = self.run_check()
        self.assertEqual(result.returncode, 3, result.stderr)
        verdict = self.verdict(result)
        self.assertEqual(verdict["verdict"], "in_progress")
        self.assertFalse(verdict["sidecar"]["fresh"])
        self.assertIn("STALE", verdict["recommendation"])

    def test_not_started_when_no_evidence(self) -> None:
        self.write_state(build_state("TESTING", dispatch_return=dispatch_return_block("tok-7")))
        result = self.run_check()
        self.assertEqual(result.returncode, 3, result.stderr)
        verdict = self.verdict(result)
        self.assertEqual(verdict["verdict"], "not_started")

    def test_stale_leftover_when_all_tokens_superseded(self) -> None:
        self.write_state(build_state("TESTING", dispatch_return=dispatch_return_block("tok-8")))
        self.write_evidence("cycle-state.json", sidecar("tok-old"))
        self.write_evidence("test-report.json", {"status": "blocked", "cycle_token": "tok-old"})
        result = self.run_check()
        self.assertEqual(result.returncode, 3, result.stderr)
        self.assertEqual(self.verdict(result)["verdict"], "stale_leftover")

    def test_budget_defaults_from_effective_slo(self) -> None:
        self.write_state(build_state(
            "TESTING",
            dispatch_return=dispatch_return_block("tok-9"),
            stage_clock={"state": "TESTING", "dispatched_at": minutes_ago(5),
                         "slo_minutes": 45, "slo_scope_reason": "approved scope"},
        ))
        self.write_evidence("cycle-state.json", sidecar("tok-9"))
        result = self.run_check()
        self.assertEqual(result.returncode, 3, result.stderr)
        budget = self.verdict(result)["budget"]
        self.assertEqual(budget["wait_budget_minutes"], 45)
        self.assertEqual(budget["hard_cap_minutes"], 90)

    def test_budget_falls_back_to_default_slo(self) -> None:
        self.write_state(build_state("TESTING", dispatch_return=dispatch_return_block("tok-10")))
        self.write_evidence("cycle-state.json", sidecar("tok-10"))
        result = self.run_check()
        self.assertEqual(result.returncode, 3, result.stderr)
        budget = self.verdict(result)["budget"]
        self.assertEqual(budget["wait_budget_minutes"], 20)
        self.assertEqual(budget["hard_cap_minutes"], 40)

    def test_waited_minutes_recorded(self) -> None:
        self.write_state(build_state(
            "TESTING", dispatch_return=dispatch_return_block("tok-11", wait_started_at=minutes_ago(12))))
        self.write_evidence("cycle-state.json", sidecar("tok-11"))
        result = self.run_check()
        self.assertEqual(result.returncode, 3, result.stderr)
        self.assertEqual(self.verdict(result)["waited_minutes"], 12.0)

    def test_not_started_past_budget_recommends_triage(self) -> None:
        self.write_state(build_state(
            "TESTING",
            dispatch_return=dispatch_return_block("tok-17", wait_started_at=minutes_ago(25)),
        ))
        result = self.run_check()
        self.assertEqual(result.returncode, 3, result.stderr)
        verdict = self.verdict(result)
        self.assertEqual(verdict["verdict"], "not_started")
        self.assertIn("triage", verdict["recommendation"])

    def test_stale_leftover_past_budget_recommends_triage(self) -> None:
        self.write_state(build_state(
            "TESTING",
            dispatch_return=dispatch_return_block("tok-18", wait_started_at=minutes_ago(25)),
        ))
        self.write_evidence("test-report.json", {"status": "blocked", "cycle_token": "tok-old"})
        result = self.run_check()
        self.assertEqual(result.returncode, 3, result.stderr)
        self.assertIn("triage", self.verdict(result)["recommendation"])

    def test_fresh_sidecar_past_budget_flags_budget_boundary(self) -> None:
        self.write_state(build_state(
            "TESTING",
            dispatch_return=dispatch_return_block("tok-19", wait_started_at=minutes_ago(25)),
        ))
        self.write_evidence("cycle-state.json", sidecar("tok-19", "running", 3.0))
        result = self.run_check()
        self.assertEqual(result.returncode, 3, result.stderr)
        verdict = self.verdict(result)
        self.assertEqual(verdict["verdict"], "in_progress")
        self.assertTrue(verdict["sidecar"]["fresh"])
        self.assertIn("past the wait budget", verdict["recommendation"])

    def test_boundary_waited_equals_budget_recommends_triage(self) -> None:
        self.write_state(build_state(
            "TESTING",
            dispatch_return=dispatch_return_block("tok-20", wait_started_at=minutes_ago(20)),
        ))
        result = self.run_check()
        self.assertEqual(result.returncode, 3, result.stderr)
        verdict = self.verdict(result)
        self.assertEqual(verdict["verdict"], "not_started")
        self.assertIn("triage", verdict["recommendation"])

    def test_stale_sidecar_past_budget_recommends_triage(self) -> None:
        self.write_state(build_state(
            "TESTING",
            dispatch_return=dispatch_return_block("tok-21", wait_started_at=minutes_ago(25)),
        ))
        self.write_evidence("cycle-state.json", sidecar("tok-21", "running", 30.0))
        result = self.run_check()
        self.assertEqual(result.returncode, 3, result.stderr)
        verdict = self.verdict(result)
        self.assertEqual(verdict["verdict"], "in_progress")
        self.assertFalse(verdict["sidecar"]["fresh"])
        self.assertIn("triage", verdict["recommendation"])


class UnknownAndUnmonitoredTests(DispatchReturnTestCase):
    def test_missing_dispatch_return_is_unknown_with_warning(self) -> None:
        self.write_state(build_state("TESTING"))
        result = self.run_check()
        self.assertEqual(result.returncode, 3, result.stderr)
        verdict = self.verdict(result)
        self.assertEqual(verdict["verdict"], "unknown")
        self.assertTrue(any("dispatch_return" in warning for warning in verdict["warnings"]))

    def test_cycle_token_argument_overrides_missing_block(self) -> None:
        self.write_state(build_state("TESTING"))
        self.write_evidence("test-report.json", {"status": "passed", "cycle_token": "tok-manual"})
        result = self.run_check("--cycle-token", "tok-manual")
        self.assertEqual(result.returncode, 0, result.stderr)
        verdict = self.verdict(result)
        self.assertEqual(verdict["verdict"], "delivered")
        self.assertEqual(verdict["token_source"], "argument")

    def test_implementation_state_is_unmonitored(self) -> None:
        self.write_state(build_state("IMPLEMENTATION"))
        result = self.run_check()
        self.assertEqual(result.returncode, 3, result.stderr)
        verdict = self.verdict(result)
        self.assertEqual(verdict["verdict"], "unmonitored")
        self.assertFalse(verdict["monitored"])


class RefusalAndErrorTests(DispatchReturnTestCase):
    def test_missing_state_file_refuses(self) -> None:
        result = self.run_check()
        self.assertEqual(result.returncode, 2)
        self.assertIn("refused", result.stderr)

    def test_unsafe_workflow_id_refuses(self) -> None:
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "--root", str(self.root),
             "--workflow-id", "../escape", "--now", BASE_NOW, "--json"],
            capture_output=True, text=True, encoding="utf-8",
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
            capture_output=True, text=True, encoding="utf-8",
        )
        self.assertEqual(result.returncode, 2)

    def test_out_of_range_wait_seconds_refuses(self) -> None:
        self.write_state(build_state("TESTING"))
        result = self.run_check("--wait-seconds", "301")
        self.assertEqual(result.returncode, 2)
        self.assertIn("refused", result.stderr)

    def test_blank_cycle_token_refuses(self) -> None:
        self.write_state(build_state("TESTING"))
        result = self.run_check("--cycle-token", "  ")
        self.assertEqual(result.returncode, 2)
        self.assertIn("refused", result.stderr)

    def test_malformed_test_report_is_data_error(self) -> None:
        self.write_state(build_state("TESTING", dispatch_return=dispatch_return_block("tok-12")))
        self.write_evidence("test-report.json", "{not json")
        result = self.run_check()
        self.assertEqual(result.returncode, 1)
        verdict = self.verdict(result)
        self.assertEqual(verdict["verdict"], "unknown")
        self.assertTrue(any("test-report.json" in error for error in verdict["errors"]))

    def test_malformed_sidecar_is_data_error(self) -> None:
        self.write_state(build_state("TESTING", dispatch_return=dispatch_return_block("tok-13")))
        self.write_evidence("cycle-state.json", "{not json")
        result = self.run_check()
        self.assertEqual(result.returncode, 1)
        self.assertTrue(any("cycle-state.json" in error for error in self.verdict(result)["errors"]))

    def test_negative_sidecar_age_is_data_error(self) -> None:
        self.write_state(build_state("TESTING", dispatch_return=dispatch_return_block("tok-14")))
        self.write_evidence("cycle-state.json", sidecar("tok-14", "running", -30.0))
        result = self.run_check()
        self.assertEqual(result.returncode, 1)
        self.assertTrue(any("negative sidecar age" in error for error in self.verdict(result)["errors"]))

    def test_sidecar_written_within_the_current_second_is_in_progress(self) -> None:
        # tester_stage truncates --now to whole seconds; updated_at may keep microseconds.
        self.write_state(build_state("TESTING", dispatch_return=dispatch_return_block("tok-23")))
        self.write_evidence("cycle-state.json",
                            {**sidecar("tok-23"), "updated_at": "2026-10-24T12:00:00.999999+00:00"})
        result = self.run_check()
        self.assertEqual(result.returncode, 3, result.stdout)
        verdict = self.verdict(result)
        self.assertEqual(verdict["verdict"], "in_progress")
        self.assertTrue(verdict["sidecar"]["fresh"])
        self.assertEqual(verdict["sidecar"]["age_minutes"], 0.0)

    def test_sidecar_one_second_in_the_future_is_data_error(self) -> None:
        self.write_state(build_state("TESTING", dispatch_return=dispatch_return_block("tok-24")))
        self.write_evidence("cycle-state.json",
                            {**sidecar("tok-24"), "updated_at": "2026-10-24T12:00:01+00:00"})
        result = self.run_check()
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertTrue(any("negative sidecar age" in error for error in self.verdict(result)["errors"]))


class WaitLoopTests(DispatchReturnTestCase):
    def test_bounded_wait_delivers_when_report_appears(self) -> None:
        self.write_state(build_state("TESTING", dispatch_return=dispatch_return_block("tok-15")))

        def write_late_report() -> None:
            self.write_evidence("test-report.json", {"status": "passed", "cycle_token": "tok-15"})

        timer = threading.Timer(1.0, write_late_report)
        timer.start()
        self.addCleanup(timer.cancel)
        result = self.run_check("--wait-seconds", "8")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.verdict(result)["verdict"], "delivered")

    def test_bounded_wait_times_out_still_waiting(self) -> None:
        self.write_state(build_state("TESTING", dispatch_return=dispatch_return_block("tok-16")))
        self.write_evidence("cycle-state.json", sidecar("tok-16"))
        result = self.run_check("--wait-seconds", "1")
        self.assertEqual(result.returncode, 3, result.stderr)
        self.assertEqual(self.verdict(result)["verdict"], "in_progress")


if __name__ == "__main__":
    unittest.main()
