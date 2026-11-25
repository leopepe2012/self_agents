import sys
sys.dont_write_bytecode = True
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from runtime_state_publication import digest, state_lock, replace_locked, publication_guard, guard_path, lock_path


class StatePublicationTests(unittest.TestCase):
    def test_shared_lock_and_stale_writer(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "wf.json"
            staged = Path(tmp) / "staged"
            target.write_bytes(b"old")
            staged.write_bytes(b"new")
            expected = digest(b"old")
            with state_lock(target, expected):
                with self.assertRaises(FileExistsError):
                    with state_lock(target, expected):
                        self.fail("concurrent writer acquired lock")
                replace_locked(staged, target, expected)
            self.assertEqual(target.read_bytes(), b"new")
            with self.assertRaises(OSError):
                with state_lock(target, expected):
                    self.fail("stale writer acquired state")
            self.assertFalse(target.with_name("wf-core-update.lock").exists())

    def test_staged_guard_refuses_concurrent_recovery_and_persists_identity(self):
        import json
        with tempfile.TemporaryDirectory() as tmp:
            target=Path(tmp)/"wf.json"
            target.write_bytes(b"old")
            expected=digest(b"old")
            with state_lock(target,expected,operation="claim",boundary={"ref":"fixture"}) as guard:
                lock=json.loads(lock_path(target).read_text(encoding="utf-8"))
                self.assertEqual(lock["guard_token"],guard)
                self.assertEqual(lock["expected_state_sha256"],expected)
                with self.assertRaises(FileExistsError):
                    with publication_guard(target,create=False):
                        self.fail("recovery overlapped live publisher")
            self.assertFalse(lock_path(target).exists())
            self.assertTrue(guard_path(target).exists())
            with publication_guard(target,create=False) as same:
                self.assertEqual(same,guard)

    def test_changed_state_after_lock_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "wf.json"
            staged = Path(tmp) / "staged"
            target.write_bytes(b"old")
            staged.write_bytes(b"new")
            with state_lock(target, digest(b"old")):
                target.write_bytes(b"intervening")
                with self.assertRaises(OSError):
                    replace_locked(staged, target, digest(b"old"))
            self.assertEqual(target.read_bytes(), b"intervening")


if __name__ == "__main__":
    unittest.main()
