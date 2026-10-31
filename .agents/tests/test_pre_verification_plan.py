"""Batch 4 opt-in PRE quality validator: deterministic errors versus review findings."""
from __future__ import annotations

import copy
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "validate_pre_verification_plan.py"
SPEC = importlib.util.spec_from_file_location("validate_pre_verification_plan", SCRIPT)
assert SPEC and SPEC.loader
module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(module)


def mapping(oid="PRE-O-001", refs=None, action="reuse", **kw):
    return {"pre_obligation_id": oid, "requirement_or_case_ids": refs or ["REQ-001", "VP-001"],
            "expected_result": "observable payment state and ledger effect",
            "observable_surface": "payment callback API", "source_ref": "spec.md#REQ-001",
            "existing_check": "tests/test_callback.py::test_idempotent", "coverage_gap": "none",
            "artifact_action": action, **kw}


def package(*items):
    return {"approved_core_ids": ["REQ-001"], "verification_plan": {
        "cases": [{"id": "VP-001", "selection_policy": "always", "given": "paid",
                   "when": "duplicate success callback", "then": "one ledger effect"}],
        "verification_mapping": list(items) if items else [mapping()],
        "zero_obligation_rationale": None}}


class PreVerificationQualityTests(unittest.TestCase):
    def check(self, data, **kw):
        return module.validate(data, **kw)

    def test_main_gwt_covers_multiple_requirements(self):
        data = package(mapping(refs=["REQ-001", "REQ-002", "VP-001"]))
        data["approved_core_ids"] = ["REQ-001", "REQ-002"]
        out = self.check(data, dispatch={"obligations": [{"obligation_id": "PRE-O-001"}]})
        self.assertEqual(out["errors"], [])
        self.assertEqual(out["obligation_ids"], ["PRE-O-001"])

    def test_multiple_distinct_mandatory_outcomes_not_capped(self):
        data = package(*[mapping(f"PRE-O-{i:03d}", [f"REQ-{i:03d}"]) for i in range(1, 8)])
        data["approved_core_ids"] = [f"REQ-{i:03d}" for i in range(1, 8)]
        self.assertEqual(self.check(data)["errors"], [])

    def test_standalone_existing_helper_test_forbidden(self):
        data = package()
        data["verification_plan"]["verification_mapping"][0]["artifact_action"] = "create"
        data["verification_plan"]["verification_mapping"][0]["coverage_gap"] = "idempotency not tested"
        data["artifact_proposals"] = [{"action": "create", "obligation_ids": ["PRE-O-001"],
                                       "role": "supporting_dependency", "path": "tests/test_mapper.py",
                                       "reason": "called by callback", "why_not_reuse_or_extend": "unknown"}]
        self.assertIn("incidental supporting-method", str(self.check(data)["errors"]))

    def test_direct_utility_change_with_approved_contract_allowed(self):
        data = package(mapping(action="create"))
        m = data["verification_plan"]["verification_mapping"][0]
        m["coverage_gap"] = "new approved public normalization contract"
        m["observable_surface"] = "TransactionIdFormatter.normalize"
        data["artifact_proposals"] = [{"action": "create", "obligation_ids": ["PRE-O-001"],
                                       "role": "direct_component", "path": "tests/test_formatter.py",
                                       "approved_contract_ref": "spec.md#REQ-001",
                                       "reason": "directly changed approved contract",
                                       "why_not_reuse_or_extend": "no matching existing test"}]
        self.assertEqual(self.check(data)["errors"], [])

    def test_create_without_gap_is_invalid(self):
        data = package()
        data["verification_plan"]["verification_mapping"][0].update(artifact_action="create", coverage_gap="none")
        self.assertIn("create without uncovered coverage_gap", str(self.check(data)["errors"]))

    def test_create_without_reason_for_not_reusing_is_invalid(self):
        data = package()
        data["verification_plan"]["verification_mapping"][0].update(artifact_action="create", coverage_gap="uncovered")
        data["artifact_proposals"] = [{"action": "create", "obligation_ids": ["PRE-O-001"],
                                       "reason": "some new test", "role": "primary_behavior"}]
        self.assertIn("why_not_reuse_or_extend", str(self.check(data)["errors"]))

    def test_create_cannot_escalate_reuse_intent(self):
        data = package()
        data["artifact_proposals"] = [{"action": "create", "obligation_ids": ["PRE-O-001"],
                                       "reason": "unexpected", "why_not_reuse_or_extend": "cannot"}]
        self.assertIn("exceeds approved", str(self.check(data)["errors"]))

    def test_post_only_regression_not_in_pre_mapping(self):
        data = package(mapping(refs=["VP-001"]))
        data["approved_core_ids"] = []
        data["verification_plan"]["cases"][0]["selection_policy"] = "impact_based"
        self.assertIn("POST-only regression", str(self.check(data)["errors"]))
        data["verification_plan"]["verification_mapping"][0].update(core_approved=True, source_ref="spec.md#approved")
        self.assertEqual(self.check(data)["errors"], [])

    def test_valid_legacy_without_optional_gwt_and_ids(self):
        data = {"verification_plan": {"cases": [{"id": "VP-001"}], "verification_mapping": [
            {"requirement_or_case_ids": ["R-BOOT-01", "VP-001"],
             "expected_result": "legacy expected result", "artifact_action": "reuse", "existing_check": "tests/test_legacy.py"}]}}
        out = self.check(data, profile="legacy", dispatch={"obligations": ["PRE-LEGACY-001"]})
        self.assertEqual(out["errors"], [])
        self.assertIn("PRE-LEGACY-001", out["obligation_ids"])

    def test_zero_obligation_empty_manifest_needs_rationale(self):
        data = {"verification_plan": {"cases": [], "verification_mapping": [],
                                      "zero_obligation_rationale": "compile-only approved"}}
        self.assertEqual(self.check(data, dispatch={"obligations": []}, manifest={"entries": []})["errors"], [])
        data["verification_plan"]["zero_obligation_rationale"] = None
        self.assertIn("zero_obligation_rationale", str(self.check(data, manifest={"entries": []})["errors"]))

    def test_missing_approved_core_id_is_invalid(self):
        data = package()
        data["approved_core_ids"].append("REQ-999")
        self.assertIn("unaccounted for: REQ-999", str(self.check(data)["errors"]))

    def test_duplicate_atomic_mapping_id_invalid(self):
        data = package(mapping(), mapping())
        self.assertIn("duplicate PRE obligation", str(self.check(data)["errors"]))

    def test_sequential_and_partitioned_dispatch_completeness(self):
        data = package(mapping(), mapping("PRE-O-002", ["REQ-002"]))
        data["approved_core_ids"].append("REQ-002")
        valid = {"partitions": [{"obligations": ["PRE-O-001"]},
                                {"obligations": [{"obligation_id": "PRE-O-002"}]}]}
        self.assertEqual(self.check(data, dispatch=valid)["errors"], [])
        missing = copy.deepcopy(valid)
        missing["partitions"].pop()
        self.assertIn("missing obligation PRE-O-002", str(self.check(data, dispatch=missing)["errors"]))
        duplicate = copy.deepcopy(valid)
        duplicate["partitions"][1]["obligations"].append("PRE-O-001")
        self.assertIn("duplicate obligation assignment", str(self.check(data, dispatch=duplicate)["errors"]))

    def test_dispatch_without_atomic_ids_never_claims_complete(self):
        result = self.check(package(), dispatch={"obligations": [{"requirement_or_case_ids": ["REQ-001"]}]})
        self.assertTrue(any("completeness unverified" in f for f in result["findings"]))
        self.assertEqual(result["errors"], [])

    def test_missing_context_reference_is_existing_dispatch_guard(self):
        # Batch 4 does not bypass or replace validate_subagent_dispatch.py.
        if not (SCRIPT.parent / "validate_subagent_dispatch.py").exists():
            self.skipTest("full repository checkout required for dispatch integration test")
        sys.path.insert(0, str(SCRIPT.parent))
        from validate_subagent_dispatch import validate as dispatch_check
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan_dir = root / "plan"
            plan_dir.mkdir()
            refs = {k: f"plan/{k}.md" for k in ("spec", "implementation_plan", "tasks", "verification_plan")}
            for k, v in refs.items():
                (root / v).write_text("REQ-001 VP-001 TASK-001")
            (plan_dir / "pre.json").write_text('{"obligations":[{"requirement_or_case_ids":["VP-001"]}]}')
            runtime = {"workflow_id": "wf1", "workflow_name": "wf_feature_development",
                       "current_state": "PRE_IMPLEMENT_TESTING", "active_agent": "tester", "status": "active",
                       "approval": {"status": "approved", "approved_scope": ["src/x.py"]},
                       "artifacts": {**refs, "pre_test_execution_plan": "plan/pre.json"}}
            envelope = {"workflow_id": "wf1", "workflow_name": "wf_feature_development",
                        "current_state": "PRE_IMPLEMENT_TESTING", "agent": "tester",
                        "cycle_token": "test-pre-dispatch-001",
                        "artifacts": {**refs, "pre_test_execution_plan": "plan/pre.json"},
                        "assignments": {"requirement_ids": ["REQ-001"], "case_ids": ["VP-001"]}}
            self.assertEqual(dispatch_check(root, runtime, envelope), [])
            envelope["artifacts"]["spec"] = "plan/missing.md"
            self.assertIn("artifacts.spec", str(dispatch_check(root, runtime, envelope)))

    def test_optional_gwt_partial_is_invalid_but_absence_valid(self):
        data = package()
        data["verification_plan"]["cases"][0].pop("then")
        self.assertIn("optional Given/When/Then", str(self.check(data)["errors"]))
        data["verification_plan"]["cases"][0].pop("given")
        data["verification_plan"]["cases"][0].pop("when")
        self.assertEqual(self.check(data)["errors"], [])

    def test_semantic_duplicates_are_review_findings(self):
        data = package()
        data["verification_plan"]["verification_mapping"][0].update(artifact_action="create", coverage_gap="uncovered")
        data["artifact_proposals"] = [
            {"action": "create", "obligation_ids": ["PRE-O-001"], "role": "primary_behavior",
             "reason": "approved", "why_not_reuse_or_extend": "no suitable prior test"},
            {"action": "create", "obligation_ids": ["PRE-O-001"], "role": "primary_behavior",
             "reason": "approved", "why_not_reuse_or_extend": "no suitable prior test"},
        ]
        out = self.check(data)
        self.assertEqual(out["errors"], [])
        self.assertIn("possible duplication", str(out["findings"]))

    def test_manifest_must_trace_to_approved_ids(self):
        data = package()
        bad = {"entries": [{"requirement_or_case_ids": ["REQ-999"]}]}
        self.assertIn("unapproved requirement/case", str(self.check(data, manifest=bad)["errors"]))

    def test_cli_advisory_vs_strict(self):
        data = package()
        data["verification_plan"]["verification_mapping"][0]["expected_result"] = ""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "plan.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            command = [sys.executable, str(SCRIPT), "--plan", str(path)]
            advisory = subprocess.run(command, capture_output=True, text=True, check=False)
            strict = subprocess.run([*command, "--strict"], capture_output=True, text=True, check=False)
            self.assertEqual(advisory.returncode, 0, advisory.stderr)
            self.assertEqual(strict.returncode, 1, strict.stderr)
            self.assertTrue(json.loads(advisory.stdout)["errors"])
            self.assertFalse(json.loads(strict.stdout)["dispatch_authorized"])


if __name__ == "__main__":
    unittest.main()
