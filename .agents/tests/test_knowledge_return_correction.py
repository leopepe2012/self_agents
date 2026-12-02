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

    def test_tester_policy_refuses_missing_evidence_before_any_normalization(self):
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            facts = {"case_results": [{"case_id": "VP-001", "result": "passed",
                                       "evidence_refs": ["missing.log"]}]}
            with patch("knowledge_stage_evidence.validate_tester_delivery") as validate:
                policy = correction.tester_failure_policy(Path(folder), {}, b"{}", "final",
                    facts, {}, {}, ValueError("delivery refused"))
            self.assertEqual(policy, "missing_original_evidence")
            validate.assert_not_called()

    def test_tester_policy_classifies_unpinned_original_evidence(self):
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "occupied-dir").mkdir()
            cases = (
                ("absent_posix", {"case_results": [{"case_id": "VP-001", "evidence_refs": ["missing.log"]}]},
                 "missing_original_evidence"),
                ("absolute", {"case_results": [{"case_id": "VP-001", "evidence_refs": ["/abs/missing.log"]}]},
                 "missing_original_evidence"),
                ("backslash", {"case_results": [{"case_id": "VP-001", "evidence_refs": ["missing\\path.log"]}]},
                 "missing_original_evidence"),
                ("absent_line_suffix", {"case_results": [{"case_id": "VP-001", "evidence_refs": ["missing.log:12"]}]},
                 "missing_original_evidence"),
                ("directory", {"case_results": [{"case_id": "VP-001", "evidence_refs": ["occupied-dir"]}]},
                 "invalid_or_stale_evidence"),
                ("non_evidence_field", {"case_results": [], "other_ref": "missing.log"},
                 "invalid_or_stale_evidence"),
                ("mixed", {"case_results": [{"case_id": "VP-001",
                                             "evidence_refs": ["missing.log", "occupied-dir"]}]},
                 "invalid_or_stale_evidence"),
            )
            for name, facts, expected in cases:
                with self.subTest(case=name), \
                        patch("knowledge_stage_evidence.validate_tester_delivery") as validate:
                    policy = correction.tester_failure_policy(root, {}, b"{}", "final",
                        facts, {}, {}, ValueError("delivery refused"))
                    self.assertEqual(policy, expected)
                    validate.assert_not_called()

    def test_post_policy_only_probes_exact_pinned_ref_repairs(self):
        facts = {"status": "failed", "case_results": [{"case_id": "VP-001",
                  "result": "failed", "evidence_refs": ["evidence.log:12"]}]}
        pins = {"evidence.log": "a"*64}
        repairs = {"evidence.log:12": {"ref": "evidence.log", "sha256": "a"*64}}
        with patch("knowledge_stage_evidence.validate_tester_delivery") as validate:
            policy = correction.tester_failure_policy(Path("."), {}, json.dumps(facts).encode(),
                "final", facts, repairs, pins, ValueError("invalid ref"))
        self.assertEqual(policy, "targeted_producer_correction")
        candidate = json.loads(validate.call_args.args[2])
        expected = copy.deepcopy(facts)
        expected["case_results"][0]["evidence_refs"] = ["evidence.log"]
        self.assertEqual(candidate, expected)
        with patch("knowledge_stage_evidence.validate_tester_delivery", side_effect=ValueError("stale origin")):
            self.assertEqual(correction.tester_failure_policy(Path("."), {}, b"{}", "final",
                facts, repairs, pins, ValueError("invalid ref")), "invalid_or_stale_evidence")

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
