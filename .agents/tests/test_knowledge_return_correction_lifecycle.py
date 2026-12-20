"""Correction state/CAS integration using synthetic native lifecycle records.
The previously approved plan/context lookup is stubbed; worktree, claim,
baselines, report validation, observations, immutable stores and CAS are real.
"""
import argparse
import copy
import json
import re
import subprocess
import sys
from unittest.mock import patch
from pathlib import Path

from harness_evidence_fixture import (NativeEvidenceFixture, PREFIX, STATE_REF, WORKFLOW, SCRIPTS)
from workflow_definition import default_live_enabled
from check_knowledge_targets import CheckError, canonical_digest, capture_v2_baseline, digest_bytes, status_preview
from knowledge_core import pointer
from knowledge_lifecycle import lifecycle_ref
from knowledge_activation import publish_update as _raw_publish_update
from knowledge_stage_evidence import tester_inputs, validate_tester_delivery


def publish_update(root, state_ref, expected, operation, request):
    from knowledge_operations import _scaffold_authority
    with _scaffold_authority(Path(root).resolve()):
        return _raw_publish_update(root, state_ref, expected, operation, request)
import knowledge_worktree as worktree
import knowledge_return_correction as correction
import unittest
from test_knowledge_candidate_integration import SLifecycle


class CorrectionHostFixture(NativeEvidenceFixture):
    def setUp(self):
        super().setUp()
        self.correction_sessions = {}

    def begin_correction(self, active, boundary, *, veto=False):
        from test_runtime_state_publication import host_request
        did = boundary["dispatch_id"]
        event = {"tool_call_id": "call-" + did, "index": 0, "role": boundary["role"]}
        session = self.folder / (did + ".jsonl")
        session.write_bytes(self.transcript())
        self.correction_sessions[active["ref"]] = (boundary, event, session, veto)
        if veto:
            return
        host_request(self.root, "native-event", {
            "workflow_id": WORKFLOW, "attempt_id": boundary["attempt_id"],
            "event": {**event, "status": "admitted"}}, reservation=self.correction_reservation)
        host_request(self.root, "native-event", {
            "workflow_id": WORKFLOW, "attempt_id": boundary["attempt_id"],
            "event": {**event, "status": "started", "child_id": "child-" + did,
                      "session_file": str(session.resolve())}})

    def chain(self, active, boundary, claim, *, status="completed", transcript=None, attempt_id=None):
        child = self.correction_sessions.get(active["ref"])
        if child is None:
            return super().chain(active, boundary, claim, status=status,
                                 transcript=transcript, attempt_id=attempt_id)
        from test_runtime_state_publication import host_request
        recorded, event, session, veto = child
        self.assertEqual(recorded, boundary)
        self.assertIsNone(attempt_id)
        if transcript is not None:
            session.write_bytes(transcript)
        if status == "vetoed":
            self.assertTrue(veto)
            return host_request(self.root, "native-event", {
                "workflow_id": WORKFLOW, "attempt_id": boundary["attempt_id"],
                "event": {**event, "status": "vetoed", "reason": "fixture veto"}},
                reservation=self.correction_reservation)["result"]["pointer"]
        self.assertFalse(veto)
        if status != "started":
            host_request(self.root, "native-event", {
                "workflow_id": WORKFLOW, "attempt_id": boundary["attempt_id"],
                "event": {**event, "status": status, "child_id": "child-" + boundary["dispatch_id"],
                          "session_file": str(session.resolve())}})
        return session


@unittest.skipUnless(default_live_enabled(), "Harness correction requires active v6")
class CorrectionLifecycleTests(CorrectionHostFixture):
    def setUp(self):
        super().setUp()
        self.report = PREFIX + "pre-test-report.md"
        manifest = PREFIX + "base-spec-manifest.json"
        plan_ref = PREFIX + "pre-test-execution.json"
        snapshot = PREFIX + "pre-baseline.json"
        self.save(snapshot, [])
        ids = ["REQ-012", "VP-031"]
        plan = self.save(plan_ref, {"verification_plan_ref": "verification.md",
            "source_snapshot_ref": snapshot, "obligations": [{"requirement_or_case_ids": ids}]})
        self.save(manifest, {"workflow_id": WORKFLOW, "verification_plan_ref": "verification.md",
            "source_snapshot_ref": snapshot, "entries": [{"artifact_id": "PRE-O-020", "requirement_or_case_ids": ids}]})
        self.header = ("\x60\x60\x60yaml\npre_test_report:\n  status: ready\n  cycle_token: pre-fixture\n"
                       f"  pre_test_execution_plan_ref: {plan_ref}\n  manifest_ref: {manifest}\n"
                       f"  source_snapshot_ref: {snapshot}\n  observations:\n")
        self.original = (self.header + "    - {artifact_id: PRE-O-020, requirement_or_case_ids: [REQ-012, VP-031], observation: expected_red}\n"
                         "  blockers: []\n\x60\x60\x60\n").encode()
        self.corrected = (self.header + "    - artifact_id: PRE-O-020\n      requirement_or_case_ids: [REQ-012, VP-031]\n"
                          "      observation: expected_red\n  blockers: []\n\x60\x60\x60\n").encode()
        self.save(self.report, self.original)
        git_dir = Path((self.root / ".git").read_text().strip().removeprefix("gitdir: ")).resolve()
        common_dir = (git_dir / (git_dir / "commondir").read_text().strip()).resolve()
        identity = self.save(PREFIX + "core-worktree-identity.json",
                             {"worktree": str(self.root.resolve()), "git_dir": str(git_dir), "common_dir": str(common_dir)})
        self.save(".agents/orchestration/runtime/.knowledge-core-worktree-occupant.json",
                  {"workflow_id": WORKFLOW, "identity": identity})
        baseline = self.store("fixture-parent-baseline", capture_v2_baseline(self.root))
        self.parent_boundary = {"contract": "knowledge-core-boundary/v1", "workflow_id": WORKFLOW,
            "dispatch_id": "tester-1", "dispatch": self.dispatch("tester-1"),
            "state": "PRE_IMPLEMENT_TESTING", "role": "tester",
            "attempt_id": canonical_digest({"workflow_id": WORKFLOW, "dispatch_id": "tester-1"}),
            "intent_digest": "b"*64, "baseline": baseline, "allowed_paths": [],
            "approval_snapshot": {"knowledge_approval_ref": "fixture-approval"},
            "entry_sequence": 0, "tester_plan": plan, "attempt": 1, "slot_id": "parent-slot"}
        self.active = self.store("fixture-parent-boundary", self.parent_boundary)
        self.parent_claim = self.claim_pointer(self.active, self.parent_boundary)
        status = {}
        status_preview(self.root, argparse.Namespace(policy_snapshot=None), status)
        policy = self.save(PREFIX + "knowledge-policy.json", status["policy_snapshot"])
        k = {"mode": "knowledge-v2", "policy": policy,
             "adoption_ref": "workflow-definition:6/default-knowledge-v2",
             "contract_profile": "knowledge-core/harness-v1", "worktree_identity": identity,
             "outstanding_boundary": self.active, "dispatch_claim": self.parent_claim,
             "results": [], "boundary_history": []}
        state = {"workflow_id": WORKFLOW, "workflow_name": "wf_feature_development",
            "workflow_definition_version": 6, "current_state": "PRE_IMPLEMENT_TESTING",
            "status": "running", "approval": {"knowledge_approval_ref": "fixture-approval"},
            "active_agent": "tester", "execution": {"project_knowledge": k,
                "dispatch_return": {"cycle_token": "pre-fixture", "plan": plan}},
            "artifacts": {"verification_plan": "verification.md", "pre_test_execution_plan": plan_ref,
                          "base_spec_test_manifest": manifest, "pre_test_report": self.report},
            "metadata": {"raw_context": {"agent_outputs": []}}, "history": []}
        state["execution"]["dispatch_return"]["inputs"] = tester_inputs(self.root, state)
        self.persist(state)
        self.parent_observation = self.capture(self.active, self.chain(self.active, self.parent_boundary, self.parent_claim))
        context = patch.object(correction, "context",
                               side_effect=lambda root, value: (value["execution"]["project_knowledge"], {}, WORKFLOW))
        context.start()
        self.addCleanup(context.stop)
        candidate = patch("knowledge_activation.candidate",
                          side_effect=lambda root, value: (value["execution"]["project_knowledge"], WORKFLOW))
        candidate.start()
        self.addCleanup(candidate.stop)
        def native_context(root, value):
            from knowledge_bootstrap import verify_default_policy
            verify_default_policy(root, value)
            return value["execution"]["project_knowledge"], {}, WORKFLOW
        for target, options in (
                ("knowledge_core.context", {"side_effect": native_context}),
                ("knowledge_provenance.check_live", {"return_value": None})):
            mocked = patch(target, **options)
            mocked.start()
            self.addCleanup(mocked.stop)

    def knowledge(self):
        return self.state()["execution"]["project_knowledge"]

    def publish(self, operation, request):
        expected = digest_bytes((self.root / STATE_REF).read_bytes())
        if operation == "correction-claim":
            from test_runtime_state_publication import host_request
            served = host_request(self.root, "submit", {
                "workflow_id": WORKFLOW, "expected_revision": expected,
                "operation_id": f"{WORKFLOW}:correction-claim-{expected[:16]}",
                "action": operation, "payload": request})
            response = served["result"]
            self.assertEqual(response["status"], "committed")
            self.correction_reservation = served["reservation"]
            return response["result"]
        if operation in ("correction-arm", "correction-commit"):
            from test_runtime_state_publication import submit_request
            response = submit_request(self.root, WORKFLOW, expected,
                                      f"{WORKFLOW}:{operation}-{expected[:16]}",
                                      operation, request)
            self.assertEqual(response["status"], "committed")
            return response["result"]
        return publish_update(self.root, STATE_REF, expected, operation, request)

    def assert_parent_held(self):
        k = self.knowledge()
        self.assertEqual(k["outstanding_boundary"], self.active)
        self.assertEqual(k["dispatch_claim"], self.parent_claim)
        self.assertEqual(k["results"], [])
        self.assertEqual(self.state()["execution"]["dispatch_return"]["cycle_token"], "pre-fixture")
        self.assertEqual(self.state()["metadata"]["raw_context"]["agent_outputs"], [])

    def prepare_arm_claim(self, index, *, veto=False):
        request = {"context_observation": self.parent_observation, "dispatch": self.dispatch(f"tester-1-c{index}")}
        boundary = correction.prepare(self.root, self.state(), request)["boundary"]
        active = self.store("fixture-correction-boundary", boundary)
        armed = self.publish("correction-arm", {"boundary": active})
        self.assertEqual(armed["outcome"], "correction_armed")
        before = (self.root / STATE_REF).read_bytes()
        from test_runtime_state_publication import host_request
        operation = pointer(self.root, WORKFLOW, self.state()["operation_head"])
        replayed = host_request(self.root, "submit", operation["request"])["result"]
        self.assertEqual(replayed["status"], "committed")
        self.assertEqual(replayed["result"]["outcome"], "correction_armed")
        self.assertEqual((self.root / STATE_REF).read_bytes(), before)
        claim = self.claim_pointer(active, boundary)
        self.publish("correction-claim", {"boundary": active, "claim": claim})
        self.begin_correction(active, boundary, veto=veto)
        self.assert_parent_held()
        return active, boundary, claim

    def settle(self, observation=None):
        request = {"context_observation": observation} if observation else {}
        value = correction.resolve(self.root, self.state(), request)["resolution"]
        ref = self.store("fixture-correction-resolution", value)
        request["resolution"] = ref
        committed = self.publish("correction-commit", request)
        self.assertEqual(committed["outcome"], "correction_committed")
        before = (self.root / STATE_REF).read_bytes()
        from test_runtime_state_publication import host_request
        operation = pointer(self.root, WORKFLOW, self.state()["operation_head"])
        replayed = host_request(self.root, "submit", operation["request"])["result"]
        self.assertEqual(replayed["status"], "committed")
        self.assertEqual(replayed["result"]["outcome"], "correction_committed")
        self.assertEqual((self.root / STATE_REF).read_bytes(), before)
        self.assertNotIn("correction_boundary", self.knowledge())
        self.assertNotIn("correction_claim", self.knowledge())
        self.assert_parent_held()
        return value, ref

    def test_shared_checkout_correction_preserves_legacy_checkout_bytes(self):
        legacy = (worktree.OCCUPANT, worktree.REF, PREFIX + "core-worktree-identity.json")
        for ref in legacy:
            self.save(ref, b"{legacy checkout bytes")
        before = {ref: (self.root / ref).read_bytes() for ref in legacy}
        try:
            self.test_vp031_format_only_pre_correction_retains_original_and_parent()
        except CheckError as exc:
            self.fail("legacy checkout bytes vetoed correction: " + str(exc))
        for ref, raw in before.items():
            self.assertEqual((self.root / ref).read_bytes(), raw)

    def test_vp031_format_only_pre_correction_retains_original_and_parent(self):
        with self.assertRaises(CheckError):
            validate_tester_delivery(self.root, self.state(), self.original)
        request = {"context_observation": self.parent_observation, "dispatch": self.dispatch("tester-1-c1")}
        proposal = correction.prepare(self.root, self.state(), request)
        self.assertEqual(proposal["correction_policy"], "mechanical")
        active, boundary, claim = self.prepare_arm_claim(1)
        self.save(self.report, self.corrected)
        observation = self.capture(active, self.chain(active, boundary, claim))
        value, ref = self.settle(observation)
        self.assertEqual(value["outcome"], "corrected", value)
        self.assertEqual(correction.projection(self.original, "pre"), correction.projection(self.corrected, "pre"))
        self.assertEqual(pointer(self.root, WORKFLOW, boundary["originals"][0]["snapshot"], json=False), self.original)
        self.assertEqual(pointer(self.root, WORKFLOW, value["attempt_snapshots"][0]["snapshot"], json=False), self.corrected)
        validate_tester_delivery(self.root, self.state(), self.corrected)
        lineage = self.knowledge()["correction_lineage"]["tester-1"]
        self.assertEqual(correction.verify_lineage(self.root, WORKFLOW, lineage, self.active), lineage)
        self.assertEqual(lineage[0]["resolution"], ref)

    def test_tester_correction_rechecks_cycle_and_input_pins(self):
        active, boundary, claim = self.prepare_arm_claim(1)
        self.save(self.report, self.corrected)
        observation = self.capture(active, self.chain(active, boundary, claim))
        original = self.state()
        changed = copy.deepcopy(original)
        changed["execution"]["dispatch_return"]["cycle_token"] = "foreign-cycle"
        with self.assertRaisesRegex(CheckError, "phase or cycle changed"):
            correction.resolve(self.root, changed, {"context_observation": observation})
        self.assertEqual(self.state(), original)
        plan_ref = original["artifacts"]["pre_test_execution_plan"]
        plan_bytes = (self.root / plan_ref).read_bytes()
        try:
            (self.root / plan_ref).write_bytes(plan_bytes + b" ")
            with self.assertRaisesRegex(CheckError, "evidence or freshness drift"):
                correction.resolve(self.root, original, {"context_observation": observation})
        finally:
            (self.root / plan_ref).write_bytes(plan_bytes)
        self.assertEqual(self.state(), original)
        value, _ = self.settle(observation)
        self.assertEqual(value["outcome"], "corrected")

    def test_vp034_failed_aborted_replay_exhaustion_and_uncorrectable(self):
        active, boundary, claim = self.prepare_arm_claim(1)
        # Child returns the same malformed flow row: terminal is real to the fixture,
        # but the failed grammar is not turned into an accepted delivery.
        observation = self.capture(active, self.chain(active, boundary, claim))
        value, _ = self.settle(observation)
        self.assertEqual(value["outcome"], "correction_failed")
        active2, boundary2, claim2 = self.prepare_arm_claim(2)
        self.assertEqual(boundary2["originals"], boundary["originals"])
        self.chain(active2, boundary2, claim2, status="aborted")
        value2, _ = self.settle()
        self.assertEqual(value2["outcome"], "correction_failed")
        self.assertEqual(value2["diagnostic"]["code"], "correction_native_failed")
        for _ in range(2):
            with self.assertRaises(CheckError) as caught:
                correction.prepare(self.root, self.state(), {"dispatch": self.dispatch("tester-1-c3")})
            self.assertEqual(caught.exception.code, "correction_limit_exhausted")
        lineage = self.knowledge()["correction_lineage"]["tester-1"]
        self.assertEqual(len(lineage), 2)
        self.assertEqual(correction.verify_lineage(self.root, WORKFLOW, lineage, self.active), lineage)
        for field, altered_value in (("facts", {"status": "passed"}), ("parent_claim", claim2),
                                     ("originals", [])):
            with self.subTest(field=field):
                altered = copy.deepcopy(lineage)
                replacement = {**boundary2, field: altered_value}
                altered[-1]["boundary"] = self.store("tampered-correction-boundary", replacement)
                with self.assertRaisesRegex(CheckError, "pinned original or parent evidence"):
                    correction.verify_lineage(self.root, WORKFLOW, altered, self.active)
        request = {"reason": "correction budget exhausted"}
        proposal = correction.uncorrectable(self.root, self.state(), request)
        ref = self.store("fixture-uncorrectable-resolution", proposal["resolution"])
        result = self.publish("uncorrectable", {**request, "resolution": ref})
        self.assertFalse(result["ordinary_success"])
        self.assertIsNone(self.knowledge()["outstanding_boundary"])
        self.assertEqual(self.knowledge()["boundary_history"], [ref])
        self.assertEqual(self.knowledge()["results"], [])

    def test_vp035_started_without_terminal_holds_and_veto_is_charged(self):
        import json
        import os
        import tester_stage
        from knowledge_operations import _serve_request
        import knowledge_process as process
        active, boundary, claim = self.prepare_arm_claim(1)
        root = Path(self.root).resolve()
        capability = "a" * 64
        envelope = {"capability": capability, "root": str(root), "actor": {"kind": "main"},
                    "method": "tester-stage",
                    "params": {"argv": ["close", "--workflow-id", WORKFLOW]}}
        from knowledge_operations import OperationError
        with self.assertRaises(OperationError) as refused:
            _serve_request(root, process.host_identity(os.getppid()),
                           capability.encode(), json.dumps(envelope).encode("utf-8"))
        self.assertEqual(refused.exception.code, "slot_busy")
        self.chain(active, boundary, claim, status="started")
        before = (self.root / STATE_REF).read_bytes()
        for fn, request in ((correction.resolve, {}), (correction.prepare, {}), (correction.uncorrectable, {"reason": "held"})):
            with self.assertRaises(CheckError) as caught:
                fn(self.root, self.state(), request)
            self.assertEqual(caught.exception.code, "correction_held")
        self.assertEqual((self.root / STATE_REF).read_bytes(), before)
        self.assert_parent_held()

    def test_vp035_exact_veto_empty_delta_is_charged(self):
        active, boundary, claim = self.prepare_arm_claim(1, veto=True)
        self.chain(active, boundary, claim, status="vetoed")
        value, _ = self.settle()
        self.assertEqual(value["outcome"], "correction_not_started")
        self.assertEqual(len(self.knowledge()["correction_lineage"]["tester-1"]), 1)

    def test_vp032_vp039_out_of_scope_mutation_holds_correction(self):
        active, boundary, claim = self.prepare_arm_claim(1)
        (self.root / "src.py").write_text("foreign bytes\n", encoding="utf-8")
        self.chain(active, boundary, claim)
        before = (self.root / STATE_REF).read_bytes()
        with self.assertRaises(CheckError) as caught:
            correction.resolve(self.root, self.state(), {})
        # Parent baseline can detect this first; either refusal must retain the boundary.
        self.assertIn(caught.exception.code, ("correction_uncertain", "correction_baseline_mismatch"))
        self.assertEqual((self.root / STATE_REF).read_bytes(), before)
        self.assertEqual((self.root / "src.py").read_text(), "foreign bytes\n")
        self.assert_parent_held()

    def test_vp033_forbidden_execution_is_named_and_not_accepted(self):
        active, boundary, claim = self.prepare_arm_claim(1)
        self.save(self.report, self.corrected)
        session = self.chain(active, boundary, claim, transcript=self.transcript(action="bash"))
        observation = self.capture(active, session)
        value, _ = self.settle(observation)
        self.assertEqual(value["outcome"], "correction_failed")
        self.assertEqual(value["diagnostic"]["code"], "correction_execution_forbidden")

    def report_with_evidence(self, ref):
        return (self.header + "    - artifact_id: PRE-O-020\n"
                "      requirement_or_case_ids: [REQ-012, VP-031]\n"
                "      observation: expected_red\n"
                f"      evidence_refs: [{ref}]\n"
                "  blockers: []\n\x60\x60\x60\n").encode()

    def test_vp001_certain_missing_original_evidence_settles_uncorrectable(self):
        missing = PREFIX + "missing-observation.log"
        original = self.report_with_evidence(missing)
        self.save(self.report, original)
        before = (self.root / STATE_REF).read_bytes()
        request = {"context_observation": self.parent_observation, "dispatch": self.dispatch("tester-1-c1")}
        with self.assertRaises(CheckError) as refused:
            correction.prepare(self.root, self.state(), request)
        self.assertEqual(refused.exception.code, "correction_ineligible")
        proposal = correction.uncorrectable(self.root, self.state(),
            {"reason": "original evidence is certainly absent", "context_observation": self.parent_observation})
        self.assertEqual(proposal["resolution"]["outcome"], "uncorrectable_return")
        self.assertFalse(proposal["transition_authorized"])
        self.assertEqual((self.root / STATE_REF).read_bytes(), before)
        self.assert_parent_held()
        originals = proposal["diagnostic"]["originals"]
        self.assertEqual([row["original"]["ref"] for row in originals],
                         [self.report, self.state()["artifacts"]["base_spec_test_manifest"]])
        self.assertEqual(pointer(self.root, WORKFLOW, originals[0]["snapshot"], json=False), original)
        ref = self.store("fixture-uncorrectable-resolution", proposal["resolution"])
        result = self.publish("uncorrectable", {"reason": "original evidence is certainly absent",
            "context_observation": self.parent_observation, "resolution": ref})
        self.assertFalse(result["ordinary_success"])
        knowledge = self.knowledge()
        self.assertIsNone(knowledge["outstanding_boundary"])
        self.assertEqual(knowledge["results"], [])
        self.assertEqual(knowledge["boundary_history"], [ref])

    def test_vp003_held_classes_stay_held_on_both_routes(self):
        def refused(prepare, uncorrectable):
            before = (self.root / STATE_REF).read_bytes()
            with self.assertRaises(CheckError) as first:
                correction.prepare(self.root, self.state(), prepare)
            self.assertEqual(first.exception.code, "correction_uncertain")
            message = str(first.exception)
            self.assertIn("unclassified_or_unproved", message)
            self.assertNotIn("authorized fresh execution", message)
            self.assertNotIn("fresh execution", message)
            self.assertIn("partial/interrupted recovery", message)
            with self.assertRaises(CheckError) as second:
                correction.uncorrectable(self.root, self.state(), uncorrectable)
            self.assertEqual(second.exception.code, "correction_uncertain")
            self.assertEqual((self.root / STATE_REF).read_bytes(), before)
            self.assert_parent_held()

        # (i) an unpinned ref whose path is occupied by a directory is unsafe, not absent.
        self.save(self.report, self.report_with_evidence(PREFIX + "evidence-dir"))
        (self.root / PREFIX / "evidence-dir").mkdir()
        refused({"context_observation": self.parent_observation, "dispatch": self.dispatch("tester-1-c1")},
                {"reason": "unsafe pin", "context_observation": self.parent_observation})
        (self.root / PREFIX / "evidence-dir").rmdir()

        # (ii) every ref is pinned; validation still fails for an unclassified reason.
        self.save(self.report, self.corrected.replace(b"status: ready", b"status: blocked"))
        refused({"context_observation": self.parent_observation, "dispatch": self.dispatch("tester-1-c1")},
                {"reason": "unclassified refusal", "context_observation": self.parent_observation})

    def test_vp004_child_edit_of_allowed_pinned_manifest_settles_failed(self):
        active, boundary, claim = self.prepare_arm_claim(1)
        manifest_ref = self.state()["artifacts"]["base_spec_test_manifest"]
        edited = (self.root / manifest_ref).read_bytes() + b" "
        (self.root / manifest_ref).write_bytes(edited)
        observation = self.capture(active, self.chain(active, boundary, claim))
        value, _ = self.settle(observation)
        self.assertEqual(value["outcome"], "correction_failed")
        self.assertEqual(value["diagnostic"]["code"], "correction_changes_fact")
        self.assertEqual([pair["original"]["ref"] for pair in value["attempt_snapshots"]],
                         boundary["allowed_paths"])
        pair = next(pair for pair in value["attempt_snapshots"] if pair["original"]["ref"] == manifest_ref)
        self.assertEqual(pointer(self.root, WORKFLOW, pair["snapshot"], json=False), edited)
        self.assertEqual(len(self.knowledge()["correction_lineage"]["tester-1"]), 1)

    def test_vp005_retained_attempt_bytes_are_certainly_ineligible(self):
        active, boundary, claim = self.prepare_arm_claim(1)
        manifest_ref = self.state()["artifacts"]["base_spec_test_manifest"]
        (self.root / manifest_ref).write_bytes((self.root / manifest_ref).read_bytes() + b" ")
        observation = self.capture(active, self.chain(active, boundary, claim))
        value, _ = self.settle(observation)
        self.assertEqual(value["outcome"], "correction_failed")
        lineage = copy.deepcopy(self.knowledge()["correction_lineage"]["tester-1"])
        self.assertEqual(len(lineage), 1)
        before = (self.root / STATE_REF).read_bytes()
        with self.assertRaises(CheckError) as refused:
            correction.prepare(self.root, self.state(), {"context_observation": self.parent_observation,
                "dispatch": self.dispatch("tester-1-c2")})
        self.assertEqual(refused.exception.code, "correction_ineligible")
        self.assertEqual(self.knowledge()["correction_lineage"]["tester-1"], lineage)
        self.assertEqual((self.root / STATE_REF).read_bytes(), before)
        proposal = correction.uncorrectable(self.root, self.state(),
            {"reason": "retained attempt bytes", "context_observation": self.parent_observation})
        self.assertEqual(proposal["resolution"]["outcome"], "uncorrectable_return")
        self.assertEqual(proposal["resolution"]["correction_lineage"], lineage)
        self.assertEqual((self.root / STATE_REF).read_bytes(), before)
        ref = self.store("fixture-uncorrectable-resolution", proposal["resolution"])
        result = self.publish("uncorrectable", {"reason": "retained attempt bytes",
            "context_observation": self.parent_observation, "resolution": ref})
        self.assertFalse(result["ordinary_success"])
        self.assertIsNone(self.knowledge()["outstanding_boundary"])

    def test_vp006_unrelated_drift_stays_held(self):
        active, boundary, claim = self.prepare_arm_claim(1)
        manifest_ref = self.state()["artifacts"]["base_spec_test_manifest"]
        original = (self.root / manifest_ref).read_bytes()
        (self.root / manifest_ref).write_bytes(original + b" ")
        observation = self.capture(active, self.chain(active, boundary, claim))
        value, _ = self.settle(observation)
        self.assertEqual(value["outcome"], "correction_failed")
        (self.root / manifest_ref).write_bytes(original + b"  ")
        before = (self.root / STATE_REF).read_bytes()
        outside = {"correction_ineligible", "correction_identity_mismatch", "correction_preflight_invalid"}
        with self.assertRaises(CheckError) as refused:
            correction.prepare(self.root, self.state(), {"context_observation": self.parent_observation,
                "dispatch": self.dispatch("tester-1-c2")})
        self.assertNotIn(refused.exception.code, outside)
        with self.assertRaises(CheckError) as refused:
            correction.uncorrectable(self.root, self.state(),
                {"reason": "third-party drift", "context_observation": self.parent_observation})
        self.assertNotIn(refused.exception.code, outside)
        self.assertEqual((self.root / STATE_REF).read_bytes(), before)
        self.assert_parent_held()


@unittest.skipUnless(default_live_enabled(), "Harness correction requires active v6")
class OrdinaryReturnCorrectionTests(CorrectionHostFixture):
    """Real schema checker, native records and CAS; upstream intent lookup is stubbed."""
    def setUp(self):
        super().setUp()
        import shutil
        from test_check_result_contract import REPO_ROOT, DATA_REL, build_dispatch, build_result, build_evidence
        from harness_evidence_fixture import MODEL
        shutil.copytree(REPO_ROOT / DATA_REL, self.root / DATA_REL, dirs_exist_ok=True)
        git_dir = Path((self.root / ".git").read_text().strip().removeprefix("gitdir: ")).resolve()
        common_dir = (git_dir / (git_dir / "commondir").read_text().strip()).resolve()
        identity = self.save(PREFIX + "core-worktree-identity.json",
                             {"worktree": str(self.root.resolve()), "git_dir": str(git_dir), "common_dir": str(common_dir)})
        self.save(".agents/orchestration/runtime/.knowledge-core-worktree-occupant.json",
                  {"workflow_id": WORKFLOW, "identity": identity})
        baseline = self.store("parent-baseline", capture_v2_baseline(self.root))
        did = "impl-1"
        dispatch = self.store("ordinary-dispatch", build_dispatch(workflow_id=WORKFLOW, dispatch_id=did,
            receipt_policy="model-gate/v1", agent_config={"runtime": "omp", "model": MODEL,
                                                        "repository_root": str(self.root)}))
        self.boundary = {"contract": "knowledge-core-boundary/v1", "workflow_id": WORKFLOW,
            "dispatch_id": did, "dispatch": dispatch, "state": "IMPLEMENTATION", "role": "implementer",
            "attempt_id": canonical_digest({"workflow_id": WORKFLOW, "dispatch_id": did}),
            "intent_digest": "b"*64, "baseline": baseline,
            "approval_snapshot": {"knowledge_approval_ref": "fixture-approval"},
            "entry_sequence": 0, "allowed_paths": ["src.py"], "attempt": 1, "slot_id": "parent-slot"}
        self.active = self.store("parent-boundary", self.boundary)
        self.claim = self.claim_pointer(self.active, self.boundary)
        status = {}
        status_preview(self.root, argparse.Namespace(policy_snapshot=None), status)
        policy = self.save(PREFIX + "knowledge-policy.json", status["policy_snapshot"])
        self.persist({"workflow_id": WORKFLOW, "workflow_name": "wf_feature_development",
            "workflow_definition_version": 6, "current_state": "IMPLEMENTATION", "active_agent": "implementer",
            "status": "running", "approval": {"knowledge_approval_ref": "fixture-approval"},
            "execution": {"project_knowledge": {"mode": "knowledge-v2", "policy": policy,
                "adoption_ref": "workflow-definition:6/default-knowledge-v2",
                "contract_profile": "knowledge-core/harness-v1",
                "worktree_identity": identity, "outstanding_boundary": self.active,
                "dispatch_claim": self.claim, "results": [], "boundary_history": []}},
            "metadata": {"raw_context": {"agent_outputs": []}}, "history": []})
        self.save("src.py", b"actual parent production change\n")
        payload = build_result(self.root, workflow_id=WORKFLOW, dispatch_id=did,
                               changed_paths=["src.py"])
        payload["result"]["impact_handoff"]["changed_files"] = ["src.py"]
        payload["context_preflight"].update(resolved_model=MODEL, authoritative_gate=".codex/AGENTS.md")
        self.corrected = payload
        malformed = copy.deepcopy(payload)
        malformed.pop("executor_agent")
        self.raw = self.save(PREFIX+"ordinary-return.json", malformed)
        self.original_bytes = (self.root / self.raw["ref"]).read_bytes()
        self.ordinary = self.store("ordinary-evidence", build_evidence(dispatch_id=did,
            baseline_ref=baseline["ref"], actual_changed_paths=["src.py"]))
        self.parent_observation = self.capture(self.active, self.chain(self.active, self.boundary, self.claim,
                                                   transcript=self.transcript(action_path="src.py")))
        for target in ("knowledge_return_correction.context", "knowledge_activation.candidate"):
            if target.endswith(".context"):
                callback = lambda root, state: (state["execution"]["project_knowledge"], {}, WORKFLOW)
            else:
                callback = lambda root, state: (state["execution"]["project_knowledge"], WORKFLOW)
            mocked = patch(target, side_effect=callback)
            mocked.start()
            self.addCleanup(mocked.stop)
        def native_context(root, value):
            from knowledge_bootstrap import verify_default_policy
            verify_default_policy(root, value)
            return value["execution"]["project_knowledge"], {}, WORKFLOW
        for target, options in (
                ("knowledge_core.context", {"side_effect": native_context}),
                ("knowledge_provenance.check_live", {"return_value": None})):
            mocked = patch(target, **options)
            mocked.start()
            self.addCleanup(mocked.stop)

    def publish(self, operation, request):
        expected = digest_bytes((self.root / STATE_REF).read_bytes())
        if operation == "correction-claim":
            from test_runtime_state_publication import host_request
            served = host_request(self.root, "submit", {
                "workflow_id": WORKFLOW, "expected_revision": expected,
                "operation_id": f"{WORKFLOW}:correction-claim-{expected[:16]}",
                "action": operation, "payload": request})
            response = served["result"]
            self.assertEqual(response["status"], "committed")
            self.correction_reservation = served["reservation"]
            return response["result"]
        if operation in ("correction-arm", "correction-commit"):
            from test_runtime_state_publication import submit_request
            response = submit_request(self.root, WORKFLOW, expected,
                                      f"{WORKFLOW}:{operation}-{expected[:16]}",
                                      operation, request)
            self.assertEqual(response["status"], "committed")
            return response["result"]
        return publish_update(self.root, STATE_REF, expected, operation, request)

    def request(self, index):
        return {"raw_return": self.raw, "ordinary_evidence": self.ordinary,
                "context_observation": self.parent_observation,
                "dispatch": self.dispatch(f"impl-1-c{index}", role="implementer", phase="IMPLEMENTATION")}

    def correct(self, index, payload):
        request = self.request(index)
        boundary = correction.prepare(self.root, self.state(), request)["boundary"]
        active = self.store("correction-boundary", boundary)
        self.assertEqual(self.publish("correction-arm", {"boundary": active})["outcome"], "correction_armed")
        claim = self.claim_pointer(active, boundary)
        self.publish("correction-claim", {"boundary": active, "claim": claim})
        self.begin_correction(active, boundary)
        corrected = self.save(self.raw["ref"], payload)
        observation = self.capture(active, self.chain(active, boundary, claim,
                                         transcript=self.transcript(action_path=self.raw["ref"])))
        request = {"context_observation": observation}
        value = correction.resolve(self.root, self.state(), request)["resolution"]
        request["resolution"] = self.store("correction-resolution", value)
        self.assertEqual(self.publish("correction-commit", request)["outcome"], "correction_committed")
        k = self.state()["execution"]["project_knowledge"]
        self.assertEqual(k["outstanding_boundary"], self.active)
        self.assertEqual(k["dispatch_claim"], self.claim)
        self.assertEqual(k["results"], [])
        self.assertEqual(k["boundary_history"], [])
        self.assertEqual(pointer(self.root, WORKFLOW, boundary["originals"][0]["snapshot"], json=False),
                         self.original_bytes)
        self.assertEqual((self.root / "src.py").read_bytes(), b"actual parent production change\n")
        return value, corrected

    def test_vp032_ordinary_return_identity_repair_and_actual_checker(self):
        from knowledge_core import actual_return
        value, corrected = self.correct(1, self.corrected)
        self.assertEqual(value["outcome"], "corrected", value)
        payload, evidence, report = actual_return(self.root, self.state(), WORKFLOW, self.boundary,
            {"return": corrected, "ordinary_evidence": self.ordinary,
             "context_observation": self.parent_observation}, require_index=False)
        self.assertEqual(payload, self.corrected)
        self.assertEqual(report["dispatch_boundary"]["outcome"], "verified")
        self.assertEqual(report["schema"]["outcome"], "valid")
        self.assertFalse(report["transition_authorized"])
        # A later schema-valid edit must not silently replace the corrected
        # result; the parent must settle the exact correction evidence.
        altered=copy.deepcopy(self.corrected)
        altered["result"]["compile_validation"]["commands"]=["invented command"]
        tampered=self.save(self.raw["ref"],altered)
        with self.assertRaisesRegex(CheckError,"settled correction artifact identity"):
            actual_return(self.root,self.state(),WORKFLOW,self.boundary,
                {"return":tampered,"ordinary_evidence":self.ordinary,
                 "context_observation":self.parent_observation},require_index=False)
        self.save(self.raw["ref"],self.corrected)

    def test_vp032_vp034_failed_valid_schema_edit_retries_against_original(self):
        changed = copy.deepcopy(self.corrected)
        changed["result"]["compile_validation"]["commands"] = ["invented command"]
        value, _ = self.correct(1, changed)
        self.assertEqual(value["outcome"], "correction_failed", value)
        self.assertEqual(value["diagnostic"]["code"], "correction_changes_fact")
        value, _ = self.correct(2, self.corrected)
        self.assertEqual(value["outcome"], "corrected", value)
        lineage = self.state()["execution"]["project_knowledge"]["correction_lineage"]["impl-1"]
        self.assertEqual(len(lineage), 2)
        self.assertEqual(correction.verify_lineage(self.root, WORKFLOW, lineage, self.active), lineage)

    def test_vp033_ordinary_refusal_preserves_exact_original_and_evidence(self):
        request = self.request(1)
        for invalid in ({**request, "raw_return": {**self.raw, "sha256": "0"*64}},
                        {**request, "ordinary_evidence": {**self.ordinary, "sha256": "0"*64}},
                        {**request, "ordinary_evidence": self.store("wrong-delta", {
                            "dispatch_id": "impl-1", "method": "baseline_comparison",
                            "baseline_ref": self.boundary["baseline"]["ref"],
                            "actual_changed_paths": [], "out_of_scope_paths": []})}):
            with self.subTest(invalid=invalid):
                before = (self.root / STATE_REF).read_bytes()
                with self.assertRaises(CheckError):
                    correction.prepare(self.root, self.state(), invalid)
                self.assertEqual((self.root / STATE_REF).read_bytes(), before)
                self.assertEqual((self.root / self.raw["ref"]).read_bytes(), self.original_bytes)

    def test_sr002_uncertain_return_evidence_cannot_settle_parent(self):
        request = {**self.request(1), "reason": "fixture uncertain evidence"}
        foreign_observation = pointer(self.root, WORKFLOW, self.parent_observation)
        foreign_observation["boundary"] = self.ordinary
        cases = (
            {**request, "raw_return": {**self.raw, "sha256": "0"*64}},
            {**request, "ordinary_evidence": {**self.ordinary, "sha256": "0"*64}},
            {**request, "context_observation": {**self.parent_observation, "sha256": "0"*64}},
            {**request, "context_observation": self.store("foreign-observation", foreign_observation)},
            {**request, "ordinary_evidence": self.store("wrong-delta", {
                "dispatch_id": "impl-1", "method": "baseline_comparison",
                "baseline_ref": self.boundary["baseline"]["ref"],
                "actual_changed_paths": [], "out_of_scope_paths": []})},
        )
        before = (self.root / STATE_REF).read_bytes()
        for invalid in cases:
            with self.subTest(invalid=invalid):
                with self.assertRaises(CheckError):
                    correction.uncorrectable(self.root, self.state(), invalid)
                self.assertEqual((self.root / STATE_REF).read_bytes(), before)
                self.assertEqual((self.root / self.raw["ref"]).read_bytes(), self.original_bytes)
        # Indexed status is not permission to ignore a stale original pin.
        indexed = self.state()
        dispatch = pointer(self.root, WORKFLOW, self.boundary["dispatch"])
        indexed["metadata"]["raw_context"]["agent_outputs"].append({
            **{field: dispatch[field] for field in ("result_contract", "agent", "variant", "dispatch_id")},
            "result_ref": self.raw["ref"], "acceptance_ref": self.ordinary["ref"]})
        self.persist(indexed)
        before = (self.root / STATE_REF).read_bytes()
        for invalid in cases:
            with self.subTest(indexed_invalid=invalid):
                with self.assertRaises(CheckError):
                    correction.uncorrectable(self.root, self.state(), invalid)
                self.assertEqual((self.root / STATE_REF).read_bytes(), before)
                self.assertEqual((self.root / self.raw["ref"]).read_bytes(), self.original_bytes)


@unittest.skipUnless(default_live_enabled(), "S correction requires active v6")
class SDormantParentDecisionTests(unittest.TestCase):
    """Review remediation 1 (CR-002): decisions on a completed claimed parent, driven through the real
    isolated-S lifecycle capture. Nothing is patched except the fixture S writer switch."""
    LIMITS = {"max_root_rounds": 2, "root_checkpoint": 1}

    def classification(self, fx, request_id, subject):
        proofs = {name: fx.save(f"{subject}-{name}.json", {"subject": subject, "name": name})
                  for name in ("support", "delta", "rule_region", "before_check", "after_check")}
        data = {"rule_code": "format.defect", "subject_kind": "artifact", "subject_id": subject,
                "diagnosis": "format defect of " + subject, "relation": "independent", "parent_root_ids": [],
                **{name: proofs[name] for name in ("delta", "rule_region", "before_check", "after_check")}}
        return fx.decision(request_id, "classification", data, [proofs["support"]])[0]

    def test_rr1_vp002_cr002_dormant_parent_decision_keeps_claim_and_next_child_charges_once(self):
        from knowledge_core import closed
        from knowledge_correction_lineage import root_id, read_chain
        from knowledge_stage_evidence import validate_tester_delivery
        from check_knowledge_targets import CheckError
        fx = SLifecycle(self, "s_pre_close_pre_implement_testing", self.LIMITS)
        k0 = fx.knowledge()
        parent_active, parent_claim = k0["outstanding_boundary"], k0["dispatch_claim"]
        parent = correction.pointer(fx.root, fx.workflow, parent_active)
        did = parent["dispatch_id"]
        token = fx.state()["execution"]["dispatch_return"]["cycle_token"]
        self.assertEqual(closed(fx.root, fx.workflow, k0), [])  # no closed record: the owner can only be the parent

        # The retained report carries a format-only defect: flow row instead of the canonical block row.
        report_path = fx.root / (fx.folder + "pre-test-report.md")
        defect = re.sub(r"(?m)^(\s+)- artifact_id: (\S+)\n\s+requirement_or_case_ids: (\[[^\n]*\])\n\s+observation: (\S+)",
                        r"\1- {artifact_id: \2, requirement_or_case_ids: \3, observation: \4}", report_path.read_text("utf-8")).encode()
        self.assertNotEqual(defect, report_path.read_bytes())
        report_path.write_bytes(defect)
        with self.assertRaises(CheckError):
            validate_tester_delivery(fx.root, fx.state(), defect)

        def parent_held():
            k = fx.knowledge()
            self.assertEqual((k["outstanding_boundary"], k["dispatch_claim"]), (parent_active, parent_claim))
            self.assertEqual(fx.state()["execution"]["dispatch_return"]["cycle_token"], token)
            self.assertEqual(k.get("results", []), k0.get("results", []))
            self.assertNotIn("correction_boundary", k)

        # Control: a claimed parent without any settled child is live work, not a dormant parent.
        fx.refused("record-correction-decision", {"decision": self.classification(fx, "cls-early", "ART-A")},
                   code="correction_held")
        child1 = fx.child(roots=(), expect="correction_failed")  # format child leaves the defect: settled failed
        parent_held()
        before_decision = fx.state_bytes()
        self.assertEqual(fx.fresh_verify(), {"ok": True})

        # Control: the parent's native terminal missing makes it uncertain (held), restored byte-exactly after.
        terminal = fx.root / lifecycle_ref(fx.workflow, parent_active, "terminal")
        terminal_bytes = terminal.read_bytes()
        terminal.unlink()
        try:
            fx.refused("record-correction-decision", {"decision": self.classification(fx, "cls-uncertain", "ART-A")},
                       code="correction_held")
        finally:
            terminal.write_bytes(terminal_bytes)
        self.assertEqual(fx.state_bytes(), before_decision)

        # Control: a decision naming another dispatch or a stale head is refused as stale, nothing appended.
        decision_ref = self.classification(fx, "cls-1", "ART-A")
        payload = fx.pointer_of(decision_ref["ref"])
        raw = json.loads((fx.root / decision_ref["ref"]).read_text("utf-8"))
        self.assertEqual(raw["dispatch_id"], did)            # frame binds the claimed dormant parent
        self.assertEqual((raw["slot_id"], raw["role"]), (parent["slot_id"], parent["role"]))
        for label, change in (("wrong_parent", {"dispatch_id": "unrelated-dispatch"}),
                              ("stale_head", {"prior_head": {"ref": fx.folder + "x.json", "sha256": "1" * 64}})):
            stale = fx.save(f"cls-{label}.json", {**raw, **change, "request_id": "cls-" + label})
            fx.refused("record-correction-decision", {"decision": stale}, code="correction_frontier_stale")

        # Valid classification against the dormant parent advances only the head; claim and boundary stay.
        outcome = fx.publish("record-correction-decision", {"decision": decision_ref})
        self.assertEqual(outcome["outcome"], "correction_decision_recorded")
        k1 = fx.knowledge()
        self.assertNotEqual(k1["correction_head"], k0.get("correction_head"))
        parent_held()
        self.assertEqual(k1["correction_lineage"], {did: [{"index": 1, "boundary": child1.ref,
                                                           "resolution": child1.resolution_ref}]})
        events, _ = read_chain(fx.root, fx.workflow, k1)
        self.assertEqual([(e["kind"], e["parent_dispatch_id"], e["dispatch_id"]) for e in events],
                         [("classification", did, did)])
        rid = root_id("format.defect", "artifact", "ART-A")
        policy, view = fx.projection()
        self.assertEqual((view["open_roots"], view["workflow_spend"], view["slot_spend"][parent["slot_id"]]["corrections"]),
                         ([rid], 1, 1))

        # Targeted child uses the new head and charges the root once; the checkpoint then asks.
        live = fx.child(roots=(rid,), settle=False, status="started")
        self.assertEqual(live.boundary["correction_head"], k1["correction_head"])
        before_live = fx.state_bytes()
        fx.refused("record-correction-decision", {"decision": self.classification(fx, "cls-live", "ART-B")}, code="correction_held")
        self.assertEqual(fx.state_bytes(), before_live)
        fx.finish_child(live, expect="correction_failed")
        parent_held()
        policy, view = fx.projection()
        self.assertEqual((view["root_spend"][rid], view["workflow_spend"], view["stop_reasons"]), (1, 2, ["root_checkpoint"]))
        before_deny = fx.state_bytes()
        with self.assertRaises(CheckError) as denied:
            fx.child(roots=(rid,), settle=False)
        self.assertEqual(denied.exception.code, "correction_decision_required")
        self.assertEqual(fx.state_bytes(), before_deny)

        # Exact continuation on the dormant parent (verbatim approval); then the next child proceeds.
        from knowledge_correction_lineage import DECISION_CONTRACT
        continuation = {"window_id": view["window_id"], "checkpoint_root_ids": [rid]}
        frame = fx.frame("cont-1")
        self.assertEqual(frame["stop_reasons"], ["root_checkpoint"])
        body = {"contract": DECISION_CONTRACT, **frame, "kind": "continuation", "approval": None,
                "evidence": [], "data": continuation}
        from advisor_reconciliation_runtime import APPROVAL_CONTRACT
        from check_knowledge_targets import canonical_digest
        approval = fx.save("cont-approval.json", {"contract": APPROVAL_CONTRACT, "workflow_id": fx.workflow,
            "request_id": "cont-1", "confirmed": True, "user_text": "Yes, continue the checkpointed root.",
            "subject_digest": canonical_digest({k: v for k, v in body.items() if k != "approval"})})
        continuation_ref = fx.save("cont-1.json", {**body, "approval": approval})
        fx.refused("record-correction-decision", {"decision": fx.save("cont-unapproved.json", {**body, "request_id": "cont-1"})},
                   code="correction_approval_invalid")
        head_before = fx.knowledge()["correction_head"]
        self.assertEqual(fx.publish("record-correction-decision", {"decision": continuation_ref})["outcome"],
                         "correction_decision_recorded")
        k2 = fx.knowledge()
        self.assertNotEqual(k2["correction_head"], head_before)
        parent_held()
        self.assertEqual(fx.projection()[1]["stop_reasons"], [])
        third = fx.child(roots=(rid,), expect="correction_failed")
        self.assertEqual(third.boundary["correction_head"], k2["correction_head"])
        parent_held()
        policy, view = fx.projection()
        self.assertEqual((view["root_spend"][rid], view["workflow_spend"],
                          view["slot_spend"][parent["slot_id"]]["corrections"], view["stop_reasons"]),
                         (2, 3, 3, ["root_exhausted"]))
        self.assertEqual(fx.fresh_verify(), {"ok": True})

        # Exhausted dormant parent: the exact grant is accepted against that parent, then admits one more child.
        k3 = fx.knowledge()
        rows = [{"scope": "root", "id": rid, "key": "max_root_rounds", "old": 2, "increment": 1, "new": 3}]
        grant_ref, receipt = fx.grant("grant-1", rows)
        self.assertEqual(receipt["dispatch_id"], did)
        self.assertEqual(receipt["stop_reasons"], ["root_exhausted"])
        self.assertEqual(fx.publish("extend-retry-budget", {"extension": grant_ref})["outcome"], "retry_budget_extended")
        k4 = fx.knowledge()
        self.assertEqual(k4["retry_extensions"], [grant_ref])
        parent_held()
        before = fx.state_bytes()
        self.assertEqual(fx.publish("extend-retry-budget", {"extension": grant_ref})["outcome"], "retry_budget_already_extended")
        self.assertEqual(fx.state_bytes(), before)
        fourth = fx.child(roots=(rid,), expect="correction_failed")
        self.assertEqual(fourth.boundary["correction_head"], k4["correction_head"])
        policy, view = fx.projection()
        self.assertEqual((view["root_spend"][rid], view["workflow_spend"], view["stop_reasons"]), (3, 4, ["root_exhausted"]))
        self.assertEqual(fx.fresh_verify(), {"ok": True})
        self.assertEqual(len(closed(fx.root, fx.workflow, fx.knowledge())), 0)
        parent_held()


if __name__ == "__main__":
    unittest.main()
