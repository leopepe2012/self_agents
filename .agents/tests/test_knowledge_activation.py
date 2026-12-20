"""B04 candidate integration: CAS and plan gate negative fixtures."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import knowledge_activation as activation
from check_knowledge_targets import CheckError, canonical_digest, digest_bytes
from knowledge_bootstrap import canonical_bytes


from knowledge_retry_policy import reservation, replay, empty_counts


def publish_update(root, state_ref, expected, operation, request):
    from knowledge_operations import _scaffold_authority
    with _scaffold_authority(Path(root).resolve()):
        return activation.publish_update(root, state_ref, expected, operation, request)


class SRetryEligibilityTests(unittest.TestCase):
    def boundary(self, records, did, *, slot="s", role="tester", revisions=None):
        view = replay(self.policy, records, revision_count=revisions)
        counts = view["slots"].get(slot, empty_counts())
        previous = next((r for b, r in reversed(records) if b["slot_id"] == slot), None)
        b = {"workflow_id": "w", "slot_id": slot, "dispatch_id": did, "role": role,
             "state": "TESTING", "intent_digest": "b"*64, "attempt": counts["dispatches"]+1}
        b["retry_reservation"] = reservation(self.policy, counts, view["workflow_recovery"], b, previous)
        return b

    def resolution(self, b, outcome="failed", disposition="accepted", **extra):
        return {"dispatch_id": b["dispatch_id"], "outcome": outcome,
                "return_disposition": disposition, **extra}

    def test_slice3_post_retry_requires_prior_writer_and_genuine_failed_return(self):
        from knowledge_core import s_post_retry_eligible

        identity = {"contract_profile": "knowledge-core/flex-v2"}
        intent = "b" * 64
        writer = {"dispatch_id": "writer", "intent_digest": intent,
                  "role": "implementer", "state": "IMPLEMENTATION"}
        tester = {"dispatch_id": "tester", "intent_digest": intent,
                  "role": "tester", "state": "TESTING"}
        failed = {"outcome": "failed", "return_disposition": "accepted",
                  "return": "return", "acceptance": "acceptance",
                  "receipt": "receipt", "claim": "claim"}
        records = [(writer, {"outcome": "accepted"}), (tester, failed)]
        def eligible(history, prior):
            return s_post_retry_eligible(identity, 3, "tester", "TESTING",
                                         intent, "writer", history, prior)

        self.assertTrue(eligible(records, [(tester, failed)]))
        self.assertFalse(eligible(records[1:], [(tester, failed)]))
        for field in ("return", "acceptance", "receipt", "claim"):
            incomplete = dict(failed)
            incomplete.pop(field)
            self.assertFalse(eligible([(writer, records[0][1]), (tester, incomplete)],
                                      [(tester, incomplete)]))
        rejected = {**failed, "return_disposition": "rejected"}
        self.assertFalse(eligible([(writer, records[0][1]), (tester, rejected)],
                                  [(tester, rejected)]))
        self.assertFalse(eligible([(tester, failed), records[0]], [(tester, failed)]))

    def test_slice3_independent_root_requires_independent_evidence(self):
        """VP-002: identical causality evidence cannot establish a second independent root."""
        from check_knowledge_targets import canonical_digest
        from knowledge_correction_lineage import event_digest, fold_events, root_id
        from knowledge_retry_policy import s_pin

        defaults = {
            "max_root_rounds": 5, "root_checkpoint": 3,
            "max_no_progress_rounds": 2, "min_open_roots": 2,
            "max_recovery_dispatches_per_workflow": 15,
            "max_delivery_corrections": 5, "max_task_retries": 1,
            "max_infrastructure_retries": 2, "max_no_start_recoveries": 1,
            "max_execution_attempts": 7, "max_dispatches_per_slot": 10,
        }
        policy = s_pin("w", "wf_quick_update", {"ref": "policy.json", "sha256": "a" * 64},
                       defaults=defaults)
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        evidence_root = Path(temporary.name)
        def store(name, value):
            raw = canonical_bytes(value)
            (evidence_root / name).write_bytes(raw)
            return {"ref": name, "sha256": digest_bytes(raw)}
        def resolve(pointer):
            raw = (evidence_root / pointer["ref"]).read_bytes()
            self.assertEqual(digest_bytes(raw), pointer["sha256"])
            return json.loads(raw)
        proof = store("evidence.json", {"diagnosis": "same failure", "region": "same"})
        events = []
        for index, subject in enumerate(("first", "second"), 1):
            previous = event_digest(events[-1]) if events else None
            frame = {
                "workflow_id": "w", "request_id": f"request-{index}",
                "policy_digest": canonical_digest(policy),
                "prior_head": {"ref": "previous.json", "sha256": previous} if previous else None,
                "after": 0, "history_digest": canonical_digest([]), "state": "TESTING",
                "stage_entry": 0, "intent_digest": "b" * 64, "slot_id": "s",
                "role": "tester", "dispatch_id": "d", "root_ids":
                    [root_id("test.failure", "obligation", "first")] if events else [],
                "stop_reasons": [],
            }
            payload = {
                "contract": "knowledge-core-correction-decision/v1", **frame,
                "kind": "classification", "approval": None, "evidence": [proof],
                "data": {"rule_code": "test.failure", "subject_kind": "obligation",
                         "subject_id": subject, "diagnosis": "same failure",
                         "relation": "independent", "parent_root_ids": [],
                         "delta": proof, "rule_region": proof,
                         "before_check": proof, "after_check": proof},
            }
            pointer = store(f"decision-{index}.json", payload)
            events.append({
                "contract": "knowledge-core-correction-event/v1", **frame,
                "sequence": index, "previous_digest": previous, "event_id": f"event-{index}",
                "parent_dispatch_id": None, "kind": "classification",
                "payload": pointer, "payload_digest": canonical_digest(payload), "evidence": [proof],
            })
        with self.assertRaises(CheckError):
            fold_events(policy, events, resolve)

    def test_slice3_sixth_rejected_correction_reports_slot_exhaustion_not_ordinal_refusal(self):
        """VP-003: five charged rejected corrections fit one S slot; the sixth is a slot stop, not an ordinal refusal."""
        from knowledge_correction_lineage import project
        from knowledge_retry_policy import s_pin, s_slot_capacity

        defaults = {
            "max_root_rounds": 5, "root_checkpoint": 3,
            "max_no_progress_rounds": 2, "min_open_roots": 2,
            "max_recovery_dispatches_per_workflow": 15,
            "max_delivery_corrections": 5, "max_task_retries": 1,
            "max_infrastructure_retries": 2, "max_no_start_recoveries": 1,
            "max_execution_attempts": 7, "max_dispatches_per_slot": 10,
        }
        self.policy = s_pin("w", "wf_quick_update", {"ref": "policy.json", "sha256": "a" * 64},
                            defaults=defaults)
        records = []
        # Initial assignment, then five charged corrections, each really rejected.
        for number in range(6):
            b = self.boundary(records, f"d{number}")
            self.assertEqual(b["attempt"], number + 1)
            self.assertEqual(b["retry_reservation"]["category"], "initial" if number == 0 else "correction")
            records.append((b, self.resolution(b, "failed", "rejected")))
        view = replay(self.policy, records)
        self.assertEqual(view["slots"]["s"]["corrections"], 5)
        self.assertEqual(view["slots"]["s"]["dispatches"], 6)
        projection = project(self.policy, records, [])
        proposal = {"slot_id": "s", "role": "tester", "category": "correction"}
        capacity = s_slot_capacity(self.policy, proposal, projection)
        self.assertEqual(capacity["stops"], ["slot_exhausted"])
        self.assertEqual(capacity["remaining"]["max_delivery_corrections"], -1)
        # The sixth correction still has a dispatch ordinal and execution headroom; only the
        # correction vector asks.
        self.assertGreaterEqual(capacity["remaining"]["max_dispatches_per_slot"], 0)
        self.assertGreaterEqual(capacity["remaining"]["max_execution_attempts"], 0)


class ActivationTests(unittest.TestCase):
    def kgf_accept(self, description, fn, *args, **kwargs):
        """Run approved accepting behavior; an unexpected refusal is a failed assertion."""
        try:
            return fn(*args, **kwargs)
        except CheckError as exc:
            self.fail(f"{description} was refused: {exc}")

    def test_harness_profile_reader_preserves_raw_identity(self):
        from workflow_definition import core_contract_profile
        try:
            profile = core_contract_profile({"contract_profile": "knowledge-core/harness-v1"})
        except ValueError as error:
            self.fail(f"harness profile reader rejected enrolled state: {error}")
        self.assertEqual(profile, "knowledge-core/harness-v1")

    def test_unknown_profile_is_rejected_by_the_python_reader(self):
        from workflow_definition import core_contract_profile
        with self.assertRaises(ValueError):
            core_contract_profile({"contract_profile": "knowledge-core/unknown-v1"})

    def test_retired_profile_pins_are_unsupported_explicit_profiles_for_every_reader(self):
        """Each retired identity is refused exactly like an arbitrary unknown, before any profile-specific field check."""
        import workflow_definition as wd
        for profile in ("knowledge-core/b1-v1", "knowledge-core/b2-v1", "knowledge-core/b3-v1",
                        "knowledge-core/b4-v1", "knowledge-core/flex-v1", "knowledge-core/unknown-v1"):
            for reader in (wd.core_contract_profile, wd.s_profile, wd.harness_profile, wd.plan_check_contract,
                           wd.profile_history_required, wd.require_profile_writer):
                with self.subTest(retired_profile=profile, reader=reader.__name__):
                    with self.assertRaisesRegex(ValueError, "Unsupported explicit core contract profile"):
                        reader({"contract_profile": profile})

    def test_vp017_failure_file_refs_are_exact(self):
        from knowledge_stage_evidence import verify_final_report
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "source.md").write_text("fixture source", encoding="utf-8")
            (root / "evidence.log").write_text("fixture failure", encoding="utf-8")
            state = {"artifacts":{"verification_plan":"verification.md", "test_execution_plan":"plan.json"},
                     "testing":{"source_state":"IMPLEMENTATION"}}
            plan = {"source_change_ref":"source.md", "selected_cases":{"required":["VP1"]}}
            report = {"status":"failed", "verification_plan_ref":"verification.md", "test_execution_plan_ref":"plan.json",
                      "source_change_ref":"source.md", "testing_source_state":"IMPLEMENTATION",
                      "case_results":[{"case_id":"VP1", "result":"failed", "evidence_mode":"executed", "evidence_refs":["evidence.log"]}],
                      "failures":[{"case_id":"VP1", "classification":"production_code", "probable_cause":"assertion failed"}],
                      "conclusion":{"result":"failed", "blocking_failures":["VP1"]}}
            for ref in ("evidence.log:12", "evidence.log\r", "missing.log"):
                with self.subTest(ref=ref):
                    report["failures"][0]["file_refs"] = [ref]
                    with self.assertRaisesRegex(CheckError, r"test_report\.failures\[0\]\.file_refs\[0\]"):
                        verify_final_report(root, state, plan, report, require_success=False)
            report["failures"][0]["file_refs"] = ["evidence.log"]
            self.assertEqual(verify_final_report(root, state, plan, report, require_success=False), {"production_code"})

    def test_b2_final_delivery_outcomes_and_partial_observations(self):
        from knowledge_stage_evidence import verify_final_report
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"source.md").write_text("fixture source",encoding="utf-8")
            (root/"evidence.log").write_text("fixture failure",encoding="utf-8")
            state={"artifacts":{"verification_plan":"verification.md","test_execution_plan":"plan.json"},
                   "testing":{"source_state":"IMPLEMENTATION"}}
            plan={"source_change_ref":"source.md","selected_cases":{"required":["VP1","VP2"]}}
            report={"status":"failed","verification_plan_ref":"verification.md",
                    "test_execution_plan_ref":"plan.json","source_change_ref":"source.md",
                    "testing_source_state":"IMPLEMENTATION",
                    "case_results":[{"case_id":"VP1","result":"failed","evidence_mode":"executed",
                                     "evidence_refs":["evidence.log"]}],
                    "failures":[{"case_id":"VP1","classification":"production_code","probable_cause":"assertion failed"}],
                    "conclusion":{"result":"failed","blocking_failures":["VP1"]}}
            self.assertEqual(verify_final_report(root,state,plan,report,require_success=False),{"production_code"})
            with self.assertRaises(CheckError):
                verify_final_report(root,state,plan,report)
            blocked={**report,"status":"blocked","case_results":[],
                     "failures":[{"classification":"environment_or_tooling","probable_cause":"runner unavailable"}],
                     "conclusion":{"result":"blocked","blocking_failures":["runner unavailable"]}}
            self.assertEqual(verify_final_report(root,state,plan,blocked,require_success=False),{"environment_or_tooling"})
            second={**report["case_results"][0],"case_id":"VP2"}
            with self.assertRaisesRegex(CheckError,"Failed cases lack classified diagnostics: VP2"):
                verify_final_report(root,state,plan,{**report,"case_results":[*report["case_results"],second]},require_success=False)
            with self.assertRaisesRegex(CheckError,"Failed cases lack classified diagnostics: VP1"):
                verify_final_report(root,state,plan,{**report,"failures":blocked["failures"]},require_success=False)
            both={**report,"case_results":[*report["case_results"],second],
                  "failures":[*report["failures"],{"case_id":"VP2","classification":"unknown","probable_cause":"unclassified assertion"}]}
            self.assertEqual(verify_final_report(root,state,plan,both,require_success=False),{"production_code","unknown"})
            for invalid in (
                {**blocked,"failures":[]},
                {**report,"failures":[{"case_id":"VP3","classification":"production_code","probable_cause":"unknown case"}]},
                {**report,"case_results":[{**report["case_results"][0],"result":"passed"}]},
                {**report,"case_results":[{**report["case_results"][0],"evidence_mode":"reused"}]},
                {**report,"status":"passed","conclusion":{"result":"passed","blocking_failures":[]}},
            ):
                with self.subTest(invalid=invalid), self.assertRaises(CheckError):
                    verify_final_report(root,state,plan,invalid,require_success=False)

    def test_tester_mixed_classification_requires_conservative_block(self):
        from knowledge_stage_evidence import tester_allowed_events
        for phase,blocked,examples in (
            ("TESTING","testing_blocked",[
                ({"production_code"},{"production_failure"}),
                ({"test_artifact"},{"test_artifact_failure"}),
                ({"production_code","unknown"},{"testing_blocked"}),
                ({"test_artifact","environment_or_tooling"},{"testing_blocked"}),
                ({"production_code","test_artifact"},{"testing_blocked"}),
                ({"verification_plan_gap","unknown"},{"testing_blocked"})]),
            ("PRE_IMPLEMENT_TESTING","pre_testing_blocked",[
                ({"test_artifact"},{"test_artifact_failure"}),
                ({"verification_plan_gap"},{"spec_or_scope_change_required"}),
                ({"test_artifact","verification_plan_gap"},{"pre_testing_blocked"}),
                ({"verification_plan_gap","unknown"},{"pre_testing_blocked"})])):
            for classes,expected in examples:
                with self.subTest(phase=phase,classes=classes):
                    self.assertEqual(tester_allowed_events(phase,"failed",classes),expected)
            self.assertEqual(tester_allowed_events(phase,"failed",set()),set())
            self.assertEqual(tester_allowed_events(phase,"failed",{"foreign"}),set())
            self.assertEqual(tester_allowed_events(phase,"ready" if phase.startswith("PRE") else "passed",{"unknown"}),set())

    def test_b2_pre_blocked_delivery_without_fabricated_manifest(self):
        from knowledge_stage_evidence import verify_pre_report
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"source.json").write_text("{}",encoding="utf-8")
            state={"artifacts":{"verification_plan":"verification.md","pre_test_execution_plan":"pre-plan.json",
                                "base_spec_test_manifest":None}}
            plan={"verification_plan_ref":"verification.md","source_snapshot_ref":"source.json"}
            raw=b"\x60\x60\x60yaml\npre_test_report:\n  status: blocked\n  cycle_token: token\n  pre_test_execution_plan_ref: pre-plan.json\n  manifest_ref: null\n  source_snapshot_ref: source.json\n  observations: []\n  blockers:\n    - classification: environment_or_tooling\n      detail: runner unavailable\n\x60\x60\x60\n"
            result={"cycle_token":"token","manifest_ref":None}
            self.assertEqual(verify_pre_report(root,state,plan,raw,result,require_success=False),{"environment_or_tooling"})
            with self.assertRaises(CheckError):
                verify_pre_report(root,state,plan,raw,result)
            with self.assertRaises(CheckError):
                verify_pre_report(root,state,plan,raw.replace(b"environment_or_tooling",b"production_code"),result,require_success=False)
            with self.assertRaises(CheckError):
                verify_pre_report(root,state,plan,raw,{**result,"cycle_token":"stale"},require_success=False)

    def test_preparation_parser_uses_prospective_scope_and_reports_independent_errors(self):
        from knowledge_stage_evidence import parse_preparation_declaration
        raw=b"""\x60\x60\x60yaml
preparation_targets:
  - surface_id: s1
    path: src/a.py
    kind: method
    signature: public method
    task_ids: [T1]
    obligation_ids: [O1]
\x60\x60\x60
"""
        self.assertEqual(list(parse_preparation_declaration(raw,["src/a.py"])),["s1"])
        bad=raw.replace(b"kind: method",b"kind: invalid").replace(b"signature: public method",b"signature: >-")
        with self.assertRaises(CheckError) as caught:
            parse_preparation_declaration(bad,["src/b.py"])
        for message in ("outside checked scope","invalid preparation target kind","signature"):
            self.assertIn(message,str(caught.exception))

    def test_explicit_unknown_profile_is_not_legacy(self):
        from workflow_definition import core_contract_profile, HARNESS_CONTRACT_PROFILE, plan_check_contract, profile_history_required
        self.assertIsNone(core_contract_profile({}))
        self.assertEqual(plan_check_contract({}),"knowledge-plan-check/v2")
        pinned={"contract_profile":HARNESS_CONTRACT_PROFILE}
        self.assertEqual(plan_check_contract(pinned),"knowledge-plan-check/v2")
        self.assertEqual(plan_check_contract({"contract_profile":"knowledge-core/flex-v2"}),"knowledge-plan-check/v2")
        for value in (None,"unknown"):
            with self.assertRaisesRegex(ValueError,"Unsupported explicit"):
                core_contract_profile({"contract_profile":value})

    def test_publication_observation_does_not_attribute_concurrent_change(self):
        from knowledge_request_validation import publication_observation
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            path=root/"state.json"
            path.write_bytes(b"before")
            before=digest_bytes(b"before")
            self.assertFalse(publication_observation(root,"state.json",before)["state_mutated"])
            path.write_bytes(b"after")
            observed=publication_observation(root,"state.json",before)
            self.assertIsNone(observed["state_mutated"])
            self.assertTrue(observed["state_bytes_changed"])
            self.assertTrue(publication_observation(root,"state.json",before,
                            confirmed_sha=digest_bytes(b"after"))["state_mutated"])

    def test_reconciliation_cannot_cover_unaccounted_new_target(self):
        from knowledge_stage_evidence import verify_preparation_accounting
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"report.md").write_text("Reconciliation evidence",encoding="utf-8")
            manifest={"reconciliation_report_ref":{"path":"report.md","fragment":"cleanup"}}
            with self.assertRaisesRegex(CheckError,"New preparation target"):
                verify_preparation_accounting(root,{"new":{"path":"src/a.py"}},manifest,[],profiled=True)
            target={"path":"src/a.py","disposition":"cleanup","report_ref":"report.md"}
            verify_preparation_accounting(root,{"old":target},manifest,[],profiled=True)
            with self.assertRaisesRegex(CheckError,"report differs"):
                verify_preparation_accounting(root,{"old":{**target,"report_ref":"other.md"}},manifest,[],profiled=True)
            with self.assertRaisesRegex(CheckError,"fragment differs"):
                verify_preparation_accounting(root,{"old":{**target,"report_fragment":"other"}},manifest,[],profiled=True)

    def test_request_builder_does_not_create_evidence(self):
        from knowledge_request_validation import build_request
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            state={"workflow_id":"w"}
            ptr={"ref":"existing","sha256":"a"*64}
            result=build_request(root,state,"activation-plan",{"fields":{"scope_check":ptr}})
            self.assertEqual(result,{"request":{"scope_check":ptr},"request_complete":True})
            self.assertEqual(list(root.iterdir()),[])
            with self.assertRaises(CheckError):
                build_request(root,state,"activation-plan",{"fields":{},"evidence_refs":{}})
            with self.assertRaises(CheckError):
                build_request(root,state,"activation-plan",{"decision_fields":{}})

    def test_request_validation_is_typed(self):
        from knowledge_request_validation import validate_request
        with self.assertRaises(CheckError) as misplaced:
            validate_request("transition-publish",{"target":"TESTING","completion":None})
        self.assertEqual(misplaced.exception.path,"$.completion")
        self.assertEqual(misplaced.exception.code,"request_field_invalid")
        with self.assertRaises(CheckError) as caught:
            validate_request("activation-plan",{})
        self.assertEqual(caught.exception.code,"request_field_required")
        self.assertEqual(caught.exception.path,"$.scope_check")

    def test_activation_entrypoints_own_request_shape(self):
        for operation, fn, field in (
                ("activation-plan", activation.plan_check, "scope_check"),
                ("activation-intent", activation.bind_checked, "plan_check")):
            with self.subTest(operation=operation), patch.object(activation, "candidate") as candidate:
                with self.assertRaises(CheckError) as caught:
                    fn(Path("."), {}, {})
                self.assertEqual(caught.exception.code, "request_field_required")
                self.assertEqual(caught.exception.path, "$."+field)
                self.assertEqual(caught.exception.request_operation, operation)
                candidate.assert_not_called()

    def test_kgf_amendment_request_shape_and_cli_surface(self):
        """VP-008: amend-staging-schedule is an exact request and a real CLI operation."""
        from knowledge_request_validation import validate_request
        pointer = {"ref": ".agents/orchestration/runtime/w-evidence/amendment.json", "sha256": "a" * 64}
        script = Path(__file__).resolve().parents[1] / "scripts" / "knowledge_runtime.py"
        completed = subprocess.run([sys.executable, str(script), "--help"],
                                   capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        self.assertIn("amend-staging-schedule", completed.stdout,
                      "amend-staging-schedule must be registered as a preflight/publish operation")
        self.assertIsNone(validate_request("amend-staging-schedule", {"amendment": pointer}))
        with self.assertRaises(CheckError) as caught:
            validate_request("amend-staging-schedule", {})
        self.assertEqual(caught.exception.code, "request_field_required")
        self.assertEqual(caught.exception.path, "$.amendment")
        with self.assertRaises(CheckError):
            validate_request("amend-staging-schedule", {"amendment": pointer, "workflow_id": "w"})

    def test_kgf_amendment_request_builder_and_eligibility_contract(self):
        """VP-008/VP-009: the builder accepts exactly one amendment evidence pointer."""
        from knowledge_request_validation import build_request
        pointer = {"ref": ".agents/orchestration/runtime/w-evidence/amendment.json", "sha256": "a" * 64}
        state = {"workflow_id": "w"}
        result = self.kgf_accept("amend-staging-schedule request builder", build_request, Path("."), state,
                                 "amend-staging-schedule", {"fields": {"amendment": pointer}})
        self.assertEqual(result["request"], {"amendment": pointer})
        with self.assertRaises(CheckError):
            build_request(Path("."), state, "amend-staging-schedule",
                          {"fields": {"amendment": pointer, "extra": pointer}})

    def test_kgf_verification_revision_scope_plan_flag(self):
        """VP-011: scope-plan accepts the exact separate revision evidence input."""
        script = Path(__file__).resolve().parents[1] / "scripts" / "knowledge_runtime.py"
        with tempfile.TemporaryDirectory() as tmp:
            completed = subprocess.run(
                [sys.executable, str(script), "--root", tmp, "--state", "state.json",
                 "--phase", "scope-plan", "--implementation-plan", "plan.md",
                 "--planned-path", "src/a.py", "--verification-revision", "revision.json"],
                capture_output=True, text=True, encoding="utf-8")
            output = completed.stdout + completed.stderr
            self.assertNotIn("unrecognized arguments", output,
                             "scope-plan must parse --verification-revision")
            self.assertNotIn("invalid choice", output)
            try:
                data = json.loads(completed.stdout)
            except ValueError:
                self.fail(f"scope-plan --verification-revision was rejected before execution: {completed.stderr.strip()}")
            self.assertNotEqual(data.get("outcome"), "passed")
            self.assertTrue(data.get("findings"), "a revision without approval must not pass")

    def test_kgf_failed_plan_receipt_refused_before_scope_access_remediation(self):
        """VP-013: remediation refuses a failed receipt without a KeyError."""
        from knowledge_transition import verify_remediation_plan
        failed = {"contract": "knowledge-plan-check/v4", "outcome": "failed",
                  "findings": [{"code": "preparation_declaration_invalid"}]}
        with patch("knowledge_transition.pointer", return_value=failed):
            try:
                verify_remediation_plan(Path("."), {"workflow_id": "w", "artifacts": {}},
                                        {"ref": "failed.json", "sha256": "a" * 64})
            except CheckError as exc:
                self.assertTrue(str(exc).strip())
            except KeyError as exc:
                self.fail(f"uncaught KeyError before plan receipt validation: {exc}")
            else:
                self.fail("failed plan receipt was accepted")

    def test_kgf_failed_plan_receipt_refused_before_scope_access_plan_review(self):
        """VP-013: the PLAN_REVIEW entrypoint refuses before keyed receipt access."""
        from knowledge_transition import proposal
        failed = {"contract": "knowledge-plan-check/v4", "outcome": "failed",
                  "findings": [{"code": "preparation_declaration_invalid"}]}
        failed_ref = {"ref": "failed.json", "sha256": "a" * 64}
        decision = {"contract": "orchestrator-transition-decision/v1", "workflow_id": "w",
                    "from_state": "PLANNING", "event": "plan_ready", "to_state": "PLAN_REVIEW",
                    "guard": "ordinary", "rationale": "fixture", "evidence": [failed_ref],
                    "plan_check": failed_ref}
        state = {"workflow_id": "w", "current_state": "PLANNING", "active_agent": "planner",
                 "execution": {"project_knowledge": {}},
                 "approval": {"knowledge_approval_ref": "approval", "status": "approved"}}
        calls = []

        def fake_pointer(root, workflow, value, **kwargs):
            calls.append(value)
            ref = value.get("ref") if isinstance(value, dict) else value
            if ref == "failed.json":
                return failed
            if ref == "decision.json":
                return decision
            raise AssertionError(f"unexpected pointer {value!r}")

        message = None
        with patch("knowledge_transition.requires_default", return_value=True), \
                patch("workflow_definition.require_profile_writer"), \
                patch("knowledge_transition.worktree") as worktree, \
                patch("knowledge_transition.transition_edge", return_value=({"PLANNING": {}}, "ordinary")), \
                patch("knowledge_transition_history.validate_decision"), \
                patch("knowledge_transition.default_live_enabled", return_value=True), \
                patch("knowledge_transition.pointer", side_effect=fake_pointer):
            worktree.require_parent_idle.return_value = None
            try:
                proposal(Path("."), state, {"event": "plan_ready", "target": "PLAN_REVIEW",
                                            "decision": {"ref": "decision.json", "sha256": "b" * 64}})
            except CheckError as exc:
                message = str(exc)
            except KeyError as exc:
                self.fail(f"uncaught KeyError before plan receipt validation: {exc}")
            else:
                self.fail("failed plan receipt was accepted")
        self.assertTrue(message and message.strip())
        self.assertTrue(any(isinstance(value, dict) and value.get("ref") == "failed.json"
                            for value in calls),
                        "the failed plan receipt was not consumed before refusal")

    def test_plan_refuses_unresolved_boundary(self):
        request={"scope_check":{"ref":"x","sha256":"a"*64}}
        with patch.object(activation, "candidate", return_value=({"outstanding_boundary": {"ref": "x"}}, "w")):
            with self.assertRaisesRegex(CheckError, "Resolve outstanding boundary"):
                activation.plan_check(Path("."), {"current_state": "PLANNING"}, request)

    def test_plan_refuses_ordinary_mutation_state(self):
        request={"scope_check":{"ref":"x","sha256":"a"*64}}
        with patch.object(activation, "candidate", return_value=({}, "w")):
            with self.assertRaisesRegex(CheckError, "Plan check requires"):
                activation.plan_check(Path("."), {"current_state": "IMPLEMENTATION"}, request)

    def bind_fixture(self):
        from check_knowledge_targets import capture_v2_baseline
        from test_runtime_state_publication import pointer_file
        from test_knowledge_round2 import _plan_workspace, _move_to_plan_review, _approve_plan

        fx = _approve_plan(self, _move_to_plan_review(self, _plan_workspace(self)))
        root, ref, folder = fx["root"], fx["state_ref"], fx["folder"]
        state = json.loads((root / ref).read_bytes())
        baseline = pointer_file(root, folder + "activation-test-baseline.json",
                                capture_v2_baseline(root))
        request = {"plan_check": fx["checked"], "baseline": baseline}
        intent = activation.bind_checked(root, state, request)
        self.assertEqual(intent["findings"], [])
        request["intent"] = pointer_file(root, folder + "activation-test-intent.json",
                                         intent["knowledge_intent"])
        return root, ref, request

    def test_publish_cas_and_no_transition(self):
        root, ref, request = self.bind_fixture()
        target = root / ref
        raw = target.read_bytes()
        out = publish_update(root, ref, digest_bytes(raw), "bind", request)
        self.assertFalse(out["transition_authorized"])
        state = json.loads(target.read_bytes())
        self.assertEqual(state["current_state"], "PLAN_REVIEW")
        self.assertEqual(state["execution"]["project_knowledge"]["intent"], request["intent"])
        self.assertEqual(out["publication_status"], "committed")
        self.assertEqual(out["state_sha256"], digest_bytes(target.read_bytes()))
        from runtime_state_publication import StateConflictError
        before = target.read_bytes()
        with self.assertRaises(StateConflictError):
            publish_update(root, ref, digest_bytes(raw), "bind", request)
        self.assertEqual(target.read_bytes(), before)

    def test_committed_activation_cleanup_failure_is_not_replayable(self):
        from runtime_state_publication import lock_path
        root, ref, request = self.bind_fixture()
        target = root / ref
        raw = target.read_bytes()
        actual = activation.replace_locked
        def commit_then_fail_cleanup(staged, target, expected):
            actual(staged, target, expected)
            lock_path(target).write_bytes(b"foreign")
        with patch.object(activation, "replace_locked", side_effect=commit_then_fail_cleanup):
            with self.assertRaises(OSError) as caught:
                publish_update(root, ref, digest_bytes(raw), "bind", request)
        self.assertEqual(caught.exception.committed_state_sha256, digest_bytes(target.read_bytes()))
        self.assertTrue(caught.exception.publication_cleanup_failed)
        state = json.loads(target.read_bytes())
        self.assertEqual(state["execution"]["project_knowledge"]["intent"], request["intent"])
        self.assertEqual(lock_path(target).read_bytes(), b"foreign")

    def test_existing_lock_not_removed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ref = ".agents/orchestration/runtime/w.json"
            target = root / ref
            target.parent.mkdir(parents=True)
            raw = canonical_bytes({"execution": {"project_knowledge": {}}})
            target.write_bytes(raw)
            lock = target.parent / "w-core-update.lock"
            lock.write_bytes(b"owner")
            with patch.object(activation, "candidate", return_value=({}, "w")), \
                    patch.object(activation, "ignored_runtime_ref"):
                with self.assertRaises(FileExistsError):
                    publish_update(root, ref, digest_bytes(raw), "bind", {})
            self.assertEqual(lock.read_bytes(), b"owner")
            self.assertEqual(target.read_bytes(), raw)


class KgfAmendmentAndRevisionTests(unittest.TestCase):
    """VP-008/009/011: exact amendment publication and VP revision evidence."""

    def setUp(self):
        from test_check_knowledge_targets import Workspace
        self.ws = Workspace(self, index=False)
        self.root = self.ws.root
        self.workflow = "wf-demo-1"
        with (self.root / ".git/info/exclude").open("a", encoding="utf-8") as handle:
            handle.write("\n.agents/orchestration/runtime/\n")
        self.folder = f".agents/orchestration/runtime/{self.workflow}-evidence/"
        self.sequence = 0

    def evidence(self, name, value):
        self.sequence += 1
        return self.raw_evidence(f"{self.sequence:02d}-{name}", canonical_bytes(value))

    def raw_evidence(self, name, raw):
        ref = self.folder + name
        target = self.root / ref
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
        return {"ref": ref, "sha256": digest_bytes(raw)}

    def amendment(self, intent, prior, new, *, provenance, revision, approval="exact",
                  entry_sequence=0, after_boundary_count=0, boundary_prefix=None,
                  history_prefix=None, previous_amendment=None, reason="fixture amendment"):
        from knowledge_staging_schedule import APPROVAL, CONTRACT
        from check_knowledge_targets import canonical_digest
        body = {"contract": CONTRACT, "workflow_id": self.workflow, "intent": intent,
                "prior_schedule_digest": canonical_digest(prior),
                "new_schedule": new, "previous_amendment": previous_amendment,
                "after_boundary_count": after_boundary_count,
                "boundary_prefix_digest": canonical_digest(boundary_prefix or []),
                "entry_sequence": entry_sequence,
                "history_digest": canonical_digest(history_prefix or []),
                "intent_provenance": provenance,
                "authorization": {
                    "operation_id": f"{self.workflow}:scaffold-{'1' * 32}",
                    "revision": revision,
                },
                "reason": reason}
        if approval == "exact":
            approval_value = {"contract": APPROVAL, "confirmed": True,
                              "approval_ref": "user-approval:amendment-1", "amendment": body}
        elif approval == "wrong":
            approval_value = {"contract": APPROVAL, "confirmed": True,
                              "approval_ref": "plan-approval", "amendment": body}
        else:
            approval_value = None
        approval_pointer = (self.evidence("amendment-approval.json", approval_value)
                            if approval_value else None)
        return self.evidence("amendment.json", {**body, "approval": approval_pointer})

    def publish_amendment(self, state_ref, k, intent_value, expected, amendment):
        from knowledge_activation import _publish_update
        from knowledge_operations import _scaffold_authority
        with patch("knowledge_operations.secrets.token_hex", return_value="1" * 32), \
                patch("knowledge_core.context", return_value=(k, intent_value, self.workflow)), \
                patch("knowledge_worktree.require_parent_idle"), \
                patch("knowledge_activation.candidate", return_value=(k, self.workflow)), \
                patch("knowledge_activation.worktree"), \
                _scaffold_authority(Path(self.root).resolve()):
            return _publish_update(self.root, state_ref, expected, "amend-staging-schedule",
                                   {"amendment": amendment})

    def test_kgf_amendment_ordering_never_reorders_or_extends_budget(self):
        """VP-009: only unused suffix insertions pass; inputs remain immutable."""
        from knowledge_staging_schedule import additions
        prior = {"writer_dispatch_id": "W", "before_writer_dispatch_ids": ["A", "B"]}
        valid = {"writer_dispatch_id": "W", "before_writer_dispatch_ids": ["A", "B", "C"]}
        boundaries = [{"dispatch_id": "A", "entry_sequence": 0}]
        snapshot = (json.loads(json.dumps(prior)), json.loads(json.dumps(valid)),
                    json.loads(json.dumps(boundaries)))
        self.assertEqual(additions(prior, valid, boundaries), ["C"])
        self.assertEqual((prior, valid, boundaries), snapshot)
        invalid = (
            ("changed writer",
             {"writer_dispatch_id": "X", "before_writer_dispatch_ids": ["A", "B", "C"]},
             boundaries, "designated writer"),
            ("removed old ID",
             {"writer_dispatch_id": "W", "before_writer_dispatch_ids": ["A"]},
             boundaries, "preserve every old ID"),
            ("reordered old IDs",
             {"writer_dispatch_id": "W", "before_writer_dispatch_ids": ["B", "A", "C"]},
             boundaries, "preserve every old ID"),
            ("existing/no-op schedule", prior, boundaries, "nonempty unused"),
            ("duplicate ID",
             {"writer_dispatch_id": "W", "before_writer_dispatch_ids": ["A", "B", "C", "C"]},
             boundaries, "distinct"),
            ("already allocated addition", valid,
             [{"dispatch_id": "C", "entry_sequence": 1}], "already allocated"),
            ("insertion before dispatched prefix",
             {"writer_dispatch_id": "W", "before_writer_dispatch_ids": ["A", "X", "B"]},
             [{"dispatch_id": "B", "entry_sequence": 1}], "precede already-dispatched"),
        )
        for label, new, used, pattern in invalid:
            with self.subTest(label=label), self.assertRaisesRegex(CheckError, pattern):
                additions(prior, new, used)
        with self.assertRaisesRegex(CheckError, "Writer deadline"):
            additions(prior, valid, [{"dispatch_id": "W", "entry_sequence": 1}])

    def test_kgf_amendment_publication_appends_pointer_and_preserves_intent(self):
        """VP-008: exact approved CAS publication preserves every original pin."""
        from runtime_state_publication import StateConflictError
        prior = {"writer_dispatch_id": "W", "before_writer_dispatch_ids": ["A", "B"]}
        new = {"writer_dispatch_id": "W", "before_writer_dispatch_ids": ["A", "B", "C"]}
        approval_ref = "user-approval:kgf-intent-1"
        intent_value = {"contract": "knowledge-intent/v2", "workflow_id": self.workflow,
                        "approval_ref": approval_ref, "staging_schedule": prior}
        intent = self.evidence("intent.json", intent_value)
        plan_check = self.evidence("plan-check.json", {"fixture": True})
        original_revision = "b" * 64
        approval = {"required": True, "status": "approved",
                    "knowledge_approval_ref": approval_ref,
                    "approved_scope": [], "approved_verification_scope": [],
                    "approved_remediation_scope": [],
                    "approved_remediation_verification_scope": []}
        provenance = self.evidence("provenance.json", {
            "contract": "knowledge-core-intent-provenance/v1",
            "workflow_id": self.workflow, "intent": intent, "plan_check": plan_check,
            "approval": approval,
            "authorization": {
                "operation_id": f"{self.workflow}:bind-{original_revision}",
                "revision": original_revision,
            },
        })
        k = {"intent": intent, "plan_check": plan_check, "boundary_history": [],
             "intent_provenance": [provenance], "staging_amendments": []}
        state = {"workflow_id": self.workflow, "history": [], "current_state": "PLANNING",
                 "active_agent": "planner", "artifacts": {}, "approval": approval,
                 "execution": {"project_knowledge": k}}
        state_ref = f".agents/orchestration/runtime/{self.workflow}.json"
        raw = canonical_bytes(state)
        target = self.root / state_ref
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
        revision = digest_bytes(raw)
        for options, diagnostic in (
            ({"entry_sequence": 1}, "exact frontier"),
            ({"approval": "wrong"}, "Exact user approval of amendment body required"),
        ):
            bad = self.amendment(intent, prior, new, provenance=provenance,
                                 revision=revision, **options)
            before = target.read_bytes()
            with self.assertRaisesRegex(CheckError, diagnostic) as refused:
                self.publish_amendment(state_ref, k, intent_value,
                                       digest_bytes(before), bad)
            self.assertEqual(refused.exception.code, "staging_amendment_invalid")
            self.assertEqual(target.read_bytes(), before)
        # Construct and submit success only after each independent negative control.
        revision = digest_bytes(target.read_bytes())
        amendment = self.amendment(intent, prior, new, provenance=provenance, revision=revision)
        intent_bytes = (self.root / intent["ref"]).read_bytes()
        result = self.publish_amendment(state_ref, k, intent_value,
                                        digest_bytes(target.read_bytes()), amendment)
        self.assertEqual(result["outcome"], "staging_schedule_amended")
        self.assertEqual(result["publication_status"], "committed")
        self.assertFalse(result["transition_authorized"])
        updated = json.loads(target.read_text(encoding="utf-8"))["execution"]["project_knowledge"]
        self.assertEqual(updated["staging_amendments"], [amendment])
        self.assertEqual({key: value for key, value in updated.items()
                          if key != "staging_amendments"},
                         {key: value for key, value in k.items()
                          if key != "staging_amendments"})
        self.assertEqual((self.root / intent["ref"]).read_bytes(), intent_bytes)
        with self.assertRaises(StateConflictError):
            self.publish_amendment(state_ref, k, intent_value,
                                   digest_bytes(raw), amendment)

    def test_w06_versioned_verification_revision_projection_is_authoritative(self):
        from knowledge_plan_contract import revision_projection
        vp=".agents/plans/kgf/verification.md"
        cases=[{"id":"VP-001","mandatory":True,"requirement_refs":["REQ-001"],"objective":"original"},
               {"id":"VP-002","mandatory":False,"requirement_refs":["REQ-001"],"objective":"optional"}]
        mapping=[{"pre_obligation_id":"PRE-O-001","requirement_or_case_ids":["VP-001"],"expected_result":"fixture"}]
        raw=("\n\x60\x60\x60json\n"+json.dumps({"planning_trace_version":1,
            "verification_plan":{"cases":cases,"verification_mapping":mapping}})+"\n\x60\x60\x60\n").encode("utf-8")
        def projected(name,selected,obligations):
            return self.evidence(name,{"source":{"path":vp,"sha256":digest_bytes(raw)},
                "verification_plan":{"cases":selected,"verification_mapping":obligations}})
        exact=projected("w06-exact-vp.json",cases,mapping)
        expected=({row["id"]:row for row in cases},mapping)
        for historical in (False,True):
            self.assertEqual(revision_projection(self.root,self.workflow,exact,raw,vp,historical=historical),expected)
            for name,selected,obligations in (
                    ("omitted",cases[1:],mapping),
                    ("changed",[{**cases[0],"objective":"forged"},cases[1]],mapping),
                    ("mapping",cases,[{**mapping[0],"expected_result":"forged"}])):
                with self.subTest(historical=historical,name=name):
                    pointer=projected("w06-"+name+".json",selected,obligations)
                    with self.assertRaisesRegex(CheckError,"projection differs from authoritative versioned verification rows|mapping references missing VP"):
                        revision_projection(self.root,self.workflow,pointer,raw,vp,historical=historical)

    def test_kgf_verification_revision_diff_approval_and_protected_projection(self):
        """VP-011: exact VP revision approval binds presented bytes; protected cases refuse."""
        import difflib
        import stat
        from knowledge_delivery_revision import snapshot_ref
        from knowledge_plan_contract import verification_revision_details
        vp = ".agents/plans/kgf/verification.md"
        before = b"# Verification\n\nVP-001: original\nVP-018: original\n"
        after = b"# Verification\n\nVP-001: original\nVP-018: revised\n"
        self.ws.write(vp, after.decode("utf-8"))
        mode = stat.S_IMODE((self.root / vp).stat().st_mode)
        snap = snapshot_ref(self.workflow, digest_bytes(before))
        snapshot_path = self.root / snap["ref"]
        snapshot_path.parent.mkdir(parents=True, exist_ok=True)
        snapshot_path.write_bytes(before)
        mapping = [{"pre_obligation_id": "PRE-O-001", "requirement_or_case_ids": ["VP-001"]},
                   {"pre_obligation_id": "PRE-O-018", "requirement_or_case_ids": ["VP-018"]}]
        base_cases = [{"id": "VP-001", "objective": "protected"},
                      {"id": "VP-018", "objective": "unprotected"}]
        changed_cases = [{"id": "VP-001", "objective": "protected"},
                         {"id": "VP-018", "objective": "revised"}]
        protected_change = [{"id": "VP-001", "objective": "changed"},
                            {"id": "VP-018", "objective": "unprotected"}]

        def projection(name, raw_bytes, cases):
            return self.evidence(name, {"source": {"path": vp, "sha256": digest_bytes(raw_bytes)},
                                        "verification_plan": {"cases": cases,
                                                              "verification_mapping": mapping}})

        before_projection = projection("before-projection.json", before, base_cases)
        plan_check = {"verification_revision_identity": {
            "contract": "knowledge-verification-identity/v1",
            "original": {"ref": vp, "sha256": digest_bytes(before)},
            "snapshot": snap, "mode": mode}}
        plan_pointer = self.evidence("revision-plan-check.json", plan_check)
        intent_pointer = self.evidence("revision-intent.json", {
            "contract": "knowledge-intent/v2", "workflow_id": self.workflow,
            "staging_schedule": None})
        state = {"workflow_id": self.workflow,
                 "artifacts": {"verification_plan": vp},
                 "execution": {"project_knowledge": {"intent": intent_pointer,
                                                    "plan_check": plan_pointer,
                                                    "boundary_history": [],
                                                    "results": []}}}

        def revision(name, raw_bytes, cases, approval):
            diff = "".join(difflib.unified_diff(
                before.decode("utf-8-sig").splitlines(keepends=True),
                raw_bytes.decode("utf-8-sig").splitlines(keepends=True),
                fromfile=vp + " (before)", tofile=vp + " (after)"))
            body = {"contract": "knowledge-verification-revision/v1",
                    "workflow_id": self.workflow, "prior_intent": intent_pointer,
                    "prior_plan_check": plan_pointer, "path": vp, "original": snap,
                    "proposed": self.raw_evidence(name + "-proposed.bin", raw_bytes),
                    "mode": mode, "diff_digest": digest_bytes(diff.encode("utf-8")),
                    "approval": None, "before_projection": before_projection,
                    "after_projection": projection(name + "-after.json", raw_bytes, cases)}
            if approval is not None:
                proposal = {key: value for key, value in body.items() if key != "approval"}
                body["approval"] = self.evidence(name + "-approval.json", {
                    "contract": "knowledge-verification-revision-approval/v1",
                    "confirmed": True, "approval_ref": approval, "proposal": proposal})
            return self.evidence(name + ".json", body)

        draft = revision("revision-draft", after, changed_cases, None)
        with patch.object(activation, "candidate",
                          return_value=(state["execution"]["project_knowledge"], self.workflow)):
            preview = activation.plan_check(
                self.root, {**state, "current_state": "PLANNING"},
                {"scope_check": {"ref": self.folder + "scope.json", "sha256": "a" * 64},
                 "verification_revision": draft})
        self.assertEqual(preview["outcome"], "verification_revision_approval_required")
        self.assertFalse(preview["transition_authorized"])
        details = preview["verification_revision"]
        self.assertEqual(details["changed"], ["VP-018"])
        self.assertIn("-VP-018: original", details["diff"])
        self.assertIn("+VP-018: revised", details["diff"])
        self.assertEqual(details["before"]["sha256"], digest_bytes(before))
        self.assertEqual(details["after"]["sha256"], digest_bytes(after))
        wrong = revision("revision-wrong", after, changed_cases, "plan-approval")
        with self.assertRaisesRegex(CheckError, "Separate exact verification revision approval"):
            verification_revision_details(self.root, state, wrong)
        approved = revision("revision-approved", after, changed_cases, "user-approval:vp-1")
        approved_details = verification_revision_details(self.root, state, approved)
        self.assertEqual(approved_details["changed"], ["VP-018"])
        self.ws.write(vp, after.decode("utf-8") + "edited\n")
        with self.assertRaisesRegex(CheckError, "proposed bytes/mode differ"):
            verification_revision_details(self.root, state, approved)
        self.ws.write(vp, after.decode("utf-8"))
        protected = revision("revision-protected", after, protected_change, "user-approval:vp-2")
        with patch("knowledge_plan_contract.successful_case_ids", return_value={"VP-001"}):
            with self.assertRaisesRegex(CheckError,
                                        "Protected verification cases cannot change: VP-001"):
                verification_revision_details(self.root, state, protected)
        with patch("knowledge_plan_contract.successful_case_ids", return_value={"VP-001"}):
            allowed = revision("revision-allowed", after, changed_cases, "user-approval:vp-3")
            self.assertEqual(
                verification_revision_details(self.root, state, allowed)["changed"], ["VP-018"])

    def test_kgf_verification_revision_scope_plan_admission(self):
        """VP-011/CR-001: real scope-plan CLI admits exact approved revision evidence; missing/stale approval refuses."""
        import difflib
        import stat
        from knowledge_delivery_revision import snapshot_ref
        from test_runtime_state_schema import materialize_v6_policy
        script = Path(__file__).resolve().parents[1] / "scripts" / "knowledge_runtime.py"
        vp = ".agents/plans/kgf/verification.md"
        plan = ".agents/plans/kgf/implementation.md"
        before = b"# Verification\n\nVP-001: original\nVP-018: original\n"
        after = b"# Verification\n\nVP-001: original\nVP-018: revised\n"
        self.ws.write(plan, "# Plan\n")
        self.ws.write(vp, after.decode("utf-8"))
        mode = stat.S_IMODE((self.root / vp).stat().st_mode)
        snap = snapshot_ref(self.workflow, digest_bytes(before))
        snapshot_path = self.root / snap["ref"]
        snapshot_path.parent.mkdir(parents=True, exist_ok=True)
        snapshot_path.write_bytes(before)
        mapping = [{"pre_obligation_id": "PRE-O-001", "requirement_or_case_ids": ["VP-001"]},
                   {"pre_obligation_id": "PRE-O-018", "requirement_or_case_ids": ["VP-018"]}]
        base_cases = [{"id": "VP-001", "objective": "protected"},
                      {"id": "VP-018", "objective": "unprotected"}]
        changed_cases = [{"id": "VP-001", "objective": "protected"},
                         {"id": "VP-018", "objective": "revised"}]

        def projection(name, raw_bytes, cases):
            return self.evidence(name, {"source": {"path": vp, "sha256": digest_bytes(raw_bytes)},
                                        "verification_plan": {"cases": cases,
                                                              "verification_mapping": mapping}})

        before_projection = projection("before-projection.json", before, base_cases)
        plan_pointer = self.evidence("revision-plan-check.json", {
            "verification_revision_identity": {
                "contract": "knowledge-verification-identity/v1",
                "original": {"ref": vp, "sha256": digest_bytes(before)},
                "snapshot": snap, "mode": mode}})
        intent_pointer = self.evidence("revision-intent.json", {
            "contract": "knowledge-intent/v2", "workflow_id": self.workflow,
            "staging_schedule": None})
        diff = "".join(difflib.unified_diff(
            before.decode("utf-8-sig").splitlines(keepends=True),
            after.decode("utf-8-sig").splitlines(keepends=True),
            fromfile=vp + " (before)", tofile=vp + " (after)"))

        def revision(name, cases):
            return {"contract": "knowledge-verification-revision/v1",
                    "workflow_id": self.workflow, "prior_intent": intent_pointer,
                    "prior_plan_check": plan_pointer, "path": vp, "original": snap,
                    "proposed": self.raw_evidence(name + "-proposed.bin", after),
                    "mode": mode, "diff_digest": digest_bytes(diff.encode("utf-8")),
                    "approval": None, "before_projection": before_projection,
                    "after_projection": projection(name + "-after.json", after, cases)}

        approved_body = revision("revision-approved", changed_cases)
        proposal = {key: value for key, value in approved_body.items() if key != "approval"}
        approval = self.evidence("revision-approval.json", {
            "contract": "knowledge-verification-revision-approval/v1",
            "confirmed": True, "approval_ref": "user-approval:vp-cli",
            "proposal": proposal})
        approved = self.evidence("revision-approved.json", {**approved_body, "approval": approval})
        missing = self.evidence("revision-missing.json", revision("revision-missing", changed_cases))
        stale = self.evidence("revision-stale.json",
                              {**revision("revision-stale", base_cases), "approval": approval})
        state = {"workflow_id": self.workflow, "workflow_name": "wf_feature_development",
                 "workflow_definition_version": 6, "current_state": "PLANNING",
                 "active_agent": "planner",
                 "artifacts": {"implementation_plan": plan, "verification_plan": vp},
                 "execution": {}}
        materialize_v6_policy(self.root, state)
        state["execution"]["project_knowledge"].update(
            intent=intent_pointer, plan_check=plan_pointer, boundary_history=[], results=[])
        state_ref = f".agents/orchestration/runtime/{self.workflow}.json"
        state_path = self.root / state_ref
        state_path.parent.mkdir(parents=True, exist_ok=True)
        raw = canonical_bytes(state)
        state_path.write_bytes(raw)

        def scope_plan(revision_ref, code):
            completed = subprocess.run(
                [sys.executable, str(script), "--root", str(self.root), "--state", state_ref,
                 "--phase", "scope-plan", "--implementation-plan", plan,
                 "--planned-path", "src/coupon/a.py", "--control-path", plan,
                 "--control-path", vp, "--verification-revision", revision_ref],
                capture_output=True, text=True, encoding="utf-8")
            if code is None:
                self.assertNotEqual(completed.returncode, 0, completed.stdout + completed.stderr)
            else:
                self.assertEqual(completed.returncode, code, completed.stdout + completed.stderr)
            self.assertFalse(completed.stderr, completed.stderr)
            return json.loads(completed.stdout)

        admitted = scope_plan(approved["ref"], 0)
        self.assertEqual(admitted["outcome"], "scope_checked")
        self.assertFalse(admitted["transition_authorized"])
        self.assertEqual(admitted["scope_check"]["verification_revision"], approved)
        self.assertEqual(admitted["scope_check"]["controls"][vp]["kind"], "worktree_plan")
        self.assertEqual(state_path.read_bytes(), raw)
        stale_detail = None
        for label, ref in (("missing", missing["ref"]), ("stale", stale["ref"])):
            refused = scope_plan(ref, None)
            self.assertEqual(refused["outcome"], "error")
            self.assertNotIn("scope_check", refused)
            self.assertFalse(refused["transition_authorized"])
            self.assertFalse(refused["state_mutated"])
            self.assertTrue(refused["findings"])
            self.assertEqual(state_path.read_bytes(), raw)
            if label == "stale":
                stale_detail = refused["findings"][0]["detail"]
        self.assertIn("approval", stale_detail.lower())


S_DEFAULTS = {
    "max_root_rounds": 5, "root_checkpoint": 3, "max_no_progress_rounds": 2, "min_open_roots": 2,
    "max_recovery_dispatches_per_workflow": 15, "max_delivery_corrections": 5, "max_task_retries": 1,
    "max_infrastructure_retries": 2, "max_no_start_recoveries": 1,
    "max_execution_attempts": 7, "max_dispatches_per_slot": 10,
}


class SChain:
    """Real S retry replay and correction-lineage fold over in-memory immutable evidence.

    Nothing here substitutes a production decision: boundaries are reserved by
    `knowledge_retry_policy.reservation`, decisions and grants are folded by
    `knowledge_correction_lineage.project` and every refusal is the production one.
    """

    def __init__(self, test, *, workflow_overrides=None, role_overrides=None):
        from knowledge_retry_policy import s_pin
        self.test = test
        self.policy = s_pin("w", "wf_feature_development", {"ref": "policy.json", "sha256": "a" * 64},
                            defaults=S_DEFAULTS, workflow_overrides=workflow_overrides,
                            role_overrides=role_overrides)
        self.store = {}
        self.events = []
        self.grants = []

    # -- immutable evidence ---------------------------------------------------------------
    def save(self, name, value):
        raw = canonical_bytes(value)
        self.store[name] = raw
        return {"ref": name, "sha256": digest_bytes(raw)}

    def resolve(self, pointer):
        raw = self.store[pointer["ref"]]
        self.test.assertEqual(digest_bytes(raw), pointer["sha256"])
        return json.loads(raw)

    def proofs(self, seed):
        return {name: self.save(f"{seed}-{name}.json", {"seed": seed, "name": name})
                for name in ("proof", "delta", "rule_region", "before_check", "after_check")}

    # -- settled boundary records ---------------------------------------------------------
    def dispatch(self, records, did, *, slot="s", role="tester", stage="TESTING", roots=(),
                 outcome="failed", disposition="rejected", **resolution):
        from knowledge_retry_extension import effective_policy
        from knowledge_retry_policy import empty_counts, replay, reservation
        view = replay(self.policy, records, extensions=self.grants)
        counts = view["slots"].get(slot, empty_counts(self.policy))
        previous = next((r for b, r in reversed(records) if b["slot_id"] == slot), None)
        boundary = {"workflow_id": "w", "slot_id": slot, "dispatch_id": did, "role": role, "state": stage,
                    "intent_digest": "b" * 64, "attempt": counts["dispatches"] + 1}
        if roots:
            boundary["targeted_roots"] = sorted(roots)
        boundary["retry_reservation"] = reservation(effective_policy(self.policy, boundary, self.grants), counts,
                                                    view["workflow_recovery"], boundary, previous)
        records.append((boundary, {"dispatch_id": did, "outcome": outcome, "return_disposition": disposition,
                                   **resolution}))
        return boundary

    def environment(self):
        """Authenticated infrastructure interruption: a verified rerun reason, not an execution."""
        return {"outcome": "interrupted", "disposition": "not_delivered",
                "infrastructure_evidence": {"ref": "verified-infrastructure"}}

    # -- decision chain -------------------------------------------------------------------
    def view(self, records, **kw):
        from knowledge_correction_lineage import project
        return project(self.policy, records, self.events, self.resolve, **kw)

    def frame(self, records, request_id, *, slot=None, role=None, dispatch=None, state="TESTING"):
        from knowledge_correction_lineage import action_stops, event_digest
        view = self.view(records)
        previous = self.events[-1] if self.events else None
        digest = event_digest(previous) if previous else None
        return {"workflow_id": "w", "request_id": request_id, "policy_digest": canonical_digest(self.policy),
                "prior_head": {"ref": f"event-{len(self.events)}.json", "sha256": digest} if previous else None,
                "after": len(records), "history_digest": canonical_digest(records), "state": state,
                "stage_entry": 1, "intent_digest": "b" * 64, "slot_id": slot, "role": role,
                "dispatch_id": dispatch, "root_ids": view["open_roots"],
                # CR-007: the frame states the action-specific stops (root, window, total and the owner's slot).
                "stop_reasons": action_stops(self.policy, view, {"slot_id": slot, "role": role,
                                                                 "dispatch_id": dispatch})}, view

    def append(self, kind, payload, frame, evidence, *, event_id=None, build=True):
        from knowledge_correction_lineage import EVENT_CONTRACT, event_digest
        pointer = self.save(f"payload-{frame['request_id']}.json", payload)
        previous = self.events[-1] if self.events else None
        event = {"contract": EVENT_CONTRACT, **frame, "sequence": len(self.events) + 1,
                 "previous_digest": event_digest(previous) if previous else None,
                 "event_id": event_id or "event-" + frame["request_id"], "parent_dispatch_id": None,
                 "kind": kind, "payload": pointer, "payload_digest": canonical_digest(payload),
                 "evidence": evidence}
        if build:
            self.events.append(event)
        return event

    def classify(self, records, request_id, subject, relation="independent", parents=(), *, seed=None,
                 diagnosis=None, rule="test.failure", append=True):
        from knowledge_correction_lineage import DECISION_CONTRACT, root_id
        proofs = self.proofs(seed or subject)
        frame, _ = self.frame(records, request_id)
        payload = {"contract": DECISION_CONTRACT, **frame, "kind": "classification", "approval": None,
                   "evidence": [proofs["proof"]],
                   "data": {"rule_code": rule, "subject_kind": "obligation", "subject_id": subject,
                            "diagnosis": diagnosis or "diagnosis of " + (seed or subject),
                            "relation": relation, "parent_root_ids": sorted(parents),
                            "delta": proofs["delta"], "rule_region": proofs["rule_region"],
                            "before_check": proofs["before_check"], "after_check": proofs["after_check"]}}
        event = self.append("classification", payload, frame, [proofs["proof"]], build=append)
        return root_id(rule, "obligation", subject), event

    def continuation(self, records, request_id, *, window=None, covered=None, append=True):
        """One explicit user continuation acknowledging exactly the pending stops of the current window."""
        from knowledge_correction_lineage import DECISION_CONTRACT
        proofs = self.proofs("continue-" + request_id)
        frame, view = self.frame(records, request_id)
        data = {"window_id": view["window_id"] if window is None else window,
                "checkpoint_root_ids": view["pending_checkpoint_root_ids"] if covered is None else covered}
        payload = {"contract": DECISION_CONTRACT, **frame, "kind": "continuation", "approval": None,
                   "evidence": [proofs["proof"]], "data": data}
        return self.append("continuation", payload, frame, [proofs["proof"]], build=append)

    def grant(self, records, request_id, changes, *, confirmed=True, reason="user approved the exact vector",
              stale_window=False):
        """One exactly confirmed S grant against the settled frontier, appended to the chain."""
        from knowledge_correction_lineage import window_id
        from knowledge_retry_extension import CONFIRMATION_V2, CONTRACT_V2
        last = records[-1][0]
        frame, view = self.frame(records, request_id, slot=last["slot_id"], role=last["role"],
                                 dispatch=last["dispatch_id"])
        window = window_id("w", view["window"] + (1 if stale_window else 0))
        receipt = {"contract": CONTRACT_V2, "previous_extension": view["last_extension"], "reason": reason,
                   "window_id": window, "checkpoint_root_ids": view["pending_checkpoint_root_ids"],
                   "changes": changes, **frame}
        pending = {k: v for k, v in receipt.items()}
        confirmation = self.save(f"confirmation-{request_id}.json", {
            "contract": CONFIRMATION_V2, "confirmed": confirmed, "user_text": "Yes, raise exactly " + request_id,
            "extension": pending})
        receipt["confirmation"] = confirmation
        event = self.append("extension", receipt, frame, [confirmation])
        # The replay reader sees the grant at its settled frontier.
        self.grants.append(receipt)
        return event

    def fork(self):
        other = SChain(self.test)
        other.policy, other.store = self.policy, dict(self.store)
        other.events, other.grants = list(self.events), list(self.grants)
        return other

    @staticmethod
    def root_row(root, old, new):
        return {"scope": "root", "id": root, "key": "max_root_rounds", "old": old, "increment": new - old, "new": new}

    @staticmethod
    def workflow_row(old, new):
        return {"scope": "workflow", "id": "w", "key": "max_recovery_dispatches_per_workflow", "old": old,
                "increment": new - old, "new": new}

    def redirect(self, records, request_id, *, append=True):
        from knowledge_correction_lineage import DECISION_CONTRACT
        proofs = self.proofs("redirect-" + request_id)
        frame, _ = self.frame(records, request_id)
        payload = {"contract": DECISION_CONTRACT, **frame, "kind": "redirect", "approval": None,
                   "evidence": [proofs["proof"]],
                   "data": {"target_state": "IMPLEMENTATION", "target_role": "implementer",
                            "route_evidence": proofs["delta"]}}
        return self.append("redirect", payload, frame, [proofs["proof"]], build=append)

    def slot_rows(self, slot, **new):
        rows = []
        for key, value in new.items():
            rows.append({"scope": "slot", "id": slot, "key": key, "old": value[0], "increment": value[1] - value[0],
                         "new": value[1]})
        return rows


class SliceThreeFoldTests(unittest.TestCase):
    """VP-002/003/004 final variants over the real S retry accounting and correction fold."""

    def chain(self, **kw):
        return SChain(self, **kw)

    # -- VP-002 ---------------------------------------------------------------------------
    def test_slice3_vp002_group_costs_one_total_and_one_round_per_distinct_root_not_per_line(self):
        chain = self.chain()
        records = []
        a, _ = chain.classify(records, "classify-a", "obligation-a")
        b, _ = chain.classify(records, "classify-b", "obligation-b")
        chain.dispatch(records, "d0")
        # Duplicate diagnostics of the same underlying fault (renamed file, moved line) are fallout of A.
        line_a2, _ = chain.classify(records, "line-a2", "obligation-a-line-2", "fallout", [a], seed="a-line-2")
        line_a3, _ = chain.classify(records, "line-a3", "obligation-a-line-3", "fallout", [a], seed="a-line-3")
        before = chain.view(records)
        self.assertEqual((before["workflow_spend"], before["root_spend"][a], before["root_spend"][b]), (0, 0, 0))
        self.assertEqual(before["open_roots"], sorted([a, b]))
        # An alias is not a canonical target: the group names the live canonical roots.
        aliased = list(records)
        chain.dispatch(aliased, "bad", roots=(line_a2,))
        with self.assertRaises(CheckError):
            chain.view(aliased)
        group = chain.dispatch(records, "group", roots=(a, b))
        self.assertEqual(group["retry_reservation"]["category"], "correction")
        pending = chain.view(records[:1], pending=group)
        # Reserved before settlement: one total, one round per distinct root, one slot correction.
        self.assertEqual(pending["workflow_spend"], 1)
        self.assertEqual((pending["root_spend"][a], pending["root_spend"][b]), (1, 1))
        self.assertEqual(pending["slot_spend"]["s"]["corrections"], 1)
        self.assertEqual(pending["pending"], ["group"])
        settled = chain.view(records)
        self.assertEqual(settled["workflow_spend"], 1)
        self.assertEqual((settled["root_spend"][a], settled["root_spend"][b]), (1, 1))
        self.assertEqual(settled["pending"], [])
        self.assertEqual(settled["roots"][a]["aliases"], sorted([line_a2, line_a3]))
        # Replay is idempotent: the same verified inputs fold to the same projection.
        self.assertEqual(chain.view(records), settled)
        # A second correction of one root spends only that root.
        chain.dispatch(records, "again", roots=(a,))
        after = chain.view(records)
        self.assertEqual((after["workflow_spend"], after["root_spend"][a], after["root_spend"][b]), (2, 2, 1))

    def test_slice3_vp002_uncertain_fallout_joins_prior_root_and_only_evidence_separates_roots(self):
        chain = self.chain()
        records = []
        a, _ = chain.classify(records, "classify-a", "obligation-a")
        chain.dispatch(records, "d0")
        # Uncertainty never creates a root; it joins the prior one.
        chain.classify(records, "maybe", "obligation-maybe", "uncertain", [a], seed="maybe")
        view = chain.view(records)
        self.assertEqual(view["open_roots"], [a])
        # Independence needs an own diagnosis and own causal evidence against every live root.
        for request, label in (("shared-diagnosis", "diagnosis"), ("shared-evidence", "evidence")):
            event_chain = chain.fork()
            if label == "diagnosis":
                event_chain.classify(records, request, "obligation-y", seed="y", diagnosis="  DIAGNOSIS of obligation-a ")
            else:
                # Same causal evidence bytes as live root A under a renamed reference.
                for name in ("delta", "rule_region", "before_check", "after_check", "proof"):
                    event_chain.store[f"obligation-a-{name}-renamed.json"] = chain.store[f"obligation-a-{name}.json"]
                event_chain.proofs = lambda seed: {
                    name: {"ref": f"obligation-a-{name}-renamed.json",
                           "sha256": digest_bytes(chain.store[f"obligation-a-{name}.json"])}
                    for name in ("proof", "delta", "rule_region", "before_check", "after_check")}
                event_chain.classify(records, request, "obligation-z", seed="z", diagnosis="a different diagnosis")
            with self.assertRaises(CheckError) as refused:
                event_chain.view(records)
            self.assertIn("Independent root shares", str(refused.exception), label)
        # A genuinely distinct fault separates with its own evidence and starts with zero rounds.
        distinct, _ = chain.classify(records, "distinct", "obligation-distinct", seed="distinct")
        view = chain.view(records)
        self.assertEqual(view["open_roots"], sorted([a, distinct]))
        self.assertEqual(view["root_spend"][distinct], 0)
        # Fix A (verified accepted targeted result closes it), then it recurs: the root reopens with its spend.
        chain.dispatch(records, "fix-a", roots=(a,), outcome="accepted", disposition="accepted")
        closed = chain.view(records)
        self.assertEqual(closed["roots"][a]["status"], "closed")
        self.assertEqual(closed["open_roots"], [distinct])
        chain.classify(records, "recur", "obligation-a", "recurrence", [], seed="a-recur")
        reopened = chain.view(records)
        self.assertEqual(reopened["roots"][a]["status"], "open")
        self.assertEqual(reopened["root_spend"][a], 1)
        self.assertEqual(reopened["workflow_spend"], 1)

    def test_slice3_vp002_split_preserves_spend_merge_deduplicates_and_unsupported_claims_fail(self):
        chain = self.chain()
        records = []
        a, _ = chain.classify(records, "classify-a", "obligation-a")
        b, _ = chain.classify(records, "classify-b", "obligation-b")
        chain.dispatch(records, "d0")
        chain.dispatch(records, "shared", roots=(a, b))
        chain.dispatch(records, "only-a", roots=(a,))
        view = chain.view(records)
        self.assertEqual((view["workflow_spend"], view["root_spend"][a], view["root_spend"][b]), (2, 2, 1))
        # Split: the child inherits the attributable and shared spend; the parent keeps its own.
        part, _ = chain.classify(records, "split", "obligation-a-part", "split", [a], seed="part")
        view = chain.view(records)
        self.assertEqual(view["roots"][part]["charged"], view["roots"][a]["charged"])
        self.assertEqual(view["workflow_spend"], 2)
        # Merge: A and B (sharing one dispatch) become one root charging the shared dispatch once.
        merged, _ = chain.classify(records, "merge", "obligation-ab", "merge", sorted([a, b]), seed="ab")
        view = chain.view(records)
        self.assertEqual(view["roots"][merged]["rounds"], 2)
        self.assertEqual(sorted(view["roots"][merged]["charged"]), ["only-a", "shared"])
        self.assertEqual(view["workflow_spend"], 2)
        self.assertEqual({view["roots"][a]["status"], view["roots"][b]["status"]}, {"merged"})
        # A merged root cannot be targeted by its old identity.
        stale = list(records)
        chain.dispatch(stale, "stale-target", roots=(a,))
        with self.assertRaises(CheckError):
            chain.view(stale)
        # Role and plan changes do not erase causality: a later implementer slot keeps the spend.
        chain2 = chain.fork()
        # The two settled nondecreasing rounds latched the observation window; one reply continues.
        self.assertIn("no_progress", chain2.view(records)["stop_reasons"])
        chain2.continuation(records, "continue-owner")
        owned = list(records)
        chain2.dispatch(owned, "owner", slot="other", role="implementer", stage="IMPLEMENTATION",
                        roots=(merged,), outcome="failed", disposition="accepted")
        view = chain2.view(owned)
        self.assertEqual(view["roots"][merged]["rounds"], 3)
        self.assertEqual(view["workflow_spend"], 3)
        from knowledge_correction_lineage import project
        # Unsupported claims fail: a tampered payload and fallout or uncertainty without parents.
        forged = dict(chain.events[-1], payload_digest="0" * 64)
        with self.assertRaises(CheckError):
            project(chain.policy, records, [*chain.events[:-1], forged], chain.resolve)
        for relation in ("fallout", "uncertain"):
            attempt = chain.fork()
            attempt.classify(records, "parentless-" + relation, "parentless", relation, [], seed="parentless")
            with self.assertRaises(CheckError):
                attempt.view(records)

    # -- VP-003 ---------------------------------------------------------------------------
    def test_slice3_vp003_chained_rejects_run_through_attempt_six_and_the_seventh_asks(self):
        from knowledge_correction_lineage import project
        from knowledge_retry_policy import replay, s_slot_capacity
        chain = self.chain()
        records = []
        for number in range(6):
            boundary = chain.dispatch(records, f"d{number}")
            self.assertEqual(boundary["attempt"], number + 1)
            self.assertEqual(boundary["retry_reservation"]["category"], "initial" if number == 0 else "correction")
        view = replay(chain.policy, records)
        self.assertEqual((view["slots"]["s"]["dispatches"], view["slots"]["s"]["executions"],
                          view["slots"]["s"]["corrections"], view["workflow_recovery"]), (6, 6, 5, 5))
        capacity = s_slot_capacity(chain.policy, {"slot_id": "s", "role": "tester", "category": "correction"},
                                   project(chain.policy, records, []))
        self.assertEqual(capacity["stops"], ["slot_exhausted"])
        self.assertLess(capacity["remaining"]["max_delivery_corrections"], 0)
        self.assertGreaterEqual(capacity["remaining"]["max_execution_attempts"], 0)
        self.assertGreaterEqual(capacity["remaining"]["max_dispatches_per_slot"], 0)
        with self.assertRaises(CheckError) as stop:
            chain.dispatch(records, "d6")
        self.assertEqual(stop.exception.code, "core_retry_budget_exhausted")
        self.assertIn("max_delivery_corrections: 5/5", str(stop.exception))
        self.assertEqual(len(records), 6)

    def test_slice3_vp003_one_verified_environment_rerun_costs_total_but_no_correction_round(self):
        from knowledge_correction_lineage import project
        from knowledge_retry_policy import replay, s_slot_capacity
        chain = self.chain()
        records = []
        chain.dispatch(records, "d0")
        chain.dispatch(records, "d1")
        environment = chain.environment()
        chain.dispatch(records, "d2", outcome=environment["outcome"], disposition=environment["disposition"],
                       infrastructure_evidence=environment["infrastructure_evidence"])
        rerun = chain.dispatch(records, "d3")
        self.assertEqual(rerun["retry_reservation"]["category"], "infrastructure")
        proposal = {"slot_id": "s", "role": "tester", "category": "correction"}
        for number in (4, 5, 6):
            # Not asked before attempt 7 ran: the slot still has correction headroom.
            self.assertEqual(s_slot_capacity(chain.policy, proposal, project(chain.policy, records, []))["stops"], [])
            self.assertEqual(chain.dispatch(records, f"d{number}")["retry_reservation"]["category"], "correction")
        view = replay(chain.policy, records)
        slot = view["slots"]["s"]
        # Seven dispatches ran; the verified environment rerun consumed no execution and no correction.
        self.assertEqual((slot["dispatches"], slot["executions"], slot["corrections"], slot["infrastructure"]),
                         (7, 6, 5, 1))
        self.assertEqual(view["workflow_recovery"], 6)
        capacity = s_slot_capacity(chain.policy, proposal, project(chain.policy, records, []))
        self.assertEqual(capacity["stops"], ["slot_exhausted"])
        with self.assertRaises(CheckError) as stop:
            chain.dispatch(records, "d8")
        self.assertEqual(stop.exception.code, "core_retry_budget_exhausted")
        self.assertIn("max_delivery_corrections: 5/5", str(stop.exception))

    def test_slice3_vp003_one_exact_grant_runs_correction_six_and_restops_before_seven(self):
        from knowledge_correction_lineage import project
        from knowledge_retry_policy import limits, replay, s_slot_capacity
        chain = self.chain()
        records = []
        for number in range(6):
            chain.dispatch(records, f"d{number}")
        with self.assertRaises(CheckError):
            chain.dispatch(records, "d6")
        # A grant that omits E/D headroom is not a valid vector and changes nothing.
        thin = chain.fork()
        thin.grant(records, "thin", chain.slot_rows("s", max_delivery_corrections=(5, 6)))
        with self.assertRaises(CheckError) as thin_refused:
            thin.view(records)
        self.assertIn("headroom", str(thin_refused.exception))
        # An unconfirmed grant is refused as well.
        for label, kwargs in (("unconfirmed", {"confirmed": False}), ("stale window", {"stale_window": True})):
            attempt = chain.fork()
            attempt.grant(records, "grant-" + label.replace(" ", "-"),
                          chain.slot_rows("s", max_delivery_corrections=(5, 6), max_execution_attempts=(7, 8),
                                          max_dispatches_per_slot=(10, 11)), **kwargs)
            with self.assertRaises(CheckError):
                attempt.view(records)
        rows = chain.slot_rows("s", max_delivery_corrections=(5, 6), max_execution_attempts=(7, 8),
                               max_dispatches_per_slot=(10, 11))
        chain.grant(records, "grant-c6", rows)
        view = chain.view(records)
        self.assertEqual(view["limits"]["slot"]["s"], {"max_delivery_corrections": 6, "max_execution_attempts": 8,
                                                        "max_dispatches_per_slot": 11})
        capacity = s_slot_capacity(chain.policy, {"slot_id": "s", "role": "tester", "category": "correction"}, view)
        self.assertEqual(capacity["stops"], [])
        # Pin and unrelated scope are untouched by the grant.
        self.assertEqual(limits(chain.policy, "tester")["max_delivery_corrections"], 5)
        self.assertEqual(view["workflow_spend"], 5)
        sixth = chain.dispatch(records, "d6")
        self.assertEqual(sixth["attempt"], 7)
        self.assertEqual(sixth["retry_reservation"]["category"], "correction")
        view = replay(chain.policy, records, extensions=chain.grants)
        self.assertEqual((view["slots"]["s"]["corrections"], view["slots"]["s"]["executions"]), (6, 7))
        # The grant is one-use: correction seven re-stops at the new bound.
        with self.assertRaises(CheckError) as restop:
            chain.dispatch(records, "d7")
        self.assertEqual(restop.exception.code, "core_retry_budget_exhausted")
        self.assertIn("max_delivery_corrections: 6/6", str(restop.exception))
        # A foreign slot keeps the original bounds.
        other = chain.dispatch(records, "other-slot", slot="other")
        self.assertEqual(other["retry_reservation"]["category"], "initial")

    # -- VP-005 ---------------------------------------------------------------------------
    def test_slice3_vp005_one_root_asks_after_three_runs_four_and_five_and_restops_around_one_grant(self):
        from knowledge_retry_policy import replay
        chain = self.chain()
        records = []
        root, _ = chain.classify(records, "classify", "one-root")
        chain.dispatch(records, "d0", slot="initial")
        for number in (1, 2):
            chain.dispatch(records, f"c{number}", slot=f"s{number}", roots=(root,))
            view = chain.view(records)
            # No one-root prompt at two rounds; a single root never latches the observation window.
            self.assertEqual((view["roots"][root]["rounds"], view["stop_reasons"], view["streak"]),
                             (number, [], 0))
        chain.dispatch(records, "c3", slot="s3", roots=(root,))
        view = chain.view(records)
        self.assertEqual((view["roots"][root]["rounds"], view["stop_reasons"], view["pending_checkpoint_root_ids"]),
                         (3, ["root_checkpoint"], [root]))
        # Ask: the fourth dispatch cannot be admitted before the reply.
        blocked = list(records)
        chain.dispatch(blocked, "c4-early", slot="s4", roots=(root,))
        with self.assertRaises(CheckError) as stop:
            chain.view(blocked)
        self.assertIn("root_checkpoint", str(stop.exception))
        # One reply admits the next dispatch; four and five actually run and spend.
        chain.continuation(records, "continue-3")
        window = chain.view(records)
        self.assertEqual((window["window"], window["stop_reasons"]), (1, []))
        # A duplicate or stale reply opens no extra window.
        replay_reply = chain.fork()
        replay_reply.continuation(records, "continue-3-again", window=window["window_id"], covered=[])
        with self.assertRaises(CheckError):
            replay_reply.view(records)
        stale = chain.fork()
        stale.continuation(records, "continue-stale", window="stale-window")
        with self.assertRaises(CheckError):
            stale.view(records)
        for number in (4, 5):
            chain.dispatch(records, f"c{number}", slot=f"s{number}", roots=(root,))
            view = chain.view(records)
            self.assertEqual(view["roots"][root]["rounds"], number)
        # Ask before six: the cap is exhausted and acknowledgment cannot clear it.
        self.assertEqual(view["stop_reasons"], ["root_exhausted"])
        late = list(records)
        chain.dispatch(late, "c6-early", slot="s6", roots=(root,))
        with self.assertRaises(CheckError):
            chain.view(late)
        acknowledged = chain.fork()
        acknowledged.continuation(records, "ack-exhausted", covered=[])
        with self.assertRaises(CheckError):
            acknowledged.view(records)
        # One grant of the root cap lets six run, then the root re-stops before seven.
        chain.grant(records, "grant-root", [chain.root_row(root, 5, 6)])
        self.assertEqual(chain.view(records)["roots"][root]["cap"], 6)
        chain.dispatch(records, "c6", slot="s6", roots=(root,))
        view = chain.view(records)
        self.assertEqual((view["roots"][root]["rounds"], view["stop_reasons"]), (6, ["root_exhausted"]))
        self.assertEqual(view["workflow_spend"], 6)
        self.assertEqual(replay(chain.policy, records, extensions=chain.grants)["workflow_recovery"], 6)

    def test_slice3_vp005_no_progress_window_stops_on_two_nondecreases_and_resets_on_decrease(self):
        chain = self.chain()
        records = []
        a, _ = chain.classify(records, "classify-a", "obligation-a")
        b, _ = chain.classify(records, "classify-b", "obligation-b")
        chain.dispatch(records, "d0", slot="initial")
        # Two open roots, alternating targets: two nondecreasing rounds latch before either root reaches three.
        chain.dispatch(records, "c1", slot="s1", roots=(a,))
        self.assertEqual((chain.view(records)["streak"], chain.view(records)["stop_reasons"]), (1, []))
        # A verified environment rerun is not a progress observation: the streak does not advance.
        environment = chain.environment()
        chain.dispatch(records, "env", slot="s1", outcome=environment["outcome"],
                       disposition=environment["disposition"],
                       infrastructure_evidence=environment["infrastructure_evidence"])
        self.assertEqual((chain.view(records)["streak"], chain.view(records)["stop_reasons"]), (1, []))
        chain.dispatch(records, "c2", slot="s2", roots=(b,))
        view = chain.view(records)
        self.assertEqual((view["streak"], view["latched"], view["stop_reasons"]), (2, True, ["no_progress"]))
        self.assertEqual((view["roots"][a]["rounds"], view["roots"][b]["rounds"]), (1, 1))
        blocked = list(records)
        chain.dispatch(blocked, "c3-early", slot="s3", roots=(a,))
        with self.assertRaises(CheckError):
            chain.view(blocked)
        # One reply admits the next dispatch; two further nondecreases re-stop.
        chain.continuation(records, "continue-window")
        view = chain.view(records)
        self.assertEqual((view["window"], view["streak"], view["stop_reasons"]), (1, 0, []))
        chain.dispatch(records, "c3", slot="s3", roots=(a,))
        self.assertEqual(chain.view(records)["stop_reasons"], [])
        chain.dispatch(records, "c4", slot="s4", roots=(b,))
        view = chain.view(records)
        self.assertEqual((view["stop_reasons"], view["roots"][a]["rounds"], view["roots"][b]["rounds"]),
                         (["no_progress"], 2, 2))
        # A decrease to one open root breaks the streak; at one root only checkpoint and caps apply.
        chain = self.chain()
        records = []
        a, _ = chain.classify(records, "classify-a", "obligation-a")
        b, _ = chain.classify(records, "classify-b", "obligation-b")
        chain.dispatch(records, "d0", slot="initial")
        chain.dispatch(records, "c1", slot="s1", roots=(a,))
        self.assertEqual(chain.view(records)["streak"], 1)
        chain.dispatch(records, "fix-a", slot="s2", roots=(a,), outcome="accepted", disposition="accepted")
        view = chain.view(records)
        self.assertEqual((view["open_roots"], view["streak"], view["stop_reasons"]), ([b], 0, []))
        chain.dispatch(records, "c3", slot="s3", roots=(b,))
        chain.dispatch(records, "c4", slot="s4", roots=(b,))
        self.assertEqual((chain.view(records)["streak"], chain.view(records)["stop_reasons"]), (0, []))
        # A newly opened third root is a nondecrease and keeps counting.
        chain = self.chain()
        records = []
        a, _ = chain.classify(records, "classify-a", "obligation-a")
        b, _ = chain.classify(records, "classify-b", "obligation-b")
        chain.dispatch(records, "d0", slot="initial")
        chain.dispatch(records, "c1", slot="s1", roots=(a,))
        chain.classify(records, "classify-c", "obligation-c")
        chain.dispatch(records, "c2", slot="s2", roots=(b,))
        self.assertEqual(chain.view(records)["stop_reasons"], ["no_progress"])

    def test_slice3_vp005_coincident_checkpoint_and_window_ask_once(self):
        chain = self.chain()
        records = []
        a, _ = chain.classify(records, "classify-a", "obligation-a")
        b, _ = chain.classify(records, "classify-b", "obligation-b")
        chain.dispatch(records, "d0", slot="initial")
        chain.dispatch(records, "c1", slot="s1", roots=(a,))
        chain.dispatch(records, "c2", slot="s2", roots=(a,))
        self.assertEqual(chain.view(records)["stop_reasons"], ["no_progress"])
        chain.continuation(records, "continue-first")
        chain.dispatch(records, "c3", slot="s3", roots=(b,))
        chain.dispatch(records, "c4", slot="s4", roots=(a,))
        view = chain.view(records)
        # Both reasons coincide on one frontier: one stop lists both and one reply covers them.
        self.assertEqual(view["stop_reasons"], ["no_progress", "root_checkpoint"])
        self.assertEqual(view["pending_checkpoint_root_ids"], [a])
        partial = chain.fork()
        partial.continuation(records, "continue-partial", covered=[])
        with self.assertRaises(CheckError):
            partial.view(records)
        chain.continuation(records, "continue-both")
        view = chain.view(records)
        self.assertEqual((view["stop_reasons"], view["window"], view["streak"], view["roots"][a]["acked"]),
                         ([], 2, 0, True))
        # Replay of the same reply opens no extra window.
        again = chain.fork()
        again.events.append(dict(again.events[-1]))
        with self.assertRaises(CheckError):
            again.view(records)
        self.assertEqual(chain.view(records)["window"], 2)

    # -- VP-006 ---------------------------------------------------------------------------
    def test_slice3_vp006_workflow_total_is_single_fifteen_and_each_grant_permits_only_its_increment(self):
        from knowledge_retry_policy import replay
        chain = self.chain()
        records = []
        def correct(number, *, close=True):
            # A grant is only valid against a non-accepted frontier, so the corrections that precede
            # a grant leave their own root open; every other repair resolves its root.
            root, _ = chain.classify(records, f"classify-{number}", f"fix-{number}")
            chain.dispatch(records, f"c{number}", slot=f"slot-{number}", roots=(root,),
                           outcome="accepted" if close else "failed", disposition="accepted")
        for number in range(1, 15):
            correct(number)
        correct(15, close=False)
        view = chain.view(records)
        self.assertEqual(view["workflow_spend"], 15)
        self.assertEqual(len(view["open_roots"]), 1)
        # Single limit of fifteen: sixteen asks; there is no residual twenty-dispatch cap.
        with self.assertRaises(CheckError) as stop:
            chain.dispatch(list(records), "c16-early", slot="slot-16",
                           roots=(chain.classify(list(records), "classify-16", "fix-16", append=False)[0],))
        self.assertEqual(stop.exception.code, "core_retry_budget_exhausted")
        self.assertIn("max_recovery_dispatches_per_workflow: 15/15", str(stop.exception))
        chain.grant(records, "grant-plus-one", [chain.workflow_row(15, 16)])
        self.assertEqual(chain.view(records)["limits"]["workflow"], {"max_recovery_dispatches_per_workflow": 16})
        correct(16, close=False)
        self.assertEqual(replay(chain.policy, records, extensions=chain.grants)["workflow_recovery"], 16)
        with self.assertRaises(CheckError):
            chain.dispatch(list(records), "c17-early", slot="slot-17",
                           roots=(chain.classify(list(records), "classify-17", "fix-17", append=False)[0],))
        # A second, larger grant crosses twenty; the next stop is the new bound, not twenty.
        chain.grant(records, "grant-plus-five", [chain.workflow_row(16, 21)])
        for number in range(17, 22):
            correct(number)
        view = chain.view(records)
        self.assertEqual(view["workflow_spend"], 21)
        with self.assertRaises(CheckError) as final:
            chain.dispatch(list(records), "c22-early", slot="slot-22",
                           roots=(chain.classify(list(records), "classify-22", "fix-22", append=False)[0],))
        self.assertIn("max_recovery_dispatches_per_workflow: 21/21", str(final.exception))
        # Pin and per-scope allowances are untouched by either grant.
        self.assertEqual(chain.policy["effective"]["max_recovery_dispatches_per_workflow"], 15)

    # -- Review remediation 1 companions (fold level; the decisive proof is the real-lifecycle C check) --------
    def test_rr1_vp003_accepted_predecessor_permits_exactly_one_default_total_grant(self):
        """CR-003: an accepted frontier at the exhausted default total of fifteen accepts 15 -> 16, and only that."""
        from knowledge_retry_policy import replay
        chain = self.chain()
        records = []
        for number in range(1, 16):
            root, _ = chain.classify(records, f"classify-{number}", f"fix-{number}")
            chain.dispatch(records, f"c{number}", slot=f"slot-{number}", roots=(root,),
                           outcome="accepted", disposition="accepted")
        self.assertEqual(records[-1][1]["outcome"], "accepted")          # the predecessor is accepted
        before = chain.view(records)
        self.assertEqual((before["workflow_spend"], before["open_roots"]), (15, []))
        # Controls: an unneeded grant (total not exhausted) and an unconfirmed grant refuse; nothing is applied.
        for label, kwargs, rows, prefix in (("unneeded", {}, [chain.workflow_row(15, 16)], records[:-1]),
                                            ("unconfirmed", {"confirmed": False}, [chain.workflow_row(15, 16)], records)):
            attempt = chain.fork()
            attempt.grant(prefix, "bad-" + label, rows, **kwargs)
            with self.assertRaises(CheckError, msg=label):
                attempt.view(prefix)
        self.assertEqual(chain.view(records), before)
        chain.grant(records, "grant-accepted", [chain.workflow_row(15, 16)])
        view = chain.view(records)                                        # fold replays the grant at the accepted frontier
        self.assertEqual(view["limits"]["workflow"], {"max_recovery_dispatches_per_workflow": 16})
        self.assertEqual(view["workflow_spend"], 15)
        self.assertEqual(replay(chain.policy, records, extensions=chain.grants)["workflow_recovery"], 15)
        self.assertEqual(chain.policy["effective"]["max_recovery_dispatches_per_workflow"], 15)   # pin unchanged
        # The one added unit is usable once, then the new bound stops.
        root, _ = chain.classify(records, "classify-16", "fix-16")
        chain.dispatch(records, "c16", slot="slot-16", roots=(root,), outcome="accepted", disposition="accepted")
        self.assertEqual(replay(chain.policy, records, extensions=chain.grants)["workflow_recovery"], 16)
        with self.assertRaises(CheckError):
            chain.dispatch(list(records), "c17-early", slot="slot-17",
                           roots=(chain.classify(list(records), "classify-17", "fix-17", append=False)[0],))

    def test_rr1_vp007_default_root_and_slot_exhaustion_need_one_complete_vector(self):
        """CR-007: root 5/5 and slot C 5/5 stop together; only 5->6 with E=8, D=11 clears both for one action."""
        chain = self.chain()
        records = []
        root, _ = chain.classify(records, "classify", "tight-root")
        chain.dispatch(records, "d0")
        for number in range(1, 6):
            if number == 4:
                chain.continuation(records, "continue-checkpoint")
            chain.dispatch(records, f"c{number}", roots=(root,))
        view = chain.view(records)
        self.assertEqual(view["roots"][root]["rounds"], 5)
        self.assertEqual(view["stop_reasons"], ["root_exhausted"])        # projection alone omits the slot stop
        from knowledge_correction_lineage import action_stops
        owner = {"slot_id": "s", "role": "tester", "dispatch_id": "c5"}
        self.assertEqual(action_stops(chain.policy, view, owner), ["root_exhausted", "slot_exhausted"])
        before = chain.view(records)
        slot_full = chain.slot_rows("s", max_delivery_corrections=(5, 6), max_execution_attempts=(7, 8),
                                    max_dispatches_per_slot=(10, 11))
        for label, rows in (("root only", [chain.root_row(root, 5, 6)]),
                            ("slot without headroom", [chain.root_row(root, 5, 6),
                                                       *chain.slot_rows("s", max_delivery_corrections=(5, 6))]),
                            ("slot only", slot_full)):
            attempt = chain.fork()
            attempt.grant(records, "bad-" + label.replace(" ", "-"), rows)
            with self.assertRaises(CheckError, msg=label):
                attempt.view(records)
            self.assertEqual(chain.view(records), before)
        chain.grant(records, "complete", [chain.root_row(root, 5, 6), *slot_full])
        cleared = chain.view(records)
        self.assertEqual(cleared["limits"]["root"], {root: 6})
        chain.dispatch(records, "c6", roots=(root,))
        after = chain.view(records)
        self.assertEqual((after["roots"][root]["rounds"], after["slot_spend"]["s"]["corrections"]), (6, 6))
        owner["dispatch_id"] = "c6"
        self.assertEqual(action_stops(chain.policy, after, owner), ["root_exhausted", "slot_exhausted"])
        with self.assertRaises(CheckError):                               # the vector bought exactly one further action
            chain.dispatch(list(records), "c7", roots=(root,))

    def test_slice3_vp006_compound_grant_clears_simultaneous_limits_and_invalid_grants_change_nothing(self):
        chain = self.chain(workflow_overrides={"max_recovery_dispatches_per_workflow": 2, "max_root_rounds": 2,
                                               "root_checkpoint": 1, "max_delivery_corrections": 2})
        records = []
        root, _ = chain.classify(records, "classify", "tight-root")
        other, _ = chain.classify(records, "classify-other", "untouched-root")
        chain.dispatch(records, "d0")
        chain.dispatch(records, "c1", roots=(root,))
        self.assertEqual(chain.view(records)["stop_reasons"], ["root_checkpoint"])
        chain.continuation(records, "continue")
        chain.dispatch(records, "c2", roots=(root,))
        view = chain.view(records)
        for reason in ("root_exhausted", "workflow_exhausted"):
            self.assertIn(reason, view["stop_reasons"])
        before = chain.view(records)
        full = [chain.root_row(root, 2, 3), chain.workflow_row(2, 3),
                *chain.slot_rows("s", max_delivery_corrections=(2, 3))]
        # A partial grant leaves a hard stop in place and is refused without effect.
        for label, rows, kwargs in (
                ("slot only", chain.slot_rows("s", max_delivery_corrections=(2, 3)), {}),
                ("root only", [chain.root_row(root, 2, 3)], {}),
                ("unconfirmed", full, {"confirmed": False}),
                ("stale window", full, {"stale_window": True})):
            attempt = chain.fork()
            attempt.grant(records, "bad-" + label.replace(" ", "-"), rows, **kwargs)
            with self.assertRaises(CheckError, msg=label):
                attempt.view(records)
            self.assertEqual(chain.view(records), before)
        # One precise compound approval clears every simultaneous limit once.
        chain.grant(records, "compound", full)
        after = chain.view(records)
        self.assertEqual((after["roots"][root]["cap"], after["roots"][other]["cap"]), (3, 2))
        self.assertEqual(after["limits"]["workflow"], {"max_recovery_dispatches_per_workflow": 3})
        self.assertEqual(after["limits"]["slot"]["s"], {"max_delivery_corrections": 3})
        self.assertNotIn("workflow_exhausted", after["stop_reasons"])
        self.assertNotIn("root_exhausted", after["stop_reasons"])
        chain.dispatch(records, "c3", roots=(root,))
        final = chain.view(records)
        for reason in ("root_exhausted", "workflow_exhausted"):
            self.assertIn(reason, final["stop_reasons"])
        # The same compound request replayed is a conflict, never a second grant.
        replayed = chain.fork()
        replayed.events.append(dict(replayed.events[-1]))
        with self.assertRaises(CheckError):
            replayed.view(records)

    def test_slice3_vp006_redirect_retains_spend_and_waiting_or_deciding_nothing_mutates_state(self):
        chain = self.chain()
        records = []
        root, _ = chain.classify(records, "classify", "redirected")
        chain.dispatch(records, "d0")
        chain.dispatch(records, "c1", roots=(root,))
        before = chain.view(records)
        chain.redirect(records, "redirect")
        after = chain.view(records)
        for key in ("workflow_spend", "root_spend", "slot_spend", "open_roots", "streak", "latched"):
            self.assertEqual(after[key], before[key], key)
        self.assertEqual(after["sequence"], before["sequence"] + 1)
        # Waiting (no decision) is a pure read: the projection is identical on every reopen.
        self.assertEqual(chain.view(records), after)

    # -- VP-012 ---------------------------------------------------------------------------
    def test_slice3_vp012_reservation_is_charged_from_arm_pending_stays_reserved_until_settlement(self):
        chain = self.chain()
        records = []
        root, _ = chain.classify(records, "classify", "crash-root")
        chain.dispatch(records, "d0", slot="initial")
        # Before arm: nothing exists, so nothing is charged.
        before = chain.view(records)
        self.assertEqual((before["workflow_spend"], before["root_spend"][root], before["pending"]), (0, 0, []))
        # After reservation (the arm): charged once, still reserved.
        pending = list(records)
        armed = chain.dispatch(pending, "d1", slot="s1", roots=(root,))
        armed_pair = pending.pop()
        reserved = chain.view(records, pending=armed)
        self.assertEqual((reserved["workflow_spend"], reserved["root_spend"][root], reserved["pending"]),
                         (1, 1, ["d1"]))
        self.assertEqual(reserved["slot_spend"]["s1"]["reserved"], 1)
        # Interrupted and reopened: the same pending state folds to the same projection (no second charge).
        self.assertEqual(chain.view(records, pending=armed), reserved)
        # After child start: a started nested correction child is charged once under its parent, still pending.
        child = {"dispatch_id": "d1-c1", "index": 1, "slot_id": "s1", "role": "tester", "state": "TESTING",
                 "intent_digest": "b" * 64, "roots": [root], "outcome": None}
        started = chain.view(records, pending=armed, children={"d1": [child]})
        self.assertEqual((started["workflow_spend"], started["root_spend"][root]), (2, 2))
        self.assertEqual(sorted(started["pending"]), ["d1", "d1-c1"])
        self.assertEqual(chain.view(records, pending=armed, children={"d1": [child]}), started)
        # After settlement: reservations resolve and spend is neither refunded nor duplicated.
        records.append(armed_pair)
        settled = chain.view(records, children={"d1": [{**child, "outcome": "correction_failed"}]})
        self.assertEqual((settled["workflow_spend"], settled["root_spend"][root], settled["pending"]), (2, 2, []))
        self.assertEqual(settled["slot_spend"]["s1"]["reserved"], 0)
        self.assertEqual(settled["slot_spend"]["s1"]["executions"], 2)
        # A verified absence settles the parent without refunding its charge.
        absent = chain.fork()
        records2 = list(records[:1])
        absent.dispatch(records2, "n1", slot="s2", roots=(root,), outcome="not_started",
                        disposition="not_delivered", claim={"ref": "claim"},
                        native_lifecycle={"status": "vetoed", "veto": {"ref": "veto"}})
        view = absent.view(records2)
        self.assertEqual((view["workflow_spend"], view["root_spend"][root], view["slot_spend"]["s2"]["executions"]),
                         (1, 1, 0))
        # A stale or competing arm of an already reserved dispatch identity is refused, never duplicated.
        with self.assertRaises(CheckError):
            chain.view(records, pending=armed)

    def test_slice3_vp012_exact_replay_is_inert_and_altered_or_competing_events_conflict(self):
        from knowledge_correction_lineage import event_digest, record_event
        chain = self.chain()
        records = []
        first, first_event = chain.classify(records, "classify-1", "obligation-1")
        base = list(chain.events)
        projection = record_event(chain.policy, [], base[0], chain.resolve)
        # Exact replay of the committed event returns the same single committed effect.
        self.assertEqual(record_event(chain.policy, base, base[0], chain.resolve), projection)
        self.assertEqual(record_event(chain.policy, base, base[0], chain.resolve)["sequence"], 1)
        # The same identity with an altered digest is a conflict, never an overwrite.
        for field, value in (("payload_digest", "0" * 64), ("evidence", [])):
            with self.assertRaises(CheckError):
                record_event(chain.policy, base, {**base[0], field: value}, chain.resolve)
        # A competing writer's event for the same position or an altered request cannot fabricate history.
        second = chain.fork()
        second.classify(records, "classify-2", "obligation-2")
        accepted = second.events[1]
        self.assertEqual(record_event(chain.policy, base, accepted, second.resolve)["sequence"], 2)
        stale = {**accepted, "previous_digest": "0" * 64}
        with self.assertRaises(CheckError):
            record_event(chain.policy, base, stale, second.resolve)
        rival = {**accepted, "event_id": "event-rival", "request_id": "classify-1"}
        with self.assertRaises(CheckError):
            record_event(chain.policy, base, rival, second.resolve)
        self.assertEqual(event_digest(base[0]), event_digest(second.events[0]))

    # -- VP-004 ---------------------------------------------------------------------------
    def test_slice3_vp004_post_retry_exception_needs_unchanged_authority_and_a_prior_accepted_writer(self):
        from knowledge_core import s_post_retry_eligible
        intent = "b" * 64
        s_identity = {"contract_profile": "knowledge-core/flex-v2"}
        writer = ({"dispatch_id": "writer", "intent_digest": intent, "role": "implementer", "state": "IMPLEMENTATION"},
                  {"outcome": "accepted"})
        failed = {"outcome": "failed", "return_disposition": "accepted", "return": "r", "acceptance": "a",
                  "receipt": "x", "claim": "c"}
        def tester(did, resolution, **changes):
            return ({"dispatch_id": did, "intent_digest": intent, "role": "tester", "state": "TESTING", **changes}, resolution)
        first = tester("t1", failed)
        records = [writer, first]
        def eligible(attempt, prior, history=records, *, identity=s_identity, role="tester", stage="TESTING",
                     digest=intent, writer_id="writer"):
            return s_post_retry_eligible(identity, attempt, role, stage, digest, writer_id, history, prior)
        # Independent of the ordinal: the exception holds at ordinals two and beyond.
        for ordinal in (2, 3, 4, 6):
            self.assertTrue(eligible(ordinal, [first]), ordinal)
        self.assertFalse(eligible(1, [first]))
        # Changed scope/verification/approval shows as a changed intent, writer or role: never eligible.
        self.assertFalse(eligible(3, [first], digest="c" * 64))
        self.assertFalse(eligible(3, [first], writer_id="later-writer"))
        self.assertFalse(eligible(3, [first], role="implementer"))
        self.assertFalse(eligible(3, [first], stage="CODE_REVIEW"))
        # Abandonment alone or no predecessor creates no exception.
        self.assertFalse(eligible(3, []))
        # A writer accepted only after the failed tester does not justify it.
        self.assertFalse(eligible(3, [first], [first, writer]))
        # Rejected return, recovery-only history, unknown terminal and incomplete claim never qualify.
        rejected = tester("t2", {**failed, "return_disposition": "rejected"})
        recovery = tester("t3", {"outcome": "interrupted", "return_disposition": "not_delivered",
                                 "infrastructure_evidence": {"ref": "v"}})
        unknown = tester("t4", {"outcome": "failed", "return_disposition": "accepted"})
        for other in (rejected, recovery, unknown):
            self.assertFalse(eligible(3, [other], [writer, other]), other[0]["dispatch_id"])
        # Unprofiled identities keep their own rule.
        for identity in ({},):
            self.assertFalse(eligible(3, [first], identity=identity), identity)

    def test_slice3_vp004_category_stops_are_independent_and_each_grant_permits_exactly_one_more(self):
        from knowledge_retry_policy import replay
        # Task retry allowance T=1: a genuinely failed accepted return retries once, not as a correction.
        chain = self.chain()
        records = []
        chain.dispatch(records, "t0", outcome="failed", disposition="accepted")
        retry = chain.dispatch(records, "t1", outcome="failed", disposition="accepted")
        self.assertEqual(retry["retry_reservation"]["category"], "task_retry")
        with self.assertRaises(CheckError) as task_stop:
            chain.dispatch(records, "t2", outcome="failed", disposition="accepted")
        self.assertIn("max_task_retries: 1/1", str(task_stop.exception))
        slot = replay(chain.policy, records)["slots"]["s"]
        self.assertEqual((slot["task_retries"], slot["corrections"], slot["executions"]), (1, 0, 2))
        # A targeted failed-test repair spends a correction, not the task-retry allowance.
        chain = self.chain()
        records = []
        root, _ = chain.classify(records, "classify", "failed-test")
        chain.dispatch(records, "t0", outcome="failed", disposition="accepted")
        repair = chain.dispatch(records, "fix", roots=(root,), outcome="failed", disposition="accepted")
        self.assertEqual(repair["retry_reservation"]["category"], "correction")
        slot = replay(chain.policy, records)["slots"]["s"]
        self.assertEqual((slot["task_retries"], slot["corrections"]), (0, 1))
        # Verified infrastructure replacements: two I charges consume total, never C, E or progress.
        chain = self.chain()
        records = []
        environment = chain.environment()
        chain.dispatch(records, "i0", outcome=environment["outcome"], disposition=environment["disposition"],
                       infrastructure_evidence=environment["infrastructure_evidence"])
        for number in (1, 2):
            chain.dispatch(records, f"i{number}", outcome=environment["outcome"], disposition=environment["disposition"],
                           infrastructure_evidence=environment["infrastructure_evidence"])
        view = replay(chain.policy, records)
        slot = view["slots"]["s"]
        self.assertEqual((slot["infrastructure"], slot["corrections"], slot["executions"]), (2, 0, 0))
        self.assertEqual(view["workflow_recovery"], 2)
        with self.assertRaises(CheckError) as infra_stop:
            chain.dispatch(records, "i3", outcome=environment["outcome"], disposition=environment["disposition"],
                           infrastructure_evidence=environment["infrastructure_evidence"])
        self.assertIn("max_infrastructure_retries: 2/2", str(infra_stop.exception))
        # Grant I+1 (with D headroom): the next replacement runs once and the category re-stops.
        chain.grant(records, "grant-i", chain.slot_rows("s", max_infrastructure_retries=(2, 3),
                                                       max_dispatches_per_slot=(10, 11)))
        chain.view(records)
        chain.dispatch(records, "i3", outcome=environment["outcome"], disposition=environment["disposition"],
                       infrastructure_evidence=environment["infrastructure_evidence"])
        self.assertEqual(replay(chain.policy, records, extensions=chain.grants)["slots"]["s"]["infrastructure"], 3)
        with self.assertRaises(CheckError) as again:
            chain.dispatch(records, "i4", outcome=environment["outcome"], disposition=environment["disposition"],
                           infrastructure_evidence=environment["infrastructure_evidence"])
        self.assertIn("max_infrastructure_retries: 3/3", str(again.exception))
        # Verified absence (no start): releases E only; D and the workflow total stay consumed; N stops at one.
        chain = self.chain()
        records = []
        veto = {"outcome": "not_started", "disposition": "not_delivered", "claim": {"ref": "claim"},
                "native_lifecycle": {"status": "vetoed", "veto": {"ref": "veto"}}}
        chain.dispatch(records, "n0", outcome=veto["outcome"], disposition=veto["disposition"],
                       claim=veto["claim"], native_lifecycle=veto["native_lifecycle"])
        replacement = chain.dispatch(records, "n1", outcome="failed", disposition="accepted")
        self.assertEqual(replacement["retry_reservation"]["category"], "no_start")
        slot = replay(chain.policy, records)["slots"]["s"]
        self.assertEqual((slot["dispatches"], slot["executions"], slot["no_start"]), (2, 1, 1))
        # Unclaimed no-start or an unknown terminal result never refunds the execution.
        chain = self.chain()
        records = []
        chain.dispatch(records, "u0", outcome="not_started", disposition="not_delivered")
        self.assertEqual(replay(chain.policy, records)["slots"]["s"]["executions"], 1)
        chain.dispatch(records, "u1", outcome="failed", disposition="accepted",
                       native_lifecycle={"status": "failed"})
        self.assertEqual(replay(chain.policy, records)["slots"]["s"]["executions"], 2)


if __name__ == "__main__":
    unittest.main()
