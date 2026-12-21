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
from check_knowledge_targets import CheckError, digest_bytes
from knowledge_bootstrap import canonical_bytes


def publish_update(root, state_ref, expected, operation, request):
    from knowledge_operations import _scaffold_authority
    with _scaffold_authority(Path(root).resolve()):
        return activation.publish_update(root, state_ref, expected, operation, request)


class ActivationTests(unittest.TestCase):
    def kgf_accept(self, description, fn, *args, **kwargs):
        """Run approved accepting behavior; an unexpected refusal is a failed assertion."""
        try:
            return fn(*args, **kwargs)
        except CheckError as exc:
            self.fail(f"{description} was refused: {exc}")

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
                verify_preparation_accounting(root,{"new":{"path":"src/a.py"}},manifest,[])
            target={"path":"src/a.py","disposition":"cleanup","report_ref":"report.md"}
            verify_preparation_accounting(root,{"old":target},manifest,[])
            with self.assertRaisesRegex(CheckError,"report differs"):
                verify_preparation_accounting(root,{"old":{**target,"report_ref":"other.md"}},manifest,[])
            with self.assertRaisesRegex(CheckError,"fragment differs"):
                verify_preparation_accounting(root,{"old":{**target,"report_fragment":"other"}},manifest,[])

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

    def test_vp002_publish_operations_drop_removed_actions_and_keep_generic_recovery_facts(self):
        """VP-002 / P2-T4: only terminal, partial and lease recovery operations remain; redeliver, index-result
        and the correction child are not public publication operations."""
        from knowledge_request_validation import PUBLISH_OPERATIONS
        for removed in ("redeliver", "index-result", "correction-arm", "correction-claim",
                        "correction-commit", "uncorrectable"):
            with self.subTest(removed=removed):
                self.assertNotIn(removed, PUBLISH_OPERATIONS)
        for kept in ("finalize-return", "no-start", "interrupted", "record-partial", "recover-lease",
                     "recover-parent", "recover-writer", "recover-lock", "recover-orphan-arm", "request-stop"):
            with self.subTest(kept=kept):
                self.assertIn(kept, PUBLISH_OPERATIONS)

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
        # The first committed publication installs the projection envelope lazily; every
        # other pre-existing field must still be preserved exactly.
        from knowledge_projection import ENVELOPE_FIELDS
        owned = {"staging_amendments", *ENVELOPE_FIELDS}
        self.assertEqual({key: value for key, value in updated.items() if key not in owned},
                         {key: value for key, value in k.items() if key not in owned})
        self.assertEqual(set(updated) - set(k), set(ENVELOPE_FIELDS))
        self.assertEqual(updated["publication_seq"], 1)
        self.assertEqual(len(updated["publications"]), 1)
        published = updated["publications"][0]
        self.assertEqual(published["publication_seq"], 1)
        self.assertIn(amendment, [fact["ref"] for fact in published["facts"]])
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


# Generic default-v6 amended-schedule admission (transferred from the retired Harness admission suite).
import test_knowledge_core as core_admission  # noqa: E402


class DefaultV6AmendedScheduleTests(core_admission.DefaultV6AdmissionFixture):
    def test_vp008_amended_schedule_prepares_arms_claims_and_commits_added_pre_retry(self):
        """VP-008: a verified amendment admits and settles the added PRE ID with approval unchanged.

        Real amendment publication, prepare, arm, claim and commit run, and the amended-schedule
        pending decision is asserted. The reconcile receipt content itself is the fixture stub.
        """
        import argparse
        import copy
        import shutil
        from check_knowledge_targets import canonical_digest
        from check_result_contract import build_report
        from harness_evidence_fixture import MODEL, PREFIX, SCRIPTS, STATE_REF, WORKFLOW
        from knowledge_core import pointer
        from knowledge_staging_schedule import APPROVAL, CONTRACT
        from knowledge_stage_evidence import validate_tester_delivery
        from test_check_result_contract import DATA_REL, build_dispatch, build_evidence, build_result
        import knowledge_core as core
        self.change_phase("PRE_IMPLEMENT_TESTING", "tester")
        self.preflight = {"outcome": "pending", "pending": [{"code": "target_doc_pending"}],
                          "findings": [], "transition_authorized": False}
        state = self.state()
        knowledge = self.knowledge(state)
        original_schedule = copy.deepcopy(self.intent["staging_schedule"])
        self.intent.update(contract="knowledge-intent/v2", workflow_id=WORKFLOW)
        amended = {"writer_dispatch_id": original_schedule["writer_dispatch_id"],
                   "before_writer_dispatch_ids": [*original_schedule["before_writer_dispatch_ids"], "P2"]}
        intent = self.store("fixture-intent-amended", self.intent)
        bind_revision = "b" * 64
        provenance = self.store("fixture-provenance-amended", {
            "intent": intent,
            "authorization": {"operation_id": f"{WORKFLOW}:bind-{bind_revision}", "revision": bind_revision}})
        before = (self.root / STATE_REF).read_bytes()
        full_dispatch = build_dispatch(workflow_id=WORKFLOW, dispatch_id="P2",
            current_state="PRE_IMPLEMENT_TESTING", agent="tester", variant="tester.pre",
            allowed_events=["baseline_ready", "pre_testing_blocked"],
            mutation_boundary={"ownership": "test_only", "write_intent": "test_artifacts",
                               "baseline_required": True})
        full_dispatch["agent_config"].update(model=MODEL, repository_root=str(self.root))
        # Before the amendment the pending retry P2 has no reservation.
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
                "after_boundary_count": 0, "boundary_prefix_digest": canonical_digest([]),
                "entry_sequence": len(state.get("history", [])),
                "history_digest": canonical_digest(state.get("history", [])),
                "intent_provenance": provenance,
                "authorization": {"operation_id": f"{WORKFLOW}:amend-staging-schedule-{revision}",
                                  "revision": revision},
                "reason": "fixture approved amendment"}
        approval = self.store("fixture-amendment-approval",
                              {"contract": APPROVAL, "confirmed": True,
                               "approval_ref": "user-approval:fixture-amendment", "amendment": body})
        amendment = self.store("fixture-amendment", {**body, "approval": approval})
        # The amendment body pins authorization {operation_id, revision}; the proposal re-derives it from
        # the admitted request, so publish under exactly that operation instead of a random scaffold id.
        from knowledge_operations import _REQUEST, _scaffold_authority
        with _scaffold_authority(self.root.resolve()):
            request_token = _REQUEST.set({
                "workflow_id": WORKFLOW, "expected_revision": revision,
                "operation_id": body["authorization"]["operation_id"],
                "action": "amend-staging-schedule", "payload": {"amendment": amendment}})
            try:
                published = activation.publish_update(self.root, STATE_REF, revision,
                                                      "amend-staging-schedule", {"amendment": amendment})
            finally:
                _REQUEST.reset(request_token)
        self.assertEqual(published["outcome"], "staging_schedule_amended")
        self.assertEqual(published["publication_status"], "committed")
        self.assertEqual(self.knowledge()["staging_amendments"], [amendment])
        self.assertEqual((self.root / intent["ref"]).read_bytes(), canonical_bytes(self.intent))
        # The ordinary PRE acceptance below needs the real result-contract registry/schemas.
        shutil.copytree(SCRIPTS.parents[1] / DATA_REL, self.root / DATA_REL, dirs_exist_ok=True)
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
        result = publish_update(self.root, STATE_REF, digest_bytes((self.root / STATE_REF).read_bytes()),
                                "arm", request)
        self.assertEqual(result["outcome"], "armed")
        self.assertEqual(self.knowledge()["outstanding_boundary"], request["boundary"])
        self.assertEqual(self.intent["staging_schedule"], original_schedule)
        self.assertEqual(self.state()["approval"], state["approval"])

        claim = self.claim_pointer(request["boundary"], boundary)
        claimed = publish_update(self.root, STATE_REF, digest_bytes((self.root / STATE_REF).read_bytes()),
                                 "claim", {"boundary": request["boundary"], "claim": claim})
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
                "bootstrap_gate_path": "not_injected", "bootstrap_gate_sha256": "not_injected",
                "role_instruction": ".agents/agent_instructions/tester.md",
                "nested_instruction_paths": [], "skills_loaded": []},
            result={"pre_test_report": {"status": "ready", "cycle_token": token,
                "report_ref": report_ref["ref"], "manifest_ref": manifest_ref["ref"]}})
        return_ref = self.store("fixture-amended-return", returned)
        ordinary = self.store("fixture-amended-ordinary", build_evidence(
            dispatch_id="P2", baseline_ref=request["baseline"]["ref"],
            actual_changed_paths=[], out_of_scope_paths=[]))
        self.chain(request["boundary"], boundary, claim)
        code, report, _ = build_report(argparse.Namespace(
            dispatch=dispatch_ref["ref"], result=return_ref["ref"],
            boundary_evidence=ordinary["ref"], context_observation=None), self.root)
        self.assertEqual(code, 0, report)
        acceptance = self.store("fixture-amended-acceptance", report)
        state = self.state()
        state["metadata"]["raw_context"]["agent_outputs"].append({
            "result_contract": "result-contract/v1", "dispatch_id": "P2",
            "agent": "tester", "variant": "tester.pre",
            "result_ref": return_ref["ref"], "acceptance_ref": acceptance["ref"]})
        self.persist(state)
        resolution_request = {"return": return_ref, "ordinary_evidence": ordinary, "acceptance": acceptance}
        reconciliations = []

        def record_reconcile(root, workflow, k, intent, phase, *, boundary=None,
                             pending=False, review=None, state=None):
            # The class fixture still supplies the receipt; this spy proves the real _resolve
            # schedule decides pending for P2.
            reconciliations.append({"phase": phase, "pending": pending,
                                    "dispatch_id": (boundary or {}).get("dispatch_id")})
            return copy.deepcopy(self.preflight)
        with patch("knowledge_core.reconcile", side_effect=record_reconcile):
            proposed = core.resolve(self.root, self.state(), resolution_request)
            self.assertEqual(proposed["receipt"]["outcome"], "pending")
            self.assertEqual(proposed["receipt"]["pending"], [{"code": "target_doc_pending"}])
            resolution_request["receipt"] = self.store("fixture-amended-receipt", proposed["receipt"])
            resolution = {**proposed["resolution"], "receipt": resolution_request["receipt"]}
            resolution_request["resolution"] = self.store("fixture-amended-resolution", resolution)
            committed = publish_update(self.root, STATE_REF,
                                       digest_bytes((self.root / STATE_REF).read_bytes()), "commit",
                                       resolution_request)
        result_reconciliations = [row for row in reconciliations if row["phase"] == "result"]
        self.assertEqual(len(result_reconciliations), 2)
        self.assertTrue(all(row["pending"] for row in result_reconciliations))
        self.assertTrue(all(row["dispatch_id"] == "P2" for row in result_reconciliations))
        self.assertEqual(committed["outcome"], "resolved")
        self.assertTrue(committed["ordinary_success"])
        persisted = self.state()["execution"]["project_knowledge"]
        self.assertIsNone(persisted.get("outstanding_boundary"))
        self.assertNotIn("dispatch_claim", persisted)
        self.assertEqual(len(persisted["boundary_history"]), 1)
        self.assertEqual(len(persisted["results"]), 1)
        receipt = json.loads((self.root / persisted["results"][0]["evidence"]["ref"]).read_text(encoding="utf-8"))
        self.assertEqual(receipt["outcome"], "pending")
        self.assertEqual(receipt["pending"], [{"code": "target_doc_pending"}])
        resolution = json.loads((self.root / persisted["boundary_history"][0]["ref"]).read_text(encoding="utf-8"))
        self.assertEqual(resolution["dispatch_id"], "P2")
        self.assertEqual(resolution["outcome"], "accepted")
        self.assertEqual(resolution["receipt"], persisted["results"][0]["evidence"])
        self.assertEqual(persisted["intent"], intent)
        self.assertEqual(persisted["staging_amendments"], [amendment])
        self.assertEqual(self.intent["staging_schedule"], original_schedule)
        self.assertEqual(self.state()["approval"], state["approval"])


class DefaultV6PreReportDeliveryTests(core_admission.DefaultV6AdmissionFixture):
    """VP-002 (generic part of the retired return-correction suites): a PRE tester report is delivered
    only in canonical block-row grammar and only when every observation evidence ref is an existing,
    regular, exact workspace file. Unprofiled default v6; no correction, repair or retry path."""

    def open_pre_with_obligation(self):
        """Open the PRE tester cycle with one planned obligation (VP-001) and its manifest entry."""
        self.change_phase("PRE_IMPLEMENT_TESTING", "tester")
        state = self.state()
        old_plan = core_admission.core.pointer(
            self.root, core_admission.WORKFLOW,
            core_admission.artifact_pointer(self.root, state, "pre_test_execution_plan"))
        plan = self.store("fixture-pre-obligation-plan", {
            "verification_plan_ref": old_plan["verification_plan_ref"],
            "source_snapshot_ref": old_plan["source_snapshot_ref"],
            "obligations": [{"requirement_or_case_ids": ["VP-001"]}]})
        manifest = self.store("fixture-pre-obligation-manifest", {
            "workflow_id": core_admission.WORKFLOW,
            "verification_plan_ref": old_plan["verification_plan_ref"],
            "source_snapshot_ref": old_plan["source_snapshot_ref"],
            "entries": [{"artifact_id": "PRE-O-001", "requirement_or_case_ids": ["VP-001"]}]})
        state["artifacts"]["pre_test_execution_plan"] = plan["ref"]
        state["artifacts"]["base_spec_test_manifest"] = manifest["ref"]
        block = state["execution"]["dispatch_return"]
        block["plan"] = core_admission.artifact_pointer(self.root, state, "pre_test_execution_plan")
        block["inputs"] = core_admission.tester_inputs(self.root, state)
        self.persist(state)
        return self.state(), block["cycle_token"], old_plan["source_snapshot_ref"], manifest["ref"]

    def pre_report(self, state, token, snapshot, manifest_ref, rows):
        return ("```yaml\npre_test_report:\n  status: ready\n"
                f"  cycle_token: {token}\n"
                f"  pre_test_execution_plan_ref: {state['artifacts']['pre_test_execution_plan']}\n"
                f"  manifest_ref: {manifest_ref}\n  source_snapshot_ref: {snapshot}\n"
                f"  observations:\n{rows}  blockers: []\n```\n").encode("utf-8")

    @staticmethod
    def block_row(evidence_ref=None):
        row = ("    - artifact_id: PRE-O-001\n      requirement_or_case_ids: [VP-001]\n"
               "      observation: passed\n")
        return row + (f'      evidence_refs: ["{evidence_ref}"]\n' if evidence_ref else "")

    def test_vp002_pre_observation_evidence_refs_must_be_existing_regular_workspace_files(self):
        """VP-002: an observation ref that is absent, absolute, a directory or carries a `:12` line
        suffix refuses the PRE report; the plain existing file is accepted."""
        from knowledge_stage_evidence import verify_pre_report
        state, token, snapshot, manifest_ref = self.open_pre_with_obligation()
        plan = core_admission.core.pointer(
            self.root, core_admission.WORKFLOW,
            core_admission.artifact_pointer(self.root, state, "pre_test_execution_plan"))
        evidence = self.save(core_admission.PREFIX + "pre-evidence.log", b"assertion output")["ref"]
        (self.root / (core_admission.PREFIX + "occupied-dir")).mkdir()
        result = {"cycle_token": token, "manifest_ref": manifest_ref}
        def verify(ref):
            raw = self.pre_report(state, token, snapshot, manifest_ref, self.block_row(ref))
            return verify_pre_report(self.root, state, plan, raw, result)
        self.assertEqual(verify(evidence), set())
        for name, ref in (("absent", core_admission.PREFIX + "absent.log"),
                          ("absolute", "/abs/pre-evidence.log"),
                          ("directory", core_admission.PREFIX + "occupied-dir"),
                          ("line_suffix", evidence + ":12")):
            with self.subTest(ref=name), self.assertRaises(CheckError):
                verify(ref)

    def test_vp002_pre_report_with_flow_mapping_observation_row_is_refused_and_state_unchanged(self):
        """VP-002: a flow-mapping observation row is not canonical PRE grammar; delivery is refused and
        runtime state is byte-identical, while the same row in block form is accepted."""
        from knowledge_stage_evidence import validate_tester_delivery
        state, token, snapshot, manifest_ref = self.open_pre_with_obligation()
        flow = ("    - {artifact_id: PRE-O-001, requirement_or_case_ids: [VP-001], "
                "observation: expected_red}\n")
        before = (self.root / core_admission.STATE_REF).read_bytes()
        with self.assertRaises(CheckError):
            validate_tester_delivery(self.root, state, self.pre_report(state, token, snapshot, manifest_ref, flow))
        self.assertEqual((self.root / core_admission.STATE_REF).read_bytes(), before)
        self.assertEqual(self.state(), state)
        block = self.block_row().replace("observation: passed", "observation: expected_red")
        refs = validate_tester_delivery(self.root, state,
                                        self.pre_report(state, token, snapshot, manifest_ref, block))
        self.assertEqual(refs["manifest"]["ref"], manifest_ref)


if __name__ == "__main__":
    unittest.main()
