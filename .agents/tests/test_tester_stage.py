"""Spec-first tests for tester_stage.py open / close / summary.

Covers VP-001..VP-008 (fixtures O1, O2, M1, S1). The script is invoked only by subprocess against a tempfile
workspace; the live runtime directory is never touched.
"""
from __future__ import annotations

import copy
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / ".agents/scripts"
sys.path.insert(0, str(SCRIPTS))
from workflow_definition import default_live_enabled

NOW = "2026-10-24T12:00:00+00:00"
USAGE_KEYS = ("input_tokens", "cached_input_tokens", "output_tokens", "reasoning_tokens", "total_tokens", "cost")
# Runs tester_stage.py with only the runtime-state replace made to fail (CR-003). The script itself is
# untouched: the wrapper patches os.replace in the child process, so validate_runtime_state.py still runs normally.
FAIL_STATE_REPLACE = (
    "import os, runpy, sys\n"
    "real = os.replace\n"
    "def replace(src, dst, *args, **kwargs):\n"
    "    if os.path.basename(str(dst)) == 'wf-test.json':\n"
    "        raise PermissionError(13, 'simulated state replace failure')\n"
    "    return real(src, dst, *args, **kwargs)\n"
    "os.replace = replace\n"
    "sys.argv = sys.argv[1:]\n"
    "sys.path.insert(0, os.path.dirname(sys.argv[0]))\n"
    "runpy.run_path(sys.argv[0], run_name='__main__')\n"
)


def run_script(command):
    return subprocess.run(command, capture_output=True, text=True, encoding="utf-8", cwd=str(ROOT))


class StageFixture(unittest.TestCase):
    """Builds fixture O1 (TESTING) in a temp workspace; `to_pre()` converts it to O2."""

    def setUp(self):
        self.build()

    def build(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        orchestration = self.root / ".agents/orchestration"
        orchestration.mkdir(parents=True)
        shutil.copytree(ROOT / ".agents/orchestration/wf_feature_development",
                        orchestration / "wf_feature_development")
        shutil.copy2(ROOT / ".agents/orchestration/runtime-state.common.schema.json", orchestration)
        template = (orchestration / "wf_feature_development/state-model.md").read_text(encoding="utf-8")
        self.state = json.loads(re.search(r"## Runtime state template[\s\S]*?```json\n([\s\S]*?)\n```",
                                          template).group(1))
        self.state.update(workflow_id="wf-test", current_state="TESTING", previous_state="IMPLEMENTATION",
                          active_agent="tester", status="running")
        self.state["approval"].update(status="approved", approved_scope=["src/a.py"])
        self.state["testing"]["source_state"] = "IMPLEMENTATION"
        self.state["metadata"]["updated_at"] = NOW
        self.refs = {name: f"plan/{name}.md" for name in ("spec", "implementation_plan", "tasks", "verification_plan")}
        (self.root / "plan").mkdir()
        for path in self.refs.values():
            (self.root / path).write_text("REQ-001 VP-001 TASK-001\n", encoding="utf-8")
        self.state["artifacts"].update(self.refs)
        self.state["artifacts"].update(test_execution_plan="plan/execution.json",
                                       implementation_report="plan/report.md")
        (self.root / "plan/report.md").write_text("implementation report\n", encoding="utf-8")
        self.plan = self.root / "plan/execution.json"
        self.write_plan({"verification_plan_ref": self.refs["verification_plan"],
                         "source_change_ref": "plan/report.md", "testing_source_state": "IMPLEMENTATION",
                         "scope_mode": "focused",
                         "selected_cases": {"direct": ["VP-001"], "impacted_regression": [], "conditional": []},
                         "decisions": [{"case_id": "VP-001", "mode": "execute", "selection_source": "deterministic",
                                        "reason": "direct", "evidence_ref": None, "validity_assessment": "fresh"}],
                         "excluded_cases": [], "unresolved_cases": []})
        self.runtime = orchestration / "runtime"
        self.runtime.mkdir()
        self.path = self.runtime / "wf-test.json"
        self.evidence = self.runtime / "wf-test-evidence"
        self.evidence.mkdir()
        self.envelope_path = self.evidence / "tester-dispatch-envelope.json"
        self.metrics = self.evidence / "dispatch-metrics.jsonl"
        self.write_state()

    def to_pre(self):
        self.state.update(current_state="PRE_IMPLEMENT_TESTING", previous_state="PLAN_REVIEW")
        self.state["testing"]["pre_implementation"]["source_state"] = "implementation"
        self.state["artifacts"]["pre_test_execution_plan"] = "plan/pre.json"
        self.state["artifacts"]["codebase_preparation_manifest"] = None
        self.pre_plan = {"obligations": [self.obligation("PRE-O-001")], "zero_obligation_rationale": None}
        self.plan = self.root / "plan/pre.json"
        self.write_plan(self.pre_plan)
        self.write_state()

    @staticmethod
    def obligation(identifier, ids=("REQ-001", "VP-001"), action="reuse"):
        return {"pre_obligation_id": identifier, "requirement_or_case_ids": list(ids), "expected_result": "x",
                "existing_check": "tests/test_a.py::T.test_a", "artifact_action": action}

    def write_state(self):
        self.path.write_text(json.dumps(self.state, indent=2) + "\n", encoding="utf-8")

    def write_plan(self, plan):
        self.plan.write_text(json.dumps(plan), encoding="utf-8")

    def run_stage(self, action, *args):
        command = [sys.executable, str(SCRIPTS / "tester_stage.py"), action,
                   "--root", str(self.root), "--workflow-id", "wf-test"]
        if action != "summary":
            command += ["--now", NOW]
        result = run_script(command + list(args))
        return result, json.loads(result.stdout)

    def open(self, *extra, report=True):
        args = ["--case-id", "VP-001", "--requirement-id", "REQ-001", "--testing-source-state", "IMPLEMENTATION"]
        if report:
            args += ["--report", "plan/report.md"]
        return self.run_stage("open", *args, *extra)

    def open_pre(self, *extra):
        return self.run_stage("open", "--case-id", "VP-001", "--requirement-id", "REQ-001", *extra)

    def check(self, name):
        result = run_script([sys.executable, str(SCRIPTS / name), "--root", str(self.root),
                             "--workflow-id", "wf-test", "--now", NOW, "--json"])
        return json.loads(result.stdout)

    def deliver(self, token, status="failed"):
        (self.evidence / "test-report.json").write_text(json.dumps({"cycle_token": token, "status": status}),
                                                        encoding="utf-8")

    def assert_refused(self, expected_code, *extra, pre=False, report=True):
        before = self.path.read_bytes()
        result, output = self.open_pre(*extra) if pre else self.open(*extra, report=report)
        self.assertEqual(result.returncode, expected_code, result.stdout + result.stderr)
        self.assertFalse(output["valid"])
        self.assertFalse(output["dispatch_authorized"])
        self.assertTrue(output["errors"])
        for key in ("cycle_token", "envelope_path", "stage_clock", "intake"):
            self.assertIsNone(output[key])
        self.assertEqual(self.path.read_bytes(), before)
        self.assertFalse(self.envelope_path.exists())
        self.assertFalse(self.metrics.exists())
        return output


@unittest.skipIf(default_live_enabled(), "Legacy tester transport is exercised in the pinned-v5 CI lane")
class OpenTests(StageFixture):
    def test_vp001_open_testing_fixture_o1(self):
        result, output = self.open()
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertTrue(output["valid"])
        self.assertFalse(output["dispatch_authorized"])
        self.assertEqual(output["errors"], [])
        token = output["cycle_token"]
        self.assertRegex(token, r"^test-[0-9a-f]{32}$")
        self.assertIsNone(output["pre_tier"])
        self.assertFalse(output["superseded_attempt_recorded"])
        self.assertEqual(output["envelope_path"],
                         ".agents/orchestration/runtime/wf-test-evidence/tester-dispatch-envelope.json")

        state = json.loads(self.path.read_text(encoding="utf-8"))
        clock = state["execution"]["stage_clock"]
        self.assertEqual((clock["state"], clock["dispatched_at"], clock["returned_at"], clock["slo_minutes"]),
                         ("TESTING", NOW, None, 20))
        self.assertEqual((clock["checked_at"], clock["elapsed_minutes"], clock["status"], clock["escalations"]),
                         (None, None, "within_slo", []))
        self.assertEqual(output["stage_clock"], clock)
        returned = state["execution"]["dispatch_return"]
        self.assertEqual((returned["cycle_token"], returned["handle"], returned["wait_started_at"],
                          returned["status"], returned["triage"]), (token, "tracked_task", NOW, "waiting", []))
        self.assertNotIn("last_verdict", returned)
        self.assertEqual(state["metadata"]["updated_at"], NOW)

        # DEC-003: only stage_clock, dispatch_return and metadata.updated_at differ from the input state.
        expected, actual = copy.deepcopy(self.state), copy.deepcopy(state)
        for data in (expected, actual):
            data["metadata"].pop("updated_at", None)
            data.setdefault("execution", {}).pop("stage_clock", None)
            data["execution"].pop("dispatch_return", None)
        self.assertEqual(actual, expected)

        envelope = json.loads(self.envelope_path.read_text(encoding="utf-8"))
        self.assertEqual(envelope, {
            "workflow_id": "wf-test", "workflow_name": "wf_feature_development", "current_state": "TESTING",
            "agent": "tester", "cycle_token": token, "handle": "tracked_task",
            "testing_source_state": "IMPLEMENTATION",
            "artifacts": {**self.refs, "test_execution_plan": "plan/execution.json",
                          "implementation_or_remediation_report": "plan/report.md"},
            "assignments": {"requirement_ids": ["REQ-001"], "case_ids": ["VP-001"]}})
        sys.path.insert(0, str(SCRIPTS))
        try:
            from validate_subagent_dispatch import validate
            self.assertEqual(validate(self.root, state, envelope), [])
        finally:
            sys.path.pop(0)
        valid = run_script([sys.executable, str(SCRIPTS / "validate_runtime_state.py"), "--root", str(self.root),
                            "--state", str(self.path)])
        self.assertEqual(valid.returncode, 0, valid.stdout + valid.stderr)

        intake = output["intake"]
        planning = sum((self.root / path).stat().st_size for path in self.refs.values())
        files = [*self.refs.values(), "plan/execution.json", "plan/report.md"]
        self.assertEqual(intake["planning_bytes"], planning)
        self.assertEqual(intake["files"], len(files))
        self.assertEqual(intake["bytes"], sum((self.root / path).stat().st_size for path in files))

        second, next_output = self.open()
        self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
        self.assertNotEqual(token, next_output["cycle_token"])

    def test_vp001_omitted_report_uses_state_implementation_report(self):
        _, with_report = self.open()
        first = json.loads(self.envelope_path.read_text(encoding="utf-8"))
        result, output = self.open(report=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        second = json.loads(self.envelope_path.read_text(encoding="utf-8"))
        first.pop("cycle_token"), second.pop("cycle_token")
        self.assertEqual(first, second)

    def test_vp001_report_path_rule_and_missing_report(self):
        for report in ("/abs/report.md", "../report.md", "plan\\report.md"):
            with self.subTest(report=report):
                self.build()
                self.assert_refused(1, "--report", report, report=False)
        self.build()
        self.state["artifacts"]["implementation_report"] = None
        self.write_state()
        self.assert_refused(1, report=False)

    def test_vp002_open_refuses_invalid_state_without_side_effects(self):
        for fault, expected in (("approval", 1), ("missing_spec", 1), ("unknown_case", 1), ("wrong_state", 2)):
            with self.subTest(fault=fault):
                self.build()
                if fault == "approval":
                    self.state["approval"]["status"] = "pending"
                elif fault == "missing_spec":
                    (self.root / self.refs["spec"]).unlink()
                elif fault == "unknown_case":
                    (self.root / self.refs["verification_plan"]).write_text("REQ-001 VP-999\n", encoding="utf-8")
                else:
                    self.state.update(current_state="IMPLEMENTATION", active_agent="implementer")
                self.write_state()
                self.assert_refused(expected)

    @staticmethod
    def hub_record(record_id="exp_001", question_id="q_paths", **changes):
        """Valid DEC-001 explorer-evidence/v1 record for the fixture workflow wf-test."""
        record = {
            "context_hub": "explorer-evidence/v1", "record_id": record_id, "workflow_id": "wf-test",
            "producer_role": "explorer",
            "dispatch": {"token": record_id, "question_id": question_id, "origin": "root",
                         "state": "CODEBASE_EXPLORATION"},
            "handoff_ref": f".agents/orchestration/runtime/wf-test-evidence/handoffs/{record_id}.md",
            "handoff_sha256": "a" * 64, "head_commit": "b" * 40,
            "cited_sources": [{"path": "src/a.py", "sha256": "c" * 64}],
            "accepted_by": "orchestrator", "supersedes": [], "producer_gaps": [],
        }
        record.update(changes)
        return record

    def set_outputs(self, entries):
        self.state["metadata"]["raw_context"]["agent_outputs"] = entries
        self.write_state()

    def validate_state_cli(self):
        return run_script([sys.executable, str(SCRIPTS / "validate_runtime_state.py"), "--root", str(self.root),
                           "--state", str(self.path)])

    def withdraw_to_legacy_string(self, index):
        """Simulated owner response, applied only AFTER the validator reported the entry (DEC-003)."""
        entries = self.state["metadata"]["raw_context"]["agent_outputs"]
        original_text = json.dumps(entries[index])
        entries[index] = original_text
        self.set_outputs(entries)
        with (self.evidence / "context-gaps.jsonl").open("a", encoding="utf-8") as log:
            log.write(json.dumps({"dispatch": "planner-1", "type": "fallback", "quote": f"agent_outputs[{index}]"}) + "\n")
        return original_text

    def test_vp003_validator_reported_hub_entry_is_withdrawn_then_single_open_succeeds(self):
        invalid_sets = {
            "bad handoff hash": ([self.hub_record(handoff_sha256="bad")], 0),
            "nested origin": ([self.hub_record(dispatch={"token": "exp_001", "question_id": "q", "origin": "nested",
                                                         "state": "CODEBASE_EXPLORATION"})], 0),
            "supersedes a different question": ([self.hub_record("exp_001", "q_a"),
                                                 self.hub_record("exp_002", "q_b", supersedes=["exp_001"])], 1),
        }
        for name, (entries, bad_index) in invalid_sets.items():
            with self.subTest(case=name):
                self.build()
                self.set_outputs(entries)
                # Existing stage validation reports the exact entry and refuses with no side effects.
                output = self.assert_refused(1)
                self.assertIn(f"agent_outputs[{bad_index}]", json.dumps(output["errors"]))
                reported = self.validate_state_cli()
                self.assertNotEqual(reported.returncode, 0)
                self.assertIn(f"agent_outputs[{bad_index}]", reported.stdout + reported.stderr)
                # Owner response after the failure: original JSON text preserved as a legacy string, one fallback.
                original = json.dumps(entries[bad_index])
                self.assertEqual(self.withdraw_to_legacy_string(bad_index), original)
                repaired = self.validate_state_cli()
                self.assertEqual(repaired.returncode, 0, repaired.stdout + repaired.stderr)
                lines = (self.evidence / "context-gaps.jsonl").read_text(encoding="utf-8").splitlines()
                self.assertEqual([json.loads(line)["type"] for line in lines], ["fallback"])
                # The refused attempt left no open behind: the repaired state opens exactly once.
                result, opened = self.open()
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertTrue(opened["valid"])
                state = json.loads(self.path.read_text(encoding="utf-8"))
                self.assertEqual(state["execution"]["dispatch_return"]["cycle_token"], opened["cycle_token"])
                self.assertEqual(state["execution"]["dispatch_return"]["status"], "waiting")
                self.assertEqual(state["metadata"]["raw_context"]["agent_outputs"][bad_index], original)
                self.assertEqual(len(state["metadata"]["raw_context"]["agent_outputs"]), len(entries))

    def test_vp003_withdrawal_never_hides_dual_key_result_errors(self):
        dual_key = {**self.hub_record("exp_002"), "result_contract": "result-contract/v0",
                    "dispatch_id": "impl-001", "agent": "implementer", "variant": "implementer.change",
                    "result_ref": "evidence/results/impl-001.result.json",
                    "acceptance_ref": "evidence/results/impl-001.acceptance.json"}
        self.set_outputs([self.hub_record(handoff_sha256="bad"), dual_key])
        errors = json.dumps(self.assert_refused(1)["errors"])
        self.assertIn("agent_outputs[0]", errors)
        self.assertIn("agent_outputs[1]", errors)
        self.withdraw_to_legacy_string(0)
        errors = json.dumps(self.assert_refused(1)["errors"])
        self.assertIn("agent_outputs[1]", errors)
        self.assertNotIn("agent_outputs[0]", errors)
        self.assertEqual(self.state["metadata"]["raw_context"]["agent_outputs"][1], dual_key)

    def test_vp003_hub_state_never_hides_an_unrelated_approval_refusal(self):
        self.state["approval"]["status"] = "pending"
        self.set_outputs([self.hub_record()])
        self.assertIn("approval", json.dumps(self.assert_refused(1)["errors"]))

    def test_vp003_valid_hub_records_and_supersession_chain_keep_single_open_semantics(self):
        entries = [self.hub_record("exp_001"), self.hub_record("exp_002", supersedes=["exp_001"]),
                   self.hub_record("exp_003", supersedes=["exp_002"]), self.hub_record("exp_004", "q_other")]
        self.set_outputs(entries)
        result, output = self.open()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(output["valid"])
        state = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(state["metadata"]["raw_context"]["agent_outputs"], entries)
        self.assertEqual(state["execution"]["dispatch_return"]["cycle_token"], output["cycle_token"])
        self.assertEqual(state["execution"]["dispatch_return"]["status"], "waiting")
        self.assertFalse((self.evidence / "context-gaps.jsonl").exists())

    def test_vp007_draft_and_unresolved_plans_are_not_dispatchable(self):
        for name, plan, fragment in (
                ("draft", {"case_ids": ["VP-001"], "draft": True}, "draft"),
                ("unresolved", {"case_ids": ["VP-001"],
                                "unresolved_cases": [{"case_id": "VP-001", "reason": "trigger_not_evaluated"}]},
                 "VP-001")):
            with self.subTest(plan=name):
                self.build()
                self.write_plan(plan)
                output = self.assert_refused(1)
                self.assertIn(fragment, json.dumps(output["errors"]))
        for name, plan in (("absent", {"case_ids": ["VP-001"]}),
                           ("empty", {"case_ids": ["VP-001"], "unresolved_cases": []})):
            with self.subTest(plan=name):
                self.build()
                self.write_plan(plan)
                result, output = self.open()
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertTrue(output["valid"])

    def test_cr004_non_json_or_non_object_plan_is_not_dispatchable(self):
        # CR-004 / VP-007: an unreadable plan can never be cleared of draft or unresolved cases.
        for name, raw in (("not_json", "not json {"), ("array", "[1, 2]"), ("string", '"text"'), ("empty", "")):
            with self.subTest(plan=name):
                self.build()
                self.plan.write_text(raw, encoding="utf-8")
                output = self.assert_refused(1)
                self.assertIn("JSON object required to evaluate draft and tier rules", json.dumps(output["errors"]))

    def test_cr003_failed_state_replace_commits_nothing(self):
        for prior_envelope in (False, True):
            with self.subTest(prior_envelope=prior_envelope):
                self.build()
                if prior_envelope:
                    result, _ = self.open()
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                state_before = self.path.read_bytes()
                envelope_before = self.envelope_path.read_bytes() if prior_envelope else None
                result = run_script([
                    sys.executable, "-c", FAIL_STATE_REPLACE, str(SCRIPTS / "tester_stage.py"), "open",
                    "--root", str(self.root), "--workflow-id", "wf-test", "--now", NOW, "--case-id", "VP-001",
                    "--requirement-id", "REQ-001", "--testing-source-state", "IMPLEMENTATION",
                    "--report", "plan/report.md",
                ])
                self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
                output = json.loads(result.stdout)
                self.assertFalse(output["valid"])
                self.assertFalse(output["dispatch_authorized"])
                self.assertIn("simulated state replace failure", json.dumps(output["errors"]))
                self.assertEqual(self.path.read_bytes(), state_before)
                if prior_envelope:
                    self.assertEqual(self.envelope_path.read_bytes(), envelope_before)
                else:
                    self.assertFalse(self.envelope_path.exists())
                self.assertFalse(self.metrics.exists())
                self.assertEqual(list(self.runtime.rglob("*.tmp")), [])

    def test_pre_open_fixture_o2(self):
        self.to_pre()
        result, output = self.open_pre()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(output["valid"])
        self.assertFalse(output["dispatch_authorized"])
        self.assertRegex(output["cycle_token"], r"^pre-[0-9a-f]{32}$")
        self.assertEqual(output["pre_tier"], {"tier": "standard", "eligible": None, "reasons": []})
        envelope = json.loads(self.envelope_path.read_text(encoding="utf-8"))
        self.assertEqual(envelope, {
            "workflow_id": "wf-test", "workflow_name": "wf_feature_development",
            "current_state": "PRE_IMPLEMENT_TESTING", "agent": "tester", "cycle_token": output["cycle_token"],
            "handle": "tracked_task",
            "artifacts": {**self.refs, "pre_test_execution_plan": "plan/pre.json"},
            "assignments": {"requirement_ids": ["REQ-001"], "case_ids": ["VP-001"]}})
        state = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(state["execution"]["stage_clock"]["state"], "PRE_IMPLEMENT_TESTING")
        self.assertEqual(state["execution"]["stage_clock"]["slo_minutes"], 30)
        self.assertEqual(state["execution"]["dispatch_return"]["cycle_token"], output["cycle_token"])

    def test_pre_open_refuses_testing_only_arguments(self):
        for extra in (("--report", "plan/report.md"), ("--testing-source-state", "IMPLEMENTATION")):
            with self.subTest(extra=extra):
                self.build()
                self.to_pre()
                self.assert_refused(1, *extra, pre=True)

    def test_vp008_micro_claim_is_accepted_only_under_dec005(self):
        def micro(change=None):
            self.build()
            self.to_pre()
            self.state["approval"]["approved_scope"] = ["src/a.py", "src/b.py"]
            self.pre_plan.update(tier="micro", tier_rationale="two files, one reused check")
            self.pre_plan["obligations"] = [self.obligation(f"PRE-O-00{n}") for n in range(1, 5)]
            self.write_plan(self.pre_plan)
            self.projection = {"source": {"path": self.refs["verification_plan"],
                                          "sha256": hashlib.sha256((self.root / self.refs["verification_plan"])
                                                                   .read_bytes()).hexdigest()},
                               "verification_plan": {"cases": [{"id": "VP-001", "selection_policy": "always",
                                                                "risk_tags": []}],
                                                     "verification_mapping": [], "zero_obligation_rationale": None}}
            if change:
                change()
            self.write_state()
            self.write_plan(self.pre_plan)
            if self.projection is not None:
                self.write_projection()

        micro()
        result, output = self.open_pre()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(output["pre_tier"], {"tier": "micro", "eligible": True, "reasons": []})

        def five():
            self.pre_plan["obligations"].append(self.obligation("PRE-O-005"))

        def create():
            self.pre_plan["obligations"][0]["artifact_action"] = "create"

        def three_files():
            self.state["approval"]["approved_scope"] = ["src/a.py", "src/b.py", "src/c.py"]

        def directory():
            self.state["approval"]["approved_scope"] = ["src/a.py", "src/"]

        def risk_tag():
            self.projection["verification_plan"]["cases"][0]["risk_tags"] = ["security-boundary"]

        def preparation():
            (self.root / "plan/prep.json").write_text("{}\n", encoding="utf-8")
            self.state["artifacts"]["codebase_preparation_manifest"] = "plan/prep.json"

        def no_rationale():
            self.pre_plan.pop("tier_rationale")

        def zero():
            self.pre_plan["obligations"] = []
            self.pre_plan["zero_obligation_rationale"] = "no obligations"

        def no_projection():
            self.projection = None

        def stale_projection():
            self.projection["source"]["sha256"] = "0" * 64

        def other_source():
            self.projection["source"]["path"] = "plan/other.md"

        def uncovered_obligation():
            self.pre_plan["obligations"] = self.pre_plan["obligations"][:1] + [
                self.obligation("PRE-O-002", ids=("REQ-001",))]

        for name, change, reason in (
                ("five_obligations", five, "obligation_count"), ("create_action", create, "artifact_action_create"),
                ("three_scope_entries", three_files, "approved_scope_size"),
                ("directory_scope", directory, "approved_scope_not_file"), ("risk_tag", risk_tag, "risk_tags_present"),
                ("preparation", preparation, "preparation_present"),
                ("no_rationale", no_rationale, "missing_tier_rationale"), ("zero_obligations", zero, "zero_obligation"),
                ("no_projection", no_projection, "risk_tags_unverifiable"),
                ("stale_projection", stale_projection, "risk_tags_unverifiable"),
                ("other_source_path", other_source, "risk_tags_unverifiable"),
                ("obligation_without_case", uncovered_obligation, "risk_tags_unverifiable")):
            with self.subTest(violation=name):
                micro(change)
                before = self.path.read_bytes()
                result, output = self.open_pre()
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertFalse(output["valid"])
                self.assertFalse(output["dispatch_authorized"])
                self.assertEqual(output["pre_tier"]["tier"], "micro")
                self.assertIs(output["pre_tier"]["eligible"], False)
                self.assertEqual(output["pre_tier"]["reasons"], [reason])
                self.assertEqual(self.path.read_bytes(), before)
                self.assertFalse(self.envelope_path.exists())

        self.build()
        self.to_pre()
        self.pre_plan["tier"] = "standard"
        self.write_plan(self.pre_plan)
        result, output = self.open_pre()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(output["pre_tier"], {"tier": "standard", "eligible": None, "reasons": []})

    def write_projection(self):
        target = self.evidence / "verification-plan.normalized.json"
        target.write_text(json.dumps(self.projection, indent=2), encoding="utf-8")


@unittest.skipIf(default_live_enabled(), "Legacy tester transport is exercised in the pinned-v5 CI lane")
class CloseTests(StageFixture):
    def test_vp003_vp004_close_matches_checker_verdicts_and_never_claims_acceptance(self):
        for case, verdict in (("absent", "not_started"), ("stale", "stale_leftover"), ("sidecar", "in_progress"),
                              ("delivered", "delivered"), ("failed", "delivered"), ("exceeded", "delivered")):
            with self.subTest(case=case):
                self.build()
                result, opened = self.open()
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                token = opened["cycle_token"]
                if case == "stale":
                    self.deliver("old")
                elif case == "sidecar":
                    (self.evidence / "cycle-state.json").write_text(
                        json.dumps({"cycle_token": token, "phase": "running", "updated_at": NOW}), encoding="utf-8")
                elif case in ("delivered", "failed", "exceeded"):
                    self.deliver(token)
                    if case == "exceeded":
                        state = json.loads(self.path.read_text(encoding="utf-8"))
                        state["execution"]["stage_clock"]["dispatched_at"] = "2026-10-24T10:00:00+00:00"
                        self.path.write_text(json.dumps(state), encoding="utf-8")
                before = json.loads(self.path.read_text(encoding="utf-8"))
                return_check = self.check("check_dispatch_return.py")
                clock_check = self.check("check_stage_clock.py")
                result, output = self.run_stage("close")
                delivered = case in ("delivered", "failed", "exceeded")
                self.assertEqual(result.returncode, 0 if delivered else 3, result.stdout + result.stderr)
                self.assertEqual(output["delivered"], delivered)
                self.assertEqual(output["errors"], [])
                self.assertEqual(output["stage_return"]["verdict"], verdict)
                self.assertEqual(output["stage_return"]["verdict"], return_check["verdict"])
                self.assertEqual(output["stage_clock"]["status"], clock_check["status"])
                if case == "exceeded":
                    self.assertEqual(clock_check["status"], "exceeded")
                state = json.loads(self.path.read_text(encoding="utf-8"))
                self.assertEqual(state["current_state"], before["current_state"])
                self.assertEqual(state["history"], before["history"])
                recorded = state["execution"]["dispatch_return"]
                self.assertEqual(recorded["last_verdict"], verdict)
                self.assertTrue(recorded["checked_at"])
                clock = state["execution"]["stage_clock"]
                if delivered:
                    self.assertEqual(clock["returned_at"], NOW)
                    self.assertIsNotNone(clock["elapsed_minutes"])
                    self.assertTrue(output["runtime_updated"])
                    self.assertTrue(self.metrics.is_file())
                else:
                    self.assertIsNone(clock.get("returned_at"))
                    self.assertIsNone(clock.get("elapsed_minutes"))
                    self.assertFalse(self.metrics.exists())
                    self.assertEqual(output["telemetry"], {"written": False, "path": None, "error": None})
                if case == "failed":
                    self.assertNotRegex(json.dumps(output), r'"(?:passed|accepted|tests_passed)"')

    def test_close_without_a_recorded_attempt_is_refused(self):
        state = json.loads(self.path.read_text(encoding="utf-8"))
        state["execution"]["dispatch_return"] = None
        self.path.write_text(json.dumps(state), encoding="utf-8")
        before = self.path.read_bytes()
        result, _ = self.run_stage("close")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertEqual(self.path.read_bytes(), before)

    def test_pre_report_with_matching_token_delivers(self):
        self.to_pre()
        result, opened = self.open_pre()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        token = opened["cycle_token"]
        (self.evidence / "pre-test-report.md").write_text(
            f"```yaml\npre_test_report:\n  status: ready\n  cycle_token: {token}\n```\n", encoding="utf-8")
        before_return = self.check("check_dispatch_return.py")
        before_clock = self.check("check_stage_clock.py")
        result, output = self.run_stage("close")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(output["delivered"])
        self.assertEqual(output["stage_return"]["verdict"], before_return["verdict"])
        self.assertEqual(output["stage_clock"]["status"], before_clock["status"])

    def test_cr001_repeated_close_does_not_restamp_a_delivered_return(self):
        result, opened = self.open()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        token = opened["cycle_token"]
        self.deliver(token)
        first_now, later = "2026-10-24T12:05:00+00:00", "2026-10-24T15:00:00+00:00"
        result, first = self.run_stage("close", "--now", first_now)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(first["delivered"])
        recorded = json.loads(self.path.read_text(encoding="utf-8"))["execution"]
        clock_before, return_before = recorded["stage_clock"], recorded["dispatch_return"]
        self.assertEqual(clock_before["returned_at"], first_now)
        metrics_before = self.metrics.read_bytes()

        result, second = self.run_stage("close", "--now", later)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(second["delivered"])
        recorded = json.loads(self.path.read_text(encoding="utf-8"))["execution"]
        clock_after, return_after = recorded["stage_clock"], recorded["dispatch_return"]
        for key in ("returned_at", "elapsed_minutes", "status"):
            self.assertEqual(clock_after[key], clock_before[key], key)
        self.assertEqual(clock_after["checked_at"], later)
        self.assertEqual(return_after["checked_at"], later)
        self.assertEqual(return_after["last_verdict"], "delivered")
        self.assertEqual({k: v for k, v in clock_after.items() if k != "checked_at"},
                         {k: v for k, v in clock_before.items() if k != "checked_at"})
        self.assertEqual({k: v for k, v in return_after.items() if k not in ("checked_at", "last_verdict")},
                         {k: v for k, v in return_before.items() if k not in ("checked_at", "last_verdict")})
        lines = [json.loads(line) for line in self.metrics.read_text(encoding="utf-8").splitlines()]
        self.assertEqual([line["cycle_token"] for line in lines], [token])
        self.assertEqual(self.metrics.read_bytes(), metrics_before)


@unittest.skipIf(default_live_enabled(), "Legacy tester transport is exercised in the pinned-v5 CI lane")
class TelemetryTests(StageFixture):
    def lines(self):
        return [json.loads(line) for line in self.metrics.read_text(encoding="utf-8").splitlines()]

    def close_delivered(self, *args):
        result, opened = self.open()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.deliver(opened["cycle_token"])
        result, output = self.run_stage("close", *args)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(output["delivered"])
        return opened["cycle_token"], output

    def test_vp005_one_record_per_attempt_with_unknowns_null(self):
        token, output = self.close_delivered()
        self.assertEqual(output["telemetry"]["written"], True)
        records = self.lines()
        self.assertEqual(len(records), 1)
        record = records[0]
        self.assertEqual(record["schema"], 1)
        for key, value in (("cycle_token", token), ("workflow_id", "wf-test"), ("workflow_name", "wf_feature_development"),
                           ("phase", "TESTING"), ("cycle", 1), ("attempt", 1), ("handle", "tracked_task"),
                           ("outcome", "delivered"), ("dispatched_at", NOW), ("returned_at", NOW),
                           ("retest", False), ("zero_obligation", False)):
            self.assertEqual(record[key], value, key)
        self.assertIsNotNone(record["elapsed_minutes"])
        self.assertIsNone(record["runner_seconds"])
        self.assertEqual(record["usage"], {**dict.fromkeys(USAGE_KEYS), "source": "unavailable"})
        self.assertIsNone(record["interruptions"]["reported"])

    def test_vp005_usage_json_records_only_supplied_values(self):
        self.close_delivered("--usage-json", '{"input_tokens": 1200}')
        usage = self.lines()[-1]["usage"]
        self.assertEqual(usage, {**dict.fromkeys(USAGE_KEYS), "input_tokens": 1200, "source": "orchestrator_reported"})
        self.build()
        self.close_delivered("--usage-json", '{"input_tokens": -5, "output_tokens": 7, "total_tokens": "x"}')
        usage = self.lines()[-1]["usage"]
        self.assertEqual(usage, {**dict.fromkeys(USAGE_KEYS), "output_tokens": 7, "source": "orchestrator_reported"})
        self.build()
        self.close_delivered("--usage-json", "[1]")
        self.assertEqual(self.lines()[-1]["usage"], {**dict.fromkeys(USAGE_KEYS), "source": "invalid_input"})

    def test_interruption_flags(self):
        self.close_delivered("--interruption", "quota=3", "--interruption", "tool")
        self.assertEqual(self.lines()[-1]["interruptions"]["reported"],
                         [{"kind": "quota", "minutes": 3}, {"kind": "tool", "minutes": None}])
        self.build()
        self.close_delivered("--no-interruptions")
        self.assertEqual(self.lines()[-1]["interruptions"]["reported"], [])
        self.build()
        result, opened = self.open()
        self.deliver(opened["cycle_token"])
        before = self.path.read_bytes()
        result, _ = self.run_stage("close", "--no-interruptions", "--interruption", "quota")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertEqual(self.path.read_bytes(), before)

    def test_vp005_unwritable_metrics_path_does_not_change_the_verdict(self):
        result, opened = self.open()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.deliver(opened["cycle_token"])
        self.metrics.mkdir()
        result, output = self.run_stage("close")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(output["delivered"])
        self.assertTrue(output["runtime_updated"])
        self.assertFalse(output["telemetry"]["written"])
        self.assertTrue(output["telemetry"]["error"])
        recorded = json.loads(self.path.read_text(encoding="utf-8"))["execution"]["dispatch_return"]
        self.assertEqual(recorded["last_verdict"], "delivered")

    def test_vp006_redispatch_appends_and_marks_superseded_attempt(self):
        result, first = self.open()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse(first["superseded_attempt_recorded"])
        self.assertFalse(self.metrics.exists())
        result, second = self.open()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(second["superseded_attempt_recorded"])
        first_bytes = self.metrics.read_bytes()
        superseded = json.loads(first_bytes)
        self.assertEqual((superseded["cycle_token"], superseded["outcome"], superseded["attempt"]),
                         (first["cycle_token"], "superseded_unclosed", 1))
        for key in ("returned_at", "elapsed_minutes", "runner_seconds"):
            self.assertIsNone(superseded[key], key)
        self.assertEqual(superseded["usage"], {**dict.fromkeys(USAGE_KEYS), "source": "unavailable"})
        self.assertIsNone(superseded["interruptions"]["reported"])
        self.assertFalse(superseded["retest"])
        self.deliver(second["cycle_token"])
        result, output = self.run_stage("close")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        data = self.metrics.read_bytes()
        self.assertTrue(data.startswith(first_bytes))
        records = self.lines()
        self.assertEqual(len(records), 2)
        delivered = records[1]
        self.assertEqual((delivered["cycle_token"], delivered["outcome"], delivered["attempt"]),
                         (second["cycle_token"], "delivered", 2))
        self.assertEqual(delivered["cycle"], superseded["cycle"])
        self.assertTrue(delivered["retest"])
        self.assertIsNotNone(delivered["elapsed_minutes"])


@unittest.skipUnless(default_live_enabled(), "Active v6 ownership gate")
class ActiveV6OwnershipTests(StageFixture):
    def test_unenrolled_delivery_cannot_open_or_close(self):
        # The v5 transport fixture must not acquire a v6 dispatch merely by
        # using the current template version.
        for action in ("open", "close"):
            with self.subTest(action=action):
                self.state["execution"].pop("project_knowledge", None)
                self.write_state()
                before = self.path.read_bytes()
                result, output = self.open() if action == "open" else self.run_stage("close")
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("Missing or incompatible default enrollment", json.dumps(output["errors"]))
                self.assertEqual(self.path.read_bytes(), before)
                self.assertFalse(self.envelope_path.exists())
                self.assertFalse(self.metrics.exists())

    def test_close_refuses_outstanding_correction_without_mutation(self):
        self.state["execution"]["project_knowledge"] = {
            "contract_profile": "knowledge-core/harness-v1",
            "correction_boundary": {"ref": "held", "sha256": "a"*64}}
        self.write_state()
        before = self.path.read_bytes()
        result, output = self.run_stage("close")
        self.assertEqual(result.returncode, 2)
        self.assertIn("Outstanding correction", json.dumps(output["errors"]))
        self.assertFalse(output["runtime_updated"])
        self.assertEqual(self.path.read_bytes(), before)
        self.assertFalse(self.metrics.exists())


class SummaryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        rows = [
            ("wf-sum", "PRE_IMPLEMENT_TESTING", 1, 1, True, False, 4.0, {"input_tokens": 1000, "output_tokens": 200}, 40000, 30000),
            ("wf-sum", "TESTING", 1, 1, False, False, 12.0, None, 50000, 30000),
            ("wf-sum", "TESTING", 2, 1, False, True, 6.0, {"input_tokens": 2000, "output_tokens": 500}, 52000, 31200),
            ("wf-sum-b", "TESTING", 1, 1, False, False, 8.0, None, 50000, 30000),
        ]
        grouped = {}
        for workflow, phase, cycle, attempt, zero, retest, elapsed, usage, size, planning in rows:
            known = usage is not None
            record = {
                "schema": 1, "workflow_id": workflow, "workflow_name": "wf_feature_development", "phase": phase,
                "cycle": cycle, "attempt": attempt, "cycle_token": f"tok-{workflow}-{phase}-{cycle}",
                "handle": "tracked_task", "tier": None, "zero_obligation": zero, "retest": retest,
                "dispatched_at": NOW, "returned_at": NOW, "elapsed_minutes": elapsed, "effective_slo_minutes": 30,
                "outcome": "delivered", "intake": {"files": 6, "bytes": size, "planning_bytes": planning},
                "usage": {**dict.fromkeys(USAGE_KEYS), **(usage or {}),
                          "source": "orchestrator_reported" if known else "unavailable"},
                "runner_seconds": None, "interruptions": {"recorded": [], "reported": None},
                "runtime": None, "resolved_model": None, "recorded_at": NOW}
            grouped.setdefault(workflow, []).append(json.dumps(record))
        for workflow, lines in grouped.items():
            directory = self.root / f".agents/orchestration/runtime/{workflow}-evidence"
            directory.mkdir(parents=True)
            (directory / "dispatch-metrics.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")

    def summary(self, *args, code=0):
        result = run_script([sys.executable, str(SCRIPTS / "tester_stage.py"), "summary", "--root", str(self.root),
                             *args])
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return json.loads(result.stdout)

    @staticmethod
    def usage(known, unknown, **totals):
        return {"known": known, "unknown": unknown, **{key: totals.get(key) for key in USAGE_KEYS}}

    def test_profile_capability_parity_in_attempt_and_summary(self):
        from unittest.mock import patch
        from tester_stage import attempt_record
        import workflow_definition as wd
        runtime = self.root / ".agents/orchestration/runtime"
        profiles = {
            "unprofiled": {},
            "b1": {"contract_profile": wd.B1_CONTRACT_PROFILE},
            "b2": {"contract_profile": wd.B2_CONTRACT_PROFILE},
            "harness": {"contract_profile": wd.HARNESS_CONTRACT_PROFILE},
            "b3": {"contract_profile": wd.B3_CONTRACT_PROFILE, "retry_policy": {}},
            "b4": {"contract_profile": wd.B4_CONTRACT_PROFILE, "retry_policy": {}},
            "unknown": {"contract_profile": "knowledge-core/unknown"},
            "mixed": {"contract_profile": wd.HARNESS_CONTRACT_PROFILE, "retry_policy": {}},
            "missing-pin": {"contract_profile": wd.B3_CONTRACT_PROFILE},
        }
        typed = {"b3", "b4"}
        invalid = {"unknown", "mixed", "missing-pin"}
        saved = {}
        for name, knowledge in profiles.items():
            with self.subTest(profile=name):
                state = {"workflow_id": name, "workflow_name": "wf_feature_development",
                         "current_state": "TESTING",
                         "execution": {"project_knowledge": knowledge,
                                       "dispatch_return": {"cycle_token": "test-token"}}}
                path = runtime / (name + ".json")
                raw = json.dumps(state).encode()
                path.write_bytes(raw)
                saved[path] = raw
                row = {"phase": "TESTING", "cycle_token": "test-token", "dispatch_ordinal": 3}
                with patch("knowledge_retry_policy.tester_telemetry",
                           return_value={"attempts": [row]}) as projection:
                    record = attempt_record(self.root, name, state, "TESTING", [], None, NOW, "delivered")
                if name in typed:
                    projection.assert_called_once_with(self.root, state)
                    self.assertEqual(record["attempt"], 3)
                    self.assertEqual(record["retry_accounting"], row)
                elif name in invalid:
                    projection.assert_not_called()
                    self.assertIsNone(record["attempt"])
                    self.assertTrue(record["retry_accounting_error"])
                else:
                    projection.assert_not_called()
                    self.assertEqual(record["attempt"], 1)
                    self.assertNotIn("retry_accounting", record)
        output = self.summary()
        # The actual summary reader rejects incomplete B3/B4 evidence; the
        # mock above only isolates capability routing, not evidence validity.
        self.assertEqual(set(output["retry_accounting"]), typed | invalid)
        for name in typed | invalid:
            self.assertTrue(output["retry_accounting"][name]["error"])
        for path, raw in saved.items():
            self.assertEqual(path.read_bytes(), raw)

    def test_vp006_summary_fixture_s1(self):
        output = self.summary()
        self.assertEqual(output, {
            "action": "summary", "workflows": ["wf-sum", "wf-sum-b"], "records": 4, "invalid_lines": 0,
            "attempts": {"total": 4, "delivered": 4, "superseded_unclosed": 0},
            "elapsed_minutes": {"known": 4, "unknown": 0, "total": 30.0, "median": 7.0},
            "usage": self.usage(2, 2, input_tokens=3000, output_tokens=700),
            "zero_obligation_pre": {
                "attempts": 1, "elapsed_minutes": {"known": 1, "unknown": 0, "total": 4.0, "median": 4.0},
                "usage": self.usage(1, 0, input_tokens=1000, output_tokens=200)},
            "retest": {
                "attempts": 1, "elapsed_minutes": {"known": 1, "unknown": 0, "total": 6.0, "median": 6.0},
                "usage": self.usage(1, 0, input_tokens=2000, output_tokens=500),
                "intake": {"bytes": 52000, "planning_bytes": 31200, "planning_share": 0.6}}})

    def test_summary_for_one_workflow_and_unusual_inputs(self):
        output = self.summary("--workflow-id", "wf-sum")
        self.assertEqual(output["workflows"], ["wf-sum"])
        self.assertEqual(output["records"], 3)
        self.assertEqual(output["elapsed_minutes"], {"known": 3, "unknown": 0, "total": 22.0, "median": 6.0})
        self.assertEqual((output["usage"]["known"], output["usage"]["unknown"]), (2, 1))
        self.assertEqual(output["zero_obligation_pre"]["attempts"], 1)
        self.assertEqual(output["retest"]["attempts"], 1)

        empty = self.summary("--workflow-id", "wf-none")
        self.assertEqual((empty["records"], empty["workflows"]), (0, []))
        self.assertEqual(empty["elapsed_minutes"], {"known": 0, "unknown": 0, "total": None, "median": None})
        self.assertIsNone(empty["retest"]["intake"]["planning_share"])

        metrics = self.root / ".agents/orchestration/runtime/wf-sum-evidence/dispatch-metrics.jsonl"
        with metrics.open("a", encoding="utf-8") as handle:
            handle.write("not json\n[1]\n")
        invalid = self.summary("--workflow-id", "wf-sum")
        self.assertEqual((invalid["records"], invalid["invalid_lines"]), (3, 2))
        self.summary("--workflow-id", "../x", code=2)


if __name__ == "__main__":
    unittest.main()
