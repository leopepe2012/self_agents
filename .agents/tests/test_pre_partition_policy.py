"""Stage 2 policy reducer tests; no Jev network or agent runtime required."""
from __future__ import annotations
import importlib.util
import sys
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from evaluate_pre_partition_policy import reduce_policy, expected_question_ids
from validate_pre_partition_proposal import validate

def plan(refs=("VP-001", "VP-002"), path=None, same_vp=False):
    first = {"pre_obligation_id": "PRE-O-001",
             "requirement_or_case_ids": [refs[0]], "existing_check": path, "artifact_action": "extend"}
    second = {"pre_obligation_id": "PRE-O-002",
              "requirement_or_case_ids": [refs[0] if same_vp else refs[1]],
              "existing_check": path, "artifact_action": "reuse"}
    return {"verification_mapping": [first, second],
            "pre_test_partition_proposal": {"strategy": "dependency_aware",
              "max_partitions": 2, "partitions": [
                {"id": "PRE-P01", "obligation_ids": ["PRE-O-001"]},
                {"id": "PRE-P02", "obligation_ids": ["PRE-O-002"]}]}}

def assessment(p, revision=0, relations=None, completeness="complete", unknowns=None):
    normalized, _ = validate(p)
    return {"partition_revision": revision,
            "plan_fingerprint": normalized["mapping_fingerprint"],
            "source_snapshot_fingerprint": "snapshot-verified-a",
            "structural": {"completeness": completeness,
                           "unknowns": unknowns or [],
                           "evidence_refs": ["explorer:check-verified"],
                           "verified_relations": relations or []}}

def with_judge(p, a, outcomes=None):
    owners = {"PRE-O-001": "PRE-P01", "PRE-O-002": "PRE-P02"}
    normalized, _ = validate(p)
    questions = expected_question_ids(normalized["obligations"], owners, a["partition_revision"])
    outcomes = outcomes or {}
    a["judge"] = {"mode": "advisory", "status": "ok",
                  "partition_revision": a["partition_revision"],
                  "plan_fingerprint": a["plan_fingerprint"],
                  "source_snapshot_fingerprint": a["source_snapshot_fingerprint"],
                  "response": {"ok": True, "judgments": {q: {"value": "typed-model-result"} for q in questions}},
                  "assessments": [{"question_id": q, "outcome": outcomes.get(q, "no_concern")}
                                  for q in questions]}
    return a

class PrePartitionPolicyTests(unittest.TestCase):
    def test_normal_candidate(self):
        p = plan()
        r = reduce_policy(p, with_judge(p, assessment(p)))
        self.assertEqual(r["status"], "two_partition_candidate")
        self.assertFalse(r["dispatch_authorized"])
        self.assertTrue(r["requires_runtime_isolation"])
        self.assertEqual(len(r["judge_trace"]), 2)

    def test_shared_mutable_check_overrides_positive_model(self):
        p = plan(path="tests/shared.py")
        r = reduce_policy(p, with_judge(p, assessment(p)))
        self.assertEqual(r["status"], "sequential_fallback")
        self.assertIn("dependency_groups_not_parallelizable", r["decision_reasons"])

    def test_same_vp_is_atomic_across_mappings(self):
        p = plan(same_vp=True)
        r = reduce_policy(p, assessment(p))
        self.assertEqual(r["status"], "sequential_fallback")

    def test_verified_dependency_moves_whole_obligation(self):
        p = plan()
        p["verification_mapping"].append({"pre_obligation_id": "PRE-O-003",
          "requirement_or_case_ids": ["VP-003"], "artifact_action": "reuse"})
        p["pre_test_partition_proposal"]["partitions"][1]["obligation_ids"].append("PRE-O-003")
        a = assessment(p, relations=[{"obligation_ids": ["PRE-O-001", "PRE-O-002"],
                                      "evidence_refs": ["source:fixture-dependency"]}])
        r = reduce_policy(p, a)
        self.assertEqual(r["status"], "reassessment_required")
        self.assertEqual(r["partition_revision"], 1)
        self.assertEqual(r["effective_partitions"][0]["obligation_ids"],
                         ["PRE-O-001", "PRE-O-002"])
        self.assertTrue(r["prior_judge_invalidated"])

    def test_revision_two_cannot_keep_adjusting(self):
        p = plan()
        a = assessment(p, revision=2, relations=[{"obligation_ids": ["PRE-O-001", "PRE-O-002"],
                                                  "evidence_refs": ["source:edge"]}])
        self.assertEqual(reduce_policy(p, a)["status"], "sequential_fallback")

    def test_incomplete_structural_evidence_falls_back(self):
        p = plan()
        self.assertEqual(reduce_policy(p, assessment(p, completeness="partial"))["status"],
                         "sequential_fallback")

    def test_unknown_structural_relationship_falls_back(self):
        p = plan()
        self.assertEqual(reduce_policy(p, assessment(p, unknowns=["test database"]))["status"],
                         "sequential_fallback")

    def test_positive_model_does_not_clear_verified_conflict(self):
        p = plan(same_vp=True)
        r = reduce_policy(p, with_judge(p, assessment(p)))
        self.assertNotEqual(r["status"], "two_partition_candidate")

    def test_unavailable_jev_does_not_block_candidate(self):
        p = plan()
        r = reduce_policy(p, assessment(p))
        self.assertEqual(r["status"], "two_partition_candidate")
        self.assertIn("judge_unavailable_or_disabled_deterministic_only", r["decision_reasons"])

    def test_stale_judge_cannot_authorize(self):
        p = plan()
        a = with_judge(p, assessment(p))
        a["judge"]["partition_revision"] = 1
        r = reduce_policy(p, a)
        self.assertEqual(r["status"], "two_partition_candidate")
        self.assertEqual(r["judge_trace"], [])
        self.assertIn("judge_assessment_stale_ignored", r["decision_reasons"])

    def test_malformed_partial_jev_falls_back_to_deterministic(self):
        p = plan()
        a = with_judge(p, assessment(p))
        a["judge"]["response"]["judgments"].pop(next(iter(a["judge"]["response"]["judgments"])))
        self.assertIn("judge_response_malformed_ignored",
                      reduce_policy(p, a)["decision_reasons"])

    def test_judge_unresolved_concern_requires_sequential(self):
        p = plan()
        a = with_judge(p, assessment(p), {"VP-001@PRE-P01@r0": "potential_dependency"})
        r = reduce_policy(p, a)
        self.assertEqual(r["status"], "sequential_fallback")
        self.assertFalse(r["dispatch_authorized"])

    def test_refuted_concern_is_traceable_advisory(self):
        p = plan()
        a = with_judge(p, assessment(p), {"VP-001@PRE-P01@r0": "potential_dependency"})
        a["resolved_judge_concerns"] = [{"question_id": "VP-001@PRE-P01@r0",
          "resolution": "refuted_by_verified_evidence", "evidence_refs": ["explorer:dependency-inspection"]}]
        r = reduce_policy(p, a)
        self.assertEqual(r["status"], "two_partition_candidate")
        self.assertIn("judge_disagreement_refuted_by_verified_evidence", r["decision_reasons"])

    def test_insufficient_context_cannot_be_refuted(self):
        p = plan()
        a = with_judge(p, assessment(p), {"VP-001@PRE-P01@r0": "insufficient_context"})
        a["resolved_judge_concerns"] = [{"question_id": "VP-001@PRE-P01@r0",
          "resolution": "refuted_by_verified_evidence", "evidence_refs": ["ref"]}]
        self.assertEqual(reduce_policy(p, a)["status"], "sequential_fallback")

    def test_missing_plan_fingerprint_fails_closed(self):
        p = plan()
        a = assessment(p)
        a["plan_fingerprint"] = "stale"
        self.assertEqual(reduce_policy(p, a)["status"], "sequential_fallback")

    def test_no_proposal_legacy_still_sequential(self):
        self.assertEqual(reduce_policy({"verification_mapping": []}, {})["status"],
                         "sequential_fallback")

    def test_malformed_input_types_fall_back(self):
        self.assertEqual(reduce_policy([], {})["status"], "sequential_fallback")
        self.assertEqual(reduce_policy(plan(), [])["status"], "sequential_fallback")

    def test_invalid_revision_type_falls_back(self):
        p = plan()
        a = assessment(p)
        a["partition_revision"] = True
        self.assertEqual(reduce_policy(p, a)["status"], "sequential_fallback")

    def test_approved_obligations_are_never_removed(self):
        p = plan()
        r = reduce_policy(p, assessment(p))
        self.assertEqual({x for part in r["effective_partitions"] for x in part["obligation_ids"]},
                         {"PRE-O-001", "PRE-O-002"})
        self.assertFalse(r["scope_modified"])

    def test_requirement_only_uses_obligation_question(self):
        p = plan(refs=("REQ-001", "REQ-002"))
        r = reduce_policy(p, with_judge(p, assessment(p)))
        self.assertIn("PRE-O-001@PRE-P01@r0", r["expected_judge_question_ids"])

if __name__ == "__main__":
    unittest.main()
