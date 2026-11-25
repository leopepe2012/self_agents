"""B05 native enrollment separation (candidate fixtures, no installed attestation)."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from knowledge_native import native_enrollment, journal
from check_knowledge_targets import CheckError


def state():
    return {"workflow_definition_version": 6, "workflow_name": "wf_quick_update", "workflow_id": "w",
            "execution": {"project_knowledge": {"mode": "knowledge-v2",
                "adoption_ref": "workflow-definition:6/default-knowledge-v2", "results": []}}}


class NativeEnrollmentTests(unittest.TestCase):
    def test_core_default(self):
        self.assertEqual(native_enrollment(state()), "manual")

    def test_separate_recorded_approvals_and_hold(self):
        s = state()
        k = s["execution"]["project_knowledge"]
        k["native_guard"] = ".agents/orchestration/runtime/w-evidence/knowledge-native.json"
        with self.assertRaises(CheckError):
            native_enrollment(s)
        k["native_adoption_ref"] = "native-approval"
        s["execution"]["advisor_reconciliation"] = {"mode": "checkpoint", "approval_ref": "advisor-approval",
            "ledger_ref": ".agents/orchestration/runtime/w-evidence/advisor-concerns.json"}
        s["approval"] = {"knowledge_native_approval_ref": "native-approval",
                         "advisor_checkpoint_approval_ref": "advisor-approval"}
        self.assertEqual(native_enrollment(s), "staged-native")
        with self.assertRaises(CheckError):
            journal(Path("."), s)
        for key in ("outstanding_boundary", "expected_review", "dispatch_claim"):
            with self.subTest(key=key):
                k[key] = {"ref": "fixture"}
                with self.assertRaises(CheckError):
                    native_enrollment(s)
                del k[key]

    def test_historical_v5_shape(self):
        s = state()
        s["workflow_definition_version"] = 5
        s["execution"]["project_knowledge"] = {"mode": "knowledge-v2-pilot", "native_guard": "legacy"}
        self.assertEqual(native_enrollment(s), "legacy-native")


if __name__ == "__main__":
    unittest.main()
