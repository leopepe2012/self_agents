"""B03 staged core guard fixtures; no installed runtime claims."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import knowledge_core as core
from check_knowledge_targets import CheckError


class CoreBoundaryTests(unittest.TestCase):
    def test_outstanding_blocks_new_dispatch(self):
        state = {}
        for key in ("outstanding_boundary", "expected_review"):
            with self.subTest(key=key), patch.object(core, "context", return_value=({key: {"ref": "x"}}, {}, "w")):
                with self.assertRaises(CheckError):
                    core.prepare(Path("."), state, {})

    def test_history_cannot_drop_accepted_result(self):
        with self.assertRaises(CheckError):
            core.closed(Path("."), "w", {"results": [{"dispatch_id": "d", "evidence": {}}]})

    def test_no_dispatch_cannot_complete(self):
        with patch.object(core, "context", return_value=({"results": []}, {}, "w")):
            with self.assertRaises(CheckError):
                core.complete(Path("."), {"current_state": "CODE_REVIEW"})

    def test_duplicate_dispatch_rejected(self):
        k = {"results": []}
        state = {"current_state": "IMPLEMENTATION"}
        with patch.object(core, "context", return_value=(k, {}, "w")), \
                patch.object(core, "closed", return_value=[({"dispatch_id": "d"}, {})]), \
                patch.object(core, "dispatch_identity", return_value=({"dispatch_id": "d"}, "implementer", "approved_production")):
            with self.assertRaises(CheckError):
                core.prepare(Path("."), state, {})

    def test_result_without_boundary_rejected(self):
        with patch.object(core, "context", return_value=({"results": []}, {}, "w")):
            with self.assertRaises(CheckError):
                core.resolve(Path("."), {}, {})

    def test_invalid_pointer_rejected(self):
        with self.assertRaises(CheckError):
            core.pointer(Path("."), "w", {"ref": "elsewhere.json", "sha256": "a"*64})


if __name__ == "__main__":
    unittest.main()
