"""Focused harness schedule/admission publication regressions.
The upstream approved intent, reconciled history and provenance checks are
stubbed; real prepare/arm, slot calculation, Git evidence, refusal observation,
topology, decision verification and CAS publication are exercised.
"""
import argparse
import copy
import json
import re
import shutil
import unittest
from unittest.mock import patch
from pathlib import Path

from harness_evidence_fixture import (NativeEvidenceFixture, PREFIX, STATE_REF, WORKFLOW,
                                      SCRIPTS, MODEL)
from workflow_definition import default_live_enabled
from check_knowledge_targets import CheckError, canonical_digest, digest_bytes
from knowledge_core import logical_slot, pointer
from knowledge_stage_evidence import artifact_pointer, tester_inputs, validate_tester_delivery
from tester_stage import ENVELOPE_NAME, PLAN_SLOT, TOKEN_PREFIX
from knowledge_bootstrap import canonical_bytes
from knowledge_recovery import admission_refusal, verify_admission_refusal
from knowledge_transition import build_decision


def publish_update(root, state_ref, expected, operation, request):
    from knowledge_operations import _scaffold_authority
    from knowledge_activation import publish_update as _impl
    with _scaffold_authority(Path(root).resolve()):
        return _impl(root, state_ref, expected, operation, request)


def publish(root, ref, expected, request, **kwargs):
    from knowledge_operations import _scaffold_authority
    from knowledge_transition import publish as _impl
    with _scaffold_authority(Path(root).resolve()):
        return _impl(root, ref, expected, request, **kwargs)
from runtime_state_publication import state_lock, lock_path
from check_result_contract import build_report
from test_check_result_contract import DATA_REL, build_dispatch, build_result, build_evidence
import knowledge_core as core
import knowledge_worktree as worktree


@unittest.skipUnless(default_live_enabled(), "Harness admission requires active v6")
class HarnessAdmissionTests(NativeEvidenceFixture):
    def setUp(self):
        super().setUp()
        model = ".agents/orchestration/wf_feature_development/state-model.md"
        (self.root / model).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(SCRIPTS.parents[1] / model, self.root / model)
        git_dir = Path((self.root / ".git").read_text().strip().removeprefix("gitdir: ")).resolve()
        common_dir = (git_dir / (git_dir / "commondir").read_text().strip()).resolve()
        identity = self.save(PREFIX + "core-worktree-identity.json",
                             {"worktree": str(self.root.resolve()), "git_dir": str(git_dir), "common_dir": str(common_dir)})
        self.save(".agents/orchestration/runtime/.knowledge-core-worktree-occupant.json",
                  {"workflow_id": WORKFLOW, "identity": identity})
        self.intent = {"approval_ref": "fixture-approval", "planned_paths": [],
                       "staging_schedule": {"writer_dispatch_id": "W", "before_writer_dispatch_ids": ["P"]}}
        self.intent_ref = self.store("fixture-intent", self.intent)
        self.records = []
        self.preflight = {"outcome": "passed"}
        k = {"mode": "knowledge-v2", "adoption_ref": "workflow-definition:6/default-knowledge-v2",
             "contract_profile": "knowledge-core/harness-v1", "worktree_identity": identity,
             "intent": self.intent_ref, "plan_check": self.store("fixture-plan-check", {}),
             "boundary_history": [], "results": []}
        state = {"workflow_id": WORKFLOW, "workflow_name": "wf_feature_development",
            "workflow_definition_version": 6, "current_state": "TESTING", "active_agent": "tester",
            "status": "running", "history": [{"sequence": 1, "from_state": "IMPLEMENTATION", "to_state": "TESTING"}],
            "approval": {"required": False, "status": "approved", "approved_scope": ["src.py"],
                         "approved_verification_scope": []},
            "testing": {"cycle": 1, "max_cycles": 3, "source_state": "IMPLEMENTATION",
                        "pre_implementation": {"status": "not_started"}},
            "execution": {"project_knowledge": k, "blocker": None},
            "artifacts": {"verification_plan": self.store("fixture-verification-plan", {})["ref"]},
            "metadata": {"raw_context": {"agent_outputs": []}}}
        self.open_tester(state)
        self.persist(state)
        def context(root, value):
            return value["execution"]["project_knowledge"], self.intent, WORKFLOW
        def dispatch_identity(root, workflow, state, request, **kwargs):
            value = pointer(root, workflow, request["dispatch"])
            return value, value["agent"], "approved_verification"
        self.provenance_ref = None
        def check_live(root, value, intent):
            return self.provenance_ref
        for target, side in (("knowledge_core.context", context), ("knowledge_transition.context", context),
                ("knowledge_core.dispatch_identity", dispatch_identity),
                ("knowledge_core.closed", lambda *a, **kw: self.records),
                ("knowledge_core.reconcile", lambda *a, **kw: self.preflight),
                ("knowledge_provenance.check_live", check_live),
                ("knowledge_activation.candidate", lambda root, value: (value["execution"]["project_knowledge"], WORKFLOW)),
                ("knowledge_transition.validate", lambda *a, **kw: None)):
            mocked = patch(target, side_effect=side)
            mocked.start()
            self.addCleanup(mocked.stop)

    def knowledge(self, state=None):
        return (state if state is not None else self.state())["execution"]["project_knowledge"]

    def record(self, did, outcome, *, phase=None, role=None, digest=None, current_slot=True):
        state = self.state()
        boundary = {"dispatch_id": did, "state": phase or state["current_state"],
            "role": role or state["active_agent"], "intent_digest": digest or self.intent_ref["sha256"],
            "slot_id": logical_slot(state, self.intent_ref["sha256"]) if current_slot else "writer-slot"}
        if self.provenance_ref is not None:
            boundary.update(intent_provenance=self.provenance_ref,
                            approval_snapshot=copy.deepcopy(state["approval"]))
        resolution = {"outcome": outcome}
        if outcome in ("accepted", "failed"):
            # This fixture stubs closed(), so represent an already validated
            # ordinary settlement with all required pointer fields.
            for field in ("return", "acceptance", "receipt", "claim"):
                resolution[field] = self.store("fixture-" + field, {"dispatch_id": did, "field": field})
        boundary_ref = self.store("fixture-closed-boundary", boundary)
        self.records.append((boundary, resolution))
        self.knowledge(state)["boundary_history"].append(self.store("fixture-closed-resolution",
            {**resolution, "boundary": boundary_ref}))
        self.persist(state)

    def request(self, did):
        state = self.state()
        return {"dispatch": self.dispatch(did, role=state["active_agent"], phase=state["current_state"]),
                "allowed_paths": []}

    def prepare(self, did):
        return core.prepare(self.root, self.state(), self.request(did))

    def assert_code(self, code, fn, *args, **kwargs):
        with self.assertRaises(CheckError) as caught:
            fn(*args, **kwargs)
        self.assertEqual(caught.exception.code, code, str(caught.exception))

    def open_tester(self, state):
        phase = state["current_state"]
        token = TOKEN_PREFIX[phase] + "-fixture"
        now = "2026-12-18T00:00:00Z"
        source_key = "source_snapshot_ref" if phase == "PRE_IMPLEMENT_TESTING" else "source_change_ref"
        source = self.store("fixture-tester-source", {})
        plan_body = {source_key: source["ref"],
                     "verification_plan_ref": state["artifacts"]["verification_plan"]}
        if phase == "PRE_IMPLEMENT_TESTING":
            plan_body.update(obligations=[], zero_obligation_rationale="Schedule admission fixture has no PRE checks")
        plan = self.store("fixture-tester-plan", plan_body)
        state["artifacts"][PLAN_SLOT[phase]] = plan["ref"]
        state["execution"]["stage_clock"] = {
            "state": phase, "dispatched_at": now, "returned_at": None,
            "slo_minutes": 15, "slo_scope_reason": "fixture", "checked_at": None,
            "elapsed_minutes": None, "status": "within_slo", "escalations": []}
        state["execution"]["dispatch_return"] = {
            "cycle_token": token, "handle": "fixture", "wait_started_at": now,
            "status": "waiting", "triage": [],
            "plan": artifact_pointer(self.root, state, PLAN_SLOT[phase]),
            "inputs": tester_inputs(self.root, state)}
        self.save(PREFIX + ENVELOPE_NAME, {
            "workflow_id": WORKFLOW, "workflow_name": state["workflow_name"],
            "current_state": phase, "agent": "tester", "cycle_token": token,
            "handle": "fixture", "artifacts": state["artifacts"]})

    def change_phase(self, phase, role):
        state = self.state()
        state.update(current_state=phase, active_agent=role)
        state["history"] = [{"sequence": 1, "from_state": "PLAN_REVIEW", "to_state": phase}]
        if role == "tester":
            self.open_tester(state)
        self.persist(state)

    def stage_publish(self, request, *, update=False):
        return publish(self.root, STATE_REF, digest_bytes((self.root / STATE_REF).read_bytes()), request, update=update)

    def record_blocker(self):
        candidate = self.state()
        candidate["execution"]["blocker"] = {"resume_target": candidate["current_state"], "reason": "fixture refusal"}
        self.stage_publish({"candidate": self.store("fixture-blocker-candidate", candidate)}, update=True)

    def decision(self, event, target, evidence, **extra):
        decision = build_decision(self.root, self.state(), event, target,
            {"rationale": "fixture guard evaluation", "evidence": evidence, **extra})
        return {"event": event, "target": target, "decision": self.store("fixture-decision", decision)}

    def test_vp001_post_retry_keeps_slot_and_cycle_and_arms(self):
        self.record("W", "accepted", phase="IMPLEMENTATION", role="implementer", current_slot=False)
        self.record("T1", "failed")
        state = self.state()
        state["history"] += [{"sequence": 2, "from_state": "TESTING", "to_state": "BLOCKED"},
                             {"sequence": 3, "from_state": "BLOCKED", "to_state": "TESTING"}]
        self.persist(state)
        request = self.request("T2")
        proposal = core.prepare(self.root, self.state(), request)
        boundary = proposal["boundary"]
        self.assertEqual(boundary["attempt"], 2)
        self.assertEqual(boundary["slot_id"], self.records[-1][0]["slot_id"])
        self.assertIsNone(boundary["staging_slot"])
        for key in ("baseline", "preflight"):
            request[key] = self.store("fixture-" + key, proposal[key])
        request["boundary"] = self.store("fixture-boundary", {**boundary, "baseline": request["baseline"],
                                                              "preflight": request["preflight"]})
        from test_runtime_state_publication import submit_request
        response = submit_request(self.root, WORKFLOW,
                                  digest_bytes((self.root / STATE_REF).read_bytes()),
                                  f"{WORKFLOW}:retry-arm", "arm", request)
        self.assertEqual(response["status"], "committed")
        result = response["result"]
        self.assertEqual(result["outcome"], "armed")
        self.assertEqual(self.knowledge()["outstanding_boundary"], request["boundary"])
        self.assertEqual(self.state()["testing"]["cycle"], 1)
        self.assertEqual(self.state()["execution"]["dispatch_return"]["cycle_token"], "test-fixture")

    def test_v22_retry_schedule_guard_live_historical_parity(self):
        self.record("W", "accepted", phase="IMPLEMENTATION", role="implementer", current_slot=False)
        self.record("T1", "failed")
        boundary = self.prepare("T2")["boundary"]
        k = self.knowledge()
        schedule = self.intent["staging_schedule"]
        for historical in (False, True):
            core.check_dispatch_schedule(k, schedule, boundary, self.records, self.records[-1:], historical=historical)
            with self.assertRaises(CheckError) as caught:
                core.check_dispatch_schedule(k, schedule, boundary, list(reversed(self.records)),
                                             self.records[-1:], historical=historical)
            self.assertEqual(caught.exception.code, "retry_not_eligible")
            with self.assertRaises(CheckError) as caught:
                core.check_retry_predecessor(k, {**boundary, "attempt": True}, self.records[-1:], historical=historical)
            self.assertEqual(caught.exception.code, "retry_predecessor_invalid")

    def test_v23_claim_rechecks_armed_retry_allocation(self):
        self.record("W", "accepted", phase="IMPLEMENTATION", role="implementer", current_slot=False)
        self.record("T1", "failed")
        request = self.request("T2")
        proposal = core.prepare(self.root, self.state(), request)
        boundary = proposal["boundary"]
        for field in ("baseline", "preflight"):
            request[field] = self.store("fixture-" + field, proposal[field])
            boundary[field] = request[field]
        request["boundary"] = self.store("fixture-armed-retry", boundary)
        publish_update(self.root, STATE_REF, digest_bytes((self.root / STATE_REF).read_bytes()), "arm", request)
        state = self.state()
        claim = {"contract": core.CLAIM, "workflow_id": WORKFLOW, "boundary": request["boundary"],
                 "dispatch_id": boundary["dispatch_id"], "intent_digest": boundary["intent_digest"]}
        claim_request = {"boundary": request["boundary"], "claim": self.store("fixture-retry-claim", claim)}
        before = (self.root / STATE_REF).read_bytes()
        self.assertEqual(core.claim_dispatch(self.root, state, claim_request)["outcome"], "claimed")
        changed = copy.deepcopy(state)
        changed["history"] += [{"sequence": 2, "from_state": "TESTING", "to_state": "BLOCKED"},
                               {"sequence": 3, "from_state": "BLOCKED", "to_state": "TESTING"}]
        with self.assertRaisesRegex(CheckError, "current logical slot"):
            core.claim_dispatch(self.root, changed, claim_request)
        self.records.reverse()
        try:
            self.assert_code("retry_not_eligible", core.claim_dispatch, self.root, state, claim_request)
        finally:
            self.records.reverse()
        self.assertEqual((self.root / STATE_REF).read_bytes(), before)
        self.assertIsNone(self.knowledge().get("dispatch_claim"))

    def test_vp002_bound_and_unprofiled_retry_refusal(self):
        self.record("W", "accepted", phase="IMPLEMENTATION", role="implementer", current_slot=False)
        self.record("T1", "failed")
        state = self.state()
        unprofiled = copy.deepcopy(state)
        self.knowledge(unprofiled).pop("contract_profile")
        self.knowledge(unprofiled).pop("worktree_identity")
        self.assert_code("retry_not_eligible", core.prepare, self.root, unprofiled, self.request("T2"))
        self.record("T2", "failed")
        before = (self.root / STATE_REF).read_bytes()
        self.assert_code("slot_attempts_exhausted", self.prepare, "T3")
        self.assertEqual((self.root / STATE_REF).read_bytes(), before)
        self.assertIsNone(self.knowledge().get("outstanding_boundary"))

    def test_vp003_pre_order_and_writer_retry(self):
        self.change_phase("PRE_IMPLEMENT_TESTING", "tester")
        self.record("P", "failed")
        self.assert_code("retry_not_eligible", self.prepare, "P2")
        self.record("W", "accepted", phase="IMPLEMENTATION", role="implementer", current_slot=False)
        # Earlier reserved ID P has already been used; use a distinct reserved P2.
        self.intent["staging_schedule"]["before_writer_dispatch_ids"].append("P2")
        self.assert_code("earlier_after_writer_deadline", self.prepare, "P2")
        self.change_phase("IMPLEMENTATION", "implementer")
        self.record("W1", "failed")
        self.assert_code("retry_not_eligible", self.prepare, "W2")

    def test_vp029_predecessor_writer_and_intent_constraints(self):
        self.record("T1", "failed")
        self.assert_code("retry_not_eligible", self.prepare, "T2")
        self.records.insert(0, ({"dispatch_id": "W", "slot_id": "writer-slot",
                                "intent_digest": self.intent_ref["sha256"], "role": "implementer",
                                "state": "IMPLEMENTATION"}, {"outcome": "failed"}))
        self.assert_code("retry_not_eligible", self.prepare, "T2")
        self.records[0][1]["outcome"] = "accepted"
        writer = self.records[0][0]
        for key, bad in (("intent_digest", "c"*64), ("role", "tester"), ("state", "REMEDIATION")):
            with self.subTest(writer_field=key):
                original = writer[key]
                writer[key] = bad
                self.assert_code("retry_not_eligible", self.prepare, "T2")
                writer[key] = original
        predecessor, resolution = self.records[-1]
        for key, bad in (("role", "implementer"), ("intent_digest", "c"*64), ("outcome", "accepted")):
            with self.subTest(key=key):
                value = resolution if key == "outcome" else predecessor
                original = value[key]
                value[key] = bad
                self.assert_code("retry_predecessor_invalid", self.prepare, "T2")
                value[key] = original
        self.assertEqual(self.prepare("T2")["boundary"]["attempt"], 2)

    def test_vp001_recovery_resolution_cannot_authorize_unreserved_post_retry(self):
        self.record("W", "accepted", phase="IMPLEMENTATION", role="implementer", current_slot=False)
        self.record("T1", "failed")
        predecessor = self.records[-1][1]
        original = copy.deepcopy(predecessor)
        before = (self.root / STATE_REF).read_bytes()
        for outcome in ("not_started", "interrupted", "uncorrectable_return"):
            with self.subTest(outcome=outcome):
                predecessor.update(outcome=outcome)
                self.assert_code("retry_not_eligible", self.prepare, "T2")
        predecessor.update(original)
        for field in ("return", "acceptance", "receipt", "claim"):
            with self.subTest(missing=field):
                predecessor.pop(field)
                self.assert_code("retry_not_eligible", self.prepare, "T2")
                predecessor.update(original)
        predecessor["return_disposition"] = "rejected"
        self.assert_code("retry_not_eligible", self.prepare, "T2")
        predecessor.pop("return_disposition")
        self.assertEqual(self.prepare("T2")["boundary"]["attempt"], 2)
        self.assertEqual((self.root / STATE_REF).read_bytes(), before)

    def test_vp007_missing_pending_schedule_blocks_pre_before_arm(self):
        self.change_phase("PRE_IMPLEMENT_TESTING", "tester")
        self.preflight = {"outcome": "ready", "pending": [{"code": "target_doc_pending"}]}
        self.intent["staging_schedule"] = None
        self.assert_code("pending_schedule_missing", self.prepare, "P")
        self.intent["staging_schedule"] = {"writer_dispatch_id": "W", "before_writer_dispatch_ids": ["P"]}
        self.assertEqual(self.prepare("P")["boundary"]["staging_slot"], "P")
        self.assert_code("pending_schedule_missing", self.prepare, "unreserved-P")
        self.preflight = {"outcome": "ready", "pending": []}
        self.assertIsNone(self.prepare("unreserved-P")["boundary"]["staging_slot"])

    def test_kgf_scheduled_pending_refused_for_every_profile_before_baseline(self):
        """VP-007: the universal scheduled pending guard precedes baseline capture."""
        self.change_phase("PRE_IMPLEMENT_TESTING", "tester")
        self.preflight = {"outcome": "ready", "pending": [{"code": "target_doc_pending"}]}
        profiled = self.state()
        unprofiled = copy.deepcopy(profiled)
        self.knowledge(unprofiled).pop("contract_profile")
        self.knowledge(unprofiled).pop("worktree_identity")
        request = self.request("unreserved-P")
        request["boundary"] = self.store("fixture-placeholder-boundary", {})
        request["baseline"] = self.store("fixture-placeholder-baseline", {})
        request["preflight"] = self.store("fixture-placeholder-preflight", {})
        from knowledge_operations import OperationError
        from test_runtime_state_publication import submit_request
        for label, candidate in (("profiled", profiled), ("unprofiled", unprofiled)):
            with self.subTest(profile=label):
                self.persist(candidate)
                before = (self.root / STATE_REF).read_bytes()
                with patch("knowledge_core.capture_v2_baseline") as capture:
                    self.assert_code("pending_schedule_missing", core.prepare,
                                     self.root, candidate, request)
                    capture.assert_not_called()
                try:
                    submit_request(self.root, WORKFLOW, digest_bytes(before),
                                   f"{WORKFLOW}:pending-refusal-{label}", "arm", request)
                except OperationError as exc:
                    self.assertEqual(exc.code, "pending_schedule_missing", str(exc))
                except Exception as exc:
                    self.fail(f"arm raised {type(exc).__name__} instead of pending_schedule_missing: {exc}")
                else:
                    self.fail("arm did not refuse the unscheduled pending retry")
                self.assertEqual((self.root / STATE_REF).read_bytes(), before)
                self.assertIsNone(self.knowledge(candidate).get("outstanding_boundary"))

    def test_kgf_amended_schedule_prepares_added_pre_retry(self):
        """VP-008: a verified amendment admits and settles the added PRE ID.

        Real amendment publication, prepare, arm, claim and commit are exercised,
        and the real amended-schedule pending decision is asserted. The receipt
        content itself remains supplied by this class fixture's reconcile stub.
        """
        from knowledge_staging_schedule import APPROVAL, CONTRACT
        self.change_phase("PRE_IMPLEMENT_TESTING", "tester")
        self.preflight = {"outcome": "pending",
                          "pending": [{"code": "target_doc_pending"}],
                          "findings": [], "transition_authorized": False}
        state = self.state()
        knowledge = self.knowledge(state)
        original_schedule = copy.deepcopy(self.intent["staging_schedule"])
        self.intent.update(contract="knowledge-intent/v2", workflow_id=WORKFLOW)
        amended = {"writer_dispatch_id": original_schedule["writer_dispatch_id"],
                   "before_writer_dispatch_ids": [
                       *original_schedule["before_writer_dispatch_ids"], "P2"]}
        intent = self.store("fixture-intent-amended", self.intent)
        bind_revision = "b" * 64
        provenance = self.store("fixture-provenance-amended", {
            "intent": intent,
            "authorization": {
                "operation_id": f"{WORKFLOW}:bind-{bind_revision}",
                "revision": bind_revision,
            },
        })
        before = (self.root / STATE_REF).read_bytes()
        full_dispatch = build_dispatch(workflow_id=WORKFLOW, dispatch_id="P2",
            current_state="PRE_IMPLEMENT_TESTING", agent="tester", variant="tester.pre",
            allowed_events=["baseline_ready", "pre_testing_blocked"],
            mutation_boundary={"ownership": "test_only", "write_intent": "test_artifacts",
                               "baseline_required": True})
        full_dispatch["agent_config"].update(model=MODEL, repository_root=str(self.root))
        self.assert_code("pending_schedule_missing", self.prepare, "P2")
        self.assertEqual((self.root / STATE_REF).read_bytes(), before)
        knowledge["intent"] = intent
        knowledge["intent_provenance"] = [provenance]
        knowledge.pop("staging_amendments", None)
        self.persist(state)
        self.provenance_ref = provenance
        revision = digest_bytes((self.root / STATE_REF).read_bytes())
        body = {"contract": CONTRACT, "workflow_id": WORKFLOW, "intent": intent,
                "prior_schedule_digest": canonical_digest(original_schedule),
                "new_schedule": amended, "previous_amendment": None,
                "after_boundary_count": 0,
                "boundary_prefix_digest": canonical_digest([]),
                "entry_sequence": len(state.get("history", [])),
                "history_digest": canonical_digest(state.get("history", [])),
                "intent_provenance": provenance,
                "authorization": {
                    "operation_id": f"{WORKFLOW}:amend-staging-schedule-{revision}",
                    "revision": revision,
                },
                "reason": "fixture approved amendment"}
        approval = self.store("fixture-amendment-approval",
                              {"contract": APPROVAL, "confirmed": True,
                               "approval_ref": "user-approval:fixture-amendment",
                               "amendment": body})
        amendment = self.store("fixture-amendment", {**body, "approval": approval})
        published = publish_update(
            self.root, STATE_REF, digest_bytes((self.root / STATE_REF).read_bytes()),
            "amend-staging-schedule", {"amendment": amendment})
        self.assertEqual(published["outcome"], "staging_schedule_amended")
        self.assertEqual(published["publication_status"], "committed")
        self.assertEqual(self.knowledge()["staging_amendments"], [amendment])
        self.assertEqual((self.root / intent["ref"]).read_bytes(),
                         canonical_bytes(self.intent))
        # The adapter fixture needs the real result-contract registry/schemas
        # to produce and verify the ordinary PRE acceptance below.
        shutil.copytree(SCRIPTS.parents[1] / DATA_REL, self.root / DATA_REL,
                        dirs_exist_ok=True)
        dispatch_ref = self.store("fixture-amended-dispatch", full_dispatch)
        request = {"dispatch": dispatch_ref, "allowed_paths": []}
        proposal = core.prepare(self.root, self.state(), request)
        self.assertEqual(proposal["boundary"]["staging_slot"], "P2")
        for field in ("baseline", "preflight"):
            request[field] = self.store("fixture-amended-" + field, proposal[field])
        boundary = dict(proposal["boundary"])
        boundary["baseline"] = request["baseline"]
        boundary["preflight"] = request["preflight"]
        request["boundary"] = self.store("fixture-amended-boundary", boundary)
        result = publish_update(self.root, STATE_REF,
                                digest_bytes((self.root / STATE_REF).read_bytes()), "arm", request)
        self.assertEqual(result["outcome"], "armed")
        self.assertEqual(self.knowledge()["outstanding_boundary"], request["boundary"])
        self.assertEqual(self.intent["staging_schedule"], original_schedule)
        self.assertEqual(self.state()["approval"], state["approval"])

        claim = self.claim_pointer(request["boundary"], boundary)
        claim_request = {"boundary": request["boundary"], "claim": claim}
        claimed = publish_update(self.root, STATE_REF,
                                 digest_bytes((self.root / STATE_REF).read_bytes()),
                                 "claim", claim_request)
        self.assertEqual(claimed["outcome"], "claimed")
        state = self.state()
        token = state["execution"]["dispatch_return"]["cycle_token"]
        plan = pointer(self.root, WORKFLOW, state["execution"]["dispatch_return"]["plan"])
        manifest_ref = self.store("fixture-amended-pre-manifest", {
            "workflow_id": WORKFLOW, "verification_plan_ref": plan["verification_plan_ref"],
            "source_snapshot_ref": plan["source_snapshot_ref"], "entries": [],
            "zero_obligation_rationale": plan["zero_obligation_rationale"]})
        report_ref = self.save(PREFIX + "pre-test-report.md", (
            "```yaml\npre_test_report:\n"
            f"  status: ready\n  cycle_token: {token}\n"
            f"  pre_test_execution_plan_ref: {state['artifacts']['pre_test_execution_plan']}\n"
            f"  source_snapshot_ref: {plan['source_snapshot_ref']}\n"
            f"  manifest_ref: {manifest_ref['ref']}\n"
            "  observations: []\n  blockers: []\n```\n").encode("utf-8"))
        state["artifacts"]["pre_test_report"] = report_ref["ref"]
        state["artifacts"]["base_spec_test_manifest"] = manifest_ref["ref"]
        state["execution"]["stage_clock"]["returned_at"] = "2026-12-18T00:01:00Z"
        state["execution"]["dispatch_return"].update(last_verdict="delivered", delivered_report=report_ref)
        state["execution"]["dispatch_return"]["delivery_dependencies"] = validate_tester_delivery(
            self.root, state, (self.root / report_ref["ref"]).read_bytes())
        self.persist(state)
        returned = build_result(self.root, dispatch_id="P2", agent="tester",
            executor_agent="tester", variant="tester.pre", workflow_id=WORKFLOW,
            current_state="PRE_IMPLEMENT_TESTING", proposed_event="baseline_ready",
            changed_paths=[], gaps=[],
            context_preflight={"status": "complete", "repository_root": str(self.root),
                "runtime": "omp", "resolved_model": MODEL,
                "authoritative_gate": ".codex/AGENTS.md",
                "bootstrap_gate_path": "not_injected",
                "bootstrap_gate_sha256": "not_injected",
                "role_instruction": ".agents/agent_instructions/tester.md",
                "nested_instruction_paths": [], "skills_loaded": []},
            result={"pre_test_report": {"status": "ready", "cycle_token": token,
                "report_ref": report_ref["ref"],
                "manifest_ref": manifest_ref["ref"]}})
        return_ref = self.store("fixture-amended-return", returned)
        ordinary = self.store("fixture-amended-ordinary", build_evidence(
            dispatch_id="P2", baseline_ref=request["baseline"]["ref"],
            actual_changed_paths=[], out_of_scope_paths=[]))
        session = self.chain(request["boundary"], boundary, claim)
        observation = self.capture(request["boundary"], session)
        code, report, _ = build_report(argparse.Namespace(
            dispatch=dispatch_ref["ref"], result=return_ref["ref"],
            boundary_evidence=ordinary["ref"],
            context_observation=observation["ref"]), self.root)
        self.assertEqual(code, 0, report)
        acceptance = self.store("fixture-amended-acceptance", report)
        state = self.state()
        state["metadata"]["raw_context"]["agent_outputs"].append({
            "result_contract": "result-contract/v1", "dispatch_id": "P2",
            "agent": "tester", "variant": "tester.pre",
            "result_ref": return_ref["ref"], "acceptance_ref": acceptance["ref"]})
        self.persist(state)
        resolution_request = {"return": return_ref, "ordinary_evidence": ordinary,
                              "acceptance": acceptance,
                              "context_observation": observation}
        reconciliations = []
        def record_reconcile(root, workflow, k, intent, phase, *, boundary=None,
                             pending=False, review=None, state=None):
            # The existing class fixture still supplies the receipt; this spy
            # proves the real _resolve schedule decides pending for P2.
            reconciliations.append({"phase": phase, "pending": pending,
                                    "dispatch_id": (boundary or {}).get("dispatch_id")})
            return copy.deepcopy(self.preflight)
        with patch("knowledge_core.reconcile", side_effect=record_reconcile):
            proposed = core.resolve(self.root, self.state(), resolution_request)
            self.assertEqual(proposed["receipt"]["outcome"], "pending")
            self.assertEqual(proposed["receipt"]["pending"],
                             [{"code": "target_doc_pending"}])
            resolution_request["receipt"] = self.store("fixture-amended-receipt",
                                                       proposed["receipt"])
            resolution = {**proposed["resolution"],
                          "receipt": resolution_request["receipt"]}
            resolution_request["resolution"] = self.store("fixture-amended-resolution",
                                                          resolution)
            committed = publish_update(self.root, STATE_REF,
                digest_bytes((self.root / STATE_REF).read_bytes()), "commit",
                resolution_request)
        result_reconciliations = [row for row in reconciliations
                                  if row["phase"] == "result"]
        self.assertEqual(len(result_reconciliations), 2)
        self.assertTrue(all(row["pending"] for row in result_reconciliations))
        self.assertTrue(all(row["dispatch_id"] == "P2"
                            for row in result_reconciliations))
        self.assertEqual(committed["outcome"], "resolved")
        self.assertTrue(committed["ordinary_success"])
        persisted = self.state()["execution"]["project_knowledge"]
        self.assertIsNone(persisted.get("outstanding_boundary"))
        self.assertNotIn("dispatch_claim", persisted)
        self.assertEqual(len(persisted["boundary_history"]), 1)
        self.assertEqual(len(persisted["results"]), 1)
        receipt = json.loads((self.root / persisted["results"][0]["evidence"]["ref"]
                              ).read_text(encoding="utf-8"))
        self.assertEqual(receipt["outcome"], "pending")
        self.assertEqual(receipt["pending"], [{"code": "target_doc_pending"}])
        resolution = json.loads((self.root / persisted["boundary_history"][0]["ref"]
                                 ).read_text(encoding="utf-8"))
        self.assertEqual(resolution["dispatch_id"], "P2")
        self.assertEqual(resolution["outcome"], "accepted")
        self.assertEqual(resolution["receipt"], persisted["results"][0]["evidence"])
        self.assertEqual(persisted["intent"], intent)
        self.assertEqual(persisted["staging_amendments"], [amendment])
        self.assertEqual(self.intent["staging_schedule"], original_schedule)
        self.assertEqual(self.state()["approval"], state["approval"])

    def test_kgf_arm_mismatch_reports_only_sorted_top_level_keys(self):
        """VP-014: the arm refusal names keys, never values."""
        proposal = self.prepare("P")
        request = self.request("P")
        for name in ("baseline", "preflight"):
            request[name] = self.store("fixture-" + name, proposal[name])
        candidate = dict(proposal["boundary"], baseline=request["baseline"],
                         preflight=request["preflight"])
        tampered = copy.deepcopy(candidate)
        tampered.pop("state")
        tampered["zzz_sentinel"] = "SENTINEL-VALUE"
        tampered["baseline"] = {**tampered["baseline"], "sentinel": "SENTINEL-VALUE"}
        request["boundary"] = self.store("fixture-tampered-boundary", tampered)
        before = (self.root / STATE_REF).read_bytes()
        with self.assertRaises(CheckError) as caught:
            core.arm(self.root, self.state(), request)
        message = str(caught.exception)
        keys = ("baseline", "state", "zzz_sentinel")
        for key in keys:
            self.assertIn(key, message)
        positions = [message.index(key) for key in keys]
        self.assertEqual(positions, sorted(positions))
        self.assertNotIn("SENTINEL-VALUE", message)
        self.assertEqual((self.root / STATE_REF).read_bytes(), before)
        self.assertIsNone(self.knowledge().get("outstanding_boundary"))

    def test_vp004_refusal_after_open_can_publish_blocked_and_resume_without_charging(self):
        self.record("W", "accepted", phase="IMPLEMENTATION", role="implementer", current_slot=False)
        self.record("T1", "failed")
        self.record("T2", "failed")
        self.record_blocker()
        request = self.request("T3")
        before = self.state()
        proposal = admission_refusal(self.root, before, request)
        self.assertEqual(proposal["code"], "slot_attempts_exhausted")
        ref = self.store("admission-refusal", proposal)
        transition = self.decision("testing_blocked", "BLOCKED", [ref], admission_refusal=ref)
        self.assertEqual(self.stage_publish(transition)["current_state"], "BLOCKED")
        self.assertEqual(self.knowledge()["boundary_history"], self.knowledge(before)["boundary_history"])
        self.assertEqual(self.state()["testing"]["cycle"], before["testing"]["cycle"])
        self.assertIsNone(self.knowledge().get("outstanding_boundary"))
        resume = self.decision("resume_testing", "TESTING", [ref])
        self.assertEqual(self.stage_publish(resume)["current_state"], "TESTING")
        self.assert_code("slot_attempts_exhausted", self.prepare, "T3")

    def test_vp005_pending_pre_refusal_publishes_blocked(self):
        self.change_phase("PRE_IMPLEMENT_TESTING", "tester")
        self.intent["staging_schedule"] = None
        self.preflight = {"outcome": "ready", "pending": [{"code": "target_doc_pending"}]}
        self.record_blocker()
        request = self.request("P")
        before = self.state()
        proposal = admission_refusal(self.root, before, request)
        self.assertEqual(proposal["code"], "pending_schedule_missing")
        ref = self.store("admission-refusal", proposal)
        transition = self.decision("pre_testing_blocked", "BLOCKED", [ref], admission_refusal=ref)
        self.assertEqual(self.stage_publish(transition)["current_state"], "BLOCKED")
        self.assertEqual(self.state()["testing"]["pre_implementation"]["status"], "blocked")
        self.assertEqual(self.knowledge()["boundary_history"], [])

    def test_vp006_uncertainty_precedes_deterministic_refusal_and_own_lock_is_excluded(self):
        self.record("T1", "failed")
        self.record("T2", "failed")
        request = self.request("T3")
        before = (self.root / STATE_REF).read_bytes()
        state = self.state()
        proposal = admission_refusal(self.root, state, request)
        ref = self.store("admission-refusal", proposal)
        # An exact own transition lock and proposal are excluded from observation.
        with state_lock(self.root / STATE_REF, digest_bytes(before), operation="transition-publish") as guard:
            own = lock_path(self.root / STATE_REF).read_bytes()
            self.assertEqual(verify_admission_refusal(self.root, state, ref, {}, own_lock=own, guard=guard), proposal)
            self.assert_code("core_admission_uncertain", verify_admission_refusal, self.root, state, ref, {},
                             own_lock=own, guard="foreign")
        for contract in ("knowledge-core-native-admission/v1", "knowledge-core-claim-rejection/v1",
                         "knowledge-core-admission-refusal/v1"):
            with self.subTest(contract=contract):
                uncertain = self.store("fixture-uncertain", {"contract": contract, "dispatch_id": "T3"})
                self.assert_code("core_admission_uncertain", verify_admission_refusal, self.root, state, ref, {})
                (self.root / uncertain["ref"]).unlink()
        (self.root / "src.py").write_text("new bytes\n", encoding="utf-8")
        self.assert_code("core_admission_uncertain", verify_admission_refusal, self.root, state, ref, {})
        self.assertEqual((self.root / STATE_REF).read_bytes(), before)

    def test_shared_checkout_admission_refusal_ignores_legacy_checkout_bytes(self):
        self.record("T1", "failed")
        self.record("T2", "failed")
        request = self.request("T3")
        state = self.state()
        before = (self.root / STATE_REF).read_bytes()
        for raw in (None, b"{", b'{"workflow_id":"foreign"}\n'):
            with self.subTest(raw=raw):
                for name in (worktree.OCCUPANT, worktree.REF):
                    path = self.root / name
                    if raw is None:
                        path.unlink(missing_ok=True)
                    else:
                        path.write_bytes(raw)
                ref = None
                try:
                    proposal = admission_refusal(self.root, state, request)
                    ref = self.store("admission-refusal", proposal)
                    verify_admission_refusal(self.root, state, ref, {})
                except CheckError as exc:
                    self.fail("legacy checkout bytes vetoed workflow admission evidence: " + str(exc))
                finally:
                    if ref is not None:
                        (self.root / ref["ref"]).unlink()
                self.assertEqual((self.root / STATE_REF).read_bytes(), before)
                for name in (worktree.OCCUPANT, worktree.REF):
                    path = self.root / name
                    self.assertEqual(path.read_bytes() if path.exists() else None, raw)

    def test_vp006_state_and_evidence_uncertainty_matrix(self):
        # Every subcase starts from the same refused state; use real evidence
        # bytes and the real observation reader, not mocked certainty.
        self.record("T1", "failed")
        self.record("T2", "failed")
        request = self.request("T3")
        state = self.state()
        before = (self.root / STATE_REF).read_bytes()
        proposal = admission_refusal(self.root, state, request)
        ref = self.store("admission-refusal", proposal)
        for field in ("outstanding_boundary", "dispatch_claim", "expected_review"):
            with self.subTest(field=field):
                altered = copy.deepcopy(state)
                self.knowledge(altered)[field] = request["dispatch"]
                self.assert_code("core_admission_uncertain", verify_admission_refusal,
                                 self.root, altered, ref, {})
        for contract in ("knowledge-core-native-start/v1", "knowledge-core-native-terminal/v1",
                         "knowledge-core-native-veto/v1", "knowledge-core-lifecycle-rejection/v1",
                         "knowledge-core-publication-rejection/v1", None):
            with self.subTest(contract=contract):
                evidence = self.store("fixture-uncertain", {"contract": contract,
                    "boundary": request["dispatch"], "dispatch_id": "T3"})
                try:
                    self.assert_code("core_admission_uncertain", verify_admission_refusal,
                                     self.root, state, ref, {})
                finally:
                    (self.root / evidence["ref"]).unlink()
        for relative, raw in ((PREFIX + "orphan-arm.json", b"{}"),
                              (PREFIX + "core-parent-live.json", b"{}"),
                              (PREFIX + "T3-unparseable.json", b"{bad")):
            with self.subTest(relative=relative):
                path = self.root / relative
                path.write_bytes(raw)
                try:
                    self.assert_code("core_admission_uncertain", verify_admission_refusal,
                                     self.root, state, ref, {})
                finally:
                    path.unlink()
        for stage in ("CODE_REVIEW", "REMEDIATION"):
            with self.subTest(stage=stage):
                altered = {**state, "current_state": stage}
                with self.assertRaisesRegex(CheckError, "harness mutating stage"):
                    verify_admission_refusal(self.root, altered, ref, {})
        altered = copy.deepcopy(state)
        self.knowledge(altered).pop("contract_profile")
        # Default v6 now has narrow pending-refusal authority, but an altered
        # in-memory profile cannot reinterpret a persisted harness record.
        self.assert_code("core_admission_uncertain",verify_admission_refusal,
                         self.root,altered,ref,{})
        self.records.clear()
        with self.assertRaisesRegex(CheckError, "not reproducible"):
            verify_admission_refusal(self.root, state, ref, {})
        self.assertEqual((self.root / STATE_REF).read_bytes(), before)

    def test_vp006_stale_and_altered_publication_lock_not_excluded(self):
        self.record("T1", "failed")
        self.record("T2", "failed")
        request = self.request("T3")
        state = self.state()
        before = (self.root / STATE_REF).read_bytes()
        proposal = admission_refusal(self.root, state, request)
        ref = self.store("admission-refusal", proposal)
        target = lock_path(self.root / STATE_REF)
        import json
        with state_lock(self.root / STATE_REF, digest_bytes(before), operation="transition-publish") as guard:
            original = target.read_bytes()
            for key, value in (("expected_state_sha256", "0"*64),
                               ("state_name", "foreign.json"), ("operation", "arm")):
                with self.subTest(key=key):
                    changed = json.loads(original)
                    changed[key] = value
                    altered = json.dumps(changed).encode()
                    target.write_bytes(altered)
                    try:
                        self.assert_code("core_admission_uncertain", verify_admission_refusal,
                                         self.root, state, ref, {}, own_lock=altered, guard=guard)
                        self.assert_code("core_admission_uncertain", verify_admission_refusal,
                                         self.root, state, ref, {}, own_lock=original, guard=guard)
                    finally:
                        target.write_bytes(original)
        self.assertEqual((self.root / STATE_REF).read_bytes(), before)

    def test_vp006_wrong_transition_and_mixed_recovery_cannot_publish(self):
        self.record("T1", "failed")
        self.record("T2", "failed")
        self.record_blocker()
        request = self.request("T3")
        state = self.state()
        ref = self.store("admission-refusal", admission_refusal(self.root, state, request))
        before = (self.root / STATE_REF).read_bytes()
        for decision in (self.decision("tests_passed", "CODE_REVIEW", [ref], admission_refusal=ref),
                         self.decision("testing_blocked", "BLOCKED", [ref],
                                       admission_refusal=ref, recovery_resolution=ref)):
            with self.assertRaises(CheckError):
                self.stage_publish(decision)
            self.assertEqual((self.root / STATE_REF).read_bytes(), before)

    def test_vp006_publication_refuses_changed_evidence_and_retains_state(self):
        # Focused CAS fixture: upstream context/history validation is stubbed,
        # but evidence observation, state lock and transition publish are real.
        import json
        import knowledge_transition
        self.record("T1", "failed")
        self.record("T2", "failed")
        self.record_blocker()
        before=(self.root / STATE_REF).read_bytes()
        state=self.state()
        request=self.request("T3")
        proposal=admission_refusal(self.root,state,request)
        obs=self.store("admission-observation",{"contract":"knowledge-core-admission-observation/v1",
                                                 "observation":proposal["observation"]})
        proposal["observation_pointer"]=obs
        ref=self.store("admission-refusal",proposal)
        decision=self.decision("testing_blocked","BLOCKED",[ref],admission_refusal=ref)
        evidence_dir=self.root/PREFIX
        stable={p.name for p in evidence_dir.iterdir()}
        def cleanup():
            # Only delete disposable test-created diagnostic files. Assert
            # runtime bytes first so failed publications cannot be hidden.
            self.assertEqual((self.root / STATE_REF).read_bytes(),before)
            for p in evidence_dir.iterdir():
                if p.name not in stable:
                    p.unlink()
        for contract in ("knowledge-core-native-admission/v1","knowledge-core-native-start/v1",
                         "knowledge-core-native-terminal/v1","knowledge-core-native-veto/v1",
                         "knowledge-core-claim-rejection/v1","knowledge-core-lifecycle-rejection/v1",
                         "knowledge-core-publication-rejection/v1","knowledge-core-admission-refusal/v1"):
            with self.subTest(contract=contract):
                self.store("fixture-new-evidence",{"contract":contract,"dispatch_id":"T3"})
                try:
                    self.assert_code("core_admission_uncertain",self.stage_publish,decision)
                finally:
                    cleanup()
        for path in ("orphan-arm.json","core-parent-live.json","core-delegated-writer-live.json","T3-unparseable.json"):
            with self.subTest(marker=path):
                (evidence_dir/path).write_bytes(b"{bad")
                try:
                    # The public transition's parent-idle guard precedes the
                    # observation reader for these two live markers.
                    if path in ("core-parent-live.json","core-delegated-writer-live.json"):
                        with self.assertRaisesRegex(CheckError,"parent/delegated writer lifecycle still live"):
                            self.stage_publish(decision)
                    else:
                        self.assert_code("core_admission_uncertain",self.stage_publish,decision)
                finally:
                    cleanup()
        # Change the held lock after the publisher captured its bytes. The
        # observer must refuse, not exclude it by the operation name alone.
        original=knowledge_transition.proposal
        def alter_lock(root,value,req,*,audit=None):
            target=lock_path(root/STATE_REF)
            raw=target.read_bytes()
            changed=json.loads(raw)
            changed["guard_token"]="foreign"
            target.write_bytes(json.dumps(changed).encode())
            try:
                return original(root,value,req,audit=audit)
            finally:
                target.write_bytes(raw)
        with patch.object(knowledge_transition,"proposal",side_effect=alter_lock):
            self.assert_code("core_admission_uncertain",self.stage_publish,decision)
        cleanup()
        # External lock excludes publication altogether.
        with state_lock(self.root/STATE_REF,digest_bytes(before),operation="arm"):
            with self.assertRaises(FileExistsError):
                self.stage_publish(decision)
        cleanup()
        # Concurrent publication invalidates the proposal's source-state CAS.
        changed=copy.deepcopy(state)
        self.knowledge(changed)["outstanding_boundary"]=request["dispatch"]
        self.persist(changed)
        changed_bytes=(self.root/STATE_REF).read_bytes()
        with self.assertRaises(CheckError):
            publish(self.root,STATE_REF,digest_bytes(before),decision)
        self.assertEqual((self.root/STATE_REF).read_bytes(),changed_bytes)
        # Reproduce the outstanding-work refusal against the new state too.
        with self.assertRaisesRegex(CheckError,"outstanding core work"):
            self.stage_publish(decision)
        self.assertEqual((self.root/STATE_REF).read_bytes(),changed_bytes)
        self.persist(state)
        cleanup()
        self.assertEqual(self.stage_publish(decision)["current_state"],"BLOCKED")

    def test_vp015_harness_protected_index_refusal_preserves_state(self):
        state = self.state()
        self.knowledge(state)["outstanding_boundary"] = self.store("fixture-boundary", {"dispatch_id": "T1"})
        self.persist(state)
        before = (self.root / STATE_REF).read_bytes()
        with self.assertRaisesRegex(CheckError, "Protected indexing requires pinned"):
            publish_update(self.root, STATE_REF, digest_bytes(before), "index-result", {})
        self.assertEqual((self.root / STATE_REF).read_bytes(), before)

if __name__ == "__main__":
    unittest.main()
