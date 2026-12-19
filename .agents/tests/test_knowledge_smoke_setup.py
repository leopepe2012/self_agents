"""F05 tooling tests only; no installed-runtime acceptance is inferred."""
import hashlib
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from knowledge_smoke_setup import prepare, inventory, git, SEED, RUNTIME, PINS


class KnowledgeSmokeSetupTests(unittest.TestCase):
    def test_pinned_setup_isolated_from_dirty_source_and_repeatable(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source checkout"
            source.mkdir()
            git(source, "init", "--template=", "--initial-branch=main")
            (source / ".gitignore").write_bytes(b"/.agents/orchestration/runtime/\n")
            (source / "harness.txt").write_bytes(b"pinned\n")
            git(source, "add", ".")
            git(source, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                "-c", "commit.gpgsign=false", "commit", "-m", "pinned")
            commit = git(source, "rev-parse", "HEAD")
            tree = git(source, "rev-parse", "HEAD^{tree}")
            (source / "harness.txt").write_bytes(b"dirty\n")
            (source / "local-secret.txt").write_bytes(b"not copied")
            (source / RUNTIME).mkdir(parents=True)
            (source / RUNTIME / "private.json").write_bytes(b"not copied")
            before = git(source, "status", "--porcelain", "--untracked-files=all")
            with patch("knowledge_smoke_setup.shutil.which", return_value=None):
                for name in ("first workspace", "second workspace"):
                    target = root / name
                    result = prepare(source, target, commit, tree)
                    self.assertEqual(result["status"], "blocked_missing_omp")
                    self.assertEqual(result["certification"], "NOT RUN")
                    self.assertEqual(result["harness_commit"], commit)
                    self.assertEqual(git(target, "rev-parse", "HEAD^"), commit)
                    self.assertEqual((target / "harness.txt").read_bytes(), b"pinned\n")
                    self.assertFalse((target / "local-secret.txt").exists())
                    self.assertFalse((target / RUNTIME).exists())
                    for ref, value in SEED.items():
                        self.assertEqual((target / ref).read_bytes(), value.encode())
                    self.assertEqual(git(target, "status", "--porcelain"), "")
                    self.assertEqual(git(target, "remote"), "")
                    with self.assertRaisesRegex(ValueError, "already exists"):
                        prepare(source, target, commit, tree)
            self.assertEqual(git(source, "status", "--porcelain", "--untracked-files=all"), before)
            self.assertEqual((source / "harness.txt").read_bytes(), b"dirty\n")
            with self.assertRaisesRegex(ValueError, "outside"):
                prepare(source, source / "nested", commit, tree)
            bad = root / "bad-tree"
            with self.assertRaisesRegex(ValueError, "tree mismatch"):
                prepare(source, bad, commit, "0" * 40)
            self.assertFalse(bad.exists())

    @unittest.skipUnless(os.environ.get("F05_TEST_PINNED") == "1", "requires full harness checkout")
    def test_real_pinned_harness_workspaces(self):
        source = Path(__file__).resolve().parents[2]
        with tempfile.TemporaryDirectory() as tmp:
            for lane, pin in PINS.items():
                with self.subTest(lane=lane):
                    target = Path(tmp) / lane
                    result = prepare(source, target, *pin)
                    self.assertEqual(result["harness_tree"], pin[1])
                    self.assertEqual(git(target, "rev-parse", "HEAD^"), pin[0])
                    proc = subprocess.run([sys.executable, "-m", "unittest", "discover",
                                           "-s", "smoke_tests", "-v"], cwd=target,
                                          capture_output=True, text=True)
                    self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
                    self.assertEqual(git(target, "status", "--porcelain"), "")
                    self.assertFalse((target / RUNTIME).exists())
                    self.assertFalse((target / ".agents/domain/index.md").exists())

    def test_hash_inventory_is_scoped_and_read_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            runtime = root / RUNTIME
            evidence = runtime / "w1-evidence"
            evidence.mkdir(parents=True)
            state = runtime / "w1.json"
            state.write_bytes(b'{"actual":true}\n')
            (evidence / "receipt.json").write_bytes(b"receipt\n")
            (runtime / "w2.json").write_bytes(b"other workflow")
            before = {p: p.read_bytes() for p in runtime.rglob("*") if p.is_file()}
            report = inventory(root, "w1")
            self.assertEqual(report["certification"], "NOT ASSESSED")
            self.assertEqual(len(report["files"]), 2)
            self.assertEqual(report["files"][0]["sha256"], hashlib.sha256(before[state]).hexdigest())
            self.assertEqual(before, {p: p.read_bytes() for p in runtime.rglob("*") if p.is_file()})
            with self.assertRaises(ValueError):
                inventory(root, "../w1")

    def test_inventory_refuses_symlink(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            runtime = root / RUNTIME
            evidence = runtime / "w1-evidence"
            evidence.mkdir(parents=True)
            (runtime / "w1.json").write_bytes(b"state")
            outside = root / "outside"
            outside.write_bytes(b"outside evidence")
            try:
                (evidence / "link").symlink_to(outside)
            except (OSError, NotImplementedError):
                self.skipTest("symlink unavailable on this platform")
            with self.assertRaisesRegex(ValueError, "Unsafe link"):
                inventory(root, "w1")


if __name__ == "__main__":
    unittest.main()
