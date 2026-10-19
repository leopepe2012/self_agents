"""Stage 1: normalized PRE obligation identity and partition proposal."""
import importlib.util
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "validate_pre_partition_proposal.py"
spec = importlib.util.spec_from_file_location("validate_pre_partition_proposal", SCRIPT)
assert spec and spec.loader
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

def mapping(identity, refs, path=None, action="reuse"):
    m = {"requirement_or_case_ids": refs, "expected_result": "approved behavior",
         "existing_check": path, "artifact_action": action}
    if identity is not None:
        m["pre_obligation_id"] = identity
    return m

def proposal(*parts):
    return {"partitions": [{"id": f"PRE-P{i:02}", "obligation_ids": list(items)}
                           for i, items in enumerate(parts, 1)]}

class PrePartitionProposalTests(unittest.TestCase):
    def test_legacy_defaults_to_sequential(self):
        result, errors = module.validate({"verification_mapping": [mapping(None, ["REQ-001"])]})
        self.assertFalse(errors)
        self.assertEqual(result["obligations"][0]["obligation_id"], "PRE-LEGACY-001")
        self.assertEqual(result["proposal_status"], "sequential_default")
        self.assertEqual(result["parallel_safety"], "not_verified")

    def test_mapping_with_multiple_case_ids_stays_atomic(self):
        plan = {"verification_mapping": [mapping("PRE-O-001", ["REQ-001", "VP-001"])],
                "pre_test_partition_proposal": proposal(["PRE-O-001"])}
        result, errors = module.validate(plan)
        self.assertFalse(errors)
        self.assertEqual(result["obligations"][0]["requirement_or_case_ids"], ["REQ-001", "VP-001"])

    def test_valid_two_partitions_are_not_dispatch_permission(self):
        plan = {"verification_mapping": [mapping("PRE-O-001", ["VP-001"]),
                                         mapping("PRE-O-002", ["VP-002"])],
                "pre_test_partition_proposal": proposal(["PRE-O-001"], ["PRE-O-002"])}
        result, errors = module.validate(plan)
        self.assertFalse(errors)
        self.assertEqual(result["parallel_safety"], "not_verified")

    def test_missing_ownership(self):
        plan = {"verification_mapping": [mapping("PRE-O-001", ["VP-001"]), mapping("PRE-O-002", ["VP-002"])],
                "pre_test_partition_proposal": proposal(["PRE-O-001"])}
        self.assertTrue(any("unassigned" in e for e in module.validate(plan)[1]))

    def test_duplicate_ownership(self):
        plan = {"verification_mapping": [mapping("PRE-O-001", ["VP-001"])],
                "pre_test_partition_proposal": proposal(["PRE-O-001"], ["PRE-O-001"])}
        self.assertTrue(any("more than once" in e for e in module.validate(plan)[1]))

    def test_repeated_vp_separated(self):
        plan = {"verification_mapping": [mapping("PRE-O-001", ["VP-001"]), mapping("PRE-O-002", ["VP-001"])],
                "pre_test_partition_proposal": proposal(["PRE-O-001"], ["PRE-O-002"])}
        self.assertTrue(any("split across partitions" in e for e in module.validate(plan)[1]))

    def test_shared_mutable_test_check(self):
        plan = {"verification_mapping": [mapping("PRE-O-001", ["VP-001"], "tests/shared.py", "extend"),
                                         mapping("PRE-O-002", ["VP-002"], "tests/shared.py", "reuse")],
                "pre_test_partition_proposal": proposal(["PRE-O-001"], ["PRE-O-002"])}
        self.assertTrue(any("mutable existing_check" in e for e in module.validate(plan)[1]))

    def test_zero_obligation_plan(self):
        result, errors = module.validate({"verification_mapping": [], "zero_obligation_rationale": "compile only"})
        self.assertFalse(errors)
        self.assertEqual(result["obligations"], [])

    def test_missing_mapping_refs(self):
        self.assertTrue(any("nonempty" in e for e in module.validate({
            "verification_mapping": [mapping("PRE-O-001", [])]})[1]))

    def test_legacy_fingerprint_invalidates_order_change(self):
        entries = [mapping(None, ["VP-001"]), mapping(None, ["VP-002"])]
        a = module.validate({"verification_mapping": entries})[0]["mapping_fingerprint"]
        b = module.validate({"verification_mapping": list(reversed(entries))})[0]["mapping_fingerprint"]
        self.assertNotEqual(a, b)

    def test_duplicate_partition_id(self):
        p = proposal(["PRE-O-001"], ["PRE-O-002"])
        p["partitions"][1]["id"] = "PRE-P01"
        plan = {"verification_mapping": [mapping("PRE-O-001", ["VP-001"]),
                                         mapping("PRE-O-002", ["VP-002"])],
                "pre_test_partition_proposal": p}
        self.assertTrue(any("duplicate partition" in e for e in module.validate(plan)[1]))

if __name__ == "__main__":
    unittest.main()
