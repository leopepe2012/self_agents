#!/usr/bin/env python3
"""Batch E integration smoke: actual checker/resolver/runtime CLI, temporary Git only.

These tests simulate orchestrator-owned approval and review receipts. They are
not installed OMP agent/session or provider-delivery certification.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

from test_check_knowledge_targets import (
    Workspace, REPO_ROOT, SCRIPT, INDEX, INDEX_HEAD, ROW_REFUND, REFUND, DOCS,
    PLAN, WORKFLOW_ID, SRC_MISC, LINK_REF, fence, sha256,
)

SCRIPTS = REPO_ROOT / ".agents/scripts"
ADAPTER = SCRIPTS / "knowledge_runtime.py"
RESOLVER = SCRIPTS / "resolve_knowledge_context.py"
VALIDATOR = SCRIPTS / "validate_runtime_state.py"
DOC = DOCS[REFUND]
SOURCE = "src/refund/service.py"
BODY = (
    "knowledge_bootstrap: true\nknowledge_targets:\n"
    f"  - capability: {REFUND}\n    doc: {DOC}\n"
    "    operation: create\n    capture_class: new_capability\n    tasks: [TASK-001]\n"
    "knowledge_registry_changes:\n"
    f"  - capability: {REFUND}\n    doc: {DOC}\n"
    "    operation: register\n    sources: [src/refund/**]\n    tasks: [TASK-001]\n"
)


class KnowledgeRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.ws = Workspace(self, index=False)
        self.root = self.ws.root
        # Runtime control artifacts are ignored, as in the deployed harness.
        with (self.root / ".git/info/exclude").open("a", encoding="utf-8") as handle:
            handle.write(".agents/orchestration/runtime/\n")
        source = REPO_ROOT / ".agents/orchestration"
        target = self.root / ".agents/orchestration"
        shutil.copytree(source, target, ignore=shutil.ignore_patterns("runtime"))
        self.ws.commit("install harness contracts")
        self.workflow = WORKFLOW_ID
        self.paths = [INDEX, DOC, SOURCE]
        self.ws.declare(fence(BODY))
        self.enroll("wf_feature_development")

    def run_cli(self, script, *args, code=0):
        command = [sys.executable, str(script), *args, "--root", str(self.root)]
        result = subprocess.run(command, cwd=self.root, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(result.returncode, code, f"{command}\n{result.stdout}\n{result.stderr}")
        self.assertFalse(result.stderr, result.stderr)
        return json.loads(result.stdout)

    def put(self, name, value):
        path = f".agents/orchestration/runtime/{self.workflow}-evidence/{name}.json"
        self.ws.write(path, json.dumps(value, sort_keys=True))
        return {"ref": path, "sha256": self.digest(path)}

    def digest(self, path):
        return sha256((self.root / path).read_bytes())

    def persist(self):
        self.ws.write(self.state_ref, json.dumps(self.state, sort_keys=True))

    def enroll(self, workflow_name):
        model = (self.root / ".agents/orchestration" / workflow_name / "state-model.md").read_text(encoding="utf-8")
        self.state = json.loads(re.search(r"## Runtime state template[\s\S]*?"+r"\x60\x60\x60json\n([\s\S]*?)\n\x60\x60\x60", model)[1])
        self.state_ref = f".agents/orchestration/runtime/{self.workflow}.json"
        self.state["workflow_id"] = self.workflow
        self.state["metadata"]["updated_at"] = "2026-11-24T00:00:00Z"
        self.state["metadata"]["additional_context"]["notes"].append("project_knowledge=v2_pilot; approval_ref=pilot-approval")
        policy = self.run_cli(SCRIPT, "status", "--contract", "v2")["policy_snapshot"]
        self.k = {"mode": "knowledge-v2-pilot", "adoption_ref": "pilot-approval",
                  "policy": self.put("policy", policy), "plan_check": None,
                  "intent": None, "results": [], "review": None, "completion": None}
        self.state["execution"]["project_knowledge"] = self.k
        self.state["artifacts"]["implementation_plan"] = PLAN
        self.persist()

    def move(self, state, agent, approval=False):
        self.state["previous_state"] = self.state["current_state"]
        self.state["current_state"] = state
        self.state["active_agent"] = agent
        self.state["approval"]["required"] = approval
        if state == "COMPLETED":
            self.state["status"] = "completed"
        self.persist()

    def gate(self, phase, *args, code=0):
        self.persist()
        result = self.run_cli(ADAPTER, "--state", self.state_ref, "--phase", phase, *args, code=code)
        self.assertIs(result["transition_authorized"], False)
        return result

    def plan(self, *extra, code=0):
        args = ["--implementation-plan", PLAN]
        for path in self.paths:
            args.extend(("--planned-path", path))
        return self.gate("plan", *args, *extra, code=code)

    def approve(self, *, stage=None, previous=None, opt_in=False):
        plan_check = self.plan(*(("--propose-opt-in-bootstrap",) if opt_in else ()))
        self.assertIn(plan_check["outcome"], ("passed", "not_enabled", "enabled_no_capture_required"))
        self.k["plan_check"] = self.put("plan-check-" + str(len(self.k["results"])), plan_check)
        approval_ref = "approval-" + str(len(self.k["results"]))
        self.state["approval"]["knowledge_approval_ref"] = approval_ref
        self.state["approval"]["approved_scope"] = self.paths
        self.state["approval"]["approved_verification_scope"] = []
        if previous is None:
            self.baseline = self.ws.capture_v2("aggregate-" + self.workflow)
        args = ["intent", "--contract", "v2", "--workflow-id", self.workflow,
                "--implementation-plan", PLAN, "--approved-plan-sha256", self.digest(PLAN),
                "--approval-ref", approval_ref, "--baseline", self.baseline,
                "--baseline-sha256", self.digest(self.baseline), "--control-path", PLAN,
                "--policy-snapshot", self.k["policy"]["ref"],
                "--policy-snapshot-sha256", self.k["policy"]["sha256"]]
        if stage:
            args.extend(("--staging-ref", stage))
        if previous:
            last = self.k["results"][-1]["evidence"]
            args.extend(("--previous-intent", previous["ref"], "--previous-intent-sha256", previous["sha256"],
                         "--previous-result", last["ref"], "--previous-result-sha256", last["sha256"]))
        if opt_in:
            args.append("--propose-opt-in-bootstrap")
        for path in self.paths:
            args.extend(("--planned-path", path))
        receipt = self.run_cli(SCRIPT, *args)["knowledge_intent"]
        self.k["intent"] = self.put("intent-" + str(len(self.k["results"])), receipt)
        self.k["review"] = self.k["completion"] = None
        self.move("IMPLEMENTATION", "implementer")
        self.assertIn(self.gate("preflight")["outcome"], ("ready", "not_enabled"))

    def result(self, *, pending=False, code=0):
        dispatch = "dispatch-" + str(len(self.k["results"]))
        args = ["--dispatch-id", dispatch, "--dispatch-baseline", self.baseline,
                "--dispatch-baseline-sha256", self.digest(self.baseline)]
        if pending:
            args.append("--allow-pending")
        result = self.gate("result", *args, code=code)
        if code == 0:
            self.k["results"].append({"dispatch_id": dispatch, "evidence": self.put(dispatch, result)})
            self.persist()
        return result

    def write_feature(self):
        self.ws.write(SOURCE, "def refund(): return True\n")
        self.ws.write(INDEX, INDEX_HEAD + ROW_REFUND)
        self.ws.write(DOC, "# Refund\n\nRefund is idempotent.\n\n" + LINK_REF)

    def accept_review(self):
        self.move("TESTING", "tester")
        ready = self.gate("review")
        self.move("CODE_REVIEW", "code_reviewer")
        report = self.put("accepted-review-report", {"accepted": True})
        self.state["artifacts"]["review_report"] = report["ref"]
        self.state["execution"]["review_cycle"] += 1
        self.k["review"] = {"cycle": self.state["execution"]["review_cycle"],
                            "evidence": self.put("review-ready", ready),
                            "report_ref": report["ref"], "report_sha256": report["sha256"]}
        self.persist()

    def complete(self):
        result = self.gate("complete")
        self.k["completion"] = self.put("completion", result)
        self.move("COMPLETED", "main")
        return result

    def validate_state(self, expected=0):
        self.persist()
        result = subprocess.run([sys.executable, str(VALIDATOR), "--root", str(self.root), "--state", self.state_ref],
                                capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        return result.stdout + result.stderr

    def test_greenfield_bootstrap_and_cross_workflow_consume(self):
        self.validate_state()
        self.approve()
        self.write_feature()
        self.assertEqual(self.result()["outcome"], "passed")
        self.accept_review()
        self.assertEqual(self.complete()["outcome"], "passed")
        self.validate_state()
        first_state = self.state_ref
        self.ws.commit("deliver refund")
        self.workflow = "wf-second"
        self.enroll("wf_quick_update")
        select = self.run_cli(RESOLVER, "select", "--contract", "v2", "--workflow-id", self.workflow,
                              "--role", "planner", "--session-id", "planner-session", "--dispatch-id", "planner-1",
                              "--source-path", SOURCE, "--policy-snapshot", self.k["policy"]["ref"],
                              "--policy-snapshot-sha256", self.k["policy"]["sha256"])
        self.assertEqual([item["path"] for item in select["references"]], [DOC])
        manifest = self.put("selection", select)
        report = self.put("read-report", {"contract": "knowledge-read-report/v1", "binding": select["binding"],
                          "selection_sha256": manifest["sha256"],
                          "reads": [{"path": DOC, "sha256": self.digest(DOC)}]})
        receipt = self.run_cli(RESOLVER, "record", "--contract", "v2", "--workflow-id", self.workflow,
                               "--role", "planner", "--session-id", "planner-session", "--dispatch-id", "planner-1",
                               "--selection", manifest["ref"], "--selection-sha256", manifest["sha256"],
                               "--report", report["ref"], "--report-sha256", report["sha256"])
        self.assertEqual(receipt["reported_reads"][0]["path"], DOC)
        self.assertEqual(receipt["read_provenance"], "agent_report_only")
        # The second workflow must also deliver an enhancement, not merely
        # select the first workflow's document. Keep the same capability ID.
        original_index = (self.root / INDEX).read_bytes()
        self.paths = [SOURCE, DOC]
        self.ws.declare(fence(
            "knowledge_bootstrap: false\nknowledge_targets:\n"
            f"  - capability: {REFUND}\n    doc: {DOC}\n"
            "    operation: update\n    capture_class: new_behavior\n    tasks: [TASK-002]\n"))
        self.approve()
        self.ws.touch(SOURCE, "\n# enhanced behavior\n")
        self.ws.touch(DOC, "\nEnhanced rule.\n\n" + LINK_REF)
        self.assertEqual(self.result()["outcome"], "passed")
        self.accept_review()
        self.complete()
        self.validate_state()
        self.assertEqual((self.root / INDEX).read_bytes(), original_index)
        # Old terminal receipts remain valid after the later task changes code/doc.
        result = subprocess.run([sys.executable, str(VALIDATOR), "--root", str(self.root),
                                 "--state", first_state], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_pending_and_post_review_drift(self):
        stage = self.put("staging", {"writer_dispatch_id": "dispatch-1", "before_writer_dispatch_ids": ["dispatch-0"]})
        self.approve(stage=stage["ref"])
        self.ws.write(SOURCE, "new behavior\n")
        self.assertEqual(self.result(pending=True)["outcome"], "pending")
        self.move("TESTING", "tester")
        self.gate("review", code=2)
        self.move("IMPLEMENTATION", "implementer")
        self.write_feature()
        self.result()
        self.accept_review()
        self.ws.touch(SOURCE)
        self.assertIn("review_snapshot_mismatch", {x["code"] for x in self.gate("complete", code=1)["findings"]})

    def test_missing_and_tampered_evidence_and_scope(self):
        self.approve()
        self.state["approval"]["approved_scope"] = [SOURCE]
        self.gate("preflight", code=2)
        self.state["approval"]["approved_scope"] = self.paths
        self.state["approval"]["knowledge_approval_ref"] = "different"
        self.gate("preflight", code=2)
        self.state["approval"]["knowledge_approval_ref"] = "approval-0"
        self.write_feature()
        self.ws.touch(SRC_MISC)
        self.assertIn("actual_path_unapproved", {x["code"] for x in self.result(code=1)["findings"]})
        self.ws.touch(self.k["intent"]["ref"])
        self.assertIn("project_knowledge", self.validate_state(1))

    def test_terminal_missing_receipt_and_historical_stability(self):
        self.approve()
        self.write_feature()
        self.result()
        self.accept_review()
        self.complete()
        self.ws.touch(DOC, "\nA later workflow changed this doc.\n")
        self.validate_state()
        self.k["completion"] = None
        self.assertIn("project_knowledge", self.validate_state(1))

    def test_legacy_deferral_without_empty_index(self):
        self.paths = [SRC_MISC]
        self.ws.declare(fence("knowledge_bootstrap: false\nknowledge_targets: []\n"
                              "no_knowledge_rationale:\n  - capability: unmapped\n"
                              "    code: legacy_deferred\n    capture_class: legacy\n"
                              f"    paths: [{SRC_MISC}]\n    note: Evidence not yet sufficient.\n"))
        self.approve()
        self.ws.touch(SRC_MISC)
        self.assertEqual(self.result()["outcome"], "enabled_no_capture_required")
        self.accept_review()
        self.assertEqual(self.complete()["outcome"], "enabled_no_capture_required")
        self.validate_state()
        self.assertFalse((self.root / INDEX).exists())

    def test_legacy_v1_and_code_review_excluded(self):
        self.state["execution"].pop("project_knowledge")
        self.state["metadata"]["additional_context"]["notes"] = []
        self.validate_state()
        self.gate("plan", code=2)
        self.enroll("wf_code_review")
        self.assertIn("project_knowledge", self.validate_state(1))

    def test_marker_without_state_blocks(self):
        self.state["execution"].pop("project_knowledge")
        self.assertIn("project_knowledge", self.validate_state(1))

    def test_pending_not_allowed_in_final_testing(self):
        stage = self.put("staging", {"writer_dispatch_id": "dispatch-1", "before_writer_dispatch_ids": ["dispatch-0"]})
        self.approve(stage=stage["ref"])
        self.move("TESTING", "tester")
        self.result(pending=True, code=2)

    def test_native_boundary_rejects_wrong_baseline_and_unreconciled_dispatch(self):
        self.approve()
        ref = f".agents/orchestration/runtime/{self.workflow}-evidence/knowledge-native.json"
        self.k["native_guard"] = ref
        journal = {"contract": "knowledge-native/v1", "workflow_id": self.workflow, "entries": []}
        self.ws.write(ref, json.dumps(journal))
        captured = self.gate("preflight", "--capture-boundary")["boundary_baseline"]
        baseline = self.put("native-test-baseline", captured)
        entry = {"dispatch_id": "dispatch-0", "native_id": "native_" + "1" * 32,
                 "role": "implementer", "phase": "result", "intent_digest": self.k["intent"]["sha256"],
                 "state": "IMPLEMENTATION", "baseline": baseline, "readiness": None,
                 "status": "expected", "prompt_sha256": "2" * 64}
        journal["entries"].append(entry)
        self.ws.write(ref, json.dumps(journal))
        self.gate("preflight", code=2)
        self.gate("result", "--dispatch-id", "dispatch-0", code=2)
        self.write_feature()
        entry["status"] = "completed"
        self.ws.write(ref, json.dumps(journal))
        self.gate("result", "--dispatch-id", "dispatch-0", "--dispatch-baseline", self.baseline,
                  "--dispatch-baseline-sha256", self.digest(self.baseline), code=2)
        result = self.gate("result", "--dispatch-id", "dispatch-0")
        self.assertEqual(result["native_id"], entry["native_id"])
        self.k["results"].append({"dispatch_id": "dispatch-0", "evidence": self.put("native-result", result)})
        self.assertEqual(self.gate("verify")["outcome"], "verified")
        self.move("CODE_REVIEW", "code_reviewer")
        ready = self.gate("review")
        pointer = self.put("native-test-review", ready)
        review_entry = {"dispatch_id": "review-0", "native_id": "native_" + "3" * 32,
                        "role": "code_reviewer", "phase": "review", "intent_digest": self.k["intent"]["sha256"],
                        "state": "CODE_REVIEW", "baseline": None, "readiness": pointer,
                        "status": "completed", "prompt_sha256": "4" * 64}
        journal["entries"].append(review_entry)
        self.ws.write(ref, json.dumps(journal))
        report = self.put("actual-review", {"accepted": True})
        self.state["artifacts"]["review_report"] = report["ref"]
        self.state["execution"]["review_cycle"] += 1
        self.k["review"] = {"cycle": self.state["execution"]["review_cycle"], "evidence": pointer,
                            "report_ref": report["ref"], "report_sha256": report["sha256"]}
        self.complete()
        self.validate_state()
        entry["status"] = "failed"
        self.ws.write(ref, json.dumps(journal))
        self.assertIn("project_knowledge", self.validate_state(1))

    def test_native_multi_dispatch_staging_remediation_and_review(self):
        """Exercise distinct pre-mutation baselines and real CLI gates.

        Journal events are simulated, not installed OMP lifecycle evidence.
        """
        test_path = "src/refund/test_service.py"
        self.paths.append(test_path)
        stage = self.put("staging", {"writer_dispatch_id": "writer", "before_writer_dispatch_ids": ["pre"]})
        self.approve(stage=stage["ref"])
        ref = f".agents/orchestration/runtime/{self.workflow}-evidence/knowledge-native.json"
        self.k["native_guard"] = ref
        journal = {"contract": "knowledge-native/v1", "workflow_id": self.workflow, "entries": []}

        def save_journal():
            self.ws.write(ref, json.dumps(journal))

        def boundary(dispatch, state, role, phase="result"):
            self.move(state, role)
            value = self.gate("preflight", "--capture-boundary") if phase == "result" else self.gate("review")
            n = len(journal["entries"]) + 1
            pointer = self.put("native-" + dispatch, value["boundary_baseline"] if phase == "result" else value)
            item = {"dispatch_id": dispatch, "native_id": "native_" + format(n, "032x"),
                    "role": role, "phase": phase, "intent_digest": self.k["intent"]["sha256"],
                    "state": state, "baseline": pointer if phase == "result" else None,
                    "readiness": pointer if phase == "review" else None,
                    "status": "expected", "prompt_sha256": format(n, "064x")}
            journal["entries"].append(item)
            save_journal()
            return item

        def reconcile(item, *, pending=False, status="completed"):
            item["status"] = status
            save_journal()
            args = ["--dispatch-id", item["dispatch_id"]]
            if pending:
                args.append("--allow-pending")
            value = self.gate("result", *args)
            self.assertEqual(value["native_id"], item["native_id"])
            self.k["results"].append({"dispatch_id": item["dispatch_id"],
                                      "evidence": self.put("result-" + item["dispatch_id"], value)})
            self.persist()
            return value

        def review(dispatch):
            item = boundary(dispatch, "CODE_REVIEW", "code_reviewer", "review")
            item["status"] = "completed"
            save_journal()
            report = self.put("report-" + dispatch, {"accepted": True})
            self.state["artifacts"]["review_report"] = report["ref"]
            self.state["execution"]["review_cycle"] += 1
            self.k["review"] = {"cycle": self.state["execution"]["review_cycle"],
                                "evidence": item["readiness"], "report_ref": report["ref"],
                                "report_sha256": report["sha256"]}
            self.persist()
            return item

        save_journal()
        pre = boundary("pre", "PRE_IMPLEMENT_TESTING", "tester")
        self.ws.write(test_path, "def test_refund(): pass\n")
        self.assertEqual(reconcile(pre, pending=True)["outcome"], "pending")
        self.move("CODE_REVIEW", "code_reviewer")
        self.gate("review", code=2)
        writer = boundary("writer", "IMPLEMENTATION", "implementer")
        self.assertNotEqual(pre["baseline"]["sha256"], writer["baseline"]["sha256"])
        self.write_feature()
        writer["status"] = "completed"
        save_journal()
        self.gate("result", "--dispatch-id", "writer", "--dispatch-baseline", pre["baseline"]["ref"],
                  "--dispatch-baseline-sha256", pre["baseline"]["sha256"], code=2)
        self.assertEqual(reconcile(writer)["outcome"], "passed")
        final = boundary("final", "TESTING", "tester")
        self.ws.touch(test_path, "\n# verification update\n")
        self.assertEqual(reconcile(final)["outcome"], "passed")
        old_review = review("review-1")

        # Remediation requires invalidating the accepted review and capturing
        # a new baseline. Even a failed mutating return must be reconciled.
        self.k["review"] = None
        repair = boundary("repair", "REMEDIATION", "implementer")
        self.ws.touch(SOURCE, "\n# remediation\n")
        self.assertEqual(reconcile(repair, status="failed")["outcome"], "passed")
        retry = boundary("repair-retry", "REMEDIATION", "implementer")
        self.ws.touch(SOURCE, "\n# successful retry\n")
        self.assertEqual(reconcile(retry)["outcome"], "passed")
        retest = boundary("retest", "TESTING", "tester")
        self.assertEqual(reconcile(retest)["outcome"], "passed")
        self.move("CODE_REVIEW", "code_reviewer")
        self.gate("complete", code=2)
        new_review = review("review-2")
        self.assertNotEqual(old_review["readiness"]["sha256"], new_review["readiness"]["sha256"])
        self.assertEqual(self.complete()["outcome"], "passed")
        self.validate_state()
        self.assertEqual(len(self.k["results"]), 6)
        # Historical validation must fail if the second dispatch baseline
        # is substituted, despite a valid terminal receipt from before tampering.
        writer["baseline"] = pre["baseline"]
        save_journal()
        self.assertIn("project_knowledge", self.validate_state(1))

    def test_native_testing_tier_uses_only_verified_production_scope(self):
        self.approve()
        import sys
        sys.path.insert(0, str(REPO_ROOT / ".agents/scripts"))
        try:
            from tester_stage import pre_micro_reasons
            reasons = pre_micro_reasons(self.root, self.state, {}, self.root)
            self.assertNotIn("approved_scope_size", reasons)
            self.state["approval"]["knowledge_approval_ref"] = "wrong"
            reasons = pre_micro_reasons(self.root, self.state, {}, self.root)
            self.assertIn("approved_scope_size", reasons)
            self.assertIn("knowledge_scope_unverified", reasons)
        finally:
            sys.path.pop(0)

    def test_revision_candidate_and_rebind(self):
        self.approve()
        self.write_feature()
        self.result()
        previous = self.k["intent"]
        self.move("PLANNING", "planner")
        self.paths = self.paths + [SRC_MISC]
        self.ws.declare(fence(BODY + "no_knowledge_rationale:\n  - capability: unmapped\n"
                              "    code: no_capability\n    capture_class: mechanical\n"
                              f"    paths: [{SRC_MISC}]\n    note: Mechanical addition.\n"))
        self.approve(previous=previous)
        self.ws.touch(SRC_MISC)
        self.result()
        self.accept_review()
        self.complete()
        self.validate_state()


if __name__ == "__main__":
    unittest.main()
