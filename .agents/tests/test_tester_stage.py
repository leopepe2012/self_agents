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


def core_captures():
    from test_knowledge_candidate_integration import core_lifecycle_captures
    return core_lifecycle_captures()


class CoreStageFixture(unittest.TestCase):
    """DEC-003: a real active-v6 core state captured from one lifecycle drive.

    One run_stages(lifecycle=True, active_v6=True) builds the snapshots once per
    process; every test copies the workspace and mutates only its own copy."""

    CAPTURE = "pre_open_testing"

    @classmethod
    def setUpClass(cls):
        cls.captures = core_captures()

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

        # DEC-003: open appends exactly one publication; apart from it, only stage_clock,
        # dispatch_return and metadata.updated_at differ from the input state.
        old_k = before["execution"]["project_knowledge"]
        new_k = state["execution"]["project_knowledge"]
        self.assertEqual(new_k["publication_seq"], old_k["publication_seq"] + 1)
        self.assertEqual(len(new_k["publications"]), len(old_k["publications"]) + 1)
        self.assertEqual(new_k["publications"][:len(old_k["publications"])], old_k["publications"])
        expected, actual = copy.deepcopy(before), copy.deepcopy(state)
        for data in (expected, actual):
            data["metadata"].pop("updated_at", None)
            data.setdefault("execution", {}).pop("stage_clock", None)
            data["execution"].pop("dispatch_return", None)
            data["execution"]["project_knowledge"].pop("publication_seq")
            data["execution"]["project_knowledge"].pop("publications")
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
        # On a real core state approval and approved-package byte faults surface
        # through the candidate gate (refusal exit 2) before envelope
        # validation. Each refusal must name its intended diagnostic, not only a
        # nonzero exit.
        for fault, expected, fragment in (
                ("approval", 2, "Checked plan, approval, scope and intent disagree"),
                ("missing_spec", 2, "Missing evidence or SHA-256 mismatch"),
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

        # Brackets are file-name characters; directories and * or ? entries are still not files.
        routes = ("src/app/[id]/page.tsx", "src/app/[...slug]/page.tsx", "src/app/[[...slug]]/page.tsx")
        for route in routes:
            (root / route).parent.mkdir(parents=True)
            (root / route).write_text("route\n", encoding="utf-8")

        def entry_reasons(entry):
            current_state = copy.deepcopy(state)
            current_state["approval"]["approved_scope"] = [entry]
            return reasons(current_state, plan, projection)

        control = entry_reasons("src/a.py")
        self.assertEqual(control, ["knowledge_scope_unverified"])
        for entry in routes:
            with self.subTest(file=entry):
                self.assertEqual(entry_reasons(entry), control)
        for entry in ("src/app", "src/app/[id]", "src/app/[...slug]", "src/app/[[...slug]]",
                      "src/*.py", "src/a?.py", "src/app/[id]/*.tsx", "src/app/[id]/page?.tsx"):
            with self.subTest(not_a_file=entry):
                self.assertCountEqual(entry_reasons(entry), [*control, "approved_scope_not_file"])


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

    def test_vp002_retired_s_tester_retirement_surface_is_absent(self):
        """VP-002 / REQ-001: S tester retirement (abandon) is not part of v6 tester_stage."""
        import tester_stage
        for name in ("abandon_candidate", "abandon_stage", "validate_abandonments", "s_profile"):
            with self.subTest(symbol=name):
                self.assertFalse(hasattr(tester_stage, name), name + " must be retired from tester_stage")
        result = run_script(stage_command("abandon", "--help"))
        self.assertNotEqual(result.returncode, 0, "tester_stage must not offer the retired abandon action")

    def test_vp002_close_refuses_a_substituted_cycle_token_and_never_delivers(self):
        """VP-002 / PRE-O-003 (cycle pin retained from the retired correction lifecycle suite):
        a delivered report carrying a foreign cycle token is stale, never a delivery."""
        from test_knowledge_candidate_integration import remove_git_dir
        root = Path(tempfile.mkdtemp(prefix="core-cycle-pin-")).resolve()
        self.addCleanup(remove_git_dir, root)
        shutil.copytree(core_captures()["pre_close_testing"], root, dirs_exist_ok=True)
        runtime = root / ".agents/orchestration/runtime"
        path = runtime / f"{WORKFLOW_ID}.json"
        evidence = runtime / f"{WORKFLOW_ID}-evidence"
        before_state = json.loads(path.read_text(encoding="utf-8"))
        clock = before_state["execution"].get("stage_clock")
        now = (clock or {}).get("dispatched_at") or NOW
        token = before_state["execution"]["dispatch_return"]["cycle_token"]
        report = evidence / "test-report.json"
        recorded = json.loads(report.read_text(encoding="utf-8"))
        self.assertEqual(recorded["cycle_token"], token, "fixture report must carry the recorded cycle")
        recorded["cycle_token"] = "foreign-cycle"
        report.write_text(json.dumps(recorded, indent=2) + "\n", encoding="utf-8")
        metrics = evidence / "dispatch-metrics.jsonl"
        metrics_before = metrics.read_bytes() if metrics.exists() else None
        result = host_stage(root, WORKFLOW_ID, "close", "--now", now)
        output = json.loads(result.stdout)
        self.assertEqual(result.returncode, 3, result.stdout + result.stderr)
        self.assertFalse(output["delivered"])
        self.assertEqual(output["stage_return"]["verdict"], "stale_leftover")
        after_state = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(after_state["current_state"], before_state["current_state"])
        self.assertEqual(after_state["history"], before_state["history"])
        self.assertEqual(after_state["execution"]["dispatch_return"]["cycle_token"], token)
        self.assertIsNone(after_state["execution"]["stage_clock"].get("returned_at"))
        self.assertEqual(metrics.read_bytes() if metrics.exists() else None, metrics_before)
        self.assertNotRegex(result.stdout, r'"(?:passed|accepted|tests_passed)"')


class PreCloseTokenSpellingTests(CoreStageFixture):
    """PRE-O-017 / VP-011: the host PRE close accepts every current scalar spelling."""

    CAPTURE = "pre_close_pre_implement_testing"

    def close_with(self, spelling):
        self.snapshot()
        token = self.state["execution"]["dispatch_return"]["cycle_token"]
        report = self.evidence / "pre-test-report.md"
        line = f"  cycle_token: {token}\n".encode()
        raw = report.read_bytes()
        self.assertEqual(raw.count(line), 1, "fixture PRE report must carry the recorded cycle once")
        report.write_bytes(raw.replace(line, f"  cycle_token: {spelling.format(token)}\n".encode()))
        before = report.read_bytes()
        result, output = self.run_stage("close")
        return report, before, result, output

    def test_pre_o_017_quoted_current_token_closes(self):
        for spelling in ("{}", "'{}'", '"{}"', "{} # cycle", "'{}' # cycle", '"{}" # cycle'):
            with self.subTest(spelling=spelling):
                report, before, result, output = self.close_with(spelling)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertTrue(output["delivered"], output)
                self.assertEqual(report.read_bytes(), before)

    def test_pre_o_017_quoted_prior_or_malformed_token_never_closes(self):
        for spelling in ('"prior-cycle"', '"{}', "{} junk"):
            with self.subTest(spelling=spelling):
                report, before, result, output = self.close_with(spelling)
                self.assertNotEqual(result.returncode, 0, result.stdout)
                self.assertFalse(output["delivered"], output)
                self.assertEqual(report.read_bytes(), before)


class HostBoundaryTests(CoreStageFixture):
    CAPTURE = "pre_open_testing"

    def open_args(self):
        return ["--now", self.now, "--testing-source-state", self.state["testing"]["source_state"],
                "--report", self.state["artifacts"]["implementation_report"],
                "--case-id", "VP-001", "--requirement-id", "REQ-001"]

    def action_args(self, action):
        if action == "open":
            return self.open_args()
        return ["--now", self.now]

    def test_cr002_standalone_and_import_refusals_preserve_runtime(self):
        import io
        from contextlib import redirect_stderr, redirect_stdout
        import tester_stage
        # abandon is retired; pinned absent by test_vp002_retired_s_tester_retirement_surface_is_absent.
        for action in ("open", "close"):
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

    def test_unprofiled_attempt_record_carries_no_retry_accounting(self):
        from tester_stage import attempt_record
        runtime = self.root / ".agents/orchestration/runtime"
        state = {"workflow_id": "wf-plain", "workflow_name": "wf_feature_development",
                 "current_state": "TESTING",
                 "execution": {"project_knowledge": {},
                               "dispatch_return": {"cycle_token": "test-token"}}}
        raw = json.dumps(state).encode()
        (runtime / "wf-plain.json").write_bytes(raw)
        record = attempt_record(self.root, "wf-plain", state, "TESTING", [], None, NOW, "delivered")
        self.assertEqual(record["attempt"], 1)
        self.assertNotIn("retry_accounting", record)
        self.assertEqual((runtime / "wf-plain.json").read_bytes(), raw)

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


class PreUnitVectorTests(CoreStageFixture):
    """Phase 2 PRE (VP-014, REQ-009): ordered PRE units, input-fingerprint freshness, recorded skips and one
    fresh result per vector. Drives the real tester-stage host path on the PRE captures.

    The B surface is pinned only in this helper block (design 8, plan CHG-011); adjust names here only:
    the PRE execution plan carries ``pre_units[]``; ``open`` reports ``pre_unit`` for the dispatched unit
    and takes ``--unit-id``; ``close`` reports the closed unit's ``observation`` and a ``pre_aggregate``;
    ``skip-unit --unit-id --decision-ref`` records an optional unit's skip."""

    CAPTURE = "pre_open_pre_implement_testing"
    UNITS_KEY = "pre_units"
    UNIT_FIELD = "pre_unit"
    AGGREGATE_FIELD = "pre_aggregate"
    TEST_FILE = ".agents/tests/p2_pre_unit_t.py"
    # The one approved tester path: `deliver` dispatches it, so a delivered unit must declare exactly it.
    DELIVERY_SCOPE = "tests/test_refund.py"
    FIXTURE_FILE = ".agents/tests/fixtures/p2_pre_unit_f.txt"
    OTHER_FILE = ".agents/tests/fixtures/p2_pre_unit_other.txt"

    def write_input(self, relative, text):
        """Write a Git-ignored file: declared PRE inputs must be fingerprinted even when Git ignores them."""
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        exclude = self.root / ".git/info/exclude"
        exclude.parent.mkdir(parents=True, exist_ok=True)
        with exclude.open("a", encoding="utf-8") as handle:
            handle.write("/" + relative + "\n")

    @staticmethod
    def unit(unit_id, vectors, *, inputs=(), scope=(), required=True, selector="p2"):
        value = {"unit_id": unit_id, "vector_ids": list(vectors), "selector": selector,
                 "test_write_scope": list(scope), "required": required}
        if inputs is not None:
            value["inputs"] = list(inputs)
        return value

    def install_units(self, units):
        """Declare the ordered PRE units on the PRE plan; obligations cover exactly their vectors."""
        plan = json.loads(self.plan_path().read_text(encoding="utf-8"))
        vectors = [vector for unit in units for vector in unit["vector_ids"]]
        plan["obligations"] = [StageFixture.obligation(vector) for vector in dict.fromkeys(vectors)]
        plan[self.UNITS_KEY] = units
        self.plan_path().write_text(json.dumps(plan), encoding="utf-8")

    def surface(self, output, field, what):
        value = output.get(field) if isinstance(output, dict) else None
        if value is None:
            self.fail(f"Phase 2 behavior missing: {what}: tester-stage output carries no {field!r}: {output}")
        return value

    def dispatched(self, output, unit_id, ordinal):
        unit = self.surface(output, self.UNIT_FIELD, "PRE unit dispatch")
        self.assertEqual(unit["unit_id"], unit_id)
        self.assertEqual(unit["work_id"][:4], [self.workflow, "tester", "PRE_IMPLEMENT_TESTING", unit_id])
        self.assertEqual(unit["occurrence_id"], [unit["work_id"], ordinal])
        return unit

    def open_unit(self, *extra):
        self.commit_baseline_once()
        result, output = self.open_pre(*extra)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return output

    def install_zero_obligations(self, units=None):
        """A zero-obligation PRE plan in its final shape (rationale included) before the cycle is opened."""
        plan = json.loads(self.plan_path().read_text(encoding="utf-8"))
        plan["obligations"] = []
        # `open --case-id VP-001` requires the case ID to appear in the PRE plan text, so the rationale names it.
        plan["zero_obligation_rationale"] = ("No PRE obligation: VP-001 and REQ-001 are covered by compile "
                                             "validation only; the unit vector fixture covers delivery only.")
        if units is not None:
            plan[self.UNITS_KEY] = units
        self.plan_path().write_text(json.dumps(plan), encoding="utf-8")

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.root), *args], check=True, capture_output=True,
                              text=True).stdout

    def commit_baseline_once(self):
        """Inputs written by a test are committed before the first open, as the lifecycle drive does."""
        if getattr(self, "baseline_committed", False):
            return
        self.baseline_committed = True
        for key, value in (("user.name", "Fixture"), ("user.email", "fixture@example.invalid")):
            self.git("config", key, value)
        if self.git("status", "--porcelain").strip():
            self.git("add", "-A")
            self.git("-c", "commit.gpgsign=false", "commit", "-m", "fixture baseline before PRE units")

    def write_report(self, token, manifest_ref, note=""):
        """The canonical PRE report of the open cycle; `note` is prose that changes only its bytes."""
        plan = json.loads(self.plan_path().read_text(encoding="utf-8"))
        observations = "".join(
            f"    - artifact_id: A{index}\n"
            f"      requirement_or_case_ids: [{', '.join(item['requirement_or_case_ids'])}]\n"
            "      observation: passed\n" for index, item in enumerate(plan["obligations"], 1))
        report_ref = f".agents/orchestration/runtime/{self.workflow}-evidence/pre-test-report.md"
        (self.root / report_ref).write_bytes((
            "```yaml\npre_test_report:\n  status: ready\n  cycle_token: " + token
            + "\n  pre_test_execution_plan_ref: " + self.state["artifacts"]["pre_test_execution_plan"]
            + "\n  manifest_ref: " + manifest_ref
            + "\n  source_snapshot_ref: " + plan["source_snapshot_ref"]
            + ("\n  observations:\n" + observations.rstrip("\n") if observations else "\n  observations: []")
            + "\n  blockers: []\n```\n" + note).encode("utf-8"))
        return report_ref

    def deliver(self, token, *, replace=False, edit=None):
        """Publish a ready PRE report for the open cycle through the real arm, claim, native-event and
        integrate path, so close reaches the delivery seal. The execution plan must already be in its final
        shape: open pins it and the armed boundary pins it again. `replace` claims directly over the held
        claim (no arm) and writes no report; `edit` is test bytes the tester integrates."""
        from knowledge_bootstrap import canonical_bytes
        from knowledge_core import prepare, CLAIM
        from knowledge_operations import OperationError
        from check_knowledge_targets import CheckError
        from test_check_knowledge_targets import sha256
        from test_check_result_contract import build_dispatch, build_result, build_evidence, GATE
        from test_runtime_state_publication import host_request, submit_request

        state = json.loads(self.path.read_text(encoding="utf-8"))
        plan = json.loads(self.plan_path().read_text(encoding="utf-8"))
        folder = f".agents/orchestration/runtime/{self.workflow}-evidence/"
        self.deliveries = getattr(self, "deliveries", 0) + 1
        number = self.deliveries
        did = f"pre-implement-testing-1-{number}"

        def save(ref, value):
            raw = canonical_bytes(value)
            (self.root / ref).write_bytes(raw)
            return {"ref": ref, "sha256": sha256(raw)}

        report_ref = folder + "pre-test-report.md"
        if not replace:
            entries = [{"artifact_id": f"A{index}",
                        "requirement_or_case_ids": list(item["requirement_or_case_ids"])}
                       for index, item in enumerate(plan["obligations"], 1)]
            manifest_value = {"workflow_id": self.workflow,
                              "verification_plan_ref": state["artifacts"]["verification_plan"],
                              "source_snapshot_ref": plan["source_snapshot_ref"], "entries": entries}
            if not entries:
                manifest_value["zero_obligation_rationale"] = plan["zero_obligation_rationale"]
            manifest = save(f"{folder}{did}-manifest.json", manifest_value)
            self.state = state
            self.write_report(token, manifest["ref"])
            state["artifacts"]["pre_test_report"] = report_ref
            state["artifacts"]["base_spec_test_manifest"] = manifest["ref"]
            self.path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
        manifest_ref = state["artifacts"]["base_spec_test_manifest"]

        dispatch = build_dispatch(workflow_id=self.workflow, dispatch_id=did, current_state="PRE_IMPLEMENT_TESTING",
            agent="tester", variant="tester.pre", allowed_events=["baseline_ready", "pre_testing_blocked"],
            mutation_boundary={"ownership": "test_only", "write_intent": "test_artifacts", "baseline_required": True})
        dispatch["agent_config"]["repository_root"] = str(self.root)
        request = {"dispatch": save(f"{folder}{did}-dispatch.json", dispatch),
                   "allowed_paths": ["tests/test_refund.py"]}
        try:
            proposal = prepare(self.root, state, request)
        except CheckError as error:
            if not replace:
                raise
            self.fail(f"replacement behavior missing: core-prepare refused with {error.code}: {error}")
        request["baseline"] = save(f"{folder}{did}-baseline.json", proposal["baseline"])
        request["preflight"] = save(f"{folder}{did}-preflight.json", proposal["preflight"])
        boundary = dict(proposal["boundary"], baseline=request["baseline"], preflight=request["preflight"])
        request["boundary"] = save(f"{folder}{did}-boundary.json", boundary)
        if replace:
            revision = sha256(self.path.read_bytes())
        else:
            armed = submit_request(self.root, self.workflow, sha256(self.path.read_bytes()),
                                   f"{self.workflow}:pre-unit-arm-{number}", "arm", request)
            self.assertEqual(armed["status"], "committed")
            revision = armed["revision"]
        claim = save(f"{folder}{did}-claim.json",
            {"contract": CLAIM, "workflow_id": self.workflow, "boundary": request["boundary"],
             "dispatch_id": did, "intent_digest": state["execution"]["project_knowledge"]["intent"]["sha256"]})
        try:
            served = host_request(self.root, "submit", {
                "workflow_id": self.workflow, "expected_revision": revision,
                "operation_id": f"{self.workflow}:pre-unit-claim-{number}", "action": "claim",
                "payload": {"boundary": request["boundary"], "claim": claim}})
        except (CheckError, OperationError) as error:
            if not replace:
                raise
            self.fail(f"replacement behavior missing: claim refused with {error.code}: {error}")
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
            "event": {**native, "status": "started", "child_id": did, "session_file": str(session.resolve())}})
        if edit is not None:
            target = Path(claimed["result"]["workspace"]) / self.DELIVERY_SCOPE
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(edit)
        frozen = host_request(self.root, "native-event", {
            "workflow_id": self.workflow, "attempt_id": attempt_id,
            "event": {**native, "status": "completed", "child_id": did,
                      "session_file": str(session.resolve())}})["result"]
        snapshot = frozen["snapshot"]
        reconciled = submit_request(self.root, self.workflow, sha256(self.path.read_bytes()),
            f"{self.workflow}:pre-unit-integrate-{number}", "reconcile-snapshot",
            {"attempt_id": attempt_id, "oid": snapshot["oid"],
             "expected_old_oid": snapshot["base_oid"], "decision": "integrate"})
        self.assertEqual(reconciled["status"], "committed")

        # The unit's structured return is prepared now; it is submitted after close (integrate, close,
        # finalize-return), which is what releases the outstanding boundary and the dispatch claim.
        payload = build_result(self.root, workflow_id=self.workflow, dispatch_id=did, agent="tester",
            executor_agent="tester", current_state="PRE_IMPLEMENT_TESTING", variant="tester.pre",
            proposed_event="baseline_ready", changed_paths=[])
        payload["context_preflight"]["role_instruction"] = ".agents/agent_instructions/tester.md"
        payload["result"] = {"pre_test_report": {"status": "ready", "cycle_token": token,
            "report_ref": report_ref, "manifest_ref": manifest_ref}}
        returned = save(f"{folder}{did}-return.json", payload)
        ordinary = save(f"{folder}{did}-ordinary.json", build_evidence(
            dispatch_id=did, baseline_ref=request["baseline"]["ref"], actual_changed_paths=[],
            gate_paths_read=[GATE]))
        self.pending_finalize = {"operation_id": f"{self.workflow}:pre-unit-finalize-{number}",
            "payload": {"boundary": request["boundary"], "return": returned, "ordinary_evidence": ordinary}}

    def finalize_unit(self):
        """Submit the delivered unit's finalize-return after its tester stage closed."""
        from test_check_knowledge_targets import sha256
        from test_runtime_state_publication import host_request

        pending = self.pending_finalize
        self.pending_finalize = None
        served = host_request(self.root, "submit", {
            "workflow_id": self.workflow, "expected_revision": sha256(self.path.read_bytes()),
            "operation_id": pending["operation_id"], "action": "finalize-return",
            "payload": pending["payload"]})
        finalized = served["result"]
        self.assertEqual(finalized["status"], "committed", json.dumps(finalized, default=str))

    def close_unit(self, token=None):
        """Open (unless a cycle is already open), deliver and close one PRE cycle on the final plan."""
        if token is None:
            token = self.open_unit()["cycle_token"]
        self.deliver(token)
        result, output = self.run_stage("close")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(output["delivered"])
        self.finalize_unit()
        return output

    def assert_cycle_waiting(self, token):
        execution = json.loads(self.path.read_text(encoding="utf-8"))["execution"]
        returned = execution["dispatch_return"]
        self.assertEqual((returned["cycle_token"], returned["status"]), (token, "waiting"))
        self.assertNotEqual(returned.get("last_verdict"), "delivered")
        self.assertNotIn("delivered_report", returned)
        self.assertNotIn("delivery_dependencies", returned)
        self.assertIsNone(execution["stage_clock"].get("returned_at"))

    def test_s3_replace_tester_after_close_needs_its_own_report(self):
        from check_knowledge_targets import CheckError
        from knowledge_bootstrap import canonical_bytes
        from knowledge_operations import OperationError
        from test_check_knowledge_targets import sha256
        from test_runtime_state_publication import host_request

        token = self.open_unit()["cycle_token"]
        self.deliver(token)
        result, output = self.run_stage("close")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(output["delivered"])
        payload = dict(self.pending_finalize["payload"])
        returned = json.loads((self.root / payload["return"]["ref"]).read_text(encoding="utf-8"))
        returned["dispatch_id"] = "s3-foreign-dispatch"
        bad_ref = payload["return"]["ref"].replace("-return.json", "-bad-return.json")
        (self.root / bad_ref).write_bytes(canonical_bytes(returned))
        payload["return"] = {"ref": bad_ref, "sha256": sha256(canonical_bytes(returned))}
        with self.assertRaises((CheckError, OperationError)):
            served = host_request(self.root, "submit", {
                "workflow_id": self.workflow, "expected_revision": sha256(self.path.read_bytes()),
                "operation_id": f"{self.workflow}:s3-bad-return", "action": "finalize-return",
                "payload": payload})
            self.assertEqual(served["result"]["status"], "committed", "the bad return was not refused")

        report = self.evidence / "pre-test-report.md"
        old_report = report.read_bytes()
        self.deliver(token, replace=True)
        self.assert_cycle_waiting(token)
        self.assertEqual(report.read_bytes(), old_report)
        # Replacement restarts the stage clock at the real time; an earlier --now is refused as a clock error.
        self.now = json.loads(self.path.read_text(encoding="utf-8"))["execution"]["stage_clock"]["dispatched_at"]
        result, output = self.run_stage("close")
        self.assertEqual(result.returncode, 1, "the replaced attempt's report closed the replacement")
        self.assertFalse(output["delivered"])
        self.assertIn("Replacement tester must produce its own report", json.dumps(output["errors"]))

        manifest_ref = json.loads(self.path.read_text(encoding="utf-8"))["artifacts"]["base_spec_test_manifest"]
        self.write_report(token, manifest_ref, "\nReplacement tester run.\n")
        result, output = self.run_stage("close")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(output["delivered"])
        self.finalize_unit()

    def test_s3_replace_tester_after_handle_lost(self):
        token = self.open_unit()["cycle_token"]
        self.deliver(token)
        state = json.loads(self.path.read_text(encoding="utf-8"))
        state["execution"]["dispatch_return"]["status"] = "handle_lost"
        self.path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
        self.deliver(token, replace=True)
        self.assert_cycle_waiting(token)

    def test_s3_replace_named_pre_unit_without_inputs_after_integration(self):
        self.install_units([self.unit("U1", ["PRE-O-001"], inputs=None, scope=[self.DELIVERY_SCOPE])])
        token = self.open_unit()["cycle_token"]
        target = self.root / self.DELIVERY_SCOPE
        # The marker is appended (or the file created), so integration always moves the unit's fingerprint.
        edit = (target.read_bytes() if target.exists() else b"") + b"# s3 integrated unit edit\n"
        self.deliver(token, edit=edit)
        self.assertEqual((self.root / self.DELIVERY_SCOPE).read_bytes(), edit)
        self.deliver(token, replace=True)
        self.assertEqual((self.root / self.DELIVERY_SCOPE).read_bytes(), edit, "the integrated edit stays")
        self.assert_cycle_waiting(token)

    def decision(self, text="Skip the optional PRE unit; its vector is not needed for this baseline."):
        return host_call(self.root, "put-evidence", {
            "workflow_id": self.workflow, "name_hint": "p2-pre-skip-decision.md",
            "content_text": f"Orchestrator decision: {text}\n"})["result"]

    def skip_unit(self, unit_id, pointer):
        """Run skip-unit; an action the host does not support is Phase 2 missing, not a refusal.

        The host bridge accepts only open/close/abandon and raises its generic argv error for any other
        action; that exact error is the missing surface. Every other error, and every refusal the stage
        itself reports, is a real outcome and propagates."""
        from knowledge_operations import OperationError
        try:
            result, output = self.run_stage("skip-unit", "--unit-id", unit_id, "--decision-ref", json.dumps(pointer))
        except OperationError as error:
            if str(error) != "Supply tester-stage argv without --root":
                raise
            self.fail(f"Phase 2 behavior missing: tester-stage has no skip-unit action: {error}")
        text = result.stdout + result.stderr
        if not (isinstance(output, dict) and output.get("errors") is not None) or re.search(
                r"invalid choice|unrecognized arguments|usage:", text):
            self.fail(f"Phase 2 behavior missing: tester-stage has no skip-unit action: {text}")
        return result, output

    def refused_without_effect(self, result, before):
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertFalse(self.envelope_path.exists())

    def test_p2_v014_open_dispatches_only_the_first_missing_unit_in_plan_order(self):
        self.snapshot("pre_open_pre_implement_testing")
        self.install_units([self.unit("U1", ["PRE-O-001"]), self.unit("U2", ["PRE-O-002"]),
                            self.unit("U3", ["PRE-O-003"], required=False)])
        self.dispatched(self.open_unit(), "U1", 1)
        # Control: naming the valid next unit is accepted, so a refusal of U2 below is about order.
        self.snapshot("pre_open_pre_implement_testing")
        self.install_units([self.unit("U1", ["PRE-O-001"]), self.unit("U2", ["PRE-O-002"])])
        self.dispatched(self.open_unit("--unit-id", "U1"), "U1", 1)
        self.snapshot("pre_open_pre_implement_testing")
        self.install_units([self.unit("U1", ["PRE-O-001"]), self.unit("U2", ["PRE-O-002"])])
        before = self.path.read_bytes()
        result, output = self.open_pre("--unit-id", "U2")
        self.refused_without_effect(result, before)
        self.assertIn("U1", json.dumps(output["errors"]), "the refusal must name the unit that is next")

    def test_p2_v014_duplicate_vector_across_units_is_refused_without_effect(self):
        self.snapshot("pre_open_pre_implement_testing")
        self.install_units([self.unit("U1", ["PRE-O-001", "PRE-O-002"]), self.unit("U2", ["PRE-O-002"])])
        before = self.path.read_bytes()
        result, output = self.open_pre()
        if result.returncode == 0:
            self.fail("Phase 2 behavior missing: a PRE vector declared by two units was accepted: "
                      + result.stdout)
        self.refused_without_effect(result, before)
        self.assertIn("PRE-O-002", json.dumps(output["errors"]), "the refusal must name the duplicated vector")

    def test_p2_v014_own_delta_never_stales_a_unit_and_later_input_change_reopens_without_debt(self):
        self.write_input(self.TEST_FILE, "# unit U1 test\n")
        self.write_input(self.FIXTURE_FILE, "fixture v1\n")
        self.install_units([
            self.unit("U1", ["PRE-O-001"], inputs=[self.TEST_FILE, self.FIXTURE_FILE], scope=[self.DELIVERY_SCOPE]),
            self.unit("U2", ["PRE-O-002"], inputs=[self.OTHER_FILE])])
        closed = self.dispatched_close("U1")
        observation = closed["observation"]
        self.assertEqual(set(observation), {"checkout_oid", "inputs_sha256", "publication_seq"})
        self.assertRegex(observation["inputs_sha256"], r"^[0-9a-f]{64}$")
        test_bytes = (self.root / self.TEST_FILE).read_bytes()
        # U1's own test file is part of its inputs and U1 stays fresh; an unrelated file does not stale it.
        self.write_input("docs/p2-unrelated.txt", "unrelated\n")
        self.dispatched(self.open_unit(), "U2", 1)
        # A later write to U1's input F (as U2's delta would) reopens U1 as a new occurrence.
        self.write_input(self.FIXTURE_FILE, "fixture v2 changed by U2\n")
        self.dispatched(self.open_unit(), "U1", 2)
        self.assertEqual((self.root / self.TEST_FILE).read_bytes(), test_bytes, "stale must not revert T")
        self.assertNotIn("integrated_debt", self.path.read_text(encoding="utf-8"),
                         "stale from another input is not user withdrawal and creates no debt")

    def dispatched_close(self, unit_id):
        closed = self.surface(self.close_unit(), self.UNIT_FIELD, "PRE unit close")
        self.assertEqual(closed["unit_id"], unit_id)
        return closed

    def test_s4_a2a_unrelated_ignored_file_does_not_reopen_a_unit_without_inputs(self):
        self.install_units([self.unit("U1", ["PRE-O-001"], inputs=None, scope=[self.DELIVERY_SCOPE]),
                            self.unit("U2", ["PRE-O-002"], inputs=[self.OTHER_FILE])])
        self.dispatched_close("U1")
        self.write_input("docs/s4-unrelated.txt", "written after the observation\n")
        self.dispatched(self.open_unit(), "U2", 1)

    def test_s4_a2c_empty_inputs_still_reopen_on_the_units_own_scope_file(self):
        unit = self.unit("U1", ["PRE-O-001"], inputs=None, scope=[self.DELIVERY_SCOPE])
        unit["inputs"] = []
        self.install_units([unit, self.unit("U2", ["PRE-O-002"], inputs=[self.OTHER_FILE])])
        opened = self.open_unit()
        first = self.dispatched(opened, "U1", 1)
        self.close_unit(opened["cycle_token"])
        self.write_input(self.DELIVERY_SCOPE, "# changed after the unit closed\n")
        self.assertEqual(self.dispatched(self.open_unit(), "U1", 2)["work_id"], first["work_id"])

    def test_s4_a2d_declared_glob_and_missing_input_changes_reopen_only_their_unit(self):
        pattern, first, marker = "s4-inputs/*.txt", "s4-inputs/a.txt", "s4-marker.cfg"
        for label, change, reopened in (
                ("added match", lambda: self.write_input("s4-inputs/b.txt", "b\n"), True),
                ("removed match", lambda: (self.root / first).unlink(), True),
                ("renamed match", lambda: (self.write_input("s4-inputs/c.txt", "a\n"),
                                           (self.root / first).unlink()), True),
                ("missing marker created", lambda: self.write_input(marker, "now present\n"), True),
                ("file outside the pattern", lambda: self.write_input("s4-inputs/a.md", "other\n"), False)):
            with self.subTest(label):
                self.snapshot()
                self.baseline_committed = False
                self.write_input(first, "a\n")
                self.install_units([
                    self.unit("U1", ["PRE-O-001"], inputs=[pattern, marker], scope=[self.DELIVERY_SCOPE]),
                    self.unit("U2", ["PRE-O-002"], inputs=[self.OTHER_FILE])])
                self.dispatched_close("U1")
                change()
                self.dispatched(self.open_unit(), *(("U1", 2) if reopened else ("U2", 1)))

    def test_p2_v014_recorded_skip_is_not_a_pass_and_the_aggregate_has_one_fresh_result_per_vector(self):
        self.write_input(self.TEST_FILE, "# unit U1 test\n")
        self.install_units([self.unit("U1", ["PRE-O-001"], inputs=[self.TEST_FILE], scope=[self.DELIVERY_SCOPE]),
                            self.unit("U2", ["PRE-O-002"], required=False)])
        token = self.open_unit()["cycle_token"]
        pointer = self.decision()
        # A required unit can never be skipped.
        before = self.path.read_bytes()
        result, _ = self.skip_unit("U1", pointer)
        self.assertNotEqual(result.returncode, 0, "a required PRE unit must not be skippable")
        self.assertEqual(self.path.read_bytes(), before)
        result, output = self.skip_unit("U2", pointer)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        closed = self.close_unit(token)
        aggregate = self.surface(closed, self.AGGREGATE_FIELD, "PRE aggregate")
        self.assertEqual(aggregate["vector_ids"], ["PRE-O-001"])
        self.assertEqual(list(aggregate["results"]), ["PRE-O-001"])
        self.assertEqual([item["status"] for item in aggregate["results"]["PRE-O-001"]], ["fresh"])
        self.assertEqual(aggregate["skipped"], [{"unit_id": "U2", "vector_ids": ["PRE-O-002"],
                                                 "decision_ref": pointer}])
        self.assertNotIn("PRE-O-002", json.dumps(aggregate["results"]), "a skip is not a pass")
        self.assertTrue(aggregate["complete"])

    def test_p2_v014_required_unit_without_a_result_keeps_the_aggregate_incomplete(self):
        self.write_input(self.TEST_FILE, "# unit U1 test\n")
        self.install_units([self.unit("U1", ["PRE-O-001"], inputs=[self.TEST_FILE], scope=[self.DELIVERY_SCOPE]),
                            self.unit("U2", ["PRE-O-002"], inputs=[self.OTHER_FILE])])
        aggregate = self.surface(self.close_unit(), self.AGGREGATE_FIELD, "PRE aggregate")
        self.assertEqual(aggregate["vector_ids"], ["PRE-O-001", "PRE-O-002"])
        self.assertEqual(list(aggregate["results"]), ["PRE-O-001"])
        self.assertFalse(aggregate["complete"], "U2 is required and has no fresh result")

    def test_p2_v014_zero_obligation_plan_still_records_one_tester_attempt_control(self):
        self.install_zero_obligations()
        self.close_unit()
        record = [json.loads(line) for line in self.metrics.read_text(encoding="utf-8").splitlines()][-1]
        self.assertTrue(record["zero_obligation"])
        self.assertEqual(record["outcome"], "delivered")

    def test_p2_v014_zero_obligation_aggregate_is_empty_not_a_delivery(self):
        self.install_zero_obligations(units=[])
        aggregate = self.surface(self.close_unit(), self.AGGREGATE_FIELD, "empty PRE aggregate")
        self.assertEqual((aggregate["vector_ids"], aggregate["results"]), ([], {}))


class PreInputsResolverTests(unittest.TestCase):
    """The PRE input fingerprint itself, on a small checkout with a submodule and a directory link out."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        base = Path(temporary.name).resolve()
        self.root, self.outside, dependency = base / "checkout", base / "outside", base / "dependency"
        for path in (self.root / "pkg", self.root / "tests", self.outside, dependency):
            path.mkdir(parents=True)
        for path in (dependency / "data.dat", self.outside / "helper.py", self.outside / "data.dat",
                     self.root / "pkg/helper.py", self.root / "pkg/data.dat",
                     self.root / "tests/test_a.py", self.root / "tests/test_[ab].py"):
            path.write_text("v1\n", encoding="utf-8")
        identity = ("-c", "user.name=s4", "-c", "user.email=s4@example.invalid", "-c", "commit.gpgsign=false")
        for cwd, args in ((dependency, ("init", "-q")), (dependency, ("add", "-A")),
                          (dependency, (*identity, "commit", "-qm", "dep")), (self.root, ("init", "-q")),
                          (self.root, ("-c", "protocol.file.allow=always", "submodule", "add", "-q",
                                       str(dependency), "vendor/dep"))):
            subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)
        # A junction on Windows even when symlinks are allowed: it is the link a symlink check misses.
        if sys.platform == "win32":
            import _winapi
            _winapi.CreateJunction(str(self.outside), str(self.root / "link"))
        else:
            (self.root / "link").symlink_to(self.outside, target_is_directory=True)

    def assert_digest(self, inputs, changed_file, moves, *, scope=()):
        from knowledge_execution_units import pre_inputs_sha256
        before = pre_inputs_sha256(self.root, list(scope), inputs)
        changed_file.write_text(changed_file.read_text(encoding="utf-8") + "changed\n", encoding="utf-8")
        check = self.assertNotEqual if moves else self.assertEqual
        check(pre_inputs_sha256(self.root, list(scope), inputs), before)

    def test_s4_inputs_never_read_through_a_link_or_into_an_unrelated_submodule(self):
        for label, inputs, changed_file, moves in (
                ("literal file control", ["pkg/helper.py"], self.root / "pkg/helper.py", True),
                ("literal through a link out", ["link/helper.py"], self.outside / "helper.py", False),
                ("glob file control", ["**/*.dat"], self.root / "pkg/data.dat", True),
                ("glob through a link out", ["**/*.dat"], self.outside / "data.dat", False),
                ("glob into an unrelated submodule", ["**/*.dat"], self.root / "vendor/dep/data.dat", False),
                ("literal inside the submodule", ["vendor/dep/data.dat"], self.root / "vendor/dep/data.dat", True),
                ("glob rooted in the submodule", ["vendor/dep/*.dat"], self.root / "vendor/dep/data.dat", True)):
            with self.subTest(label):
                self.assert_digest(inputs, changed_file, moves)

    def test_s4_a2c_scope_paths_are_literal_not_glob_patterns(self):
        for name, moves in (("tests/test_a.py", False), ("tests/test_[ab].py", True)):
            with self.subTest(name):
                self.assert_digest(None, self.root / name, moves, scope=["tests/test_[ab].py"])

    def test_s4_a2e_brackets_in_inputs_are_literal(self):
        routes = ("src/app/[id]/page.tsx", "src/app/[...slug]/page.tsx", "src/app/[[...slug]]/page.tsx")
        sibling, nested, nested_sibling = "src/app/i/page.tsx", "src/app/x/[id].tsx", "src/app/x/i.tsx"
        for name in (*routes, sibling, nested, nested_sibling):
            (self.root / name).parent.mkdir(parents=True, exist_ok=True)
            (self.root / name).write_text("v1\n", encoding="utf-8")
        for pattern, matched, other in (*((route, route, sibling) for route in routes),
                                        ("src/app/[id]/page*.tsx", routes[0], sibling),
                                        ("src/app/*/[id].tsx", nested, nested_sibling)):
            for name, moves in ((matched, True), (other, False)):
                with self.subTest(pattern=pattern, edited=name):
                    self.assert_digest([pattern], self.root / name, moves)


# CR-002 tester-stage reconciliation gate vectors.
from inventory_cr010_vectors import TesterStageReconcileGateTests  # noqa: E402


if __name__ == "__main__":
    unittest.main()
