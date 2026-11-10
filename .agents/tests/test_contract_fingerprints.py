"""Spec-first tests for contract_fingerprints.py (VP-012, PRE-O-005, fixture C1)."""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / ".agents/scripts/contract_fingerprints.py"
ORCH = ".agents/orchestration/ORCHESTRATOR.md"
CONTRACT = ".agents/orchestration/contracts/A.md"


class FingerprintTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / ".agents/orchestration/contracts").mkdir(parents=True)
        (self.root / ORCH).write_bytes(b"a\nb\n")
        (self.root / CONTRACT).write_bytes(b"x\n")

    def run_script(self, *args, json_output=True):
        command = [sys.executable, str(SCRIPT), "--root", str(self.root)]
        if json_output:
            command.append("--json")
        return subprocess.run(command + list(args), capture_output=True, text=True,
                              encoding="utf-8", cwd=str(ROOT))

    def files(self, result):
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return json.loads(result.stdout)["files"]

    def test_default_set_is_deterministic_and_exact(self):
        first, second = self.run_script(), self.run_script()
        self.assertEqual(first.stdout, second.stdout)
        expected = [
            {"path": ORCH, "sha256": hashlib.sha256(b"a\nb\n").hexdigest(), "lines": 2, "bytes": 4},
            {"path": CONTRACT, "sha256": hashlib.sha256(b"x\n").hexdigest(), "lines": 1, "bytes": 2},
        ]
        self.assertEqual(self.files(first), expected)
        self.assertEqual(first.stdout, json.dumps({"files": expected}, indent=2, sort_keys=True,
                                                  ensure_ascii=False) + "\n")

    def test_one_byte_change_alters_only_that_files_hash(self):
        before = {item["path"]: item for item in self.files(self.run_script())}
        (self.root / CONTRACT).write_bytes(b"y\n")
        after = {item["path"]: item for item in self.files(self.run_script())}
        self.assertEqual(after[ORCH], before[ORCH])
        self.assertNotEqual(after[CONTRACT]["sha256"], before[CONTRACT]["sha256"])
        self.assertEqual(after[CONTRACT]["sha256"], hashlib.sha256(b"y\n").hexdigest())
        self.assertEqual((after[CONTRACT]["lines"], after[CONTRACT]["bytes"]), (1, 2))

    def test_path_argument_lists_only_that_file(self):
        files = self.files(self.run_script("--path", CONTRACT))
        self.assertEqual([item["path"] for item in files], [CONTRACT])

    def test_missing_unsafe_and_empty_inputs_exit_two(self):
        for path in (".agents/orchestration/contracts/missing.md", "../A.md"):
            with self.subTest(path=path):
                result = self.run_script("--path", path)
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                output = json.loads(result.stdout)
                self.assertIsNone(output["files"])
                self.assertTrue(output["errors"])
        (self.root / ORCH).unlink()
        (self.root / CONTRACT).unlink()
        result = self.run_script()
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIsNone(json.loads(result.stdout)["files"])

    def test_plain_output_has_one_two_space_separated_line_per_file(self):
        result = self.run_script(json_output=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        first, second = hashlib.sha256(b"a\nb\n").hexdigest(), hashlib.sha256(b"x\n").hexdigest()
        self.assertEqual(result.stdout.splitlines(), [
            f"{first}  2  4  {ORCH}",
            f"{second}  1  2  {CONTRACT}",
        ])


if __name__ == "__main__":
    unittest.main()
