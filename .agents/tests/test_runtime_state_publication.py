import sys
sys.dont_write_bytecode = True
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from runtime_state_publication import (digest, state_lock, replace_locked, publication_guard,
                                       guard_path, lock_path, failure_operation_outcome,
                                       read_expected_state, StateConflictError, observe_state_commit)


class OperationsHost:
    """In-process main/child adapter for the planned knowledge_operations facade."""

    def __init__(self, root, *, actor=None, host_pid=4242, rows=None, rows_error=None):
        self.root = Path(root)
        self._actor = dict(actor) if actor is not None else {"kind": "main"}
        self._pid = int(host_pid)
        self._rows = rows if rows is not None else [
            {"ProcessId": self._pid, "ParentProcessId": 1, "CreationDate": "1000"}
        ]
        self._rows_error = rows_error

    def actor(self):
        return dict(self._actor)

    def host_pid(self):
        return self._pid

    def rows(self):
        if self._rows_error is not None:
            raise self._rows_error
        value = self._rows() if callable(self._rows) else self._rows
        return [dict(row) for row in value]

    def set_rows(self, rows):
        self._rows = rows
        self._rows_error = None

    def set_rows_error(self, error):
        self._rows_error = error

    def decision(self, ptr):
        import hashlib
        import json
        target = self.root / ptr["ref"]
        raw = target.read_bytes()
        if hashlib.sha256(raw).hexdigest() != ptr["sha256"]:
            raise RuntimeError("decision evidence digest differs")
        return json.loads(raw.decode("utf-8"))


def require_operations_module(case):
    import importlib
    import importlib.util
    spec = importlib.util.find_spec("knowledge_operations")
    case.assertIsNotNone(
        spec,
        "planned_missing_contract: approved knowledge_operations inspect/submit/operation facade is missing",
    )
    module = importlib.import_module("knowledge_operations")
    for name in ("inspect", "submit", "operation", "OperationError"):
        case.assertTrue(hasattr(module, name), f"knowledge_operations.{name} must be available")
    return module


def host_request(root, method, params, *, actor=None, reservation=None, capability=None):
    """Invoke one authenticated host dispatcher request from a test fixture."""
    import json
    import os
    import knowledge_operations as operations
    import knowledge_process as process
    root = Path(root).resolve(strict=True)
    capability = capability or ("a" * 64)
    envelope = {"capability": capability, "root": str(root),
                "actor": actor or {"kind": "main"}, "method": method,
                "params": params}
    if reservation is not None:
        envelope["reservation"] = reservation
    return operations._serve_request(
        root, process.host_identity(os.getppid()), capability.encode(),
        json.dumps(envelope).encode("utf-8"))


def submit_request(root, workflow, expected_revision, operation_id, action, payload, *,
                   actor=None, reservation=None):
    return host_request(root, "submit", {
        "workflow_id": workflow, "expected_revision": expected_revision,
        "operation_id": operation_id, "action": action, "payload": payload},
        actor=actor, reservation=reservation)["result"]


def pointer_file(root, ref, value):
    from knowledge_bootstrap import canonical_bytes
    from check_knowledge_targets import digest_bytes
    raw = canonical_bytes(value)
    target = Path(root) / ref
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(raw)
    return {"ref": ref, "sha256": digest_bytes(raw)}


def business_state_fingerprint(root, state_ref):
    """Business fields that a refusal must never advance or charge."""
    import copy
    import json
    state = json.loads((Path(root) / state_ref).read_text(encoding="utf-8"))
    execution = state.get("execution") or {}
    knowledge = execution.get("project_knowledge") or {}

    def counters(value):
        if not isinstance(value, dict):
            return {}
        return {key: copy.deepcopy(item) for key, item in value.items()
                if any(word in key.lower() for word in
                       ("spend", "budget", "slot", "attempt", "charge", "reservation", "retry"))
                and "operation" not in key.lower()}

    return {
        "current_state": state.get("current_state"),
        "approval": copy.deepcopy(state.get("approval")),
        "retry_count": execution.get("retry_count"),
        "review_cycle": execution.get("review_cycle"),
        "history_length": len(state.get("history") or []),
        "history": copy.deepcopy(state.get("history")),
        "outstanding": {key: copy.deepcopy(knowledge.get(key)) for key in
                        ("outstanding_boundary", "expected_review", "dispatch_claim")},
        "counters": {
            "state": counters(state),
            "execution": counters(execution),
            "project_knowledge": counters(knowledge),
            "testing": counters(state.get("testing")),
        },
    }


def armed_operations_fixture(case, capture="armed_implementation"):
    import shutil
    import subprocess
    import tempfile
    from test_knowledge_candidate_integration import core_lifecycle_captures, remove_git_dir
    captures = core_lifecycle_captures()
    root = Path(tempfile.mkdtemp(prefix="p1-operations-")).resolve()
    case.addCleanup(remove_git_dir, root)
    shutil.copytree(captures[capture], root, dirs_exist_ok=True)
    runtime = root / ".agents" / "orchestration" / "runtime"
    states = [path for path in runtime.glob("*.json") if not path.name.startswith(".")]
    case.assertEqual(len(states), 1, f"expected one workflow state in capture: {states}")
    state_ref = states[0].relative_to(root).as_posix()
    workflow = states[0].stem
    for relative in (".knowledge-core-session-binding.json",
                     f"{workflow}-evidence/core-session-binding.json"):
        (runtime / relative).unlink(missing_ok=True)
    for key, value in (("user.name", "Fixture"), ("user.email", "fixture@example.invalid"),
                       ("commit.gpgsign", "false")):
        subprocess.run(["git", "config", key, value], cwd=root, check=True,
                       capture_output=True, text=True, encoding="utf-8")
    return root, workflow, state_ref


def claim_payload_for_state(root, workflow, state_ref):
    import json
    import uuid
    state = json.loads((Path(root) / state_ref).read_text(encoding="utf-8"))
    k = state["execution"]["project_knowledge"]
    active = k.get("outstanding_boundary") or k.get("expected_review")
    if active is None:
        raise AssertionError("fixture state has no armed boundary")
    boundary = json.loads((Path(root) / active["ref"]).read_text(encoding="utf-8"))
    claim_ref = (f".agents/orchestration/runtime/{workflow}-evidence/"
                 f"p1-claim-{uuid.uuid4().hex}.json")
    claim = pointer_file(root, claim_ref, {
        "contract": "knowledge-core-dispatch-claim/v1", "workflow_id": workflow,
        "boundary": active, "dispatch_id": boundary["dispatch_id"],
        "intent_digest": boundary["intent_digest"],
    })
    return {"boundary": active, "claim": claim}, boundary


def claim_open_attempt(case, module, root, workflow, state_ref, host=None, operation_id=None):
    import uuid
    host = host or OperationsHost(root)
    before = module.inspect(root, workflow, host=host)
    payload, boundary = claim_payload_for_state(root, workflow, state_ref)
    operation_id = operation_id or f"{workflow}:claim-{uuid.uuid4().hex[:10]}"
    served = host_request(root, "submit", {
        "workflow_id": workflow, "expected_revision": before["revision"],
        "operation_id": operation_id, "action": "claim", "payload": payload})
    response = served["result"]
    case.assertEqual(response["status"], "committed")
    case.assertEqual(response["result"]["outcome"], "claimed")
    return {"host": host, "before": before, "payload": payload, "boundary": boundary,
            "operation_id": operation_id, "response": response,
            "reservation": served.get("reservation"),
            "attempt_id": response["result"]["attempt_id"]}


def decision_file(root, workflow, attempt_id, matches, name=None):
    from check_knowledge_targets import digest_bytes
    from knowledge_bootstrap import canonical_bytes
    value = {"workflow_id": workflow, "attempt_id": attempt_id,
             "decision": "proceed", "matches": matches}
    raw = canonical_bytes(value)
    ref = (f".agents/orchestration/runtime/{workflow}-evidence/"
           f"core-host-decision-{digest_bytes(raw)}.json")
    pointer_file(root, ref, value)
    return {"ref": ref, "sha256": digest_bytes(raw)}


def drive_omp_hook(root, session_file, *, lifecycle):
    import json
    import subprocess
    extension = Path(__file__).resolve().parents[2] / ".omp" / "extensions" / "advisor-reconciliation-gate.mjs"
    script = r"""
import fs from 'node:fs';
import { pathToFileURL } from 'node:url';
const [extension, root, session, configJSON] = process.argv.slice(2);
const config = JSON.parse(configJSON);
const { default: gate } = await import(pathToFileURL(extension).href);
const hooks = new Map(), events = new Map();
gate({ on: (name, callback) => hooks.set(name, callback),
       events: { on: (name, callback) => events.set(name, callback) } });
const ctx = { cwd: root, agent: { kind: 'main' },
              sessionManager: { getSessionFile: () => session } };
if (typeof hooks.get('session_start') === 'function') await hooks.get('session_start')({}, ctx);
const handler = events.get('task:subagent:lifecycle');
if (typeof handler !== 'function') { console.log(JSON.stringify({ handled: false })); process.exit(0); }
await handler(config.lifecycle);
console.log(JSON.stringify({ handled: true }));
"""
    proc = subprocess.run(
        ["node", "--input-type=module", "-", str(extension), str(root), str(session_file),
         json.dumps({"lifecycle": lifecycle})],
        input=script, text=True, capture_output=True, encoding="utf-8", timeout=120,
    )
    if proc.returncode != 0:
        raise AssertionError(proc.stderr or proc.stdout)
    lines = [line for line in proc.stdout.strip().splitlines() if line.strip()]
    return json.loads(lines[-1]) if lines else {"handled": False}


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
                   "execution":{"project_knowledge":{"boundary_history":[]}}}
            original=canonical_bytes(state)
            old=digest(original)
            for changed in (
                    {**state,"current_state":"IMPLEMENTATION"},
                    {**state,"testing":{"cycle":2}},
                    {**state,"approval":{"status":"pending"}},
                    {**state,"execution":{"project_knowledge":{"boundary_history":[{"ref":"new"}]}}}):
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
        from knowledge_operations import _scaffold_authority
        with tempfile.TemporaryDirectory() as tmp:
            # 8.3 TEMP aliases must not differ from the canonical checkout the guards compare against.
            root=Path(tmp).resolve()
            ref=".agents/orchestration/runtime/w.json"
            target=root/ref
            target.parent.mkdir(parents=True)
            original=canonical_bytes({"workflow_id":"w","current_state":"TESTING"})
            target.write_bytes(original)
            calls=[]
            def publish(expected):
                # The fixture authority binds one revision per call, as a separate caller would.
                with _scaffold_authority(root):
                    return publisher.publish(root,ref,expected,{})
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
                        publish(digest(target.read_bytes()))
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
                    publish(expected)
            attempt.assert_called_once()
            self.assertEqual(stopped.exception.publication_retry_stop,"unproved_precommit")
            self.assertEqual(stopped.exception.publication_retry_count,0)
            # An unchanged conflict is an explicit no-progress hold.
            no_progress=StateConflictError("unchanged",expected=expected,observed=expected)
            no_progress.publication_precommit=True
            with patch.object(publisher,"_publish",side_effect=no_progress) as attempt:
                with self.assertRaises(StateConflictError) as stopped:
                    publish(expected)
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

    def test_empty_guard_is_completed_only_by_a_creating_caller(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "wf.json"
            guard = guard_path(target)
            with self.assertRaisesRegex(OSError, "Publication guard is missing or unsafe"):
                with publication_guard(target, create=False):
                    self.fail("recovery created a guard")
            self.assertFalse(guard.exists())
            guard.write_bytes(b"")  # what a crash between creation and write leaves
            with self.assertRaisesRegex(OSError, "Publication guard identity is malformed"):
                with publication_guard(target, create=False):
                    self.fail("recovery accepted an empty guard")
            self.assertEqual(guard.read_bytes(), b"")
            with publication_guard(target) as token:
                self.assertRegex(token, r"\A[0-9a-f]{32}\Z")
            self.assertEqual(guard.read_bytes(), token.encode("ascii"))
            for create in (True, False):
                with publication_guard(target, create=create) as again:
                    self.assertEqual(again, token)
            self.assertEqual(guard.read_bytes(), token.encode("ascii"))

    def test_malformed_guard_is_refused_and_never_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "wf.json"
            guard = guard_path(target)
            for content in (b"0123456789abcdef", b"not-a-token", b"a" * 32 + b"\n"):
                for create in (True, False):
                    with self.subTest(content=content, create=create):
                        guard.write_bytes(content)
                        with self.assertRaisesRegex(OSError, "Publication guard identity is malformed"):
                            with publication_guard(target, create=create):
                                self.fail("malformed guard accepted")
                        self.assertEqual(guard.read_bytes(), content)

    def test_holder_of_a_fresh_guard_makes_other_callers_busy(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "wf.json"
            with publication_guard(target) as token:
                for create in (True, False):
                    with self.assertRaisesRegex(FileExistsError, "Cooperating publication guard is held"):
                        with publication_guard(target, create=create):
                            self.fail("second caller entered a held guard")
            with publication_guard(target, create=False) as same:
                self.assertEqual(same, token)

    def test_first_creation_race_yields_one_token_or_busy(self):
        import threading
        callers, rounds = 4, 200
        with tempfile.TemporaryDirectory() as tmp:
            for index in range(rounds):
                target = Path(tmp) / f"wf{index}.json"
                barrier = threading.Barrier(callers, timeout=30)
                tokens, failures = [], []

                def publish():
                    try:
                        barrier.wait()
                        with publication_guard(target) as token:
                            tokens.append(token)
                    except FileExistsError as error:
                        if str(error) != "Cooperating publication guard is held":
                            failures.append(repr(error))
                    except BaseException as error:
                        failures.append(repr(error))

                threads = [threading.Thread(target=publish) for _ in range(callers)]
                for thread in threads:
                    thread.start()
                for thread in threads:
                    thread.join(timeout=30)
                self.assertFalse(any(thread.is_alive() for thread in threads), f"round {index} hung")
                self.assertEqual(failures, [], f"round {index}")
                self.assertEqual(len(set(tokens)), 1, f"round {index}: {tokens}")
                self.assertEqual(guard_path(target).read_bytes(), tokens[0].encode("ascii"))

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


    def test_cr017_host_claim_refuses_changed_authority_and_baseline(self):
        import copy
        import json
        import subprocess
        from knowledge_bootstrap import canonical_bytes

        operations = require_operations_module(self)
        control_root, control_workflow, control_state = armed_operations_fixture(self)
        control = claim_open_attempt(self, operations, control_root, control_workflow, control_state)
        self.assertTrue(control["reservation"])
        for scenario in ("approval", "intent", "role", "baseline"):
            with self.subTest(scenario=scenario):
                root, workflow, state_ref = armed_operations_fixture(self)
                payload, boundary = claim_payload_for_state(root, workflow, state_ref)
                state_path = root / state_ref
                state = json.loads(state_path.read_bytes())
                if scenario == "approval":
                    state["approval"]["status"] = "revoked"
                    state_path.write_bytes(canonical_bytes(state))
                elif scenario == "role":
                    state["active_agent"] = "tester" if boundary["role"] == "implementer" else "implementer"
                    state_path.write_bytes(canonical_bytes(state))
                elif scenario == "intent":
                    intent_path = root / state["execution"]["project_knowledge"]["intent"]["ref"]
                    intent_path.write_bytes(intent_path.read_bytes() + b" ")
                else:
                    changed = root / boundary["allowed_paths"][0]
                    changed.parent.mkdir(parents=True, exist_ok=True)
                    changed.write_bytes(b"unapproved baseline drift\n")
                revision = digest(state_path.read_bytes())
                before = json.loads(state_path.read_bytes())
                before_business = copy.deepcopy(before)
                before_business.pop("operation_head", None)
                knowledge = before["execution"]["project_knowledge"]
                attempts_before = copy.deepcopy(knowledge.get("attempts", {}))
                evidence = root / f".agents/orchestration/runtime/{workflow}-evidence"
                attempt_files = {path.name for path in evidence.glob("core-attempt-*.json")}
                worktrees = subprocess.run(["git", "worktree", "list", "--porcelain"],
                                           cwd=root, capture_output=True, check=True).stdout
                with self.assertRaises(operations.OperationError) as refused:
                    submit_request(root, workflow, revision, f"{workflow}:cr017-{scenario}",
                                   "claim", payload)
                self.assertNotEqual(refused.exception.code, "stale_revision")
                after = json.loads(state_path.read_bytes())
                self.assertEqual(after["execution"]["project_knowledge"].get("attempts", {}), attempts_before)
                after.pop("operation_head", None)
                self.assertEqual(after, before_business)
                self.assertEqual({path.name for path in evidence.glob("core-attempt-*.json")}, attempt_files)
                self.assertEqual(subprocess.run(["git", "worktree", "list", "--porcelain"],
                                               cwd=root, capture_output=True, check=True).stdout, worktrees)

    def test_p1_v003_competing_claims_serialize_and_lookup_conflicts_and_stale(self):
        import hashlib
        import json
        import threading
        module = require_operations_module(self)
        operation_error = module.OperationError
        root, workflow, state_ref = armed_operations_fixture(self)
        host = OperationsHost(root)
        initial_bytes = (root / state_ref).read_bytes()
        initial = module.inspect(root, workflow, host=host)
        self.assertEqual(initial["workflow_id"], workflow)
        self.assertEqual(initial["revision"], hashlib.sha256(initial_bytes).hexdigest())
        self.assertEqual(initial["phase"], json.loads(initial_bytes)["current_state"])
        for key in ("attempts", "outstanding_attempt_ids", "blockers", "allowed_actions"):
            self.assertIn(key, initial)
        self.assertIsInstance(initial["attempts"], list)
        self.assertIsInstance(initial["outstanding_attempt_ids"], list)
        self.assertEqual((root / state_ref).read_bytes(), initial_bytes)

        from contextlib import contextmanager
        from unittest.mock import patch
        payload, boundary = claim_payload_for_state(root, workflow, state_ref)
        revision = initial["revision"]
        barrier = threading.Barrier(2, timeout=30)
        results = []
        lock = threading.Lock()
        real_exclusive = module._exclusive
        entered = threading.local()

        @contextmanager
        def racy_exclusive(target):
            if not getattr(entered, "gate", False):
                entered.gate = True
                barrier.wait()
            with real_exclusive(target):
                yield

        def compete(operation_id):
            try:
                value = submit_request(root, workflow, revision, operation_id, "claim", payload)
                with lock:
                    results.append(("ok", operation_id, value))
            except BaseException as error:
                with lock:
                    results.append(("err", operation_id, error))

        threads = [threading.Thread(target=compete, args=(f"{workflow}:op-{suffix}",))
                   for suffix in ("a", "b")]
        with patch.object(module, "_exclusive", racy_exclusive):
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=60)
        self.assertFalse(any(thread.is_alive() for thread in threads), "submit barrier deadlocked")
        self.assertEqual(len(results), 2)
        successes = [entry for entry in results if entry[0] == "ok"]
        failures = [entry for entry in results if entry[0] == "err"]
        self.assertEqual(len(successes), 1, results)
        self.assertEqual(len(failures), 1, results)
        _, winner_id, committed = successes[0]
        _, loser_id, stale = failures[0]
        self.assertIsInstance(stale, operation_error)
        self.assertEqual(stale.code, "stale_revision")
        self.assertEqual(stale.operation_id, loser_id)
        self.assertEqual(stale.expected_revision, revision)
        self.assertEqual(stale.actual_revision, committed["revision"])
        self.assertEqual(committed["workflow_id"], workflow)
        self.assertEqual(committed["operation_id"], winner_id)
        self.assertEqual(committed["action"], "claim")
        self.assertEqual(committed["status"], "committed")
        self.assertNotEqual(committed["revision"], revision)
        self.assertEqual(committed["result"]["outcome"], "claimed")
        self.assertEqual(committed["result"]["dispatch_id"], boundary["dispatch_id"])
        attempt_id = committed["result"]["attempt_id"]
        self.assertTrue(attempt_id)

        after = module.inspect(root, workflow, host=OperationsHost(root))
        self.assertEqual(after["revision"], committed["revision"])
        self.assertEqual(after["outstanding_attempt_ids"], [attempt_id])
        new_attempts = [attempt for attempt in after["attempts"]
                        if attempt["attempt_id"] == attempt_id]
        self.assertEqual(len(new_attempts), 1)
        self.assertEqual(new_attempts[0]["status"], "open")
        self.assertTrue(new_attempts[0]["outstanding"])
        for key in ("workflow_id", "dispatch_id", "slot_id", "attempt_id", "operation_id",
                    "boundary", "claim", "role", "phase", "approval_ref", "host",
                    "workspace", "baseline", "child_id", "terminal", "late_events",
                    "probe"):
            self.assertIn(key, new_attempts[0])
        self.assertEqual(new_attempts[0]["operation_id"], winner_id)
        settled_attempt_ids = after["outstanding_attempt_ids"]
        business_before = business_state_fingerprint(root, state_ref)

        replayed = submit_request(root, workflow, revision, winner_id, "claim", payload)
        self.assertEqual(replayed["status"], "committed")
        self.assertEqual(replayed["revision"], committed["revision"])
        self.assertEqual(replayed["result"], committed["result"])
        looked_up = module.operation(root, winner_id, host=OperationsHost(root))
        self.assertEqual(looked_up["status"], "committed")
        self.assertEqual(looked_up["revision"], committed["revision"])
        self.assertEqual(looked_up["result"], committed["result"])

        changed = {"boundary": payload["boundary"],
                   "claim": {**payload["claim"], "sha256": "0" * 64}}
        with self.assertRaises(operation_error) as conflict:
            submit_request(root, workflow, revision, winner_id, "claim", changed)
        self.assertEqual(conflict.exception.code, "operation_conflict")
        self.assertEqual(conflict.exception.operation_id, winner_id)
        with self.assertRaises(operation_error) as stale_new:
            submit_request(root, workflow, revision, f"{workflow}:stale-new", "claim", payload)
        self.assertEqual(stale_new.exception.code, "stale_revision")
        self.assertEqual(stale_new.exception.operation_id, f"{workflow}:stale-new")
        with self.assertRaises(operation_error) as missing:
            module.operation(root, f"{workflow}:missing", host=OperationsHost(root))
        self.assertEqual(missing.exception.code, "operation_not_found")
        self.assertEqual(missing.exception.operation_id, f"{workflow}:missing")
        with self.assertRaises(operation_error) as invalid:
            submit_request(root, workflow, committed["revision"], f"{workflow}:invalid",
                           "not-a-published-action", {})
        self.assertEqual(invalid.exception.code, "invalid_request")
        unauthorized = OperationsHost(root, actor={"kind": "sub", "role": "tester",
                                                   "child_id": "child-1"})
        with self.assertRaises(operation_error) as denied:
            module.inspect(root, workflow, host=unauthorized)
        self.assertEqual(denied.exception.code, "not_authorized")
        final_view = module.inspect(root, workflow, host=OperationsHost(root))
        self.assertEqual(final_view["outstanding_attempt_ids"], settled_attempt_ids)
        self.assertEqual(final_view["phase"], after["phase"])
        self.assertEqual(len([attempt for attempt in final_view["attempts"]
                              if attempt["attempt_id"] == attempt_id]), 1)
        self.assertEqual(business_state_fingerprint(root, state_ref), business_before)

    def test_cr018_scaffold_refuses_host_handlers_without_mutation(self):
        import knowledge_operations as operations

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            host = OperationsHost(root)
            calls = {
                "submit": lambda: operations.submit(root, "WF", "0" * 64, "WF:claim",
                                                    "claim", {}, host=host),
                "native-event": lambda: operations._callback(root, "WF", "attempt", {}, host=host),
                "tester-stage": lambda: operations._tester_stage(root, {"argv": ["open"]}, host=host),
                "operation": lambda: operations.operation(root, "WF:claim", host=host),
            }
            with operations._scaffold_authority(root):
                for name, call in calls.items():
                    with self.subTest(handler=name):
                        with self.assertRaises(operations.OperationError) as refused:
                            call()
                        self.assertEqual(refused.exception.code, "not_authorized")
                        self.assertEqual(list(root.iterdir()), [])

    def test_p1_v003_host_bridge_non_server_invocations_refuse_without_mutation(self):
        import json
        import subprocess
        runtime_script = Path(__file__).resolve().parents[1] / "scripts" / "knowledge_runtime.py"
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            state_ref = ".agents/orchestration/runtime/WF.json"
            state = {
                "workflow_id": "WF", "workflow_name": "wf_quick_update",
                "workflow_definition_version": 6, "status": "running",
                "current_state": "IMPLEMENTATION", "active_agent": "implementer",
                "approval": {
                    "required": True, "status": "approved",
                    "knowledge_approval_ref": "user-approval:fixture",
                    "approved_scope": ["src/a.py"], "approved_verification_scope": [],
                    "approved_remediation_scope": [],
                    "approved_remediation_verification_scope": [],
                },
                "execution": {
                    "retry_count": 0, "review_cycle": 0,
                    "project_knowledge": {
                        "attempts": [], "slot_spend": {}, "boundary_history": [],
                        "outstanding_boundary": None, "expected_review": None,
                        "dispatch_claim": None,
                    },
                },
                "testing": {"attempts": []}, "history": [],
            }
            target = root / state_ref
            target.parent.mkdir(parents=True)
            target.write_text(json.dumps(state), encoding="utf-8")
            expected = business_state_fingerprint(root, state_ref)
            forged = {
                "capability": "a" * 64, "root": str(root),
                "actor": {"kind": "main"}, "method": "submit",
                "params": {"workflow_id": "WF"},
                "decision": {"pointer": {"ref": "forged.json", "sha256": "0" * 64},
                             "value": {"decision": "proceed"}},
            }
            for argv, diagnostic in (
                ([], "required"),
                (["--state", state_ref, "--phase", "verify", "--host-operation"],
                 "unrecognized arguments"),
            ):
                with self.subTest(argv=argv):
                    proc = subprocess.run(
                        [sys.executable, str(runtime_script), *argv], cwd=root,
                        input=json.dumps(forged) + "\n", capture_output=True,
                        text=True, encoding="utf-8", timeout=60)
                    self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
                    output = json.loads(proc.stdout)
                    self.assertIs(output["state_mutated"], False)
                    finding = output["findings"][0]
                    self.assertEqual(finding["code"], "input_unreadable")
                    self.assertIn(diagnostic, finding["detail"])
                    self.assertEqual(business_state_fingerprint(root, state_ref), expected)

    def test_p1_v003_host_bridge_server_lock_capability_and_cooperative_limit(self):
        import json
        import os
        import subprocess
        import time
        runtime_script = Path(__file__).resolve().parents[1] / "scripts" / "knowledge_runtime.py"
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()

            def start_server():
                return subprocess.Popen(
                    [sys.executable, str(runtime_script), "--host-server"], cwd=root,
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                    text=True, encoding="utf-8")

            first = start_server()
            helper = None
            try:
                first.stdin.write("a" * 64 + "\n")
                first.stdin.flush()
                ready = json.loads(first.stdout.readline())
                self.assertIs(ready.get("ready"), True, ready)
                self.assertEqual(ready["host"]["pid"], os.getpid())
                self.assertIsInstance(ready["host"]["start_utc_ticks"], str)

                second = start_server()
                out, _ = second.communicate("b" * 64 + "\n", timeout=30)
                second.stdout.close()
                second.stderr.close()
                self.assertEqual(second.returncode, 2, out)
                refused = json.loads(out.strip().splitlines()[-1])["error"]
                self.assertEqual(refused["code"], "host_busy")
                self.assertIn("already has a server", refused["message"])
                self.assertIsNone(refused["operation_id"])
                self.assertIsNone(refused["expected_revision"])
                self.assertIsNone(refused["actual_revision"])
                self.assertEqual(refused["details"], {})
                self.assertIsNone(first.poll())

                # Known cooperative-model limit: the private channel guarantees
                # integrity, not launcher authentication, so a separately launched
                # server with its own pipe/capability is accepted under its own host PID.
                with tempfile.TemporaryDirectory() as sync_directory:
                    sync = Path(sync_directory)
                    ready_path, release_path, exit_path = (
                        sync / "ready.json", sync / "release", sync / "exit.json")
                    helper_code = r"""
import hashlib, json, os, subprocess, sys, time
script, root, ready_file, release_file, exit_file = sys.argv[1:6]
capability = hashlib.sha256(os.urandom(32)).hexdigest()
child = subprocess.Popen([sys.executable, script, "--host-server"], cwd=root,
    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
try:
    child.stdin.write(capability + "\n"); child.stdin.flush()
    line = child.stdout.readline().strip()
    with open(ready_file + ".tmp", "w", encoding="utf-8") as stream:
        json.dump({"ready": json.loads(line), "pid": os.getpid()}, stream)
    os.replace(ready_file + ".tmp", ready_file)
    deadline = time.monotonic() + 30
    while not os.path.exists(release_file) and time.monotonic() < deadline:
        time.sleep(0.05)
    child.stdin.close()
    code = child.wait(timeout=30)
    stdout, stderr = child.stdout.read(), child.stderr.read()
    with open(exit_file + ".tmp", "w", encoding="utf-8") as stream:
        json.dump({"returncode": code, "stdout": stdout, "stderr": stderr}, stream)
    os.replace(exit_file + ".tmp", exit_file)
except Exception as error:
    child.kill()
    with open(exit_file + ".tmp", "w", encoding="utf-8") as stream:
        json.dump({"error": repr(error)}, stream)
    os.replace(exit_file + ".tmp", exit_file)
"""
                    helper = subprocess.Popen(
                        [sys.executable, "-c", helper_code, str(runtime_script), str(root),
                         str(ready_path), str(release_path), str(exit_path)],
                        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                        stderr=subprocess.PIPE, text=True, encoding="utf-8")
                    deadline = time.monotonic() + 30
                    while not ready_path.exists() and time.monotonic() < deadline:
                        if helper.poll() is not None:
                            self.fail(helper.stderr.read())
                        time.sleep(0.05)
                    self.assertTrue(ready_path.exists(), "separate host server did not become ready")
                    helper_ready = json.loads(ready_path.read_text(encoding="utf-8"))
                    self.assertIs(helper_ready["ready"]["ready"], True, helper_ready)
                    self.assertEqual(helper_ready["ready"]["host"]["pid"], helper_ready["pid"])
                    self.assertNotEqual(helper_ready["pid"], os.getpid())
                    self.assertIsNone(first.poll())
                    release_path.write_text("release", encoding="utf-8")
                    self.assertEqual(helper.wait(timeout=30), 0)
                    helper_result = json.loads(exit_path.read_text(encoding="utf-8"))
                    self.assertEqual(helper_result["returncode"], 0, helper_result)

                for wrong in ("0" * 64, "1" * 64):
                    request = {
                        "capability": wrong, "root": str(root),
                        "actor": {"kind": "main"}, "method": "inspect",
                        "params": {"workflow_id": "WF"},
                    }
                    first.stdin.write(json.dumps(request) + "\n")
                    first.stdin.flush()
                    error = json.loads(first.stdout.readline())["error"]
                    self.assertEqual(error["code"], "not_authorized")
                    self.assertIsNone(error["operation_id"])
                    self.assertIsNone(error["expected_revision"])
                    self.assertIsNone(error["actual_revision"])
                    self.assertEqual(error["details"], {})
                    self.assertIsNone(first.poll())
                first.stdin.close()
                self.assertEqual(first.wait(timeout=30), 0)
                self.assertEqual(first.stderr.read(), "")
            finally:
                if helper is not None:
                    if helper.poll() is None:
                        helper.kill()
                        helper.wait(timeout=30)
                    if helper.stderr is not None and not helper.stderr.closed:
                        helper.stderr.close()
                if first.poll() is None:
                    first.kill()
                    first.wait(timeout=30)
                for stream in (first.stdin, first.stdout, first.stderr):
                    if stream is not None and not stream.closed:
                        stream.close()

    def test_p1_v003_after_commit_lost_reply_replays_without_duplicate_attempt(self):
        import hashlib
        module = require_operations_module(self)
        root, workflow, state_ref = armed_operations_fixture(self)
        host = OperationsHost(root)
        initial = module.inspect(root, workflow, host=host)
        payload, boundary = claim_payload_for_state(root, workflow, state_ref)
        operation_id = f"{workflow}:lost-reply"

        from unittest.mock import patch
        class LostReply(Exception):
            pass

        real_dispatch = module._dispatch
        def lost_dispatch(root_value, envelope, host_value):
            response = real_dispatch(root_value, envelope, host_value)
            if envelope.get("method") == "submit":
                raise LostReply("reply lost after durable commit")
            return response

        with patch.object(module, "_dispatch", side_effect=lost_dispatch):
            with self.assertRaises(LostReply):
                host_request(root, "submit", {
                    "workflow_id": workflow, "expected_revision": initial["revision"],
                    "operation_id": operation_id, "action": "claim", "payload": payload})
        reopened = OperationsHost(root)
        looked_up = module.operation(root, operation_id, host=reopened)
        self.assertEqual(looked_up["status"], "committed")
        self.assertEqual(looked_up["action"], "claim")
        self.assertEqual(looked_up["result"]["outcome"], "claimed")
        attempt_id = looked_up["result"]["attempt_id"]
        self.assertTrue(attempt_id)
        self.assertEqual(hashlib.sha256((root / state_ref).read_bytes()).hexdigest(),
                         looked_up["revision"])
        replayed = submit_request(root, workflow, initial["revision"], operation_id, "claim", payload)
        self.assertEqual(replayed["status"], "committed")
        self.assertEqual(replayed["revision"], looked_up["revision"])
        self.assertEqual(replayed["result"], looked_up["result"])
        inspected = module.inspect(root, workflow, host=OperationsHost(root))
        self.assertEqual(inspected["outstanding_attempt_ids"], [attempt_id])
        matching = [attempt for attempt in inspected["attempts"]
                    if attempt["attempt_id"] == attempt_id]
        self.assertEqual(len(matching), 1)
        self.assertEqual(matching[0]["dispatch_id"], boundary["dispatch_id"])
        import os
        import knowledge_process
        self.assertEqual(matching[0]["host"], knowledge_process.host_identity(os.getppid()))
        self.assertEqual(hashlib.sha256((root / state_ref).read_bytes()).hexdigest(),
                         looked_up["revision"])

    def test_p1_v009_pending_reconcile_snapshot_blocks_other_actions_until_exact_recovery(self):
        import json
        import subprocess
        import uuid
        from knowledge_lifecycle import lifecycle_ref
        module = require_operations_module(self)
        root, workflow, state_ref = armed_operations_fixture(self)
        host = OperationsHost(root)
        opened = claim_open_attempt(self, module, root, workflow, state_ref, host=host)
        attempt_id, boundary = opened["attempt_id"], opened["boundary"]
        evidence_prefix = f".agents/orchestration/runtime/{workflow}-evidence/"
        sessions = tempfile.TemporaryDirectory()
        self.addCleanup(sessions.cleanup)
        main_session = Path(sessions.name) / "main.jsonl"
        child_session = Path(sessions.name) / "pending-child.jsonl"
        main_session.write_text("{}\n", encoding="utf-8")
        child_session.write_text("{}\n", encoding="utf-8")
        host_request(root, "native-event", {
            "workflow_id": workflow, "attempt_id": attempt_id,
            "event": {"tool_call_id": "pending-call", "index": 0,
                      "role": boundary["role"], "status": "admitted"}},
            reservation=opened["reservation"])
        started = drive_omp_hook(root, main_session, lifecycle={
            "parentToolCallId": "pending-call", "index": 0, "agent": boundary["role"],
            "id": "pending-child", "sessionFile": str(child_session), "status": "started",
        })
        self.assertTrue(started["handled"], started)

        def git(path, *args):
            result = subprocess.run(["git", *args], cwd=path, capture_output=True,
                                    text=True, encoding="utf-8", check=True)
            return result.stdout.strip()

        workspace = Path(opened["response"]["result"]["workspace"])
        base_oid = git(workspace, "rev-parse", "HEAD")
        workspace_record = {
            "attempt_id": attempt_id, "path": str(workspace),
            "branch_ref": git(workspace, "symbolic-ref", "-q", "HEAD"),
            "target_ref": git(root, "symbolic-ref", "-q", "HEAD"),
            "base_oid": base_oid,
        }
        changed_path = boundary["allowed_paths"][0]
        changed = workspace / changed_path
        changed.parent.mkdir(parents=True, exist_ok=True)
        changed.write_bytes(b"pending reconciliation fixture\n")
        finished = drive_omp_hook(root, main_session, lifecycle={
            "parentToolCallId": "pending-call", "index": 0, "agent": boundary["role"],
            "id": "pending-child", "sessionFile": str(child_session), "status": "completed",
        })
        self.assertTrue(finished["handled"], finished)
        import knowledge_snapshot
        snapshot = knowledge_snapshot.freeze(root, workspace_record)["snapshot"]
        view = module.inspect(root, workflow, host=host)
        pending_id = f"{workflow}:pending-integrate-{uuid.uuid4().hex[:8]}"
        payload = {"attempt_id": attempt_id, "oid": snapshot["oid"],
                   "expected_old_oid": base_oid, "decision": "integrate"}
        scripts_dir = Path(__file__).resolve().parents[1] / "scripts"
        crash_script = r"""
import json, os, sys
from pathlib import Path
scripts, root, workflow, revision, operation_id, attempt_id, oid, old_oid = sys.argv[1:9]
sys.path.insert(0, scripts)
import knowledge_operations as operations
import knowledge_process as process
original = operations.snapshot.integrate
def crash(root_value, snapshot_value, scope, role, expected_old_oid, *, on_event=None):
    def relay(name, aid):
        if on_event is not None:
            on_event(name, aid)
        if name == "after_ref_cas":
            os._exit(17)
    return original(root_value, snapshot_value, scope, role, expected_old_oid, on_event=relay)
operations.snapshot.integrate = crash
capability = "a" * 64
root = Path(root).resolve()
envelope = {"capability": capability, "root": str(root), "actor": {"kind": "main"},
            "method": "submit", "params": {
                "workflow_id": workflow, "expected_revision": revision,
                "operation_id": operation_id, "action": "reconcile-snapshot",
                "payload": {"attempt_id": attempt_id, "oid": oid,
                            "expected_old_oid": old_oid, "decision": "integrate"}}}
operations._serve_request(root, process.host_identity(os.getppid()),
                          capability.encode(), json.dumps(envelope).encode("utf-8"))
"""
        crashed = subprocess.run(
            [sys.executable, "-c", crash_script, str(scripts_dir), str(root), workflow,
             view["revision"], pending_id, attempt_id, snapshot["oid"], base_oid],
            capture_output=True, text=True, encoding="utf-8", timeout=120)
        self.assertEqual(crashed.returncode, 17, crashed.stdout + crashed.stderr)

        crash_view = module.inspect(root, workflow, host=host)
        self.assertIn("pending:" + pending_id, crash_view["blockers"])
        self.assertIn("publication_lock", crash_view["blockers"])
        self.assertEqual(crash_view["allowed_actions"], ["recover-lock"])
        from knowledge_recovery_control import retained_lock
        state_now = json.loads((root / state_ref).read_text(encoding="utf-8"))
        diagnostic = retained_lock(root, state_now, {})["diagnostic"]
        diagnostic_ptr = pointer_file(
            root, evidence_prefix + f"p1-pending-lock-{uuid.uuid4().hex}.json", diagnostic)
        recovered = submit_request(
            root, workflow, crash_view["revision"], f"{workflow}:recover-pending-lock",
            "recover-lock", {"diagnostic": diagnostic_ptr})
        self.assertEqual(recovered["status"], "committed")
        pending_view = module.inspect(root, workflow, host=host)
        self.assertIn("pending:" + pending_id, pending_view["blockers"])
        self.assertEqual(pending_view["allowed_actions"], ["cancel", "reconcile-snapshot"])
        pending_operation = module.operation(root, pending_id, host=host)
        self.assertEqual(pending_operation["status"], "pending")
        self.assertEqual(pending_operation["result"],
                         {"attempt_id": attempt_id, "effect": "reconcile-snapshot"})

        completion = pointer_file(
            root, evidence_prefix + f"p1-pending-completion-{uuid.uuid4().hex}.json",
            {"fixture": "pending completion refusal"})
        decision = pointer_file(
            root, evidence_prefix + f"p1-pending-decision-{uuid.uuid4().hex}.json",
            {"fixture": "pending transition refusal"})
        for action, refusal_payload in (
            ("reconcile-snapshot", {**payload, "decision": "reject"}),
            ("complete", {"completion": completion}),
            ("transition-publish", {"event": "implementation_ready", "target": "TESTING",
                                    "decision": decision}),
        ):
            with self.subTest(action=action):
                before = business_state_fingerprint(root, state_ref)
                with self.assertRaises(module.OperationError) as refused:
                    submit_request(
                        root, workflow, pending_view["revision"],
                        f"{workflow}:pending-refuse-{action}-{uuid.uuid4().hex[:8]}",
                        action, refusal_payload)
                error = refused.exception
                self.assertEqual(error.code, "integration_pending")
                self.assertEqual(error.details, {})
                self.assertEqual(error.expected_revision, pending_view["revision"])
                self.assertEqual(error.actual_revision, pending_view["revision"])
                self.assertEqual(business_state_fingerprint(root, state_ref), before)
                still = module.inspect(root, workflow, host=host)
                self.assertIn("pending:" + pending_id, still["blockers"])
                self.assertEqual(still["allowed_actions"], ["cancel", "reconcile-snapshot"])

    def test_p1_v009_public_host_ordinary_publish_commits_planned_bytes_and_claims_first_writer(self):
        import argparse
        import copy
        import hashlib
        import json
        import re
        import shutil
        import subprocess

        from check_knowledge_targets import capture_v2_baseline, make_scope_check, status_preview
        from knowledge_activation import bind_checked, plan_check
        from knowledge_bootstrap import canonical_bytes, fragment
        from knowledge_core import CLAIM, prepare
        from knowledge_transition import build_decision, model
        from test_check_knowledge_targets import Workspace, REPO_ROOT
        from test_check_result_contract import DATA_REL, GATE, build_dispatch
        from test_knowledge_candidate_integration import run_tester_stage

        operations = require_operations_module(self)
        workflow_name = "wf_quick_update"
        workflow = "p1-plan-publish"
        workflow_states, edges = model(REPO_ROOT, workflow_name)
        ws = Workspace(self, index=False)
        root = ws.root
        for key, value in (("user.name", "Fixture"), ("user.email", "fixture@example.invalid"),
                           ("commit.gpgsign", "false")):
            subprocess.run(["git", "config", key, value], cwd=root, check=True, capture_output=True)
        with (root / ".git/info/exclude").open("a", encoding="utf-8") as handle:
            handle.write("\n.agents/orchestration/runtime/\n")
        shutil.copytree(REPO_ROOT / ".agents/orchestration" / workflow_name,
                        root / ".agents/orchestration" / workflow_name)
        shutil.copy2(REPO_ROOT / ".agents/orchestration/runtime-state.common.schema.json",
                     root / ".agents/orchestration/runtime-state.common.schema.json")
        shutil.copytree(REPO_ROOT / DATA_REL, root / DATA_REL)
        (root / GATE).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO_ROOT / GATE, root / GATE)
        ws.write(".agents/project-knowledge.json", '{"mode":"disabled"}')
        dirty_rel = ".omp/config.yml"
        dirty_base = b"model: fixture\n"
        dirty_bytes = b"model: fixture\n# unrelated local edit stays byte-identical\n"
        ws.write(dirty_rel, dirty_base.decode("utf-8"))
        ws.commit("fixture base")

        def git(path, *arguments):
            result = subprocess.run(["git", *arguments], cwd=path, capture_output=True,
                                    text=True, encoding="utf-8")
            if result.returncode != 0:
                raise AssertionError(f"git {' '.join(arguments)} failed: {result.stdout}{result.stderr}")
            return result.stdout.strip()

        base_oid = git(root, "rev-parse", "HEAD")
        target_ref = git(root, "symbolic-ref", "-q", "HEAD")
        (root / dirty_rel).write_bytes(dirty_bytes)
        folder = f".agents/orchestration/runtime/{workflow}-evidence/"
        plan_paths = [
            ".agents/plans/e2e/implementation.md",
            ".agents/plans/e2e/spec.md",
            ".agents/plans/e2e/tasks.md",
            ".agents/plans/e2e/verification_plan.md",
        ]
        plan_payloads = {
            plan_paths[0]: b"# e2e implementation plan\nREQ-001 VP-001 TASK-001\n",
            plan_paths[1]: b"# e2e spec\nREQ-001\n",
            plan_paths[2]: b"# e2e tasks\nTASK-001\n",
            plan_paths[3]: b"# e2e verification plan\nVP-001\n",
        }
        for path, payload in plan_payloads.items():
            target = root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(payload)
        status = {}
        status_preview(root, argparse.Namespace(policy_snapshot=None), status)
        policy = pointer_file(root, folder + "knowledge-policy.json", status["policy_snapshot"])
        artifacts = {
            "implementation_plan": plan_paths[0],
            "spec": plan_paths[1],
            "tasks": plan_paths[2],
            "verification_plan": plan_paths[3],
            "implementation_report": ".agents/plans/e2e/implementation-report.md",
            "pre_test_execution_plan": folder + "pre-plan.json",
            "test_execution_plan": folder + "test-plan.json",
        }
        pointer_file(root, folder + "pre-baseline.json", [])
        pointer_file(root, folder + "pre-plan.json", {
            "verification_plan_ref": artifacts["verification_plan"],
            "source_snapshot_ref": folder + "pre-baseline.json",
            "obligations": [{"requirement_or_case_ids": ["REQ-001", "VP-001"],
                             "expected_result": "fixture"}]})
        pointer_file(root, folder + "test-plan.json", {
            "selected_cases": {"direct": ["VP-001"], "impacted_regression": [], "conditional": []},
            "unresolved_cases": [], "source_change_ref": artifacts["implementation_report"]})
        source, verification = "src/refund/new.py", "tests/test_e2e_plan.py"
        approval_base = {
            "status": "not_required", "required": False,
            "knowledge_approval_ref": "fixture-approval",
            "approved_scope": [source], "approved_verification_scope": [verification],
        }
        planning = "QUICK_PLANNING"
        model_text = (root / ".agents/orchestration" / workflow_name / "state-model.md").read_text(
            encoding="utf-8")
        state = json.loads(re.search(
            r"## Runtime state template[\s\S]*?```json\n([\s\S]*?)\n```", model_text).group(1))
        state.update(workflow_id=workflow, workflow_definition_version=6, status="running",
                     current_state=planning, active_agent=workflow_states[planning][0])
        state["metadata"]["updated_at"] = "2026-10-24T12:00:00+00:00"
        state["execution"]["project_knowledge"] = fragment(policy)
        state["artifacts"].update(artifacts)
        state["approval"].update(approval_base)
        state_ref = f".agents/orchestration/runtime/{workflow}.json"
        (root / state_ref).write_bytes(canonical_bytes(state))
        scope = pointer_file(root, folder + "scope.json", make_scope_check(
            root, workflow, plan_paths[0], policy["sha256"], [source, verification],
            artifacts, [plan_paths[0]], None))
        semantic = plan_check(root, state, {"scope_check": scope})
        self.assertEqual(semantic["outcome"], "not_enabled", semantic)
        self.assertEqual(semantic["findings"], [])
        checked = pointer_file(root, folder + "plan-check.json", semantic)
        event = next(edge[1] for edge in edges
                     if edge[0] == planning and edge[3] == "PLAN_REVIEW")
        decision = pointer_file(root, folder + "plan-review-decision.json", build_decision(
            root, state, event, "PLAN_REVIEW",
            {"rationale": "fixture reviewed planner-written plan files",
             "evidence": [checked], "plan_check": checked}))
        host = OperationsHost(root)
        view = operations.inspect(root, workflow, host=host)
        moved = submit_request(root, workflow, view["revision"], f"{workflow}:plan-review",
                               "transition-publish",
                               {"event": event, "target": "PLAN_REVIEW", "decision": decision})
        self.assertEqual(moved["status"], "committed")
        self.assertEqual(json.loads((root / state_ref).read_text(encoding="utf-8"))["current_state"],
                         "PLAN_REVIEW")

        manifest = [{"path": path, "sha256": hashlib.sha256(plan_payloads[path]).hexdigest()}
                    for path in plan_paths]
        approval_update = {**approval_base, "status": "approved", "required": True,
                           "knowledge_approval_ref": "user-approval:e2e-plan"}
        for label, entries, expected_missing in (
                ("missing-manifest", None, sorted(plan_paths)),
                ("incomplete-manifest", manifest[:3], [plan_paths[3]])):
            state_before = json.loads((root / state_ref).read_text(encoding="utf-8"))
            candidate = copy.deepcopy(state_before)
            candidate["approval"].update(approval_update)
            candidate["approval"].pop("approved_plan_artifacts", None)
            if entries is not None:
                candidate["approval"]["approved_plan_artifacts"] = entries
            candidate_ptr = pointer_file(root, folder + f"approval-{label}.json", candidate)
            current = operations.inspect(root, workflow, host=OperationsHost(root))
            with self.assertRaises(operations.OperationError) as refused:
                submit_request(root, workflow, current["revision"],
                               f"{workflow}:approve-{label}", "ordinary-publish",
                               {"candidate": candidate_ptr})
            error = refused.exception
            self.assertEqual(error.code, "invalid_plan_artifacts", str(error))
            self.assertEqual(error.details,
                             {"missing_paths": expected_missing, "extra_paths": []})
            after = json.loads((root / state_ref).read_text(encoding="utf-8"))
            self.assertEqual(after["current_state"], "PLAN_REVIEW")
            self.assertEqual(after["approval"], state_before["approval"])
            self.assertNotIn("approved_plan_artifacts", after["approval"])
            self.assertEqual(git(root, "rev-parse", "HEAD"), base_oid)
            self.assertEqual((root / dirty_rel).read_bytes(), dirty_bytes)
            for path, payload in plan_payloads.items():
                self.assertEqual((root / path).read_bytes(), payload)

        state_before = json.loads((root / state_ref).read_text(encoding="utf-8"))
        candidate = copy.deepcopy(state_before)
        candidate["approval"].update(approval_update)
        candidate["approval"]["approved_plan_artifacts"] = manifest
        candidate_ptr = pointer_file(root, folder + "approval-complete.json", candidate)
        current = operations.inspect(root, workflow, host=OperationsHost(root))
        approved = submit_request(
            root, workflow, current["revision"], f"{workflow}:approve-complete",
            "ordinary-publish", {"candidate": candidate_ptr})
        self.assertEqual(approved["status"], "committed")
        self.assertEqual(approved["action"], "ordinary-publish")
        published_state = json.loads((root / state_ref).read_text(encoding="utf-8"))
        self.assertEqual(published_state["current_state"], "PLAN_REVIEW")
        self.assertEqual(published_state["approval"]["status"], "approved")
        self.assertEqual(published_state["approval"]["approved_plan_artifacts"], manifest)
        published_oid = git(root, "rev-parse", "HEAD")
        self.assertNotEqual(published_oid, base_oid)
        self.assertEqual(git(root, "rev-parse", "HEAD^"), base_oid)
        committed_paths = git(root, "diff-tree", "--no-commit-id", "--name-only", "-r",
                              base_oid, published_oid).splitlines()
        self.assertEqual(set(committed_paths), set(plan_paths))
        self.assertEqual(len(committed_paths), 4)
        for path, payload in plan_payloads.items():
            blob = subprocess.run(["git", "cat-file", "blob", f"{published_oid}:{path}"],
                                  cwd=root, capture_output=True, check=True).stdout
            self.assertEqual(blob, payload)
            self.assertEqual((root / path).read_bytes(), payload)
        self.assertEqual((root / dirty_rel).read_bytes(), dirty_bytes)
        status_lines = git(root, "status", "--porcelain", "--untracked-files=all").splitlines()
        self.assertEqual(status_lines, [f"M {dirty_rel}"])

        baseline = pointer_file(root, folder + "e2e-baseline.json", capture_v2_baseline(root))
        bind_request = {"plan_check": checked, "baseline": baseline}
        intent = bind_checked(root, published_state, bind_request)
        self.assertEqual(intent["findings"], [])
        self.assertIn("knowledge_intent", intent)
        bind_request["intent"] = pointer_file(root, folder + "e2e-intent.json",
                                              intent["knowledge_intent"])
        current = operations.inspect(root, workflow, host=OperationsHost(root))
        bound = submit_request(root, workflow, current["revision"], f"{workflow}:bind",
                               "bind", bind_request)
        self.assertEqual(bound["status"], "committed")
        bound_state = json.loads((root / state_ref).read_text(encoding="utf-8"))
        self.assertEqual(git(root, "rev-parse", "HEAD"), published_oid)
        approved_decision = pointer_file(root, folder + "approved-decision.json", build_decision(
            root, bound_state, "approved", "PRE_IMPLEMENT_TESTING",
            {"rationale": "fixture approved plan review", "evidence": [checked],
             "approval_ref": bound_state["approval"]["knowledge_approval_ref"]}))
        current = operations.inspect(root, workflow, host=OperationsHost(root))
        transitioned = submit_request(
            root, workflow, current["revision"], f"{workflow}:approved", "transition-publish",
            {"event": "approved", "target": "PRE_IMPLEMENT_TESTING",
             "decision": approved_decision})
        self.assertEqual(transitioned["status"], "committed")
        self.assertEqual(json.loads((root / state_ref).read_text(encoding="utf-8"))["current_state"],
                         "PRE_IMPLEMENT_TESTING")

        code, stdout, stderr = run_tester_stage([
            "open", "--root", str(root), "--workflow-id", workflow,
            "--case-id", "VP-001", "--requirement-id", "REQ-001"])
        self.assertEqual(code, 0, stdout + stderr)
        opened_state = json.loads((root / state_ref).read_text(encoding="utf-8"))
        dispatch = build_dispatch(
            workflow_id=workflow, dispatch_id="pre_implement_testing-1-1",
            current_state="PRE_IMPLEMENT_TESTING", agent="tester", variant="tester.pre",
            allowed_events=["baseline_ready", "pre_testing_blocked"],
            mutation_boundary={"ownership": "test_only", "write_intent": "test_artifacts",
                               "baseline_required": True})
        dispatch["agent_config"]["repository_root"] = str(root)
        dispatch_ptr = pointer_file(root, folder + "pre-dispatch.json", dispatch)
        allowed_paths = [verification]
        proposal = prepare(root, opened_state, {"dispatch": dispatch_ptr, "allowed_paths": allowed_paths})
        preflight = pointer_file(root, folder + "pre-preflight.json", proposal["preflight"])
        dispatch_baseline = pointer_file(root, folder + "pre-baseline-v2.json", proposal["baseline"])
        boundary = copy.deepcopy(proposal["boundary"])
        boundary.update(baseline=dispatch_baseline, preflight=preflight)
        boundary_ptr = pointer_file(root, folder + "pre-boundary.json", boundary)
        arm_request = {"dispatch": dispatch_ptr, "allowed_paths": allowed_paths,
                       "boundary": boundary_ptr, "baseline": dispatch_baseline,
                       "preflight": preflight}
        current = operations.inspect(root, workflow, host=OperationsHost(root))
        armed = submit_request(root, workflow, current["revision"], f"{workflow}:arm-first-writer",
                               "arm", arm_request)
        self.assertEqual(armed["status"], "committed")
        claim_ptr = pointer_file(root, folder + "pre-claim.json", {
            "contract": CLAIM, "workflow_id": workflow, "boundary": boundary_ptr,
            "dispatch_id": boundary["dispatch_id"], "intent_digest": boundary["intent_digest"]})
        current = operations.inspect(root, workflow, host=OperationsHost(root))
        claimed = submit_request(root, workflow, current["revision"], f"{workflow}:claim-first-writer",
                                 "claim", {"boundary": boundary_ptr, "claim": claim_ptr})
        self.assertEqual(claimed["status"], "committed")
        self.assertEqual(claimed["result"]["outcome"], "claimed")
        workspace = Path(claimed["result"]["workspace"])
        self.assertTrue(workspace.is_absolute())
        self.assertTrue(workspace.is_dir())
        self.assertNotEqual(workspace.resolve(), root.resolve())
        self.assertEqual(git(workspace, "rev-parse", "HEAD"), published_oid)
        branch = git(workspace, "symbolic-ref", "-q", "HEAD")
        self.assertTrue(branch.startswith("refs/heads/knowledge-attempt/"), branch)
        for path, payload in plan_payloads.items():
            self.assertEqual((workspace / path).read_bytes(), payload)
        self.assertEqual((root / dirty_rel).read_bytes(), dirty_bytes)
        self.assertEqual(git(root, "rev-parse", "HEAD"), published_oid)
        self.assertEqual(git(root, "rev-parse", target_ref), published_oid)
        self.assertIn(workspace.resolve().as_posix(), git(root, "worktree", "list", "--porcelain"))

    def test_p1_v009_lost_ack_keeps_committed_bytes_and_requires_reconciliation(self):
        outcome = failure_operation_outcome(
            "input_unreadable", publication_attempted=True,
            committed_sha="a" * 64, cleanup_failed=True,
        )
        self.assertEqual(outcome["publication_outcome"], "committed")
        self.assertEqual(outcome["cleanup_outcome"], "failed")
        self.assertEqual(outcome["action"], "reconcile_committed_publication")
        self.assertFalse(outcome["retry_safe"])

    def test_p1_v003_host_create_workflow_and_evidence_reserved_contracts(self):
        import json
        import os
        import shutil
        import subprocess
        from unittest.mock import patch
        from knowledge_bootstrap import canonical_bytes
        repo = Path(__file__).resolve().parents[2]
        root = Path(tempfile.mkdtemp(prefix="host-create-")).resolve()
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        subprocess.run(["git", "init", "-q"], cwd=root, check=True, capture_output=True)
        exclude = root / ".git/info/exclude"
        exclude.parent.mkdir(parents=True, exist_ok=True)
        exclude.write_text(".agents/orchestration/runtime/\n", encoding="utf-8")
        shutil.copytree(repo / ".agents/orchestration", root / ".agents/orchestration",
                        ignore=shutil.ignore_patterns("runtime"))
        module = require_operations_module(self)
        capability = "a" * 64
        actor = {"kind": "main"}
        def serve(method, params):
            return host_request(root, method, params, actor=actor, capability=capability)
        token = "0123456789abcdef0123456789abcdef"
        with patch.object(module.secrets, "token_hex", return_value=token):
            created = serve("create-workflow", {"workflow_name": "wf_quick_update"})["result"]
            self.assertEqual(created["workflow_id"], "wf_quick_update-" + token)
            runtime = root / ".agents/orchestration/runtime"
            state_path = runtime / (created["workflow_id"] + ".json")
            self.assertTrue(state_path.is_file())
            state = json.loads(state_path.read_text(encoding="utf-8"))
            self.assertEqual(state["workflow_id"], created["workflow_id"])
            self.assertEqual(state["workflow_definition_version"], 6)
            self.assertEqual(state["status"], "running")
            self.assertEqual(state["history"], [])
            with self.assertRaises(module.OperationError) as existing:
                serve("create-workflow", {"workflow_name": "wf_quick_update"})
            self.assertEqual(existing.exception.code, "operation_conflict")
        workflow = created["workflow_id"]
        evidence = serve("put-evidence", {
            "workflow_id": workflow, "name_hint": "notes.json",
            "content": {"note": "ok"}})["result"]
        self.assertTrue(evidence["ref"].startswith(
            f".agents/orchestration/runtime/{workflow}-evidence/"))
        raw = (root / evidence["ref"]).read_bytes()
        self.assertEqual(raw, canonical_bytes({"note": "ok"}))
        replay = serve("put-evidence", {
            "workflow_id": workflow, "name_hint": "notes.json",
            "content": {"note": "ok"}})["result"]
        self.assertEqual(replay, evidence)
        text = serve("put-evidence", {
            "workflow_id": workflow, "name_hint": "notes.md",
            "content_text": "hello\n"})["result"]
        self.assertEqual((root / text["ref"]).read_bytes(), b"hello\n")
        with self.assertRaises(module.OperationError) as both:
            serve("put-evidence", {
                "workflow_id": workflow, "name_hint": "both.md",
                "content": {"a": 1}, "content_text": "both"})
        self.assertEqual(both.exception.code, "invalid_request")
        for content in ({"decision": "proceed", "matches": ["123"]},
                        {"contract": "knowledge-host-decision/v1", "decision": "proceed",
                         "matches": ["123"]}):
            with self.assertRaises(module.OperationError) as reserved:
                serve("put-evidence", {
                    "workflow_id": workflow, "name_hint": "decision.json",
                    "content": content})
            self.assertEqual(reserved.exception.code, "not_authorized")
        with self.assertRaises(module.OperationError) as malformed:
            serve("record-decision", {
                "workflow_id": workflow, "kind": "interrupted",
                "subject": {"attempt_id": "not-an-attempt"},
                "value": {"decision": "proceed", "matches": []}})
        self.assertEqual(malformed.exception.code, "invalid_request")


if __name__ == "__main__":
    unittest.main()
