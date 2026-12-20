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
from validate_subagent_dispatch import FOUR
from test_check_knowledge_targets import WORKFLOW_ID

NOW = "2026-10-24T12:00:00+00:00"
USAGE_KEYS = ("input_tokens", "cached_input_tokens", "output_tokens", "reasoning_tokens", "total_tokens", "cost")
HOST_REQUIRED = "Use the main host tester-stage operation for v6 stage changes"


HOST_HANDLER = (
    "import sys\n"
    "sys.path.insert(0, sys.argv[1])\n"
    "import tester_stage\n"
    "raise SystemExit(tester_stage.main(sys.argv[2:]))\n"
)

def stage_command(*args):
    return [sys.executable, "-c", HOST_HANDLER, str(SCRIPTS), *args]

def run_script(command):
    return subprocess.run(command, capture_output=True, text=True, encoding="utf-8", cwd=str(ROOT))


def host_call(root, method, params, *, actor=None, envelope_root=None):
    """Invoke one authenticated host dispatcher request from a fixture."""
    import os
    import knowledge_operations as operations
    import knowledge_process as process
    root = Path(root).resolve(strict=True)
    capability = "a" * 64
    envelope = {"capability": capability, "root": str(envelope_root or root),
                "actor": actor or {"kind": "main"}, "method": method, "params": params}
    return operations._serve_request(
        root, process.host_identity(os.getppid()), capability.encode(),
        json.dumps(envelope).encode("utf-8"))


def host_stage(root, workflow, action, *args):
    """Run a v6 stage change through the private main-host bridge (no --root in the bridge argv)."""
    root = Path(root).resolve()
    argv = [action, "--workflow-id", workflow, *(str(arg) for arg in args)]
    result = host_call(root, "tester-stage", {"argv": argv})["result"]
    return subprocess.CompletedProcess(
        argv, result["exit_code"], json.dumps(result["output"], indent=2), "")


def runtime_snapshot(root):
    runtime = Path(root) / ".agents/orchestration/runtime"
    return {path.relative_to(runtime).as_posix(): path.read_bytes()
            for path in runtime.rglob("*") if path.is_file()}


class StageFixture(unittest.TestCase):
    """Builds fixture O1 (TESTING) in a temp workspace; `to_pre()` converts it to O2."""

    def setUp(self):
        self.build()

    def build(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        subprocess.run(["git", "init", "-q", str(self.root)], check=True, capture_output=True)
        exclude = self.root / ".git" / "info" / "exclude"
        exclude.parent.mkdir(parents=True, exist_ok=True)
        exclude.write_text(".agents/orchestration/runtime/\n", encoding="utf-8")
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
        import tester_stage
        from check_knowledge_targets import CheckError
        root = Path(self.root).resolve()
        argv = [action, "--workflow-id", "wf-test"]
        if action not in ("summary", "abandon"):
            argv += ["--now", NOW]
        full_argv = [*argv, *(str(arg) for arg in args)]
        try:
            result = host_call(root, "tester-stage", {"argv": full_argv})["result"]
            code, output = result["exit_code"], result["output"]
        except (tester_stage.Refusal, CheckError, ValueError) as exc:
            code = 2
            output = {"errors": [str(exc)], "valid": False, "dispatch_authorized": False,
                      "runtime_updated": False, "delivered": False, "cycle_token": None,
                      "envelope_path": None, "stage_clock": None, "intake": None}
        completed = subprocess.CompletedProcess(argv, code, json.dumps(output), "")
        return completed, output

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


def core_captures(s_profile=False):
    from test_knowledge_candidate_integration import core_lifecycle_captures
    return core_lifecycle_captures(s_limits={} if s_profile else None)


class CoreStageFixture(unittest.TestCase):
    """DEC-003: a real active-v6 core state captured from one lifecycle drive.

    One run_stages(lifecycle=True, active_v6=True) builds the snapshots once per
    process; every test copies the workspace and mutates only its own copy."""

    CAPTURE = "pre_open_testing"
    S_CAPTURE = False

    @classmethod
    def setUpClass(cls):
        cls.captures = core_captures(s_profile=cls.S_CAPTURE)

    def snapshot(self, capture=None):
        from test_knowledge_candidate_integration import remove_git_dir
        self.root = Path(tempfile.mkdtemp(prefix="core-stage-")).resolve()
        self.addCleanup(remove_git_dir, self.root)
        shutil.copytree(self.captures[capture or self.CAPTURE], self.root, dirs_exist_ok=True)
        self.workflow = WORKFLOW_ID
        runtime = self.root / ".agents/orchestration/runtime"
        self.path = runtime / f"{self.workflow}.json"
        self.evidence = runtime / f"{self.workflow}-evidence"
        self.envelope_path = self.evidence / "tester-dispatch-envelope.json"
        self.metrics = self.evidence / "dispatch-metrics.jsonl"
        self.state = json.loads(self.path.read_text(encoding="utf-8"))
        clock = self.state["execution"].get("stage_clock")
        self.now = (clock or {}).get("dispatched_at") or NOW
        return self.now

    def setUp(self):
        self.snapshot()

    def write_state(self):
        self.path.write_text(json.dumps(self.state, indent=2) + "\n", encoding="utf-8")

    def plan_path(self):
        slot = ("pre_test_execution_plan" if self.state["current_state"] == "PRE_IMPLEMENT_TESTING"
                else "test_execution_plan")
        return self.root / self.state["artifacts"][slot]

    def report_ref(self):
        return f".agents/orchestration/runtime/{self.workflow}-evidence/test-report.json"

    def report_mutate(self, change):
        path = self.root / self.report_ref()
        data = json.loads(path.read_text(encoding="utf-8"))
        change(data)
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

    def run_stage(self, action, *args):
        if action == "summary":
            command = stage_command(action, "--root", str(self.root), "--workflow-id", self.workflow)
            result = run_script(command + [str(arg) for arg in args])
            return result, json.loads(result.stdout)
        extra = ["--now", self.now] if action in ("open", "close") else []
        result = host_stage(self.root, self.workflow, action, *extra, *args)
        return result, json.loads(result.stdout)

    def open(self, *extra, report=True):
        args = ["--case-id", "VP-001", "--requirement-id", "REQ-001",
                "--testing-source-state", self.state["testing"]["source_state"]]
        if report:
            args += ["--report", self.state["artifacts"]["implementation_report"]]
        return self.run_stage("open", *args, *extra)

    def run_raw(self, action, *args):
        if action == "summary":
            command = stage_command(action, "--root", str(self.root), "--workflow-id", self.workflow)
            return run_script(command + [str(arg) for arg in args])
        extra = ["--now", self.now] if action in ("open", "close") else []
        return host_stage(self.root, self.workflow, action, *extra, *args)

    def require_abandon(self):
        result = run_script(stage_command("abandon", "--help"))
        self.assertEqual(result.returncode, 0,
                         "approved tester_stage abandon command is missing: " + (result.stderr or result.stdout))
        return result

    def abandon(self, token, state_sha):
        # production abandon has no --now argument; it records the observed clock.
        return host_stage(self.root, self.workflow, "abandon",
                          "--cycle-token", token, "--expected-state-sha256", state_sha)

    def open_pre(self, *extra):
        return self.run_stage("open", "--case-id", "VP-001", "--requirement-id", "REQ-001", *extra)

    def check(self, name):
        result = run_script([sys.executable, str(SCRIPTS / name), "--root", str(self.root),
                             "--workflow-id", self.workflow, "--now", self.now, "--json"])
        return json.loads(result.stdout)

    def validate_state_cli(self):
        return run_script([sys.executable, str(SCRIPTS / "validate_runtime_state.py"), "--root", str(self.root),
                           "--state", str(self.path)])

    def assert_refused(self, expected_code, *extra, pre=False, report=True, fragment=None):
        before = self.path.read_bytes()
        envelope_before = self.envelope_path.read_bytes() if self.envelope_path.exists() else None
        metrics_before = self.metrics.read_bytes() if self.metrics.exists() else None
        result, output = self.open_pre(*extra) if pre else self.open(*extra, report=report)
        self.assertEqual(result.returncode, expected_code, result.stdout + result.stderr)
        self.assertFalse(output["valid"])
        self.assertFalse(output["dispatch_authorized"])
        self.assertTrue(output["errors"])
        if fragment is not None:
            self.assertIn(fragment, json.dumps(output["errors"]), output["errors"])
        for key in ("cycle_token", "envelope_path", "stage_clock", "intake"):
            self.assertIsNone(output[key])
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(self.envelope_path.read_bytes() if self.envelope_path.exists() else None, envelope_before)
        self.assertEqual(self.metrics.read_bytes() if self.metrics.exists() else None, metrics_before)
        return output


class OpenTests(CoreStageFixture):
    CAPTURE = "pre_open_testing"

    def test_vp001_open_testing_fixture_o1(self):
        before = copy.deepcopy(self.state)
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
                         f".agents/orchestration/runtime/{self.workflow}-evidence/tester-dispatch-envelope.json")

        state = json.loads(self.path.read_text(encoding="utf-8"))
        clock = state["execution"]["stage_clock"]
        self.assertEqual((clock["state"], clock["dispatched_at"], clock["returned_at"], clock["slo_minutes"]),
                         ("TESTING", self.now, None, 20))
        self.assertEqual((clock["checked_at"], clock["elapsed_minutes"], clock["status"], clock["escalations"]),
                         (None, None, "within_slo", []))
        self.assertEqual(output["stage_clock"], clock)
        returned = state["execution"]["dispatch_return"]
        self.assertEqual((returned["cycle_token"], returned["handle"], returned["wait_started_at"],
                          returned["status"], returned["triage"]), (token, "tracked_task", self.now, "waiting", []))
        self.assertNotIn("last_verdict", returned)
        self.assertEqual(state["metadata"]["updated_at"], self.now)

        # DEC-003: only stage_clock, dispatch_return and metadata.updated_at differ from the input state.
        expected, actual = copy.deepcopy(before), copy.deepcopy(state)
        for data in (expected, actual):
            data["metadata"].pop("updated_at", None)
            data.setdefault("execution", {}).pop("stage_clock", None)
            data["execution"].pop("dispatch_return", None)
        self.assertEqual(actual, expected)

        envelope = json.loads(self.envelope_path.read_text(encoding="utf-8"))
        envelope_artifacts = {key: before["artifacts"][key] for key in FOUR}
        envelope_artifacts["test_execution_plan"] = before["artifacts"]["test_execution_plan"]
        envelope_artifacts["implementation_or_remediation_report"] = before["artifacts"]["implementation_report"]
        self.assertEqual(envelope, {
            "workflow_id": self.workflow, "workflow_name": before["workflow_name"], "current_state": "TESTING",
            "agent": "tester", "cycle_token": token, "handle": "tracked_task",
            "testing_source_state": before["testing"]["source_state"],
            "artifacts": envelope_artifacts,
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
        paths = [before["artifacts"][key] for key in FOUR]
        paths += [before["artifacts"]["test_execution_plan"], before["artifacts"]["implementation_report"]]
        planning = sum((self.root / path).stat().st_size for path in paths[:4])
        self.assertEqual(intake["planning_bytes"], planning)
        self.assertEqual(intake["files"], len(paths))
        self.assertEqual(intake["bytes"], sum((self.root / path).stat().st_size for path in paths))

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
                self.snapshot()
                self.assert_refused(1, "--report", report, report=False)
        self.snapshot()
        self.state["artifacts"]["implementation_report"] = None
        self.write_state()
        self.assert_refused(1, report=False)

    def test_vp002_open_refuses_invalid_state_without_side_effects(self):
        # On a real core state approval and verification-plan byte faults
        # surface through the candidate gate (refusal exit 2) before envelope
        # validation; the remaining faults are envelope/plan-level failures
        # (exit 1). Each refusal must name its intended diagnostic, not only a
        # nonzero exit.
        for fault, expected, fragment in (
                ("approval", 2, "Checked plan, approval, scope and intent disagree"),
                ("missing_spec", 1, "artifacts.spec: missing, symlinked or outside workspace"),
                ("unknown_case", 2, "Approved verification bytes or mode changed"),
                ("wrong_state", 2, "current_state 'IMPLEMENTATION' is not a tester-owned state")):
            with self.subTest(fault=fault):
                self.snapshot()
                if fault == "approval":
                    self.state["approval"]["status"] = "pending"
                elif fault == "missing_spec":
                    (self.root / self.state["artifacts"]["spec"]).unlink()
                elif fault == "unknown_case":
                    (self.root / self.state["artifacts"]["verification_plan"]).write_text(
                        "REQ-001 VP-999\n", encoding="utf-8")
                else:
                    self.state.update(current_state="IMPLEMENTATION", active_agent="implementer")
                self.write_state()
                self.assert_refused(expected, fragment=fragment)

    def hub_record(self, record_id="exp_001", question_id="q_paths", **changes):
        """Valid DEC-001 explorer-evidence/v1 record for the captured workflow."""
        record = {
            "context_hub": "explorer-evidence/v1", "record_id": record_id, "workflow_id": self.workflow,
            "producer_role": "explorer",
            "dispatch": {"token": record_id, "question_id": question_id, "origin": "root",
                         "state": "CODEBASE_EXPLORATION"},
            "handoff_ref": f".agents/orchestration/runtime/{self.workflow}-evidence/handoffs/{record_id}.md",
            "handoff_sha256": "a" * 64, "head_commit": "b" * 40,
            "cited_sources": [{"path": "src/a.py", "sha256": "c" * 64}],
            "accepted_by": "orchestrator", "supersedes": [], "producer_gaps": [],
        }
        record.update(changes)
        return record

    def add_outputs(self, entries):
        base = len(self.state["metadata"]["raw_context"]["agent_outputs"])
        self.state["metadata"]["raw_context"]["agent_outputs"] += entries
        self.write_state()
        return base

    def withdraw_to_legacy_string(self, index):
        """Simulated owner response, applied only AFTER the validator reported the entry (DEC-003)."""
        entries = self.state["metadata"]["raw_context"]["agent_outputs"]
        original_text = json.dumps(entries[index])
        entries[index] = original_text
        self.write_state()
        with (self.evidence / "context-gaps.jsonl").open("a", encoding="utf-8") as log:
            log.write(json.dumps({"dispatch": "planner-1", "type": "fallback",
                                  "quote": f"agent_outputs[{index}]"}) + "\n")
        return original_text

    def test_vp003_validator_reported_hub_entry_is_withdrawn_then_single_open_succeeds(self):
        invalid_sets = {
            "bad handoff hash": ([self.hub_record(handoff_sha256="bad")], 0),
            "nested origin": ([self.hub_record(dispatch={"token": "exp_001", "question_id": "q", "origin": "nested",
                                                         "state": "CODEBASE_EXPLORATION"})], 0),
            "supersedes a different question": ([self.hub_record("exp_001", "q_a"),
                                                 self.hub_record("exp_002", "q_b", supersedes=["exp_001"])], 1),
        }
        for case, (entries, offset) in invalid_sets.items():
            with self.subTest(case=case):
                self.snapshot()
                base = self.add_outputs(entries)
                bad_index = base + offset
                # Existing stage validation reports the exact entry and refuses with no side effects.
                output = self.assert_refused(1)
                self.assertIn(f"agent_outputs[{bad_index}]", json.dumps(output["errors"]))
                reported = self.validate_state_cli()
                self.assertNotEqual(reported.returncode, 0)
                self.assertIn(f"agent_outputs[{bad_index}]", reported.stdout + reported.stderr)
                # Owner response after the failure: original JSON text preserved as a legacy string, one fallback.
                original = json.dumps(self.state["metadata"]["raw_context"]["agent_outputs"][bad_index])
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
                self.assertEqual(len(state["metadata"]["raw_context"]["agent_outputs"]), base + len(entries))

    def test_vp003_withdrawal_never_hides_dual_key_result_errors(self):
        dual_key = {**self.hub_record("exp_002"), "result_contract": "result-contract/v0",
                    "dispatch_id": "impl-001", "agent": "implementer", "variant": "implementer.change",
                    "result_ref": "evidence/results/impl-001.result.json",
                    "acceptance_ref": "evidence/results/impl-001.acceptance.json"}
        base = self.add_outputs([self.hub_record(handoff_sha256="bad"), dual_key])
        errors = json.dumps(self.assert_refused(1)["errors"])
        self.assertIn(f"agent_outputs[{base}]", errors)
        self.assertIn(f"agent_outputs[{base + 1}]", errors)
        self.withdraw_to_legacy_string(base)
        errors = json.dumps(self.assert_refused(1)["errors"])
        self.assertIn(f"agent_outputs[{base + 1}]", errors)
        self.assertNotIn(f"agent_outputs[{base}]", errors)
        self.assertEqual(self.state["metadata"]["raw_context"]["agent_outputs"][base + 1], dual_key)

    def test_vp003_hub_state_never_hides_an_unrelated_approval_refusal(self):
        self.state["approval"]["status"] = "pending"
        self.add_outputs([self.hub_record()])
        # The candidate gate surfaces the approval refusal (exit 2) before the
        # hub entry is even reported; the hub state never hides it.
        self.assertIn("Checked plan, approval, scope and intent disagree",
                      json.dumps(self.assert_refused(2)["errors"]))

    def test_vp003_valid_hub_records_and_supersession_chain_keep_single_open_semantics(self):
        entries = [self.hub_record("exp_001"), self.hub_record("exp_002", supersedes=["exp_001"]),
                   self.hub_record("exp_003", supersedes=["exp_002"]), self.hub_record("exp_004", "q_other")]
        base = self.add_outputs(entries)
        result, output = self.open()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(output["valid"])
        state = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(state["metadata"]["raw_context"]["agent_outputs"][base:], entries)
        self.assertEqual(state["execution"]["dispatch_return"]["cycle_token"], output["cycle_token"])
        self.assertEqual(state["execution"]["dispatch_return"]["status"], "waiting")
        self.assertFalse((self.evidence / "context-gaps.jsonl").exists())

    def test_vp007_draft_and_unresolved_plans_are_not_dispatchable(self):
        from tester_stage import plan_errors

        for name, plan, fragment in (
                ("draft", {"case_ids": ["VP-001"], "draft": True}, "draft"),
                ("unresolved", {"case_ids": ["VP-001"],
                                "unresolved_cases": [{"case_id": "VP-001", "reason": "trigger_not_evaluated"}]},
                 "VP-001")):
            with self.subTest(plan=name):
                self.assertIn(fragment, json.dumps(plan_errors(plan)))
        for name, plan in (("absent", {"case_ids": ["VP-001"]}),
                           ("empty", {"case_ids": ["VP-001"], "unresolved_cases": []})):
            with self.subTest(plan=name):
                self.assertEqual(plan_errors(plan), [])
        # One open-level refusal on the core state: the real plan slot file is a draft.
        self.snapshot()
        self.plan_path().write_text(json.dumps({"case_ids": ["VP-001"], "draft": True}), encoding="utf-8")
        output = self.assert_refused(1)
        self.assertIn("draft", json.dumps(output["errors"]))

    def test_cr004_non_json_or_non_object_plan_is_not_dispatchable(self):
        # CR-004 / VP-007: an unreadable plan can never be cleared of draft or unresolved cases.
        for name, raw in (("not_json", "not json {"), ("array", "[1, 2]"), ("string", '"text"'), ("empty", "")):
            with self.subTest(plan=name):
                self.snapshot()
                self.plan_path().write_text(raw, encoding="utf-8")
                output = self.assert_refused(1)
                self.assertIn("JSON object required to evaluate draft and tier rules", json.dumps(output["errors"]))

    def test_cr003_failed_state_replace_commits_nothing(self):
        for prior_envelope in (False, True):
            with self.subTest(prior_envelope=prior_envelope):
                self.snapshot()
                if prior_envelope:
                    result, _ = self.open()
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                else:
                    # The copied prior-cycle envelope is removed: tester_stage.py:660-662 promises a failed state
                    # replace leaves no new envelope, so none may appear when none existed.
                    self.envelope_path.unlink()
                    self.assertFalse(self.envelope_path.exists())
                state_before = self.path.read_bytes()
                envelope_before = self.envelope_path.read_bytes() if self.envelope_path.exists() else None
                metrics_before = self.metrics.read_bytes() if self.metrics.exists() else None
                import tester_stage
                from unittest.mock import patch
                with patch.object(tester_stage, "replace_locked",
                                  side_effect=PermissionError(13, "simulated state replace failure")):
                    result, output = self.open()
                self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertFalse(output["valid"])
                self.assertFalse(output["dispatch_authorized"])
                self.assertIn("simulated state replace failure", json.dumps(output["errors"]))
                self.assertEqual(self.path.read_bytes(), state_before)
                if prior_envelope:
                    self.assertEqual(self.envelope_path.read_bytes(), envelope_before)
                else:
                    self.assertFalse(self.envelope_path.exists())
                self.assertEqual(self.metrics.read_bytes() if self.metrics.exists() else None, metrics_before)
                self.assertEqual(list((self.root / ".agents/orchestration/runtime").rglob("*.tmp")), [])

    def test_pre_open_fixture_o2(self):
        self.snapshot("pre_open_pre_implement_testing")
        before = copy.deepcopy(self.state)
        result, output = self.open_pre()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(output["valid"])
        self.assertFalse(output["dispatch_authorized"])
        self.assertRegex(output["cycle_token"], r"^pre-[0-9a-f]{32}$")
        self.assertEqual(output["pre_tier"], {"tier": "standard", "eligible": None, "reasons": []})
        envelope = json.loads(self.envelope_path.read_text(encoding="utf-8"))
        envelope_artifacts = {key: before["artifacts"][key] for key in FOUR}
        envelope_artifacts["pre_test_execution_plan"] = before["artifacts"]["pre_test_execution_plan"]
        self.assertEqual(envelope, {
            "workflow_id": self.workflow, "workflow_name": before["workflow_name"],
            "current_state": "PRE_IMPLEMENT_TESTING", "agent": "tester", "cycle_token": output["cycle_token"],
            "handle": "tracked_task", "artifacts": envelope_artifacts,
            "assignments": {"requirement_ids": ["REQ-001"], "case_ids": ["VP-001"]}})
        state = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(state["execution"]["stage_clock"]["state"], "PRE_IMPLEMENT_TESTING")
        self.assertEqual(state["execution"]["stage_clock"]["slo_minutes"], 30)
        self.assertEqual(state["execution"]["dispatch_return"]["cycle_token"], output["cycle_token"])

    def micro(self, change=None):
        """Real PRE fixture claiming tier micro; ``change(plan, projection)`` may perturb state/plan/projection."""
        self.snapshot("pre_open_pre_implement_testing")
        verification = self.root / self.state["artifacts"]["verification_plan"]
        plan = json.loads(self.plan_path().read_text(encoding="utf-8"))
        plan.update(tier="micro", tier_rationale="one file, one reused check",
                    obligations=[StageFixture.obligation(f"PRE-O-00{n}") for n in range(1, 3)])
        projection = {"source": {"path": self.state["artifacts"]["verification_plan"],
                                 "sha256": hashlib.sha256(verification.read_bytes()).hexdigest()},
                      "verification_plan": {"cases": [{"id": "VP-001", "risk_tags": []}]}}
        if change:
            change(plan, projection)
        self.write_state()
        self.plan_path().write_text(json.dumps(plan), encoding="utf-8")
        if projection is not None:
            (self.evidence / "verification-plan.normalized.json").write_text(json.dumps(projection), encoding="utf-8")

    # knowledge_runtime.inspect refuses every core/native v6 state ("Default v6 requires core adapter phases"),
    # so a micro claim on the real fixture can never be eligible; the baseline is exactly this one reason.
    BASE = "knowledge_scope_unverified"

    def test_vp008_micro_claim_on_the_core_fixture_has_only_the_unverified_knowledge_reason(self):
        self.micro()
        self.assert_refused(1, pre=True)
        result, output = self.open_pre()
        self.assertEqual(output["pre_tier"], {"tier": "micro", "eligible": False, "reasons": [self.BASE]})

    def test_vp008_each_micro_violation_is_refused_with_exactly_its_reasons(self):
        def scope(*entries):
            return lambda plan, projection: self.state["approval"].update(approved_scope=list(entries))

        def obligations(count):
            return lambda plan, projection: plan.update(
                obligations=[StageFixture.obligation(f"PRE-O-00{n}") for n in range(1, count + 1)])

        def create(plan, projection):
            plan["obligations"][0]["artifact_action"] = "create"

        def risk(plan, projection):
            projection["verification_plan"]["cases"][0]["risk_tags"] = ["security-boundary"]

        def preparation(plan, projection):
            (self.root / "plan").mkdir(exist_ok=True)
            (self.root / "plan/prep.json").write_text("{}\n", encoding="utf-8")
            self.state["artifacts"]["codebase_preparation_manifest"] = "plan/prep.json"

        def stale(plan, projection):
            projection["source"]["sha256"] = "0" * 64

        def other(plan, projection):
            projection["source"]["path"] = "plan/other.md"

        def uncovered(plan, projection):
            plan["obligations"] = [StageFixture.obligation("PRE-O-001", ids=("REQ-001",))]

        base = [self.BASE]
        # A changed approved_scope is rejected earlier (exit 2) by the checked-intent match, before any tier verdict;
        # the scope-size/not-file reasons are covered by MicroTierReasonsTests.
        for name, entries in (("three_scope_entries", ("src/refund/new.py", "src/a.py", "src/b.py")),
                              ("directory_scope", ("src/refund/new.py", "src/"))):
            with self.subTest(violation=name):
                self.micro(scope(*entries))
                output = self.assert_refused(2, pre=True, fragment="Checked plan, approval, scope and intent disagree")
                self.assertFalse(self.envelope_path.exists())
        for name, change, reasons in (
                ("five_obligations", obligations(5), base + ["obligation_count"]),
                ("create_action", create, base + ["artifact_action_create"]),
                ("risk_tag", risk, base + ["risk_tags_present"]),
                ("preparation", preparation, base + ["preparation_present"]),
                ("no_rationale", lambda plan, projection: plan.pop("tier_rationale"), base + ["missing_tier_rationale"]),
                ("zero_obligations", obligations(0), base + ["zero_obligation"]),
                ("no_projection", lambda plan, projection: projection.clear(), base + ["risk_tags_unverifiable"]),
                ("stale_projection", stale, base + ["risk_tags_unverifiable"]),
                ("other_source_path", other, base + ["risk_tags_unverifiable"]),
                ("obligation_without_case", lambda plan, projection: plan.update(obligations=[
                    StageFixture.obligation("PRE-O-001", ids=("REQ-001",))]), base + ["risk_tags_unverifiable"])):
            with self.subTest(violation=name):
                self.micro(change)
                self.assert_refused(1, pre=True)
                result, output = self.open_pre()
                self.assertEqual((output["pre_tier"]["tier"], output["pre_tier"]["eligible"]), ("micro", False))
                self.assertCountEqual(output["pre_tier"]["reasons"], reasons)
                self.assertFalse(self.envelope_path.exists())

    def test_pre_open_refuses_testing_only_arguments(self):
        for extra in (("--report", self.state["artifacts"]["implementation_report"]),
                      ("--testing-source-state", "IMPLEMENTATION")):
            with self.subTest(extra=extra):
                self.snapshot("pre_open_pre_implement_testing")
                self.assert_refused(1, *extra, pre=True, fragment="--report: PRE has no implementation"
                                    if extra[0] == "--report" else
                                    "--testing-source-state: PRE must not supply testing_source_state")


class CloseTests(CoreStageFixture):
    CAPTURE = "pre_close_testing"

    def test_vp003_vp004_close_matches_checker_verdicts_and_never_claims_acceptance(self):
        for case, verdict in (("absent", "not_started"), ("stale", "stale_leftover"), ("sidecar", "in_progress"),
                              ("delivered", "delivered"), ("failed", "delivered"), ("exceeded", "delivered")):
            with self.subTest(case=case):
                self.snapshot()
                token = self.state["execution"]["dispatch_return"]["cycle_token"]
                report_path = self.root / self.report_ref()
                if case == "absent":
                    # No current or prior-cycle report evidence at all.
                    report_path.unlink()
                    (self.evidence / "pre-test-report.md").unlink()
                elif case == "stale":
                    self.report_mutate(lambda data: data.update(cycle_token="old"))
                elif case == "sidecar":
                    # The current-cycle sidecar must be the only evidence left.
                    report_path.unlink()
                    (self.evidence / "pre-test-report.md").unlink()
                    (self.evidence / "cycle-state.json").write_text(
                        json.dumps({"cycle_token": token, "phase": "running", "updated_at": self.now}),
                        encoding="utf-8")
                elif case == "failed":
                    self.report_mutate(lambda data: data.update(
                        status="blocked", case_results=[],
                        conclusion={"result": "blocked", "blocking_failures": ["fixture runner unavailable"]},
                        failures=[{"classification": "environment_or_tooling",
                                   "probable_cause": "fixture runner unavailable"}]))
                elif case == "exceeded":
                    from datetime import datetime, timedelta
                    earlier = (datetime.fromisoformat(self.now) - timedelta(hours=10)).isoformat()
                    self.state["execution"]["stage_clock"]["dispatched_at"] = earlier
                    self.write_state()
                before = json.loads(self.path.read_text(encoding="utf-8"))
                metrics_before = self.metrics.read_bytes()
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
                    self.assertEqual(clock["returned_at"], self.now)
                    self.assertIsNotNone(clock["elapsed_minutes"])
                    self.assertTrue(output["runtime_updated"])
                    self.assertNotEqual(self.metrics.read_bytes(), metrics_before)
                else:
                    self.assertIsNone(clock.get("returned_at"))
                    self.assertIsNone(clock.get("elapsed_minutes"))
                    self.assertEqual(self.metrics.read_bytes(), metrics_before)
                    self.assertEqual(output["telemetry"], {"written": False, "path": None, "error": None})
                if case == "failed":
                    self.assertNotRegex(json.dumps(output), r'"(?:passed|accepted|tests_passed)"')

    def test_close_without_a_recorded_attempt_is_refused(self):
        self.state["execution"]["dispatch_return"] = None
        self.write_state()
        before = self.path.read_bytes()
        result, _ = self.run_stage("close")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertEqual(self.path.read_bytes(), before)


class SAbandonTests(CoreStageFixture):
    """AC-001/002/003/007: protected retirement of an unused S tester token.

    The fixture is driven from a genuinely bootstrapped ``knowledge-core/flex-v2``
    delivery: the exact pristine fragment was published through ``knowledge_bootstrap``
    under the fixture-local writer switch before the lifecycle, so its policy pin, intent
    provenance and plan-check lineage are S-created rather than relabelled. The switch
    stays active for child CLIs only inside each test.
    """

    CAPTURE = "s_pre_open_pre_implement_testing"
    S_PROFILE = "knowledge-core/flex-v2"
    S_CAPTURE = True

    def setUp(self):
        from test_knowledge_candidate_integration import s_writer_enabled
        guard = s_writer_enabled()
        guard.__enter__()
        self.addCleanup(guard.__exit__, None, None, None)
        super().setUp()
        knowledge = self.state["execution"]["project_knowledge"]
        self.assertEqual(knowledge.get("contract_profile"), self.S_PROFILE)
        self.assertIsInstance(knowledge.get("policy"), dict)
        self.assertIsInstance(knowledge.get("retry_policy"), dict)
        self.assertNotIn("worktree_identity", knowledge)

    def open_waiting(self):
        result, output = self.open_pre()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return output["cycle_token"]

    def test_vp002_abandon_unused_token_then_reopen_as_attempt_one(self):
        self.require_abandon()
        token = self.open_waiting()
        before = json.loads(self.path.read_text(encoding="utf-8"))
        result = self.abandon(token, hashlib.sha256(self.path.read_bytes()).hexdigest())
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        output = json.loads(result.stdout)
        self.assertFalse(output["dispatch_authorized"])
        self.assertEqual(output["retired_cycle_token"], token)
        after = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(after["testing"], before["testing"])
        self.assertEqual(after["history"], before["history"])
        self.assertIsNone(after["execution"].get("dispatch_return"))
        records = after["execution"]["project_knowledge"]["tester_abandonments"]
        self.assertEqual(len(records), 1)
        record = records[0]
        self.assertEqual(record["contract"], "tester-abandonment/v1")
        self.assertEqual(record["cycle_token"], token)
        self.assertEqual(record["phase"], "PRE_IMPLEMENT_TESTING")
        self.assertIsNone(record["previous_digest"])
        # The replacement starts a fresh unconsumed token at attempt 1, and an
        # implicit second open cannot launder it into another attempt.
        replacement = self.open_waiting()
        self.assertNotEqual(replacement, token)
        envelope = json.loads(self.envelope_path.read_text(encoding="utf-8"))
        self.assertEqual(envelope["cycle_token"], replacement)
        before_bytes = self.path.read_bytes()
        result = self.run_raw("open", "--case-id", "VP-001", "--requirement-id", "REQ-001")
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertEqual(self.path.read_bytes(), before_bytes)
        self.assertFalse((self.evidence / "pre-test-report.md").exists())

    def test_vp003_unsafe_activity_refuses_and_idle_history_does_not_block(self):
        self.require_abandon()
        token = self.open_waiting()
        marker = self.evidence / "core-parent-live.json"
        marker.write_text("{}\n", encoding="utf-8")
        try:
            before = self.path.read_bytes()
            result = self.abandon(token, hashlib.sha256(before).hexdigest())
            self.assertNotEqual(result.returncode, 0, result.stdout)
            self.assertFalse(json.loads(result.stdout)["dispatch_authorized"])
            self.assertEqual(self.path.read_bytes(), before)
        finally:
            marker.unlink()
        # A retained arm keeps authority and leaves the waiting token intact.
        state = json.loads(self.path.read_text(encoding="utf-8"))
        state["execution"]["project_knowledge"]["outstanding_boundary"] = {
            "ref": ".agents/orchestration/runtime/" + self.workflow + "-evidence/armed-boundary.json",
            "sha256": "a" * 64}
        self.path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
        before = self.path.read_bytes()
        result = self.abandon(token, hashlib.sha256(before).hexdigest())
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertEqual(self.path.read_bytes(), before)
        # Once the arm is gone, only verified idle history remains and retirement succeeds.
        state["execution"]["project_knowledge"].pop("outstanding_boundary")
        self.path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
        result = self.abandon(token, hashlib.sha256(self.path.read_bytes()).hexdigest())
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        after = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(len(after["execution"]["project_knowledge"]["tester_abandonments"]), 1)

    def test_vp007_cancel_after_abandon_needs_fresh_confirmation_and_no_report(self):
        from check_knowledge_targets import CheckError, canonical_digest, digest_bytes
        from knowledge_bootstrap import canonical_bytes
        from knowledge_transition_history import verify_cancel_confirmation

        self.require_abandon()
        token = self.open_waiting()
        pre_sha = hashlib.sha256(self.path.read_bytes()).hexdigest()
        result = self.abandon(token, pre_sha)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        state = json.loads(self.path.read_text(encoding="utf-8"))
        post_sha = hashlib.sha256(self.path.read_bytes()).hexdigest()
        self.assertNotEqual(post_sha, pre_sha)
        # The retired token cannot fabricate a tester result or blocker.
        before = self.path.read_bytes()
        result = self.run_raw("close")
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertFalse((self.evidence / "pre-test-report.md").exists())
        self.assertFalse((self.evidence / "test-report.json").exists())
        self.assertIsNone(state["execution"].get("blocker"))
        knowledge = state["execution"]["project_knowledge"]
        tail = knowledge.get("boundary_history", [])[-1:]

        def store(name, value):
            raw = canonical_bytes(value)
            ref = ".agents/orchestration/runtime/" + self.workflow + "-evidence/" + name
            target = self.root / ref
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw)
            return {"ref": ref, "sha256": digest_bytes(raw)}

        base = {"contract": "knowledge-core-user-cancellation/v1", "workflow_id": self.workflow,
                "from_state": "PRE_IMPLEMENT_TESTING", "decision": "cancel",
                "history_digest": canonical_digest(state["history"]), "intent": knowledge["intent"],
                "boundary_history_tail": tail,
                "user_message": "Fixture user explicitly cancels the abandoned PRE stage"}
        stale = store("stale-cancel-confirmation.json", {**base, "state_sha256": pre_sha})
        decision = {"from_state": "PRE_IMPLEMENT_TESTING", "cancel_confirmation": stale}
        with self.assertRaises(CheckError):
            verify_cancel_confirmation(self.root, self.workflow, decision, state["history"],
                                       knowledge["intent"], tail, post_sha)
        fresh = store("fresh-cancel-confirmation.json", {**base, "state_sha256": post_sha})
        value = verify_cancel_confirmation(self.root, self.workflow,
                                           {**decision, "cancel_confirmation": fresh},
                                           state["history"], knowledge["intent"], tail, post_sha)
        self.assertEqual(value["state_sha256"], post_sha)

class TelemetryTests(CoreStageFixture):
    CAPTURE = "pre_close_testing"

    def lines(self):
        return [json.loads(line) for line in self.metrics.read_text(encoding="utf-8").splitlines()]

    def test_vp005_one_record_per_attempt_with_unknowns_null(self):
        from tester_stage import attempt_record

        envelope = json.loads(self.envelope_path.read_text(encoding="utf-8"))
        record = attempt_record(self.root, self.workflow, self.state, "TESTING", [], envelope, NOW, "delivered")
        self.assertEqual(record["schema"], 1)
        for key, value in (("cycle_token", self.state["execution"]["dispatch_return"]["cycle_token"]),
                           ("workflow_id", self.workflow), ("workflow_name", "wf_feature_development"),
                           ("phase", "TESTING"), ("cycle", self.state["testing"]["cycle"]), ("attempt", 1),
                           ("handle", "tracked_task"), ("outcome", "delivered"),
                           ("dispatched_at", self.now), ("returned_at", None), ("retest", False),
                           ("zero_obligation", False), ("runner_seconds", None), ("recorded_at", NOW)):
            self.assertEqual(record[key], value, key)
        self.assertIsNone(record["elapsed_minutes"])
        self.assertEqual(record["usage"], {**dict.fromkeys(USAGE_KEYS), "source": "unavailable"})
        self.assertIsNone(record["interruptions"]["reported"])

    def close_delivered(self, *extra):
        result, output = self.run_stage("close", *extra)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(output["delivered"])

    def test_interruption_flags(self):
        self.close_delivered("--interruption", "quota=3", "--interruption", "tool")
        self.assertEqual(self.lines()[-1]["interruptions"]["reported"],
                         [{"kind": "quota", "minutes": 3}, {"kind": "tool", "minutes": None}])
        self.snapshot()
        self.close_delivered("--no-interruptions")
        self.assertEqual(self.lines()[-1]["interruptions"]["reported"], [])
        self.snapshot()
        # A conflicting interruption declaration is refused before any write.
        before = self.path.read_bytes()
        result, _ = self.run_stage("close", "--no-interruptions", "--interruption", "quota")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertEqual(self.path.read_bytes(), before)

    def test_vp005_unwritable_metrics_path_does_not_change_the_verdict(self):
        self.metrics.unlink()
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
        from test_runtime_state_publication import host_request, submit_request
        from knowledge_bootstrap import canonical_bytes
        from test_check_knowledge_targets import sha256
        from knowledge_core import prepare, CLAIM
        from test_check_result_contract import build_dispatch

        self.snapshot("pre_open_testing")
        for key, value in (("user.name", "Fixture"), ("user.email", "fixture@example.invalid")):
            subprocess.run(["git", "-C", str(self.root), "config", key, value],
                           check=True, capture_output=True)
        open_args = ("--case-id", "VP-001", "--requirement-id", "REQ-001",
                     "--testing-source-state", self.state["testing"]["source_state"],
                     "--report", self.state["artifacts"]["implementation_report"])
        metrics_before = self.metrics.read_bytes()
        result, first = self.run_stage("open", *open_args)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse(first["superseded_attempt_recorded"])
        self.assertEqual(self.metrics.read_bytes(), metrics_before)
        result, second = self.run_stage("open", *open_args)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(second["superseded_attempt_recorded"])
        first_bytes = self.metrics.read_bytes()
        self.assertTrue(first_bytes.startswith(metrics_before))
        superseded = json.loads(first_bytes.splitlines()[-1])
        self.assertEqual((superseded["cycle_token"], superseded["outcome"], superseded["attempt"]),
                         (first["cycle_token"], "superseded_unclosed", 1))
        for key in ("returned_at", "elapsed_minutes", "runner_seconds"):
            self.assertIsNone(superseded[key], key)
        self.assertEqual(superseded["usage"], {**dict.fromkeys(USAGE_KEYS), "source": "unavailable"})
        self.assertIsNone(superseded["interruptions"]["reported"])
        self.assertFalse(superseded["retest"])

        # Arm and claim the redispatched attempt through the real publishers.
        state = json.loads(self.path.read_text(encoding="utf-8"))
        state["artifacts"]["test_report"] = self.report_ref()
        self.path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
        # The real final-report shape for the current plan, delivered under the
        # second token (the same lifecycle writes it under the first).
        report = {"status": "passed", "cycle_token": second["cycle_token"],
                  "verification_plan_ref": state["artifacts"]["verification_plan"],
                  "test_execution_plan_ref": state["artifacts"]["test_execution_plan"],
                  "source_change_ref": state["artifacts"]["implementation_report"],
                  "testing_source_state": state["testing"]["source_state"],
                  "case_results": [{"case_id": "VP-001", "result": "passed", "evidence_mode": "executed",
                                    "evidence_refs": [state["artifacts"]["implementation_report"]]}],
                  "conclusion": {"result": "passed", "blocking_failures": []}, "failures": []}
        (self.root / self.report_ref()).write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        def save(ref, value):
            raw = canonical_bytes(value)
            (self.root / ref).write_bytes(raw)
            return {"ref": ref, "sha256": sha256(raw)}
        did = "testing-redispatch-1-2"
        dispatch = build_dispatch(workflow_id=self.workflow, dispatch_id=did, current_state="TESTING",
            agent="tester", variant="tester.verify", allowed_events=["tests_passed", "testing_blocked"],
            mutation_boundary={"ownership": "test_only", "write_intent": "test_artifacts", "baseline_required": True})
        dispatch["agent_config"]["repository_root"] = str(self.root)
        request = {"dispatch": save(f".agents/orchestration/runtime/{self.workflow}-evidence/{did}-dispatch.json",
                                    dispatch),
                   "allowed_paths": ["tests/test_refund.py"]}
        proposal = prepare(self.root, state, request)
        request["baseline"] = save(f".agents/orchestration/runtime/{self.workflow}-evidence/{did}-baseline.json",
                                  proposal["baseline"])
        request["preflight"] = save(f".agents/orchestration/runtime/{self.workflow}-evidence/{did}-preflight.json",
                                    proposal["preflight"])
        boundary = dict(proposal["boundary"], baseline=request["baseline"], preflight=request["preflight"])
        request["boundary"] = save(f".agents/orchestration/runtime/{self.workflow}-evidence/{did}-boundary.json",
                                   boundary)
        state_ref = f".agents/orchestration/runtime/{self.workflow}.json"
        armed = submit_request(self.root, self.workflow, sha256(self.path.read_bytes()),
                               f"{self.workflow}:redispatch-arm", "arm", request)
        self.assertEqual(armed["status"], "committed")
        claim = save(f".agents/orchestration/runtime/{self.workflow}-evidence/{did}-claim.json",
            {"contract": CLAIM, "workflow_id": self.workflow, "boundary": request["boundary"],
             "dispatch_id": did, "intent_digest": state["execution"]["project_knowledge"]["intent"]["sha256"]})
        served = host_request(self.root, "submit", {
            "workflow_id": self.workflow, "expected_revision": armed["revision"],
            "operation_id": f"{self.workflow}:redispatch-claim", "action": "claim",
            "payload": {"boundary": request["boundary"], "claim": claim}})
        claimed = served["result"]
        self.assertEqual(claimed["status"], "committed")
        attempt_id = claimed["result"]["attempt_id"]
        sessions = tempfile.TemporaryDirectory()
        self.addCleanup(sessions.cleanup)
        session = Path(sessions.name) / (did + "-session.jsonl")
        session.write_text("{}\n", encoding="utf-8")
        native = {"tool_call_id": did, "index": 0, "role": "tester"}
        host_request(self.root, "native-event", {
            "workflow_id": self.workflow, "attempt_id": attempt_id,
            "event": {**native, "status": "admitted"}}, reservation=served["reservation"])
        host_request(self.root, "native-event", {
            "workflow_id": self.workflow, "attempt_id": attempt_id,
            "event": {**native, "status": "started", "child_id": did,
                      "session_file": str(session.resolve())}})
        frozen = host_request(self.root, "native-event", {
            "workflow_id": self.workflow, "attempt_id": attempt_id,
            "event": {**native, "status": "completed", "child_id": did,
                      "session_file": str(session.resolve())}})["result"]
        snapshot = frozen["snapshot"]
        reconciled = submit_request(self.root, self.workflow, sha256(self.path.read_bytes()),
            f"{self.workflow}:redispatch-integrate", "reconcile-snapshot",
            {"attempt_id": attempt_id, "oid": snapshot["oid"],
             "expected_old_oid": snapshot["base_oid"], "decision": "integrate"})
        self.assertEqual(reconciled["status"], "committed")

        result, output = self.run_stage("close")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        data = self.metrics.read_bytes()
        self.assertTrue(data.startswith(first_bytes))
        records = self.lines()
        self.assertEqual(len(records), 3)
        delivered = records[2]
        self.assertEqual((delivered["cycle_token"], delivered["outcome"], delivered["attempt"]),
                         (second["cycle_token"], "delivered", 2))
        self.assertEqual(delivered["cycle"], superseded["cycle"])
        self.assertTrue(delivered["retest"])
        self.assertIsNotNone(delivered["elapsed_minutes"])


class TelemetryUsageTests(unittest.TestCase):
    def test_vp005_usage_json_records_only_supplied_values(self):
        from tester_stage import parse_usage

        self.assertEqual(parse_usage('{"input_tokens": 1200}'),
                         {**dict.fromkeys(USAGE_KEYS), "input_tokens": 1200, "source": "orchestrator_reported"})
        self.assertEqual(parse_usage('{"input_tokens": -5, "output_tokens": 7, "total_tokens": "x"}'),
                         {**dict.fromkeys(USAGE_KEYS), "output_tokens": 7, "source": "orchestrator_reported"})
        self.assertEqual(parse_usage("[1]"), {**dict.fromkeys(USAGE_KEYS), "source": "invalid_input"})

    def test_interruption_values_are_parsed(self):
        from tester_stage import parse_interruptions

        self.assertEqual(parse_interruptions(["quota=3", "tool"]),
                         [{"kind": "quota", "minutes": 3}, {"kind": "tool", "minutes": None}])
        self.assertEqual(parse_interruptions([]), [])


class MicroTierReasonsTests(unittest.TestCase):
    def test_v6_core_micro_reasons(self):
        from test_check_knowledge_targets import Workspace
        from test_runtime_state_schema import materialize_v6_policy
        from tester_stage import pre_micro_reasons

        root = Workspace(self, index=False).root
        with (root / ".git/info/exclude").open("a", encoding="utf-8") as handle:
            handle.write("\n.agents/orchestration/runtime/\n")
        text = (ROOT / ".agents/orchestration/wf_feature_development/state-model.md").read_text(encoding="utf-8")
        state = json.loads(re.search(r"## Runtime state template[\s\S]*?```json\n([\s\S]*?)\n```", text).group(1))
        state["workflow_id"] = "wf-test"
        state["approval"]["approved_scope"] = ["src/a.py", "src/b.py"]
        state["artifacts"]["verification_plan"] = "plan/verification.md"
        materialize_v6_policy(root, state)
        verification = root / "plan/verification.md"
        verification.parent.mkdir(parents=True)
        verification.write_text("VP-001\n", encoding="utf-8")
        evidence = root / ".agents/orchestration/runtime/wf-test-evidence"
        projection = {"source": {"path": "plan/verification.md", "sha256": hashlib.sha256(verification.read_bytes()).hexdigest()},
                      "verification_plan": {"cases": [{"id": "VP-001", "risk_tags": []}]}}
        plan = {"tier_rationale": "two files, one reused check",
                "obligations": [StageFixture.obligation(f"PRE-O-00{n}") for n in range(1, 5)]}

        def reasons(current_state, current_plan, current_projection):
            path = evidence / "verification-plan.normalized.json"
            if current_projection is None:
                path.unlink(missing_ok=True)
            else:
                path.write_text(json.dumps(current_projection), encoding="utf-8")
            return pre_micro_reasons(root, current_state, current_plan, evidence)

        self.assertEqual(reasons(state, plan, projection), ["knowledge_scope_unverified"])
        for name, reason in (("five", "obligation_count"), ("create", "artifact_action_create"),
                             ("scope", "approved_scope_size"), ("directory", "approved_scope_not_file"),
                             ("risk", "risk_tags_present"), ("preparation", "preparation_present"),
                             ("rationale", "missing_tier_rationale"), ("zero", "zero_obligation"),
                             ("missing", "risk_tags_unverifiable"), ("stale", "risk_tags_unverifiable"),
                             ("other", "risk_tags_unverifiable"), ("uncovered", "risk_tags_unverifiable")):
            with self.subTest(violation=name):
                current_state, current_plan, current_projection = copy.deepcopy((state, plan, projection))
                if name == "five":
                    current_plan["obligations"].append(StageFixture.obligation("PRE-O-005"))
                elif name == "create":
                    current_plan["obligations"][0]["artifact_action"] = "create"
                elif name == "scope":
                    current_state["approval"]["approved_scope"].append("src/c.py")
                elif name == "directory":
                    current_state["approval"]["approved_scope"] = ["src/a.py", "src/"]
                elif name == "risk":
                    current_projection["verification_plan"]["cases"][0]["risk_tags"] = ["security-boundary"]
                elif name == "preparation":
                    current_state["artifacts"]["codebase_preparation_manifest"] = "plan/prep.json"
                elif name == "rationale":
                    current_plan.pop("tier_rationale")
                elif name == "zero":
                    current_plan["obligations"] = []
                elif name == "missing":
                    current_projection = None
                elif name == "stale":
                    current_projection["source"]["sha256"] = "0" * 64
                elif name == "other":
                    current_projection["source"]["path"] = "plan/other.md"
                elif name == "uncovered":
                    current_plan["obligations"] = [StageFixture.obligation("PRE-O-002", ids=("REQ-001",))]
                actual = reasons(current_state, current_plan, current_projection)
                self.assertCountEqual(actual, ["knowledge_scope_unverified", reason])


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
            **self.state["execution"]["project_knowledge"],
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


class HostBoundaryTests(CoreStageFixture):
    CAPTURE = "pre_open_testing"

    def open_args(self):
        return ["--now", self.now, "--testing-source-state", self.state["testing"]["source_state"],
                "--report", self.state["artifacts"]["implementation_report"],
                "--case-id", "VP-001", "--requirement-id", "REQ-001"]

    def action_args(self, action):
        if action == "open":
            return self.open_args()
        if action == "close":
            return ["--now", self.now]
        return ["--cycle-token", "pre-" + "a" * 32,
                "--expected-state-sha256", hashlib.sha256(self.path.read_bytes()).hexdigest()]

    def test_cr002_standalone_and_import_refusals_preserve_runtime(self):
        import io
        from contextlib import redirect_stderr, redirect_stdout
        import tester_stage
        for action in ("open", "close", "abandon"):
            for invocation in ("import", "handler", "standalone"):
                with self.subTest(action=action, invocation=invocation):
                    self.snapshot()
                    args = self.action_args(action)
                    argv = [action, "--root", str(self.root), "--workflow-id", self.workflow, *args]
                    before = runtime_snapshot(self.root)
                    state_before = self.path.read_bytes()
                    if invocation == "import":
                        stdout, stderr = io.StringIO(), io.StringIO()
                        with redirect_stdout(stdout), redirect_stderr(stderr):
                            code = tester_stage.main(argv)
                        text = stdout.getvalue()
                    elif invocation == "handler":
                        parsed = tester_stage.build_parser().parse_args(argv)
                        stdout, stderr = io.StringIO(), io.StringIO()
                        with redirect_stdout(stdout), redirect_stderr(stderr):
                            code = parsed.handler(parsed)
                        text = stdout.getvalue()
                    else:
                        completed = subprocess.run(
                            [sys.executable, str(SCRIPTS / "tester_stage.py"), *argv],
                            capture_output=True, text=True, encoding="utf-8", cwd=str(ROOT))
                        code, text = completed.returncode, completed.stdout
                    output = json.loads(text)
                    self.assertEqual(code, 2, text)
                    self.assertEqual(output["errors"], [HOST_REQUIRED])
                    self.assertEqual(self.path.read_bytes(), state_before)
                    self.assertEqual(runtime_snapshot(self.root), before)

    def test_cr002_summary_and_non_v6_keep_existing_validation(self):
        self.snapshot()
        result = run_script([sys.executable, str(SCRIPTS / "tester_stage.py"),
                             "summary", "--root", str(self.root), "--workflow-id", self.workflow])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(json.loads(result.stdout)["action"], "summary")
        self.snapshot()
        self.state["execution"].pop("project_knowledge", None)
        self.state["workflow_definition_version"] = 5
        self.write_state()
        before = runtime_snapshot(self.root)
        for action in ("open", "close"):
            with self.subTest(action=action):
                args = self.action_args(action)
                result = run_script([sys.executable, str(SCRIPTS / "tester_stage.py"),
                                     action, "--root", str(self.root), "--workflow-id", self.workflow, *args])
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                output = json.loads(result.stdout)
                self.assertNotEqual(output["errors"], [HOST_REQUIRED])
                self.assertIn("current definition is 6", json.dumps(output["errors"]))
                self.assertEqual(runtime_snapshot(self.root), before)

    def test_cr002_hosted_success_and_authorization_refusals(self):
        import shutil
        import tempfile
        from unittest.mock import patch
        import knowledge_operations as operations
        import tester_stage
        from check_knowledge_targets import CheckError
        from knowledge_operations import OperationError, _REQUEST, verify_authorization
        self.snapshot()
        before = self.path.read_bytes()
        open_argv = ["open", "--workflow-id", self.workflow, *self.open_args()]
        parsed = tester_stage.build_parser().parse_args(
            ["open", "--root", str(self.root), "--workflow-id", self.workflow, *self.open_args()])
        revision = hashlib.sha256(before).hexdigest()
        real_load = operations._load
        def stale_load(root, workflow):
            ref, state, _ = real_load(root, workflow)
            return ref, state, "0" * 64
        with patch.object(operations, "_load", side_effect=stale_load):
            with self.assertRaises(OperationError) as stale:
                host_call(self.root, "tester-stage", {"argv": open_argv})
        self.assertEqual(stale.exception.code, "stale_revision")
        self.assertIn("Tester stage revision changed", str(stale.exception))
        self.assertEqual(self.path.read_bytes(), before)
        with self.assertRaisesRegex(tester_stage.Refusal, re.escape(HOST_REQUIRED)):
            tester_stage.run_host_stage(parsed, None, revision)
        class ForeignHost:
            root = self.root

            def actor(self):
                return {"kind": "main"}
        with self.assertRaisesRegex(tester_stage.Refusal, re.escape(HOST_REQUIRED)):
            tester_stage.run_host_stage(parsed, ForeignHost(), revision)
        child = {"kind": "child", "role": "tester", "child_id": "child-1"}
        with self.assertRaises(OperationError) as denied:
            host_call(self.root, "tester-stage", {"argv": open_argv}, actor=child)
        self.assertEqual(denied.exception.code, "not_authorized")
        other = Path(tempfile.mkdtemp(prefix="foreign-root-")).resolve()
        self.addCleanup(shutil.rmtree, other, ignore_errors=True)
        with self.assertRaises(OperationError) as foreign:
            host_call(self.root, "tester-stage", {"argv": open_argv}, envelope_root=other)
        self.assertEqual(foreign.exception.code, "not_authorized")
        token = _REQUEST.set({"workflow_id": "other-workflow", "action": "tester-stage",
                              "operation_id": "other-workflow:tester-stage",
                              "expected_revision": "0" * 64})
        try:
            with self.assertRaisesRegex(CheckError, "Wrong operation for this workflow frontier"):
                host_call(self.root, "tester-stage", {"argv": open_argv})
        finally:
            _REQUEST.reset(token)
        with self.assertRaisesRegex(CheckError, "Missing exact operation and revision provenance"):
            verify_authorization(self.workflow, None)
        self.assertEqual(self.path.read_bytes(), before)
        result, output = self.open()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(output["valid"])
        self.assertRegex(output["cycle_token"], r"^test-[0-9a-f]{32}$")


class CommitCandidateRefusalTests(CoreStageFixture):
    """Rejected default-v6 replacements refuse without changing runtime bytes or leaking staged .tmp."""

    def stage_default_v6_candidate(self):
        import tester_stage
        staged, errors = tester_stage.stage_candidate(self.root, self.path, copy.deepcopy(self.state))
        self.assertEqual(errors, [])
        self.assertIsNotNone(staged)
        self.assertEqual(staged.parent, self.path.parent)
        self.assertTrue(staged.exists())
        return staged

    def runtime_without(self, staged):
        return {key: raw for key, raw in runtime_snapshot(self.root).items()
                if key != staged.relative_to(self.path.parent).as_posix()}

    def assert_refused_clean(self, staged, errors, state_before):
        self.assertEqual(errors, [HOST_REQUIRED])
        self.assertEqual(self.path.read_bytes(), state_before)
        self.assertFalse(staged.exists())
        self.assertEqual(list(self.path.parent.glob(f"{self.path.name}.*.tmp")), [])

    def test_commit_candidate_missing_host_stage_refuses_and_removes_staged(self):
        import tester_stage
        self.snapshot()
        state_before = self.path.read_bytes()
        expected_sha = hashlib.sha256(state_before).hexdigest()
        staged = self.stage_default_v6_candidate()
        other_before = self.runtime_without(staged)
        token = tester_stage._HOST_STAGE.set(None)
        try:
            errors = tester_stage.commit_candidate(staged, self.path, expected_sha)
        finally:
            tester_stage._HOST_STAGE.reset(token)
        self.assert_refused_clean(staged, errors, state_before)
        self.assertEqual(self.runtime_without(staged), other_before)

    def test_commit_candidate_mismatched_host_stage_refuses_and_removes_staged(self):
        import tester_stage
        self.snapshot()
        state_before = self.path.read_bytes()
        expected_sha = hashlib.sha256(state_before).hexdigest()
        staged = self.stage_default_v6_candidate()
        other_before = self.runtime_without(staged)
        token = tester_stage._HOST_STAGE.set((self.path, "0" * 64))
        try:
            errors = tester_stage.commit_candidate(staged, self.path, expected_sha)
        finally:
            tester_stage._HOST_STAGE.reset(token)
        self.assert_refused_clean(staged, errors, state_before)
        self.assertEqual(self.runtime_without(staged), other_before)

    def test_commit_candidate_downgrade_refusal_removes_staged(self):
        import tester_stage
        self.snapshot()
        state_before = self.path.read_bytes()
        expected_sha = hashlib.sha256(state_before).hexdigest()
        staged = self.stage_default_v6_candidate()
        downgraded = json.loads(staged.read_text(encoding="utf-8"))
        downgraded["workflow_definition_version"] = 5
        staged.write_text(json.dumps(downgraded, indent=2) + "\n", encoding="utf-8")
        other_before = self.runtime_without(staged)
        errors = tester_stage.commit_candidate(staged, self.path, expected_sha)
        self.assert_refused_clean(staged, errors, state_before)
        self.assertEqual(self.runtime_without(staged), other_before)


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
        result = run_script(stage_command("summary", "--root", str(self.root), *args))
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return json.loads(result.stdout)

    @staticmethod
    def usage(known, unknown, **totals):
        return {"known": known, "unknown": unknown, **{key: totals.get(key) for key in USAGE_KEYS}}

    PARITY_PROFILES = {
        "unprofiled": {},
        "harness": {"contract_profile": "knowledge-core/harness-v1"},
        "s": {"contract_profile": "knowledge-core/flex-v2", "retry_policy": {}},
        "unknown": {"contract_profile": "knowledge-core/unknown"},
        "mixed": {"contract_profile": "knowledge-core/harness-v1", "retry_policy": {}},
    }
    RETIRED_PARITY_PROFILES = {
        "retired_b1": {"contract_profile": "knowledge-core/b1-v1"},
        "retired_b2": {"contract_profile": "knowledge-core/b2-v1"},
        "retired_b3": {"contract_profile": "knowledge-core/b3-v1", "retry_policy": {}},
        "retired_b4": {"contract_profile": "knowledge-core/b4-v1", "retry_policy": {}},
        "retired_flex": {"contract_profile": "knowledge-core/flex-v1"},
    }

    def attempt_records(self, profiles):
        from unittest.mock import patch
        from tester_stage import attempt_record
        runtime = self.root / ".agents/orchestration/runtime"
        saved, results = {}, {}
        for name, knowledge in profiles.items():
            state = {"workflow_id": name, "workflow_name": "wf_feature_development",
                     "current_state": "TESTING",
                     "execution": {"project_knowledge": knowledge,
                                   "dispatch_return": {"cycle_token": "test-token"}}}
            path = runtime / (name + ".json")
            raw = json.dumps(state).encode()
            path.write_bytes(raw)
            saved[path] = raw
            row = {"phase": "TESTING", "cycle_token": "test-token", "dispatch_ordinal": 3}
            with patch("knowledge_retry_policy.tester_telemetry", return_value={"attempts": [row]}) as projection:
                record = attempt_record(self.root, name, state, "TESTING", [], None, NOW, "delivered")
            results[name] = (record, projection, row, state)
        return saved, results

    def test_profile_capability_parity_in_attempt_and_summary(self):
        typed = {"s"}
        invalid = {"unknown", "mixed"}
        saved, results = self.attempt_records(self.PARITY_PROFILES)
        for name, (record, projection, row, state) in results.items():
            with self.subTest(profile=name):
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
        # The actual summary reader rejects incomplete S evidence; the
        # mock above only isolates capability routing, not evidence validity.
        self.assertEqual(set(output["retry_accounting"]), typed | invalid)
        for name in typed | invalid:
            self.assertTrue(output["retry_accounting"][name]["error"])
        for path, raw in saved.items():
            self.assertEqual(path.read_bytes(), raw)

    def test_retired_profile_attempt_and_summary_treat_every_retired_pin_as_invalid(self):
        saved, results = self.attempt_records({**self.RETIRED_PARITY_PROFILES, "unknown": self.PARITY_PROFILES["unknown"]})
        for name, (record, projection, row, state) in results.items():
            with self.subTest(retired_profile=name):
                projection.assert_not_called()
                self.assertIsNone(record["attempt"])
                self.assertTrue(record["retry_accounting_error"])
        output = self.summary()
        self.assertEqual(set(output["retry_accounting"]), set(results))
        for name in results:
            self.assertTrue(output["retry_accounting"][name]["error"], name)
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


# CR-002 tester-stage reconciliation gate vectors.
from inventory_cr010_vectors import TesterStageReconcileGateTests  # noqa: E402


if __name__ == "__main__":
    unittest.main()
