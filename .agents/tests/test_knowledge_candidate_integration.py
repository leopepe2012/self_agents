"""Real Git/CLI candidate planning and intent publication, not installed OMP."""
import errno
import json
import os
import stat
import re
import contextlib
import copy
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from test_check_knowledge_targets import Workspace, REPO_ROOT, WORKFLOW_ID, sha256
sys.path.insert(0, str(REPO_ROOT / ".agents/scripts"))
from check_knowledge_targets import (capture_v2_baseline, make_scope_check, status_preview,
    direct_plan_content_only, canonical_digest, RECONCILE_CONTRACT, SCOPE_CHECK)
import knowledge_bootstrap as _knowledge_bootstrap
canonical_bytes = getattr(_knowledge_bootstrap, "canonical_bytes", None)
fragment = getattr(_knowledge_bootstrap, "fragment", None)
import knowledge_activation as _knowledge_activation
plan_check = getattr(_knowledge_activation, "plan_check", None)
bind_checked = getattr(_knowledge_activation, "bind_checked", None)
_RAW_PUBLISH_UPDATE = getattr(_knowledge_activation, "publish_update", None)
import knowledge_operations as _knowledge_operations


def publish_update(root, state_ref, expected_sha, operation, request):
    """Publish a prerequisite fixture state through the cooperative scaffold seam."""
    with _knowledge_operations._scaffold_authority(Path(root).resolve()):
        return _RAW_PUBLISH_UPDATE(root, state_ref, expected_sha, operation, request)


def _scaffold_bootstrap_publish(root, ref, expected):
    with _knowledge_operations._scaffold_authority(Path(root).resolve()):
        return _knowledge_bootstrap.publish(root, ref, expected)


def _host_request(root, method, params, *, actor=None, reservation=None):
    import knowledge_process as process
    root = Path(root).resolve(strict=True)
    capability = "a" * 64
    envelope = {"capability": capability, "root": str(root),
                "actor": actor or {"kind": "main"}, "method": method, "params": params}
    if reservation is not None:
        envelope["reservation"] = reservation
    return _knowledge_operations._serve_request(
        root, process.host_identity(os.getppid()), capability.encode(),
        json.dumps(envelope).encode("utf-8"))


def _submit_request(root, workflow, revision, operation_id, action, payload):
    return _host_request(root, "submit", {
        "workflow_id": workflow, "expected_revision": revision,
        "operation_id": operation_id, "action": action, "payload": payload})["result"]
import knowledge_core as _knowledge_core
context = getattr(_knowledge_core, "context", None)
prepare = getattr(_knowledge_core, "prepare", None)
resolve = getattr(_knowledge_core, "resolve", None)
CLAIM = getattr(_knowledge_core, "CLAIM", None)
complete = getattr(_knowledge_core, "complete", None)
completed_blocked_review = getattr(_knowledge_core, "completed_blocked_review", None)
logical_slot = getattr(_knowledge_core, "logical_slot", None)
MUTATION = getattr(_knowledge_core, "MUTATION", None)
RESOLUTION = getattr(_knowledge_core, "RESOLUTION", None)
closed = getattr(_knowledge_core, "closed", None)
import knowledge_transition as _knowledge_transition
model = getattr(_knowledge_transition, "model", None)
_RAW_PUBLISH_TRANSITION = getattr(_knowledge_transition, "publish", None)


def publish_transition(root, ref, expected, request, **kwargs):
    """Publish a prerequisite fixture state through the cooperative scaffold seam."""
    with _knowledge_operations._scaffold_authority(Path(root).resolve()):
        return _RAW_PUBLISH_TRANSITION(root, ref, expected, request, **kwargs)
from check_result_contract import build_report
from test_check_result_contract import build_dispatch, build_result, build_evidence, DATA_REL, GATE
import knowledge_recovery as _knowledge_recovery
historical = getattr(_knowledge_recovery, "historical", None)
recovery_status = getattr(_knowledge_recovery, "recovery_status", None)
interrupted = getattr(_knowledge_recovery, "interrupted", None)
retained_parent = getattr(_knowledge_recovery, "retained_parent", None)
retained_writer = getattr(_knowledge_recovery, "retained_writer", None)
no_start = getattr(_knowledge_recovery, "no_start", None)
partial_mutation = getattr(_knowledge_recovery, "partial_mutation", None)
admission_refusal = getattr(_knowledge_recovery, "admission_refusal", None)
historical_stage = getattr(_knowledge_recovery, "historical_stage", None)
import knowledge_lifecycle as _knowledge_lifecycle
lifecycle_ref = getattr(_knowledge_lifecycle, "lifecycle_ref", None)
for_resolution = getattr(_knowledge_lifecycle, "for_resolution", None)
import knowledge_recovery_control as _knowledge_recovery_control
retained_lock = getattr(_knowledge_recovery_control, "retained_lock", None)
orphan_arm = getattr(_knowledge_recovery_control, "orphan_arm", None)
from runtime_state_publication import state_lock
from check_knowledge_targets import CheckError
import argparse


def remove_git_dir(path):
    """Remove a fixture .git directory; Git object files are read-only on Windows."""
    def writable(func, target, _error):
        os.chmod(target, stat.S_IWRITE)
        func(target)
    shutil.rmtree(path, onexc=writable)


def _admission_code(boundary, prior, *, historical):
    """Refusal code of the shared retry admission, or None when the attempt is admitted."""
    try:
        _knowledge_core.check_retry_predecessor({}, boundary, prior, historical=historical)
    except CheckError as refusal:
        return refusal.code
    return None


def _reasoned(boundary, reason_ref):
    """Single seam: a retry that carries a new decision `reason_ref` (design 4.2, pre-start)."""
    return {**boundary, "reason_ref": reason_ref}


def assert_a_slot_ceiling(case):
    """PRE-O-012 / VP-004 (REQ-002): one work admits attempts one to five, the sixth is refused.

    Retired attempts stay readable; the sixth on the same work is refused with the single
    public code `slot_attempts_exhausted`, live and on historical replay.
    """
    core = _knowledge_core
    intent = "a" * 64
    state = {"workflow_id": "w", "current_state": "IMPLEMENTATION",
             "history": [{"sequence": 1, "from_state": "PRE_IMPLEMENT_TESTING", "to_state": "IMPLEMENTATION"}]}
    slot = core.logical_slot(state, intent, execution_unit_id="TASK-001", role="implementer")
    first = {"dispatch_id": "impl-01", "state": "IMPLEMENTATION", "role": "implementer",
             "intent_digest": intent, "execution_unit_id": "TASK-001", "slot_id": slot, "attempt": 1}
    def numbered(n):
        return {**first, "dispatch_id": f"impl-{n:02d}", "attempt": n}
    retired = [(numbered(n), {"outcome": "failed"}) for n in range(1, 6)]
    for historical in (False, True):
        with case.subTest(ceiling_historical=historical):
            for n in range(1, 6):
                case.assertIsNone(_admission_code(numbered(n), retired[:n - 1], historical=historical),
                                  f"attempt {n} of one work must be admitted (budget is five)")
            case.assertEqual(_admission_code(numbered(6), retired, historical=historical),
                             "slot_attempts_exhausted")


def checkout_inventory(root):
    return {p.relative_to(root).as_posix(): p.read_bytes()
            for p in Path(root).rglob("*")
            if p.is_file() and ".git" not in p.relative_to(root).parts}


def run_tester_stage(argv):
    """Invoke a v6 stage change through the private main-host bridge; summary stays read-only standalone."""
    import io
    from contextlib import redirect_stderr, redirect_stdout
    import tester_stage
    argv = [str(item) for item in argv]
    action = argv[0] if argv else ""
    if action == "summary":
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            try:
                code = tester_stage.main(list(argv))
            except SystemExit as error:
                code = error.code if isinstance(error.code, int) else 1
        return code, stdout.getvalue(), stderr.getvalue()
    if action not in ("open", "close", "abandon"):
        raise AssertionError(f"unsupported tester stage action: {action!r}")
    root = None
    host_argv = [action]
    index = 1
    while index < len(argv):
        item = argv[index]
        if item == "--root":
            if index + 1 >= len(argv):
                raise AssertionError("--root requires a path")
            root = Path(argv[index + 1]).resolve()
            index += 2
            continue
        if item.startswith("--root="):
            root = Path(item.split("=", 1)[1]).resolve()
            index += 1
            continue
        host_argv.append(item)
        index += 1
    if root is None:
        raise AssertionError("tester stage fixture must supply --root")
    result = _host_request(root, "tester-stage", {"argv": host_argv})["result"]
    return result["exit_code"], json.dumps(result["output"], indent=2), ""


class CandidateIntegrationTests(unittest.TestCase):
    def test_direct_revision_control_exception_is_content_only(self):
        plan=".agents/plans/fixture/implementation.md"
        base={"contract":SCOPE_CHECK,"planned_paths":["src/a.py"],"plan_ref":plan,"plan_digest":"a"*64,"policy_digest":"b"*64,
              "staging_ref":None,"staging_digest":None,"staging_schedule":None,
              "controls":{plan:{"kind":"tracked_plan","entry":{"sha256":"a"*64,"mode":0o644},
                                "index_entry":"100644 "+"c"*40+" 0"}}}
        revised=copy.deepcopy(base)
        revised["plan_digest"]=revised["controls"][plan]["entry"]["sha256"]="d"*64
        self.assertTrue(direct_plan_content_only(base,revised))
        for key,value in (("planned_paths",["src/a.py","src/b.py"]),("staging_ref","new-schedule"),
                          ("staging_digest","e"*64),("staging_schedule",{"writer":"different"}),
                          ("plan_ref","other.md"),("policy_digest","f"*64)):
            with self.subTest(key=key):
                bad=copy.deepcopy(revised);bad[key]=value
                self.assertFalse(direct_plan_content_only(base,bad))
        for key,value in (("kind","ignored_runtime"),):
            bad=copy.deepcopy(revised);bad["controls"][plan][key]=value
            self.assertFalse(direct_plan_content_only(base,bad))
        # Index membership is not content identity (DEC-001): a record that
        # differs only in index_entry is not a content-only refusal by itself.
        bad=copy.deepcopy(revised);bad["controls"][plan]["index_entry"]="100644 "+"e"*40+" 0"
        self.assertTrue(direct_plan_content_only(base,bad))
        bad=copy.deepcopy(revised);bad["controls"][plan]["entry"]["mode"]=0o755
        self.assertFalse(direct_plan_content_only(base,bad))
        bad=copy.deepcopy(revised);bad["controls"]["another.md"]=copy.deepcopy(bad["controls"][plan])
        self.assertFalse(direct_plan_content_only(base,bad))

    def test_disabled_checked_intent_all_delivery_names(self):
        self.exercise_disabled_intent()

    def test_interrupted_native_execution_recovery_and_retry(self):
        self.exercise_disabled_intent(recovery=True, host_attempts=True)

    def test_claimed_native_veto_recovery_and_retry(self):
        self.exercise_disabled_intent(recovery=True,veto=True)

    def test_v20_initial_registry_conflict_survives_activation_adapter(self):
        self.exercise_disabled_intent(registry_conflict=True)

    def test_w04_sequential_explicit_units(self):
        self.exercise_disabled_intent(multi_unit=True)
        assert_a_slot_ceiling(self)

    def test_p2_v004_work_budget_no_start_economics_and_generation(self):
        """PRE-O-012 / VP-004 (REQ-002): proven no-start is free but cannot be repeated unchanged."""
        core = _knowledge_core
        assert_a_slot_ceiling(self)
        intent = "a" * 64
        def work_state(generation, new_generation=False):
            return {"workflow_id": "w", "current_state": "IMPLEMENTATION",
                    "history": [{"sequence": 1, "from_state": "PRE_IMPLEMENT_TESTING", "to_state": "IMPLEMENTATION"}],
                    "approval": {"works": [{"role": "implementer", "phase": "IMPLEMENTATION", "unit_id": "TASK-001",
                                            "generation": generation, "new_generation": new_generation}]}}
        g1, g2 = work_state(1), work_state(2, True)
        work = core.logical_slot(g1, intent, execution_unit_id="TASK-001", role="implementer")
        def boundary(n, slot=work, prompt="prompt-a.json", intent_digest=intent, did=None):
            return {"dispatch_id": did or f"impl-{n:02d}-{prompt}", "state": "IMPLEMENTATION", "role": "implementer",
                    "intent_digest": intent_digest, "execution_unit_id": "TASK-001", "slot_id": slot,
                    "attempt": n, "dispatch": prompt, "allowed_paths": ["src/a.py"]}
        failed = {"outcome": "failed"}
        four_failed = [(boundary(n), failed) for n in range(1, 5)]
        vetoed = (boundary(5), {"outcome": "not_started", "diagnostic": "veto-diagnostic.json"})
        after_veto = four_failed + [vetoed]
        changed = boundary(5, prompt="prompt-b.json")
        for historical in (False, True):
            with self.subTest(no_start_historical=historical):
                unchanged = _admission_code(boundary(5, did="impl-05-auto-retry"), after_veto, historical=historical)
                self.assertIsNotNone(unchanged, "the same automatic retry after a proven no-start must be refused")
                self.assertNotEqual(unchanged, "slot_attempts_exhausted",
                                    "a proven no-start must not spend one of the five attempts")
                self.assertIsNone(_admission_code(changed, after_veto, historical=historical),
                                  "a changed prompt must admit the fifth turn after a free no-start")
                for label, altered in (
                        ("scope", {**boundary(5, did="impl-05-scope"), "allowed_paths": ["src/other.py"]}),
                        ("baseline", {**boundary(5, did="impl-05-base"), "baseline": {"ref": "baseline-b.json"}}),
                        ("reason_ref", _reasoned(boundary(5, did="impl-05-reason"),
                                                 {"ref": "reason-handled.md", "sha256": "e" * 64}))):
                    self.assertIsNone(_admission_code(altered, after_veto, historical=historical),
                                      f"a changed {label} must admit the retry after a free no-start")
                self.assertEqual(
                    _admission_code(boundary(6, prompt="prompt-c.json"), after_veto + [(changed, failed)],
                                    historical=historical),
                    "slot_attempts_exhausted", "the no-start must not add a sixth turn either")
        # Intent revision keeps the work and its spend; only a new approved generation resets.
        self.assertEqual(work, core.logical_slot(g1, "b" * 64, execution_unit_id="TASK-001", role="implementer"))
        fresh = core.logical_slot(g2, intent, execution_unit_id="TASK-001", role="implementer")
        self.assertNotEqual(fresh, work, "new_generation must open a new work")
        exhausted = [(boundary(n), failed) for n in range(1, 6)]
        reset = [(b, e) for b, e in exhausted if b["slot_id"] == fresh]
        self.assertEqual(reset, [])
        for historical in (False, True):
            self.assertIsNone(_admission_code(boundary(1, slot=fresh), reset, historical=historical))
            self.assertEqual(_admission_code(boundary(6, intent_digest="b" * 64), exhausted, historical=historical),
                             "slot_attempts_exhausted")

    def test_p2_v005_failure_route_and_blocked_resume_keep_independent_works(self):
        """PRE-O-012 / VP-005 (REQ-002, REQ-005): re-entry keeps both works and their consumed spend."""
        core = _knowledge_core
        intent = "a" * 64
        state = {"workflow_id": "w", "current_state": "IMPLEMENTATION",
                 "history": [{"sequence": 1, "from_state": "PRE_IMPLEMENT_TESTING", "to_state": "IMPLEMENTATION"}]}
        def work(unit, current):
            return core.logical_slot(current, intent, execution_unit_id=unit, role="implementer")
        def boundary(unit, n, slot, did):
            return {"dispatch_id": did, "state": "IMPLEMENTATION", "role": "implementer", "intent_digest": intent,
                    "execution_unit_id": unit, "slot_id": slot, "attempt": n}
        first = boundary("TASK-001", 1, work("TASK-001", state), "impl-01")
        second = boundary("TASK-002", 1, work("TASK-002", state), "impl-02")
        records = [(first, {"outcome": "accepted"}), (second, {"outcome": "accepted"})]
        # TESTING production_failure routes back to IMPLEMENTATION, then BLOCKED resumes it.
        reentered = {**state, "history": state["history"] + [
            {"sequence": 2, "from_state": "IMPLEMENTATION", "to_state": "TESTING"},
            {"sequence": 3, "from_state": "TESTING", "to_state": "IMPLEMENTATION"},
            {"sequence": 4, "from_state": "IMPLEMENTATION", "to_state": "BLOCKED"},
            {"sequence": 5, "from_state": "BLOCKED", "to_state": "IMPLEMENTATION"}]}
        for unit, accepted in (("TASK-001", first), ("TASK-002", second)):
            reopened = work(unit, reentered)
            self.assertEqual(reopened, accepted["slot_id"], f"{unit} must stay the same work after re-entry")
            prior = [(b, e) for b, e in records if b["slot_id"] == reopened]
            self.assertEqual(prior, [(accepted, {"outcome": "accepted"})],
                             f"{unit} must see its earlier spend so the next ordinal is {len(prior) + 1}")
        self.assertNotEqual(work("TASK-001", reentered), work("TASK-002", reentered))
        # The fresh second unit keeps its accepted head: no duplicate admission.
        duplicate = boundary("TASK-002", 2, work("TASK-002", reentered), "impl-03")
        for historical in (False, True):
            self.assertEqual(_admission_code(duplicate, [records[1]], historical=historical),
                             "retry_predecessor_invalid")
        # Only the failed work reopens, and its ordinal continues from the prior spend.
        failed_first = (first, {"outcome": "failed"})
        reopened = work("TASK-001", reentered)
        spent = [(b, e) for b, e in [failed_first, records[1]] if b["slot_id"] == reopened]
        self.assertEqual(spent, [failed_first], "the failed work must see its prior spend after re-entry")
        retry = boundary("TASK-001", len(spent) + 1, reopened, "impl-04")
        stale_ordinal = boundary("TASK-001", 1, reopened, "impl-05")
        for historical in (False, True):
            self.assertIsNone(_admission_code(retry, spent, historical=historical),
                              "the failed work must reopen with ordinal 2")
            self.assertEqual(_admission_code(stale_ordinal, spent, historical=historical),
                             "retry_predecessor_invalid", "the ordinal must never restart below the prior spend")

    # --- Command (1) grant-attempt, host `submit` path (design 4.2; implementation-plan CHG-007). ---
    # Pinned surface (action name, payload keys, work_id/publications fields) lives in the _p2_* helpers.
    def _p2_grant_fixture(self):
        import tempfile
        from test_runtime_state_publication import (
            OperationsHost, armed_operations_fixture, claim_open_attempt, drive_omp_hook, pointer_file)
        operations = _knowledge_operations
        root, workflow, state_ref = armed_operations_fixture(self)
        host = OperationsHost(root)
        opened = claim_open_attempt(self, operations, root, workflow, state_ref, host=host)
        ctx = {"root": root, "workflow": workflow, "state_ref": state_ref, "host": host,
               "attempt_id": opened["attempt_id"], "revisions": {}}
        boundary = opened["boundary"]
        sessions = tempfile.TemporaryDirectory()
        self.addCleanup(sessions.cleanup)
        main_session, child_session = Path(sessions.name) / "main.jsonl", Path(sessions.name) / "child.jsonl"
        for path in (main_session, child_session):
            path.write_text("{}\n", encoding="utf-8")
        pointer_file(
            root, _knowledge_lifecycle.lifecycle_ref(workflow, opened["payload"]["boundary"], "admitted"),
            {"contract": "knowledge-core-native-admission/v1", "workflow_id": workflow,
             "boundary": opened["payload"]["boundary"], "claim": opened["payload"]["claim"],
             "dispatch_id": boundary["dispatch_id"], "role": boundary["role"],
             "state": boundary["state"], "attempt_id": boundary["attempt_id"],
             "tool_call_id": "p2-grant-call", "index": 0})
        started = drive_omp_hook(root, main_session, lifecycle={
            "parentToolCallId": "p2-grant-call", "index": 0, "agent": boundary["role"],
            "id": "p2-grant-child", "sessionFile": str(child_session), "status": "started"})
        self.assertTrue(started["handled"], started)
        return ctx

    def _p2_retire(self, ctx):
        operations = _knowledge_operations
        view = operations.inspect(ctx["root"], ctx["workflow"], host=ctx["host"])
        exited = staticmethod(lambda: [{"ProcessId": 77, "ParentProcessId": 1, "CreationDate": "9000"}])
        with patch.object(operations._BridgeHost, "rows", exited):
            response = _submit_request(ctx["root"], ctx["workflow"], view["revision"],
                                       f"{ctx['workflow']}:p2-retire", "interrupted",
                                       {"attempt_id": ctx["attempt_id"], "consent": None})
        self.assertEqual(response["result"]["outcome"], "interrupted")

    def _p2_state(self, ctx):
        return (ctx["root"] / ctx["state_ref"]).read_bytes()

    def _p2_knowledge(self, ctx):
        return json.loads(self._p2_state(ctx).decode("utf-8"))["execution"]["project_knowledge"]

    def _p2_work_id(self, ctx):
        view = _knowledge_operations.inspect(ctx["root"], ctx["workflow"], host=ctx["host"])
        entry = next(item for item in view["attempts"] if item["attempt_id"] == ctx["attempt_id"])
        if entry.get("work_id") is None:
            self.fail("Phase 2 behavior missing: inspect attempts must expose the approval-issued work_id")
        return entry["work_id"]

    def _p2_decision(self, ctx):
        return _host_request(ctx["root"], "put-evidence", {
            "workflow_id": ctx["workflow"], "name_hint": "p2-user-decision.md",
            "content_text": "User decision: grant one additional attempt for this failed work.\n"})["result"]

    def _p2_grant(self, ctx, name, payload, *, refused):
        """Submit `grant-attempt`. An unsupported action is missing Phase 2 behavior, not a refusal."""
        operations = _knowledge_operations
        view = operations.inspect(ctx["root"], ctx["workflow"], host=ctx["host"])
        ctx["revisions"].setdefault(name, view["revision"])
        before = self._p2_state(ctx)
        try:
            response = _submit_request(ctx["root"], ctx["workflow"], ctx["revisions"][name],
                                       f"{ctx['workflow']}:p2-{name}", "grant-attempt", payload)
        except operations.OperationError as error:
            if error.code == "invalid_request" and "supported action" in str(error):
                self.fail("Phase 2 behavior missing: 'grant-attempt' is not a supported submit action")
            if not refused:
                self.fail(f"grant-attempt {name} must be admitted, refused with {error.code}: {error}")
            self.assertEqual(self._p2_state(ctx), before, f"refused grant {name} must not mutate state")
            return None
        if refused:
            self.fail(f"grant-attempt {name} must be refused")
        return response

    def test_p2_v004_grant_attempt_needs_retired_attempts_user_decision_and_applies_once(self):
        """PRE-O-012 / VP-004 (REQ-002): command (1) grants exactly one attempt, once, on user decision."""
        ctx = self._p2_grant_fixture()
        decision = self._p2_decision(ctx)
        work_id = self._p2_work_id(ctx)
        # Not while an attempt of the work is still live.
        self._p2_grant(ctx, "grant-live", {"work_id": work_id, "user_decision_ref": decision}, refused=True)
        self._p2_retire(ctx)
        # Never without an immutable user_decision_ref (absent or not retained evidence).
        self._p2_grant(ctx, "grant-no-decision", {"work_id": work_id}, refused=True)
        self._p2_grant(ctx, "grant-forged-decision", {
            "work_id": work_id, "user_decision_ref": {"ref": "missing-decision.md", "sha256": "0" * 64}},
            refused=True)
        publications = list(self._p2_knowledge(ctx).get("publications", []))
        payload = {"work_id": work_id, "user_decision_ref": decision}
        granted = self._p2_grant(ctx, "grant", payload, refused=False)
        self.assertEqual(granted["status"], "committed")
        after = self._p2_knowledge(ctx)
        self.assertEqual(len(after["publications"]), len(publications) + 1,
                         "one grant is exactly one publication (+1 attempt)")
        refs = [fact.get("ref") for fact in after["publications"][-1]["facts"]]
        self.assertTrue(decision in refs or decision["ref"] in refs,
                        "the grant fact must cite the user decision evidence")
        committed = self._p2_state(ctx)
        # Identical operation and request: replay returns the original and adds nothing.
        replay = self._p2_grant(ctx, "grant", payload, refused=False)
        self.assertEqual(replay, granted)
        self.assertEqual(self._p2_state(ctx), committed, "replay must not add a second attempt")
        # A different operation after the grant was used is refused.
        self._p2_grant(ctx, "grant-again", payload, refused=True)
        self.assertEqual(self._p2_state(ctx), committed)

    def test_w04b_pre_unit_mapping_revision_requires_reapproval(self):
        self.run_stages(lifecycle=True,active_v6=True,revision=True,unit_revision=True)

    def test_w06_logical_pre_debt_migration_reapproval(self):
        self.run_stages(lifecycle=True,active_v6=True,revision=True,unit_revision=True,
                        capture="greenfield",logical_staging=True,capture_pre_revision=True)

    def test_w06_repeated_logical_pre_debt_migration(self):
        self.run_stages(lifecycle=True,active_v6=True,revision=True,unit_revision=True,
                        capture="greenfield",logical_staging=True,capture_pre_revision=2)

    def test_w06_migrated_capture_then_settled_remediation(self):
        self.run_stages(lifecycle=True,active_v6=True,revision=True,unit_revision=True,
                        capture="greenfield",logical_staging="skip_frontier",capture_pre_revision=2,
                        remediation="production",expand_scope=True,capture_post_revision=True)

    def test_w06_post_unit_remediation_reapproval_retains_aggregate(self):
        self.run_stages(lifecycle=True,active_v6=True,remediation="production",
                        expand_scope=True,remediation_units=True)

    def test_w06_enabled_no_capture_post_unit_remediation(self):
        self.run_stages(lifecycle=True,active_v6=True,remediation="production",
                        expand_scope=True,remediation_units=True,capture="no-capture")

    def test_w06_settled_capture_post_unit_remediation(self):
        for mode in (True,"skip_frontier"):
            with self.subTest(logical_staging=mode):
                self.run_stages(lifecycle=True,active_v6=True,remediation="production",
                    expand_scope=True,capture="greenfield",logical_staging=mode,capture_post_revision=True)

    def test_w06_traced_post_unit_remediation_preserves_completed_ownership(self):
        self.run_stages(lifecycle=True,active_v6=True,remediation="production",
                        expand_scope=True,remediation_units=True,planning_trace=True)

    def test_w06_independent_unit_prepare_and_arm_exclusion(self):
        self.exercise_disabled_intent(multi_unit=True,independent_units=True,host_attempts=True)

    def test_w04c_ordered_handover_failed_successor_retry(self):
        self.exercise_disabled_intent(multi_unit=True,shared_handover=True)

    def test_w04b_post_repair_dependency_revalidation_lifecycle(self):
        for mode in ("mutate", "revalidate"):
            with self.subTest(mode=mode):
                self.exercise_disabled_intent(multi_unit=True, post_repair=mode)

    def test_w06_shared_post_repair_dependency_revalidation(self):
        self.exercise_disabled_intent(multi_unit=True,shared_handover=True,post_repair="revalidate")

    def test_w06_staged_post_repair_dependency_revalidation(self):
        for shared in (False,True):
            with self.subTest(shared=shared):
                self.exercise_disabled_intent(multi_unit=True,post_repair="revalidate",
                                              staged_repair=True,shared_handover=shared)

    def test_w06_migrated_logical_post_repair_dependency_revalidation(self):
        for shared in (False,True):
            with self.subTest(shared=shared):
                self.exercise_disabled_intent(multi_unit=True,post_repair="revalidate",
                    staged_repair=True,shared_handover=shared,migrated_repair=True)

    def exercise_disabled_intent(self, *, recovery=False,veto=False,registry_conflict=False,multi_unit=False,
                                 shared_handover=False,post_repair=None,independent_units=False,staged_repair=False,
                                 migrated_repair=False, host_attempts=False):
        if migrated_repair:
            self.assertTrue(staged_repair and post_repair)
        if staged_repair:
            self.assertTrue(multi_unit and post_repair and not independent_units)
        if independent_units:
            self.assertTrue(multi_unit and not shared_handover and not post_repair)
        for name in (("wf_feature_development",) if recovery or registry_conflict or multi_unit else
                     ("wf_feature_development", "wf_bug_resolving", "wf_quick_update")):
            with self.subTest(workflow=name):
                ws = Workspace(self, index=False)
                root = ws.root
                if host_attempts:
                    for key, value in (("user.name", "Fixture"), ("user.email", "fixture@example.invalid")):
                        subprocess.run(["git", "-C", str(root), "config", key, value],
                                       check=True, capture_output=True)
                with (root / ".git/info/exclude").open("a", encoding="utf-8") as handle:
                    handle.write("\n.agents/orchestration/runtime/\n")
                workflow = WORKFLOW_ID
                folder = f".agents/orchestration/runtime/{workflow}-evidence/"
                def save(ref, value):
                    raw = canonical_bytes(value)
                    ws.write(ref, raw.decode("utf-8"))
                    return {"ref": ref, "sha256": sha256(raw)}
                plan = ".agents/plans/b07/implementation.md"
                source = "src/refund/new.py"
                verification = "tests/test_refund.py"
                plan_text = "# fixture change\nREQ-001 VP-001 TASK-001\n"
                second_source = "src/refund/second.py"
                reuse_path = "tests/existing_refund.py"
                knowledge_paths=[]
                staging_ref=None
                if staged_repair:
                    from test_check_knowledge_targets import INDEX,DOCS,REFUND,INDEX_HEAD,fence
                    from knowledge_staging_schedule import UNIT_SCHEDULE_CONTRACT,UNIT_DEADLINE
                    doc=DOCS[REFUND]
                    knowledge_paths=[INDEX,doc]
                    sources="src/refund/**, tests/**"
                    plan_text+="\n"+fence("knowledge_bootstrap: true\nknowledge_targets:\n"
                        f"  - capability: {REFUND}\n    doc: {doc}\n"
                        "    operation: create\n    capture_class: new_capability\n    tasks: [TASK-002]\n"
                        "knowledge_registry_changes:\n"
                        f"  - capability: {REFUND}\n    doc: {doc}\n"
                        f"    operation: register\n    sources: [{sources}]\n    tasks: [TASK-002]\n")
                    staging_ref=save(folder+"logical-staging.json",{"contract":UNIT_SCHEDULE_CONTRACT,
                        "writer_unit_id":"TASK-002","allowed_before_writer_units":["TASK-001"],
                        "allowed_before_writer_checkpoints":["PRE_IMPLEMENT_TESTING"],
                        "must_reconcile_by":UNIT_DEADLINE})["ref"]
                if multi_unit:
                    ws.write(reuse_path, "# existing read-only verification\n")
                    subprocess.run(["git", "add", "--", reuse_path], cwd=root, check=True, capture_output=True)
                    plan_text += ("\n```yaml\nexecution_units:\n"
                                  "  - unit_id: TASK-001\n    state: IMPLEMENTATION\n    role: implementer\n"
                                  "    required: true\n    dependencies: []\n    change_ids: [CHG-001]\n"
                                  "    paths: [" + source + "]\n"
                                  "    reuse_only_paths: [" + reuse_path + "]\n"
                                  "  - unit_id: TASK-002\n    state: IMPLEMENTATION\n    role: implementer\n"
                                  "    required: true\n    dependencies: [TASK-001]\n    change_ids: [CHG-002]\n"
                                  "    paths: [" + ", ".join([second_source]+([source] if shared_handover else [])+knowledge_paths) + "]\n"
                                  + ("    handover_paths: [" + source + "]\n" if shared_handover else "")
                                  + ("    allow_dependency_revalidation: true\n" if post_repair else "") + "```\n")
                    if independent_units:
                        plan_text=plan_text.replace("dependencies: [TASK-001]","dependencies: []")
                ws.write(plan, plan_text)
                orch = root / ".agents/orchestration"
                shutil.copytree(REPO_ROOT / ".agents/orchestration" / name, orch / name, dirs_exist_ok=True)
                shutil.copy2(REPO_ROOT / ".agents/orchestration/runtime-state.common.schema.json", orch)
                for slot in ("spec", "tasks", "verification_plan"):
                    ws.write(f".agents/plans/b07/{slot}.md", "REQ-001 VP-001 TASK-001\n")
                ws.write(".agents/plans/b07/implementation-report.md", "fixture actual implementation report\n")
                shutil.copytree(REPO_ROOT / DATA_REL, root / DATA_REL, dirs_exist_ok=True)
                (root / GATE).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(REPO_ROOT / GATE, root / GATE)
                subprocess.run(["git", "add", "-f", "--", plan], cwd=root, check=True, capture_output=True)
                ws.commit("plan fixture")
                if not staged_repair:
                    ws.write(".agents/project-knowledge.json", '{"mode":"opt_in"}' if registry_conflict else '{"mode":"disabled"}')
                status = {}
                status_preview(root, argparse.Namespace(policy_snapshot=None), status)
                policy = save(folder+"knowledge-policy.json", status["policy_snapshot"])
                artifacts = {"implementation_plan": plan}
                approval = {"status": "approved", "knowledge_approval_ref": "fixture-approval",
                            "approved_scope": ([source, second_source]+knowledge_paths) if multi_unit else [source],
                            "approved_verification_scope": [verification, reuse_path] if multi_unit else [verification]}
                state_ref = f".agents/orchestration/runtime/{workflow}.json"
                planning = {"wf_feature_development": "PLANNING", "wf_bug_resolving": "FIX_PLANNING",
                            "wf_quick_update": "QUICK_PLANNING"}[name]
                model_text = (orch / name / "state-model.md").read_text(encoding="utf-8")
                template = json.loads(re.search(r"## Runtime state template[\s\S]*?```json\n([\s\S]*?)\n```", model_text).group(1))
                template.update(workflow_id=workflow, workflow_definition_version=6,
                                active_agent=model(root, name)[0][planning][0], status="running")
                template["approval"].update(approval, required=True)
                template["execution"].update(project_knowledge=fragment(policy))
                template["metadata"]["updated_at"] = "2026-10-24T12:00:00+00:00"
                template["artifacts"].update(artifacts)
                for slot in ("spec", "tasks", "verification_plan"):
                    template["artifacts"][slot] = f".agents/plans/b07/{slot}.md"
                template["artifacts"]["implementation_report"] = ".agents/plans/b07/implementation-report.md"
                template["artifacts"]["pre_test_execution_plan"] = folder+"pre-plan.json"
                template["artifacts"]["test_execution_plan"] = folder+"test-plan.json"
                save(folder+"pre-baseline.json", [])
                save(folder+"pre-plan.json", {"verification_plan_ref": template["artifacts"]["verification_plan"],
                    "source_snapshot_ref": folder+"pre-baseline.json",
                    "obligations": [{"requirement_or_case_ids": ["REQ-001", "VP-001"], "expected_result": "fixture"}]})
                save(folder+"test-plan.json", {"selected_cases": {"direct": ["VP-001"], "impacted_regression": [], "conditional": []},
                    "unresolved_cases": [], "source_change_ref": template["artifacts"]["implementation_report"]})
                # Enter PLAN_REVIEW through the actual publishers, then bind the
                # checked plan under recorded ordinary approval (v6 C1 route).
                state = copy.deepcopy(template)
                state.update(current_state=planning)
                state["approval"].update(required=False, status="not_required")
                save(state_ref, state)
                owner = "a" * 64
                scope = save(folder+"scope.json", make_scope_check(root, workflow, plan, policy["sha256"],
                             approval["approved_scope"] + approval["approved_verification_scope"],
                             template["artifacts"], [plan], staging_ref))
                semantic = plan_check(root, state, {"scope_check": scope})
                self.assertEqual(semantic["outcome"], "passed" if staged_repair else "not_enabled",semantic)
                checked = save(folder+"plan-check.json", semantic)
                edge = next(e for e in model(root, name)[1] if e[0] == planning and e[3] == "PLAN_REVIEW")
                decision = {"contract": "orchestrator-transition-decision/v1", "workflow_id": workflow,
                            "from_state": planning, "event": edge[1], "to_state": "PLAN_REVIEW", "guard": edge[2],
                            "rationale": "fixture reviewed mechanical scope", "evidence": [checked],
                            "plan_check": checked}
                before = save(state_ref, state)
                publish_transition(root, state_ref, before["sha256"],
                    {"event": edge[1], "target": "PLAN_REVIEW",
                     "decision": save(folder+"plan-review-entry.json", decision)})
                state = json.loads((root / state_ref).read_text(encoding="utf-8"))
                approved_state = copy.deepcopy(state)
                approved_state["approval"].update(approval, required=True)
                approved_state["approval"]["approved_plan_artifacts"] = [
                    {"path": approved_state["artifacts"][slot],
                     "sha256": sha256((root / approved_state["artifacts"][slot]).read_bytes())}
                    for slot in ("implementation_plan", "spec", "tasks", "verification_plan")]
                before = save(state_ref, state)
                publish_transition(root, state_ref, before["sha256"],
                    {"candidate": save(folder+"ordinary-approval.json", approved_state)}, update=True)
                state = json.loads((root / state_ref).read_text(encoding="utf-8"))
                baseline = save(folder+"aggregate.json", capture_v2_baseline(root))
                req = {"plan_check": checked, "baseline": baseline}
                intent = bind_checked(root, state, req)
                self.assertEqual(intent["outcome"], "passed" if staged_repair else "not_enabled",intent)
                req["intent"] = save(folder+"intent.json", intent["knowledge_intent"])
                original = save(state_ref, state)
                if registry_conflict:
                    from test_check_knowledge_targets import INDEX, INDEX_HEAD
                    policy_raw = (root / policy["ref"]).read_bytes()
                    intent_raw = (root / req["intent"]["ref"]).read_bytes()
                    before = (root / state_ref).read_bytes()
                    ws.write(INDEX, INDEX_HEAD)
                    observed = sha256((root / INDEX).read_bytes())
                    for phase, request, extra in (
                        ("activation-plan", {"scope_check": scope}, []),
                        ("activation-intent", req, [])):
                        with self.subTest(phase=phase):
                            request_ref = save(folder+"conflict-request.json", request)
                            proc = subprocess.run([sys.executable, str(REPO_ROOT / ".agents/scripts/knowledge_runtime.py"),
                                "--root", str(root), "--state", state_ref, "--phase", phase,
                                "--core-request", request_ref["ref"], *extra], capture_output=True, text=True, encoding="utf-8")
                            self.assertEqual(proc.returncode, 1, proc.stdout+proc.stderr)
                            refusal = json.loads(proc.stdout)
                            finding = refusal["findings"][0]
                            self.assertEqual(finding["code"], "registry_conflict")
                            self.assertEqual(finding["observed_registry_digest"], observed)
                            self.assertEqual(finding["policy_snapshot"], policy)
                            self.assertEqual(refusal["operation_outcome"]["action"], "successor_reapproval")
                            self.assertFalse(refusal["operation_outcome"]["retry_safe"])
                            self.assertTrue(refusal["operation_outcome"]["successor_requires_explicit_approval"])
                            self.assertFalse(refusal["transition_authorized"])
                            self.assertEqual((root / state_ref).read_bytes(), before)
                            self.assertEqual((root / policy["ref"]).read_bytes(), policy_raw)
                            self.assertEqual((root / req["intent"]["ref"]).read_bytes(), intent_raw)
                    continue
                result = publish_update(root, state_ref, original["sha256"], "bind", req)
                self.assertFalse(result["transition_authorized"])
                persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                self.assertEqual(persisted["current_state"], "PLAN_REVIEW")
                # Count actual verified intent reads in this single context
                # invocation; ordinary scope/plan and pointer guards remain.
                import check_knowledge_targets as targets
                import knowledge_core as core
                actual_read = targets.evidence_json
                with patch.object(targets, "evidence_json", wraps=actual_read) as intent_reads, \
                        patch.object(core, "evidence_json", wraps=actual_read) as pointer_reads:
                    self.assertEqual(context(root, persisted)[1], intent["knowledge_intent"])
                    calls = [c for reader in (intent_reads, pointer_reads) for c in reader.call_args_list
                             if len(c.args)>=2 and c.args[1]==req["intent"]["ref"]]
                    self.assertEqual(len(calls), 1)
                # No reuse across invocations: changing even formatting of
                # immutable bytes must fail, with state and pin untouched.
                intent_path = root / req["intent"]["ref"]
                original_intent_bytes = intent_path.read_bytes()
                try:
                    intent_path.write_bytes(original_intent_bytes+b" ")
                    with self.assertRaises(CheckError):
                        context(root, persisted)
                finally:
                    intent_path.write_bytes(original_intent_bytes)
                # Real Git + actual ordinary result checker for all delivery names; the child return
                # is a fixture, never a claim of installed agent execution.
                # Real route into IMPLEMENTATION: approved entry, an actual PRE
                # tester cycle and the baseline_ready transition, so the whole
                # ordinary chain stays publisher-verified (strict v6 history).
                verification = "tests/test_refund.py"
                def publish_advance(advance_event, target, *, recovery_resolution=None, completion=None):
                    nonlocal persisted
                    source_state = persisted["current_state"]
                    edge = next(e for e in model(root, name)[1]
                                if (e[0], e[1], e[3]) == (source_state, advance_event, target))
                    decision = {"contract": "orchestrator-transition-decision/v1", "workflow_id": workflow,
                                "from_state": source_state, "event": advance_event, "to_state": target,
                                "guard": edge[2], "rationale": "fixture ordinary evaluation", "evidence": [checked],
                                "approval_ref": persisted["approval"]["knowledge_approval_ref"]}
                    if recovery_resolution is not None:
                        decision["recovery_resolution"] = recovery_resolution
                        decision["evidence"].append(recovery_resolution)
                    if target=="PLAN_REVIEW":
                        decision["plan_check"]=checked
                    before = save(state_ref, persisted)
                    publish_transition(root, state_ref, before["sha256"],
                        {"event": advance_event, "target": target,
                         "decision": save(folder + f"decision-{len(persisted['history'])+1}.json", decision),
                         **({"completion":completion} if completion is not None else {})})
                    persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                    self.assertEqual(persisted["current_state"], target)
                def native_session(active, boundary, claim, action, action_path):
                    """Real parent session transcript with admitted/started/terminal records; the capture parser runs on it."""
                    from harness_evidence_fixture import NativeEvidenceFixture, MODEL
                    from capture_context_observation import capture as capture_observation, selected_gate
                    did = boundary["dispatch_id"]
                    session = ws.outside / (did + ".jsonl")
                    session.write_bytes(NativeEvidenceFixture.transcript(action=action, action_path=action_path)
                                        .replace(b".codex/AGENTS.md", selected_gate(root, MODEL).encode()))
                    session_sha = sha256(str(session.resolve()).encode())
                    admission = save(lifecycle_ref(workflow, active, "admitted"), {
                        "contract": "knowledge-core-native-admission/v1", "workflow_id": workflow, "boundary": active,
                        "claim": claim, "dispatch_id": did, "role": boundary["role"], "state": boundary["state"],
                        "attempt_id": boundary["attempt_id"], "tool_call_id": did, "index": 0})
                    started = save(lifecycle_ref(workflow, active, "started"), {
                        "contract": "knowledge-core-native-start/v1", "admission": admission, "child_id": did,
                        "session_sha256": session_sha})
                    save(lifecycle_ref(workflow, active, "terminal"), {
                        "contract": "knowledge-core-native-terminal/v1", "admission": admission, "started": started,
                        "child_id": did, "session_sha256": session_sha, "status": "completed"})
                    observed = capture_observation(root, workflow, active, session)
                    self.assertEqual(observed["verdict"], "evidenced", observed)
                    return save(folder + did + "-context.json", observed)

                def host_start(active, boundary, claim, action_path, *, race=False):
                    from harness_evidence_fixture import NativeEvidenceFixture, MODEL
                    from capture_context_observation import selected_gate
                    did = boundary["dispatch_id"]
                    revision = sha256((root / state_ref).read_bytes())
                    params = {"workflow_id": workflow, "expected_revision": revision,
                              "action": "claim", "payload": {"boundary": active, "claim": claim}}
                    if race:
                        from concurrent.futures import ThreadPoolExecutor
                        from threading import Barrier
                        barrier = Barrier(2)
                        def contender(index):
                            barrier.wait()
                            try:
                                return _host_request(root, "submit", {
                                    **params, "operation_id": f"{workflow}:{did}-race-{index}"})
                            except _knowledge_operations.OperationError as exc:
                                return exc
                        with ThreadPoolExecutor(max_workers=2) as executor:
                            outcomes = list(executor.map(contender, range(2)))
                        winners = [item for item in outcomes if isinstance(item, dict)]
                        losers = [item for item in outcomes if isinstance(item, _knowledge_operations.OperationError)]
                        self.assertEqual(len(winners), 1)
                        self.assertEqual(len(losers), 1)
                        self.assertIn(losers[0].code, ("stale_revision", "slot_busy"))
                        served = winners[0]
                    else:
                        served = _host_request(root, "submit", {
                            **params, "operation_id": f"{workflow}:{did}-host-claim"})
                    claimed = served["result"]
                    self.assertEqual(claimed["status"], "committed")
                    self.assertEqual(claimed["result"]["outcome"], "claimed")
                    attempt_id = claimed["result"]["attempt_id"]
                    session = ws.outside / (did + ".jsonl")
                    session.write_bytes(NativeEvidenceFixture.transcript(
                        action="write", action_path=action_path).replace(
                            b".codex/AGENTS.md", selected_gate(root, MODEL).encode()))
                    event = {"tool_call_id": did, "index": 0, "role": boundary["role"]}
                    _host_request(root, "native-event", {
                        "workflow_id": workflow, "attempt_id": attempt_id,
                        "event": {**event, "status": "admitted"}},
                        reservation=served["reservation"])
                    _host_request(root, "native-event", {
                        "workflow_id": workflow, "attempt_id": attempt_id,
                        "event": {**event, "status": "started", "child_id": did,
                                  "session_file": str(session.resolve())}})
                    return {"attempt_id": attempt_id, "workspace": Path(claimed["result"]["workspace"]),
                            "session": session, "event": event, "dispatch_id": did}

                def host_refusal(operation_id, action, payload, *, revision=None):
                    before_bytes = (root / state_ref).read_bytes()
                    before_state = json.loads(before_bytes)
                    with self.assertRaises(_knowledge_operations.OperationError) as refused:
                        _submit_request(root, workflow, revision or sha256(before_bytes),
                                        operation_id, action, payload)
                    after_state = json.loads((root / state_ref).read_bytes())
                    before_head = before_state.pop("operation_head", None)
                    after_head = after_state.pop("operation_head", None)
                    self.assertEqual(after_state, before_state)
                    if before_head != after_head:
                        with self.assertRaises(_knowledge_operations.OperationError) as replayed:
                            _host_request(root, "operation", {"operation_id": operation_id})
                        self.assertEqual(replayed.exception.code, refused.exception.code)
                    return refused.exception

                def host_finish(active, attempt):
                    from capture_context_observation import capture as capture_observation
                    frozen = _host_request(root, "native-event", {
                        "workflow_id": workflow, "attempt_id": attempt["attempt_id"],
                        "event": {**attempt["event"], "status": "completed",
                                  "child_id": attempt["dispatch_id"],
                                  "session_file": str(attempt["session"].resolve())}})["result"]
                    snapshot = frozen["snapshot"]
                    self.assertIsNotNone(snapshot)
                    reconciled = _submit_request(root, workflow,
                        sha256((root / state_ref).read_bytes()),
                        f"{workflow}:{attempt['dispatch_id']}-host-integrate", "reconcile-snapshot",
                        {"attempt_id": attempt["attempt_id"], "oid": snapshot["oid"],
                         "expected_old_oid": snapshot["base_oid"], "decision": "integrate"})
                    self.assertEqual(reconciled["status"], "committed")
                    observed = capture_observation(root, workflow, active, attempt["session"])
                    self.assertEqual(observed["verdict"], "evidenced", observed)
                    return save(folder + attempt["dispatch_id"] + "-context.json", observed)

                def stage_tool(action, *args):
                    code, stdout, stderr = run_tester_stage(
                        [action, "--root", str(root), "--workflow-id", workflow, *args])
                    self.assertEqual(code, 0, stdout + stderr)
                    return json.loads(stdout)
                def cancel_terminal(recovery_resolution):
                    # v6 historical audits require a complete ordinary chain to a
                    # real terminal; the explicit no-start/interrupted resolution
                    # drives the sanctioned BLOCKED -> CANCELLED cancellation.
                    nonlocal persisted
                    blocker_state = copy.deepcopy(persisted)
                    blocker_state["execution"]["blocker"] = {
                        "resume_target": persisted["current_state"], "reason": "fixture cancelled terminal"}
                    before = save(state_ref, persisted)
                    publish_transition(root, state_ref, before["sha256"],
                        {"candidate": save(folder+"terminal-blocker.json", blocker_state)}, update=True)
                    persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                    blocked_event = next(e for e in model(root, name)[1]
                                         if e[0] == persisted["current_state"] and e[3] == "BLOCKED")[1]
                    publish_advance(blocked_event, "BLOCKED", recovery_resolution=recovery_resolution)
                    # Ordinary transition-publish refuses CANCELLED (CancelB): use the
                    # host `cancel` action with a fresh retained user decision.
                    consent = _host_request(root, "put-evidence", {
                        "workflow_id": workflow, "name_hint": "user-cancel-decision.md",
                        "content_text": "User decision: cancel this workflow.\n"})["result"]
                    cancelled = _submit_request(root, workflow,
                        sha256((root / state_ref).read_bytes()),
                        f"{workflow}:terminal-host-cancel", "cancel", {"user_decision_ref": consent})
                    self.assertEqual(cancelled["status"], "committed", cancelled)
                    persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                    self.assertEqual(persisted["current_state"], "CANCELLED")
                publish_advance("approved", "PRE_IMPLEMENT_TESTING")
                pre_did="pre_implement_testing-1-1"
                def settle_pre(visit,*,success):
                    nonlocal persisted,pre_did
                    pre_prefix=folder+("pre-"+str(visit)+"-" if migrated_repair else "pre-")
                    opened = stage_tool("open", "--case-id", "VP-001", "--requirement-id", "REQ-001")
                    token = opened["cycle_token"]
                    persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                    pre_did = f"pre_implement_testing-{visit}-1"
                    pre_dispatch = build_dispatch(workflow_id=workflow, dispatch_id=pre_did,
                        current_state="PRE_IMPLEMENT_TESTING", agent="tester", variant="tester.pre",
                        allowed_events=["baseline_ready", "pre_testing_blocked", "spec_or_scope_change_required"] if migrated_repair else ["baseline_ready", "pre_testing_blocked"],
                        mutation_boundary={"ownership": "test_only", "write_intent": "test_artifacts",
                                           "baseline_required": True})
                    pre_dispatch["agent_config"]["repository_root"] = str(root)
                    pre_dispatch_ref = save(pre_prefix+"dispatch.json", pre_dispatch)
                    pre_request = {"dispatch": pre_dispatch_ref, "allowed_paths": [verification]}
                    if multi_unit:
                        original_state = (root/state_ref).read_bytes()
                        with self.assertRaises(CheckError) as denied:
                            prepare(root,persisted,{**pre_request,"allowed_paths":[verification,reuse_path]})
                        self.assertEqual(denied.exception.code,"reuse_only_mutation_forbidden")
                        reused = root/reuse_path
                        original_reuse = reused.read_bytes()
                        try:
                            reused.write_bytes(original_reuse+b"# unauthorized drift\n")
                            with self.assertRaises(CheckError) as denied:
                                prepare(root,persisted,pre_request)
                            if migrated_repair and visit>1:
                                # First allocation under a migrated intent must
                                # preserve the predecessor workspace before the
                                # later global reuse-only delta guard can run.
                                self.assertEqual(denied.exception.code,"unit_staging_invalid")
                                self.assertIn("Logical migration preflight differs from retained predecessor debt and workspace",
                                              str(denied.exception))
                            else:
                                self.assertEqual(denied.exception.code,"reuse_only_mutation_forbidden",str(denied.exception))
                        finally:
                            reused.write_bytes(original_reuse)
                        self.assertEqual((root/state_ref).read_bytes(),original_state)
                    pre_proposal = prepare(root, persisted, pre_request)
                    pre_request["baseline"] = save(pre_prefix+"dispatch-baseline.json", pre_proposal["baseline"])
                    pre_request["preflight"] = save(pre_prefix+"dispatch-preflight.json", pre_proposal["preflight"])
                    pre_boundary = dict(pre_proposal["boundary"],
                        baseline=pre_request["baseline"], preflight=pre_request["preflight"])
                    pre_request["boundary"] = save(pre_prefix+"dispatch-boundary.json", pre_boundary)
                    if host_attempts:
                        pre_armed = _submit_request(root, workflow, save(state_ref, persisted)["sha256"],
                            f"{workflow}:{pre_did}-host-arm", "arm", pre_request)
                        self.assertEqual(pre_armed["status"], "committed")
                    else:
                        pre_armed = publish_update(root, state_ref, save(state_ref, persisted)["sha256"], "arm", pre_request)
                    pre_claim = save(pre_prefix+"claim.json", {"contract": CLAIM, "workflow_id": workflow,
                        "boundary": pre_request["boundary"], "dispatch_id": pre_did,
                        "intent_digest": req["intent"]["sha256"]})
                    if host_attempts:
                        pre_attempt = host_start(pre_request["boundary"], pre_boundary, pre_claim, verification)
                        pre_file = pre_attempt["workspace"] / verification
                        pre_file.parent.mkdir(parents=True, exist_ok=True)
                        pre_file.write_text(("fixture verification visit "+str(visit)+"\n"
                                             if migrated_repair else "fixture disabled-policy verification\n"),
                                            encoding="utf-8")
                        pre_native = host_finish(pre_request["boundary"], pre_attempt)
                    else:
                        publish_update(root, state_ref, pre_armed["state_sha256"], "claim",
                            {"boundary": pre_request["boundary"], "claim": pre_claim})
                        pre_native = native_session(pre_request["boundary"], pre_boundary, pre_claim, "write", verification)
                    persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                    pre_observation = pre_native if recovery else None
                    pre_manifest = save(pre_prefix+"manifest.json", {"workflow_id": workflow,
                        "verification_plan_ref": persisted["artifacts"]["verification_plan"],
                        "source_snapshot_ref": folder+"pre-baseline.json",
                        "entries": [{"artifact_id": "A1", "requirement_or_case_ids": ["REQ-001", "VP-001"]}]})
                    # Tester close reads the canonical writable alias. The
                    # committed delivery retains immutable evidence per cycle.
                    pre_report_ref = folder+"pre-test-report.md"
                    ws.write(pre_report_ref, "\x60\x60\x60yaml\npre_test_report:\n  status: "+("ready" if success else "failed")+"\n  cycle_token: "+token+
                        "\n  pre_test_execution_plan_ref: "+folder+"pre-plan.json\n  manifest_ref: "+pre_manifest["ref"]+
                        "\n  source_snapshot_ref: "+folder+"pre-baseline.json\n  observations:\n"+
                        "    - artifact_id: A1\n      requirement_or_case_ids: [REQ-001, VP-001]\n      observation: passed\n"+
                        "  blockers: "+("[]\n" if success else "\n    - classification: verification_plan_gap\n      detail: fixture requires explicit scope reapproval\n")+"\x60\x60\x60\n")
                    if not host_attempts:
                        ws.write(verification, ("fixture verification visit "+str(visit)+"\n"
                                               if migrated_repair else "fixture disabled-policy verification\n"))
                    pre_payload = build_result(root, workflow_id=workflow, dispatch_id=pre_did, agent="tester",
                        executor_agent="tester", current_state="PRE_IMPLEMENT_TESTING", variant="tester.pre",
                        proposed_event="baseline_ready" if success else "spec_or_scope_change_required", changed_paths=[verification])
                    pre_payload["context_preflight"]["role_instruction"] = ".agents/agent_instructions/tester.md"
                    pre_payload["result"] = {"pre_test_report": {"status": "ready" if success else "failed", "cycle_token": token,
                        "report_ref": pre_report_ref, "manifest_ref": pre_manifest["ref"]}}
                    pre_ret = save(pre_prefix+"return.json", pre_payload)
                    pre_ordinary = save(pre_prefix+"ordinary.json", build_evidence(dispatch_id=pre_did,
                        baseline_ref=pre_request["baseline"]["ref"], actual_changed_paths=[verification],
                        gate_paths_read=[GATE]))
                    pre_code, pre_report, _ = build_report(argparse.Namespace(
                        dispatch=pre_dispatch_ref["ref"], result=pre_ret["ref"], boundary_evidence=pre_ordinary["ref"],
                        context_observation=pre_observation["ref"] if pre_observation else None), root)
                    self.assertEqual(pre_code, 0, pre_report)
                    pre_acceptance = save(pre_prefix+"acceptance.json", pre_report)
                    persisted["metadata"]["raw_context"]["agent_outputs"].append({
                        "result_contract": "result-contract/v1", "dispatch_id": pre_did, "agent": "tester",
                        "variant": "tester.pre", "result_ref": pre_ret["ref"],
                        "acceptance_ref": pre_acceptance["ref"]})
                    persisted["artifacts"]["pre_test_report"] = pre_report_ref
                    persisted["artifacts"]["base_spec_test_manifest"] = pre_manifest["ref"]
                    before = save(state_ref, persisted)
                    publish_transition(root, state_ref, before["sha256"],
                        {"candidate": save(pre_prefix+"ordinary-update.json", persisted)}, update=True)
                    stage_tool("close")
                    persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                    pre_resolution_request = {"return": pre_ret, "ordinary_evidence": pre_ordinary,
                                              "acceptance": pre_acceptance}
                    if pre_observation:
                        pre_resolution_request["context_observation"] = pre_observation
                    pre_resolved = resolve(root, persisted, pre_resolution_request)
                    pre_resolution_request["receipt"] = save(pre_prefix+"receipt.json", pre_resolved["receipt"])
                    pre_resolution = dict(pre_resolved["resolution"])
                    pre_resolution["receipt"] = pre_resolution_request["receipt"]
                    pre_resolution_request["resolution"] = save(pre_prefix+"resolution.json", pre_resolution)
                    before = save(state_ref, persisted)
                    pre_committed = publish_update(root, state_ref, before["sha256"], "commit", pre_resolution_request)
                    self.assertIs(pre_committed["ordinary_success"],success)
                    persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                    return pre_resolution_request["receipt"]

                if migrated_repair:
                    predecessor=settle_pre(1,success=False)
                    publish_advance("spec_or_scope_change_required",planning)
                    old_intent=req["intent"]
                    old_checked=checked
                    ws.write(plan,plan_text.replace("change_ids: [CHG-001]","change_ids: [CHG-099]"))
                    revised_scope=save(folder+"migration-scope.json",make_scope_check(root,workflow,plan,policy["sha256"],
                        approval["approved_scope"]+approval["approved_verification_scope"],
                        persisted["artifacts"],[plan],staging_ref))
                    semantic=plan_check(root,persisted,{"scope_check":revised_scope})
                    self.assertEqual(semantic["outcome"],"passed",semantic)
                    proof=semantic["unit_revision"]
                    self.assertEqual(proof["previous_intent"],old_intent)
                    self.assertEqual(proof["previous_plan_check"],old_checked)
                    self.assertEqual(proof["previous_result"],predecessor)
                    self.assertTrue(proof["logical_debt_migration"]["pending"])
                    checked=save(folder+"migration-plan-check.json",semantic)
                    publish_advance(edge[1],"PLAN_REVIEW")
                    revised_req={"plan_check":checked,"baseline":baseline}
                    prior_approval=copy.deepcopy(persisted)
                    prior_approval["approval"].update(approval,required=True)
                    before=(root/state_ref).read_bytes()
                    with self.assertRaisesRegex(CheckError,"new explicit approval"):
                        bind_checked(root,prior_approval,revised_req)
                    self.assertEqual((root/state_ref).read_bytes(),before)
                    approved_state=copy.deepcopy(persisted)
                    approved_state["approval"].update(approval,required=True,
                        knowledge_approval_ref="fixture-logical-migration-approval")
                    publish_transition(root,state_ref,sha256(before),{"candidate":save(
                        folder+"migration-approval.json",approved_state)},update=True)
                    persisted=json.loads((root/state_ref).read_bytes())
                    intent=bind_checked(root,persisted,revised_req)
                    self.assertEqual(intent["outcome"],"passed",intent)
                    req={**revised_req,"intent":save(folder+"migration-intent.json",intent["knowledge_intent"])}
                    publish_update(root,state_ref,sha256((root/state_ref).read_bytes()),"bind",req)
                    persisted=json.loads((root/state_ref).read_bytes())
                    publish_advance("approved","PRE_IMPLEMENT_TESTING")
                    migrated=settle_pre(2,success=True)
                    value=json.loads((root/migrated["ref"]).read_bytes())
                    self.assertEqual(value["unit_debt"]["migration_digest"],canonical_digest(proof))
                    self.assertEqual(value["unit_debt"]["pending_before"],proof["logical_debt_migration"]["pending"])
                else:
                    settle_pre(1,success=True)
                publish_advance("baseline_ready", "IMPLEMENTATION")
                self.assertEqual(persisted["active_agent"], "implementer")
                event = "fix_ready" if name == "wf_bug_resolving" else "implementation_ready"
                if multi_unit:
                    def unit_request(uid, did, paths):
                        envelope = build_dispatch(workflow_id=workflow, dispatch_id=did,
                                                   allowed_events=[event,"compile_failed","blocked"])
                        envelope["agent_config"]["repository_root"]=str(root)
                        if uid is not None:
                            envelope["execution_unit_id"]=uid
                        return {"dispatch":save(folder+did+"-dispatch.json",envelope),
                                "allowed_paths":paths}
                    second_scope=[second_source]+([source] if shared_handover else [])+knowledge_paths
                    def finalize_unit(uid,did,path,*,success=True,mutate=True):
                        nonlocal persisted
                        scope=second_scope if uid=="TASK-002" else [path]
                        r=unit_request(uid,did,scope)
                        q=prepare(root,persisted,r)
                        r["baseline"]=save(folder+did+"-baseline.json",q["baseline"])
                        r["preflight"]=save(folder+did+"-preflight.json",q["preflight"])
                        r["boundary"]=save(folder+did+"-boundary.json",
                            {**q["boundary"],"baseline":r["baseline"],"preflight":r["preflight"]})
                        before=save(state_ref,persisted)
                        if staged_repair and did=="unit-first-repair":
                            alterations={"writer_receipt":{"ref":folder+"forged.json","sha256":"0"*64}}
                            if migrated_repair:
                                alterations["migration_digest"]="0"*64
                            state_bytes=(root/state_ref).read_bytes()
                            for field,value in alterations.items():
                                forged=copy.deepcopy(q["boundary"])
                                forged["unit_post_repair"][field]=value
                                forged.update(baseline=r["baseline"],preflight=r["preflight"])
                                bad={**r,"boundary":save(folder+"forged-repair-"+field+"-boundary.json",forged)}
                                try:
                                    with self.subTest(forged_repair=field), self.assertRaises(CheckError) as refused:
                                        publish_update(root,state_ref,before["sha256"],"arm",bad)
                                    self.assertEqual(refused.exception.code,"core_boundary_invalid")
                                    self.assertEqual(str(refused.exception),
                                                     "Boundary pointer differs from prepared dispatch; differing keys: unit_post_repair")
                                    self.assertEqual((root/state_ref).read_bytes(),state_bytes)
                                finally:
                                    (root/bad["boundary"]["ref"]).unlink(missing_ok=True)
                        if independent_units and uid=="TASK-001":
                            from runtime_state_publication import StateConflictError
                            # Both independent proposals are eligible against the
                            # same idle state. Exactly one may arm its boundary.
                            other=unit_request("TASK-002","independent-racing-unit",second_scope)
                            other_q=prepare(root,persisted,other)
                            self.assertEqual(other_q["boundary"]["unit_dependency_receipts"],{})
                            self.assertNotEqual(other_q["boundary"]["slot_id"],q["boundary"]["slot_id"])
                            for key in ("baseline","preflight"):
                                other[key]=save(folder+"independent-race-"+key+".json",other_q[key])
                            other["boundary"]=save(folder+"independent-race-boundary.json",
                                {**other_q["boundary"],"baseline":other["baseline"],"preflight":other["preflight"]})
                            self.addCleanup((root / other["boundary"]["ref"]).unlink, missing_ok=True)
                        if host_attempts:
                            arm_response = _submit_request(root, workflow, before["sha256"],
                                f"{workflow}:{did}-host-arm", "arm", r)
                            self.assertEqual(arm_response["status"], "committed")
                            armed = arm_response["result"]
                        else:
                            armed=publish_update(root,state_ref,before["sha256"],"arm",r)
                        if independent_units and uid=="TASK-001":
                            armed_bytes=(root/state_ref).read_bytes()
                            armed_state=json.loads(armed_bytes)
                            if host_attempts:
                                stale = host_refusal(f"{workflow}:{did}-stale-other-arm",
                                                     "arm", other, revision=before["sha256"])
                                self.assertEqual(stale.code, "stale_revision")
                                occupied = host_refusal(f"{workflow}:{did}-other-arm", "arm", other)
                                self.assertIn("Cannot arm another unresolved boundary", str(occupied))
                                armed_bytes = (root/state_ref).read_bytes()
                                armed_state = json.loads(armed_bytes)
                            else:
                                with self.assertRaises(StateConflictError):
                                    publish_update(root,state_ref,before["sha256"],"arm",other)
                                with self.assertRaisesRegex(CheckError,"Cannot arm another unresolved boundary"):
                                    publish_update(root,state_ref,armed["state_sha256"],"arm",other)
                            with self.assertRaisesRegex(CheckError,"Outstanding boundary or dispatch claim"):
                                prepare(root,armed_state,other)
                            self.assertEqual((root/state_ref).read_bytes(),armed_bytes)
                            self.assertEqual(armed_state["execution"]["project_knowledge"]["outstanding_boundary"],r["boundary"])
                            wrong_claim=save(folder+"independent-race-claim.json",{"contract":CLAIM,
                                "workflow_id":workflow,"boundary":other["boundary"],
                                "dispatch_id":"independent-racing-unit","intent_digest":req["intent"]["sha256"]})
                            if host_attempts:
                                refused = host_refusal(f"{workflow}:{did}-wrong-claim", "claim",
                                    {"boundary":other["boundary"],"claim":wrong_claim})
                                self.assertIn("Dispatch claim differs from armed role/state/intent", str(refused))
                            else:
                                with self.assertRaisesRegex(CheckError,"Dispatch claim differs from armed role/state/intent"):
                                    publish_update(root,state_ref,armed["state_sha256"],"claim",
                                                   {"boundary":other["boundary"],"claim":wrong_claim})
                                self.assertEqual((root/state_ref).read_bytes(),armed_bytes)
                        claim=save(folder+did+"-claim.json",{"contract":CLAIM,"workflow_id":workflow,
                            "boundary":r["boundary"],"dispatch_id":did,"intent_digest":req["intent"]["sha256"]})
                        if host_attempts:
                            unit_attempt = host_start(r["boundary"], q["boundary"], claim, scope[0],
                                                      race=independent_units and uid=="TASK-001")
                            claimed = {"state_sha256": sha256((root/state_ref).read_bytes())}
                        else:
                            claimed=publish_update(root,state_ref,armed["state_sha256"],"claim",
                                                   {"boundary":r["boundary"],"claim":claim})
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        if not host_attempts:
                            native_session(r["boundary"],q["boundary"],claim,"write",scope[0])
                        if independent_units and uid=="TASK-001":
                            claimed_bytes=(root/state_ref).read_bytes()
                            if host_attempts:
                                refused = host_refusal(f"{workflow}:{did}-duplicate-claim", "claim",
                                    {"boundary":r["boundary"],"claim":claim})
                                self.assertEqual(refused.code, "slot_busy")
                                persisted = json.loads((root/state_ref).read_bytes())
                            else:
                                with self.assertRaisesRegex(CheckError,"Exactly one unclaimed armed boundary required"):
                                    publish_update(root,state_ref,claimed["state_sha256"],"claim",
                                                   {"boundary":r["boundary"],"claim":claim})
                                self.assertEqual((root/state_ref).read_bytes(),claimed_bytes)
                        with self.assertRaises(CheckError):
                            prepare(root,persisted,unit_request("TASK-002","parallel-forbidden",[second_source]))
                        changed=list(scope) if mutate else []
                        if staged_repair and not success:
                            # Failed original writer may mutate production but
                            # must leave actual pending capture for its retry.
                            changed=[path for path in changed if path not in knowledge_paths]
                        for item in changed:
                            if staged_repair and item==INDEX:
                                ws.write(INDEX,INDEX_HEAD+f"| {REFUND} | {doc} | {sources} |\n")
                            elif staged_repair and item==doc:
                                ws.write(doc,f"# Refund fixture\n\nChange {workflow}. [history](../../../.agents/plans/b07/)\n")
                            else:
                                if host_attempts:
                                    changed_file = unit_attempt["workspace"] / item
                                    changed_file.parent.mkdir(parents=True, exist_ok=True)
                                    changed_file.write_text("fixture unit "+uid+" "+did+"\n", encoding="utf-8")
                                else:
                                    ws.write(item,"fixture unit "+uid+" "+did+"\n")
                        if host_attempts:
                            host_finish(r["boundary"], unit_attempt)
                            persisted = json.loads((root/state_ref).read_text(encoding="utf-8"))
                        payload=build_result(root,workflow_id=workflow,dispatch_id=did,
                                             changed_paths=changed,proposed_event=event if success else "compile_failed")
                        payload["result"]["compile_validation"]["result"]="passed" if success else "failed"
                        payload["result"]["impact_handoff"]["changed_files"]=changed
                        ret=save(folder+did+"-return.json",payload)
                        ordinary=save(folder+did+"-ordinary.json",build_evidence(
                            dispatch_id=did,baseline_ref=r["baseline"]["ref"],actual_changed_paths=changed,
                            gate_paths_read=[GATE]))
                        final_request = {"boundary":r["boundary"],"return":ret,"ordinary_evidence":ordinary}
                        final_revision = sha256((root/state_ref).read_bytes())
                        if host_attempts:
                            final_response = _submit_request(root, workflow, final_revision,
                                f"{workflow}:{did}-host-finalize", "finalize-return", final_request)
                            self.assertEqual(final_response["status"], "committed")
                            final = final_response["result"]
                        else:
                            final=publish_update(root,state_ref,final_revision,"finalize-return",final_request)
                        self.assertIs(final["ordinary_success"],success)
                        self.assertFalse(final["transition_authorized"])
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        return q["boundary"]
                    invalid_requests=[(None,"implicit-bypass",[source]),
                                      ("TASK-999","unknown-unit",[source]),
                                      ("TASK-001","outside-unit",[source,second_source])]
                    if not independent_units:
                        invalid_requests.append(("TASK-002","unmet-dependency",second_scope))
                    for uid,did,scope in invalid_requests:
                        with self.subTest(uid=uid,did=did), self.assertRaises(CheckError):
                            prepare(root,persisted,unit_request(uid,did,scope))
                    first=finalize_unit("TASK-001","unit-first",source)
                    self.assertEqual(first["attempt"],1)
                    with self.assertRaises(CheckError):
                        publish_advance(event,"TESTING")
                    with self.assertRaises(CheckError):
                        prepare(root,persisted,unit_request("TASK-001","unit-first-again",[source]))
                    if not independent_units:
                        original_bytes=(root/source).read_bytes()
                        try:
                            ws.write(source,"invalidated accepted dependency\n")
                            with self.assertRaises(CheckError):
                                prepare(root,persisted,unit_request("TASK-002","stale-dependency",second_scope))
                        finally:
                            (root/source).write_bytes(original_bytes)
                    if shared_handover:
                        failed=finalize_unit("TASK-002","unit-second-failed",second_source,success=False)
                        self.assertEqual(failed["attempt"],1)
                        with self.assertRaises(CheckError):
                            publish_advance(event,"TESTING")
                        with self.assertRaises(CheckError):
                            prepare(root,persisted,unit_request("TASK-001","retake-shared",[source]))
                    second=finalize_unit("TASK-002","unit-second",second_source)
                    self.assertEqual(second["attempt"],2 if shared_handover else 1)
                    if shared_handover:
                        self.assertEqual(second["slot_id"],failed["slot_id"])
                        original_shared=(root/source).read_bytes()
                        try:
                            ws.write(source,"unauthorized change after handover\n")
                            with self.assertRaises(CheckError):
                                publish_advance(event,"TESTING")
                        finally:
                            (root/source).write_bytes(original_shared)
                    self.assertNotEqual(first["slot_id"],second["slot_id"])
                    self.assertEqual(set(second["unit_dependency_receipts"]),set() if independent_units else {"TASK-001"})
                    publish_advance(event,"TESTING")
                    if post_repair:
                        def settle_tester(did, *, success, advance=True):
                            nonlocal persisted
                            opened=stage_tool("open","--case-id","VP-001","--requirement-id","REQ-001",
                                "--testing-source-state",persisted["testing"]["source_state"],
                                "--report",persisted["artifacts"]["implementation_report"])
                            persisted=json.loads((root/state_ref).read_bytes())
                            token=opened["cycle_token"]
                            verdict="passed" if success else "failed"
                            test_event="tests_passed" if success else "production_failure"
                            envelope=build_dispatch(workflow_id=workflow,dispatch_id=did,
                                current_state="TESTING",agent="tester",variant="tester.verify",
                                allowed_events=["tests_passed","production_failure","testing_blocked"],
                                mutation_boundary={"ownership":"test_only","write_intent":"test_artifacts",
                                                   "baseline_required":True})
                            envelope["agent_config"]["repository_root"]=str(root)
                            dispatch_ref=save(folder+did+"-dispatch.json",envelope)
                            request={"dispatch":dispatch_ref,"allowed_paths":[verification]}
                            q=prepare(root,persisted,request)
                            for key in ("baseline","preflight"):
                                request[key]=save(folder+did+"-"+key+".json",q[key])
                            request["boundary"]=save(folder+did+"-boundary.json",
                                {**q["boundary"],"baseline":request["baseline"],"preflight":request["preflight"]})
                            armed=publish_update(root,state_ref,save(state_ref,persisted)["sha256"],"arm",request)
                            claim=save(folder+did+"-claim.json",{"contract":CLAIM,"workflow_id":workflow,
                                "boundary":request["boundary"],"dispatch_id":did,"intent_digest":req["intent"]["sha256"]})
                            publish_update(root,state_ref,armed["state_sha256"],"claim",
                                {"boundary":request["boundary"],"claim":claim})
                            persisted=json.loads((root/state_ref).read_bytes())
                            native_session(request["boundary"],q["boundary"],claim,"write",verification)
                            # Canonical tester delivery retains the failed report
                            # before the later cycle can reuse its writable alias.
                            report=save(folder+"test-report.json",{
                                "status":verdict,"cycle_token":token,
                                "verification_plan_ref":persisted["artifacts"]["verification_plan"],
                                "test_execution_plan_ref":persisted["artifacts"]["test_execution_plan"],
                                "source_change_ref":persisted["artifacts"]["implementation_report"],
                                "testing_source_state":persisted["testing"]["source_state"],
                                "case_results":[{"case_id":"VP-001","result":verdict,"evidence_mode":"executed",
                                    "evidence_refs":[persisted["artifacts"]["implementation_report"]]}],
                                "conclusion":{"result":verdict,"blocking_failures":[] if success else ["fixture production failure"]},
                                "failures":[] if success else [{"case_id":"VP-001","classification":"production_code",
                                                                "probable_cause":"fixture production failure"}]})
                            payload=build_result(root,workflow_id=workflow,dispatch_id=did,
                                agent="tester",executor_agent="tester",current_state="TESTING",
                                variant="tester.verify",proposed_event=test_event,changed_paths=[])
                            payload["context_preflight"]["role_instruction"]=".agents/agent_instructions/tester.md"
                            payload["result"]={"test_report":{"status":verdict,"cycle_token":token,"report_ref":report["ref"]}}
                            ret=save(folder+did+"-return.json",payload)
                            ordinary=save(folder+did+"-ordinary.json",build_evidence(dispatch_id=did,
                                baseline_ref=request["baseline"]["ref"],actual_changed_paths=[],gate_paths_read=[GATE]))
                            candidate=copy.deepcopy(persisted)
                            candidate["artifacts"]["test_report"]=report["ref"]
                            publish_transition(root,state_ref,sha256((root/state_ref).read_bytes()),
                                {"candidate":save(folder+did+"-artifact-update.json",candidate)},update=True)
                            stage_tool("close")
                            request_final={"boundary":request["boundary"],"return":ret,"ordinary_evidence":ordinary}
                            final=publish_update(root,state_ref,sha256((root/state_ref).read_bytes()),"finalize-return",request_final)
                            self.assertIs(final["ordinary_success"],success)
                            persisted=json.loads((root/state_ref).read_bytes())
                            if advance:
                                publish_advance(test_event,"CODE_REVIEW" if success else "IMPLEMENTATION")
                            return q["boundary"]

                        settle_tester("w04-post-failure",success=False)
                        if staged_repair:
                            # A real new POST entry cannot reopen capture debt.
                            saved_doc=(root/doc).read_bytes()
                            state_bytes=(root/state_ref).read_bytes()
                            try:
                                (root/doc).unlink()
                                with self.assertRaises(CheckError) as reopened:
                                    prepare(root,persisted,unit_request("TASK-001","reopen-debt",[source]))
                                self.assertEqual((root/state_ref).read_bytes(),state_bytes)
                            finally:
                                (root/doc).write_bytes(saved_doc)
                        prior_second_bytes=(root/second_source).read_bytes()
                        repaired=finalize_unit("TASK-001","unit-first-repair",source)
                        if staged_repair:
                            self.assertEqual(repaired["unit_post_repair"]["contract"],"knowledge-unit-post-repair/v1")
                            self.assertEqual(repaired["staging_slot"],"repair:unit:TASK-001")
                            from knowledge_staging_schedule import deferral_allowed
                            self.assertFalse(deferral_allowed(intent["knowledge_intent"]["staging_schedule"],repaired))
                            if migrated_repair:
                                self.assertEqual(repaired["unit_post_repair"]["migration_digest"],
                                                 canonical_digest(semantic["unit_revision"]))
                        self.assertEqual(repaired["attempt"],1)
                        self.assertEqual(repaired["intent_digest"],first["intent_digest"])
                        self.assertNotEqual(repaired["slot_id"],first["slot_id"])
                        with self.assertRaises(CheckError):
                            publish_advance(event,"TESTING")
                        refreshed=finalize_unit("TASK-002","unit-second-repair",second_source,
                                               mutate=post_repair=="mutate")
                        self.assertEqual(refreshed["attempt"],1)
                        self.assertNotEqual(refreshed["slot_id"],second["slot_id"])
                        self.assertNotEqual(refreshed["unit_dependency_receipts"],second["unit_dependency_receipts"])
                        k=persisted["execution"]["project_knowledge"]
                        final_receipt=json.loads((root/k["results"][-1]["evidence"]["ref"]).read_bytes())
                        completion=final_receipt["execution_unit_completion"]
                        if staged_repair:
                            self.assertEqual(refreshed["unit_post_repair"],repaired["unit_post_repair"])
                            self.assertEqual(final_receipt["unit_debt"]["disposition"],"reconciled")
                            self.assertEqual(final_receipt["unit_debt"]["pending_before"],[])
                            self.assertEqual(final_receipt["unit_debt"]["pending_after"],[])
                            self.assertEqual(completion["revalidation"]["post_repair"],repaired["unit_post_repair"])
                        if shared_handover:
                            transfer=final_receipt["unit_handover"]
                            self.assertEqual(transfer["before"],transfer["after"])
                            self.assertEqual(completion["revalidation"]["shared_predecessor_snapshot"],transfer["before"])
                            from knowledge_core import closed
                            from knowledge_result_lineage import committed_payload
                            from knowledge_execution_units import verify_completion
                            records=closed(root,workflow,k)
                            b,e=records[-1]
                            actual_payload,issues=committed_payload(root,workflow,b,e)
                            self.assertEqual(issues,[])
                            forged=copy.deepcopy(final_receipt)
                            forged["execution_unit_completion"]["revalidation"]["shared_predecessor_snapshot"]={}
                            with self.assertRaisesRegex(CheckError,"Dependency revalidation differs"):
                                verify_completion(root,b,forged,actual_payload,[],historical=True,
                                    state=persisted,plan=semantic,records=records[:-1])
                        if post_repair=="revalidate":
                            self.assertEqual(completion["actual_paths"],[])
                            self.assertEqual((root/second_source).read_bytes(),prior_second_bytes)
                            self.assertEqual(completion["revalidation"]["contract"],"knowledge-unit-dependency-revalidation/v1")
                        else:
                            self.assertEqual(completion["actual_paths"],[second_source])
                            self.assertNotIn("revalidation",completion)
                        publish_advance(event,"TESTING")
                        settle_tester("w04-post-success",success=True)

                        did="w04-post-review"
                        envelope=build_dispatch(workflow_id=workflow,dispatch_id=did,current_state="CODE_REVIEW",
                            agent="code_reviewer",variant="reviewer.review",allowed_events=["review_accepted","blocked"],
                            mutation_boundary={"ownership":"review_reports","write_intent":"none","baseline_required":False})
                        envelope["agent_config"]["repository_root"]=str(root)
                        request={"dispatch":save(folder+did+"-dispatch.json",envelope)}
                        q=prepare(root,persisted,request,review=True)
                        request["readiness"]=save(folder+did+"-readiness.json",q["readiness"])
                        request["boundary"]=save(folder+did+"-boundary.json",
                            {**q["boundary"],"readiness":request["readiness"]})
                        armed=publish_update(root,state_ref,sha256((root/state_ref).read_bytes()),"review-arm",request)
                        claim=save(folder+did+"-claim.json",{"contract":CLAIM,"workflow_id":workflow,
                            "boundary":request["boundary"],"dispatch_id":did,"intent_digest":req["intent"]["sha256"]})
                        publish_update(root,state_ref,armed["state_sha256"],"claim",
                            {"boundary":request["boundary"],"claim":claim})
                        persisted=json.loads((root/state_ref).read_bytes())
                        native_session(request["boundary"],q["boundary"],claim,"read",source)
                        payload=build_result(root,workflow_id=workflow,dispatch_id=did,
                            agent="code_reviewer",executor_agent="code_reviewer",variant="reviewer.review",
                            current_state="CODE_REVIEW",proposed_event="review_accepted",changed_paths=[])
                        payload["context_preflight"]["role_instruction"]=".agents/agent_instructions/code_reviewer.md"
                        payload["result"]={"review_summary":{"assessment":"no blocking findings"},
                            "review_findings":[],"documentation_comment_findings":[]}
                        report=save(folder+did+"-report.json",payload["result"])
                        ret=save(folder+did+"-return.json",payload)
                        ordinary=save(folder+did+"-ordinary.json",build_evidence(dispatch_id=did,
                            method="tool_history",baseline_ref=None,mutation_observed=False,actual_changed_paths=[],
                            gate_paths_read=[GATE]))
                        candidate=copy.deepcopy(persisted)
                        candidate["artifacts"]["review_report"]=report["ref"]
                        publish_transition(root,state_ref,sha256((root/state_ref).read_bytes()),
                            {"candidate":save(folder+did+"-artifact-update.json",candidate)},update=True)
                        final=publish_update(root,state_ref,sha256((root/state_ref).read_bytes()),"finalize-return",
                            {"boundary":request["boundary"],"return":ret,"ordinary_evidence":ordinary,"review_report":report})
                        persisted=json.loads((root/state_ref).read_bytes())
                        publish_advance("review_accepted","COMPLETED",completion=save(folder+"completion.json",complete(root,persisted)))
                        self.assertEqual(persisted["status"],"completed")
                        count=(9 if shared_handover else 8)+int(migrated_repair)
                        self.assertEqual(historical(root,persisted)["resolution_count"],count)
                        if migrated_repair:
                            original=root/semantic["unit_revision"]["previous_result"]["ref"]
                            original_bytes=original.read_bytes()
                            try:
                                original.write_bytes(original_bytes+b" ")
                                with self.assertRaises(CheckError):
                                    historical(root,persisted)
                            finally:
                                original.write_bytes(original_bytes)
                            self.assertEqual(historical(root,persisted)["resolution_count"],count)
                        if staged_repair:
                            proof=refreshed["unit_post_repair"]
                            target=root/proof["failure_transition"]["ref"]
                            raw=target.read_bytes()
                            try:
                                target.write_bytes(raw+b" ")
                                with self.assertRaises(CheckError):
                                    historical(root,persisted)
                            finally:
                                target.write_bytes(raw)
                        remove_git_dir(root/".git")
                        self.assertEqual(historical(root,persisted)["resolution_count"],count)
                        continue
                    test_did="w04-terminal-test"
                    test_dispatch=build_dispatch(workflow_id=workflow,dispatch_id=test_did,
                        current_state="TESTING",agent="tester",variant="tester.verify",
                        allowed_events=["tests_passed","testing_blocked"],
                        mutation_boundary={"ownership":"test_only","write_intent":"test_artifacts",
                                           "baseline_required":True})
                    test_dispatch["agent_config"]["repository_root"]=str(root)
                    test_request={"dispatch":save(folder+"w04-test-dispatch.json",test_dispatch),
                                  "allowed_paths":[verification]}
                    stage_tool("open","--case-id","VP-001","--requirement-id","REQ-001",
                               "--testing-source-state",persisted["testing"]["source_state"],
                               "--report",persisted["artifacts"]["implementation_report"])
                    persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                    q=prepare(root,persisted,test_request)
                    test_request["baseline"]=save(folder+"w04-test-baseline.json",q["baseline"])
                    test_request["preflight"]=save(folder+"w04-test-preflight.json",q["preflight"])
                    test_request["boundary"]=save(folder+"w04-test-boundary.json",
                        {**q["boundary"],"baseline":test_request["baseline"],"preflight":test_request["preflight"]})
                    publish_update(root,state_ref,save(state_ref,persisted)["sha256"],"arm",test_request)
                    persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                    diag=save(folder+"w04-no-start.json",{"contract":"knowledge-core-no-start/v1",
                        "workflow_id":workflow,"boundary":test_request["boundary"],"dispatch_id":test_did,
                        "outcome":"not_started","source":"cooperating-dispatch-owner","reason":"fixture terminal"})
                    resolution=save(folder+"w04-cancel-resolution.json",
                                    no_start(root,persisted,{"diagnostic":diag})["resolution"])
                    publish_update(root,state_ref,save(state_ref,persisted)["sha256"],"no-start",
                                   {"diagnostic":diag,"resolution":resolution})
                    persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                    cancel_terminal(resolution)
                    self.assertEqual(historical(root,persisted)["resolution_count"],5 if shared_handover else 4)
                    remove_git_dir(root/".git")
                    self.assertEqual(historical(root,persisted)["resolution_count"],5 if shared_handover else 4)
                    continue
                dispatch = build_dispatch(workflow_id=workflow,
                                          allowed_events=[event, "compile_failed", "blocked"])
                dispatch["agent_config"]["repository_root"] = str(root)
                dispatch_ref = save(folder+"dispatch.json", dispatch)
                request = {"dispatch": dispatch_ref, "allowed_paths": [source]}
                original = save(state_ref, persisted)
                # Bound disabled core operations must not consult optional live
                # policy, registry or context resolver. Fail the actual readers
                # if invoked; all mandatory context and scope checks still run.
                with patch("check_knowledge_targets.resolve_knowledge_policy",
                           side_effect=AssertionError("unexpected live policy read")) as live_policy, \
                        patch("check_knowledge_targets.current_registry",
                              side_effect=AssertionError("unexpected disabled registry read")) as registry, \
                        patch("resolve_knowledge_context.select",
                              side_effect=AssertionError("unexpected optional resolver")) as selector:
                    prepared = prepare(root, persisted, request)
                    self.assertIsNone(prepared["preflight"]["policy_drift"])
                    live_policy.assert_not_called()
                    registry.assert_not_called()
                    selector.assert_not_called()
                self.assertEqual(prepared["boundary"]["attempt"], 1)
                request["baseline"] = save(folder+"dispatch-baseline.json", prepared["baseline"])
                # Exercise old bool telemetry with unchanged immutable pin:
                # new arm and claim compare all enforcement fields.
                legacy_preflight = {**prepared["preflight"], "policy_drift": True}
                request["preflight"] = save(folder+"preflight.json", legacy_preflight)
                boundary = {**prepared["boundary"], "baseline": request["baseline"], "preflight": request["preflight"]}
                request["boundary"] = save(folder+"boundary.json", boundary)
                if recovery and not veto:
                    # Simulate a process dying after acquiring the lease but
                    # before arm CAS; no claim or child authority exists.
                    with state_lock(root/state_ref,original["sha256"],operation="arm",boundary=request["boundary"]):
                        with self.assertRaises(FileExistsError):
                            retained_lock(root,persisted,{})
                    script=("import os,sys,json; from pathlib import Path; "
                            "sys.path.insert(0,sys.argv[1]); "
                            "from runtime_state_publication import state_lock; "
                                                        "root=Path(sys.argv[2]); target=root/sys.argv[3]; boundary=json.loads(sys.argv[5]); "
                            "lock=state_lock(target,sys.argv[4],operation='arm',boundary=boundary); "
                            "lock.__enter__(); os._exit(0)")
                    proc=subprocess.run([sys.executable,"-c",script,str(REPO_ROOT/".agents/scripts"),str(root),
                                         state_ref,original["sha256"],json.dumps(request["boundary"]),workflow],
                                        capture_output=True,text=True)
                    self.assertEqual(proc.returncode,0,proc.stdout+proc.stderr)
                    lock_diag=save(folder+"orphan-lock.json",retained_lock(root,persisted,{})["diagnostic"])
                    if host_attempts:
                        with self.assertRaises(_knowledge_operations.OperationError) as locked:
                            _submit_request(root, workflow, original["sha256"],
                                f"{workflow}:locked-host-arm", "arm", request)
                        self.assertIsInstance(locked.exception.__cause__, FileExistsError)
                    else:
                        with self.assertRaises(FileExistsError):
                            publish_update(root,state_ref,original["sha256"],"arm",request)
                    self.assertTrue(list((root/folder).glob("core-publication-rejected-*.json")))
                    if host_attempts:
                        recovered = _submit_request(root, workflow, original["sha256"],
                            f"{workflow}:host-recover-lock", "recover-lock", {"diagnostic":lock_diag})
                        self.assertEqual(recovered["status"], "committed")
                        recovered_lock = recovered["result"]
                        persisted = json.loads((root/state_ref).read_bytes())
                        original = {"sha256": sha256((root/state_ref).read_bytes())}
                    else:
                        recovered_lock=publish_update(root,state_ref,original["sha256"],"recover-lock",{"diagnostic":lock_diag})
                    self.assertEqual(recovered_lock["outcome"],"publication_lock_recovered")
                    # The historical preflight has bool drift telemetry; only
                    # that field can differ from today's unobserved telemetry.
                    state_bytes=(root/state_ref).read_bytes()
                    saved_boundary=(root/request["boundary"]["ref"]).read_bytes()
                    self.assertEqual(orphan_arm(root,persisted,{"diagnostic":lock_diag})["boundary"],request["boundary"])
                    for slot,key,value in (
                        ("preflight","policy_drift","unknown"),
                        ("preflight","outcome","blocked"),
                        ("baseline","policy_drift",None),
                    ):
                        changed=copy.deepcopy(prepared)
                        changed[slot][key]=value
                        with self.subTest(orphan_evidence=slot,field=key), \
                                patch("knowledge_recovery_control.prepare",return_value=changed):
                            with self.assertRaisesRegex(CheckError,"Unpublished arm baseline/readiness changed"):
                                orphan_arm(root,persisted,{"diagnostic":lock_diag})
                            self.assertEqual((root/state_ref).read_bytes(),state_bytes)
                            self.assertEqual((root/request["boundary"]["ref"]).read_bytes(),saved_boundary)
                    if host_attempts:
                        recovered = _submit_request(root, workflow, original["sha256"],
                            f"{workflow}:host-recover-orphan-arm", "recover-orphan-arm", {"diagnostic":lock_diag})
                        self.assertEqual(recovered["status"], "committed")
                        recovered_arm = recovered["result"]
                        persisted = json.loads((root/state_ref).read_bytes())
                        original = {"sha256": sha256((root/state_ref).read_bytes())}
                    else:
                        recovered_arm=publish_update(root,state_ref,original["sha256"],"recover-orphan-arm",{"diagnostic":lock_diag})
                    self.assertEqual(recovered_arm["outcome"],"unpublished_arm_lease_recovered")
                if host_attempts:
                    armed_response = _submit_request(root, workflow, original["sha256"],
                        f"{workflow}:host-implementation-arm", "arm", request)
                    self.assertEqual(armed_response["status"], "committed")
                    armed = armed_response["result"]
                else:
                    armed = publish_update(root, state_ref, original["sha256"], "arm", request)
                claim = save(folder+"claim.json", {"contract": CLAIM, "workflow_id": workflow,
                             "boundary": request["boundary"], "dispatch_id": dispatch["dispatch_id"],
                             "intent_digest": req["intent"]["sha256"]})
                save(folder+"claim-request.json", {"boundary": request["boundary"], "claim": claim})
                if host_attempts and recovery:
                    first = host_start(request["boundary"], boundary, claim, source)
                    live_state = json.loads((root/state_ref).read_bytes())
                    live_status = recovery_status(root, live_state)
                    self.assertEqual(live_status["status"], "started")
                    self.assertFalse(live_status["stop_recovery_assessment"]["release_authorized"])
                    self.assertFalse(live_status["stop_recovery_assessment"]["successor_authorized"])
                    with self.assertRaisesRegex(CheckError, "still live or unresolved"):
                        interrupted(root, live_state, {})
                    parent_marker = root / (folder + "core-parent-live.json")
                    worker_marker = root / (folder + "core-delegated-writer-live.json")
                    self.assertTrue(parent_marker.is_file())
                    worker = _host_request(root, "delegated-writer", {
                        "workflow_id": workflow, "attempt_id": first["attempt_id"],
                        "parent_id": first["dispatch_id"], "child_id": first["dispatch_id"] + ".worker",
                        "parent_tool_call_id": "recovery-worker", "allowed_paths": [source],
                        "status": "reserve"})["result"]
                    self.assertTrue(worker_marker.is_file())
                    first_file = first["workspace"] / source
                    first_file.parent.mkdir(parents=True, exist_ok=True)
                    first_file.write_bytes(b"unreconciled partial mutation\n")
                    before_parent = parent_marker.read_bytes()
                    before_worker = worker_marker.read_bytes()
                    alive = host_refusal(f"{workflow}:host-interrupt-live", "interrupted",
                                         {"attempt_id": first["attempt_id"], "consent": None})
                    self.assertEqual(alive.code, "host_alive")
                    self.assertEqual(parent_marker.read_bytes(), before_parent)
                    self.assertEqual(worker_marker.read_bytes(), before_worker)
                    exited = staticmethod(lambda: [{"ProcessId": 77, "ParentProcessId": 1,
                                                    "CreationDate": "9000"}])
                    with patch.object(_knowledge_operations._BridgeHost, "rows", exited):
                        stopped = _submit_request(root, workflow, sha256((root/state_ref).read_bytes()),
                            f"{workflow}:host-interrupt", "interrupted",
                            {"attempt_id": first["attempt_id"], "consent": None})
                    self.assertEqual(stopped["status"], "committed")
                    self.assertEqual(stopped["result"]["outcome"], "interrupted")
                    self.assertFalse(stopped["result"]["delivered"])
                    self.assertTrue(stopped["result"]["replacement_allowed"])
                    self.assertEqual(first_file.read_bytes(), b"unreconciled partial mutation\n")
                    self.assertFalse(parent_marker.exists())
                    self.assertFalse(worker_marker.exists())
                    self.assertTrue(Path(worker["workspace"]).exists())
                    persisted = json.loads((root/state_ref).read_bytes())
                    self.assertEqual([e["dispatch_id"] for e in
                        persisted["execution"]["project_knowledge"]["results"]], [pre_did])
                    retry = copy.deepcopy(dispatch)
                    retry["dispatch_id"] = "impl-retry"
                    retry_ref = save(folder+"retry-dispatch.json", retry)
                    retry_request = {"dispatch": retry_ref, "allowed_paths": [source]}
                    retry_proposal = prepare(root, persisted, retry_request)
                    self.assertEqual(retry_proposal["boundary"]["attempt"], 2)
                    for key in ("baseline", "preflight"):
                        retry_request[key] = save(folder+"retry-"+key+".json", retry_proposal[key])
                    retry_boundary = {**retry_proposal["boundary"], "baseline": retry_request["baseline"],
                                      "preflight": retry_request["preflight"]}
                    retry_request["boundary"] = save(folder+"retry-boundary.json", retry_boundary)
                    retry_arm = _submit_request(root, workflow, sha256((root/state_ref).read_bytes()),
                        f"{workflow}:host-retry-arm", "arm", retry_request)
                    self.assertEqual(retry_arm["status"], "committed")
                    retry_claim = save(folder+"retry-claim.json", {
                        "contract": CLAIM, "workflow_id": workflow, "boundary": retry_request["boundary"],
                        "dispatch_id": retry["dispatch_id"], "intent_digest": req["intent"]["sha256"]})
                    second = host_start(retry_request["boundary"], retry_boundary, retry_claim, source)
                    self.assertTrue(parent_marker.is_file())
                    terminal = _host_request(root, "native-event", {
                        "workflow_id": workflow, "attempt_id": second["attempt_id"],
                        "event": {**second["event"], "status": "aborted",
                                  "child_id": second["dispatch_id"],
                                  "session_file": str(second["session"].resolve())}})["result"]
                    self.assertIsNotNone(terminal["snapshot"])
                    self.assertFalse(parent_marker.exists())
                    terminal_refused = host_refusal(f"{workflow}:host-terminal-interrupt", "interrupted",
                        {"attempt_id": second["attempt_id"], "consent": None})
                    self.assertEqual(terminal_refused.code, "attempt_not_interruptible")
                    snapshot = terminal["snapshot"]
                    rejected = _submit_request(root, workflow, sha256((root/state_ref).read_bytes()),
                        f"{workflow}:host-terminal-reject", "reconcile-snapshot",
                        {"attempt_id": second["attempt_id"], "oid": snapshot["oid"],
                         "expected_old_oid": snapshot["base_oid"], "decision": "reject"})
                    self.assertEqual(rejected["status"], "committed")
                    self.assertEqual(rejected["result"]["disposition"], "rejected")
                    persisted = json.loads((root/state_ref).read_bytes())
                    self.assertEqual([e["dispatch_id"] for e in
                        persisted["execution"]["project_knowledge"]["results"]], [pre_did])
                    self.assertEqual(first_file.read_bytes(), b"unreconciled partial mutation\n")
                    self.assertIsNone(persisted["execution"]["project_knowledge"]["outstanding_boundary"])
                    self.assertIsNone(persisted["execution"]["project_knowledge"].get("dispatch_claim"))
                    resolution = persisted["execution"]["project_knowledge"]["boundary_history"][-1]
                    cancel_terminal(resolution)
                    self.assertEqual(persisted["status"], "cancelled")
                    self.assertEqual(historical(root, persisted)["resolution_count"], 3)
                    continue
                claimed = publish_update(root,state_ref,armed["state_sha256"],"claim",
                                         {"boundary": request["boundary"], "claim": claim})
                self.assertEqual(claimed["outcome"], "claimed")
                self.assertFalse(claimed["transition_authorized"])
                if not recovery:
                    native_session(request["boundary"], boundary, claim, "write", source)
                if recovery:
                    active=request["boundary"]
                    persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                    # W01b.2: actual CLI publisher fixture, observed claimed native
                    # uncertainty; a recovery classification never grants release.
                    unknown_status=recovery_status(root,persisted)
                    self.assertEqual(unknown_status["status"],"unknown")
                    self.assertEqual(unknown_status["stop_recovery_assessment"]["route"],
                                     "retain_fence_until_verified_cessation")
                    self.assertFalse(unknown_status["stop_recovery_assessment"]["release_authorized"])
                    self.assertFalse(unknown_status["stop_recovery_assessment"]["successor_authorized"])
                    if veto:
                        with self.assertRaisesRegex(CheckError,"exact native pre-start veto"):
                            no_start(root,persisted,{})
                        save(lifecycle_ref(workflow,active,"vetoed"),
                             {"contract":"knowledge-core-native-veto/v1","workflow_id":workflow,
                              "boundary":active,"claim":claim,"dispatch_id":dispatch["dispatch_id"],
                              "role":"implementer","state":"IMPLEMENTATION","attempt_id":boundary["attempt_id"],
                              "tool_call_id":"call","index":0,"reason":"verified pre-start veto"})
                        veto_status=recovery_status(root,persisted)
                        self.assertEqual(veto_status["stop_recovery_assessment"]["route"],
                                         "reconcile_exact_native_veto")
                        self.assertFalse(veto_status["stop_recovery_assessment"]["transition_authorized"])
                        diag=save(folder+"veto-diagnostic.json",no_start(root,persisted,{})["diagnostic"])
                        resolution=save(folder+"veto-resolution.json",no_start(root,persisted,{"diagnostic":diag})["resolution"])
                        before=save(state_ref,persisted)
                        result=publish_update(root,state_ref,before["sha256"],"no-start",{"diagnostic":diag,"resolution":resolution})
                        self.assertFalse(result["ordinary_success"])
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        # Only the real PRE baseline result is recorded; the vetoed
                        # implementer dispatch itself must leave no result.
                        self.assertEqual([e["dispatch_id"] for e in
                            persisted["execution"]["project_knowledge"]["results"]], [pre_did])
                        retry=copy.deepcopy(dispatch);retry["dispatch_id"]="impl-retry"
                        retry_ref=save(folder+"retry-dispatch.json",retry)
                        # Design 4.2 (M21): a proven no-start costs zero and keeps the ordinal; an
                        # unchanged retry is refused until it carries a new decision reason_ref.
                        with self.assertRaises(CheckError) as unchanged:
                            prepare(root,persisted,{"dispatch":retry_ref,"allowed_paths":[source]})
                        self.assertEqual(unchanged.exception.code,"prestart_retry_unchanged")
                        reason=save(folder+"veto-reason-handled.json",{"decision":"veto cause handled"})
                        self.assertEqual(prepare(root,persisted,{"dispatch":retry_ref,"allowed_paths":[source],
                                                                 "reason_ref":reason})["boundary"]["attempt"],1)
                        cancel_terminal(resolution)
                        remove_git_dir(root/".git")
                        self.assertEqual(historical(root,persisted)["resolution_count"],2)
                        continue
                    with self.assertRaisesRegex(CheckError,"native terminal lifecycle"):
                        for_resolution(root,workflow,active,boundary,claim)
                    admission=save(lifecycle_ref(workflow,active,"admitted"),
                        {"contract":"knowledge-core-native-admission/v1","workflow_id":workflow,
                         "boundary":active,"claim":claim,"dispatch_id":dispatch["dispatch_id"],
                         "role":"implementer","state":"IMPLEMENTATION","attempt_id":boundary["attempt_id"],"tool_call_id":"call","index":0})
                    admitted_status=recovery_status(root,persisted)
                    self.assertEqual(admitted_status["status"],"admitted")
                    self.assertEqual(admitted_status["stop_recovery_assessment"]["route"],
                                     "retain_fence_until_verified_cessation")
                    self.assertFalse(admitted_status["stop_recovery_assessment"]["release_authorized"])
                    start=save(lifecycle_ref(workflow,active,"started"),
                        {"contract":"knowledge-core-native-start/v1","admission":admission,
                         "child_id":"actual-child","session_sha256":"b"*64})
                    started_status=recovery_status(root,persisted)
                    self.assertEqual(started_status["status"],"started")
                    self.assertEqual(started_status["stop_recovery_assessment"]["route"],
                                     "retain_fence_until_verified_cessation")
                    self.assertFalse(started_status["stop_recovery_assessment"]["retry_safe"])
                    with self.assertRaisesRegex(CheckError,"observed native terminal"):
                        interrupted(root,persisted,{})
                    terminal=save(lifecycle_ref(workflow,active,"terminal"),
                        {"contract":"knowledge-core-native-terminal/v1","admission":admission,"started":start,
                         "child_id":"actual-child","session_sha256":"b"*64,"status":"aborted"})
                    parent=save(folder+"core-parent-live.json",{"contract":"knowledge-core-parent/v1",
                         "workflow_id":workflow,"attempt_id":boundary["attempt_id"],
                         "state":"IMPLEMENTATION","role":"implementer",
                         "entry":"fixture","claim":claim,"boundary":active,"id":"actual-child",
                         "session_sha256":"b"*64,"call_id":"call"})
                    with self.assertRaisesRegex(CheckError,"lifecycle still live"):
                        interrupted(root,persisted,{})
                    writer_ref=folder+"core-delegated-writer-live.json"
                    writer_value={"contract":"knowledge-core-delegated-writer/v1","workflow_id":workflow,
                                  "attempt_id":boundary["attempt_id"],
                                  "parent_id":"actual-child","child_id":"actual-child.worker",
                                  "parent_tool_call_id":"nested-call","claim":claim,"allowed_paths":[source],
                                  "role":"worker","workspace":str(root)}
                    writer=save(writer_ref,writer_value)
                    writer_identity=canonical_digest({"attempt_id":boundary["attempt_id"],
                                                      "child_id":"actual-child.worker"})
                    saved_writer=save(folder+"core-writer-"+writer_identity+".json",writer_value)
                    with self.assertRaises((CheckError,OSError)):
                        retained_writer(root,persisted,{})
                    save(folder+"core-writer-terminal-"+writer["sha256"]+".json",
                         {"contract":"knowledge-core-writer-terminal/v1","workflow_id":workflow,
                          "marker":saved_writer,"reservation":writer_value,"status":"aborted",
                          "handback":{"workspace":str(root),
                                      "reasons":[{"path":source,"code":"aborted"}],
                                      "disposition":"rejected"}})
                    writer_diag=save(folder+"writer-recovery.json",retained_writer(root,persisted,{})["diagnostic"])
                    before=save(state_ref,persisted)
                    writer_recovered=publish_update(root,state_ref,before["sha256"],"recover-writer",{"diagnostic":writer_diag})
                    self.assertEqual(writer_recovered["outcome"],"writer_marker_recovered")
                    self.assertFalse((root/writer_ref).exists())
                    recovery_diag=save(folder+"parent-recovery.json",retained_parent(root,persisted,{})["diagnostic"])
                    before=save(state_ref,persisted)
                    recovered=publish_update(root,state_ref,before["sha256"],"recover-parent",{"diagnostic":recovery_diag})
                    self.assertEqual(recovered["outcome"],"parent_marker_recovered")
                    self.assertFalse((root/parent["ref"]).exists())
                    ws.write(source,"unreconciled partial mutation\n")
                    retained_status=recovery_status(root,persisted)
                    self.assertEqual(retained_status["unreconciled_paths"],[source])
                    self.assertEqual(retained_status["stop_recovery_assessment"]["route"],
                                     "reconcile_terminal_return_or_interrupted_delta")
                    self.assertEqual(retained_status["stop_recovery_assessment"]["observed_delta_paths"],[source])
                    self.assertFalse(retained_status["stop_recovery_assessment"]["release_authorized"])
                    with self.assertRaisesRegex(CheckError,"unresolved workspace delta"):
                        interrupted(root,persisted,{})
                    partial=save(folder+"partial-mutation.json",partial_mutation(root,persisted,{})["diagnostic"])
                    result=publish_update(root,state_ref,before["sha256"],"record-partial",{"diagnostic":partial})
                    self.assertEqual(result["outcome"],"partial_mutation_recorded")
                    persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                    before=save(state_ref,persisted)
                    self.assertEqual(persisted["execution"]["project_knowledge"]["partial_recovery"],partial)
                    partial_status=recovery_status(root,persisted)
                    self.assertEqual(partial_status["stop_recovery_assessment"]["route"],
                                     "reconcile_recorded_partial_mutation")
                    self.assertFalse(partial_status["stop_recovery_assessment"]["successor_authorized"])
                    (root/source).unlink()
                    diag=save(folder+"interrupted.json",interrupted(root,persisted,{})["diagnostic"])
                    resolution=save(folder+"interrupted-resolution.json",interrupted(root,persisted,{"diagnostic":diag})["resolution"])
                    result=publish_update(root,state_ref,before["sha256"],"interrupted",{"diagnostic":diag,"resolution":resolution})
                    self.assertFalse(result["ordinary_success"])
                    self.assertFalse(result["transition_authorized"])
                    persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                    self.assertEqual(persisted["current_state"],"IMPLEMENTATION")
                    # Only the real PRE baseline result is recorded; the interrupted
                    # implementer dispatch itself must leave no result.
                    self.assertEqual([e["dispatch_id"] for e in
                        persisted["execution"]["project_knowledge"]["results"]], [pre_did])
                    self.assertNotIn("partial_recovery",persisted["execution"]["project_knowledge"])
                    self.assertEqual(json.loads((root/resolution["ref"]).read_text(encoding="utf-8"))["partial_recovery"],partial)
                    retry=copy.deepcopy(dispatch);retry["dispatch_id"]="impl-retry"
                    retry_ref=save(folder+"retry-dispatch.json",retry)
                    self.assertEqual(prepare(root,persisted,{"dispatch":retry_ref,"allowed_paths":[source]})["boundary"]["attempt"],2)
                    cancel_terminal(resolution)
                    self.assertEqual(historical(root,persisted)["resolution_count"],2)
                    terminal_state=save(state_ref,persisted)
                    residue=folder+".venv/recovery-cache.txt"
                    ws.write(residue,"disposable recovery residue")
                    protected={p["ref"]:(root/p["ref"]).read_bytes() for p in (partial,diag,resolution,terminal,recovery_diag)}
                    from runtime_state_publication import publication_guard
                    with publication_guard(root/state_ref):
                        concurrent=subprocess.run([sys.executable,str(REPO_ROOT/".agents/scripts/prune_runtime_artifacts.py"),
                            "--root",str(root),"--workflow-id",workflow,"--apply","--json"],
                            capture_output=True,text=True,encoding="utf-8")
                        self.assertEqual(concurrent.returncode,2,concurrent.stderr+concurrent.stdout)
                        self.assertTrue((root/residue).exists())
                    prune=subprocess.run([sys.executable,str(REPO_ROOT/".agents/scripts/prune_runtime_artifacts.py"),
                        "--root",str(root),"--workflow-id",workflow,"--apply","--json"],
                        capture_output=True,text=True,encoding="utf-8")
                    self.assertEqual(prune.returncode,0,prune.stderr+prune.stdout)
                    self.assertFalse((root/residue).exists())
                    for ref,raw in protected.items():
                        self.assertEqual((root/ref).read_bytes(),raw)
                    remove_git_dir(root/".git")
                    self.assertEqual(historical(root,persisted)["resolution_count"],2)
                    (root/terminal["ref"]).write_bytes(b"{}")
                    with self.assertRaises(CheckError):
                        historical(root,persisted)
                    continue
                ws.write(source, "approved fixture mutation\n")
                payload = build_result(root, workflow_id=workflow, changed_paths=[source],
                                       proposed_event=event)
                payload["result"]["impact_handoff"]["changed_files"] = [source]
                ret = save(folder+"return.json", payload)
                ordinary = save(folder+"ordinary.json", build_evidence(
                    baseline_ref=request["baseline"]["ref"], actual_changed_paths=[source],
                    gate_paths_read=[GATE]))
                code, report, _ = build_report(argparse.Namespace(dispatch=dispatch_ref["ref"], result=ret["ref"],
                                boundary_evidence=ordinary["ref"]), root)
                self.assertEqual(code, 0, report)
                acceptance = save(folder+"acceptance.json", report)
                persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                if name == "wf_feature_development":
                    # W03a: invalid candidates and pre-CAS failures must not
                    # expose an ordinary index or close the armed boundary.
                    from knowledge_core import pointer
                    before_bytes = (root/state_ref).read_bytes()
                    expected = sha256(before_bytes)
                    request = {"boundary": request["boundary"], "return": ret, "ordinary_evidence": ordinary}
                    malformed = save(folder+"malformed-return.json", {})
                    with self.assertRaises(CheckError):
                        publish_update(root,state_ref,expected,"finalize-return",{**request,"return":malformed})
                    self.assertEqual((root/state_ref).read_bytes(),before_bytes)
                    # RT-09: each content-addressed evidence store can fail
                    # before or after its immutable write. State is the only
                    # logical commit point; orphan evidence is never accepted.
                    import knowledge_provenance as closure_provenance
                    original_store=closure_provenance.store
                    for kind in ("finalization-acceptance","finalization-receipt",
                                 "finalization-journal","finalization-journaled-resolution"):
                        for after_write in (False,True):
                            with self.subTest(evidence_kind=kind,after_write=after_write):
                                hits=[]
                                def fail_store(r,w,k,v,**kwargs):
                                    if k!=kind:
                                        return original_store(r,w,k,v,**kwargs)
                                    hits.append(k)
                                    if after_write:
                                        original_store(r,w,k,v,**kwargs)
                                    raise OSError("closure evidence store fault")
                                with patch.object(closure_provenance,"store",side_effect=fail_store):
                                    with self.assertRaisesRegex(OSError,"closure evidence store fault"):
                                        publish_update(root,state_ref,expected,"finalize-return",request)
                                self.assertEqual(hits,[kind])
                                self.assertEqual((root/state_ref).read_bytes(),before_bytes)
                    # Exercise the real caller CLI without minting evidence or
                    # invoking the publisher from the request-only preflight.
                    build_source=save(folder+"closure-build-finalization.json",{"fields":request})
                    names_before=set((root/folder).iterdir())
                    def closure_cli(phase,source_ref):
                        proc=subprocess.run([sys.executable,str(REPO_ROOT/".agents/scripts/knowledge_runtime.py"),
                            "--root",str(root),"--state",state_ref,"--phase",phase,
                            "--preflight-operation","finalize-return","--expected-state-sha256",expected,
                            "--core-request",source_ref["ref"]],capture_output=True,text=True,encoding="utf-8")
                        self.assertEqual(proc.returncode,0,proc.stdout+proc.stderr)
                        return json.loads(proc.stdout)
                    built=closure_cli("core-request-build",build_source)
                    self.assertEqual(built["request"],request)
                    self.assertEqual(set((root/folder).iterdir()),names_before)
                    preflight_ref=save(folder+"closure-preflight-finalization.json",built["request"])
                    names_before=set((root/folder).iterdir())
                    preview=closure_cli("core-request-preflight",preflight_ref)
                    self.assertEqual(preview["validation_scope"],"request_and_pinned_bytes_only")
                    self.assertFalse(preview["transition_authorized"])
                    self.assertEqual(set((root/folder).iterdir()),names_before)
                    self.assertEqual((root/state_ref).read_bytes(),before_bytes)
                    with patch("knowledge_activation.replace_locked",side_effect=OSError("pre-CAS fixture fault")):
                        with self.assertRaises(OSError):
                            publish_update(root,state_ref,expected,"finalize-return",request)
                    self.assertEqual((root/state_ref).read_bytes(),before_bytes)
                    from knowledge_finalization import read_prepared, prepared_status
                    journal_ref, prepared = read_prepared(root,workflow,request["boundary"])
                    self.assertEqual(prepared["source_state_sha256"],expected)
                    self.assertEqual(prepared["request"],request)
                    self.assertEqual(prepared_status(root,persisted,request["boundary"])["status"],"prepared")
                    # W01b.5: immutable stop fencing must not overwrite the
                    # prepared journal's exact runtime-state preimage.
                    from knowledge_recovery import stop_fence_status
                    from check_knowledge_targets import canonical_digest as stop_history_digest
                    prepared_confirmation=save(folder+"prepared-stop-confirmation.json",{
                        "contract":"knowledge-core-outstanding-stop-confirmation/v1",
                        "workflow_id":workflow,"decision":"cancel",
                        "from_state":"IMPLEMENTATION","state_sha256":expected,
                        "history_digest":stop_history_digest(persisted["history"]),
                        "intent":persisted["execution"]["project_knowledge"]["intent"],
                        "boundary":request["boundary"],
                        "claim":persisted["execution"]["project_knowledge"].get("dispatch_claim"),
                        "attempt_id":"0"*64,
                        "user_message":"User cancel; preserve prepared original return and journal"
                    })
                    prepared_stop_request={"boundary":request["boundary"],
                                           "confirmation":prepared_confirmation}
                    with self.assertRaisesRegex(CheckError,
                            "Stop confirmation requires exact recorded user cancellation and attempt"):
                        publish_update(root,state_ref,expected,"request-stop",
                                       prepared_stop_request)
                    self.assertEqual((root/state_ref).read_bytes(),before_bytes)
                    self.assertIsNone(stop_fence_status(root,workflow))
                    self.assertEqual(prepared_status(root,persisted,request["boundary"])["status"],"prepared")
                    journal_bytes = (root/journal_ref["ref"]).read_bytes()
                    alias = save(folder+"return-alias.json",payload)
                    with self.assertRaisesRegex(CheckError,"original input or state preimage"):
                        publish_update(root,state_ref,expected,"finalize-return",{**request,"return":alias})
                    with self.assertRaisesRegex(CheckError,"Prepared finalization holds ordinary publication"):
                        publish_transition(root,state_ref,expected,{"candidate":save(folder+"prepared-ordinary.json",persisted)},update=True)
                    self.assertEqual((root/state_ref).read_bytes(),before_bytes)
                    self.assertEqual((root/journal_ref["ref"]).read_bytes(),journal_bytes)
                    from knowledge_activation import _temporary as stage_temp
                    original_return=(root/ret["ref"]).read_bytes()
                    def tamper_after_stage(parent,raw):
                        temp=stage_temp(parent,raw)
                        (root/ret["ref"]).write_bytes(b"{}")
                        return temp
                    try:
                        with patch("knowledge_activation._temporary",side_effect=tamper_after_stage):
                            with self.assertRaises(CheckError):
                                publish_update(root,state_ref,expected,"finalize-return",request)
                    finally:
                        (root/ret["ref"]).write_bytes(original_return)
                    self.assertEqual((root/state_ref).read_bytes(),before_bytes)
                    self.assertEqual((root/journal_ref["ref"]).read_bytes(),journal_bytes)
                    # RT-10: mutate only disposable fixture evidence after
                    # staging. The original persisted state must not commit.
                    def corrupt_journal_after_stage(parent,raw):
                        temp=stage_temp(parent,raw)
                        (root/journal_ref["ref"]).write_bytes(b"{}")
                        return temp
                    try:
                        with patch("knowledge_activation._temporary",side_effect=corrupt_journal_after_stage):
                            with self.assertRaises(CheckError):
                                publish_update(root,state_ref,expected,"finalize-return",request)
                    finally:
                        (root/journal_ref["ref"]).write_bytes(journal_bytes)
                    self.assertEqual((root/state_ref).read_bytes(),before_bytes)
                    self.assertEqual((root/state_ref).read_bytes(),before_bytes)
                    self.assertEqual((root/journal_ref["ref"]).read_bytes(),journal_bytes)
                    with patch("knowledge_activation._sync_dir",side_effect=OSError("post-CAS fixture fault")):
                        with self.assertRaises(OSError):
                            publish_update(root,state_ref,expected,"finalize-return",request)
                    committed_bytes=(root/state_ref).read_bytes()
                    current=sha256(committed_bytes)
                    self.assertNotEqual(current,expected)
                    committed = publish_update(root,state_ref,current,"finalize-return",request)
                    self.assertEqual(committed["outcome"],"already_committed")
                    self.assertEqual(committed["state_sha256"],current)
                    self.assertEqual((root/state_ref).read_bytes(),committed_bytes)
                    with patch("knowledge_activation.replace_locked",side_effect=AssertionError("replay must not publish")):
                        replay=publish_update(root,state_ref,current,"finalize-return",request)
                    self.assertEqual(replay["resolution"],committed["resolution"])
                    with self.assertRaisesRegex(CheckError,"original input"):
                        publish_update(root,state_ref,current,"finalize-return",{**request,"return":alias})
                    self.assertEqual((root/state_ref).read_bytes(),committed_bytes)
                    self.assertFalse(committed["retry_safe"])
                    acceptance = committed["acceptance"]
                    request.update(receipt=committed["receipt"],resolution=committed["resolution"])
                    resolution = pointer(root,workflow,request["resolution"])
                    self.assertEqual(committed["journal"],journal_ref)
                    self.assertEqual(resolution["finalization_journal"],journal_ref)
                    self.assertEqual((root/journal_ref["ref"]).read_bytes(),journal_bytes)
                    proposal = {"receipt":pointer(root,workflow,request["receipt"])}
                    after = json.loads((root/state_ref).read_bytes())
                    self.assertEqual(len([e for e in after["metadata"]["raw_context"]["agent_outputs"]
                                          if e.get("dispatch_id")==dispatch["dispatch_id"]]),1)
                    self.assertEqual(len(after["execution"]["project_knowledge"]["boundary_history"]),
                                     len(persisted["execution"]["project_knowledge"]["boundary_history"])+1)
                else:
                    persisted["metadata"]["raw_context"]["agent_outputs"].append({
                        "result_contract": "result-contract/v1", "dispatch_id": dispatch["dispatch_id"],
                        "agent": dispatch["agent"], "variant": dispatch["variant"],
                        "result_ref": ret["ref"], "acceptance_ref": acceptance["ref"]})
                    before=save(state_ref,persisted)
                    if name=="wf_bug_resolving":
                        from knowledge_core import pointer
                        original_index=copy.deepcopy(persisted["metadata"]["raw_context"]["agent_outputs"])
                        request={"boundary":request["boundary"],"return":ret,
                                 "ordinary_evidence":ordinary,"acceptance":acceptance}
                        raw_before=(root/state_ref).read_bytes()
                        hold_request={"boundary":request["boundary"],"reason":"Original checker input unavailable"}
                        # W01b.5: stop before legacy indexed reconciliation,
                        # retaining original evidence/index/owner until exact finalization.
                        from check_knowledge_targets import canonical_digest as stop_history_digest
                        old_indexed_bytes=(root/state_ref).read_bytes()
                        stop_confirm=save(folder+"indexed-stop-confirmation.json",{
                            "contract":"knowledge-core-outstanding-stop-confirmation/v1",
                            "workflow_id":workflow,"decision":"cancel",
                            "from_state":"IMPLEMENTATION","state_sha256":sha256(old_indexed_bytes),
                            "history_digest":stop_history_digest(persisted["history"]),
                            "intent":persisted["execution"]["project_knowledge"]["intent"],
                            "boundary":request["boundary"],
                            "claim":persisted["execution"]["project_knowledge"].get("dispatch_claim"),
                            "attempt_id":boundary["attempt_id"],
                            "user_message":"Explicit cancel; keep indexed unresolved return evidence"
                        })
                        self.assertEqual((root/state_ref).read_bytes(),old_indexed_bytes)
                        self.assertEqual(persisted["metadata"]["raw_context"]["agent_outputs"],
                                         original_index)
                        # Exercise actual missing evidence, retaining the index.
                        original_ordinary=(root/ordinary["ref"]).read_bytes()
                        (root/ordinary["ref"]).unlink()
                        try:
                            with patch("knowledge_activation.replace_locked",side_effect=AssertionError("hold cannot replace state")):
                                hold=publish_update(root,state_ref,before["sha256"],"record-indexed-hold",hold_request)
                                repeat=publish_update(root,state_ref,before["sha256"],"record-indexed-hold",hold_request)
                            self.assertEqual(hold,repeat)
                            self.assertFalse(hold["retry_safe"])
                            self.assertFalse(hold["release_authorized"])
                            audit=pointer(root,workflow,hold["audit"])
                            self.assertFalse(audit["original_hashes_verified"])
                            self.assertEqual(audit["decision"],"retain_boundary_and_attempt")
                            self.assertEqual(audit["index_rows"],[original_index[-1]])
                            self.assertIn(source,audit["retained_delta_paths"])
                            self.assertIsNone(audit["snapshot_error"])
                            self.assertEqual(audit["observed_snapshot"]["entries"][source]["sha256"],
                                             sha256((root/source).read_bytes()))
                            self.assertEqual(recovery_status(root,persisted)["indexed_hold"]["audit"],hold["audit"])
                            with self.assertRaisesRegex(CheckError,"retain original audit"):
                                publish_update(root,state_ref,before["sha256"],"record-indexed-hold",
                                    {**hold_request,"reason":"replace audit"})
                            changed=copy.deepcopy(persisted)
                            changed["metadata"]["raw_context"]["agent_outputs"].pop()
                            with self.assertRaisesRegex(CheckError,"must be retained"):
                                publish_transition(root,state_ref,before["sha256"],
                                    {"candidate":save(folder+"remove-index.json",changed)},update=True)
                            self.assertEqual((root/state_ref).read_bytes(),raw_before)
                        finally:
                            (root/ordinary["ref"]).write_bytes(original_ordinary)
                        without_acceptance={k:v for k,v in request.items() if k!="acceptance"}
                        with self.assertRaisesRegex(CheckError,"original-evidence reconciliation"):
                            publish_update(root,state_ref,before["sha256"],"finalize-return",without_acceptance)
                        alias=save(folder+"acceptance-alias.json",report)
                        with self.assertRaisesRegex(CheckError,"exact supplied evidence"):
                            publish_update(root,state_ref,before["sha256"],"finalize-return",{**request,"acceptance":alias})
                        self.assertEqual((root/state_ref).read_bytes(),raw_before)
                        with patch("knowledge_activation.replace_locked",side_effect=OSError("indexed pre-CAS fault")):
                            with self.assertRaises(OSError):
                                publish_update(root,state_ref,before["sha256"],"finalize-return",request)
                        self.assertEqual((root/state_ref).read_bytes(),raw_before)
                        committed=publish_update(root,state_ref,before["sha256"],"finalize-return",request)
                        after=(root/state_ref).read_bytes()
                        self.assertEqual(json.loads(after)["metadata"]["raw_context"]["agent_outputs"],original_index)
                        self.assertEqual(committed["acceptance"],acceptance)
                        self.assertEqual(pointer(root,workflow,committed["journal"])["indexed_hold"],hold["audit"])
                        replay=publish_update(root,state_ref,sha256(after),"finalize-return",request)
                        self.assertEqual(replay["outcome"],"already_committed")
                        self.assertEqual((root/state_ref).read_bytes(),after)
                        request.update(receipt=committed["receipt"],resolution=committed["resolution"])
                        resolution=pointer(root,workflow,request["resolution"])
                        proposal={"receipt":pointer(root,workflow,request["receipt"])}
                    else:
                        request = {"return": ret, "ordinary_evidence": ordinary, "acceptance": acceptance}
                        proposal = resolve(root, persisted, request)
                        request["receipt"] = save(folder+"receipt.json", proposal["receipt"])
                        resolution = {**proposal["resolution"], "receipt": request["receipt"]}
                        request["resolution"] = save(folder+"resolution.json", resolution)
                        committed = publish_update(root, state_ref, before["sha256"], "commit", request)
                self.assertTrue(committed["ordinary_success"])
                self.assertFalse(committed["transition_authorized"])
                persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                self.assertIsNone(persisted["execution"]["project_knowledge"]["outstanding_boundary"])
                self.assertNotIn("dispatch_claim", persisted["execution"]["project_knowledge"])
                self.assertEqual(persisted["current_state"], "IMPLEMENTATION")

                # v6 requires a complete ordinary chain to a real terminal, so
                # the accepted disabled-policy commit advances to TESTING and an
                # explicit never-dispatched recovery cancels the workflow.
                publish_advance(event, "TESTING")
                test_did = "testing-cancel-1-1"
                test_dispatch = build_dispatch(workflow_id=workflow, dispatch_id=test_did,
                    current_state="TESTING", agent="tester", variant="tester.verify",
                    allowed_events=["tests_passed", "testing_blocked"],
                    mutation_boundary={"ownership": "test_only", "write_intent": "test_artifacts",
                                       "baseline_required": True})
                test_dispatch["agent_config"]["repository_root"] = str(root)
                test_dispatch_ref = save(folder+"cancel-dispatch.json", test_dispatch)
                stage_tool("open", "--case-id", "VP-001", "--requirement-id", "REQ-001",
                    "--testing-source-state", persisted["testing"]["source_state"],
                    "--report", persisted["artifacts"]["implementation_report"])
                persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                test_request = {"dispatch": test_dispatch_ref, "allowed_paths": [verification]}
                test_proposal = prepare(root, persisted, test_request)
                test_request["baseline"] = save(folder+"cancel-baseline.json", test_proposal["baseline"])
                test_request["preflight"] = save(folder+"cancel-preflight.json", test_proposal["preflight"])
                test_boundary = dict(test_proposal["boundary"],
                    baseline=test_request["baseline"], preflight=test_request["preflight"])
                test_request["boundary"] = save(folder+"cancel-boundary.json", test_boundary)
                publish_update(root, state_ref, save(state_ref, persisted)["sha256"], "arm", test_request)
                persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                cancel_diag = save(folder+"cancel-no-start.json", {
                    "contract": "knowledge-core-no-start/v1", "workflow_id": workflow,
                    "boundary": test_request["boundary"], "dispatch_id": test_did,
                    "outcome": "not_started", "source": "cooperating-dispatch-owner",
                    "reason": "fixture cancelled after verified disabled commit"})
                cancel_resolution = save(folder+"cancel-resolution.json",
                    no_start(root, persisted, {"diagnostic": cancel_diag})["resolution"])
                before = save(state_ref, persisted)
                publish_update(root, state_ref, before["sha256"], "no-start",
                    {"diagnostic": cancel_diag, "resolution": cancel_resolution})
                persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                cancel_terminal(cancel_resolution)
                # PRE baseline, the accepted disabled commit, and the explicit
                # cancellation recovery are the only recorded resolutions.
                self.assertEqual(historical(root, persisted)["resolution_count"], 3)
                if name=="wf_bug_resolving":
                    audit_file=root/hold["audit"]["ref"]
                    original_audit=audit_file.read_bytes()
                    try:
                        audit_file.write_bytes(b"{}")
                        with self.assertRaisesRegex(CheckError,"SHA-256 mismatch"):
                            historical(root,persisted)
                    finally:
                        audit_file.write_bytes(original_audit)
                if name in ("wf_feature_development","wf_bug_resolving","wf_quick_update"):
                    altered=copy.deepcopy(persisted)
                    false_report=copy.deepcopy(report)
                    false_report["transition"]["proposed_event"]="blocked"
                    false_acceptance=save(folder+"false-acceptance.json",false_report)
                    false_receipt=copy.deepcopy(proposal["receipt"])
                    false_receipt["ordinary_acceptance"]=false_acceptance
                    false_receipt_ref=save(folder+"false-receipt.json",false_receipt)
                    false_resolution={**resolution,"acceptance":false_acceptance,"receipt":false_receipt_ref}
                    false_resolution_ref=save(folder+"false-resolution.json",false_resolution)
                    # The falsified row is the accepted disabled commit itself:
                    # boundary slot 1 (after the PRE baseline resolution) and
                    # its matching result index and ordinary index entry.
                    altered["execution"]["project_knowledge"]["boundary_history"][1]=false_resolution_ref
                    accepted_index=next(i for i,entry in enumerate(
                        altered["execution"]["project_knowledge"]["results"])
                        if entry["dispatch_id"]==dispatch["dispatch_id"])
                    altered["execution"]["project_knowledge"]["results"][accepted_index]["evidence"]=false_receipt_ref
                    output_index=next(i for i,entry in enumerate(
                        altered["metadata"]["raw_context"]["agent_outputs"])
                        if entry["dispatch_id"]==dispatch["dispatch_id"])
                    altered["metadata"]["raw_context"]["agent_outputs"][output_index]["acceptance_ref"]=false_acceptance["ref"]
                    expected_error=("Committed resolution differs from prepared finalization journal"
                                    if name in ("wf_feature_development","wf_bug_resolving") else "ordinary acceptance differs")
                    with self.assertRaisesRegex(CheckError,expected_error):
                        historical(root,altered)
                # Remove only this disposable fixture's Git metadata. Historical
                # verification must use retained hashes, not current Git replay.
                remove_git_dir(root / ".git")
                self.assertEqual(historical(root, persisted)["intent_count"], 1)
                if name == "wf_feature_development":
                    diagnostic = folder+"unlinked-diagnostic.json"
                    save(diagnostic, {"reason": "retained until certification"})
                    residue = folder+".venv/cache.txt"
                    ws.write(residue, "unreferenced disposable residue")
                    protected = {ref: (root / ref).read_bytes() for ref in (
                        diagnostic, claim["ref"], request["receipt"]["ref"], request["resolution"]["ref"],
                        ordinary["ref"], acceptance["ref"], ret["ref"])}
                    prune = subprocess.run([sys.executable, str(REPO_ROOT / ".agents/scripts/prune_runtime_artifacts.py"),
                        "--root", str(root), "--workflow-id", workflow, "--apply", "--json"],
                        capture_output=True, text=True, encoding="utf-8")
                    self.assertEqual(prune.returncode, 0, prune.stderr+prune.stdout)
                    self.assertEqual(json.loads(prune.stdout)["retention_mode"], "v6_candidate_conservative")
                    self.assertFalse((root / residue).exists())
                    for ref, raw in protected.items():
                        self.assertEqual((root / ref).read_bytes(), raw)
                    self.assertEqual(historical(root, persisted)["resolution_count"], 3)
                    (root / claim["ref"]).write_bytes(b"{}")
                    with self.assertRaises(CheckError):
                        historical(root, persisted)
                    ws.write(residue, "must survive refusal")
                    refused = subprocess.run([sys.executable, str(REPO_ROOT / ".agents/scripts/prune_runtime_artifacts.py"),
                        "--root", str(root), "--workflow-id", workflow, "--apply"],
                        capture_output=True, text=True, encoding="utf-8")
                    self.assertEqual(refused.returncode, 2, refused.stderr)
                    self.assertTrue((root / residue).exists())

    def historical_stage_fixture(self):
        """Retained PRE history that passes every upstream historical_stage check.

        Evidence pointers stay inside a disposable workflow evidence directory
        so the real historical readers, not mocks, drive the two lookup paths.
        """
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        workflow = WORKFLOW_ID
        folder = f".agents/orchestration/runtime/{workflow}-evidence/"

        def save(name, value):
            raw = canonical_bytes(value)
            ref = folder + name
            target = root / ref
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw)
            return {"ref": ref, "sha256": sha256(raw)}

        source = "src/refund/new.py"
        verification = "tests/test_refund.py"
        approval = {"status": "approved", "knowledge_approval_ref": "fixture-approval",
                    "approved_scope": [source], "approved_verification_scope": [verification]}
        schedule = {"writer_dispatch_id": "writer-1",
                    "before_writer_dispatch_ids": ["pre-1"]}
        intent = {"approval_ref": "fixture-approval",
                  "planned_paths": [source, verification],
                  "enabled": False, "staging_schedule": schedule}
        intent_ref = save("intent.json", intent)
        dispatch = {"result_contract": "result-contract/v1", "invocation_kind": "workflow",
                    "workflow_id": workflow, "current_state": "PRE_IMPLEMENT_TESTING",
                    "agent": "tester", "dispatch_id": "pre-1", "variant": "tester.pre",
                    "allowed_events": ["baseline_ready", "pre_testing_blocked"],
                    "mutation_boundary": {"ownership": "test_only",
                                          "write_intent": "test_artifacts",
                                          "baseline_required": True}}
        history = [{"sequence": 1, "from_state": "PLAN_REVIEW",
                    "to_state": "PRE_IMPLEMENT_TESTING"}]
        state = {"workflow_id": workflow, "workflow_name": "wf_quick_update",
                 "current_state": "PRE_IMPLEMENT_TESTING",
                 "active_agent": "tester", "history": history, "approval": approval}
        boundary = {
            "workflow_id": workflow, "contract": MUTATION,
            "state": "PRE_IMPLEMENT_TESTING", "role": "tester",
            "dispatch_id": "pre-1", "intent_digest": intent_ref["sha256"],
            "slot_id": logical_slot(state, intent_ref["sha256"]),
            "entry_sequence": len(history), "approval_snapshot": approval,
            "dispatch": save("dispatch.json", dispatch),
            "baseline": save("baseline.json", {}),
            "preflight": save("preflight.json", {
                "reconcile_contract": RECONCILE_CONTRACT,
                "runtime_gate": "knowledge-runtime-gate/v1", "phase": "preflight",
                "workflow_id": workflow, "intent_digest": intent_ref["sha256"],
                "enabled": False, "findings": [], "staging_schedule": schedule,
                "staging_amendment": None, "latest_result_sha256": None,
                "outcome": "ready", "transition_authorized": False,
                "pending": [{"code": "target_doc_pending"}]}),
            "intent_provenance": save("intent-provenance.json", {"intent": intent_ref}),
            "allowed_paths": [verification], "approval_ref": intent["approval_ref"],
            "scope_digest": canonical_digest(sorted(intent["planned_paths"])),
            "ownership": "test_only"}
        boundary_ref = save("boundary.json", boundary)
        return_ref = save("return.json", {
            "result_contract": "result-contract/v1", "variant": "tester.pre",
            "invocation_kind": "workflow", "dispatch_id": "pre-1", "agent": "tester",
            "executor_agent": "tester", "workflow_id": workflow,
            "current_state": "PRE_IMPLEMENT_TESTING",
            "proposed_event": "baseline_ready", "changed_paths": [], "gaps": [],
            "result": {"pre_test_report": {
                "status": "ready", "cycle_token": "pre-fixture",
                "report_ref": folder + "pre-test-report.md",
                "manifest_ref": folder + "base-spec-manifest.json"}}})
        acceptance_ref = save("acceptance.json", {
            "result_contract": "result-contract/v1", "dispatch_id": "pre-1",
            "variant": "tester.pre", "schema": {"outcome": "valid", "errors": []},
            "dispatch_boundary": {"outcome": "verified", "reasons": []},
            "transition": {"outcome": "not_evaluated",
                           "proposed_event": "baseline_ready",
                           "in_allowed_events": True},
            "transition_authorized": False})
        diagnostic_ref = save("ordinary-evidence.json", {
            "dispatch_id": "pre-1", "method": "baseline_comparison",
            "baseline_ref": boundary["baseline"]["ref"],
            "actual_changed_paths": [], "out_of_scope_paths": []})
        receipt_ref = save("receipt.json", {
            "reconcile_contract": RECONCILE_CONTRACT,
            "runtime_gate": "knowledge-runtime-gate/v1", "phase": "result",
            "workflow_id": workflow, "intent_digest": intent_ref["sha256"],
            "enabled": False, "findings": [], "staging_schedule": schedule,
            "staging_amendment": None, "latest_result_sha256": None,
            "outcome": "pending", "transition_authorized": False,
            "dispatch_id": "pre-1", "changed_paths": []})
        resolution = {"contract": RESOLUTION, "workflow_id": workflow,
                      "dispatch_id": "pre-1", "boundary": boundary_ref,
                      "outcome": "accepted", "diagnostic": diagnostic_ref,
                      "receipt": receipt_ref, "return": return_ref,
                      "acceptance": acceptance_ref}
        k = {"intent": intent_ref, "enabled": False, "staging_schedule": schedule,
             "boundary_history": [save("resolution.json", resolution)], "results": []}
        state["execution"] = {"project_knowledge": k}
        state["metadata"] = {"raw_context": {"agent_outputs": [{
            "result_contract": "result-contract/v1", "dispatch_id": "pre-1",
            "agent": "tester", "variant": "tester.pre",
            "result_ref": return_ref["ref"],
            "acceptance_ref": acceptance_ref["ref"]}]}}
        return {"root": root, "state": state, "intent": intent,
                "boundary": boundary, "resolution": resolution,
                "evidence": [boundary_ref, boundary["baseline"],
                             boundary["preflight"], boundary["intent_provenance"],
                             diagnostic_ref, receipt_ref, return_ref, acceptance_ref,
                             k["boundary_history"][0]]}

    def test_kgf_followup_historical_missing_intent_provenance_rejects(self):
        """VP-001 AC-001: absent boundary provenance rejects before schedule replay."""
        fixture = self.historical_stage_fixture()
        boundary = copy.deepcopy(fixture["boundary"])
        boundary.pop("intent_provenance")
        with self.assertRaises(CheckError) as caught:
            historical_stage(fixture["root"], fixture["state"], fixture["intent"],
                             boundary, fixture["resolution"], None)
        self.assertEqual(caught.exception.code, "core_recovery_invalid")
        self.assertIn("provenance", str(caught.exception).lower())

    def test_kgf_followup_historical_missing_resolution_boundary_rejects(self):
        """VP-001 AC-002: absent matching boundary history rejects, not StopIteration."""
        fixture = self.historical_stage_fixture()
        state = copy.deepcopy(fixture["state"])
        state["execution"]["project_knowledge"]["boundary_history"] = []
        with self.assertRaises(CheckError) as caught:
            historical_stage(fixture["root"], state, fixture["intent"],
                             fixture["boundary"], fixture["resolution"], None)
        self.assertEqual(caught.exception.code, "core_recovery_invalid")
        self.assertIn("boundary_history", str(caught.exception))

    def test_kgf_followup_historical_valid_frontier_zero_preserved(self):
        """VP-003 AC-003: valid retained replay still accepts frontier zero unchanged."""
        fixture = self.historical_stage_fixture()
        protected = {ref["ref"]: (fixture["root"] / ref["ref"]).read_bytes()
                     for ref in fixture["evidence"]}
        historical_stage(fixture["root"], fixture["state"], fixture["intent"],
                         fixture["boundary"], fixture["resolution"], None)
        for ref, raw in protected.items():
            self.assertEqual((fixture["root"] / ref).read_bytes(), raw)

    def test_all_six_core_stages_accept_verified_success_and_failure(self):
        # The original staged matrix, now on one real active-v6 lifecycle:
        # PREPARE_CODEBASE/PRE/IMPLEMENTATION/TESTING/CODE_REVIEW/REMEDIATION
        # each take a verified failed return before the accepted one, through
        # the actual arm/claim/commit publishers and ordinary transitions.
        self.run_stages(lifecycle=True, active_v6=True, full_matrix=True)

    def test_candidate_approval_to_atomic_completion_with_actual_tester_open_close(self):
        self.run_stages(lifecycle=True,active_v6=True,incident_close=True)



    def test_candidate_review_findings_and_production_remediation(self):
        self.run_stages(lifecycle=True, active_v6=True, remediation="production")

    def test_candidate_review_findings_and_test_only_remediation(self):
        self.run_stages(lifecycle=True, active_v6=True, remediation="test")



    def test_candidate_advisor_only_findings_route(self):
        # Mock only the external checkpoint verdict; actual core result,
        # topology, transition publication, retest and completion are exercised.
        self.run_stages(lifecycle=True, active_v6=True, remediation="production", advisor_only=True)

    def test_candidate_blocked_reviewer_requires_native_marker(self):
        ws=Workspace(self,index=False)
        root=ws.root
        workflow=WORKFLOW_ID
        ref=f".agents/orchestration/runtime/{workflow}-evidence/advisor-concerns.json"
        state={"workflow_id":workflow,"execution":{"advisor_reconciliation":{"mode":"checkpoint","ledger_ref":ref}}}
        boundary={"cycle":2}
        marker={"invocation_key":"native-invocation","review_state":"CODE_REVIEW","dispatch_cycle":2,"state":"pending"}
        def persist():
            ws.write(ref,json.dumps({"workflow_id":workflow,"pending_review":marker}))
        persist()
        self.assertTrue(completed_blocked_review(root,state,boundary))
        marker["state"]="failed"
        persist()
        self.assertFalse(completed_blocked_review(root,state,boundary))
        marker["state"]="conflict"
        persist()
        with self.assertRaises(CheckError):
            completed_blocked_review(root,state,boundary)
        marker.update(state="pending",dispatch_cycle=1)
        persist()
        with self.assertRaises(CheckError):
            completed_blocked_review(root,state,boundary)


    def test_w02_default_plan_check_requires_pinned_schedule_before_pre(self):
        self.check_pending_plan_reservation()

    def test_w04d_logical_schedule_plan_check_is_non_authorizing(self):
        self.check_pending_plan_reservation(logical=True)

    def test_w04_unsupported_shared_staged_plan_rejected_before_approval(self):
        for mode in ("shared","post_shared_doc"):
            with self.subTest(mode=mode):
                self.check_pending_plan_reservation(logical=True, unsupported=mode)


    def check_pending_plan_reservation(self,*,logical=False,unsupported=None):
        import knowledge_worktree as worktree
        from test_check_knowledge_targets import INDEX, DOCS, REFUND, fence
        ws = Workspace(self, index=False)
        main = ws.root
        with (main / ".git/info/exclude").open("a", encoding="utf-8") as handle:
            handle.write("\n.agents/orchestration/runtime/\n")
        root = ws.outside / "linked"
        subprocess.run(["git", "worktree", "add", "--detach", str(root)], cwd=main,
                       check=True, capture_output=True)
        ws.root = root
        workflow = WORKFLOW_ID
        folder = f".agents/orchestration/runtime/{workflow}-evidence/"
        state_ref = f".agents/orchestration/runtime/{workflow}.json"
        def save(ref, value):
            raw = canonical_bytes(value)
            ws.write(ref, raw.decode("utf-8"))
            return {"ref": ref, "sha256": sha256(raw)}
        plan = ".agents/plans/b07/implementation.md"
        verification_plan = ".agents/plans/b07/verification.md"
        source = "src/refund/new.py"
        verification = "tests/test_refund.py"
        doc = DOCS[REFUND]
        planned = [source, verification, INDEX, doc]
        ws.write(verification_plan, "# Verification plan\n\nVP-001 fixture acceptance.\n")
        ws.write(plan, "# fixture change\nREQ-001 VP-001 TASK-001\n" + fence(
            "knowledge_bootstrap: true\nknowledge_targets:\n"
            f"  - capability: {REFUND}\n    doc: {doc}\n"
            "    operation: create\n    capture_class: new_capability\n    tasks: [TASK-001]\n"
            "knowledge_registry_changes:\n"
            f"  - capability: {REFUND}\n    doc: {doc}\n"
            f"    operation: register\n    sources: [src/refund/**, {verification}]\n    tasks: [TASK-001]\n"))
        if logical:
            ws.write(plan,(root/plan).read_text(encoding="utf-8")+"\n"+fence(
                "execution_units:\n"
                "  - unit_id: TASK-001\n    state: IMPLEMENTATION\n    role: implementer\n"
                "    required: true\n    dependencies: []\n    change_ids: [CHG-001]\n"
                f"    paths: [{source}, {INDEX}, {doc}]\n"))
        if unsupported in ("shared","post_shared_doc"):
            original=(root/plan).read_text(encoding="utf-8")
            # Overlap a knowledge target: the designated writer must remain
            # its exclusive owner even when production handover is supported.
            raw=original.rsplit("\x60\x60\x60yaml",1)
            self.assertEqual(len(raw),2)
            ws.write(plan,raw[0]+fence(
                "execution_units:\n"
                "  - unit_id: TASK-001\n    state: IMPLEMENTATION\n    role: implementer\n"
                "    required: true\n    dependencies: []\n    change_ids: [CHG-001]\n"
                + (f"    paths: [{source}, {INDEX}, {doc}]\n" if unsupported=="post_shared_doc"
                   else f"    paths: [{source}, {doc}]\n")
                + "  - unit_id: TASK-002\n    state: IMPLEMENTATION\n    role: implementer\n"
                  "    required: true\n    dependencies: [TASK-001]\n    change_ids: [CHG-002]\n"
                + (f"    paths: [{source}, {doc}]\n" if unsupported=="post_shared_doc"
                   else f"    paths: [{source}, {INDEX}, {doc}]\n")
                + f"    handover_paths: [{source}, {doc}]\n"))
        subprocess.run(["git", "add", "-f", "--", plan], cwd=root, check=True, capture_output=True)
        ws.commit("fixture plan")
        status = {}
        status_preview(root, argparse.Namespace(policy_snapshot=None), status)
        policy = save(folder+"knowledge-policy.json", status["policy_snapshot"])
        state = {"workflow_id": workflow, "workflow_name": "wf_feature_development",
                 "workflow_definition_version": 6, "current_state": "PLAN_REVIEW",
                 "artifacts": {"implementation_plan": plan,
                               "verification_plan": verification_plan},
                 "approval": {"status": "approved", "knowledge_approval_ref": "fixture-approval",
                              "approved_scope": [source, INDEX, doc], "approved_verification_scope": [verification]},
                 "execution": {"project_knowledge": fragment(policy)}}
        before = save(state_ref, state)
        def check(staging):
            scope = save(folder+("scheduled" if staging else "unscheduled")+"-scope.json",
                make_scope_check(root, workflow, plan, policy["sha256"], planned,
                                 state["artifacts"], [plan], staging))
            req = save(folder+"plan-request.json", {"scope_check": scope})
            p = subprocess.run([sys.executable, str(REPO_ROOT/".agents/scripts/knowledge_runtime.py"),
                "--root", str(root), "--state", state_ref, "--phase", "activation-plan",
                "--core-request", req["ref"]], capture_output=True, text=True, encoding="utf-8", timeout=30)
            self.assertEqual(sha256((root/state_ref).read_bytes()), before["sha256"])
            return p.returncode, json.loads(p.stdout)
        if logical:
            from knowledge_staging_schedule import UNIT_SCHEDULE_CONTRACT, UNIT_DEADLINE
            from check_knowledge_targets import read_staging_schedule
            schedule={"contract":UNIT_SCHEDULE_CONTRACT,"writer_unit_id":"TASK-001",
                      "allowed_before_writer_units":[],
                      "allowed_before_writer_checkpoints":["PRE_IMPLEMENT_TESTING"],
                      "must_reconcile_by":UNIT_DEADLINE}
            if unsupported=="shared":
                schedule.update(writer_unit_id="TASK-002",allowed_before_writer_units=["TASK-001"])
            ref=save(folder+"logical-staging.json",schedule)["ref"]
            code,result=check(ref)
            if unsupported:
                self.assertNotEqual(code,0,result)
                self.assertEqual(result["outcome"],"failed")
                self.assertIn("unit_staging_not_enabled",[f["code"] for f in result["findings"]])
                self.assertFalse(result["transition_authorized"])
                self.assertEqual((root/state_ref).read_bytes(),canonical_bytes(state))
                return
            self.assertEqual(code,0,result)
            self.assertEqual(result["outcome"],"passed")
            self.assertEqual(result["findings"],[])
            self.assertFalse(result["unit_staging_candidate"]["activation_authorized"])
            self.assertEqual(result["unit_staging_candidate"]["required_writer_paths"],sorted([INDEX,doc]))
            self.assertFalse(result["transition_authorized"])
            with self.assertRaises(CheckError):
                read_staging_schedule(root,ref)
            wrong=save(folder+"wrong-logical-staging.json",{**schedule,"writer_unit_id":"TASK-999"})["ref"]
            code,result=check(wrong)
            self.assertNotEqual(code,0,result)
            self.assertIn("unit_staging_invalid",[f["code"] for f in result["findings"]])
            self.assertNotIn("unit_staging_candidate",result)
            return
        code, result = check(None)
        self.assertNotEqual(code, 0, result)
        self.assertIn("staging_schedule_required", [f["code"] for f in result["findings"]])
        self.assertEqual(result["operation_outcome"]["consequence"],"required")
        self.assertEqual(result["operation_outcome"]["failure_boundary"],"validation")
        self.assertEqual(result["operation_outcome"]["publication_outcome"],"not_required")
        self.assertFalse(result["operation_outcome"]["retry_safe"])
        self.assertFalse(result["transition_authorized"])
        empty=save(folder+"empty-staging.json",{"writer_dispatch_id":"implementation-1-1",
            "before_writer_dispatch_ids":[]})["ref"]
        code,result=check(empty)
        self.assertNotEqual(code,0,result)
        self.assertIn("staging_schedule_required",[f["code"] for f in result["findings"]])
        staging = save(folder+"staging.json", {"writer_dispatch_id": "implementation-1-1",
            "before_writer_dispatch_ids": ["pre_implement_testing-1-1"]})["ref"]
        code, result = check(staging)
        self.assertEqual(code, 0, result)
        self.assertEqual(result["outcome"], "passed")
        self.assertFalse(result["transition_authorized"])

    def test_w04d_logical_writer_failed_result_retries_and_completes(self):
        for mode in (True,"shared","post_shared","skip_frontier"):
            with self.subTest(logical_staging=mode):
                self.run_stages(lifecycle=True,active_v6=True,capture="greenfield",logical_staging=mode)

    def test_w06_same_side_logical_handover_and_aggregate_replay(self):
        self.run_stages(lifecycle=True,active_v6=True,capture="greenfield",logical_staging="same_side")

    def test_w06_cancel_accepted_pending_logical_pre(self):
        self.run_stages(lifecycle=True,active_v6=True,capture="greenfield",
                        logical_staging=True,idle_cancel_stage="PRE_IMPLEMENT_TESTING")

    def test_w06_traced_direct_pre_revision_preserves_approval_graph(self):
        self.run_stages(lifecycle=True,active_v6=True,revision=True,planning_trace=True)

    def test_w06_traced_unit_pre_reapproval_retains_both_projections(self):
        self.run_stages(lifecycle=True,active_v6=True,revision=True,unit_revision=True,planning_trace=True)

    def test_w06_traced_explicit_verification_revision_lifecycle(self):
        self.run_stages(lifecycle=True,active_v6=True,revision=True,unit_revision=True,
                        planning_trace=True,verification_reapproval=True)

    def test_scheduled_early_retry_reservation_and_reapproval(self):
        self.run_stages(lifecycle=True,active_v6=True,capture="greenfield",schedule_retry=True)

    def test_scheduled_writer_retry_and_earlier_dispatch_after_writer_refusals(self):
        self.run_stages(lifecycle=True,active_v6=True,capture="greenfield",schedule_retry="writer")

    def test_vp011_foreign_out_of_scope_file_is_refused_naming_the_path(self):
        diagnostic, before, after = self.run_stages(lifecycle=True, active_v6=True, foreign_scope=True)
        self.assertEqual(after, before)
        self.assertIn("src/foreign.py", diagnostic)

    def test_vp020_testing_blocked_requires_blocker_first(self):
        diagnostic, before, after = self.run_stages(lifecycle=True, active_v6=True, blocker_preflight=True)
        self.assertEqual(after, before)
        # Both terms and the required ordering must be present; prose may name
        # the blocker before the publication command (or vice versa).
        self.assertIn("execution.blocker", diagnostic)
        self.assertIn("ordinary-publish", diagnostic)
        self.assertIn("before BLOCKED publication", diagnostic)

    def test_review_and_remediation_settled_cancellation_across_deliveries(self):
        for name in ("wf_feature_development", "wf_bug_resolving", "wf_quick_update"):
            for stage in ("CODE_REVIEW", "REMEDIATION"):
                with self.subTest(workflow=name, stage=stage):
                    result = self.run_stages(lifecycle=True, active_v6=True, workflow_name=name,
                                             remediation="production" if stage == "REMEDIATION" else None,
                                             idle_cancel_stage=stage)
                    self.assertEqual(result, "idle_cancelled")

    def test_recovered_no_start_can_block_and_cancel_without_fabricated_return(self):
        self.run_stages(lifecycle=True, active_v6=True, recovery_cancel=True)

    def test_candidate_blocked_implementation_resume(self):
        self.run_stages(lifecycle=True, active_v6=True, resume=True)

    def test_w01b_armed_stop_fence_no_start_then_cancel(self):
        self.run_stages(lifecycle=True, active_v6=True, recovery_cancel=True, stop_fence=True)

    def test_w01b_claimed_started_stop_retains_fence(self):
        self.run_stages(lifecycle=True, active_v6=True, stop_claimed=True)

    def test_w01b_claimed_completed_stop_reconciles_without_new_execution(self):
        self.run_stages(lifecycle=True, active_v6=True, stop_claimed=True,
                        stop_native_terminal=True)

    def test_w01b_bound_indexed_prepared_stop_reconciles_original(self):
        self.run_stages(lifecycle=True, active_v6=True, stop_indexed=True,
                        idle_cancel_stage="IMPLEMENTATION")

    def test_w01b_stop_retains_partial_mutation_and_knowledge_debt(self):
        self.run_stages(lifecycle=True, active_v6=True, capture="greenfield",
                        stop_claimed=True, stop_native_terminal=True, stop_partial=True)

    def test_w01a_default_v6_accepted_implementation_refusal_can_stop(self):
        self.run_stages(lifecycle=True, active_v6=True, implementation_refusal_stop=True)

    def test_w01a_direct_cancel_after_accepted_implementation_and_release(self):
        self.run_stages(lifecycle=True,active_v6=True,idle_cancel_stage="IMPLEMENTATION")

    def test_w01a_direct_cancel_after_accepted_tester_preserves_verdict(self):
        self.run_stages(lifecycle=True,active_v6=True,idle_cancel_stage="TESTING")

    def test_w01a_operational_block_after_accepted_return_resume_and_complete(self):
        self.run_stages(lifecycle=True,active_v6=True,idle_operational_stage="IMPLEMENTATION")



    INCIDENT_FIXTURE=REPO_ROOT/".agents/tests/fixtures/pre_incident_n4/pre-test-report.md"
    INCIDENT_SHA="3b31b18fcdcf1cb6c351c3cb4a12047be408357640eee7086c208d1582129cd6"

    def close_refuses_incident_fixture(self,root,state_ref,folder,report_path,raw_report,stage_tool):
        """PRE-O-014 / VP-012 + VP-016: exact incident bytes in the canonical PRE slot, refused before any publication."""
        fixture=CandidateIntegrationTests.INCIDENT_FIXTURE.read_bytes()
        self.assertEqual(sha256(fixture.replace(b"\r\n",b"\n")),CandidateIntegrationTests.INCIDENT_SHA)
        first=next(n for n,line in enumerate(fixture.decode("utf-8").splitlines(),1) if line.startswith("    - {"))
        def snapshot():
            state=json.loads((root/state_ref).read_text(encoding="utf-8"))
            return {"state":(root/state_ref).read_bytes(),"history":state["history"],
                    "outputs":state["metadata"]["raw_context"]["agent_outputs"],"artifacts":state["artifacts"],
                    "listing":sorted(p.name for p in (root/folder).iterdir())}
        # The incident report carries its own cycle token. Adopt that token as this fixture cycle's token (state and
        # envelope) so the stage-return guard accepts the report as current and close reaches preseal validation.
        incident_token=re.search(rb"cycle_token: (pre-[0-9a-f]{32})",fixture).group(1).decode()
        original_state=(root/state_ref).read_bytes()
        envelope_path=root/(folder+"tester-dispatch-envelope.json")
        original_envelope=envelope_path.read_bytes()
        aligned=json.loads(original_state)
        aligned["execution"]["dispatch_return"]["cycle_token"]=incident_token
        (root/state_ref).write_bytes(canonical_bytes(aligned))
        envelope=json.loads(original_envelope)
        envelope["cycle_token"]=incident_token
        envelope_path.write_bytes(json.dumps(envelope).encode("utf-8"))
        before=snapshot()
        report_path.write_bytes(fixture)
        try:
            refused=stage_tool("close",expected=1)
            after=snapshot()
        finally:
            report_path.write_bytes(raw_report)
            (root/state_ref).write_bytes(original_state)
            envelope_path.write_bytes(original_envelope)
        self.assertFalse(refused["runtime_updated"])
        self.assertRegex(refused["errors"][0],
            r"^PRE report pre_test_report\.observations\[0\] at line "+str(first)+": .+")
        self.assertEqual(after["state"],before["state"])
        for key in ("history","outputs","artifacts"):
            self.assertEqual(after[key],before[key],key)
        self.assertEqual(sorted(set(after["listing"])-set(before["listing"])),[],
                         "refused close must not publish a delivery revision, artifact snapshot or seal")
        self.assertEqual(report_path.read_bytes(),raw_report)


    def test_publisher_s2_fresh_return_and_late_fences(self):
        self.run_stages(lifecycle=True, active_v6=True, publisher_s2="fresh")

    def test_publisher_s2_original_index_and_late_fences(self):
        self.run_stages(lifecycle=True, active_v6=True, publisher_s2="indexed")

    def test_publisher_s2_verified_failure_is_not_success(self):
        self.run_stages(lifecycle=True, active_v6=True, publisher_s2="failure")

    def test_publisher_s2_review_receipt_readiness(self):
        self.run_stages(lifecycle=True, active_v6=True, publisher_s2="review")
        self.run_stages(lifecycle=True, active_v6=True, publisher_s2="review_failure")

    def publisher_s2_final_checks(self, root, state_ref, request, resolution_request,
                                 payload, stage, active, claim, source, dependency=None):
        """PRE-O-002/003: mutate external facts only after real candidate staging."""
        from knowledge_activation import _temporary as stage_bytes
        from knowledge_finalization import journal_ref, read_prepared
        original = (root/state_ref).read_bytes()
        expected = sha256(original)
        workflow = json.loads(original)["workflow_id"]
        folder = f".agents/orchestration/runtime/{workflow}-evidence/"
        def save_probe(name, value):
            ref = folder+"publisher-s2-"+stage.lower()+"-"+name+".json"
            raw = canonical_bytes(value)
            (root/ref).write_bytes(raw)
            return {"ref": ref, "sha256": sha256(raw)}
        if stage == "IMPLEMENTATION":
            wrong = save_probe("wrong-dispatch", {**payload, "dispatch_id": "foreign-dispatch"})
            with self.subTest(publisher_s2_return="wrong_dispatch"):
                with self.assertRaises(CheckError):
                    publish_update(root, state_ref, expected, "finalize-return", {**request, "return": wrong})
                self.assertEqual((root/state_ref).read_bytes(), original)
            contradictory = copy.deepcopy(payload)
            contradictory["result"]["compile_validation"]["result"] = "failed"
            wrong_compile = save_probe("contradictory-compile", contradictory)
            with self.subTest(publisher_s2_return="contradictory_compile"):
                with self.assertRaises(CheckError):
                    publish_update(root, state_ref, expected, "finalize-return", {**request, "return": wrong_compile})
                self.assertEqual((root/state_ref).read_bytes(), original)
            with self.subTest(publisher_s2_return="conflicting_index"):
                conflict = json.loads(original)
                rows = conflict["metadata"]["raw_context"]["agent_outputs"]
                matching = [e for e in rows if e.get("dispatch_id") == payload["dispatch_id"]]
                row = matching[0] if matching else {
                    "result_contract": "result-contract/v1", "dispatch_id": payload["dispatch_id"],
                    "agent": payload["agent"], "variant": payload["variant"],
                    "result_ref": request["return"]["ref"], "acceptance_ref": resolution_request["acceptance"]["ref"]}
                rows.append({**row, "result_ref": wrong["ref"]})
                try:
                    conflict_raw = canonical_bytes(conflict)
                    (root/state_ref).write_bytes(conflict_raw)
                    with self.assertRaises(CheckError):
                        publish_update(root, state_ref, sha256(conflict_raw), "finalize-return", request)
                    self.assertEqual((root/state_ref).read_bytes(), conflict_raw)
                finally:
                    (root/state_ref).write_bytes(original)
            with self.subTest(publisher_s2_return="pre_replace_interruption"):
                with patch("knowledge_activation.replace_locked", side_effect=OSError("publisher-s2 before replacement")):
                    with self.assertRaisesRegex(OSError, "publisher-s2 before replacement"):
                        publish_update(root, state_ref, expected, "finalize-return", request)
                self.assertEqual((root/state_ref).read_bytes(), original)
                _, prepared = read_prepared(root, workflow, active)
                self.assertEqual(prepared["source_state_sha256"], expected)
                self.assertEqual(prepared["request"], request)
                with self.assertRaises(CheckError):
                    publish_update(root, state_ref, expected, "commit", resolution_request)
                self.assertEqual((root/state_ref).read_bytes(), original)
        # Each independent fence is observed at its relevant frontier, rather than
        # multiplying all owner/delta probes across every delivery stage.
        paths = ({
            "return": root/request["return"]["ref"],
            "journal": root/journal_ref(workflow, active),
            "lifecycle": root/lifecycle_ref(workflow, active, "terminal"),
            "live_writer": root/(folder+"core-delegated-writer-live.json"),
            "actual_delta": root/"src/publisher-s2-foreign.py",
        } if stage == "IMPLEMENTATION" else {})
        if dependency is not None:
            paths["pre_manifest" if stage == "PRE_IMPLEMENT_TESTING" else
                  "final_case_evidence" if stage == "TESTING" else "review_report"] = root/dependency
        for scenario, target in paths.items():
            with self.subTest(publisher_s2_late=scenario, stage=stage):
                before = target.read_bytes() if target.exists() else None
                def drift_after_stage(parent, raw):
                    temp = stage_bytes(parent, raw)
                    if scenario == "lifecycle":
                        target.unlink()
                    elif scenario == "live_writer":
                        target.write_bytes(canonical_bytes({
                            "contract": "knowledge-core-delegated-writer/v1", "workflow_id": workflow,
                            "parent_id": payload["dispatch_id"], "child_id": payload["dispatch_id"]+".worker",
                            "parent_tool_call_id": "nested", "claim": claim, "allowed_paths": [source]}))
                    else:
                        target.parent.mkdir(parents=True, exist_ok=True)
                        target.write_bytes((before or b"")+b" ")
                    return temp
                try:
                    with patch("knowledge_activation._temporary", side_effect=drift_after_stage):
                        with self.assertRaises(CheckError):
                            publish_update(root, state_ref, expected, "finalize-return", request)
                    self.assertEqual((root/state_ref).read_bytes(), original)
                finally:
                    if before is None:
                        target.unlink(missing_ok=True)
                    else:
                        target.write_bytes(before)

    def run_stages(self, *, lifecycle, preparation=False, remediation=None, workflow_name="wf_feature_development", advisor_only=False,
                   resume=False, revision=False, expand_scope=False,recovery_cancel=False,active_v6=False,supplied_plan=False,capture=None,reject_review=False,reject_mutation=False,shared_workspace=None,incident_close=False,schedule_retry=False,blocker_preflight=False,foreign_scope=False,
                   full_matrix=False,open_capture=None,implementation_refusal_stop=False,idle_cancel_stage=None,idle_operational_stage=None,revision_debt_probe=False,closure_unindexed=False,stop_fence=False,stop_claimed=False,stop_native_terminal=False,stop_indexed=False,stop_partial=False,logical_staging=False,unit_revision=False,tester_facade=False,legacy_tester_seal=False,planning_trace=False,trace_units=False,remediation_units=False,verification_reapproval=False,capture_post_revision=False,capture_pre_revision=False,publisher_s2=None):
        if verification_reapproval:
            self.assertTrue(revision and unit_revision and planning_trace and not remediation_units)
        # Real Git and checker; fixture child returns (not installed agents).
        if full_matrix:
            # One real v6 lifecycle whose every core stage takes a verified
            # failed attempt before its successful one (original six-stage
            # success/failure matrix, driven through the actual publishers).
            self.assertTrue(lifecycle and active_v6 and not (resume or revision or expand_scope
                            or capture or remediation not in (None,"production")
                            or workflow_name!="wf_feature_development"))
            preparation=True
            remediation="production"
        # This is not an authorized workflow transition or installed agent test.
        name = workflow_name
        ws = shared_workspace or Workspace(self, index=False)
        root = ws.root
        static_command="python .agents/scripts/validate_runtime_state.py"
        reuse_case="VP-002"
        with (root / ".git/info/exclude").open("a", encoding="utf-8") as handle:
            handle.write("\n.agents/orchestration/runtime/\n")
        if stop_claimed and stop_native_terminal:
            for key, value in (("user.name", "Fixture"), ("user.email", "fixture@example.invalid"),
                               ("commit.gpgsign", "false")):
                subprocess.run(["git", "config", key, value], cwd=root, check=True, capture_output=True)
        workflow = WORKFLOW_ID
        folder = f".agents/orchestration/runtime/{workflow}-evidence/"
        def save(ref, value):
            raw = canonical_bytes(value)
            ws.write(ref, raw.decode("utf-8"))
            return {"ref": ref, "sha256": sha256(raw)}
        plan = ".agents/plans/b07/implementation.md"
        source = "src/refund/new.py"
        expanded_source = "src/refund/additional.py"
        remediation_source = "src/refund/remediation.py" if capture_post_revision else expanded_source
        later_source = "src/refund/later.py"
        if capture_pre_revision:
            self.assertTrue(capture=="greenfield" and logical_staging and revision and unit_revision
                            and (not remediation or capture_post_revision) and not planning_trace)
            self.assertIn(int(capture_pre_revision),(1,2))
        if capture_post_revision:
            self.assertTrue(capture=="greenfield" and logical_staging and remediation=="production"
                            and expand_scope and not remediation_units and not planning_trace)
        staged_sources=([expanded_source] if logical_staging else [])+([later_source] if logical_staging=="same_side" else [])
        verification = "tests/test_refund.py"
        plan_text="# fixture change\nREQ-001 VP-001 TASK-001\n"
        knowledge_paths=[]
        staging=None
        semantic_outcome="not_enabled"
        intent_outcome="not_enabled"
        if capture:
            # Exercise actual v2 policy/registry changes on the unmodified v6
            # implementation, while keeping synthetic runner evidence explicit.
            self.assertTrue(active_v6)
            self.assertFalse(preparation or (revision and not capture_pre_revision) or resume)
            if remediation:
                self.assertTrue((capture=="no-capture" and remediation_units and expand_scope)
                                or capture_post_revision)
            from test_check_knowledge_targets import INDEX, DOCS, REFUND, INDEX_HEAD, fence
            doc=DOCS[REFUND]
            if capture=="greenfield":
                knowledge_paths=[INDEX,doc]
                sources=f"src/refund/**, {verification}"
                plan_text+="\n"+fence("knowledge_bootstrap: true\nknowledge_targets:\n"
                     f"  - capability: {REFUND}\n    doc: {doc}\n"
                     "    operation: create\n    capture_class: new_capability\n    tasks: [TASK-001]\n"
                     "knowledge_registry_changes:\n"
                     f"  - capability: {REFUND}\n    doc: {doc}\n"
                     f"    operation: register\n    sources: [{sources}]\n    tasks: [TASK-001]\n")
                staging=save(folder+"staging.json",{"writer_dispatch_id":"implementation-1-1",
                    "before_writer_dispatch_ids":["pre_implement_testing-1-1"]+(
                        ["pre_implement_testing-1-2"] if schedule_retry else [])})["ref"]
                if logical_staging:
                    from knowledge_staging_schedule import UNIT_SCHEDULE_CONTRACT, UNIT_DEADLINE
                    plan_text=plan_text.replace("tasks: [TASK-001]", "tasks: [TASK-002]")
                    plan_text+="\n"+fence("execution_units:\n"
                        "  - unit_id: TASK-001\n    state: IMPLEMENTATION\n    role: implementer\n"
                        "    required: true\n    dependencies: []\n    change_ids: [CHG-001]\n"
                        f"    paths: [{source}]\n"
                        "  - unit_id: TASK-002\n    state: IMPLEMENTATION\n    role: implementer\n"
                        + ("    required: true\n    dependencies: [TASK-003]\n    change_ids: [CHG-002]\n"
                           if logical_staging=="same_side" else
                           "    required: true\n    dependencies: [TASK-001]\n    change_ids: [CHG-002]\n")
                        + f"    paths: [{expanded_source}, {INDEX}, {doc}"
                        + (f", {source}]\n    handover_paths: [{source}]\n" if logical_staging=="shared" else "]\n")
                        + ("  - unit_id: TASK-003\n    state: IMPLEMENTATION\n    role: implementer\n"
                           "    required: true\n    dependencies: [TASK-002]\n    change_ids: [CHG-003]\n"
                           f"    paths: [{expanded_source}]\n    handover_paths: [{expanded_source}]\n"
                           if logical_staging=="post_shared" else "")
                        + ("  - unit_id: TASK-003\n    state: IMPLEMENTATION\n    role: implementer\n"
                           "    required: true\n    dependencies: [TASK-001]\n    change_ids: [CHG-003]\n"
                           f"    paths: [{source}]\n    handover_paths: [{source}]\n"
                           if logical_staging=="skip_frontier" else "")
                        + ("  - unit_id: TASK-003\n    state: IMPLEMENTATION\n    role: implementer\n"
                           "    required: true\n    dependencies: [TASK-001]\n    change_ids: [CHG-003]\n"
                           f"    paths: [{source}]\n    handover_paths: [{source}]\n"
                           "  - unit_id: TASK-004\n    state: IMPLEMENTATION\n    role: implementer\n"
                           "    required: true\n    dependencies: [TASK-002]\n    change_ids: [CHG-004]\n"
                           f"    paths: [{later_source}]\n"
                           "  - unit_id: TASK-005\n    state: IMPLEMENTATION\n    role: implementer\n"
                           "    required: true\n    dependencies: [TASK-004]\n    change_ids: [CHG-005]\n"
                           f"    paths: [{later_source}]\n    handover_paths: [{later_source}]\n"
                           if logical_staging=="same_side" else ""))
                    staging=save(folder+"logical-staging.json",{"contract":UNIT_SCHEDULE_CONTRACT,
                        "writer_unit_id":"TASK-002","allowed_before_writer_units":["TASK-001","TASK-003"] if logical_staging=="same_side" else ["TASK-001"],
                        "allowed_before_writer_checkpoints":["PRE_IMPLEMENT_TESTING"],
                        "must_reconcile_by":UNIT_DEADLINE})["ref"]
                semantic_outcome="passed"
            else:
                self.assertEqual(capture,"no-capture")
                plan_text+="\n"+fence("knowledge_bootstrap: false\nknowledge_targets: []\n"
                     "no_knowledge_rationale:\n  - capability: unmapped\n    code: no_capability\n"
                     f"    capture_class: mechanical\n    paths: [{source}, {verification}]\n    note: Mechanical fixture.\n")
                semantic_outcome="enabled_no_capture_required"
            intent_outcome="passed"
        if unit_revision and not capture_pre_revision:
            self.assertTrue(revision and not capture)
            plan_text+="\n```yaml\nexecution_units:\n"
            plan_text+=("  - unit_id: TASK-001\n    state: IMPLEMENTATION\n    role: implementer\n"
                        "    required: true\n    dependencies: []\n    change_ids: [CHG-001]\n"
                        f"    paths: [{source}]\n"
                        + ("    task_ids: [TASK-001]\n" if planning_trace else "") + "```\n")
        if preparation:
            plan_text+="\n\x60\x60\x60yaml\npreparation_targets:\n  - surface_id: fixture-surface\n    path: "+source+"\n    kind: file\n    signature: fixture surface\n    task_ids: [TASK-001]\n    obligation_ids: [VP-001]\n\x60\x60\x60\n"
        if trace_units or remediation_units:
            self.assertTrue((planning_trace if trace_units else expand_scope and remediation=="production")
                            and not unit_revision and not logical_staging)
            plan_text+="\n```yaml\nexecution_units:\n  - unit_id: TASK-001\n    state: IMPLEMENTATION\n    role: implementer\n    required: true\n    dependencies: []\n    change_ids: [CHG-001]\n    paths: ["+source+"]\n```\n"
        if planning_trace:
            def trace_doc(value):
                return "\n\x60\x60\x60json\n"+json.dumps({"planning_trace_version":1,**value})+"\n\x60\x60\x60\n"
            plan_text+=trace_doc({"change_map":[{"id":"CHG-001","action":"modify","requirement_refs":["REQ-001"],"paths":[source]}]})
        ws.write(plan,plan_text)
        if lifecycle:
            orch = root / ".agents/orchestration"
            shutil.copytree(REPO_ROOT / ".agents/orchestration" / name, orch / name, dirs_exist_ok=True)
            shutil.copy2(REPO_ROOT / ".agents/orchestration/runtime-state.common.schema.json", orch)
            for slot in ("spec", "tasks", "verification_plan"):
                ws.write(f".agents/plans/b07/{slot}.md", "REQ-001 VP-001 TASK-001\n")
            if planning_trace:
                ws.write(".agents/plans/b07/spec.md",trace_doc({"requirements":[
                    {"id":"REQ-001","disposition":"change_required"},
                    {"id":"REQ-002","disposition":"regression_only"}]}))
                ws.write(".agents/plans/b07/tasks.md",trace_doc({"tasks":[
                    {"id":"TASK-001","state":"IMPLEMENTATION","role":"implementer","paths":[source],
                     "change_refs":["CHG-001"],"verification_refs":[],"pre_obligation_refs":[]},
                    {"id":"TASK-002","state":"PRE_IMPLEMENT_TESTING","role":"tester","paths":[verification],
                     "change_refs":[],"verification_refs":[],"pre_obligation_refs":["PRE-O-001"]},
                    {"id":"TASK-003","state":"TESTING","role":"tester","paths":[verification],
                     "change_refs":[],"verification_refs":["VP-001"],"pre_obligation_refs":[]}]}))
                ws.write(".agents/plans/b07/verification_plan.md",trace_doc({"verification_plan":{"cases":[
                    {"id":"VP-001","mandatory":True,"requirement_refs":["REQ-001","REQ-002"]}],
                    "verification_mapping":[{"pre_obligation_id":"PRE-O-001",
                        "requirement_or_case_ids":["REQ-001","VP-001"],"expected_result":"fixture"}]}}))
            ws.write(".agents/plans/b07/implementation-report.md", "fixture actual implementation report\n")
        shutil.copytree(REPO_ROOT / DATA_REL, root / DATA_REL, dirs_exist_ok=True)
        (root / GATE).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO_ROOT / GATE, root / GATE)
        if shared_workspace is None:
            subprocess.run(["git", "add", "-f", "--", plan, ".agents/plans"], cwd=root, check=True, capture_output=True)
            subprocess.run(["git", "add", "-A", "--", DATA_REL], cwd=root, check=True, capture_output=True)
            ws.commit("plan fixture")
        if not capture:
            ws.write(".agents/project-knowledge.json", '{"mode":"disabled"}')
        status = {}
        status_preview(root, argparse.Namespace(policy_snapshot=None), status)
        policy = save(folder+"knowledge-policy.json", status["policy_snapshot"])
        artifacts = {"implementation_plan": plan}
        state = {"workflow_id": workflow, "workflow_name": name, "workflow_definition_version": 6,
                 "current_state": "PLAN_REVIEW", "artifacts": artifacts,
                 "approval": {"status": "approved", "knowledge_approval_ref": "fixture-approval",
                              "approved_scope": [source]+staged_sources+knowledge_paths, "approved_verification_scope": [verification]},
                 "execution": {"project_knowledge": fragment(policy)}}
        if lifecycle:
            model_text = (root / ".agents/orchestration" / name / "state-model.md").read_text(encoding="utf-8")
            template = json.loads(re.search(r"## Runtime state template[\s\S]*?```json\n([\s\S]*?)\n```",model_text).group(1))
            template.update(workflow_id=workflow,workflow_definition_version=6,current_state="PLAN_REVIEW",
                            active_agent=model(root,name)[0]["PLAN_REVIEW"][0],status="running")
            template["approval"].update(state["approval"],required=True)
            template["execution"].update(state["execution"])
            template["metadata"]["updated_at"]="2026-10-24T12:00:00+00:00"
            template["artifacts"].update(artifacts)
            for slot in ("spec","tasks","verification_plan"):
                template["artifacts"][slot]=f".agents/plans/b07/{slot}.md"
            template["artifacts"]["implementation_report"]=".agents/plans/b07/implementation-report.md"
            template["artifacts"]["pre_test_execution_plan"]=folder+"pre-plan.json"
            template["artifacts"]["test_execution_plan"]=folder+"test-plan.json"
            template["approval"]["approved_plan_artifacts"] = [
                {"path": template["artifacts"][slot],
                 "sha256": sha256((root / template["artifacts"][slot]).read_bytes())}
                for slot in ("implementation_plan", "spec", "tasks", "verification_plan")
                if (root / template["artifacts"][slot]).is_file()
            ]
            save(folder+"pre-baseline.json",[])
            save(folder+"pre-plan.json",{"verification_plan_ref":template["artifacts"]["verification_plan"],
                "source_snapshot_ref":folder+"pre-baseline.json",
                "obligations":[{"requirement_or_case_ids":["REQ-001","VP-001"],"expected_result":"fixture"}]})
            save(folder+"test-plan.json",{"selected_cases":{"direct":["VP-001"],"impacted_regression":[],"conditional":[]},"unresolved_cases":[],
                "source_change_ref":template["artifacts"]["implementation_report"]})
            if planning_trace:
                pre_plan=json.loads((root/template["artifacts"]["pre_test_execution_plan"]).read_text(encoding="utf-8"))
                pre_plan["obligations"][0]["pre_obligation_id"]="PRE-O-001"
                save(template["artifacts"]["pre_test_execution_plan"],pre_plan)
                final_plan=json.loads((root/template["artifacts"]["test_execution_plan"]).read_text(encoding="utf-8"))
                final_plan["verification_plan_ref"]=template["artifacts"]["verification_plan"]
                save(template["artifacts"]["test_execution_plan"],final_plan)
            state=template
            artifacts=state["artifacts"]
        state_ref = f".agents/orchestration/runtime/{workflow}.json"
        if active_v6:
            self.assertTrue(lifecycle)
            owner="a"*64
            approved=copy.deepcopy(state["approval"])
            planning={"wf_feature_development":"PLANNING","wf_bug_resolving":"FIX_PLANNING","wf_quick_update":"QUICK_PLANNING"}[name]
            if supplied_plan:
                planning={"wf_feature_development":"CODEBASE_EXPLORATION","wf_bug_resolving":"COMPLEXITY_ASSESSMENT"}[name]
            state.update(current_state=planning,active_agent=model(root,name)[0][planning][0])
            state["approval"].update(required=False,status="not_required")
            save(state_ref,state)
            if supplied_plan and name=="wf_bug_resolving":
                updated=copy.deepcopy(state)
                updated["planning"].update(mode="full",complexity="complex",risk_level="high")
                before=save(state_ref,state)
                publish_transition(root,state_ref,before["sha256"],{"candidate":save(folder+"bug-classification.json",updated)},update=True)
                state=json.loads((root/state_ref).read_text(encoding="utf-8"))
                self.assertEqual(state["planning"]["mode"],"full")
        registration=None
        if preparation and active_v6:
            # Use a newly captured scope for the malformed plan so the refusal
            # exercises preparation semantics, not merely a stale plan hash.
            ws.write(plan,plan_text.replace("signature: fixture surface","signature: >-"))
            try:
                malformed_scope=save(folder+"malformed-preparation-scope.json",make_scope_check(
                    root,workflow,plan,policy["sha256"],[source,verification]+knowledge_paths,
                    artifacts,[plan],staging))
                invalid=plan_check(root,state,{"scope_check":malformed_scope})
                self.assertTrue(any(f["code"]=="preparation_declaration_invalid" for f in invalid["findings"]))
                self.assertNotIn("contract",invalid)
            finally:
                ws.write(plan,plan_text)
        if active_v6 and lifecycle:
            # W05d: attempt to smuggle an authoritative read-only plan input
            # into the checked mutable union. This runs at the real scope
            # builder before semantic approval, including B4 registration.
            for protected_slot in ("spec","tasks","verification_plan"):
                protected_path=artifacts[protected_slot]
                with self.subTest(protected_slot=protected_slot),self.assertRaisesRegex(
                        CheckError,"Protected planning artifact is a read-only reference"):
                    make_scope_check(root,workflow,plan,policy["sha256"],
                        [source,verification]+knowledge_paths+[protected_path],
                        artifacts,[plan],staging,registration=registration)
        # Remediation may revise the exact tasks control only if it was
        # already pinned as a planning control at original approval.
        plan_controls=[plan]+([artifacts["tasks"]] if planning_trace and (remediation_units or verification_reapproval) else [])
        scope = save(folder+"scope.json", make_scope_check(root, workflow, plan, policy["sha256"],
                     [source, verification]+staged_sources+knowledge_paths,
                     artifacts, plan_controls, staging,registration=registration))
        semantic = plan_check(root, state, {"scope_check": scope})
        self.assertEqual(semantic["outcome"], semantic_outcome)
        if planning_trace:
            trace=semantic["planning_trace"]
            self.assertEqual(trace["contract"],"knowledge-planning-trace/v1")
            self.assertEqual(set(trace["sources"]),{"spec","implementation_plan","tasks","verification_plan"})
            self.assertTrue(all(not (root/pair["snapshot"]["ref"]).exists() for pair in trace["sources"].values()))
            spec_path=root/artifacts["spec"]
            original_spec=spec_path.read_bytes()
            try:
                spec_path.write_bytes(original_spec.replace(b'"regression_only"',b'"change_required"'))
                refused=plan_check(root,state,{"scope_check":scope})
                self.assertEqual(refused["outcome"],"failed")
                self.assertTrue(any(f["code"]=="planning_trace_invalid" for f in refused["findings"]))
                if not trace_units:
                    # Actual CLI returned-finding path, not just a unit projection.
                    request_ref=save(folder+"w05e-trace-preflight.json",{"scope_check":scope})
                    state_bytes=(root/state_ref).read_bytes()
                    proc=subprocess.run([sys.executable,str(REPO_ROOT/".agents/scripts/knowledge_runtime.py"),
                        "--root",str(root),"--state",state_ref,"--phase","core-request-preflight",
                        "--preflight-operation","activation-plan","--core-request",request_ref["ref"],
                        "--expected-state-sha256",sha256(state_bytes)],cwd=root,capture_output=True,text=True,encoding="utf-8")
                    self.assertEqual(proc.returncode,1,proc.stdout+proc.stderr)
                    refusal=json.loads(proc.stdout)
                    self.assertEqual(refusal["findings"],refused["findings"])
                    self.assertEqual(refusal["operation_outcome"]["action"],"correct_planning_trace")
                    self.assertEqual(refusal["operation_outcome"]["recovery_disposition"],"targeted_correction")
                    info=refusal["diagnostics"][0]
                    self.assertEqual(info["code"],"planning_trace_invalid")
                    self.assertEqual(info["operation"],"activation-plan")
                    self.assertFalse(info["retry_safe"])
                    self.assertFalse(info["transition_authorized"])
                    self.assertFalse(refusal["state_mutated"])
                    self.assertEqual((root/state_ref).read_bytes(),state_bytes)
            finally:
                spec_path.write_bytes(original_spec)
            self.assertEqual(plan_check(root,state,{"scope_check":scope}),semantic)
            if trace_units:
                plan_path=root/plan
                original_plan=plan_path.read_bytes()
                try:
                    plan_path.write_bytes(original_plan.replace(b"change_ids: [CHG-001]",b"change_ids: [CHG-999]"))
                    wrong_scope=save(folder+"wrong-trace-unit-scope.json",make_scope_check(
                        root,workflow,plan,policy["sha256"],[source,verification],artifacts,[plan],staging))
                    wrong=plan_check(root,state,{"scope_check":wrong_scope})
                    self.assertEqual(wrong["outcome"],"failed")
                    self.assertTrue(any(f["code"]=="planning_trace_invalid" for f in wrong["findings"]),wrong)
                finally:
                    plan_path.write_bytes(original_plan)
                self.assertEqual(plan_check(root,state,{"scope_check":scope}),semantic)
        checked = save(folder+"plan-check.json", semantic)
        if active_v6:
            source_state=state["current_state"]
            edge=next(e for e in model(root,name)[1] if e[0]==source_state and e[3]=="PLAN_REVIEW")
            if supplied_plan:
                self.assertEqual(edge[1],"provided_plan_ready")
            decision_value={"contract":"orchestrator-transition-decision/v1","workflow_id":workflow,
                "from_state":source_state,"event":edge[1],"to_state":"PLAN_REVIEW","guard":edge[2],
                "rationale":"fixture reviewed scope and declaration","evidence":[checked]}
            before=save(state_ref,state)
            missing=save(folder+"missing-plan-check.json",decision_value)
            with self.assertRaisesRegex(CheckError,"preapproval plan check"):
                publish_transition(root,state_ref,before["sha256"],{"event":edge[1],"target":"PLAN_REVIEW","decision":missing})
            decision_value["plan_check"]=checked
            from knowledge_transition import build_decision
            fields={key:decision_value[key] for key in ("rationale","evidence","plan_check")}
            self.assertEqual(build_decision(root,state,edge[1],"PLAN_REVIEW",fields),decision_value)
            with self.assertRaisesRegex(CheckError,"preapproval plan check"):
                build_decision(root,state,edge[1],"PLAN_REVIEW",{key:value for key,value in fields.items() if key!="plan_check"})
            decision=save(folder+"plan-review-entry.json",decision_value)
            publish_transition(root,state_ref,before["sha256"],{"event":edge[1],"target":"PLAN_REVIEW","decision":decision})
            state=json.loads((root/state_ref).read_text(encoding="utf-8"))
            updated=copy.deepcopy(state)
            updated["approval"].update(approved,required=True)
            before=save(state_ref,state)
            publish_transition(root,state_ref,before["sha256"],{"candidate":save(folder+"ordinary-approval.json",updated)},update=True)
            state=json.loads((root/state_ref).read_text(encoding="utf-8"))
        baseline = save(folder+"aggregate.json", capture_v2_baseline(root))
        req = {"plan_check": checked, "baseline": baseline}
        if active_v6:
            substitute=save(folder+"substitute-plan-check.json",semantic)
            with self.assertRaisesRegex(CheckError,"exact plan check presented"):
                bind_checked(root,state,{**req,"plan_check":substitute})
        if planning_trace:
            # A different but structurally valid graph cannot reuse review.
            spec_path.write_bytes(original_spec.replace(b'"regression_only"',b'"unchanged"'))
            try:
                with self.assertRaisesRegex(CheckError,"Semantic plan receipt is stale"):
                    bind_checked(root,state,req)
            finally:
                spec_path.write_bytes(original_spec)
        intent = bind_checked(root, state, req)
        self.assertEqual(intent["outcome"], intent_outcome)
        req["intent"] = save(folder+"intent.json", intent["knowledge_intent"])
        state_ref = f".agents/orchestration/runtime/{workflow}.json"
        original = save(state_ref, state)
        result = publish_update(root, state_ref, original["sha256"], "bind", req)
        self.assertFalse(result["transition_authorized"])
        persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
        self.assertEqual(persisted["current_state"], "PLAN_REVIEW")
        self.assertEqual(context(root, persisted)[1], intent["knowledge_intent"])
        if planning_trace:
            for pair in trace["sources"].values():
                self.assertEqual((root/pair["snapshot"]["ref"]).read_bytes(),
                                 (root/pair["original"]["ref"]).read_bytes())
            spec_path.write_bytes(original_spec.replace(b'"regression_only"',b'"unchanged"'))
            try:
                with self.assertRaisesRegex(CheckError,"Live planning trace differs"):
                    context(root,persisted)
            finally:
                spec_path.write_bytes(original_spec)
        stages = [
            ("PREPARE_CODEBASE", "implementer", "implementer.prepare", "codebase_prepared", "preparation_blocked"),
            ("PRE_IMPLEMENT_TESTING", "tester", "tester.pre", "baseline_ready", "pre_testing_blocked"),
            ("IMPLEMENTATION", "implementer", "implementer.change", "fix_ready" if name=="wf_bug_resolving" else "implementation_ready", "compile_failed"),
            ("REMEDIATION", "implementer", "implementer.change", "remediation_ready", "compile_failed"),
            ("TESTING", "tester", "tester.verify", "tests_passed", "testing_blocked"),
            ("CODE_REVIEW", "code_reviewer", "reviewer.review", "review_accepted", "blocked"),
        ]
        if not lifecycle:
            persisted.update(status="running", history=[], metadata={"raw_context": {"agent_outputs": []}})
        if not active_v6:
            persisted["execution"]["review_cycle"] = 1
        previous = "PLAN_REVIEW"
        def advance(event,target,completion=None,advisor_check=None,revision_decision=None,recovery_resolution=None,admission_refusal=None,cancel_confirmation=None,operational_blocker=None,*,probe_stale_aggregate=False):
            nonlocal persisted
            source_state=persisted["current_state"]
            _,edges=model(root,name)
            edge=next(e for e in edges if (e[0],e[1],e[3])==(source_state,event,target))
            # Fixture orchestrator decision, not an authenticated user event.
            decision_value={
                "contract":"orchestrator-transition-decision/v1","workflow_id":workflow,
                "from_state":source_state,"event":event,"to_state":target,"guard":edge[2],
                "rationale":"fixture ordinary evaluation","evidence":[checked],
                "approval_ref":persisted["approval"].get("remediation_approval_ref") if source_state=="REMEDIATION_APPROVAL" else persisted["approval"].get("knowledge_approval_ref")}
            if target=="PLAN_REVIEW":
                decision_value["plan_check"]=checked
            if closure_unindexed=="default" and source_state in ("PREPARE_CODEBASE","PRE_IMPLEMENT_TESTING","IMPLEMENTATION","TESTING","REMEDIATION","CODE_REVIEW") and recovery_resolution is None:
                refs=persisted["execution"]["project_knowledge"]["boundary_history"]
                if refs:
                    selected=json.loads((root/refs[-1]["ref"]).read_text(encoding="utf-8"))
                    if selected.get("result_candidate") or (closure_unindexed=="default" and selected.get("finalization_journal")):
                        decision_value["evidence"].extend(selected[field] for field in ("return","acceptance","diagnostic"))
            if recovery_resolution is not None:
                decision_value["recovery_resolution"]=recovery_resolution
                decision_value["evidence"].append(recovery_resolution)
            if admission_refusal is not None:
                decision_value["admission_refusal"]=admission_refusal
                decision_value["evidence"].append(admission_refusal)
            if operational_blocker is not None:
                decision_value["operational_blocker"]=operational_blocker
                decision_value["evidence"].extend([operational_blocker,
                    json.loads((root/operational_blocker["ref"]).read_bytes())["diagnostic"]])
            if cancel_confirmation is not None:
                decision_value["cancel_confirmation"]=cancel_confirmation
                decision_value["evidence"].append(cancel_confirmation)
            if advisor_check is not None:
                check=save(folder+"advisor-check.json",advisor_check)
                decision_value.update(advisor_check=check,advisor_concern_ids=advisor_check["outstanding"])
                decision_value["evidence"].append(check)
            decision=revision_decision or save(folder+f"decision-{len(persisted['history'])+1}.json",decision_value)
            request={"event":event,"target":target,"decision":decision}
            if completion is not None:
                request["completion"]=completion
            before=save(state_ref,persisted)
            if active_v6 and event=="approved" and source_state in ("PLAN_REVIEW","REMEDIATION_APPROVAL"):
                from knowledge_transition import build_decision
                fields={key:decision_value[key] for key in ("rationale","evidence","approval_ref")}
                self.assertEqual(build_decision(root,persisted,event,target,fields),decision_value)
                for value in (checked,None):
                    with self.assertRaisesRegex(CheckError,"permitted only on entry"):
                        build_decision(root,persisted,event,target,{**fields,"plan_check":value})
                    bad=save(folder+"extra-plan-check.json",{**decision_value,"plan_check":value})
                    with self.assertRaisesRegex(CheckError,"permitted only on entry"):
                        publish_transition(root,state_ref,before["sha256"],{**request,"decision":bad})
                    self.assertEqual(sha256((root/state_ref).read_bytes()),before["sha256"])
            if active_v6 and target=="COMPLETED":
                misplaced=save(folder+"misplaced-completion.json",{**decision_value,"completion":completion})
                with self.assertRaisesRegex(CheckError,"belongs to the transition request"):
                    publish_transition(root,state_ref,before["sha256"],{**request,"decision":misplaced})
                self.assertEqual(sha256((root/state_ref).read_bytes()),before["sha256"])
                bad={key:value for key,value in request.items() if key!="completion"}
                with self.assertRaises(CheckError) as caught:
                    publish_transition(root,state_ref,before["sha256"],bad)
                self.assertEqual(caught.exception.code,"request_field_required")
                self.assertEqual(caught.exception.path,"$.completion")
                self.assertEqual(sha256((root/state_ref).read_bytes()),before["sha256"])
            if (full_matrix or logical_staging=="same_side") and source_state=="IMPLEMENTATION" and event=="implementation_ready":
                if probe_stale_aggregate:
                    self.assertEqual(logical_staging,"same_side")
                    # CR-CAND-01 / RT-32: inject drift only after the
                    # actual aggregate gate and candidate state staging.
                    # The real publisher must refuse without committing
                    # state or history; then the normal lost-ack test runs.
                    from knowledge_transition import _temporary as stage_transition
                    accepted_path=root/expanded_source
                    original_source=accepted_path.read_bytes()
                    original_state=(root/state_ref).read_bytes()
                    self.assertEqual(sha256(original_state),before["sha256"])
                    injected=[]
                    def drift_after_stage(parent,raw):
                        staged=stage_transition(parent,raw)
                        accepted_path.write_bytes(original_source+b"# RT32 injected stale unit\n")
                        injected.append(True)
                        return staged
                    refusal=None
                    try:
                        with patch("knowledge_transition._temporary",side_effect=drift_after_stage):
                            try:
                                publish_transition(root,state_ref,before["sha256"],request)
                            except CheckError as error:
                                refusal=error
                        self.assertEqual(injected,[True],str(refusal))
                        observed_state=(root/state_ref).read_bytes()
                        observed=json.loads(observed_state)
                        self.assertTrue(observed_state==original_state,
                            f"CR-CAND-01: state changed to {observed['current_state']}; "
                            f"history delta={len(observed['history'])-len(persisted['history'])}")
                        self.assertIsNotNone(refusal,"CR-CAND-01: missing stale evidence refusal")
                        self.assertRegex(str(refusal),"Accepted execution unit evidence is stale")
                    finally:
                        accepted_path.write_bytes(original_source)
                # RT-32: successful stage CAS with lost acknowledgement.
                # Reload and inspect the persisted transition; do not rebase
                # and publish a second event.
                with patch("knowledge_transition._sync_dir",side_effect=OSError("stage post-CAS fault")):
                    with self.assertRaisesRegex(OSError,"stage post-CAS fault"):
                        publish_transition(root,state_ref,before["sha256"],request)
                observed=(root/state_ref).read_bytes()
                published=json.loads(observed)
                self.assertEqual(published["current_state"],target)
                self.assertEqual(len(published["history"]),len(persisted["history"])+1)
                self.assertEqual(published["history"][-1]["ordinary_decision"],request["decision"])
                for digest in (before["sha256"],sha256(observed)):
                    with self.assertRaises(CheckError):
                        publish_transition(root,state_ref,digest,request)
                    self.assertEqual((root/state_ref).read_bytes(),observed)
                persisted=published
                return
            else:
                result=publish_transition(root,state_ref,before["sha256"],request)
            self.assertEqual(result["publication_status"],"committed")
            self.assertEqual(result["state_sha256"],sha256((root/state_ref).read_bytes()))
            self.assertFalse(result["transition_authorized"])
            persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
            self.assertEqual(persisted["current_state"],target)
        def rebind(*, expanded=False):
            nonlocal persisted, req, checked, intent
            previous=req["intent"]
            migration_step=len(persisted["execution"]["project_knowledge"]["intent_provenance"])
            pre_migrating=bool(capture_pre_revision and not expanded)
            suffix="-"+str(migration_step) if capture_pre_revision else ""
            prior_check=req["plan_check"]
            paths=[source,verification]+staged_sources+knowledge_paths+([remediation_source] if expanded else [])
            registration=None
            revised_text=plan_text+"\n# Revised fixture plan\n"
            if pre_migrating:
                revised_text=revised_text.replace("change_ids: [CHG-001]",
                                                  f"change_ids: [CHG-{100-migration_step:03d}]")
            elif capture_pre_revision and expanded:
                revised_text=(root/plan).read_text(encoding="utf-8")+"\n# Settled remediation revision\n"
            elif unit_revision:
                revised_text=revised_text.replace("unit_id: TASK-001",
                    "unit_id: UNIT-002" if planning_trace else "unit_id: TASK-002")
            if expanded and capture=="no-capture":
                revised_text=revised_text.replace(f"paths: [{source}, {verification}]",
                    f"paths: [{source}, {verification}, {expanded_source}]")
            if expanded and planning_trace:
                self.assertTrue(remediation_units)
                # Preserve the existing trace, adding a new CHG and TASK
                # for the newly approved remediation-only path.
                old_change={"id":"CHG-001","action":"modify","requirement_refs":["REQ-001"],"paths":[source]}
                new_change={"id":"CHG-002","action":"modify","requirement_refs":["REQ-001"],"paths":[expanded_source]}
                original_trace=trace_doc({"change_map":[old_change]})
                self.assertIn(original_trace,revised_text)
                revised_text=revised_text.replace(original_trace,trace_doc({"change_map":[old_change,new_change]}))
                task_ref=persisted["artifacts"]["tasks"]
                original_tasks=(root/task_ref).read_bytes()
                from knowledge_plan_trace import declaration
                task_data=declaration(original_tasks,"tasks")
                task_data["tasks"].append({"id":"TASK-004","state":"REMEDIATION","role":"implementer",
                    "paths":[expanded_source],"change_refs":["CHG-002"],"verification_refs":[],"pre_obligation_refs":[]})
                ws.write(task_ref,trace_doc({"tasks":task_data["tasks"]}))
            ws.write(plan,revised_text)
            revision_request={}
            revised_controls=list(plan_controls)
            if verification_reapproval:
                import difflib
                import stat
                from knowledge_plan_trace import declaration
                from knowledge_core import pointer as revision_pointer
                vp=persisted["artifacts"]["verification_plan"]
                prior=revision_pointer(root,workflow,req["plan_check"])
                original=prior["verification_revision_identity"]
                old_raw=(root/vp).read_bytes()
                old_vp=declaration(old_raw,"verification_plan")["verification_plan"]
                new_vp=copy.deepcopy(old_vp)
                new_vp["cases"].append({"id":"VP-002","mandatory":False,"requirement_refs":["REQ-002"]})
                new_raw=trace_doc({"verification_plan":new_vp}).encode("utf-8")
                (root/vp).write_bytes(new_raw)
                # Extend the accountable POST task, never alter the protected
                # PRE observation/case or its approved mapping.
                task_path=persisted["artifacts"]["tasks"]
                task_data=declaration((root/task_path).read_bytes(),"tasks")
                next(row for row in task_data["tasks"] if row["id"]=="TASK-003")["verification_refs"].append("VP-002")
                ws.write(task_path,trace_doc({"tasks":task_data["tasks"]}))
                def projection_ref(label,raw,graph):
                    return save(folder+label+".json",{"source":{"path":vp,"sha256":sha256(raw)},
                        "verification_plan":graph})
                proposed_ref=folder+"vp-revision-proposed.bin"
                (root/proposed_ref).write_bytes(new_raw)
                diff="".join(difflib.unified_diff(old_raw.decode("utf-8-sig").splitlines(keepends=True),
                    new_raw.decode("utf-8-sig").splitlines(keepends=True),fromfile=vp+" (before)",tofile=vp+" (after)"))
                proposal={"contract":"knowledge-verification-revision/v1","workflow_id":workflow,
                    "prior_intent":previous,"prior_plan_check":req["plan_check"],"path":vp,
                    "original":original["snapshot"],"proposed":{"ref":proposed_ref,"sha256":sha256(new_raw)},
                    "mode":stat.S_IMODE((root/vp).stat().st_mode),"diff_digest":sha256(diff.encode("utf-8")),
                    "before_projection":projection_ref("vp-revision-before",old_raw,old_vp),
                    "after_projection":projection_ref("vp-revision-after",new_raw,new_vp)}
                draft=save(folder+"vp-revision-draft.json",{**proposal,"approval":None})
                before=(root/state_ref).read_bytes()
                preview=plan_check(root,persisted,{"scope_check":prior["scope_check"],"verification_revision":draft})
                self.assertEqual(preview["outcome"],"verification_revision_approval_required")
                self.assertEqual(preview["verification_revision"]["added"],["VP-002"])
                self.assertFalse(preview["transition_authorized"])
                self.assertEqual((root/state_ref).read_bytes(),before)
                def approve_revision(label,value):
                    approval=save(folder+label+"-approval.json",{
                        "contract":"knowledge-verification-revision-approval/v1",
                        "confirmed":True,"approval_ref":"user-approval:fixture-"+label,"proposal":value})
                    return save(folder+label+".json",{**value,"approval":approval})
                approved_revision=approve_revision("vp-revision",proposal)
                forged=copy.deepcopy(new_vp)
                forged["cases"][0]["mandatory"]=False
                forged_revision=approve_revision("vp-forged-projection",{**proposal,
                    "after_projection":projection_ref("vp-forged-after",new_raw,forged)})
                revised_controls.append(vp)
                with self.assertRaisesRegex(CheckError,"projection differs from authoritative versioned verification rows"):
                    make_scope_check(root,workflow,plan,policy["sha256"],paths,persisted["artifacts"],
                        revised_controls,None,verification_revision=forged_revision,revision_state=persisted)
                self.assertEqual((root/state_ref).read_bytes(),before)
                revision_request={"verification_revision":approved_revision}
            scope=save(folder+"revised-scope"+suffix+".json",make_scope_check(root,workflow,plan,policy["sha256"],
                paths,persisted["artifacts"],revised_controls,staging if pre_migrating else None,registration=registration,
                verification_revision=revision_request.get("verification_revision"),revision_state=persisted))
            semantic=plan_check(root,persisted,{"scope_check":scope,**revision_request})
            self.assertEqual(semantic["outcome"],semantic_outcome,semantic)
            if verification_reapproval:
                self.assertEqual(semantic["verification_revision"]["added"],["VP-002"])
                self.assertEqual(semantic["verification_revision"]["removed"],[])
                self.assertEqual(semantic["verification_revision"]["changed"],[])
                self.assertEqual(semantic["verification_revision"]["evidence"],approved_revision)
            if expanded and (remediation_units or capture_post_revision):
                from knowledge_execution_units import POST_UNIT_REVISION_CONTRACT
                proof=semantic["unit_revision"]
                self.assertEqual(proof["contract"],POST_UNIT_REVISION_CONTRACT)
                self.assertEqual(proof["previous_intent"],previous)
                self.assertEqual(proof["projection_digest"],proof["prior_projection_digest"])
                self.assertEqual(set(proof["aggregate"]["unit_receipts"]),
                                 ({"TASK-001","TASK-002","TASK-003"} if logical_staging=="skip_frontier"
                                  else {"TASK-001","TASK-002"}) if capture_post_revision else {"TASK-001"})
                if capture_post_revision:
                    self.assertEqual(proof["settled_capture"]["fulfilled_docs"],[doc])
                    self.assertTrue(proof["aggregate"]["knowledge_writer_receipt"])
                original=(root/plan).read_bytes()
                before=(root/state_ref).read_bytes()
                try:
                    first_change=(f"CHG-{101-migration_step:03d}" if capture_pre_revision else "CHG-001")
                    changed=original.replace(f"change_ids: [{first_change}]".encode(),b"change_ids: [CHG-097]")
                    self.assertNotEqual(changed,original)
                    (root/plan).write_bytes(changed)
                    wrong_scope=save(folder+"wrong-remediation-unit-scope.json",make_scope_check(
                        root,workflow,plan,policy["sha256"],paths,persisted["artifacts"],plan_controls,None))
                    wrong=plan_check(root,persisted,{"scope_check":wrong_scope})
                    self.assertEqual(wrong["outcome"],"failed",wrong)
                    self.assertIn("execution_unit_revision_unsupported",[f["code"] for f in wrong["findings"]])
                    self.assertEqual((root/state_ref).read_bytes(),before)
                finally:
                    (root/plan).write_bytes(original)
                self.assertEqual(plan_check(root,persisted,{"scope_check":scope}),semantic)
                if planning_trace:
                    # A structurally valid trace that rewrites the old CHG
                    # action under the new approval must still refuse.
                    try:
                        changed=original.replace(b'"action": "modify"',b'"action": "create"',1)
                        self.assertNotEqual(changed,original)
                        (root/plan).write_bytes(changed)
                        changed_scope=save(folder+"rewritten-completed-trace-scope.json",make_scope_check(
                            root,workflow,plan,policy["sha256"],paths,persisted["artifacts"],plan_controls,None))
                        refused=plan_check(root,persisted,{"scope_check":changed_scope})
                        self.assertEqual(refused["outcome"],"failed",refused)
                        self.assertTrue(any(f["code"]=="planning_trace_invalid" and
                            "cannot rewrite completed trace ownership" in f["detail"] for f in refused["findings"]),refused)
                        self.assertEqual((root/state_ref).read_bytes(),before)
                    finally:
                        (root/plan).write_bytes(original)
                    self.assertEqual(plan_check(root,persisted,{"scope_check":scope}),semantic)
                from knowledge_core import closed, pointer
                from knowledge_execution_units import post_unit_revision
                k=persisted["execution"]["project_knowledge"]
                prior_plan_ref=k["plan_check"]
                prior_intent=pointer(root,workflow,previous)
                prior_plan=pointer(root,workflow,prior_plan_ref)
                revised_scope=pointer(root,workflow,scope)
                records=closed(root,workflow,k)
                def retained_revision():
                    return post_unit_revision(root,persisted,previous,prior_plan_ref,
                        prior_intent,prior_plan,semantic,revised_scope,records,
                        entry=len(persisted["history"]))
                self.assertEqual(retained_revision(),proof)
                source_path=root/source
                original_source=source_path.read_bytes()
                try:
                    source_path.write_bytes(original_source+b"\n# stale unit bytes\n")
                    # The aggregate binder refuses the unreconciled delta
                    # before the unit-specific freshness check is reached.
                    with self.assertRaises(CheckError) as caught:
                        plan_check(root,persisted,{"scope_check":scope})
                    self.assertEqual(caught.exception.code,"revision_unreconciled_delta")
                    # Independently verify the narrower retained-unit guard,
                    # without disabling or mocking the earlier binder.
                    with self.assertRaisesRegex(CheckError,"snapshot is stale"):
                        retained_revision()
                    self.assertEqual((root/state_ref).read_bytes(),before)
                finally:
                    source_path.write_bytes(original_source)
                self.assertEqual(retained_revision(),proof)
                self.assertEqual(plan_check(root,persisted,{"scope_check":scope}),semantic)
            checked=save(folder+"revised-plan-check"+suffix+".json",semantic)
            req={"plan_check":checked,"baseline":baseline}
            if expanded and active_v6:
                approved=copy.deepcopy(persisted)
                approved["approval"].update(remediation_status="approved",requested_remediation_scope=[remediation_source],
                    approved_remediation_scope=[remediation_source],remediation_approval_ref="fixture-remediation-approval",
                    knowledge_approval_ref="fixture-remediation-approval")
                with self.assertRaisesRegex(CheckError,"previously presented plan check"):
                    ordinary_update(approved,"missing-remediation-plan-check")
                simultaneous=copy.deepcopy(approved)
                simultaneous["approval"]["remediation_plan_check"]=checked
                with self.assertRaisesRegex(CheckError,"while approval is pending"):
                    ordinary_update(simultaneous,"simultaneous-remediation-approval")
                presented=copy.deepcopy(persisted)
                presented["approval"]["requested_remediation_scope"]=[remediation_source]
                presented["approval"]["remediation_plan_check"]=checked
                ordinary_update(presented,"presented-remediation-plan")
                approved["approval"]["remediation_plan_check"]=checked
                ordinary_update(approved,"checked-remediation-approval")
                substitute=save(folder+"substitute-remediation-check.json",semantic)
                with self.assertRaisesRegex(CheckError,"exact presented plan check"):
                    bind_checked(root,persisted,{**req,"plan_check":substitute})
            if unit_revision and not expanded:
                self.assertIn("unit_revision",semantic)
                proof=semantic["unit_revision"]
                self.assertEqual(proof["previous_intent"],previous)
                self.assertNotEqual(proof["prior_projection_digest"],proof["projection_digest"])
                if pre_migrating:
                    anchor=proof["logical_debt_migration"]
                    self.assertTrue(anchor["pending"])
                    self.assertEqual(anchor["fulfilled_docs"],[])
                    if migration_step>1:
                        old_proof=json.loads((root/prior_check["ref"]).read_bytes())["unit_revision"]
                        self.assertEqual(proof["previous_migration_digest"],canonical_digest(old_proof))
                        self.assertGreater(proof["closed_count"],old_proof["closed_count"])
                    else:
                        self.assertNotIn("previous_migration_digest",proof)
                advance("plan_ready","PLAN_REVIEW")
                stale_approval=copy.deepcopy(persisted)
                stale_approval["approval"].update(status="approved",required=True,
                    knowledge_approval_ref=json.loads((root/previous["ref"]).read_bytes())["approval_ref"])
                with self.assertRaisesRegex(CheckError,"new explicit approval"):
                    bind_checked(root,stale_approval,req)
                approved=copy.deepcopy(persisted)
                approved["approval"].update(status="approved",required=True,
                    knowledge_approval_ref="fixture-unit-reapproval"+suffix)
                ordinary_update(approved,"unit-reapproval"+suffix)
            if not expanded and not unit_revision:
                # Without an exact ordinary revision decision, both legacy
                # and traced plans must reject reuse of the prior approval.
                # The trace guard runs before the legacy binder.
                before=(root/state_ref).read_bytes()
                if planning_trace:
                    with self.assertRaisesRegex(CheckError,"Same approval cannot change approved planning trace") as denied:
                        bind_checked(root,persisted,req)
                    self.assertEqual(denied.exception.code,"planning_trace_invalid")
                else:
                    with self.assertRaisesRegex(CheckError,"requires new explicit approval"):
                        bind_checked(root,persisted,req)
                self.assertEqual((root/state_ref).read_bytes(),before)
                edge=next(e for e in model(root,name)[1] if
                          (e[0],e[1],e[3])==(persisted["current_state"],"plan_revision_ready","PRE_IMPLEMENT_TESTING"))
                revision_value={"contract":"orchestrator-transition-decision/v1","workflow_id":workflow,
                    "from_state":persisted["current_state"],"event":"plan_revision_ready",
                    "to_state":"PRE_IMPLEMENT_TESTING","guard":edge[2],"entry_sequence":len(persisted["history"]),
                    "approval_ref":persisted["approval"]["knowledge_approval_ref"],
                    "rationale":"fixture same approved behavior, public contract and scope; no preparation",
                    "evidence":[previous,checked,persisted["execution"]["project_knowledge"]["boundary_history"][-1],
                                persisted["history"][-1]["ordinary_decision"]]}
                stale=save(folder+"stale-revision-decision.json",{**revision_value,"entry_sequence":0})
                with self.assertRaisesRegex(CheckError,"exact ordinary revision decision"):
                    bind_checked(root,persisted,{**req,"revision_decision":stale})
                req["revision_decision"]=save(folder+"direct-revision-decision.json",revision_value)
                if planning_trace:
                    # A valid alternate normalized change graph within the same
                    # writable paths still needs a new ordinary approval.
                    original=(root/plan).read_bytes()
                    before=(root/state_ref).read_bytes()
                    try:
                        changed=original.replace(b'"action": "modify"',b'"action": "create"')
                        self.assertNotEqual(changed,original)
                        (root/plan).write_bytes(changed)
                        alternate_scope=save(folder+"alternate-trace-scope.json",make_scope_check(
                            root,workflow,plan,policy["sha256"],paths,persisted["artifacts"],[plan],None))
                        alternate=plan_check(root,persisted,{"scope_check":alternate_scope})
                        self.assertEqual(alternate["outcome"],"not_enabled",alternate)
                        self.assertNotEqual(alternate["planning_trace"]["graph_digest"],
                                            semantic["planning_trace"]["graph_digest"])
                        alternate_check=save(folder+"alternate-trace-check.json",alternate)
                        alternate_decision=save(folder+"alternate-trace-decision.json",
                            {**revision_value,"evidence":[alternate_check if ref==checked else ref
                                                       for ref in revision_value["evidence"]]})
                        with self.assertRaisesRegex(CheckError,"Same approval cannot change approved planning trace") as denied:
                            bind_checked(root,persisted,{**req,"plan_check":alternate_check,
                                                       "revision_decision":alternate_decision})
                        self.assertEqual(denied.exception.code,"planning_trace_invalid")
                        self.assertEqual((root/state_ref).read_bytes(),before)
                    finally:
                        (root/plan).write_bytes(original)
                    self.assertEqual(plan_check(root,persisted,{"scope_check":scope}),semantic)
            if planning_trace:
                if expanded or verification_reapproval:
                    self.assertNotEqual(semantic["planning_trace"]["graph_digest"],trace["graph_digest"])
                    self.assertNotEqual(semantic["planning_trace"]["sources"]["tasks"]["snapshot"],
                                        trace["sources"]["tasks"]["snapshot"])
                else:
                    self.assertEqual(semantic["planning_trace"]["graph_digest"],trace["graph_digest"])
                self.assertNotEqual(semantic["planning_trace"]["sources"]["implementation_plan"]["snapshot"],
                                    trace["sources"]["implementation_plan"]["snapshot"])
            intent=bind_checked(root,persisted,req)
            self.assertEqual(intent["outcome"],intent_outcome)
            self.assertEqual(intent["knowledge_intent"]["previous_intent_digest"],previous["sha256"])
            req["intent"]=save(folder+"revised-intent"+suffix+".json",intent["knowledge_intent"])
            before=save(state_ref,persisted)
            publish_update(root,state_ref,before["sha256"],"bind",req)
            persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
            self.assertEqual(context(root,persisted)[1],intent["knowledge_intent"])
            if pre_migrating:
                self.assertEqual(intent["knowledge_intent"]["staging_schedule"],
                                 json.loads((root/staging).read_bytes()))
                self.assertEqual(intent["knowledge_intent"]["previous_result_digest"],proof["previous_result"]["sha256"])
                from knowledge_staging_schedule import logical_migration,validate_migration,verify_migration_preflight
                anchor=validate_migration(intent["knowledge_intent"],intent["knowledge_intent"]["staging_schedule"],
                                          logical_migration(semantic))
                from knowledge_core import reconcile
                k=persisted["execution"]["project_knowledge"]
                observed=reconcile(root,workflow,k,intent["knowledge_intent"],"preflight",state=persisted)
                verify_migration_preflight(anchor,observed)
                with self.assertRaises(CheckError):
                    verify_migration_preflight(anchor,{**observed,"pending":[]})
                forged=copy.deepcopy(semantic["unit_revision"])
                forged["previous_result"]["sha256"]="0"*64
                with self.assertRaises(CheckError):
                    validate_migration(intent["knowledge_intent"],intent["knowledge_intent"]["staging_schedule"],forged)
                from knowledge_staging_schedule import verify_migration_baseline
                from check_knowledge_targets import scope_matches_intent
                controls=scope_matches_intent(root,intent["knowledge_intent"],current=True)["controls"]
                current=capture_v2_baseline(root,controls=controls)
                verify_migration_baseline(anchor,observed,current,intent["knowledge_intent"])
                with self.assertRaises(CheckError):
                    verify_migration_baseline({**anchor,"snapshot_digest":"0"*64},observed,current,intent["knowledge_intent"])
            if expanded and (remediation_units or capture_post_revision):
                self.assertEqual(intent["knowledge_intent"]["baseline_digest"],baseline["sha256"])
                self.assertEqual(intent["knowledge_intent"]["previous_result_digest"],proof["previous_result"]["sha256"])
                if capture_post_revision:
                    self.assertIsNone(intent["knowledge_intent"]["staging_schedule"])
                    self.assertEqual(intent["knowledge_intent"]["fulfilled_docs"],[doc])
                    self.assertEqual(intent["knowledge_intent"]["declaration"],prior_intent["declaration"])
                    from knowledge_execution_units import verify_post_unit_intent
                    forged=copy.deepcopy(intent["knowledge_intent"])
                    forged["fulfilled_docs"]=[]
                    with self.assertRaisesRegex(CheckError,"preserve fulfilled obligations"):
                        verify_post_unit_intent(prior_intent,forged,semantic)

        def ordinary_update(candidate,label):
            nonlocal persisted
            before=save(state_ref,persisted)
            publish_transition(root,state_ref,before["sha256"],{"candidate":save(folder+label+".json",candidate)},update=True)
            persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))

        def stage_tool(action, *args, expected=0):
            code, stdout, stderr = run_tester_stage([
                action, "--root", str(root), "--workflow-id", workflow,
                *(() if active_v6 else ("--candidate-v6",)), *args])
            self.assertEqual(code, expected, stdout + stderr)
            return json.loads(stdout)

        if lifecycle:
            rem_stage=next(stage for stage in stages if stage[0]=="REMEDIATION")
            test_stage=next(stage for stage in stages if stage[0]=="TESTING")
            review_stage=next(stage for stage in stages if stage[0]=="CODE_REVIEW")
            stages=[stage for stage in stages if stage[0]!="REMEDIATION" and (preparation or stage[0]!="PREPARE_CODEBASE")]
            if remediation:
                if not advisor_only:
                    stages[-1]=("CODE_REVIEW","code_reviewer","reviewer.review","findings_found","blocked")
                stages+=([rem_stage] if remediation=="production" else [])+[test_stage,review_stage]
            if resume:
                idx=next(n for n,stage in enumerate(stages) if stage[0]=="IMPLEMENTATION")
                stages.insert(idx,("IMPLEMENTATION","implementer","implementer.change","blocked","compile_failed"))
            if revision:
                idx=next(n for n,stage in enumerate(stages) if stage[0]=="PRE_IMPLEMENT_TESTING")
                stages[idx:idx]=[("PRE_IMPLEMENT_TESTING","tester","tester.pre",
                    "spec_or_scope_change_required","pre_testing_blocked")] * (int(capture_pre_revision) or 1)
            before=save(state_ref,persisted)
            invalid=copy.deepcopy(persisted)
            invalid["current_state"]="IMPLEMENTATION"
            req_update={"candidate":save(folder+"invalid-update.json",invalid)}
            with self.assertRaisesRegex(CheckError,"cannot change"):
                publish_transition(root,state_ref,before["sha256"],req_update,update=True)
            self.assertEqual((root/state_ref).read_bytes(),canonical_bytes(persisted))
            for key in ("cycle","max_cycles"):
                invalid=copy.deepcopy(persisted)
                invalid["testing"][key]+=1
                with self.assertRaisesRegex(CheckError,"testing cycle or budget"):
                    publish_transition(root,state_ref,before["sha256"],{"candidate":save(folder+"invalid-budget-"+key+".json",invalid)},update=True)
            ordinary=copy.deepcopy(persisted)
            ordinary["metadata"]["additional_context"]["notes"].append("fixture ordinary update")
            req_update={"candidate":save(folder+"ordinary-update.json",ordinary)}
            result=publish_transition(root,state_ref,before["sha256"],req_update,update=True)
            self.assertEqual(result["outcome"],"ordinary_updated")
            persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
            advance("approved","PREPARE_CODEBASE" if preparation else "PRE_IMPLEMENT_TESTING")
        visits={}
        first_post=None
        explicit_pre=None
        explicit_final=None
        for stage, agent, variant, passed_event, failed_event in stages:
            visits[stage]=visits.get(stage,0)+1
            with self.subTest(stage=stage):
                if lifecycle and active_v6:
                    pending = subprocess.run(
                        ["git", "status", "--porcelain"], cwd=root, check=True,
                        capture_output=True, text=True).stdout.strip()
                    if pending:
                        ws.commit("fixture baseline before " + stage)
                review = agent == "code_reviewer"
                if not lifecycle:
                    persisted.update(current_state=stage, active_agent=agent)
                    persisted["history"].append({"sequence": len(persisted["history"])+1,
                                                 "from_state": previous, "to_state": stage})
                    previous = stage
                else:
                    self.assertEqual(persisted["current_state"],stage)
                if blocker_preflight and stage == "TESTING":
                    self.assertIsNone(persisted["execution"].get("blocker"))
                    original = (root / state_ref).read_bytes()
                    try:
                        advance("testing_blocked", "BLOCKED")
                    except CheckError as error:
                        return str(error), original, (root / state_ref).read_bytes()
                    self.fail("testing_blocked published without a blocker")
                attempts=(1,2) if full_matrix else ((2,) if lifecycle and resume and stage=="IMPLEMENTATION" and visits[stage]==2 else ((1,) if lifecycle else (1,2)))
                if logical_staging and stage=="IMPLEMENTATION":
                    attempts=((0,-1,-2,1,2,3,5,6) if logical_staging=="same_side" else
                              (0,1,2,3,4) if logical_staging in ("post_shared","skip_frontier") else (0,1,2))
                for attempt in attempts:
                    early_unit=logical_staging and stage=="IMPLEMENTATION" and attempt==0
                    early_peer=logical_staging=="same_side" and stage=="IMPLEMENTATION" and attempt in (-1,-2)
                    later_first=logical_staging=="same_side" and stage=="IMPLEMENTATION" and attempt==3
                    later_peer=logical_staging=="same_side" and stage=="IMPLEMENTATION" and attempt in (5,6)
                    post_unit=stage=="IMPLEMENTATION" and (later_first or later_peer or
                        logical_staging in ("post_shared","skip_frontier") and attempt in (3,4))
                    if early_unit or later_first:
                        attempt=1
                    elif early_peer:
                        attempt=-attempt
                    elif later_peer:
                        attempt-=4
                    elif post_unit:
                        attempt-=2
                    success = early_unit or later_first or ((attempt == 2) if full_matrix or (logical_staging and stage=="IMPLEMENTATION") else (lifecycle or attempt == 2))
                    unit_prefix=("early-" if early_unit else "early-peer-" if early_peer else
                                 "later-first-" if later_first else "post-" if post_unit else "")
                    did = f"{stage.lower()}-{visits[stage]}-{unit_prefix}{attempt}"
                    prefix = folder+did+"-"
                    event = passed_event if success else failed_event
                    if ((publisher_s2 == "failure" and stage == "IMPLEMENTATION")
                            or (publisher_s2 == "review_failure" and stage == "TESTING")):
                        success, event = False, failed_event
                    if lifecycle and event in ("blocked","spec_or_scope_change_required"):
                        success=False
                    dispatch = build_dispatch(workflow_id=workflow, dispatch_id=did, current_state=stage,
                        agent=agent, variant=variant,
                        allowed_events=[passed_event, failed_event],
                        mutation_boundary={"ownership": "review_reports" if review else "test_only" if agent == "tester" else "approved_production",
                            "write_intent": "none" if review else "test_artifacts" if agent == "tester" else "production",
                            "baseline_required": not review})
                    dispatch["agent_config"]["repository_root"] = str(root)
                    if logical_staging and stage=="IMPLEMENTATION":
                        dispatch["execution_unit_id"]=("TASK-001" if early_unit else "TASK-003" if early_peer else
                            "TASK-004" if later_first else "TASK-005" if later_peer else "TASK-003" if post_unit else "TASK-002")
                    if unit_revision and not capture_pre_revision and stage=="IMPLEMENTATION":
                        dispatch["execution_unit_id"]="UNIT-002" if planning_trace else "TASK-002"
                    if (trace_units or remediation_units) and stage=="IMPLEMENTATION":
                        dispatch["execution_unit_id"]="TASK-001"
                    dispatch_ref = save(prefix+"dispatch.json", dispatch)
                    request = {"dispatch": dispatch_ref}
                    if not review:
                        request["allowed_paths"] = [verification if agent == "tester" else (
                            remediation_source if expand_scope and stage=="REMEDIATION" else source)]
                        if logical_staging and stage=="IMPLEMENTATION" and not (early_unit or early_peer):
                            request["allowed_paths"]=[later_source if later_first or later_peer else
                                 source if logical_staging=="skip_frontier" and post_unit else expanded_source]+([source] if logical_staging=="shared" else [])
                        if capture=="greenfield" and stage=="IMPLEMENTATION" and not (early_unit or early_peer or post_unit):
                            request["allowed_paths"]+=knowledge_paths
                            # Real prepare uses actual pending registry/doc debt.
                            # Keep the same dispatch identity and omit one path.
                            if visits[stage]==1:
                                before=(root/state_ref).read_bytes()
                                denied={**request,"allowed_paths":request["allowed_paths"][:-1]}
                                with self.assertRaises(CheckError) as failure:
                                    prepare(root,persisted,denied)
                                self.assertEqual(failure.exception.code,"execution_unit_projection_invalid" if logical_staging else "pending_writer_scope_incomplete")
                                if not logical_staging:
                                    self.assertIn(knowledge_paths[-1],str(failure.exception))
                                self.assertEqual((root/state_ref).read_bytes(),before)
                    token=did
                    if agent == "tester":
                        if lifecycle:
                            save(state_ref,persisted)
                            extra=["--testing-source-state",persisted["testing"]["source_state"],"--report",persisted["artifacts"]["implementation_report"]] if stage=="TESTING" else []
                            if planning_trace:
                                slot="pre_test_execution_plan" if stage=="PRE_IMPLEMENT_TESTING" else "test_execution_plan"
                                path=root/persisted["artifacts"][slot]
                                original_plan=path.read_bytes()
                                bad_plan=json.loads(original_plan)
                                if stage=="PRE_IMPLEMENT_TESTING":
                                    bad_plan["obligations"][0]["expected_result"]="unapproved expectation"
                                    reason="omits or changes approved obligations"
                                else:
                                    bad_plan["selected_cases"]["direct"]=[]
                                    reason="omits mandatory verification"
                                before_open=(root/state_ref).read_bytes()
                                try:
                                    path.write_bytes(canonical_bytes(bad_plan))
                                    if stage=="TESTING":
                                        # Existing dispatch-envelope membership guard runs
                                        # before the core trace guard. Exercise that refusal
                                        # separately, then leave the VP ID in the excluded
                                        # list to reach the actual mandatory-selection guard.
                                        denied=stage_tool("open","--case-id","VP-001","--requirement-id","REQ-001",*extra,expected=1)
                                        self.assertFalse(denied["dispatch_authorized"],denied)
                                        self.assertIsNone(denied["cycle_token"])
                                        self.assertTrue(any("case ID VP-001: not present in test_execution_plan" in e
                                                            for e in denied["errors"]),denied)
                                        self.assertEqual((root/state_ref).read_bytes(),before_open)
                                        bad_plan["excluded_cases"]=[{"case_id":"VP-001","reason":"fixture impact exclusion"}]
                                        path.write_bytes(canonical_bytes(bad_plan))
                                    from knowledge_stage_evidence import tester_inputs
                                    with self.assertRaisesRegex(CheckError,reason):
                                        tester_inputs(root,persisted)
                                    denied=stage_tool("open","--case-id","VP-001","--requirement-id","REQ-001",*extra,expected=1)
                                    self.assertFalse(denied["dispatch_authorized"],denied)
                                    self.assertIsNone(denied["cycle_token"])
                                    self.assertTrue(any(reason in e for e in denied["errors"]),denied)
                                    info=denied["validation_diagnostic"]
                                    self.assertEqual(info["code"],"planning_trace_invalid")
                                    self.assertEqual(info["operation"],"tester-open")
                                    self.assertFalse(info["retry_safe"])
                                    self.assertFalse(info["transition_authorized"])
                                    self.assertEqual((root/state_ref).read_bytes(),before_open)
                                finally:
                                    path.write_bytes(original_plan)
                            if open_capture is not None:
                                open_capture("pre_open", stage, root)
                            opened=stage_tool("open","--case-id","VP-001","--requirement-id","REQ-001",*extra)
                            token=opened["cycle_token"]
                            persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                            # A stage-open plan cannot be silently rewritten before arm.
                            plan_slot="pre_test_execution_plan" if stage=="PRE_IMPLEMENT_TESTING" else "test_execution_plan"
                            plan_path=root/persisted["artifacts"][plan_slot]
                            original_bytes=plan_path.read_bytes()
                            plan_path.write_bytes(original_bytes+b" ")
                            try:
                                with self.assertRaisesRegex(CheckError,"execution plan differs"):
                                    prepare(root,persisted,request)
                            finally:
                                plan_path.write_bytes(original_bytes)
                        else:
                            persisted["execution"]["dispatch_return"] = {"cycle_token": did}
                    before = save(state_ref, persisted)
                    if stage == "PREPARE_CODEBASE" and attempt == 1:
                        bad_dispatch = save(prefix+"wrong-variant.json", {**dispatch, "variant": "implementer.change"})
                        with self.assertRaises(CheckError):
                            prepare(root, persisted, {**request, "dispatch": bad_dispatch})
                    if lifecycle and review:
                        exhausted=copy.deepcopy(persisted)
                        exhausted["execution"]["review_cycle"]=exhausted["execution"]["max_review_cycles"]
                        with self.assertRaisesRegex(CheckError,"Review cycle limit exhausted"):
                            prepare(root,exhausted,request,review=True)
                    if logical_staging and early_unit:
                        writer_dispatch={**dispatch,"dispatch_id":did+"-premature-writer","execution_unit_id":"TASK-002"}
                        with self.assertRaises(CheckError):
                            prepare(root,persisted,{"dispatch":save(prefix+"premature-writer.json",writer_dispatch),
                                                   "allowed_paths":[expanded_source]+knowledge_paths+([source] if logical_staging=="shared" else [])})
                        if logical_staging=="post_shared":
                            before_post=(root/state_ref).read_bytes()
                            later_dispatch={**dispatch,"dispatch_id":did+"-premature-post","execution_unit_id":"TASK-003"}
                            with self.assertRaises(CheckError):
                                prepare(root,persisted,{"dispatch":save(prefix+"premature-post.json",later_dispatch),
                                                       "allowed_paths":[expanded_source]})
                            self.assertEqual((root/state_ref).read_bytes(),before_post)
                    if logical_staging=="skip_frontier" and stage=="IMPLEMENTATION":
                        before_skip=(root/state_ref).read_bytes()
                        if not early_unit and not post_unit:
                            # The successor depends directly on TASK-001, not the
                            # writer. Debt still blocks it before either writer attempt.
                            later_dispatch={**dispatch,"dispatch_id":did+"-premature-post","execution_unit_id":"TASK-003"}
                            with self.assertRaisesRegex(CheckError,"lacks approved logical deferral or writer authority") as failure:
                                prepare(root,persisted,{"dispatch":save(prefix+"premature-post.json",later_dispatch),
                                                       "allowed_paths":[source]})
                            self.assertEqual(failure.exception.code,"pending_schedule_missing")
                            self.assertEqual((root/state_ref).read_bytes(),before_skip)
                        if post_unit and attempt==1:
                            # Writer is accepted, but a stale retained owner cannot
                            # be handed off. Restore exact bytes before normal prepare.
                            path=root/source
                            original=path.read_bytes()
                            try:
                                path.write_bytes(original+b"stale")
                                with self.assertRaisesRegex(CheckError,"Accepted execution unit evidence is stale: TASK-001") as failure:
                                    prepare(root,persisted,request)
                                self.assertEqual(failure.exception.code,"execution_unit_projection_invalid")
                                self.assertEqual((root/state_ref).read_bytes(),before_skip)
                            finally:
                                path.write_bytes(original)
                    if planning_trace and not review:
                        denied={**request,"allowed_paths":request["allowed_paths"]+[source if agent=="tester" else verification]}
                        state_bytes=(root/state_ref).read_bytes()
                        if remediation_units and stage=="TESTING" and visits[stage]>1:
                            # The revised intent protects completed unit paths before trace admission.
                            with self.assertRaisesRegex(CheckError,"Post-unit remediation cannot mutate retained implementation ownership") as failure:
                                prepare(root,persisted,denied)
                            self.assertEqual(failure.exception.code,"execution_unit_projection_invalid")
                            self.assertEqual((root/state_ref).read_bytes(),state_bytes)
                            # The new remediation-only path is not a retained unit path,
                            # but still lies outside the tester's declared task ownership.
                            denied={**request,"allowed_paths":request["allowed_paths"]+[expanded_source]}
                        with self.assertRaisesRegex(CheckError,"dispatch scope exceeds declared task ownership") as failure:
                            prepare(root,persisted,denied)
                        self.assertEqual(failure.exception.code,"planning_trace_invalid")
                        self.assertEqual((root/state_ref).read_bytes(),state_bytes)
                    if publisher_s2 == "fresh" and not review:
                        for scenario in ("wrong_role", "opposite_role_path"):
                            with self.subTest(publisher_s2_admission=scenario, stage=stage):
                                denied = dict(request)
                                if scenario == "wrong_role":
                                    wrong_dispatch = {**dispatch, "agent": "implementer" if agent == "tester" else "tester"}
                                    denied["dispatch"] = save(prefix+"wrong-role.json", wrong_dispatch)
                                else:
                                    denied["allowed_paths"] = [source if agent == "tester" else verification]
                                original_state = (root/state_ref).read_bytes()
                                with self.assertRaises(CheckError):
                                    prepare(root, persisted, denied)
                                self.assertEqual((root/state_ref).read_bytes(), original_state)
                    if publisher_s2 == "review" and review:
                        # After acceptance the report alias is replaceable. Admission
                        # consumes the exact current receipt and its retained report.
                        from knowledge_core import pointer, closed as pinned_closed
                        records = pinned_closed(root, workflow, persisted["execution"]["project_knowledge"])
                        final_boundary, final_resolution = records[-1]
                        final_receipt = pointer(root, workflow, final_resolution["receipt"])
                        self.assertEqual(final_boundary["state"], "TESTING")
                        retained = next(pair["snapshot"] for pair in final_resolution["artifact_snapshots"]
                                        if pair["original"] == final_receipt["tester_delivery"])
                        final_path = root/retained["ref"]
                        final_bytes = final_path.read_bytes()
                        original_state = (root/state_ref).read_bytes()
                        # These are integrity probes only, not unsuccessful/nonfinal lineage.
                        for scenario in ("missing_final", "stale_final", "corrupt_failed_report", "corrupt_pre_report"):
                            with self.subTest(publisher_s2_review_admission=scenario):
                                try:
                                    if scenario == "missing_final":
                                        final_path.unlink()
                                    elif scenario == "stale_final":
                                        final_path.write_bytes(final_bytes+b" ")
                                    elif scenario == "corrupt_failed_report":
                                        final_path.write_bytes(canonical_bytes({**json.loads(final_bytes), "status": "failed"}))
                                    else:
                                        final_path.write_bytes((root/persisted["artifacts"]["pre_test_report"]).read_bytes())
                                    with self.assertRaises(CheckError):
                                        prepare(root, persisted, request, review=True)
                                    self.assertEqual((root/state_ref).read_bytes(), original_state)
                                finally:
                                    final_path.write_bytes(final_bytes)
                    proposal = prepare(root, persisted, request, review=review)
                    self.assertEqual(proposal["boundary"]["attempt"], attempt)
                    if publisher_s2 == "review" and review:
                        self.assertEqual(proposal["boundary"]["latest_result_sha256"],
                                         final_resolution["receipt"]["sha256"])
                        return
                    if (trace_units or remediation_units) and stage=="IMPLEMENTATION":
                        self.assertEqual(proposal["boundary"]["execution_unit_id"],"TASK-001")
                    if logical_staging and stage=="IMPLEMENTATION":
                        if early_unit:
                            early_slot=proposal["boundary"]["slot_id"]
                        elif early_peer:
                            if attempt==1:
                                early_peer_slot=proposal["boundary"]["slot_id"]
                                self.assertNotEqual(early_peer_slot,early_slot)
                            else:
                                self.assertEqual(proposal["boundary"]["slot_id"],early_peer_slot)
                            self.assertTrue(proposal["preflight"]["pending"])
                            self.assertEqual(proposal["boundary"]["staging_slot"],"unit:TASK-003")
                        elif later_first:
                            later_first_slot=proposal["boundary"]["slot_id"]
                            self.assertNotIn(later_first_slot,(early_slot,early_peer_slot,writer_slot))
                            self.assertIsNone(proposal["boundary"]["staging_slot"])
                            self.assertEqual(proposal["preflight"]["pending"],[])
                        elif post_unit:
                            if attempt==1:
                                post_slot=proposal["boundary"]["slot_id"]
                                self.assertNotIn(post_slot,(early_slot,writer_slot))
                                if later_peer:
                                    self.assertNotIn(post_slot,(later_first_slot,early_peer_slot))
                            else:
                                self.assertEqual(proposal["boundary"]["slot_id"],post_slot)
                            self.assertIsNone(proposal["boundary"]["staging_slot"])
                            self.assertEqual(proposal["preflight"]["pending"],[])
                        elif attempt==1:
                            writer_slot=proposal["boundary"]["slot_id"]
                            self.assertNotEqual(writer_slot,early_slot)
                        else:
                            self.assertEqual(proposal["boundary"]["slot_id"],writer_slot)
                    for key in ("readiness",) if review else ("baseline", "preflight"):
                        request[key] = save(prefix+key+".json", proposal[key])
                    boundary = dict(proposal["boundary"])
                    boundary.update({key: request[key] for key in ("readiness",) if review})
                    if not review:
                        boundary.update(baseline=request["baseline"], preflight=request["preflight"])
                    active = save(prefix+"boundary.json", boundary)
                    request["boundary"] = active
                    armed = publish_update(root, state_ref, before["sha256"], "review-arm" if review else "arm", request)
                    if open_capture is not None:
                        extra = {"role": agent, "dispatch": did, "boundary": active,
                                 "scope": request.get("allowed_paths", [])}
                        open_capture("armed", stage, root, extra)
                    if schedule_retry and stage==("PRE_IMPLEMENT_TESTING" if schedule_retry is True else "IMPLEMENTATION"):
                        # PRE-O-015 (REQ-012, VP-013): ordered reserved early retry; unprofiled (B3 off) staged workflow.
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        claim=save(prefix+"claim.json",{"contract": CLAIM,"workflow_id":workflow,"boundary":active,
                                   "dispatch_id":did,"intent_digest":req["intent"]["sha256"]})
                        publish_update(root,state_ref,armed["state_sha256"],"claim",{"boundary":active,"claim":claim})
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        save(lifecycle_ref(workflow,active,"vetoed"),{"contract":"knowledge-core-native-veto/v1",
                            "workflow_id":workflow,"boundary":active,"claim":claim,"dispatch_id":did,"role":agent,
                            "state":stage,"attempt_id":boundary["attempt_id"],"tool_call_id":"call","index":0,
                            "reason":"fixture E unsuccessful"})
                        d=save(prefix+"veto-diagnostic.json",no_start(root,persisted,{})["diagnostic"])
                        r=save(prefix+"veto-resolution.json",no_start(root,persisted,{"diagnostic":d})["resolution"])
                        before=save(state_ref,persisted)
                        publish_update(root,state_ref,before["sha256"],"no-start",{"diagnostic":d,"resolution":r})
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        def attempt_of(dispatch_id,reason_ref=None):
                            copy_dispatch=copy.deepcopy(dispatch);copy_dispatch["dispatch_id"]=dispatch_id
                            retry_request={"dispatch":save(folder+dispatch_id+"-dispatch.json",copy_dispatch),
                                           "allowed_paths":request["allowed_paths"]}
                            if reason_ref is not None:
                                retry_request["reason_ref"]=reason_ref
                            return prepare(root,persisted,retry_request)["boundary"]
                        if schedule_retry=="writer":
                            # VP-013: W resolved unsuccessfully; a W retry and an earlier dispatch after W are refused.
                            with self.assertRaisesRegex(CheckError,"Scheduled retry requires reserved earlier ID or explicit reapproval"):
                                attempt_of("implementation-1-2")
                            with self.assertRaisesRegex(CheckError,"Earlier dispatch after writer deadline"):
                                attempt_of("pre_implement_testing-1-2")
                            return
                        # Design 4.2 (M21): the proven no-start keeps ordinal 1; an unchanged retry is refused.
                        with self.assertRaises(CheckError) as unchanged:
                            attempt_of("pre_implement_testing-1-2")
                        self.assertEqual(unchanged.exception.code,"prestart_retry_unchanged")
                        reason=save(prefix+"veto-reason-handled.json",{"decision":"veto cause handled"})
                        reserved=attempt_of("pre_implement_testing-1-2",reason)
                        self.assertEqual(reserved["attempt"],1)
                        self.assertNotIn("retry_reservation",reserved)
                        with self.assertRaisesRegex(CheckError,"Scheduled retry requires reserved earlier ID or explicit reapproval|has no reservation; reserve PRE retries"):
                            attempt_of("pre_implement_testing-unreserved-retry",reason)
                        return
                    if recovery_cancel and stage=="IMPLEMENTATION":
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        if stop_fence:
                            from knowledge_recovery import stop_fence_ref
                            from check_knowledge_targets import canonical_digest as stop_history_digest
                            snapshot=(root/state_ref).read_bytes()
                            kstop=persisted["execution"]["project_knowledge"]
                            confirmation=save(prefix+"user-stop-confirmation.json",{
                                "contract":"knowledge-core-outstanding-stop-confirmation/v1",
                                "workflow_id":workflow,"decision":"cancel",
                                "from_state":"IMPLEMENTATION","state_sha256":sha256(snapshot),
                                "history_digest":stop_history_digest(persisted["history"]),
                            "intent":kstop["intent"],"boundary":active,"claim":None,
                            "attempt_id":boundary["attempt_id"],
                            "user_message":"User explicitly requests cancellation and retained mutation review"})
                            stop_request={"boundary":active,"confirmation":confirmation}
                            stop_id=f"{workflow}:{did}-stop-fence"
                            receipt=_submit_request(root,workflow,sha256(snapshot),stop_id,"request-stop",stop_request)
                            stopped=receipt["result"]
                            self.assertEqual(stopped["outcome"],"stop_fenced")
                            self.assertFalse(stopped["release_authorized"])
                            persisted=json.loads((root/state_ref).read_bytes())
                            business=copy.deepcopy(persisted)
                            business.pop("operation_head",None)
                            prior_business=json.loads(snapshot)
                            prior_business.pop("operation_head",None)
                            self.assertEqual(business,prior_business)
                            self.assertEqual(stopped["stop_fence"]["ref"],stop_fence_ref(workflow))
                            self.assertEqual(recovery_status(root,persisted)["stop_fence"],stopped["stop_fence"])
                            repeated=_submit_request(root,workflow,sha256(snapshot),stop_id,"request-stop",stop_request)
                            self.assertEqual(repeated,receipt)
                            current_revision=sha256((root/state_ref).read_bytes())
                            fence_bytes=(root/stopped["stop_fence"]["ref"]).read_bytes()
                            changed=save(prefix+"changed-stop-confirmation.json",{
                                **json.loads((root/confirmation["ref"]).read_text(encoding="utf-8")),
                                "state_sha256":current_revision,
                                "user_message":"Conflicting stop declaration"})
                            with self.assertRaisesRegex(_knowledge_operations.OperationError,
                                                        "Conflicting immutable stop fence"):
                                _submit_request(root,workflow,current_revision,
                                    f"{workflow}:{did}-conflicting-stop","request-stop",
                                    {"boundary":active,"confirmation":changed})
                            self.assertEqual((root/stopped["stop_fence"]["ref"]).read_bytes(),fence_bytes)
                            persisted=json.loads((root/state_ref).read_bytes())
                        diag=save(prefix+"no-start.json",{"contract":"knowledge-core-no-start/v1","workflow_id":workflow,
                            "boundary":active,"dispatch_id":did,"outcome":"not_started","source":"cooperating-dispatch-owner","reason":"fixture never dispatched"})
                        recovery=no_start(root,persisted,{"diagnostic":diag})["resolution"]
                        resolution=save(prefix+"recovery-resolution.json",recovery)
                        before=save(state_ref,persisted)
                        publish_update(root,state_ref,before["sha256"],"no-start",{"diagnostic":diag,"resolution":resolution})
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        ordinary=copy.deepcopy(persisted)
                        ordinary["execution"]["blocker"]={"resume_target":"IMPLEMENTATION","reason":"verified no-start fixture"}
                        ordinary_update(ordinary,"recovery-blocker")
                        with self.assertRaises(CheckError):
                            advance("blocked","BLOCKED")
                        if stop_fence:
                            replay=copy.deepcopy(dispatch)
                            replay["dispatch_id"]=did+"-forbidden-retry"
                            retry_ref=save(prefix+"forbidden-retry-dispatch.json",replay)
                            with self.assertRaisesRegex(CheckError,"stop fence"):
                                prepare(root,persisted,{"dispatch":retry_ref,
                                                        "allowed_paths":request["allowed_paths"]})
                        advance("blocked","BLOCKED",recovery_resolution=resolution)
                        advance("cancelled","CANCELLED")
                        self.assertEqual(persisted["status"],"cancelled")
                        self.assertEqual(historical(root,persisted)["resolution_count"],2)
                        return
                    if stop_claimed and stop_native_terminal and stage == "IMPLEMENTATION":
                        claim = save(prefix+"claim.json", {"contract": CLAIM, "workflow_id": workflow,
                            "boundary": active, "dispatch_id": did, "intent_digest": req["intent"]["sha256"]})
                        served = _host_request(root, "submit", {
                            "workflow_id": workflow, "expected_revision": sha256((root/state_ref).read_bytes()),
                            "operation_id": f"{workflow}:{did}-stop-claim", "action": "claim",
                            "payload": {"boundary": active, "claim": claim}})
                        self.assertEqual(served["result"]["status"], "committed")
                        stop_attempt = served["result"]["result"]
                        stop_reservation = served["reservation"]
                        persisted = json.loads((root/state_ref).read_bytes())
                    else:
                        claim = save(prefix+"claim.json", {"contract": CLAIM, "workflow_id": workflow,
                            "boundary": active, "dispatch_id": did, "intent_digest": req["intent"]["sha256"]})
                        publish_update(root, state_ref, armed["state_sha256"], "claim", {"boundary": active, "claim": claim})
                    if stop_claimed and stop_native_terminal and stage == "IMPLEMENTATION":
                        from capture_context_observation import selected_gate
                        from harness_evidence_fixture import NativeEvidenceFixture, MODEL
                        from knowledge_recovery import stop_fence_ref
                        from test_runtime_state_publication import business_state_fingerprint
                        import knowledge_operations as operations
                        session = (ws.outside / (did + "-stop.jsonl")).resolve()
                        session.write_bytes(NativeEvidenceFixture.transcript(
                            action="write", action_path=source).replace(
                                b".codex/AGENTS.md", selected_gate(root, MODEL).encode()))
                        native = {"tool_call_id": did, "index": 0, "role": agent}
                        _host_request(root, "native-event", {
                            "workflow_id": workflow, "attempt_id": stop_attempt["attempt_id"],
                            "event": {**native, "status": "admitted"}}, reservation=stop_reservation)
                        _host_request(root, "native-event", {
                            "workflow_id": workflow, "attempt_id": stop_attempt["attempt_id"],
                            "event": {**native, "status": "started", "child_id": did,
                                      "session_file": str(session)}})
                        parent_marker = root / (folder + "core-parent-live.json")
                        self.assertTrue(parent_marker.is_file())
                        workspace_file = Path(stop_attempt["workspace"]) / source
                        if stop_partial:
                            workspace_file.parent.mkdir(parents=True, exist_ok=True)
                            workspace_file.write_bytes(b"retained partial stop mutation")
                            self.assertTrue(knowledge_paths)
                            retained_knowledge = {path: (root/path).read_bytes() if (root/path).exists() else None
                                                  for path in knowledge_paths}
                        persisted = json.loads((root/state_ref).read_bytes())
                        original = (root/state_ref).read_bytes()
                        confirmation = save(prefix+"claimed-stop-confirmation.json", {
                            "contract": "knowledge-core-outstanding-stop-confirmation/v1",
                            "workflow_id": workflow, "decision": "cancel", "from_state": stage,
                            "state_sha256": sha256(original), "history_digest": canonical_digest(persisted["history"]),
                            "intent": persisted["execution"]["project_knowledge"]["intent"],
                            "boundary": active, "claim": claim, "attempt_id": boundary["attempt_id"],
                            "user_message": "Explicit user cancellation; retain claimed active execution"})
                        stop_request = {"boundary": active, "confirmation": confirmation}
                        stopped = _submit_request(root, workflow, sha256(original),
                            f"{workflow}:{did}-host-stop", "request-stop", stop_request)
                        self.assertEqual(stopped["status"], "committed")
                        self.assertEqual(stopped["result"]["outcome"], "stop_fenced")
                        self.assertFalse(stopped["result"]["release_authorized"])
                        self.assertFalse(stopped["result"]["successor_authorized"])
                        fence = root / stop_fence_ref(workflow)
                        fence_bytes = fence.read_bytes()
                        repeated = _submit_request(root, workflow, sha256(original),
                            f"{workflow}:{did}-host-stop", "request-stop", stop_request)
                        self.assertEqual(repeated["result"], stopped["result"])
                        self.assertEqual(fence.read_bytes(), fence_bytes)
                        terminal = _host_request(root, "native-event", {
                            "workflow_id": workflow, "attempt_id": stop_attempt["attempt_id"],
                            "event": {**native, "status": "aborted", "child_id": did,
                                      "session_file": str(session)}})["result"]
                        self.assertIsNotNone(terminal["snapshot"])
                        self.assertFalse(parent_marker.exists())
                        if stop_partial:
                            from knowledge_core import pointer as debt_pointer
                            intent_pointer = persisted["execution"]["project_knowledge"]["intent"]
                            self.assertTrue(debt_pointer(root, workflow, intent_pointer)["enabled"])
                            snapshot_paths = subprocess.run(
                                ["git", "diff-tree", "--no-commit-id", "--name-only", "-r",
                                 terminal["snapshot"]["base_oid"], terminal["snapshot"]["oid"]],
                                cwd=root, check=True, capture_output=True, text=True).stdout.splitlines()
                            self.assertIn(source, snapshot_paths)
                            for path in knowledge_paths:
                                self.assertNotIn(path, snapshot_paths)
                        before_refusal = business_state_fingerprint(root, state_ref)
                        with self.assertRaises(operations.OperationError) as refused:
                            _submit_request(root, workflow, sha256((root/state_ref).read_bytes()),
                                f"{workflow}:{did}-terminal-interrupt", "interrupted",
                                {"attempt_id": stop_attempt["attempt_id"], "consent": None})
                        self.assertEqual(refused.exception.code, "attempt_not_interruptible")
                        self.assertEqual(business_state_fingerprint(root, state_ref), before_refusal)
                        self.assertEqual(fence.read_bytes(), fence_bytes)
                        frozen = terminal["snapshot"]
                        rejected = _submit_request(root, workflow, sha256((root/state_ref).read_bytes()),
                            f"{workflow}:{did}-terminal-reject", "reconcile-snapshot",
                            {"attempt_id": stop_attempt["attempt_id"], "oid": frozen["oid"],
                             "expected_old_oid": frozen["base_oid"], "decision": "reject"})
                        self.assertEqual(rejected["status"], "committed")
                        self.assertEqual(rejected["result"]["disposition"], "rejected")
                        persisted = json.loads((root/state_ref).read_bytes())
                        self.assertFalse(any(row.get("dispatch_id") == did for row in
                            persisted["metadata"]["raw_context"]["agent_outputs"]))
                        if stop_partial:
                            self.assertEqual(workspace_file.read_bytes(), b"retained partial stop mutation")
                            self.assertEqual(persisted["execution"]["project_knowledge"]["intent"], intent_pointer)
                            for path, before_bytes in retained_knowledge.items():
                                self.assertEqual((root/path).read_bytes() if (root/path).exists() else None,
                                                 before_bytes)
                        resolution = persisted["execution"]["project_knowledge"]["boundary_history"][-1]
                        ordinary = copy.deepcopy(persisted)
                        ordinary["execution"]["blocker"] = {
                            "resume_target": stage, "reason": "retained stop cancellation fixture"}
                        ordinary_update(ordinary, "stop-reconciled-blocker")
                        advance("blocked", "BLOCKED", recovery_resolution=resolution)
                        advance("cancelled", "CANCELLED")
                        self.assertEqual(persisted["status"], "cancelled")
                        self.assertEqual(historical(root, persisted)["resolution_count"], 2)
                        return
                    if stop_claimed and stage=="IMPLEMENTATION":
                        from knowledge_recovery import stop_fence_ref
                        from check_knowledge_targets import canonical_digest as stop_history_digest
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        original=(root/state_ref).read_bytes()
                        kstop=persisted["execution"]["project_knowledge"]
                        fields={
                            "contract":"knowledge-core-outstanding-stop-confirmation/v1",
                            "workflow_id":workflow,"decision":"cancel",
                            "from_state":stage,"state_sha256":sha256(original),
                            "history_digest":stop_history_digest(persisted["history"]),
                            "intent":kstop["intent"],"boundary":active,
                            "claim":claim,"attempt_id":boundary["attempt_id"],
                            "user_message":"Explicit user cancellation; retain claimed active execution"
                        }
                        for label,overrides in (("stale-state",{"state_sha256":"0"*64}),
                                                ("stale-attempt",{"attempt_id":"0"*64}),
                                                ("wrong-attempt",{"attempt_id":"f"*64})):
                            original=(root/state_ref).read_bytes()
                            fields["state_sha256"]=sha256(original)
                            invalid=save(prefix+label+"-stop.json",{**fields,**overrides})
                            before_business=json.loads(original)
                            before_business.pop("operation_head",None)
                            with self.assertRaises(_knowledge_operations.OperationError):
                                _submit_request(root,workflow,sha256(original),f"{workflow}:{did}-{label}",
                                                "request-stop",{"boundary":active,"confirmation":invalid})
                            persisted=json.loads((root/state_ref).read_bytes())
                            after_business=copy.deepcopy(persisted)
                            after_business.pop("operation_head",None)
                            self.assertEqual(after_business,before_business)
                        def recover_crashed_stop_lock(label):
                            nonlocal persisted
                            original=(root/state_ref).read_bytes()
                            script=("import os,sys,json; from pathlib import Path; "
                                    "sys.path.insert(0,sys.argv[1]); "
                                    "from runtime_state_publication import state_lock; "
                                    "lock=state_lock(Path(sys.argv[2])/sys.argv[3],sys.argv[4],"
                                    "operation='request-stop',boundary=json.loads(sys.argv[5])); "
                                    "lock.__enter__(); os._exit(0)")
                            child=subprocess.run([sys.executable,"-c",script,str(REPO_ROOT/".agents/scripts"),
                                str(root),state_ref,sha256(original),json.dumps(active)],
                                capture_output=True,text=True)
                            self.assertEqual(child.returncode,0,child.stdout+child.stderr)
                            evidence=save(prefix+label+"-stop-lock.json",retained_lock(root,persisted,{})["diagnostic"])
                            recovered=_submit_request(root,workflow,sha256(original),
                                f"{workflow}:{did}-{label}-recover-lock","recover-lock",{"diagnostic":evidence})
                            self.assertEqual(recovered["result"]["outcome"],"publication_lock_recovered")
                            persisted=json.loads((root/state_ref).read_bytes())
                            actual=copy.deepcopy(persisted)
                            actual.pop("operation_head",None)
                            expected=json.loads(original)
                            expected.pop("operation_head",None)
                            self.assertEqual(actual,expected)
                        recover_crashed_stop_lock("before")
                        self.assertFalse((root/stop_fence_ref(workflow)).exists())
                        original=(root/state_ref).read_bytes()
                        fields["state_sha256"]=sha256(original)
                        confirmation=save(prefix+"claimed-stop-confirmation.json",fields)
                        stop_request={"boundary":active,"confirmation":confirmation}
                        stop_id=f"{workflow}:{did}-claimed-stop"
                        receipt=_submit_request(root,workflow,sha256(original),stop_id,"request-stop",stop_request)
                        stopped=receipt["result"]
                        self.assertEqual(stopped["outcome"],"stop_fenced")
                        self.assertEqual(stopped["stop_fence"]["ref"],stop_fence_ref(workflow))
                        self.assertFalse(stopped["release_authorized"])
                        self.assertFalse(stopped["successor_authorized"])
                        persisted=json.loads((root/state_ref).read_bytes())
                        same=_submit_request(root,workflow,sha256(original),stop_id,"request-stop",stop_request)
                        self.assertEqual(same,receipt)
                        fence_bytes=(root/stopped["stop_fence"]["ref"]).read_bytes()
                        recover_crashed_stop_lock("after")
                        self.assertEqual((root/stopped["stop_fence"]["ref"]).read_bytes(),fence_bytes)
                        self.assertEqual(recovery_status(root,persisted)["status"],"unknown")
                        admission=save(lifecycle_ref(workflow,active,"admitted"),{
                            "contract":"knowledge-core-native-admission/v1","workflow_id":workflow,
                            "boundary":active,"claim":claim,"dispatch_id":did,
                            "role":agent,"state":stage,"attempt_id":boundary["attempt_id"],
                            "tool_call_id":did,"index":0})
                        start=save(lifecycle_ref(workflow,active,"started"),{
                            "contract":"knowledge-core-native-start/v1","admission":admission,
                            "child_id":did,"session_sha256":"b"*64})
                        native=recovery_status(root,persisted)
                        self.assertEqual(native["status"],"started")
                        self.assertEqual(native["stop_recovery_assessment"]["route"],
                                         "retain_fence_until_verified_cessation")
                        self.assertEqual(native["stop_fence"],stopped["stop_fence"])
                        replay=_submit_request(root,workflow,sha256(original),stop_id,"request-stop",stop_request)
                        self.assertEqual(replay,receipt)
                        self.assertEqual(replay["result"]["stop_fence"],stopped["stop_fence"])
                        self.assertEqual((root/stopped["stop_fence"]["ref"]).read_bytes(),fence_bytes)
                        self.assertFalse(native["stop_recovery_assessment"]["release_authorized"])
                        self.assertFalse(native["stop_recovery_assessment"]["successor_authorized"])
                        with self.assertRaisesRegex(CheckError,"observed native terminal"):
                            interrupted(root,persisted,{})
                        with self.assertRaises(CheckError):
                            advance("implementation_ready","TESTING")
                        # No native terminal, no core resolution or owner retirement.
                        self.assertEqual(json.loads((root/state_ref).read_bytes()),persisted)
                        self.assertEqual(kstop["outstanding_boundary"],active)
                        self.assertEqual(kstop["dispatch_claim"],claim)
                        return
                    if active_v6:
                        admission=save(lifecycle_ref(workflow,active,"admitted"),{
                            "contract":"knowledge-core-native-admission/v1","workflow_id":workflow,
                            "boundary":active,"claim":claim,"dispatch_id":did,"role":agent,"state":stage,
                            "attempt_id":boundary["attempt_id"],"tool_call_id":did,"index":0})
                        started=save(lifecycle_ref(workflow,active,"started"),{
                            "contract":"knowledge-core-native-start/v1","admission":admission,
                            "child_id":did,"session_sha256":"b"*64})
                        save(lifecycle_ref(workflow,active,"terminal"),{
                            "contract":"knowledge-core-native-terminal/v1","admission":admission,
                            "started":started,"child_id":did,"session_sha256":"b"*64,"status":"failed" if (full_matrix and not success and review) else "completed"})
                    if (reject_review and review) or (reject_mutation and stage=="IMPLEMENTATION"):
                        from knowledge_return_rejection import proposal as reject_proposal
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        raw_ref=prefix+"malformed-return.txt"
                        if reject_mutation=="context" and not review:
                            value=build_result(root,workflow_id=workflow,dispatch_id=did,agent=agent,
                                executor_agent=agent,current_state=stage,variant=variant,proposed_event=event,changed_paths=[])
                            value["result"]["impact_handoff"]["changed_files"]=[]
                            value["context_preflight"]["role_instruction"]="wrong-role.md"
                            raw=save(raw_ref,value)
                        else:
                            ws.write(raw_ref,"fixture malformed terminal return")
                            raw={"ref":raw_ref,"sha256":sha256((root/raw_ref).read_bytes())}
                        evidence=build_evidence(dispatch_id=did,method="tool_history" if review else "baseline_comparison",
                            mutation_observed=False,baseline_ref=None if review else request["baseline"]["ref"],
                            actual_changed_paths=[],gate_paths_read=[GATE])
                        ordinary=save(prefix+"reject-ordinary.json",evidence)
                        code,checker,_=build_report(argparse.Namespace(dispatch=dispatch_ref["ref"],result=raw_ref,boundary_evidence=ordinary["ref"]),root)
                        self.assertNotEqual(code,0)
                        checker_ref=save(prefix+"reject-checker.json",checker)
                        req_reject={"raw_return":raw,"ordinary_evidence":ordinary,"checker":checker_ref,
                                    "correction_unavailable_reason":"Fixture has no structured result to correct"}
                        before=save(state_ref,persisted)
                        invalid_evidence=save(prefix+"reject-scope-violation.json",{**evidence,"out_of_scope_paths":["src/foreign.py"]})
                        with self.assertRaisesRegex(CheckError,"scope findings"):
                            reject_proposal(root,persisted,{**req_reject,"ordinary_evidence":invalid_evidence})
                        if review:
                            invalid_evidence=save(prefix+"reject-review-write.json",{**evidence,"mutation_observed":True})
                            with self.assertRaisesRegex(CheckError,"no observed mutation"):
                                reject_proposal(root,persisted,{**req_reject,"ordinary_evidence":invalid_evidence})
                        else:
                            source_path=root/source
                            original_source=source_path.read_bytes() if source_path.exists() else None
                            try:
                                ws.write(source,"fixture delta\n")
                                with self.assertRaisesRegex(CheckError,"unresolved workspace delta"):
                                    reject_proposal(root,persisted,req_reject)
                            finally:
                                if original_source is None:
                                    source_path.unlink()
                                else:
                                    source_path.write_bytes(original_source)
                        terminal_path=root/lifecycle_ref(workflow,active,"terminal")
                        terminal_bytes=terminal_path.read_bytes()
                        terminal_path.unlink()
                        try:
                            with self.assertRaises(CheckError):
                                reject_proposal(root,persisted,req_reject)
                        finally:
                            terminal_path.write_bytes(terminal_bytes)
                        self.assertEqual(sha256((root/state_ref).read_bytes()),before["sha256"])
                        diagnostic=reject_proposal(root,persisted,req_reject)["diagnostic"]
                        self.assertEqual(diagnostic["category"],"evidence_invalid" if reject_mutation=="context" and not review else "contract_violation")
                        req_reject["diagnostic"]=save(prefix+"reject-diagnostic.json",diagnostic)
                        req_reject["resolution"]=save(prefix+"reject-resolution.json",reject_proposal(root,persisted,req_reject)["resolution"])
                        old_cycle=persisted["execution"]["review_cycle"]
                        result=publish_update(root,state_ref,before["sha256"],"reject-return",req_reject)
                        self.assertEqual(result["outcome"],"return_rejected")
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        self.assertEqual(persisted["execution"]["review_cycle"],old_cycle)
                        self.assertFalse(any(e.get("dispatch_id")==did for e in persisted["metadata"]["raw_context"]["agent_outputs"]))
                        ordinary_state=copy.deepcopy(persisted)
                        ordinary_state["execution"]["blocker"]={"resume_target":stage,"reason":"Invalid terminal return; recorded blocker"}
                        ordinary_update(ordinary_state,"rejected-return-blocker")
                        with self.assertRaises(CheckError):
                            advance("blocked","BLOCKED")
                        advance("blocked","BLOCKED",recovery_resolution=req_reject["resolution"])
                        advance("cancelled","CANCELLED")
                        self.assertEqual(historical(root,persisted)["resolution_count"],4 if review else 2)
                        return
                    changed = []
                    if success and not review:
                        target = verification if agent == "tester" else (
                            remediation_source if expand_scope and stage=="REMEDIATION" else source)
                        if logical_staging and stage=="IMPLEMENTATION" and not (early_unit or early_peer):
                            target=(later_source if later_first or later_peer else
                                    source if logical_staging=="skip_frontier" and post_unit else expanded_source)
                        ws.write(target, did+"\n")
                        changed = [target]
                        if capture=="greenfield" and stage=="IMPLEMENTATION" and not (early_unit or early_peer or post_unit):
                            ws.write(INDEX,INDEX_HEAD+f"| {REFUND} | {doc} | {sources} |\n")
                            ws.write(doc,f"# Refund fixture\n\nChange {workflow}. [history](../../../.agents/plans/b07/)\n")
                            changed+=knowledge_paths
                    if logical_staging=="shared" and stage=="IMPLEMENTATION" and not early_unit:
                        # Failed and successful writers both advance the shared file.
                        ws.write(source,did+" shared\n")
                        changed.append(source)
                    if (post_unit or early_peer) and not success:
                        # Failed successor changes actual shared bytes but
                        # cannot complete the unit or enlarge debt authority.
                        shared_path=(source if early_peer or logical_staging=="skip_frontier" else
                                     later_source if later_peer else expanded_source)
                        ws.write(shared_path,did+" failed shared\n")
                        changed.append(shared_path)
                    payload = build_result(root, workflow_id=workflow, dispatch_id=did, agent=agent,
                        executor_agent=agent, current_state=stage, variant=variant, proposed_event=event, changed_paths=changed)
                    payload["context_preflight"]["role_instruction"] = f".agents/agent_instructions/{agent}.md"
                    if variant == "implementer.prepare":
                        payload["result"] = {"codebase_preparation_manifest_ref": None,
                            "compile_validation": {"commands": ["fixture compile"] if success else [],
                                                   "result": "passed" if success else "blocked", "mode": "executed"}}
                        if lifecycle and success:
                            compile=save(prefix+"compile.json",payload["result"]["compile_validation"])
                            identity={"path":plan,"sha256":intent["knowledge_intent"]["plan_digest"]}
                            manifest=save(prefix+"manifest.json",{"workflow_id":workflow,"implementation_plan_ref":identity,
                                "entries":[{"surface_id":"fixture-surface","path":source,"signature":"fixture surface"}],"gaps":[],
                                "compile_validation_ref":{"path":compile["ref"],"plan_snapshot_ref":identity}})
                            payload["result"]["codebase_preparation_manifest_ref"]=manifest["ref"]
                        else:
                            manifest = save(prefix+"manifest.json", {"targets": []}) if success else None
                            payload["result"]["codebase_preparation_manifest_ref"] = manifest["ref"] if manifest else None
                    elif variant == "tester.pre":
                        if lifecycle:
                            ref=folder+"pre-test-report.md"
                            manifest=save(prefix+"manifest.json",{"workflow_id":workflow,
                                "verification_plan_ref":persisted["artifacts"]["verification_plan"],
                                "source_snapshot_ref":folder+"pre-baseline.json",
                                "entries":[{"artifact_id":"A1","requirement_or_case_ids":["REQ-001","VP-001"]}]})
                            ws.write(ref,"\x60\x60\x60yaml\npre_test_report:\n  status: "+("ready" if success else "failed")+"\n  cycle_token: "+token+
                                "\n  pre_test_execution_plan_ref: "+folder+"pre-plan.json\n  manifest_ref: "+manifest["ref"]+
                                "\n  source_snapshot_ref: "+folder+"pre-baseline.json\n  observations:\n    - artifact_id: A1\n      requirement_or_case_ids: [REQ-001, VP-001]\n      observation: passed\n  blockers: "+
                                ("[]\n" if success else ("\n    - classification: environment_or_tooling\n      detail: fixture environment unavailable\n" if full_matrix else "\n    - classification: verification_plan_gap\n      detail: fixture scope gap\n"))+"\x60\x60\x60\n")
                            report={"ref":ref}
                        else:
                            manifest = save(prefix+"manifest.json", {"entries": []}) if success else None
                            report = save(prefix+"pre-report.json", {"status": "ready"}) if success else None
                        payload["result"] = {"pre_test_report": {"status": "ready" if success else ("failed" if lifecycle else "blocked"),
                            "cycle_token": token, "report_ref": report["ref"] if report else None,
                            "manifest_ref": manifest["ref"] if manifest else None}}
                    elif variant == "tester.verify":
                        # Non-lifecycle compatibility fixtures intentionally have no
                        # canonical implementation report or final report case rows.
                        case_results=[{"case_id":"VP-001","result":"passed","evidence_mode":"executed",
                                       "evidence_refs":[persisted["artifacts"]["implementation_report"]]}] if lifecycle else []
                        if (tester_facade or publisher_s2) and success:
                            # Separate case evidence from the input/source-change
                            # pin, so POST probes exercise output dependencies.
                            post_case_evidence=save(prefix+"case-evidence.json",{"case_id":"VP-001","result":"passed"})
                            case_results[0]["evidence_refs"]=[post_case_evidence["ref"]]
                        report = save(folder+"test-report.json",{"status":"passed","cycle_token":token,
                            "verification_plan_ref":persisted["artifacts"]["verification_plan"],
                            "test_execution_plan_ref":folder+"test-plan.json",
                            "source_change_ref":persisted["artifacts"]["implementation_report"],
                            "testing_source_state":persisted["testing"]["source_state"],
                            "case_results":case_results,
                            "conclusion":{"result":"passed","blocking_failures":[]},"failures":[]}) if lifecycle else (
                                save(prefix+"test-report.json", {"status": "passed"}) if success else None)
                        if (full_matrix or publisher_s2 == "review_failure") and not success:
                            value=json.loads((root/report["ref"]).read_bytes())
                            value.update(status="blocked",case_results=[],
                                conclusion={"result":"blocked","blocking_failures":["fixture runner unavailable"]},
                                failures=[{"classification":"environment_or_tooling","probable_cause":"fixture runner unavailable"}])
                            report=save(report["ref"],value)
                        payload["result"] = {"test_report": {"status": "passed" if success else "blocked",
                            "cycle_token": token, "report_ref": report["ref"] if report else None}}
                    elif review:
                        payload["result"] = {"review_summary": {"assessment": "no blocking findings" if success else "block"},
                            "review_findings": [], "documentation_comment_findings": []}
                        if event=="findings_found":
                            payload["result"]["review_summary"]["assessment"]="needs changes"
                            payload["result"]["review_findings"]=[{"id":"CR-001","level":"High","title":"Fixture finding",
                                "issue_description":"fixture issue","side_effect":"fixture", "position":verification if remediation=="test" else (remediation_source if expand_scope else source),
                                "evidence":"fixture evidence","fix_suggestion":"fixture repair","confidence":"high",
                                "suggested_owner":"tester" if remediation=="test" else "implementer"}]
                    else:
                        payload["result"]["compile_validation"]["result"] = "passed" if success else "failed"
                        payload["result"]["impact_handoff"]["changed_files"] = changed
                    ret = save(prefix+"return.json", payload)
                    ordinary = save(prefix+"ordinary.json", build_evidence(dispatch_id=did,
                        method="tool_history" if review else "baseline_comparison", mutation_observed=False,
                        baseline_ref=None if review else request["baseline"]["ref"], actual_changed_paths=changed,
                        gate_paths_read=[GATE]))
                    code, report, _ = build_report(argparse.Namespace(dispatch=dispatch_ref["ref"], result=ret["ref"],
                        boundary_evidence=ordinary["ref"]), root)
                    self.assertEqual(code, 0, report)
                    acceptance = save(prefix+"acceptance.json", report)
                    persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                    index_entry={"result_contract":"result-contract/v1","dispatch_id":did,"agent":agent,
                                 "variant":variant,"result_ref":ret["ref"],"acceptance_ref":acceptance["ref"]}
                    unindexed_plain=(closure_unindexed=="default" and success)
                    shortened_lane=unindexed_plain
                    unindexed_finalization=(full_matrix and (agent=="tester" or review) and success) or shortened_lane or publisher_s2 == "fresh"
                    if not unindexed_finalization:
                        persisted["metadata"]["raw_context"]["agent_outputs"].append(index_entry)
                    resolution_request = {"return": ret, "ordinary_evidence": ordinary, "acceptance": acceptance}
                    if success and variant == "implementer.prepare":
                        persisted["artifacts"]["codebase_preparation_manifest"] = payload["result"]["codebase_preparation_manifest_ref"]
                    elif (success or lifecycle) and variant == "tester.pre":
                        persisted["artifacts"]["pre_test_report"] = payload["result"]["pre_test_report"]["report_ref"]
                        persisted["artifacts"]["base_spec_test_manifest"] = payload["result"]["pre_test_report"]["manifest_ref"]
                    elif (success or ((full_matrix or publisher_s2 == "review_failure") and stage=="TESTING")) and variant == "tester.verify":
                        persisted["artifacts"]["test_report"] = payload["result"]["test_report"]["report_ref"]
                    if agent == "tester" and success:
                        wrong_token = {**persisted, "execution": {**persisted["execution"],
                                       "dispatch_return": {"cycle_token": "superseded"}}}
                        with self.assertRaisesRegex((CheckError, ValueError), "cycle token"):
                            resolve(root, wrong_token, resolution_request)
                    if review and event!="blocked":
                        report_ptr = save(prefix+"review-report.json", payload["result"])
                        persisted["artifacts"]["review_report"] = report_ptr["ref"]
                        resolution_request["review_report"] = report_ptr
                    if active_v6:
                        # Publish ordinary index and artifact changes under the live CAS.
                        original_bytes=(root/state_ref).read_bytes()
                        if stage=="PREPARE_CODEBASE":
                            invalid=copy.deepcopy(persisted)
                            invalid["artifacts"]["test_report"]=prefix+"foreign-stage-output.json"
                            with self.assertRaisesRegex(CheckError,"cannot change artifact slot"):
                                publish_transition(root,state_ref,sha256(original_bytes),
                                    {"candidate":save(prefix+"wrong-stage-artifact.json",invalid)},update=True)
                            self.assertEqual((root/state_ref).read_bytes(),original_bytes)
                        publish_transition(root,state_ref,sha256(original_bytes),{"candidate":save(prefix+"ordinary-update.json",persisted)},update=True)
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                    if open_capture is not None and agent == "tester":
                        open_capture("pre_close", stage, root)
                    before = save(state_ref, persisted)
                    if lifecycle and agent=="tester":
                        if success:
                            report_path=root/payload["result"]["pre_test_report" if variant=="tester.pre" else "test_report"]["report_ref"]
                            raw_report=report_path.read_bytes()
                            if tester_facade:
                                # The actual close publisher must retain the
                                # exact claim/boundary and never mark absent
                                # or stale report evidence as delivered.
                                original_knowledge=copy.deepcopy(persisted["execution"]["project_knowledge"])
                                original_outputs=copy.deepcopy(persisted["metadata"]["raw_context"]["agent_outputs"])
                                for missing in (True,False):
                                    try:
                                        if missing:
                                            report_path.unlink()
                                        else:
                                            report_path.write_bytes(raw_report.replace(token.encode(),b"superseded-fixture-token"))
                                        waiting=stage_tool("close",expected=3)
                                        self.assertFalse(waiting["delivered"],waiting)
                                        self.assertEqual(waiting["delivery_diagnostic"]["code"],
                                            "missing_canonical_report" if missing else "canonical_report_cycle_mismatch")
                                        self.assertEqual(waiting["delivery_diagnostic"]["expected_cycle_token"],token)
                                        self.assertFalse(waiting["delivery_diagnostic"]["retry_safe"])
                                        self.assertFalse(waiting["delivery_diagnostic"]["transition_authorized"])
                                        self.assertTrue(waiting["delivery_diagnostic"]["expected_constraint"])
                                        persisted=json.loads((root/state_ref).read_bytes())
                                        self.assertEqual(persisted["execution"]["project_knowledge"],original_knowledge)
                                        self.assertEqual(persisted["metadata"]["raw_context"]["agent_outputs"],original_outputs)
                                        self.assertNotIn("delivered_report",persisted["execution"]["dispatch_return"])
                                    finally:
                                        report_path.write_bytes(raw_report)
                                before=save(state_ref,persisted)
                                # A current token in the other phase's report
                                # is not delivery of the canonical phase slot.
                                other=root/(folder+("test-report.json" if variant=="tester.pre" else "pre-test-report.md"))
                                prior_other=other.read_bytes() if other.exists() else None
                                try:
                                    report_path.unlink()
                                    other.write_bytes(canonical_bytes({"cycle_token":token}) if variant=="tester.pre"
                                        else ("\x60\x60\x60yaml\npre_test_report:\n  cycle_token: "+token+"\n\x60\x60\x60\n").encode())
                                    refused=stage_tool("close",expected=1)
                                    self.assertFalse(refused["runtime_updated"],refused)
                                    self.assertFalse(refused["delivered"],refused)
                                    self.assertEqual(refused["delivery_diagnostic"]["code"],"canonical_report_phase_mismatch")
                                    self.assertEqual((root/state_ref).read_bytes(),canonical_bytes(persisted))
                                finally:
                                    report_path.write_bytes(raw_report)
                                    if prior_other is None:
                                        other.unlink(missing_ok=True)
                                    else:
                                        other.write_bytes(prior_other)
                                if variant=="tester.pre":
                                    manifest_path=root/manifest["ref"]
                                    original_manifest_bytes=manifest_path.read_bytes()
                                    try:
                                        manifest_path.unlink()
                                        refused=stage_tool("close",expected=1)
                                        self.assertFalse(refused["runtime_updated"],refused)
                                        self.assertEqual(refused["delivery_diagnostic"]["code"],"missing_pre_manifest")
                                        self.assertFalse(refused["delivery_diagnostic"]["retry_safe"])
                                        self.assertFalse(refused["validation_diagnostic"]["transition_authorized"])
                                        self.assertEqual((root/state_ref).read_bytes(),canonical_bytes(persisted))
                                    finally:
                                        manifest_path.write_bytes(original_manifest_bytes)
                                    try:
                                        report_path.write_bytes(raw_report.replace(manifest["ref"].encode(),
                                            (folder+"foreign-manifest.json").encode()))
                                        refused=stage_tool("close",expected=1)
                                        self.assertFalse(refused["runtime_updated"],refused)
                                        self.assertEqual(refused["delivery_diagnostic"]["code"],"pre_manifest_ref_mismatch")
                                        self.assertEqual((root/state_ref).read_bytes(),canonical_bytes(persisted))
                                    finally:
                                        report_path.write_bytes(raw_report)
                                    # A required but omitted/null manifest reference
                                    # is distinct from a non-null foreign alias.
                                    for absent in (b"", b"  manifest_ref: null\n"):
                                        try:
                                            report_path.write_bytes(raw_report.replace(
                                                ("  manifest_ref: "+manifest["ref"]+"\n").encode(),absent))
                                            refused=stage_tool("close",expected=1)
                                            self.assertFalse(refused["runtime_updated"],refused)
                                            self.assertFalse(refused["delivered"],refused)
                                            self.assertEqual(refused["delivery_diagnostic"]["code"],"missing_pre_manifest_ref")
                                            self.assertEqual(refused["delivery_diagnostic"]["expected_manifest_ref"],manifest["ref"])
                                            self.assertEqual((root/state_ref).read_bytes(),canonical_bytes(persisted))
                                        finally:
                                            report_path.write_bytes(raw_report)
                                else:
                                    # Missing POST output evidence is a refusal,
                                    # not proof of successful case execution.
                                    case_path=root/post_case_evidence["ref"]
                                    case_bytes=case_path.read_bytes()
                                    try:
                                        case_path.unlink()
                                        refused=stage_tool("close",expected=1)
                                        self.assertFalse(refused["runtime_updated"],refused)
                                        self.assertFalse(refused["delivered"],refused)
                                        self.assertEqual((root/state_ref).read_bytes(),canonical_bytes(persisted))
                                    finally:
                                        case_path.write_bytes(case_bytes)
                            if variant=="tester.pre":
                                invalid=raw_report.replace(b"blockers: []",b"blockers:\n    - classification: unknown\n      detail: fixture blocker")
                            else:
                                bad=json.loads(raw_report)
                                bad["failures"]=[{"case_id":"VP-001","classification":"production_code","probable_cause":"fixture failure"}]
                                invalid=json.dumps(bad).encode()
                            report_path.write_bytes(invalid)
                            try:
                                failed_close=stage_tool("close",expected=1)
                                self.assertFalse(failed_close["runtime_updated"])
                                self.assertEqual(sha256((root/state_ref).read_bytes()),before["sha256"])
                            finally:
                                report_path.write_bytes(raw_report)
                            if variant=="tester.pre" and incident_close:
                                # Own subTest: a red diagnostic must not abort the rest of the lifecycle.
                                with self.subTest(obligation="PRE-O-014 incident close"):
                                    CandidateIntegrationTests.close_refuses_incident_fixture(self,root,state_ref,folder,report_path,raw_report,stage_tool)
                        if tester_facade and success:
                            # Use the real close implementation and state
                            # publication, injecting faults only at its CAS.
                            import tester_stage as close_impl
                            def actual_close():
                                code,stdout,stderr=run_tester_stage(
                                    ["close","--root",str(root),"--workflow-id",workflow,
                                     *(() if active_v6 else ("--candidate-v6",))])
                                return code,json.loads(stdout)
                            original_state_bytes=(root/state_ref).read_bytes()
                            original_commit=close_impl.commit_candidate
                            fault_path=root/(manifest["ref"] if variant=="tester.pre" else post_case_evidence["ref"])
                            fault_bytes=fault_path.read_bytes()
                            def drift_before_seal(*args,**kwargs):
                                fault_path.write_bytes(fault_bytes+b" ")
                                return original_commit(*args,**kwargs)
                            try:
                                with patch.object(close_impl,"commit_candidate",side_effect=drift_before_seal):
                                    code,refused=actual_close()
                                self.assertEqual(code,1,refused)
                                self.assertFalse(refused["runtime_updated"])
                                self.assertFalse(refused["delivered"],refused)
                                self.assertEqual(refused["stage_return"]["verdict"],"delivered")
                                self.assertEqual((root/state_ref).read_bytes(),original_state_bytes)
                            finally:
                                fault_path.write_bytes(fault_bytes)
                            with patch.object(close_impl,"replace_locked",side_effect=OSError("tester close pre-CAS fault")):
                                code,refused=actual_close()
                            self.assertEqual(code,1,refused)
                            self.assertFalse(refused["runtime_updated"],refused)
                            self.assertFalse(refused["delivered"],refused)
                            self.assertEqual((root/state_ref).read_bytes(),original_state_bytes)
                            original_replace=close_impl.replace_locked
                            def lost_ack(*args,**kwargs):
                                original_replace(*args,**kwargs)
                                raise OSError("tester close post-CAS acknowledgement fault")
                            with patch.object(close_impl,"replace_locked",side_effect=lost_ack):
                                code,refused=actual_close()
                            self.assertEqual(code,1,refused)
                            # No acknowledgement in the response, but actual
                            # persisted state is authoritative after lost ack.
                            self.assertFalse(refused["runtime_updated"],refused)
                            self.assertFalse(refused["delivered"],refused)
                            self.assertEqual(refused["stage_return"]["verdict"],"delivered")
                            committed_close=json.loads((root/state_ref).read_bytes())
                            self.assertEqual(committed_close["execution"]["project_knowledge"],original_knowledge)
                            self.assertEqual(committed_close["execution"]["dispatch_return"]["last_verdict"],"delivered")
                            close_pin=copy.deepcopy(committed_close["execution"]["dispatch_return"])
                            returned_at=committed_close["execution"]["stage_clock"]["returned_at"]
                        closed_stage=stage_tool("close")
                        self.assertTrue(closed_stage["delivered"])
                        persisted=json.loads((root/state_ref).read_text(encoding="utf-8"))
                        if tester_facade:
                            delivery=persisted["execution"]["dispatch_return"]
                            self.assertNotIn("delivery_revision",delivery)
                            self.assertIn("delivery_dependencies",delivery)
                            self.assertEqual(delivery["delivery_dependencies"]["plan"],delivery["plan"])
                            if success:
                                self.assertEqual(delivery["delivered_report"],close_pin["delivered_report"])
                                for key in ("delivery_dependencies","delivery_revision"):
                                    self.assertEqual(delivery.get(key),close_pin.get(key))
                                self.assertEqual(persisted["execution"]["stage_clock"]["returned_at"],returned_at)
                        if legacy_tester_seal:
                            # Simulate a persisted pre-upgrade close in the
                            # isolated fixture, not a live API that drops pins.
                            delivery=persisted["execution"]["dispatch_return"]
                            self.assertIn("delivery_dependencies",delivery)
                            delivery.pop("delivery_dependencies")
                            saved_report=copy.deepcopy(delivery["delivered_report"])
                            saved_returned=persisted["execution"]["stage_clock"]["returned_at"]
                            save(state_ref,persisted)
                            repeated=stage_tool("close")
                            self.assertTrue(repeated["delivered"],repeated)
                            persisted=json.loads((root/state_ref).read_bytes())
                            self.assertNotIn("delivery_dependencies",persisted["execution"]["dispatch_return"])
                            self.assertEqual(persisted["execution"]["dispatch_return"]["delivered_report"],saved_report)
                            self.assertEqual(persisted["execution"]["stage_clock"]["returned_at"],saved_returned)
                        sealed=persisted["execution"]["dispatch_return"]["delivered_report"]
                        self.assertEqual(sealed["sha256"],sha256((root/sealed["ref"]).read_bytes()))
                        self.assertEqual((root/(folder+"core-artifact-"+sealed["sha256"]+".bin")).read_bytes(),(root/sealed["ref"]).read_bytes())
                        before=save(state_ref,persisted)
                    if lifecycle and review and event!="blocked":
                        bad=save(prefix+"wrong-review-report.json",{"review_findings":[]})
                        wrong=copy.deepcopy(persisted)
                        if unindexed_finalization:
                            # Isolate the report-projection guard on a private
                            # comparison state; never publish this index.
                            wrong["metadata"]["raw_context"]["agent_outputs"].append(index_entry)
                        wrong["artifacts"]["review_report"]=bad["ref"]
                        with self.assertRaisesRegex(CheckError,"differs from actual structured return"):
                            resolve(root,wrong,{**resolution_request,"review_report":bad},review=True)
                    if foreign_scope and stage=="IMPLEMENTATION":
                        foreign=root/"src/foreign.py"
                        foreign.parent.mkdir(parents=True,exist_ok=True)
                        foreign.write_bytes(b"foreign\n")
                        original=(root/state_ref).read_bytes()
                        try:
                            resolve(root,persisted,resolution_request,review=review)
                        except CheckError as error:
                            self.assertEqual(foreign.read_bytes(),b"foreign\n")
                            return str(error),original,(root/state_ref).read_bytes()
                        self.fail("settlement accepted a foreign out-of-scope change")
                    # Resolve a provisional copy solely for fixture comparison.
                    # Actual finalization must create its own checker/index.
                    comparison_state=persisted
                    if unindexed_finalization:
                        comparison_state=copy.deepcopy(persisted)
                        comparison_state["metadata"]["raw_context"]["agent_outputs"].append(index_entry)
                    resolved = resolve(root, comparison_state, resolution_request, review=review)
                    resolution = dict(resolved["resolution"])
                    if not review:
                        resolution_request["receipt"] = save(prefix+"receipt.json", resolved["receipt"])
                        resolution["receipt"] = resolution_request["receipt"]
                    resolution_request["resolution"] = save(prefix+"resolution.json", resolution)
                    old_cycle=persisted["execution"]["review_cycle"]
                    if publisher_s2 == "fresh" or (publisher_s2 in ("indexed", "failure") and stage == "IMPLEMENTATION") or shortened_lane or (full_matrix and (agent=="tester" or review)) or (advisor_only and review) or (stop_indexed and stage=="IMPLEMENTATION"):
                        # W03e: tester close and review artifact validation remain
                        # independent of the single index/resolution CAS.
                        if shortened_lane:
                            # W05a.2b: the actual native return omits only identity.
                            # Keep the original complete fixture for comparison above.
                            identity_fields=("result_contract","variant","invocation_kind","dispatch_id",
                                             "agent","executor_agent","workflow_id","current_state",
                                             "bundle_sha256","prompt_sha256")
                            shortened={k:v for k,v in payload.items() if k not in identity_fields}
                            ret=save(ret["ref"],shortened)
                            legacy_code,legacy_report,_=build_report(argparse.Namespace(dispatch=dispatch_ref["ref"],
                                result=ret["ref"],boundary_evidence=ordinary["ref"],
                                ),root)
                            self.assertNotEqual(legacy_code,0)
                            if stage=="PREPARE_CODEBASE" and closure_unindexed in ("all","default"):
                                # W05b: raw reference only, exact canonical compile
                                # facts from the approved manifest; no inline duplicate.
                                shortened["result"]={k:v for k,v in shortened["result"].items()
                                                     if k!="compile_validation"}
                                shortened["result"]["compile_validation_ref"]=compile
                                ret=save(ret["ref"],shortened)
                        final_request={"boundary":active,"return":ret,"ordinary_evidence":ordinary}
                        if not unindexed_finalization:
                            final_request["acceptance"]=acceptance
                        if review and "review_report" in resolution_request:
                            final_request["review_report"]=resolution_request["review_report"]
                        original_state=(root/state_ref).read_bytes()
                        original_index=copy.deepcopy(persisted["metadata"]["raw_context"]["agent_outputs"])
                        # Before the first resolution the history key is absent;
                        # preparation may also precede any tester delivery.
                        original_history=copy.deepcopy(persisted["execution"]["project_knowledge"].get("boundary_history",[]))
                        original_delivery_present="dispatch_return" in persisted["execution"]
                        original_delivery=copy.deepcopy(persisted["execution"].get("dispatch_return"))
                        original_advisor=copy.deepcopy(persisted["execution"].get("advisor_reconciliation"))
                        if unindexed_finalization:
                            self.assertFalse(any(e.get("dispatch_id")==did for e in original_index))
                        if publisher_s2 in ("fresh", "indexed") and not review:
                            dependency = (manifest["ref"] if variant == "tester.pre" else
                                          post_case_evidence["ref"] if variant == "tester.verify" else
                                          report_ptr["ref"] if review else None)
                            self.publisher_s2_final_checks(root, state_ref, final_request, resolution_request,
                                payload, stage, active, claim, source, dependency)
                        if tester_facade and agent=="tester" and success:
                            # Semantically unchanged JSON is still a different
                            # dependency revision. Neither close retry nor
                            # core finalization may silently adopt it.
                            dependency_path=root/(manifest["ref"] if variant=="tester.pre" else post_case_evidence["ref"])
                            dependency_bytes=dependency_path.read_bytes()
                            try:
                                dependency_path.write_bytes(dependency_bytes+b" ")
                                refused=stage_tool("close",expected=1)
                                self.assertFalse(refused["runtime_updated"],refused)
                                self.assertEqual((root/state_ref).read_bytes(),original_state)
                                with self.assertRaisesRegex(CheckError,"dependenc|changed after seal"):
                                    publish_update(root,state_ref,before["sha256"],"finalize-return",final_request)
                                self.assertEqual((root/state_ref).read_bytes(),original_state)
                                from knowledge_finalization import journal_ref
                                self.assertFalse((root/journal_ref(workflow,active)).exists())
                            finally:
                                dependency_path.write_bytes(dependency_bytes)
                        if shortened_lane:
                            malformed=save(prefix+"closure-invalid-return.json",{})
                            with self.assertRaises(CheckError):
                                publish_update(root,state_ref,before["sha256"],"finalize-return",{**final_request,"return":malformed})
                            self.assertEqual((root/state_ref).read_bytes(),original_state)
                            bad_payloads=[{**shortened,"dispatch_id":"foreign-dispatch"},
                                          {k:v for k,v in shortened.items() if k!="result"},
                                          {k:v for k,v in shortened.items() if k!="context_preflight"},
                                          {k:v for k,v in shortened.items() if k!="proposed_event"}]
                            if "compile_validation" in shortened["result"]:
                                bad_payloads.append({**shortened,"result":{k:v for k,v in shortened["result"].items()
                                                                         if k!="compile_validation"}})
                            if "compile_validation_ref" in shortened["result"]:
                                bad_payloads.extend([
                                    {**shortened,"result":{k:v for k,v in shortened["result"].items() if k!="compile_validation_ref"}},
                                    {**shortened,"result":{**shortened["result"],"compile_validation":payload["result"]["compile_validation"]}},
                                    {**shortened,"result":{**shortened["result"],"compile_validation_ref":{**compile,"sha256":"0"*64}}}])
                            for bad_payload in bad_payloads:
                                invalid_return=save(prefix+"closure-invalid-normalized.json",bad_payload)
                                with self.assertRaises(CheckError):
                                    publish_update(root,state_ref,before["sha256"],"finalize-return",
                                                   {**final_request,"return":invalid_return})
                                self.assertEqual((root/state_ref).read_bytes(),original_state)
                        if shortened_lane and stage=="PREPARE_CODEBASE" and closure_unindexed in ("all","default"):
                            # RT-25: manifest repair must happen before journal
                            # preparation, under the same original claim and CAS.
                            manifest_path=root/manifest["ref"]
                            manifest_bytes=manifest_path.read_bytes()
                            original_manifest=json.loads(manifest_bytes)
                            surface=original_manifest["entries"][0]
                            bad_manifests=[
                                ({**original_manifest,"gaps":[{"surface_id":surface["surface_id"],"reason":"duplicate"}]},"duplicate surface_id"),
                                ({**original_manifest,"entries":[{**surface,"signature":"different signature"}]},"Prepared signature differs"),
                                ({**original_manifest,"entries":[]},"missing surface_id"),
                                ({**original_manifest,"entries":[{**surface,"surface_id":"foreign"}]},"unapproved target")]
                            for invalid_manifest,message in bad_manifests:
                                try:
                                    manifest_path.write_bytes(canonical_bytes(invalid_manifest))
                                    with self.assertRaisesRegex(CheckError,message):
                                        publish_update(root,state_ref,before["sha256"],"finalize-return",final_request)
                                    self.assertEqual((root/state_ref).read_bytes(),original_state)
                                finally:
                                    manifest_path.write_bytes(manifest_bytes)
                            compile_path=root/compile["ref"]
                            compile_bytes=compile_path.read_bytes()
                            try:
                                compile_path.write_bytes(canonical_bytes({**payload["result"]["compile_validation"],"commands":["another command"]}))
                                with self.assertRaisesRegex(CheckError,"compile_validation_ref differs"):
                                    publish_update(root,state_ref,before["sha256"],"finalize-return",final_request)
                                self.assertEqual((root/state_ref).read_bytes(),original_state)
                                # The full inline legacy transport must still
                                # enforce exact equality, never prefer stale facts.
                                inline=save(prefix+"legacy-inline-preparation.json",payload)
                                with self.assertRaisesRegex(CheckError,"differing fields commands"):
                                    publish_update(root,state_ref,before["sha256"],"finalize-return",{**final_request,"return":inline})
                                self.assertEqual((root/state_ref).read_bytes(),original_state)
                            finally:
                                compile_path.write_bytes(compile_bytes)
                            from knowledge_finalization import journal_ref
                            self.assertFalse((root/journal_ref(workflow,active)).exists())
                        with self.assertRaises(CheckError):
                            publish_update(root,state_ref,"0"*64,"finalize-return",final_request)
                        self.assertEqual((root/state_ref).read_bytes(),original_state)
                        if shortened_lane and stage=="IMPLEMENTATION":
                            from knowledge_finalization import journal_ref, CONTRACT_V4
                            with patch("knowledge_activation.replace_locked",side_effect=OSError("normalized return pre-CAS fault")):
                                with self.assertRaises(OSError):
                                    publish_update(root,state_ref,before["sha256"],"finalize-return",final_request)
                            self.assertEqual((root/state_ref).read_bytes(),original_state)
                            normalized_journal_path=root/journal_ref(workflow,active)
                            normalized_journal_bytes=normalized_journal_path.read_bytes()
                            self.assertEqual(json.loads(normalized_journal_bytes)["contract"],CONTRACT_V4)
                            self.assertEqual(recovery_status(root,persisted)["finalization"]["status"],"prepared")
                        if stop_indexed and stage=="IMPLEMENTATION":
                            from knowledge_finalization import journal_ref
                            from check_knowledge_targets import canonical_digest as indexed_stop_digest
                            self.assertTrue(active_v6 and not unindexed_finalization)
                            self.assertTrue(any(e.get("dispatch_id")==did for e in original_index))
                            with patch("knowledge_activation.replace_locked",side_effect=OSError("bound indexed pre-CAS fault")):
                                with self.assertRaises(OSError):
                                    publish_update(root,state_ref,before["sha256"],"finalize-return",final_request)
                            self.assertEqual((root/state_ref).read_bytes(),original_state)
                            journal_path=root/journal_ref(workflow,active)
                            journal_bytes=journal_path.read_bytes()
                            observed=recovery_status(root,persisted)
                            self.assertEqual(observed["finalization"]["status"],"prepared")
                            self.assertIsNotNone(observed["indexed_return_recovery"])
                            kstop=persisted["execution"]["project_knowledge"]
                            confirmation=save(prefix+"indexed-stop-confirmation.json",{
                                "contract":"knowledge-core-outstanding-stop-confirmation/v1",
                                "workflow_id":workflow,"decision":"cancel","from_state":stage,
                                "state_sha256":before["sha256"],
                                "history_digest":indexed_stop_digest(persisted["history"]),
                                "intent":kstop["intent"],"boundary":active,"claim":claim,
                                "attempt_id":boundary["attempt_id"],
                                "user_message":"Explicit fixture stop with original indexed return"})
                            stopped=publish_update(root,state_ref,before["sha256"],"request-stop",
                                                   {"boundary":active,"confirmation":confirmation})
                            self.assertEqual(stopped["outcome"],"stop_fenced")
                            self.assertFalse(stopped["release_authorized"])
                            self.assertEqual((root/state_ref).read_bytes(),original_state)
                            self.assertEqual(journal_path.read_bytes(),journal_bytes)
                            self.assertEqual(recovery_status(root,persisted)["stop_fence"],stopped["stop_fence"])
                            self.assertEqual((root/state_ref).read_bytes(),original_state)
                        if stage=="PRE_IMPLEMENT_TESTING" and success:
                            with patch("knowledge_activation.replace_locked",side_effect=OSError("tester pre-CAS fault")):
                                with self.assertRaises(OSError):
                                    publish_update(root,state_ref,before["sha256"],"finalize-return",final_request)
                            self.assertEqual((root/state_ref).read_bytes(),original_state)
                            self.assertEqual(recovery_status(root,persisted)["finalization"]["status"],"prepared")
                            hold_request={"boundary":active,"reason":"fixture prepared publication interrupted"}
                            held=publish_update(root,state_ref,before["sha256"],"record-finalization-hold",hold_request)
                            self.assertFalse(held["release_authorized"])
                            self.assertEqual((root/state_ref).read_bytes(),original_state)
                            held_value=json.loads((root/held["audit"]["ref"]).read_bytes())
                            self.assertEqual(held_value["index_rows"],[] if unindexed_finalization else [index_entry])
                            self.assertEqual(held_value["prepared_finalization"]["status"],"prepared")
                            self.assertEqual(publish_update(root,state_ref,before["sha256"],"record-finalization-hold",hold_request),held)
                            for competing in ("commit","record-partial","interrupted"):
                                with self.assertRaisesRegex(CheckError,"Prepared finalization blocks"):
                                    publish_update(root,state_ref,before["sha256"],competing,resolution_request)
                                self.assertEqual((root/state_ref).read_bytes(),original_state)
                        if stage=="TESTING" and success:
                            report_file=root/original_delivery["delivered_report"]["ref"]
                            original_report=report_file.read_bytes()
                            from knowledge_activation import _temporary as stage_finalization_bytes
                            def change_report_after_stage(parent,raw):
                                temp=stage_finalization_bytes(parent,raw)
                                report_file.write_bytes(original_report+b" ")
                                return temp
                            try:
                                with patch("knowledge_activation._temporary",side_effect=change_report_after_stage):
                                    with self.assertRaises(CheckError):
                                        publish_update(root,state_ref,before["sha256"],"finalize-return",final_request)
                            finally:
                                report_file.write_bytes(original_report)
                            self.assertEqual((root/state_ref).read_bytes(),original_state)
                        if review and event=="blocked":
                            hold_request={"boundary":active,"reason":"fixture indexed reviewer interrupted"}
                            held=publish_update(root,state_ref,before["sha256"],"record-indexed-hold",hold_request)
                            self.assertFalse(held["release_authorized"])
                            held_value=json.loads((root/held["audit"]["ref"]).read_bytes())
                            self.assertEqual(held_value["review_readiness"],boundary["readiness"])
                            self.assertEqual((root/state_ref).read_bytes(),original_state)
                        if review and event!="blocked":
                            without_report={k:v for k,v in final_request.items() if k!="review_report"}
                            with self.assertRaisesRegex(CheckError,"exact review report pointer"):
                                publish_update(root,state_ref,before["sha256"],"finalize-return",without_report)
                            self.assertEqual((root/state_ref).read_bytes(),original_state)
                            if publisher_s2 in ("fresh", "indexed"):
                                self.publisher_s2_final_checks(root, state_ref, final_request, resolution_request,
                                    payload, stage, active, claim, source, report_ptr["ref"])
                            # Simulate lost acknowledgment after atomic reviewer
                            # cycle/index/history replacement.
                            with patch("knowledge_activation._sync_dir",side_effect=OSError("review post-CAS fault")):
                                with self.assertRaises(OSError):
                                    publish_update(root,state_ref,before["sha256"],"finalize-return",final_request)
                            committed_bytes=(root/state_ref).read_bytes()
                            self.assertNotEqual(committed_bytes,original_state)
                            result=publish_update(root,state_ref,sha256(committed_bytes),"finalize-return",final_request)
                            self.assertEqual(result["outcome"],"already_committed")
                        else:
                            result=publish_update(root,state_ref,before["sha256"],"finalize-return",final_request)
                        after=(root/state_ref).read_bytes()
                        published=json.loads(after)
                        new_entry={**index_entry,"acceptance_ref":result["acceptance"]["ref"]}
                        expected_index=original_index+([new_entry] if unindexed_finalization else [])
                        self.assertEqual(published["metadata"]["raw_context"]["agent_outputs"],expected_index)
                        self.assertEqual("dispatch_return" in published["execution"],original_delivery_present)
                        self.assertEqual(published["execution"].get("dispatch_return"),original_delivery)
                        self.assertEqual(published["execution"].get("advisor_reconciliation"),original_advisor)
                        if review:
                            self.assertEqual(published["execution"]["review_cycle"],old_cycle+(1 if event!="blocked" else 0))
                            expected_review=copy.deepcopy(resolved["review"])
                            if expected_review is not None and shortened_lane:
                                # The comparison used the full envelope; the
                                # committed review must pin the actual raw bytes.
                                expected_review["return"]=final_request["return"]
                            self.assertEqual(published["execution"]["project_knowledge"]["review"],expected_review)
                        self.assertEqual(published["execution"]["project_knowledge"]["boundary_history"],
                                         original_history+[result["resolution"]])
                        if unindexed_finalization:
                            self.assertEqual(json.loads((root/result["acceptance"]["ref"]).read_bytes()),report)
                        else:
                            self.assertEqual(result["acceptance"],acceptance)
                        self.assertFalse(result["retry_safe"])
                        with patch("knowledge_activation.replace_locked",side_effect=AssertionError("finalization replay cannot replace state")):
                            replay=publish_update(root,state_ref,sha256(after),"finalize-return",final_request)
                        self.assertEqual(replay["outcome"],"already_committed")
                        self.assertEqual(replay["resolution"],result["resolution"])
                        self.assertEqual((root/state_ref).read_bytes(),after)
                        if publisher_s2 and stage == "IMPLEMENTATION":
                            self.assertIsNone(published["execution"]["project_knowledge"].get("dispatch_claim"))
                            self.assertIsNone(published["execution"]["project_knowledge"].get(
                                "expected_review" if review else "outstanding_boundary"))
                            self.assertEqual(len([row for row in published["metadata"]["raw_context"]["agent_outputs"]
                                                  if row.get("dispatch_id") == did]), 1)
                            for scenario in ("stale_preimage", "altered_committed_replay"):
                                with self.subTest(publisher_s2_replay=scenario, stage=stage):
                                    replay_request = final_request
                                    replay_digest = before["sha256"]
                                    if scenario == "altered_committed_replay":
                                        replay_digest = sha256(after)
                                        alias = save(prefix+"publisher-s2-replay-alias.json",payload)
                                        replay_request = {**final_request, "return": alias}
                                    with self.assertRaises(CheckError):
                                        publish_update(root,state_ref,replay_digest,"finalize-return",replay_request)
                                    self.assertEqual((root/state_ref).read_bytes(),after)
                        resolution_request.update(acceptance=result["acceptance"],receipt=result["receipt"],resolution=result["resolution"])
                        resolution_request["return"]=final_request["return"]
                        resolution=json.loads((root/result["resolution"]["ref"]).read_bytes())
                        if legacy_tester_seal and agent=="tester" and success:
                            receipt=json.loads((root/result["receipt"]["ref"]).read_bytes())
                            deps=receipt["stage_dependencies"]
                            self.assertNotIn("plan",deps)
                            self.assertNotIn("report_evidence",deps)
                            self.assertIn("manifest" if variant=="tester.pre" else "case_evidence",deps)
                        if tester_facade and agent=="tester" and success and variant=="tester.verify":
                            self.assertIn({"original":post_case_evidence,"snapshot":{
                                "ref":folder+"core-artifact-"+post_case_evidence["sha256"]+".bin",
                                "sha256":post_case_evidence["sha256"]}},resolution["artifact_snapshots"])
                        journal=json.loads((root/result["journal"]["ref"]).read_bytes())
                        # W05a.2a: actual fresh protected finalization and
                        # replay retain deterministic metadata, not new facts.
                        from knowledge_finalization import CONTRACT, CONTRACT_V4, verify_committed
                        if unindexed_plain:
                            from check_result_contract import extract_payload
                            from knowledge_core import pointer as original_pointer
                            from knowledge_delivery_revision import snapshot_ref
                            raw_snapshot=snapshot_ref(workflow,resolution["return"]["sha256"])
                            saved_raw=original_pointer(root,workflow,raw_snapshot,json=False)
                            raw_payload,raw_errors=extract_payload(saved_raw.decode("utf-8-sig"))
                            self.assertFalse(raw_errors)
                            ref_only=shortened_lane and stage=="PREPARE_CODEBASE" and closure_unindexed in ("all","default")
                            self.assertEqual(journal["contract"],CONTRACT_V4)
                            if shortened_lane and stage=="IMPLEMENTATION":
                                self.assertEqual(normalized_journal_path.read_bytes(),normalized_journal_bytes)
                            expected_projection={
                                "contract":"knowledge-normalized-return/v3",
                                "dispatch":boundary["dispatch"],
                                "claim":resolution["claim"],"raw_return":resolution["return"],
                                "raw_snapshot":raw_snapshot,
                                "envelope":{**(payload if shortened_lane else raw_payload),"executor_agent":dispatch["agent"]}}
                            expected_projection.update(ordinary_snapshot=snapshot_ref(workflow,resolution["diagnostic"]["sha256"]),
                                                       acceptance_snapshot=snapshot_ref(workflow,resolution["acceptance"]["sha256"]))
                            if ref_only:
                                expected_projection["compile_evidence"]={"original":compile,"snapshot":snapshot_ref(workflow,compile["sha256"])}
                            self.assertEqual(journal["normalized_return"],expected_projection)
                            if shortened_lane:
                                self.assertEqual(raw_payload,shortened)
                                self.assertNotIn("dispatch_id",raw_payload)
                                self.assertEqual(journal["normalized_return"]["envelope"]["dispatch_id"],did)
                            self.assertEqual((root/final_request["return"]["ref"]).read_bytes(),saved_raw)
                            self.assertEqual(verify_committed(root,workflow,boundary,resolution,historical=True),journal)
                            forged=copy.deepcopy(journal)
                            forged["normalized_return"]["envelope"]["dispatch_id"]="forged"
                            def forged_pointer(*args,**kwargs):
                                if args[2]==resolution["finalization_journal"]:
                                    return forged
                                return original_pointer(*args,**kwargs)
                            with patch("knowledge_core.pointer",side_effect=forged_pointer):
                                with self.assertRaisesRegex(CheckError,"differs from prepared finalization journal"):
                                    verify_committed(root,workflow,boundary,resolution,historical=True)
                            self.assertEqual((root/state_ref).read_bytes(),after)
                        else:
                            self.assertEqual(journal["contract"],CONTRACT)
                            self.assertNotIn("normalized_return",journal)
                    else:
                        result = publish_update(root, state_ref, before["sha256"],
                            "review-commit" if review else "commit", resolution_request)
                    self.assertIs(result["ordinary_success"], success and event not in ("findings_found","test_artifact_failure"))
                    self.assertFalse(result["transition_authorized"])
                    persisted = json.loads((root / state_ref).read_text(encoding="utf-8"))
                    self.assertEqual(persisted["current_state"], stage)
                    if ((publisher_s2 == "review" and stage == "PRE_IMPLEMENT_TESTING")
                            or (publisher_s2 == "review_failure" and stage == "TESTING")):
                        # Probe the real entry boundary: normal transition publication
                        # cannot produce CODE_REVIEW with either negative lineage.
                        # Do not forge a review-stage history to reach prepare's later fence.
                        from knowledge_core import latest, pointer, closed as settled_closed
                        from knowledge_result_lineage import committed_payload
                        from knowledge_transition import transition_edge
                        original_state = (root/state_ref).read_bytes()
                        knowledge = persisted["execution"]["project_knowledge"]
                        records = settled_closed(root, workflow, knowledge)
                        latest_boundary, latest_resolution = records[-1]
                        last, receipt = latest(root, workflow, knowledge)
                        self.assertEqual(latest_boundary["state"], stage)
                        self.assertEqual(last, latest_resolution["receipt"])
                        self.assertEqual(receipt, pointer(root, workflow, last))
                        actual_payload, issues = committed_payload(root, workflow, latest_boundary, latest_resolution)
                        self.assertEqual(issues, [])
                        with self.subTest(publisher_s2_review_entry=stage):
                            if stage == "PRE_IMPLEMENT_TESTING":
                                self.assertEqual(latest_resolution["outcome"], "accepted")
                                self.assertEqual(actual_payload["proposed_event"], "baseline_ready")
                                self.assertFalse(any(b["state"] == "TESTING" for b, _ in records))
                                with self.assertRaisesRegex(CheckError, "^Event/target not uniquely defined in authoritative state model$") as refused:
                                    transition_edge(root, persisted, "tests_passed", "CODE_REVIEW")
                            else:
                                self.assertEqual(latest_resolution["outcome"], "failed")
                                self.assertFalse(result["ordinary_success"])
                                self.assertEqual(actual_payload["proposed_event"], "testing_blocked")
                                delivered = pointer(root, workflow, receipt["tester_delivery"])
                                self.assertEqual(delivered["status"], "blocked")
                                self.assertEqual(delivered["failures"][0]["classification"], "environment_or_tooling")
                                with self.assertRaisesRegex(CheckError, "^Ordinary accepted return differs from proposed event$") as refused:
                                    advance("tests_passed", "CODE_REVIEW")
                            self.assertEqual(refused.exception.code, "candidate_transition_invalid")
                            self.assertEqual((root/state_ref).read_bytes(), original_state)
                        if stage == "TESTING":
                            return
                    if publisher_s2 and (review or (publisher_s2 in ("indexed", "failure") and stage == "IMPLEMENTATION")):
                        if review:
                            self.assertEqual(persisted["execution"]["review_cycle"], 1)
                        elif publisher_s2 == "failure":
                            self.assertFalse(result["ordinary_success"])
                            self.assertIsNone(persisted["execution"]["project_knowledge"].get("outstanding_boundary"))
                        return
                    if logical_staging and not review and intent["knowledge_intent"]["staging_schedule"] is not None:
                        committed=json.loads((root/resolution_request["receipt"]["ref"]).read_bytes())
                        self.assertIn("unit_debt",committed)
                        if stage=="PRE_IMPLEMENT_TESTING":
                            self.assertEqual(committed["unit_debt"]["disposition"],"deferred")
                            self.assertTrue(committed["pending"])
                            if capture_pre_revision and visits[stage]>1:
                                migrated=json.loads((root/req["plan_check"]["ref"]).read_bytes())["unit_revision"]
                                self.assertEqual(committed["unit_debt"]["migration_digest"],canonical_digest(migrated))
                                self.assertEqual(committed["unit_debt"]["pending_before"],
                                                 migrated["logical_debt_migration"]["pending"])
                        elif stage=="IMPLEMENTATION":
                            if early_unit:
                                self.assertEqual(committed["unit_debt"]["disposition"],"deferred")
                                self.assertTrue(committed["pending"])
                                self.assertIn("execution_unit_completion",committed)
                                if logical_staging is True:
                                    from knowledge_execution_units import partial_unit_frontier
                                    state_bytes=(root/state_ref).read_bytes()
                                    frontier=partial_unit_frontier(root,persisted)
                                    self.assertFalse(frontier["revision_authorized"])
                                    self.assertFalse(frontier["transition_authorized"])
                                    self.assertEqual(frontier["accepted_unit_receipts"],{"TASK-001":resolution_request["receipt"]})
                                    self.assertEqual(frontier["unfinished_required_units"],["TASK-002"])
                                    self.assertEqual(frontier["unit_attempts"]["TASK-001"]["remaining_original_attempts"],0)
                                    self.assertEqual(frontier["unit_attempts"]["TASK-002"]["consumed_attempts"],0)
                                    self.assertEqual(frontier["pending"],committed["unit_debt"]["pending_after"])
                                    self.assertEqual((root/state_ref).read_bytes(),state_bytes)
                                    path=root/source
                                    original=path.read_bytes()
                                    try:
                                        path.write_bytes(original+b"# uncommitted frontier drift")
                                        with self.assertRaises(CheckError):
                                            partial_unit_frontier(root,persisted)
                                        self.assertEqual((root/state_ref).read_bytes(),state_bytes)
                                    finally:
                                        path.write_bytes(original)
                                if logical_staging=="skip_frontier":
                                    skip_predecessor=resolution_request["receipt"]
                                    skip_identity=committed["execution_unit_completion"]["snapshot"][source]
                                before=(root/state_ref).read_bytes()
                                with self.assertRaises(CheckError):
                                    advance("implementation_ready","TESTING")
                                self.assertEqual((root/state_ref).read_bytes(),before)
                                retry={**dispatch,"dispatch_id":did+"-redispatch"}
                                with self.assertRaises(CheckError):
                                    prepare(root,persisted,{"dispatch":save(prefix+"redispatch.json",retry),
                                                           "allowed_paths":[source]})
                                continue
                            if early_peer:
                                self.assertEqual(committed["unit_debt"]["disposition"],"deferred")
                                self.assertTrue(committed["pending"])
                                self.assertIn("unit_handover",committed)
                                self.assertEqual("execution_unit_completion" in committed,success)
                                before=(root/state_ref).read_bytes()
                                with self.assertRaises(CheckError):
                                    advance("implementation_ready","TESTING")
                                self.assertEqual((root/state_ref).read_bytes(),before)
                                if not success:
                                    writer_dispatch={**dispatch,"dispatch_id":did+"-premature-writer","execution_unit_id":"TASK-002"}
                                    with self.assertRaises(CheckError):
                                        prepare(root,persisted,{"dispatch":save(prefix+"premature-writer-after-fail.json",writer_dispatch),
                                                               "allowed_paths":[expanded_source]+knowledge_paths})
                                    self.assertEqual((root/state_ref).read_bytes(),before)
                                continue
                            self.assertEqual(committed["unit_debt"]["disposition"],
                                             "reconciled" if success or post_unit else "writer_failed_pending")
                            self.assertEqual(bool(committed["pending"]),not success and not post_unit)
                            if logical_staging=="shared" or post_unit and not later_first:
                                self.assertIn("unit_handover",committed)
                            if logical_staging=="skip_frontier":
                                if post_unit:
                                    handover=committed["unit_handover"]
                                    self.assertEqual(handover["predecessors"],{source:skip_predecessor})
                                    self.assertEqual(handover["before"],{source:skip_identity})
                                    self.assertNotEqual(handover["after"],handover["before"])
                                    skip_identity=handover["after"][source]
                                else:
                                    from knowledge_execution_units import unit_snapshot
                                    self.assertNotIn("unit_handover",committed)
                                    self.assertEqual(unit_snapshot(root,[source]),{source:skip_identity})
                            if not success:
                                self.assertNotIn("execution_unit_completion",committed)
                                before=(root/state_ref).read_bytes()
                                if logical_staging is True:
                                    from knowledge_execution_units import partial_unit_frontier
                                    frontier=partial_unit_frontier(root,persisted)
                                    writer=frontier["unit_attempts"]["TASK-002"]
                                    self.assertEqual(writer["status"],"failed")
                                    self.assertEqual(writer["consumed_attempts"],1)
                                    self.assertEqual(writer["remaining_original_attempts"],1)
                                    self.assertEqual(writer["attempts"][-1]["receipt"],resolution_request["receipt"])
                                    self.assertEqual(frontier["pending"],committed["unit_debt"]["pending_after"])
                                    self.assertEqual((root/state_ref).read_bytes(),before)
                                with self.assertRaises(CheckError):
                                    advance("implementation_ready","TESTING")
                                self.assertEqual((root/state_ref).read_bytes(),before)
                                continue
                            self.assertIn("execution_unit_completion",committed)
                            if (logical_staging in ("post_shared","skip_frontier") and not post_unit
                                    or logical_staging=="same_side" and not later_peer):
                                # Accepted writer or first later owner does not
                                # settle remaining mandatory production work.
                                before=(root/state_ref).read_bytes()
                                with self.assertRaises(CheckError):
                                    advance("implementation_ready","TESTING")
                                self.assertEqual((root/state_ref).read_bytes(),before)
                                continue
                    if revision_debt_probe and success and stage in ("PRE_IMPLEMENT_TESTING","IMPLEMENTATION"):
                        # Exercise the real candidate preflight on the same
                        # aggregate baseline, before and after knowledge writer.
                        # This is read-only and does not rebind/approve a plan.
                        from knowledge_activation import revision_feasibility
                        from knowledge_core import pointer as revision_pointer
                        current_intent=revision_pointer(root,workflow,persisted["execution"]["project_knowledge"]["intent"])
                        before=(root/state_ref).read_bytes()
                        findings=revision_feasibility(root,persisted,current_intent)
                        if stage=="PRE_IMPLEMENT_TESTING":
                            self.assertEqual([x["code"] for x in findings],["staging_schedule_required"])
                            self.assertIn("insufficient unused",findings[0]["detail"])
                        else:
                            self.assertEqual(findings,[])
                        self.assertEqual((root/state_ref).read_bytes(),before)
                    if idle_operational_stage==stage:
                        from check_knowledge_targets import canonical_digest as operational_digest
                        k=persisted["execution"]["project_knowledge"]
                        boundaries=copy.deepcopy(k["boundary_history"])
                        outputs=copy.deepcopy(persisted["metadata"]["raw_context"]["agent_outputs"])
                        self.assertEqual(resolution["outcome"],"accepted")
                        ordinary=copy.deepcopy(persisted)
                        ordinary["execution"]["blocker"]={"resume_target":stage,"reason":"fixture external runner unavailable"}
                        ordinary_update(ordinary,"w01a-operational-blocker")
                        before=(root/state_ref).read_bytes()
                        diagnostic=save(prefix+"operational-diagnostic.json",{"observed":"fixture runner unavailable"})
                        value={"contract":"knowledge-core-operational-blocker/v1","workflow_id":workflow,
                               "from_state":stage,"classification":"environment_or_tooling",
                               "reason":persisted["execution"]["blocker"]["reason"],"state_sha256":sha256(before),
                               "history_digest":operational_digest(persisted["history"]),"intent":k["intent"],
                               "boundary_history_digest":operational_digest(boundaries),"diagnostic":diagnostic}
                        proof=save(prefix+"operational-proof.json",value)
                        with self.assertRaisesRegex(CheckError,"Ordinary accepted return differs from proposed event"):
                            advance("blocked","BLOCKED")
                        stale=save(prefix+"stale-operational-proof.json",{**value,"state_sha256":"0"*64})
                        with self.assertRaisesRegex(CheckError,"differs from exact idle frontier"):
                            advance("blocked","BLOCKED",operational_blocker=stale)
                        with self.assertRaises(CheckError):
                            advance("implementation_ready","TESTING",operational_blocker=proof)
                        advance("blocked","BLOCKED",operational_blocker=proof)
                        self.assertEqual(persisted["execution"]["project_knowledge"]["boundary_history"],boundaries)
                        self.assertEqual(persisted["metadata"]["raw_context"]["agent_outputs"],outputs)
                        advance("resume_implementation","IMPLEMENTATION")
                        self.assertEqual(persisted["execution"]["project_knowledge"]["boundary_history"],boundaries)
                        self.assertEqual(persisted["metadata"]["raw_context"]["agent_outputs"],outputs)
                        # Normal readiness and final completion still use the
                        # original accepted return and existing full gates.
                    if idle_cancel_stage==stage:
                        from knowledge_transition import proposal
                        from check_knowledge_targets import canonical_digest as cancel_history_digest
                        k=persisted["execution"]["project_knowledge"]
                        before=(root/state_ref).read_bytes()
                        outputs=copy.deepcopy(persisted["metadata"]["raw_context"]["agent_outputs"])
                        boundaries=copy.deepcopy(k["boundary_history"])
                        testing=copy.deepcopy(persisted["testing"])
                        debt_receipt=None
                        if logical_staging:
                            self.assertEqual(stage,"PRE_IMPLEMENT_TESTING")
                            debt_receipt=resolution_request["receipt"]
                            debt_raw=(root/debt_receipt["ref"]).read_bytes()
                            debt_value=json.loads(debt_raw)
                            self.assertTrue(debt_value["pending"])
                            self.assertEqual(debt_value["unit_debt"]["disposition"],"deferred")
                            self.assertFalse((root/INDEX).exists())
                            self.assertFalse((root/doc).exists())
                            retained_test=(root/verification).read_bytes()
                        value={"contract":"knowledge-core-user-cancellation/v1","workflow_id":workflow,
                               "from_state":stage,"decision":"cancel","state_sha256":sha256(before),
                               "history_digest":cancel_history_digest(persisted["history"]),"intent":k["intent"],
                               "boundary_history_tail":boundaries[-1:],"user_message":"Fixture user explicitly requests cancellation"}
                        proof=save(prefix+"cancel-confirmation.json",value)
                        with self.assertRaisesRegex(CheckError,"requires explicit cancellation confirmation"):
                            advance("cancelled","CANCELLED")
                        stale=save(prefix+"stale-cancel-confirmation.json",{**value,"state_sha256":"0"*64})
                        with self.assertRaisesRegex(CheckError,"differs from exact idle frontier"):
                            advance("cancelled","CANCELLED",cancel_confirmation=stale)
                        # A retained parent marker must block even with a fresh
                        # user confirmation, without changing the state bytes.
                        path=root/folder/"core-parent-live.json"
                        self.assertFalse(path.exists())
                        path.write_bytes(b"{}")
                        try:
                            with self.assertRaises(CheckError):
                                advance("cancelled","CANCELLED",cancel_confirmation=proof)
                            self.assertEqual((root/state_ref).read_bytes(),before)
                        finally:
                            path.unlink()
                        # Simulate an outstanding core boundary at the proposal
                        # layer; the real publisher also validates persisted state.
                        invalid=copy.deepcopy(persisted)
                        invalid["execution"]["project_knowledge"]["outstanding_boundary"]=active
                        with self.assertRaisesRegex(CheckError,"Resolve outstanding core work"):
                            proposal(root,invalid,{})
                        advance("cancelled","CANCELLED",cancel_confirmation=proof)
                        self.assertEqual(persisted["status"],"cancelled")
                        self.assertEqual(persisted["testing"],testing)
                        self.assertEqual(persisted["metadata"]["raw_context"]["agent_outputs"],outputs)
                        self.assertEqual(persisted["execution"]["project_knowledge"]["boundary_history"],boundaries)
                        self.assertEqual(historical(root,persisted)["resolution_count"],len(boundaries))
                        terminal=(root/state_ref).read_bytes()
                        # The original user evidence is immutable.
                        raw=(root/proof["ref"]).read_bytes()
                        try:
                            (root/proof["ref"]).write_bytes(b"{}")
                            with self.assertRaises(CheckError):
                                historical(root,persisted)
                        finally:
                            (root/proof["ref"]).write_bytes(raw)
                        if debt_receipt:
                            self.assertEqual((root/debt_receipt["ref"]).read_bytes(),debt_raw)
                            self.assertEqual((root/verification).read_bytes(),retained_test)
                            self.assertFalse((root/INDEX).exists())
                            self.assertFalse((root/doc).exists())
                            self.assertIsNone(persisted["execution"]["project_knowledge"]["completion"])
                            remove_git_dir(root/".git")
                            self.assertEqual(historical(root,persisted)["resolution_count"],len(boundaries))
                        return "idle_cancelled"
                    if implementation_refusal_stop and stage=="IMPLEMENTATION":
                        # Reproduce incident B using the actual unprofiled v6
                        # publisher and accepted return, not a fabricated failure.
                        k=persisted["execution"]["project_knowledge"]
                        self.assertNotIn("contract_profile",k)
                        self.assertEqual(resolution["outcome"],"accepted")
                        self.assertEqual(payload["proposed_event"],"implementation_ready")
                        history=copy.deepcopy(k["boundary_history"])
                        outputs=copy.deepcopy(persisted["metadata"]["raw_context"]["agent_outputs"])
                        self.assertIsNone(k.get("outstanding_boundary"))
                        denied_dispatch=copy.deepcopy(dispatch)
                        denied_dispatch["dispatch_id"]="w01a-next-unit"
                        denied={"dispatch":save(prefix+"denied-dispatch.json",denied_dispatch),
                                "allowed_paths":request["allowed_paths"]}
                        with self.assertRaises(CheckError) as error:
                            prepare(root,persisted,denied)
                        self.assertEqual(error.exception.code,"retry_predecessor_invalid")
                        ordinary=copy.deepcopy(persisted)
                        ordinary["execution"]["blocker"]={"resume_target":stage,"reason":"fixture second unit admission denied"}
                        ordinary_update(ordinary,"w01a-blocker")
                        # Existing event agreement remains strict without proof.
                        with self.assertRaisesRegex(CheckError,"Ordinary accepted return differs from proposed event"):
                            advance("blocked","BLOCKED")
                        proof=admission_refusal(root,persisted,denied)
                        self.assertEqual(proof["code"],"retry_predecessor_invalid")
                        self.assertFalse(proof["transition_authorized"])
                        proof_ref=save(prefix+"admission-refusal.json",proof)
                        # The same proof cannot authorize a normal success event.
                        with self.assertRaises(CheckError):
                            advance("implementation_ready","TESTING",admission_refusal=proof_ref)
                        advance("blocked","BLOCKED",admission_refusal=proof_ref)
                        advance("cancelled","CANCELLED")
                        self.assertEqual(persisted["status"],"cancelled")
                        self.assertEqual(persisted["execution"]["project_knowledge"]["boundary_history"],history)
                        self.assertEqual(persisted["metadata"]["raw_context"]["agent_outputs"],outputs)
                        self.assertEqual(historical(root,persisted)["resolution_count"],len(history))
                        return
                    if review:
                        self.assertEqual(persisted["execution"]["review_cycle"],old_cycle+(1 if event!="blocked" else 0))
                        with self.assertRaises(CheckError):
                            publish_update(root,state_ref,before["sha256"],"review-commit",resolution_request)
                if lifecycle:
                    targets={"PREPARE_CODEBASE":"PRE_IMPLEMENT_TESTING","PRE_IMPLEMENT_TESTING":"IMPLEMENTATION","IMPLEMENTATION":"TESTING","TESTING":"CODE_REVIEW","CODE_REVIEW":"COMPLETED","REMEDIATION":"TESTING"}
                    target=targets[stage]
                    if resume and passed_event=="blocked" and stage=="IMPLEMENTATION":
                        ordinary=copy.deepcopy(persisted)
                        ordinary["execution"]["blocker"]={"resume_target":"IMPLEMENTATION","reason":"fixture resolved blocker"}
                        ordinary_update(ordinary,"record-blocker")
                        advance("blocked","BLOCKED")
                        with self.assertRaisesRegex(CheckError,"recorded blocker resume_target"):
                            advance("resume_testing","TESTING")
                        advance("resume_implementation","IMPLEMENTATION")
                    elif revision and passed_event=="spec_or_scope_change_required":
                        advance(passed_event,"PLANNING")
                        old_approval=persisted["approval"]["knowledge_approval_ref"]
                        rebind()
                        if unit_revision:
                            self.assertNotEqual(intent["knowledge_intent"]["approval_ref"],old_approval)
                            self.assertEqual(persisted["current_state"],"PLAN_REVIEW")
                            advance("approved","PRE_IMPLEMENT_TESTING")
                        else:
                            self.assertEqual(intent["knowledge_intent"]["approval_ref"],old_approval)
                            with self.assertRaisesRegex(CheckError,"exact decision used for rebind"):
                                advance("plan_revision_ready","PRE_IMPLEMENT_TESTING")
                            advance("plan_revision_ready","PRE_IMPLEMENT_TESTING",revision_decision=req["revision_decision"])
                    elif advisor_only and review and visits[stage]==1:
                        check={"workflow_id":workflow,"mode":"checkpoint","status":"needs_resolution",
                               "problems":[],"outstanding":["advisor-concern-1"]}
                        with patch("knowledge_transition.verify_advisor_after_review",return_value=check):
                            with self.assertRaisesRegex(CheckError,"differs from proposed event"):
                                advance("findings_found","REMEDIATION")
                            # A mismatched current check cannot authorize remediation.
                            stale={**check,"outstanding":["stale"]}
                            with self.assertRaisesRegex(CheckError,"differs from current checkpoint"):
                                advance("findings_found","REMEDIATION",advisor_check=stale)
                            advance("findings_found","REMEDIATION",advisor_check=check)
                        self.assertEqual(payload["proposed_event"],"review_accepted")
                    elif passed_event=="findings_found":
                        target="REMEDIATION_APPROVAL" if expand_scope else ("REMEDIATION" if remediation=="production" else "TESTING")
                        advance(passed_event,target)
                        if expand_scope:
                            ordinary=copy.deepcopy(persisted)
                            ordinary["approval"].update(remediation_status="approved",requested_remediation_scope=[remediation_source],
                                approved_remediation_scope=[remediation_source],remediation_approval_ref="fixture-remediation-approval",
                                knowledge_approval_ref="fixture-remediation-approval")
                            if not active_v6:
                                ordinary_update(ordinary,"scope-expansion-approval")
                            rebind(expanded=True)
                            advance("approved","REMEDIATION")
                        if remediation=="test":
                            self.assertEqual(persisted["testing"]["source_state"],"TEST_REMEDIATION")
                    elif review:
                        completion=save(folder+"completion.json",complete(root,persisted))
                        if tester_facade:
                            dependency_path=root/post_case_evidence["ref"]
                            dependency_bytes=dependency_path.read_bytes()
                            before_completion=(root/state_ref).read_bytes()
                            try:
                                dependency_path.write_bytes(dependency_bytes+b" ")
                                with self.assertRaises(CheckError):
                                    advance(passed_event,target,completion)
                                self.assertEqual((root/state_ref).read_bytes(),before_completion)
                            finally:
                                dependency_path.write_bytes(dependency_bytes)
                        advance(passed_event,target,completion)
                    else:
                        if tester_facade and stage=="TESTING":
                            dependency_path=root/post_case_evidence["ref"]
                            dependency_bytes=dependency_path.read_bytes()
                            before_transition=(root/state_ref).read_bytes()
                            try:
                                dependency_path.write_bytes(dependency_bytes+b" ")
                                with self.assertRaises(CheckError):
                                    advance(passed_event,target)
                                self.assertEqual((root/state_ref).read_bytes(),before_transition)
                            finally:
                                dependency_path.write_bytes(dependency_bytes)
                        if stage=="PRE_IMPLEMENT_TESTING":
                            manifest=root/persisted["artifacts"]["base_spec_test_manifest"]
                            original=manifest.read_bytes()
                            manifest.write_bytes(original+b" ")
                            try:
                                with self.assertRaisesRegex(CheckError,"Tester evidence differs|Delivery report/dependencies/workspace"):
                                    advance(passed_event,target)
                            finally:
                                manifest.write_bytes(original)
                        if stage=="PREPARE_CODEBASE":
                            manifest=root/persisted["artifacts"]["codebase_preparation_manifest"]
                            original=manifest.read_bytes()
                            manifest.write_bytes(original+b" ")
                            try:
                                with self.assertRaisesRegex(CheckError,"Preparation dependencies changed"):
                                    advance(passed_event,target)
                            finally:
                                manifest.write_bytes(original)
                        if logical_staging=="same_side" and stage=="IMPLEMENTATION":
                            self.assertTrue(later_peer and success)
                            advance(passed_event,target,probe_stale_aggregate=True)
                        else:
                            advance(passed_event,target)
        expected_count=2*len(stages) if full_matrix else (len(stages) if lifecycle else 12)
        if logical_staging:
            expected_count+=7 if logical_staging=="same_side" else 4 if logical_staging in ("post_shared","skip_frontier") else 2
        self.assertEqual(len(persisted["execution"]["project_knowledge"]["boundary_history"]),expected_count)
        self.assertIsNotNone(persisted["execution"]["project_knowledge"]["review"])
        if lifecycle:
            self.assertEqual(persisted["status"],"completed")
            self.assertEqual(persisted["current_state"],"COMPLETED")
            self.assertEqual(persisted["execution"]["project_knowledge"]["completion"],completion)
            self.assertEqual(historical(root,persisted)["resolution_count"],expected_count)
            if capture_pre_revision:
                from knowledge_core import pointer
                chain=[pointer(root,workflow,p,historical=True)
                       for p in persisted["execution"]["project_knowledge"]["intent_provenance"]]
                self.assertEqual(len(chain),1+int(capture_pre_revision)+int(capture_post_revision))
                for item in chain[1:1+int(capture_pre_revision)]:
                    proof=pointer(root,workflow,item["plan_check"],historical=True)["unit_revision"]
                    predecessor=root/proof["previous_result"]["ref"]
                    raw=predecessor.read_bytes()
                    try:
                        predecessor.write_bytes(raw+b" ")
                        with self.assertRaises(CheckError):
                            historical(root,persisted)
                    finally:
                        predecessor.write_bytes(raw)
                    self.assertEqual(historical(root,persisted)["resolution_count"],expected_count)
            if remediation_units or capture_post_revision:
                proof=json.loads((root/req["plan_check"]["ref"]).read_bytes())["unit_revision"]
                aggregate_path=root/proof["aggregate_transition"]["ref"]
                original=aggregate_path.read_bytes()
                try:
                    aggregate_path.write_bytes(original+b" ")
                    with self.assertRaises(CheckError):
                        historical(root,persisted)
                finally:
                    aggregate_path.write_bytes(original)
                self.assertEqual(historical(root,persisted)["resolution_count"],expected_count)
            if planning_trace and (revision or remediation_units):
                # The earlier implementation-plan snapshot is independently
                # authoritative even after a revised plan replaces its alias.
                for slot in (("implementation_plan","tasks","verification_plan") if verification_reapproval
                             else ("implementation_plan","tasks") if remediation_units else ("implementation_plan",)):
                    old_snapshot=root/trace["sources"][slot]["snapshot"]["ref"]
                    original=old_snapshot.read_bytes()
                    try:
                        old_snapshot.write_bytes(original+b" ")
                        with self.assertRaises(CheckError):
                            historical(root,persisted)
                    finally:
                        old_snapshot.write_bytes(original)
                    self.assertEqual(historical(root,persisted)["resolution_count"],expected_count)
            if planning_trace:
                # Historical replay consumes the exact approved source snapshot,
                # not a new projection derived from mutable planning aliases.
                pair=trace["sources"]["spec"]
                snapshot_path=root/pair["snapshot"]["ref"]
                original=snapshot_path.read_bytes()
                try:
                    snapshot_path.write_bytes(original+b" ")
                    with self.assertRaises(CheckError):
                        historical(root,persisted)
                finally:
                    snapshot_path.write_bytes(original)
                self.assertEqual(historical(root,persisted)["resolution_count"],expected_count)
            if tester_facade:
                # Historical verification must use the retained snapshot,
                # not the mutable POST case evidence alias.
                dependency_path=root/post_case_evidence["ref"]
                dependency_bytes=dependency_path.read_bytes()
                snapshot=root/(folder+"core-artifact-"+post_case_evidence["sha256"]+".bin")
                snapshot_bytes=snapshot.read_bytes()
                try:
                    dependency_path.unlink()
                    self.assertEqual(historical(root,persisted)["resolution_count"],expected_count)
                    snapshot.write_bytes(snapshot_bytes+b" ")
                    with self.assertRaises(CheckError):
                        historical(root,persisted)
                finally:
                    snapshot.write_bytes(snapshot_bytes)
                    dependency_path.write_bytes(dependency_bytes)
                self.assertEqual(historical(root,persisted)["resolution_count"],expected_count)
            if logical_staging:
                # The terminal reader must accept the exact approved v2
                # schedule, but not a later edit to the immutable schedule.
                schedule_path=root/staging
                original_schedule=schedule_path.read_bytes()
                altered_schedule=json.loads(original_schedule)
                altered_schedule["writer_unit_id"]="TASK-001"
                try:
                    schedule_path.write_bytes(canonical_bytes(altered_schedule))
                    with self.assertRaises(CheckError):
                        historical(root,persisted)
                finally:
                    schedule_path.write_bytes(original_schedule)
                self.assertEqual(historical(root,persisted)["resolution_count"],expected_count)
            history=persisted["execution"]["project_knowledge"]["boundary_history"]
            snapshots=[]
            for ptr in history:
                item=json.loads((root/ptr["ref"]).read_text(encoding="utf-8"))
                snapshots.extend(item.get("artifact_snapshots",[]))
            self.assertTrue(snapshots)
            if closure_unindexed=="default":
                # All committed raw inputs must remain verifiable without
                # original aliases, including pointers in ordinary decisions.
                records=[json.loads((root/ptr["ref"]).read_text(encoding="utf-8")) for ptr in history]
                candidate=json.loads((root/records[0]["finalization_journal"]["ref"]).read_text(encoding="utf-8"))["normalized_return"]
                aliases={}
                for item in records:
                    for field in ("return","acceptance","diagnostic"):
                        original=root/item[field]["ref"]
                        aliases[original]=original.read_bytes()
                compile_snapshots=[]
                if closure_unindexed in ("all","default") and preparation:
                    for item in records:
                        j=json.loads((root/item["finalization_journal"]["ref"]).read_bytes())
                        compile_evidence=j.get("normalized_return",{}).get("compile_evidence")
                        if compile_evidence:
                            compile_path=root/compile_evidence["original"]["ref"]
                            aliases[compile_path]=compile_path.read_bytes()
                            compile_snapshots.append(root/compile_evidence["snapshot"]["ref"])
                    self.assertTrue(compile_snapshots)
                try:
                    for i,original in enumerate(aliases):
                        if i%2:
                            original.write_bytes(b"later alias bytes")
                        else:
                            original.unlink()
                    self.assertEqual(historical(root,persisted)["resolution_count"],expected_count)
                    for field in ("raw_snapshot","acceptance_snapshot","ordinary_snapshot"):
                        target=root/candidate[field]["ref"]
                        content=target.read_bytes()
                        try:
                            target.write_bytes(b"tampered committed snapshot")
                            with self.assertRaises(CheckError):
                                historical(root,persisted)
                        finally:
                            target.write_bytes(content)
                    for target in compile_snapshots:
                        content=target.read_bytes()
                        try:
                            target.write_bytes(b"tampered compile snapshot")
                            with self.assertRaises(CheckError):
                                historical(root,persisted)
                        finally:
                            target.write_bytes(content)
                    self.assertEqual(historical(root,persisted)["resolution_count"],expected_count)
                finally:
                    for original,content in aliases.items():
                        original.write_bytes(content)
            transitions=persisted["execution"]["project_knowledge"]["transition_provenance"]
            self.assertTrue(transitions)
            altered=copy.deepcopy(persisted)
            altered["execution"]["project_knowledge"]["transition_provenance"].pop()
            with self.assertRaises(CheckError):
                historical(root,altered)
            if active_v6:
                # Removing both review-check pointers while retaining matching
                # hashes must not downgrade an activated record to staged history.
                altered=copy.deepcopy(persisted)
                entry=altered["history"][0]
                self.assertEqual(entry["to_state"],"PLAN_REVIEW")
                old_decision=json.loads((root/entry["ordinary_decision"]["ref"]).read_text(encoding="utf-8"))
                old_decision.pop("plan_check")
                entry["ordinary_decision"]=save(folder+"omitted-review-check.json",old_decision)
                old_proof=json.loads((root/transitions[0]["ref"]).read_text(encoding="utf-8"))
                old_proof.pop("review_plan_check")
                old_proof["entry"]=entry
                altered["execution"]["project_knowledge"]["transition_provenance"][0]=save(folder+"omitted-review-proof.json",old_proof)
                with self.assertRaises(CheckError):
                    historical(root,altered)
                # Independently exercise the historical transition reader, since
                # the full audit can refuse earlier at the intent-history hash.
                from knowledge_transition_history import verify as verify_transitions
                with self.assertRaisesRegex(CheckError,"mandatory preapproval plan check"):
                    verify_transitions(root,altered,{},[])
            older=next(p for p in snapshots if p["original"]["ref"].endswith("pre-test-report.md"))
            current=root/older["original"]["ref"]
            current.write_bytes(b"later canonical report")
            self.assertEqual(historical(root,persisted)["resolution_count"],expected_count)
            target=root/older["snapshot"]["ref"]
            raw=target.read_bytes()
            target.write_bytes(b"tampered snapshot")
            with self.assertRaises(CheckError):
                historical(root,persisted)
            target.write_bytes(raw)
            self.assertEqual(persisted["execution"]["review_cycle"],(2 if remediation else 1) if active_v6 else (3 if remediation else 2))
            if capture=="greenfield":
                self.assertTrue((root/INDEX).is_file())
                self.assertTrue((root/doc).is_file())
                receipt=json.loads((root/completion["ref"]).read_text(encoding="utf-8"))
                self.assertEqual(receipt["outcome"],"passed")
            elif capture=="no-capture":
                self.assertFalse((root/INDEX).exists())
                receipt=json.loads((root/completion["ref"]).read_text(encoding="utf-8"))
                self.assertEqual(receipt["outcome"],"enabled_no_capture_required")
            if active_v6:
                validator=subprocess.run([sys.executable,str(REPO_ROOT/".agents/scripts/validate_runtime_state.py"),"--root",str(root),"--state",state_ref],capture_output=True,text=True)
                self.assertEqual(validator.returncode,0,validator.stdout+validator.stderr)
                verified=subprocess.run([sys.executable,str(REPO_ROOT/".agents/scripts/knowledge_runtime.py"),"--root",str(root),"--state",state_ref,"--phase","verify"],capture_output=True,text=True)
                self.assertEqual(verified.returncode,0,verified.stdout+verified.stderr)
        if lifecycle and open_capture is not None:
            open_capture("terminal", persisted["current_state"], root)

_CORE_CAPTURES = {}

def core_lifecycle_captures():
    """DEC-003: real active-v6 core workspace snapshots, built once per process.

    One run_stages(lifecycle=True, active_v6=True) drive; the workspace is
    copied at each PRE/TESTING open (no transport yet, no outstanding boundary)
    and at each tester close point (open transport, claimed boundary, sealed
    report artifacts). Test classes copy a snapshot per test and mutate only
    their own copy; the lifecycle itself is never re-run per test.
    """
    key = "core"
    if key in _CORE_CAPTURES:
        return _CORE_CAPTURES[key]["captures"]
    import atexit
    import tempfile
    from pathlib import Path
    class _LifecycleShell(unittest.TestCase):
        def runTest(self):
            pass
    shell = _LifecycleShell()
    holder = {}
    def open_capture(point, stage, root, extra=None):
        target = Path(tempfile.mkdtemp(prefix="core-lifecycle-"))
        target.rmdir()
        shutil.copytree(root, target)
        holder[f"{point}_{stage.lower()}"] = target
    # The shell never runs, so its own Workspace cleanup never fires; sweep
    # the snapshot copies at process exit (git object files are read-only).
    atexit.register(_discard_captures, key, holder)
    CandidateIntegrationTests.run_stages(shell, lifecycle=True, active_v6=True,
                                        open_capture=open_capture)
    _CORE_CAPTURES[key] = {"captures": holder, "shell": shell}
    return holder

def _discard_captures(key, holder):
    shell = _CORE_CAPTURES.get(key, {}).get("shell")
    if shell is not None:
        shell.doCleanups()
    for path in holder.values():
        remove_git_dir(path)


def g1_shared_armed_capture(base):
    import hashlib
    base = Path(base)
    class _Shell(unittest.TestCase):
        def runTest(self):
            pass
    shell = _Shell()
    captured = []
    def open_capture(point, stage, root, extra=None):
        if point == "armed" and stage == "IMPLEMENTATION":
            target = base / f"armed-{len(captured)}"
            shutil.copytree(root, target)
            captured.append(target)
    try:
        CandidateIntegrationTests.run_stages(
            shell, lifecycle=True, active_v6=True, capture="greenfield",
            logical_staging="shared", open_capture=open_capture)
    finally:
        shell.doCleanups()
    if not captured:
        raise AssertionError("shared staging did not capture an armed implementation boundary")
    target = captured[-1]
    for candidate in reversed(captured):
        runtime = candidate / ".agents/orchestration/runtime"
        states = list(runtime.glob("*.json"))
        if len(states) != 1:
            continue
        state = json.loads(states[0].read_text(encoding="utf-8"))
        k = state["execution"]["project_knowledge"]
        active = k.get("outstanding_boundary") or k.get("expected_review")
        if not active:
            continue
        boundary = json.loads((candidate / active["ref"]).read_text(encoding="utf-8"))
        if len([path for path in boundary.get("allowed_paths", []) if path.startswith("src/")]) >= 2:
            target = candidate
            break
    for key, value in (("user.name", "Fixture"), ("user.email", "fixture@example.invalid"),
                       ("commit.gpgsign", "false")):
        subprocess.run(["git", "config", key, value], cwd=target, check=True, capture_output=True)
    subprocess.run(["git", "add", "-A", "--", "."], cwd=target, check=True, capture_output=True)
    if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=target).returncode != 0:
        subprocess.run(["git", "commit", "-qm", "Fixture clean armed baseline"],
                       cwd=target, check=True, capture_output=True)
    runtime = target / ".agents/orchestration/runtime"
    state_path = next(runtime.glob("*.json"))
    state = json.loads(state_path.read_text(encoding="utf-8"))
    k = state["execution"]["project_knowledge"]
    active = k.get("outstanding_boundary") or k.get("expected_review")
    boundary_ref = active["ref"]
    boundary = json.loads((target / boundary_ref).read_text(encoding="utf-8"))
    baseline_raw = canonical_bytes(capture_v2_baseline(target))
    baseline_ref = boundary["baseline"]["ref"]
    (target / baseline_ref).write_bytes(baseline_raw)
    boundary["baseline"] = {"ref": baseline_ref,
                            "sha256": hashlib.sha256(baseline_raw).hexdigest()}
    boundary_raw = canonical_bytes(boundary)
    (target / boundary_ref).write_bytes(boundary_raw)
    k["outstanding_boundary"] = {"ref": boundary_ref,
                                 "sha256": hashlib.sha256(boundary_raw).hexdigest()}
    state_path.write_bytes(canonical_bytes(state))
    return target


class SessionlessCandidateBaselineTests(unittest.TestCase):
    def test_p1_v003_operation_facade_inspects_workflow_revision_and_missing_lookup(self):
        import importlib
        import importlib.util
        self.assertIsNotNone(
            importlib.util.find_spec("knowledge_operations"),
            "planned_missing_contract: approved inspect/submit/operation facade is missing",
        )
        operations = importlib.import_module("knowledge_operations")
        from test_runtime_state_publication import (
            OperationsHost, armed_operations_fixture, business_state_fingerprint)
        root, workflow, state_ref = armed_operations_fixture(self)
        host = OperationsHost(root)
        view = operations.inspect(root, workflow, host=host)
        self.assertEqual(view["workflow_id"], workflow)
        self.assertEqual(view["revision"], sha256((root / state_ref).read_bytes()))
        for key in ("phase", "attempts", "outstanding_attempt_ids", "blockers", "allowed_actions"):
            self.assertIn(key, view)
        business_before = business_state_fingerprint(root, state_ref)
        with self.assertRaises(operations.OperationError) as missing:
            operations.operation(root, f"{workflow}:missing", host=host)
        self.assertEqual(missing.exception.code, "operation_not_found")
        self.assertEqual(missing.exception.operation_id, f"{workflow}:missing")
        self.assertEqual(business_state_fingerprint(root, state_ref), business_before)
        after = operations.inspect(root, workflow, host=host)
        self.assertEqual(after["phase"], view["phase"])
        self.assertEqual(after["outstanding_attempt_ids"], view["outstanding_attempt_ids"])

    def test_p1_v007_interruption_rejects_live_or_unknown_host_without_state_change(self):
        import importlib
        import importlib.util
        self.assertIsNotNone(
            importlib.util.find_spec("knowledge_operations"),
            "planned_missing_contract: approved workflow operations/interrupted facade is missing",
        )
        self.assertIsNotNone(
            importlib.util.find_spec("knowledge_process"),
            "planned_missing_contract: approved Windows process observation boundary is missing",
        )
        operations = importlib.import_module("knowledge_operations")
        from test_runtime_state_publication import (
            OperationsHost, armed_operations_fixture, business_state_fingerprint,
            claim_open_attempt)
        root, workflow, state_ref = armed_operations_fixture(self)
        host = OperationsHost(root)
        opened = claim_open_attempt(self, operations, root, workflow, state_ref, host=host)
        attempt_id = opened["attempt_id"]
        view = operations.inspect(root, workflow, host=host)
        business_before = business_state_fingerprint(root, state_ref)
        with self.assertRaises(operations.OperationError) as live:
            _submit_request(root, workflow, view["revision"], f"{workflow}:live",
                            "interrupted", {"attempt_id": attempt_id, "consent": None})
        self.assertEqual(live.exception.code, "host_alive")
        self.assertEqual(business_state_fingerprint(root, state_ref), business_before)
        after_live = operations.inspect(root, workflow, host=OperationsHost(root))
        self.assertEqual(after_live["outstanding_attempt_ids"], [attempt_id])
        self.assertEqual(after_live["phase"], view["phase"])
        unknown = OperationsHost(root, rows_error=OSError("CIM unavailable"))
        view_unknown = operations.inspect(root, workflow, host=unknown)
        def unavailable_rows():
            raise OSError("CIM unavailable")
        with patch.object(operations._BridgeHost, "rows", staticmethod(unavailable_rows)):
            with self.assertRaises(operations.OperationError) as unavailable:
                _submit_request(root, workflow, view_unknown["revision"], f"{workflow}:unknown",
                                "interrupted", {"attempt_id": attempt_id, "consent": None})
        self.assertEqual(unavailable.exception.code, "process_unknown")
        self.assertEqual(business_state_fingerprint(root, state_ref), business_before)
        after_unknown = operations.inspect(root, workflow, host=OperationsHost(root))
        self.assertEqual(after_unknown["outstanding_attempt_ids"], [attempt_id])
        self.assertEqual(after_unknown["phase"], view["phase"])
        self.assertEqual(next(item for item in after_unknown["attempts"]
                              if item["attempt_id"] == attempt_id)["status"], "open")

    def test_p1_v011_completion_audit_is_independent_of_session_release_tool(self):
        self.assertTrue(callable(complete), "completion audit must remain available")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "g1-shared-build":
        print(json.dumps({"root": str(g1_shared_armed_capture(sys.argv[2]))}))
    elif len(sys.argv) > 1 and sys.argv[1] == "g1-armed-build":
        from test_runtime_state_publication import armed_operations_fixture
        class DummyCase:
            def addCleanup(self, *args, **kwargs):
                pass
            def assertEqual(self, first, second, *args, **kwargs):
                if first != second:
                    raise AssertionError(f"{first!r} != {second!r}")
        built_root, built_workflow, built_state = armed_operations_fixture(DummyCase())
        print(json.dumps({"root": str(built_root), "workflow": built_workflow,
                          "stateRef": built_state}))
    elif len(sys.argv) > 1 and sys.argv[1] == "testing-armed-build":
        base = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else Path(tempfile.mkdtemp(prefix="testing-armed-"))
        phase = sys.argv[3] if len(sys.argv) > 3 else "TESTING"
        legacy = len(sys.argv) > 4 and sys.argv[4] == "legacy-v1"
        if phase not in ("PRE_IMPLEMENT_TESTING", "TESTING"):
            raise AssertionError("testing-armed-build phase must be PRE_IMPLEMENT_TESTING or TESTING")
        base.mkdir(parents=True, exist_ok=True)
        captures = core_lifecycle_captures()
        capture_name = "armed_pre_implement_testing" if phase == "PRE_IMPLEMENT_TESTING" else "armed_testing"
        source = captures.get(capture_name)
        if source is None:
            raise AssertionError(f"core lifecycle did not capture {capture_name}")
        target_name = "testing-armed" if len(sys.argv) <= 3 else (
            f"testing-armed-{phase.lower()}" + ("-legacy-v1" if legacy else ""))
        target = base / target_name
        if target.exists():
            remove_git_dir(target)
        shutil.copytree(source, target)
        runtime = target / ".agents/orchestration/runtime"
        state_path = next(path for path in runtime.glob("*.json")
                          if json.loads(path.read_text(encoding="utf-8")).get("execution", {})
                          .get("project_knowledge", {}).get("outstanding_boundary"))
        state = json.loads(state_path.read_text(encoding="utf-8"))
        workflow = state["workflow_id"]
        state_ref = f".agents/orchestration/runtime/{workflow}.json"
        knowledge = state["execution"]["project_knowledge"]
        active = knowledge.get("outstanding_boundary") or knowledge.get("expected_review")
        boundary = json.loads((target / active["ref"]).read_text(encoding="utf-8"))
        if legacy:
            boundary.pop("tester_cycle_token", None)
            allocation = boundary.get("artifact_allocation")
            if isinstance(allocation, dict):
                allocation = {**allocation,
                              "contract": "knowledge-core-dispatch-artifact-allocation/v1",
                              "exact_paths": [path for path in allocation.get("exact_paths", [])
                                              if not path.endswith("/cycle-state.json")]}
                boundary["artifact_allocation"] = allocation
            boundary_raw = canonical_bytes(boundary)
            (target / active["ref"]).write_bytes(boundary_raw)
            active = {**active, "sha256": sha256(boundary_raw)}
            if knowledge.get("outstanding_boundary") is not None:
                knowledge["outstanding_boundary"] = active
            if knowledge.get("expected_review") is not None:
                knowledge["expected_review"] = active
            state_path.write_bytes(canonical_bytes(state))
        claim_ref = f".agents/orchestration/runtime/{workflow}-evidence/{boundary['dispatch_id']}-armed-claim.json"
        claim_value = {"contract": CLAIM, "workflow_id": workflow, "boundary": active,
                       "dispatch_id": boundary["dispatch_id"], "intent_digest": boundary["intent_digest"]}
        claim_raw = canonical_bytes(claim_value)
        (target / claim_ref).write_bytes(claim_raw)
        claim_pointer = {"ref": claim_ref, "sha256": sha256(claim_raw)}
        print(json.dumps({
            "root": str(target), "workflow": workflow, "stateRef": state_ref,
            "phase": phase, "legacy_v1": legacy,
            "contract_profile": knowledge.get("contract_profile"),
            "role": boundary["role"], "dispatch": boundary["dispatch_id"],
            "boundary": active, "scope": boundary.get("allowed_paths", []),
            "artifact_allocation": boundary.get("artifact_allocation"),
            "tester_cycle_token_present": "tester_cycle_token" in boundary,
            "claim": claim_pointer, "payload": {"boundary": active, "claim": claim_pointer}}))
    else:
        unittest.main()
