import sys
sys.dont_write_bytecode = True
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from runtime_state_publication import (digest, state_lock, replace_locked, publication_guard,
                                       guard_path, lock_path, failure_operation_outcome,
                                       read_expected_state, StateConflictError, observe_state_commit)


class StatePublicationTests(unittest.TestCase):
    def test_failure_outcome_is_conservative(self):
        cases = [
            ("state_precondition_mismatch", {"publication_requested": True, "stale_precheck": True},
             "precondition", "not_committed", "not_required", "reload_and_reconcile", "manual_resolution"),
            ("state_precondition_mismatch", {"stale_precheck": True},
             "precondition", "not_required", "not_required", "reload_and_reconcile", "manual_resolution"),
            ("state_precondition_mismatch", {"publication_attempted": True},
             "publication_or_cleanup", "unknown", "unknown", "reconcile_publication", "manual_resolution"),
            ("request_field_required", {"publication_requested": True, "request_action": "supply_required_request_field"},
             "request_validation", "not_committed", "not_required", "supply_required_request_field", "targeted_correction"),
            ("staging_schedule_required", {"read_only_validation": True}, "validation", "not_required", "not_required",
             "inspect_operation_evidence", "manual_resolution"),
            ("input_unreadable", {}, "operation", "unknown", "unknown",
             "inspect_operation_evidence", "manual_resolution"),
            ("request_field_invalid", {"publication_attempted": True, "request_action": "inspect_operation_request"},
             "publication_or_cleanup", "unknown", "unknown", "reconcile_publication", "manual_resolution"),
        ]
        for code, inputs, boundary, publication, cleanup, action, disposition in cases:
            with self.subTest(code=code, inputs=inputs):
                outcome = failure_operation_outcome(code, **inputs)
                self.assertEqual(outcome["code"], code)
                self.assertEqual(outcome["consequence"], "required")
                self.assertEqual(outcome["recovery_disposition"], disposition)
                self.assertEqual(outcome["failure_boundary"], boundary)
                self.assertEqual(outcome["publication_outcome"], publication)
                self.assertEqual(outcome["cleanup_outcome"], cleanup)
                self.assertEqual(outcome["execution_outcome"], "unknown")
                self.assertEqual(outcome["action"], action)
                self.assertFalse(outcome["retry_safe"])
                self.assertIsNone(outcome["workflow_restart_required"])

    def test_w05e_diagnostics_preserve_recovery_authority(self):
        from knowledge_diagnostics import guidance,delivery_guidance,PLAN_CORRECTIONS
        for code,(action,expected,_) in PLAN_CORRECTIONS.items():
            finding={"code":code,"detail":"actual refusal","path":"$.task","current_state":"PLAN_REVIEW"}
            outcome=failure_operation_outcome(code,read_only_validation=True)
            self.assertEqual(outcome["action"],action)
            self.assertEqual(outcome["recovery_disposition"],"targeted_correction")
            info=guidance(finding,outcome,operation="activation-plan")
            self.assertEqual(info["expected"],expected)
            self.assertEqual(info["observed"],"actual refusal")
            self.assertEqual(info["field"],"$.task")
            self.assertFalse(info["retry_safe"])
            self.assertFalse(info["transition_authorized"])
            self.assertEqual(outcome["execution_outcome"],"unknown")
            for inputs,expected_action,retry in (
                ({"publication_attempted":True},"reconcile_publication","hold_and_reconcile"),
                ({"publication_attempted":True,"committed_sha":"a"*64},"reconcile_committed_publication","reconcile_committed_only"),
                ({"publication_requested":True,"stale_precheck":True,"retry_stop":"original_preimage_unavailable"},
                 "hold_and_reconcile","hold_and_reconcile")):
                blocked=failure_operation_outcome(code,**inputs)
                info=guidance(finding,blocked)
                self.assertEqual(info["action"],expected_action)
                self.assertEqual(info["retry_type"],retry)
                self.assertFalse(info["retry_safe"])
                self.assertFalse(blocked["retry_safe"])
        for code in ("missing_canonical_report","canonical_report_cycle_mismatch","missing_pre_manifest",
                     "pre_manifest_ref_mismatch","tester_delivery_invalid"):
            info=delivery_guidance(code)
            self.assertTrue(info["expected_constraint"])
            self.assertFalse(info["retry_safe"])
            self.assertFalse(info["transition_authorized"])
        info=guidance({"code":"candidate_stage_evidence_invalid","detail":"original"},
                      details={"field":"$.artifacts.test_report","expected":"canonical slot","observed":None})
        self.assertEqual(info["field"],"$.artifacts.test_report")
        self.assertIsNone(info["observed"])
        self.assertFalse(info["transition_authorized"])

    def test_failed_cleanup_does_not_imply_uncommitted_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "wf.json"
            staged = Path(tmp) / "staged"
            target.write_bytes(b"old")
            staged.write_bytes(b"new")
            expected = digest(b"old")
            with self.assertRaises(OSError):
                with state_lock(target, expected):
                    replace_locked(staged, target, expected)
                    # Simulate a replaced lock that must not be unlinked.
                    lock_path(target).write_bytes(b"foreign")
            self.assertEqual(target.read_bytes(), b"new")
            self.assertEqual(lock_path(target).read_bytes(), b"foreign")
            audit = {"ref": "diagnostic.json", "sha256": "a" * 64}
            outcome = failure_operation_outcome("input_unreadable", publication_attempted=True,
                                                audit_ref=audit)
            self.assertEqual(outcome["publication_outcome"], "unknown")
            self.assertEqual(outcome["action"], "reconcile_publication")
            self.assertEqual(outcome["audit_ref"], audit)
            self.assertFalse(outcome["retry_safe"])

    def test_state_cas_is_not_immutable_evidence_failure(self):
        from check_knowledge_targets import CheckError, evidence_bytes
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            ref=".agents/orchestration/runtime/w.json"
            target=root/ref
            target.parent.mkdir(parents=True)
            raw=b'{"workflow_id":"w","current_state":"TESTING"}'
            target.write_bytes(raw)
            old=digest(b"old")
            self.assertEqual(read_expected_state(root,ref,digest(raw)),raw)
            with self.assertRaises(StateConflictError) as conflict:
                read_expected_state(root,ref,old)
            self.assertIsInstance(conflict.exception,CheckError)
            self.assertEqual(conflict.exception.code,"state_precondition_mismatch")
            self.assertEqual(conflict.exception.expected_state_sha256,old)
            self.assertEqual(conflict.exception.observed_state_sha256,digest(raw))
            self.assertEqual(conflict.exception.path,ref)
            with self.assertRaises(CheckError) as evidence:
                evidence_bytes(root,ref,old)
            self.assertEqual(evidence.exception.code,"evidence_unusable")
            self.assertNotIsInstance(evidence.exception,StateConflictError)
            self.assertEqual(failure_operation_outcome("evidence_unusable")["action"],
                             "inspect_immutable_evidence")
            self.assertEqual(failure_operation_outcome("state_precondition_mismatch")["conflict_kind"],
                             "state_cas")
            wrong=target.with_name("other.json")
            wrong.write_bytes(raw)
            with self.assertRaises(CheckError):
                read_expected_state(root,wrong.relative_to(root).as_posix(),old)
            target.unlink()
            with self.assertRaises(CheckError):
                read_expected_state(root,ref,old)

    def test_confirmed_commit_survives_cleanup_failure(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            ref="wf.json"
            target=root/ref
            staged=root/"candidate"
            @observe_state_commit
            def publish(root,ref,expected):
                with state_lock(target,expected):
                    replace_locked(staged,target,expected)
                    lock_path(target).write_bytes(b"foreign")
            target.write_bytes(b"old")
            staged.write_bytes(b"new")
            with self.assertRaises(OSError) as failure:
                publish(root,ref,digest(b"old"))
            err=failure.exception
            self.assertEqual(err.committed_state_sha256,digest(b"new"))
            self.assertTrue(err.publication_cleanup_failed)
            self.assertFalse(err.publication_precommit)
            self.assertEqual(target.read_bytes(),b"new")
            self.assertEqual(lock_path(target).read_bytes(),b"foreign")
            outcome=failure_operation_outcome("input_unreadable",publication_attempted=True,
                committed_sha=err.committed_state_sha256,cleanup_failed=err.publication_cleanup_failed)
            self.assertEqual(outcome["publication_outcome"],"committed")
            self.assertEqual(outcome["cleanup_outcome"],"failed")
            self.assertEqual(outcome["action"],"reconcile_committed_publication")
            self.assertFalse(outcome["retry_safe"])
            self.assertEqual(outcome["execution_outcome"],"unknown")
            # A different invocation cannot inherit the previous observation.
            lock_path(target).unlink()
            staged.write_bytes(b"other")
            import os
            actual_replace=os.replace
            def replace_without_confirmation(staged,target):
                actual_replace(staged,target)
                raise OSError("ambiguous")
            with patch("runtime_state_publication.os.replace",side_effect=replace_without_confirmation):
                with self.assertRaises(OSError) as unknown:
                    publish(root,ref,digest(b"new"))
            self.assertFalse(hasattr(unknown.exception,"committed_state_sha256"))
            self.assertEqual(target.read_bytes(),b"other")
            self.assertEqual(failure_operation_outcome("input_unreadable",
                publication_attempted=True)["publication_outcome"],"unknown")

    def test_publication_retry_refuses_semantic_drift_and_no_progress(self):
        from knowledge_transition import _retry_preimage
        from knowledge_bootstrap import canonical_bytes
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            ref=".agents/orchestration/runtime/w.json"
            target=root/ref
            target.parent.mkdir(parents=True)
            state={"workflow_id":"w","current_state":"TESTING","testing":{"cycle":1},
                   "approval":{"status":"approved"},"metadata":{"updated_at":"old"},
                   "execution":{"project_knowledge":{"owner_transfers":[]}}}
            original=canonical_bytes(state)
            old=digest(original)
            for changed in (
                    {**state,"current_state":"IMPLEMENTATION"},
                    {**state,"testing":{"cycle":2}},
                    {**state,"approval":{"status":"pending"}},
                    {**state,"execution":{"project_knowledge":{"owner_transfers":[{"ref":"new"}]}}}):
                with self.subTest(changed=changed):
                    raw=canonical_bytes(changed)
                    target.write_bytes(raw)
                    error=StateConflictError("race",expected=old,observed=digest(raw))
                    with self.assertRaises(StateConflictError):
                        _retry_preimage(root,ref,original,{old},error,update=False)
                    self.assertEqual(error.publication_retry_stop,"operation_preimage_changed")
                    self.assertEqual(target.read_bytes(),raw)
            raw=original+b"\n"
            target.write_bytes(raw)
            error=StateConflictError("race",expected=old,observed=digest(raw))
            self.assertEqual(_retry_preimage(root,ref,original,{old},error,update=True),digest(raw))
            with self.assertRaises(StateConflictError):
                _retry_preimage(root,ref,original,{old,digest(raw)},error,update=True)
            self.assertEqual(error.publication_retry_stop,"no_progress_or_unobserved_change")
            raw=canonical_bytes({**state,"metadata":{"updated_at":"new"}})
            target.write_bytes(raw)
            error=StateConflictError("race",expected=old,observed=digest(raw))
            self.assertEqual(_retry_preimage(root,ref,original,{old},error,update=False),digest(raw))
            with self.assertRaises(StateConflictError):
                _retry_preimage(root,ref,original,{old},error,update=True)
            self.assertEqual(error.publication_retry_stop,"operation_preimage_changed")

    def test_unverified_durable_budget_never_resets_across_publication_calls(self):
        from unittest.mock import patch
        import knowledge_transition as publisher
        from knowledge_bootstrap import canonical_bytes
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            ref=".agents/orchestration/runtime/w.json"
            target=root/ref
            target.parent.mkdir(parents=True)
            original=canonical_bytes({"workflow_id":"w","current_state":"TESTING"})
            target.write_bytes(original)
            calls=[]
            def race(root,ref,expected,request,*,update):
                calls.append(expected)
                raw=target.read_bytes()+b"\n"
                target.write_bytes(raw)
                error=StateConflictError("race",expected=expected,observed=digest(raw))
                error.publication_precommit=True
                raise error
            with patch.object(publisher,"_publish",side_effect=race):
                # Simulate separate callers reloading state and resubmitting
                # the same operation. None gets a fresh automatic retry budget.
                for call in range(3):
                    with self.subTest(call=call), self.assertRaises(StateConflictError) as stopped:
                        publisher.publish(root,ref,digest(target.read_bytes()),{})
                    self.assertEqual(len(calls),call+1)
                    self.assertEqual(stopped.exception.publication_retry_count,0)
                    self.assertEqual(stopped.exception.publication_retry_stop,"durable_retry_budget_unverified")
                    outcome=failure_operation_outcome("state_precondition_mismatch",publication_attempted=True,
                        retry_stop=stopped.exception.publication_retry_stop)
                    self.assertEqual(outcome["action"],"hold_and_reconcile")
                    self.assertEqual(outcome["automatic_retry_limit"],2)
                    self.assertFalse(outcome["retry_budget_verified"])
                    self.assertFalse(outcome["retry_safe"])
            self.assertEqual(len(calls),3)
            expected=digest(target.read_bytes())
            unknown=StateConflictError("unproved",expected=expected,observed=expected)
            with patch.object(publisher,"_publish",side_effect=unknown) as attempt:
                with self.assertRaises(StateConflictError) as stopped:
                    publisher.publish(root,ref,expected,{})
            attempt.assert_called_once()
            self.assertEqual(stopped.exception.publication_retry_stop,"unproved_precommit")
            self.assertEqual(stopped.exception.publication_retry_count,0)
            # An unchanged conflict is an explicit no-progress hold.
            no_progress=StateConflictError("unchanged",expected=expected,observed=expected)
            no_progress.publication_precommit=True
            with patch.object(publisher,"_publish",side_effect=no_progress) as attempt:
                with self.assertRaises(StateConflictError) as stopped:
                    publisher.publish(root,ref,expected,{})
            attempt.assert_called_once()
            self.assertEqual(stopped.exception.publication_retry_stop,"no_progress_or_unobserved_change")
            self.assertEqual(stopped.exception.publication_retry_count,0)

    def test_shared_lock_and_stale_writer(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "wf.json"
            staged = Path(tmp) / "staged"
            target.write_bytes(b"old")
            staged.write_bytes(b"new")
            expected = digest(b"old")
            with state_lock(target, expected):
                with self.assertRaises(FileExistsError):
                    with state_lock(target, expected):
                        self.fail("concurrent writer acquired lock")
                replace_locked(staged, target, expected)
            self.assertEqual(target.read_bytes(), b"new")
            with self.assertRaises(StateConflictError) as conflict:
                with state_lock(target, expected):
                    self.fail("stale writer acquired state")
            self.assertEqual(conflict.exception.observed_state_sha256,digest(b"new"))
            self.assertFalse(target.with_name("wf-core-update.lock").exists())

    def test_staged_guard_refuses_concurrent_recovery_and_persists_identity(self):
        import json
        with tempfile.TemporaryDirectory() as tmp:
            target=Path(tmp)/"wf.json"
            target.write_bytes(b"old")
            expected=digest(b"old")
            with state_lock(target,expected,operation="claim",boundary={"ref":"fixture"}) as guard:
                lock=json.loads(lock_path(target).read_text(encoding="utf-8"))
                self.assertEqual(lock["guard_token"],guard)
                self.assertEqual(lock["expected_state_sha256"],expected)
                with self.assertRaises(FileExistsError):
                    with publication_guard(target,create=False):
                        self.fail("recovery overlapped live publisher")
            self.assertFalse(lock_path(target).exists())
            self.assertTrue(guard_path(target).exists())
            with publication_guard(target,create=False) as same:
                self.assertEqual(same,guard)

    def test_changed_state_after_lock_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "wf.json"
            staged = Path(tmp) / "staged"
            target.write_bytes(b"old")
            staged.write_bytes(b"new")
            with state_lock(target, digest(b"old")):
                target.write_bytes(b"intervening")
                with self.assertRaises(StateConflictError) as conflict:
                    replace_locked(staged, target, digest(b"old"))
                self.assertEqual(conflict.exception.observed_state_sha256,digest(b"intervening"))
            self.assertEqual(target.read_bytes(), b"intervening")


if __name__ == "__main__":
    unittest.main()
