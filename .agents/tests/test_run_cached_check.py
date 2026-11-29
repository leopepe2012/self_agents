"""Tests for run_cached_check.py deterministic static-check reuse verdicts."""

from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / ".agents" / "scripts"
SCRIPT = SCRIPTS_DIR / "run_cached_check.py"
WORKFLOW_CONTRACTS = ".agents/scripts/validate_workflow_contracts.py"
RUNTIME_STATE = ".agents/scripts/validate_runtime_state.py"
CMD_WF = f"python {WORKFLOW_CONTRACTS}"
CMD_RT = f"python {RUNTIME_STATE}"

COPY_TREES = (
    ".agents/orchestration",
    ".agents/agent_instructions",
    ".agents/scripts",
    ".claude",
    ".codex",
    ".omp",
)
IGNORE = shutil.ignore_patterns("runtime", "__pycache__", "*.pyc", ".venv")


def load_module():
    spec = importlib.util.spec_from_file_location("run_cached_check", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class RunCachedCheckTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        for relative in COPY_TREES:
            source = REPO_ROOT / relative
            if source.is_dir():
                shutil.copytree(source, self.root / relative, ignore=IGNORE)
        self.evidence = self.root / ".agents" / "orchestration" / "runtime" / "wf-cache-evidence"

    def run_check(self, command: str, workflow_id: str = "wf-cache") -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(SCRIPT), "--root", str(self.root),
             "--workflow-id", workflow_id, "--command", command, "--json"],
            capture_output=True,
            text=True,
            encoding="utf-8",
        )

    def verdict(self, result: subprocess.CompletedProcess) -> dict:
        return json.loads(result.stdout)

    def assert_executed_pass(self, command: str, workflow_id: str = "wf-cache") -> dict:
        result = self.run_check(command, workflow_id)
        self.assertEqual(result.returncode, 0, result.stderr)
        verdict = self.verdict(result)
        self.assertEqual(verdict["status"], "executed")
        self.assertEqual(verdict["exit_code"], 0)
        return verdict


class ReuseCycleTests(RunCachedCheckTestCase):
    def test_first_run_executes_and_records(self) -> None:
        verdict = self.assert_executed_pass(CMD_RT)
        self.assertTrue(verdict["log_path"])
        self.assertTrue((self.root / verdict["log_path"]).is_file())
        cache = json.loads((self.evidence / "check-cache.json").read_text(encoding="utf-8"))
        self.assertEqual(len(cache["entries"]), 1)
        entry = next(iter(cache["entries"].values()))
        for field in ("command", "fingerprint", "exit_code", "status", "log_path", "ran_at"):
            self.assertIn(field, entry)
        self.assertEqual(entry["status"], "passed")

    def test_cycle_bound_witness_forces_execution(self) -> None:
        subprocess.run(["git","init","-q"],cwd=self.root,check=True)
        subprocess.run(["git","config","user.email","fixture@example.invalid"],cwd=self.root,check=True)
        subprocess.run(["git","config","user.name","Fixture"],cwd=self.root,check=True)
        (self.root/".gitignore").write_text(".agents/orchestration/runtime/\n__pycache__/\n*.pyc\n",encoding="utf-8")
        subprocess.run(["git","add","-A"],cwd=self.root,check=True)
        subprocess.run(["git","commit","-qm","fixture"],cwd=self.root,check=True)
        self.assert_executed_pass(CMD_RT)
        result=subprocess.run([sys.executable,str(SCRIPT),"--root",str(self.root),
            "--workflow-id","wf-cache","--command",CMD_RT,"--json","--evidence-case-id","VP-002",
            "--cycle-token","test-fresh"],capture_output=True,text=True,encoding="utf-8")
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        verdict=self.verdict(result)
        self.assertEqual(verdict["status"],"executed")
        witness=json.loads((self.root/verdict["execution_witness_ref"]).read_text(encoding="utf-8"))
        self.assertEqual((witness["workflow_id"],witness["case_id"],witness["cycle_token"]),
                         ("wf-cache","VP-002","test-fresh"))
        self.assertEqual(witness["exit_code"],0)
        self.assertEqual(witness["log"]["ref"],verdict["log_path"])
        self.assertNotIn("execution_witness_ref",self.verdict(self.run_check(CMD_RT)))
        immutable=self.root/verdict["execution_witness_ref"]
        original_log=self.root/verdict["log_path"]
        cache=self.evidence/"check-cache.json"
        before=[p.read_bytes() for p in (immutable,original_log,cache)]
        repeated=subprocess.run([sys.executable,str(SCRIPT),"--root",str(self.root),
            "--workflow-id","wf-cache","--command",CMD_RT,"--json","--evidence-case-id","VP-002",
            "--cycle-token","test-fresh"],capture_output=True,text=True,encoding="utf-8")
        self.assertEqual(repeated.returncode,2,repeated.stdout+repeated.stderr)
        self.assertIn("already exists",repeated.stderr)
        self.assertEqual([p.read_bytes() for p in (immutable,original_log,cache)],before)
        subprocess.run(["git","add","-f","--",verdict["log_path"]],cwd=self.root,check=True)
        tracked=subprocess.run([sys.executable,str(SCRIPT),"--root",str(self.root),
            "--workflow-id","wf-cache","--command",CMD_RT,"--json","--evidence-case-id","VP-002",
            "--cycle-token","test-tracked"],capture_output=True,text=True,encoding="utf-8")
        self.assertEqual(tracked.returncode,2,tracked.stdout+tracked.stderr)
        self.assertEqual([p.read_bytes() for p in (immutable,original_log,cache)],before)
        subprocess.run(["git","reset","-q","HEAD","--",verdict["log_path"]],cwd=self.root,check=True)
        # Even ignored linked inputs must not disappear from the strict witness.
        link=self.root/".agents/scripts/fixture-linked-directory"
        try:
            link.symlink_to(self.root/".agents/agent_instructions",target_is_directory=True)
        except (OSError,NotImplementedError):
            return
        result=subprocess.run([sys.executable,str(SCRIPT),"--root",str(self.root),
            "--workflow-id","wf-cache","--command",CMD_RT,"--json","--evidence-case-id","VP-002",
            "--cycle-token","test-linked"],capture_output=True,text=True,encoding="utf-8")
        self.assertEqual(result.returncode,2,result.stdout+result.stderr)

    def test_second_run_reuses_with_origin_log(self) -> None:
        first = self.assert_executed_pass(CMD_RT)
        result = self.run_check(CMD_RT)
        self.assertEqual(result.returncode, 0, result.stderr)
        verdict = self.verdict(result)
        self.assertEqual(verdict["status"], "reused")
        self.assertEqual(verdict["origin_log"], first["log_path"])
        self.assertTrue((self.root / verdict["origin_log"]).is_file())

    def test_content_change_invalidates(self) -> None:
        self.assert_executed_pass(CMD_RT)
        contract = self.root / ".agents" / "agent_instructions" / "tester.md"
        contract.write_text(
            contract.read_text(encoding="utf-8") + "\n<!-- cache invalidation probe -->\n",
            encoding="utf-8",
        )
        verdict = self.assert_executed_pass(CMD_RT)
        self.assertEqual(verdict["status"], "executed")

    def test_validator_script_change_invalidates(self) -> None:
        self.assert_executed_pass(CMD_RT)
        script = self.root / RUNTIME_STATE
        script.write_text(
            script.read_text(encoding="utf-8") + "\n# probe comment\n", encoding="utf-8"
        )
        verdict = self.assert_executed_pass(CMD_WF)
        self.assertEqual(verdict["status"], "executed")

    def test_runtime_writes_do_not_invalidate(self) -> None:
        self.assert_executed_pass(CMD_RT)
        runtime = self.root / ".agents" / "orchestration" / "runtime"
        (runtime / "some-state.json").write_text("{}", encoding="utf-8")
        (self.evidence / "cached-checks" / "extra.log").write_text("log", encoding="utf-8")
        result = self.run_check(CMD_RT)
        self.assertEqual(self.verdict(result)["status"], "reused")

    def test_failed_run_is_never_reused_and_recovers(self) -> None:
        model = next((self.root / ".agents" / "orchestration" / "wf_feature_development").glob("state-model.md"))
        original = model.read_text(encoding="utf-8")
        self.assertIn("pre_test_report_ready", original)
        model.write_text(
            original.replace("pre_test_report_ready", "pre_test_report_readier", 1),
            encoding="utf-8",
        )
        broken = self.run_check(CMD_WF)
        self.assertNotEqual(broken.returncode, 0)
        self.assertEqual(self.verdict(broken)["status"], "executed")
        again = self.run_check(CMD_WF)
        self.assertNotEqual(again.returncode, 0)
        self.assertEqual(self.verdict(again)["status"], "executed")
        model.write_text(original, encoding="utf-8")
        self.assert_executed_pass(CMD_WF)
        fixed_reuse = self.run_check(CMD_WF)
        self.assertEqual(self.verdict(fixed_reuse)["status"], "reused")

    def test_cache_is_workflow_scoped(self) -> None:
        self.assert_executed_pass(CMD_RT, workflow_id="wf-a")
        verdict = self.assert_executed_pass(CMD_RT, workflow_id="wf-b")
        self.assertEqual(verdict["status"], "executed")
        other = self.run_check(CMD_RT, workflow_id="wf-a")
        self.assertEqual(self.verdict(other)["status"], "reused")

    def test_fingerprint_shared_across_commands(self) -> None:
        first = self.assert_executed_pass(CMD_RT)
        second = self.assert_executed_pass(CMD_WF)
        self.assertEqual(first["fingerprint"], second["fingerprint"])


class RefusalTests(RunCachedCheckTestCase):
    def test_non_allowlisted_command_refused(self) -> None:
        result = self.run_check("python .agents/scripts/run_scoped_tests.py --help")
        self.assertEqual(result.returncode, 2)
        self.assertIn("allowlist", result.stderr)

    def test_near_miss_command_refused(self) -> None:
        result = self.run_check(CMD_RT + " ")
        self.assertEqual(result.returncode, 2)

    def test_unsafe_workflow_id_refused(self) -> None:
        result = self.run_check(CMD_RT, workflow_id="../escape")
        self.assertEqual(result.returncode, 2)

    def test_allowlist_is_exactly_the_four_validators(self) -> None:
        module = load_module()
        self.assertEqual(
            set(module.ALLOWLIST),
            {
                "python .agents/scripts/validate_workflow_contracts.py",
                "python .agents/scripts/validate_runtime_state.py",
                "python .agents/scripts/validate_agent_contracts.py",
                "python .agents/scripts/validate_test_scope_selector.py",
            },
        )


class FingerprintTests(RunCachedCheckTestCase):
    def test_fingerprint_deterministic_and_content_scoped(self) -> None:
        module = load_module()
        first, count = module.workspace_fingerprint(self.root)
        second, _ = module.workspace_fingerprint(self.root)
        self.assertEqual(first, second)
        self.assertGreater(count, 0)
        runtime = self.root / ".agents" / "orchestration" / "runtime"
        runtime.mkdir(parents=True, exist_ok=True)
        (runtime / "noise.json").write_text("{}", encoding="utf-8")
        after_runtime, _ = module.workspace_fingerprint(self.root)
        self.assertEqual(first, after_runtime)
        (self.root / ".claude" / "probe.txt").write_text("change", encoding="utf-8")
        after_content, _ = module.workspace_fingerprint(self.root)
        self.assertNotEqual(first, after_content)

    def test_log_carries_command_header_and_output(self) -> None:
        verdict = self.assert_executed_pass(CMD_RT)
        log = (self.root / verdict["log_path"]).read_text(encoding="utf-8")
        self.assertIn(f"# command: {CMD_RT}", log)
        self.assertIn("--- stdout ---", log)
        self.assertIn("--- stderr ---", log)


if __name__ == "__main__":
    unittest.main()
