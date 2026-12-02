"""Focused staged correction invariants; not native lifecycle certification."""
import copy
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import knowledge_return_correction as correction
from check_knowledge_targets import CheckError
from workflow_definition import default_live_enabled


@unittest.skipUnless(default_live_enabled(), "Staged harness correction requires active v6")
class CorrectionInvariantTests(unittest.TestCase):
    def setUp(self):
        self.facts = {"status": "failed", "cases": [{"case_id": "VP-001", "status": "failed"},
                                                   {"case_id": "VP-002", "status": "not_executed"}]}
        self.boundary = {"kind": "final", "workflow_id": "w1", "facts": self.facts,
                         "originals": [{"snapshot": {"ref": "snapshot", "sha256": "a"*64}}],
                         "evidence": {}, "ref_repairs": {},
                         "report_identity": {"cycle_token": "pinned-cycle"}}

    def check_facts(self, corrected):
        with patch.object(correction, "pointer", return_value=json.dumps(self.facts).encode()):
            correction.same_facts(Path("."), self.boundary, corrected)

    def test_pinned_report_identity_can_be_restored_without_changing_facts(self):
        self.check_facts({**self.facts, "cycle_token": "pinned-cycle"})

    def test_status_case_and_identity_changes_are_refused(self):
        variants = []
        changed = copy.deepcopy(self.facts)
        changed["status"] = "passed"
        variants.append(changed)
        changed = copy.deepcopy(self.facts)
        changed["cases"][0]["status"] = "passed"
        variants.append(changed)
        variants.append({**self.facts, "cases": self.facts["cases"][:1]})
        variants.append({**self.facts, "cases": self.facts["cases"] + [{"case_id": "VP-003", "status": "passed"}]})
        variants.append({**self.facts, "cycle_token": "different-cycle"})
        for variant in variants:
            with self.subTest(variant=variant), self.assertRaises(CheckError) as refused:
                self.check_facts(variant)
            self.assertEqual(refused.exception.code, "correction_changes_fact")

    def test_numeric_type_and_unproven_reason_are_not_interchangeable(self):
        self.facts["exit_code"] = 0
        for variant in ({**self.facts, "exit_code": False}, {**self.facts, "reason": "unobserved reason"}):
            with self.subTest(variant=variant), self.assertRaises(CheckError) as refused:
                self.check_facts(variant)
            self.assertEqual(refused.exception.code, "correction_changes_fact")

    def test_ref_repair_requires_original_pin_and_unchanged_evidence(self):
        import tempfile
        from check_knowledge_targets import digest_bytes
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "evidence.log").write_bytes(b"assertion failed")
            (root / "other.log").write_bytes(b"assertion failed")
            facts = {"evidence_refs": ["evidence.log:12"]}
            repairs, evidence = correction.repair_pins(root, facts)
            boundary = {**self.boundary, "facts": facts, "ref_repairs": repairs, "evidence": evidence}
            with patch.object(correction, "pointer", return_value=json.dumps(facts).encode()):
                correction.same_facts(root, boundary, {"evidence_refs": ["evidence.log"]})
                with self.assertRaises(CheckError) as refused:
                    correction.same_facts(root, boundary, {"evidence_refs": ["other.log"]})
                self.assertEqual(refused.exception.code, "correction_changes_fact")
                (root / "evidence.log").write_bytes(b"changed")
                with self.assertRaises(CheckError) as refused:
                    correction.same_facts(root, boundary, {"evidence_refs": ["evidence.log"]})
                self.assertEqual(refused.exception.code, "correction_changes_fact")

    def test_unsettled_and_exhausted_corrections_refuse_before_new_attempt(self):
        state = {"execution": {"project_knowledge": {}}}
        for lineage, code in (([{"resolution": None}], "correction_held"),
                              ([{"resolution": {}}, {"resolution": {}}], "correction_limit_exhausted")):
            knowledge = {"correction_lineage": {"tester-1": lineage}}
            parent = (knowledge, None, "w1", {}, {"dispatch_id": "tester-1"}, {}, {}, set())
            with self.subTest(code=code), patch.object(correction, "parent", return_value=parent), \
                    patch.object(correction, "retain_bytes") as retain:
                with self.assertRaises(CheckError) as refused:
                    correction.prepare(Path("."), state, {})
                self.assertEqual(refused.exception.code, code)
                retain.assert_not_called()


if __name__ == "__main__":
    unittest.main()
