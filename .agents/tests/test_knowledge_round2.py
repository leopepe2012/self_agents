"""Round-2 remediation vectors: host authority, nested support inventory, marker retention, audit boundary.

Every scenario runs against an isolated temporary Git checkout and uses the
single host-request seam for mutations. Direct calls without dispatcher context
are negative vectors only.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

TESTS = Path(__file__).resolve().parent
SCRIPTS = TESTS.parent / "scripts"
REPO = TESTS.parent.parent
for _path in (SCRIPTS, TESTS):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))
sys.dont_write_bytecode = True

from check_knowledge_targets import (  # noqa: E402
    CheckError, capture_v2_baseline, digest_bytes, make_scope_check, status_preview,
)
from knowledge_activation import bind_checked, plan_check  # noqa: E402
from knowledge_bootstrap import canonical_bytes, fragment  # noqa: E402
import knowledge_activation as activation  # noqa: E402
import knowledge_bootstrap as bootstrap  # noqa: E402
import knowledge_core as core  # noqa: E402
import knowledge_operations as operations  # noqa: E402
import knowledge_process as process  # noqa: E402
import knowledge_recovery_control as recovery_control  # noqa: E402
import knowledge_runtime as runtime  # noqa: E402
import knowledge_snapshot as snapshot  # noqa: E402
import knowledge_transition as transition  # noqa: E402
import tester_stage  # noqa: E402
from test_check_knowledge_targets import Workspace  # noqa: E402
from test_check_result_contract import DATA_REL, GATE, build_dispatch  # noqa: E402
from test_runtime_state_publication import pointer_file  # noqa: E402
from runtime_state_publication import LOCK_CONTRACT, guard_path, lock_path  # noqa: E402

CAPABILITY = b"a" * 64


class CrashInjected(RuntimeError):
    """Deterministic crash stand-in at a named publication boundary."""


def _git(root, *arguments):
    result = subprocess.run(["git", *arguments], cwd=root, capture_output=True,
                            text=True, encoding="utf-8")
    if result.returncode:
        raise AssertionError(result.stdout + result.stderr)
    return result.stdout.strip()


def _git_bytes(root, *arguments):
    result = subprocess.run(["git", *arguments], cwd=root, capture_output=True)
    if result.returncode:
        raise AssertionError(result.stderr.decode("utf-8", "replace"))
    return result.stdout


def repo_bytes(root):
    """State, evidence, refs, index and worktree bytes for no-write assertions."""
    root = Path(root)
    files = {}
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        relative = path.relative_to(root).as_posix()
        if relative == ".git" or relative.startswith(".git/"):
            continue
        files[relative] = path.read_bytes()
    index = Path(_git(root, "rev-parse", "--path-format=absolute", "--git-path", "index"))
    return {
        "files": files,
        "refs": _git_bytes(root, "for-each-ref", "--format=%(refname) %(objectname)"),
        "head": _git_bytes(root, "rev-parse", "HEAD"),
        "index": index.read_bytes() if index.is_file() else None,
        "index_stage": _git_bytes(root, "ls-files", "--stage", "-z"),
    }


def host_identity():
    return process.host_identity(os.getppid())


class DirectHost:
    """Ordinary host-shaped adapter used only to prove dispatcher refusal."""

    def __init__(self, root):
        self.root = Path(root)

    def actor(self):
        return {"kind": "main"}

    def host_pid(self):
        return os.getppid()

    def rows(self):
        return [{"ProcessId": os.getppid(), "ParentProcessId": 1, "CreationDate": "1000"}]

    def decision(self, ptr):
        return None


def serve(root, method, params, *, reservation=None, actor=None, identity=None, capability=CAPABILITY):
    root = Path(root)
    envelope = {
        "root": str(root),
        "actor": actor or {"kind": "main"},
        "method": method,
        "params": params,
        "capability": capability.decode("ascii"),
    }
    if reservation is not None:
        envelope["reservation"] = reservation
    raw = json.dumps(envelope).encode("utf-8")
    return operations._serve_request(
        root, host_identity() if identity is None else identity, capability, raw)


def _simple_delivery_repo(case):
    ws = Workspace(case, index=False)
    root = ws.root
    for key, value in (("user.name", "Fixture"), ("user.email", "fixture@example.invalid"),
                       ("commit.gpgsign", "false")):
        _git(root, "config", key, value)
    with (root / ".git/info/exclude").open("a", encoding="utf-8") as handle:
        handle.write("\n.agents/orchestration/runtime/\n")
    shutil.copytree(REPO / ".agents/orchestration", root / ".agents/orchestration",
                    ignore=shutil.ignore_patterns("runtime"))
    ws.write(".agents/project-knowledge.json", '{"mode":"disabled"}')
    ws.commit("base")
    return ws, root


def _plan_workspace(case):
    """Real QUICK_PLANNING fixture ready for a host transition to PLAN_REVIEW."""
    from knowledge_transition import build_decision, model

    workflow_name = "wf_quick_update"
    workflow = "p1-plan-publish"
    ws = Workspace(case, index=False)
    root = ws.root
    for key, value in (("user.name", "Fixture"), ("user.email", "fixture@example.invalid"),
                       ("commit.gpgsign", "false")):
        _git(root, "config", key, value)
    with (root / ".git/info/exclude").open("a", encoding="utf-8") as handle:
        handle.write("\n.agents/orchestration/runtime/\n")
    shutil.copytree(REPO / ".agents/orchestration" / workflow_name,
                    root / ".agents/orchestration" / workflow_name)
    shutil.copy2(REPO / ".agents/orchestration/runtime-state.common.schema.json",
                 root / ".agents/orchestration/runtime-state.common.schema.json")
    shutil.copytree(REPO / DATA_REL, root / DATA_REL)
    (root / GATE).parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(REPO / GATE, root / GATE)
    ws.write(".agents/project-knowledge.json", '{"mode":"disabled"}')
    dirty_rel = ".omp/config.yml"
    dirty_base = b"model: fixture\n"
    dirty_bytes = b"model: fixture\n# unrelated local edit stays byte-identical\n"
    ws.write(dirty_rel, dirty_base.decode("utf-8"))
    ws.commit("fixture base")
    (root / dirty_rel).write_bytes(dirty_bytes)
    workflow_states, edges = model(root, workflow_name)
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
    case.assertEqual(semantic["outcome"], "not_enabled", semantic)
    case.assertEqual(semantic["findings"], [], semantic)
    checked = pointer_file(root, folder + "plan-check.json", semantic)
    event = next(edge[1] for edge in edges
                 if edge[0] == planning and edge[3] == "PLAN_REVIEW")
    decision = pointer_file(root, folder + "plan-review-decision.json", build_decision(
        root, state, event, "PLAN_REVIEW",
        {"rationale": "fixture reviewed planner-written plan files",
         "evidence": [checked], "plan_check": checked}))
    manifest = [{"path": path, "sha256": hashlib.sha256(plan_payloads[path]).hexdigest()}
                for path in plan_paths]
    approval_update = {**approval_base, "status": "approved", "required": True,
                       "knowledge_approval_ref": "user-approval:e2e-plan"}
    revision = digest_bytes((root / state_ref).read_bytes())
    return {
        "ws": ws, "root": root, "workflow": workflow, "workflow_name": workflow_name,
        "state_ref": state_ref, "folder": folder, "state": state, "revision": revision,
        "checked": checked, "plan_check": checked, "plan_paths": plan_paths,
        "plan_payloads": plan_payloads, "manifest": manifest,
        "approval_base": approval_base, "approval_update": approval_update,
        "dirty_rel": dirty_rel, "dirty_bytes": dirty_bytes,
        "base_oid": _git(root, "rev-parse", "HEAD"),
        "target_ref": _git(root, "symbolic-ref", "-q", "HEAD"),
        "source": source, "verification": verification, "artifacts": artifacts,
        "transition_request": {"event": event, "target": "PLAN_REVIEW", "decision": decision},
    }


def _move_to_plan_review(case, fx):
    root, workflow = fx["root"], fx["workflow"]
    view = serve(root, "inspect", {"workflow_id": workflow})["result"]
    response = serve(root, "submit", {
        "workflow_id": workflow, "expected_revision": view["revision"],
        "operation_id": f"{workflow}:plan-review", "action": "transition-publish",
        "payload": fx["transition_request"]})["result"]
    case.assertEqual(response["status"], "committed", response)
    state = json.loads((root / fx["state_ref"]).read_bytes())
    case.assertEqual(state["current_state"], "PLAN_REVIEW")
    fx.update(review_operation_id=f"{workflow}:plan-review",
              state_after_review=state,
              review_revision=digest_bytes((root / fx["state_ref"]).read_bytes()))
    return fx


def _approve_plan(case, fx):
    root, workflow, folder = fx["root"], fx["workflow"], fx["folder"]
    state_now = json.loads((root / fx["state_ref"]).read_bytes())
    candidate = copy.deepcopy(state_now)
    candidate["approval"].update(fx["approval_update"])
    candidate["approval"]["approved_plan_artifacts"] = fx["manifest"]
    candidate_ptr = pointer_file(root, folder + "approval-complete.json", candidate)
    request = {"candidate": candidate_ptr}
    view = serve(root, "inspect", {"workflow_id": workflow})["result"]
    operation_id = f"{workflow}:approve-complete"
    response = serve(root, "submit", {
        "workflow_id": workflow, "expected_revision": view["revision"],
        "operation_id": operation_id, "action": "ordinary-publish",
        "payload": request})["result"]
    case.assertEqual(response["status"], "committed", response)
    state_after = json.loads((root / fx["state_ref"]).read_bytes())
    case.assertEqual(state_after["approval"]["status"], "approved")
    case.assertEqual(state_after["approval"]["approved_plan_artifacts"], fx["manifest"])
    published_oid = _git(root, "rev-parse", "HEAD")
    case.assertNotEqual(published_oid, fx["base_oid"])
    case.assertEqual(set(_git(root, "diff-tree", "--no-commit-id", "--name-only", "-r",
                              fx["base_oid"], published_oid).splitlines()), set(fx["plan_paths"]))
    fx.update(approval_candidate_ptr=candidate_ptr, approval_request=request,
              approval_operation_id=operation_id, state_after_approval=state_after,
              published_oid=published_oid)
    return fx


def _bind_payload(case, fx):
    root, folder = fx["root"], fx["folder"]
    baseline = pointer_file(root, folder + "e2e-baseline.json", capture_v2_baseline(root))
    request = {"plan_check": fx["checked"], "baseline": baseline}
    intent = bind_checked(root, fx["state_after_approval"], request)
    case.assertEqual(intent.get("findings"), [], intent)
    case.assertIn("knowledge_intent", intent)
    request["intent"] = pointer_file(root, folder + "e2e-intent.json", intent["knowledge_intent"])
    return request, baseline, intent


def _bind_plan(case, fx):
    root, workflow = fx["root"], fx["workflow"]
    request, baseline, intent = _bind_payload(case, fx)
    view = serve(root, "inspect", {"workflow_id": workflow})["result"]
    operation_id = f"{workflow}:bind"
    response = serve(root, "submit", {
        "workflow_id": workflow, "expected_revision": view["revision"],
        "operation_id": operation_id, "action": "bind", "payload": request})["result"]
    case.assertEqual(response["status"], "committed", response)
    state_after = json.loads((root / fx["state_ref"]).read_bytes())
    case.assertIn("intent", state_after["execution"]["project_knowledge"])
    fx.update(baseline=baseline, bind_request=request, intent=intent,
              bind_operation_id=operation_id, state_after_bind=state_after)
    return fx


def _move_to_pre(case, fx):
    from knowledge_transition import build_decision

    root, workflow, folder = fx["root"], fx["workflow"], fx["folder"]
    bound_state = json.loads((root / fx["state_ref"]).read_bytes())
    decision = pointer_file(root, folder + "approved-decision.json", build_decision(
        root, bound_state, "approved", "PRE_IMPLEMENT_TESTING",
        {"rationale": "fixture approved plan review", "evidence": [fx["checked"]],
         "approval_ref": bound_state["approval"]["knowledge_approval_ref"]}))
    request = {"event": "approved", "target": "PRE_IMPLEMENT_TESTING", "decision": decision}
    view = serve(root, "inspect", {"workflow_id": workflow})["result"]
    response = serve(root, "submit", {
        "workflow_id": workflow, "expected_revision": view["revision"],
        "operation_id": f"{workflow}:approved", "action": "transition-publish",
        "payload": request})["result"]
    case.assertEqual(response["status"], "committed", response)
    state = json.loads((root / fx["state_ref"]).read_bytes())
    case.assertEqual(state["current_state"], "PRE_IMPLEMENT_TESTING")
    fx.update(pre_request=request, pre_state=state)
    return fx


def _open_pre_stage(case, fx):
    root, workflow = fx["root"], fx["workflow"]
    result = serve(root, "tester-stage", {"argv": [
        "open", "--workflow-id", workflow, "--case-id", "VP-001",
        "--requirement-id", "REQ-001", "--now", "2026-10-24T12:00:00+00:00"]})["result"]
    case.assertEqual(result["exit_code"], 0, result["output"])
    case.assertTrue(result["output"]["valid"], result["output"])
    fx["pre_open_result"] = result
    fx["pre_token"] = result["output"]["cycle_token"]
    return fx


def _implementer_fixture(case):
    """Bound fixture with an armed, claimed implementer attempt and reservation."""
    fx = _plan_workspace(case)
    _move_to_plan_review(case, fx)
    _approve_plan(case, fx)
    _bind_plan(case, fx)
    root, workflow, folder, state_ref = fx["root"], fx["workflow"], fx["folder"], fx["state_ref"]
    state = json.loads((root / state_ref).read_bytes())
    previous = state["current_state"]
    state["current_state"] = "IMPLEMENTATION"
    state["active_agent"] = "implementer"
    state["history"].append({
        "sequence": len(state["history"]) + 1, "from_state": previous,
        "event": "baseline_ready", "guard": "fixture implementation stage for host callbacks",
        "to_state": "IMPLEMENTATION", "at": "2026-10-24T12:00:00+00:00"})
    (root / state_ref).write_bytes(canonical_bytes(state))

    dispatch = build_dispatch(
        workflow_id=workflow, dispatch_id="implementation-1-1",
        current_state="IMPLEMENTATION", agent="implementer", variant="implementer.change",
        allowed_events=["implementation_ready", "compile_failed", "blocked"],
        mutation_boundary={"ownership": "approved_production", "write_intent": "production",
                           "baseline_required": True})
    dispatch["agent_config"]["repository_root"] = str(root)
    dispatch_ptr = pointer_file(root, folder + "implementation-dispatch.json", dispatch)
    request = {"dispatch": dispatch_ptr, "allowed_paths": [fx["source"]]}
    proposal = core.prepare(root, state, request)
    request["baseline"] = pointer_file(root, folder + "implementation-baseline.json", proposal["baseline"])
    request["preflight"] = pointer_file(root, folder + "implementation-preflight.json", proposal["preflight"])
    boundary = dict(proposal["boundary"], baseline=request["baseline"], preflight=request["preflight"])
    request["boundary"] = pointer_file(root, folder + "implementation-boundary.json", boundary)

    view = serve(root, "inspect", {"workflow_id": workflow})["result"]
    armed = serve(root, "submit", {
        "workflow_id": workflow, "expected_revision": view["revision"],
        "operation_id": f"{workflow}:arm-implementation", "action": "arm",
        "payload": request})["result"]
    case.assertEqual(armed["status"], "committed", armed)

    claim = {"contract": core.CLAIM, "workflow_id": workflow, "boundary": request["boundary"],
             "dispatch_id": boundary["dispatch_id"], "intent_digest": boundary["intent_digest"]}
    claim_ptr = pointer_file(root, folder + "implementation-claim.json", claim)
    view = serve(root, "inspect", {"workflow_id": workflow})["result"]
    claimed = serve(root, "submit", {
        "workflow_id": workflow, "expected_revision": view["revision"],
        "operation_id": f"{workflow}:claim-implementation", "action": "claim",
        "payload": {"boundary": request["boundary"], "claim": claim_ptr}})
    case.assertEqual(claimed["result"]["status"], "committed", claimed)
    case.assertEqual(claimed["result"]["result"]["outcome"], "claimed", claimed)
    reservation = claimed["reservation"]
    attempt_id = claimed["result"]["result"]["attempt_id"]
    workspace = Path(claimed["result"]["result"]["workspace"])
    fx.update(
        arm_request=request, boundary=boundary, boundary_ptr=request["boundary"],
        claim_ptr=claim_ptr, attempt_id=attempt_id, reservation=reservation,
        workspace=workspace, workspace_base_oid=_git(root, "rev-parse", "HEAD"),
        call_id="implementer-call", child_id="implementer-child")
    return fx


def _native_event(fx, event, *, reservation=None):
    return serve(fx["root"], "native-event", {
        "workflow_id": fx["workflow"], "attempt_id": fx["attempt_id"], "event": event},
        reservation=reservation)


def _child_session(case):
    sessions = tempfile.TemporaryDirectory()
    case.addCleanup(sessions.cleanup)
    path = Path(sessions.name) / "child.jsonl"
    path.write_text("{}\n", encoding="utf-8")
    return path


class HostDispatcherAuthorityTests(unittest.TestCase):
    """CR-011: dispatcher-established authority at every v6 mutation entry point."""

    def test_cr011_direct_submit_transition_approval_link_activation_refused_then_host_succeeds(self):
        fx = _plan_workspace(self)
        root, workflow, state_ref = fx["root"], fx["workflow"], fx["state_ref"]
        host = DirectHost(root)
        state = json.loads((root / state_ref).read_bytes())

        before = repo_bytes(root)
        for label, call in (
            ("submit", lambda: operations.submit(
                root, workflow, fx["revision"], f"{workflow}:direct-submit",
                "transition-publish", fx["transition_request"], host=host)),
            ("transition-publish", lambda: transition.publish(
                root, state_ref, fx["revision"], fx["transition_request"])),
            ("publish_approval", lambda: operations.publish_approval(
                root, state, fx["revision"], {}, plan=None)),
            ("link_result", lambda: operations.link_result(root, state, {"outcome": "fixture"})),
            ("activation", lambda: activation.publish_update(
                root, state_ref, fx["revision"], "bind",
                {"plan_check": fx["checked"], "baseline": fx["checked"], "intent": fx["checked"]})),
        ):
            with self.subTest(entry=label):
                with self.assertRaises(operations.OperationError) as caught:
                    call()
                self.assertEqual(caught.exception.code, "not_authorized", str(caught.exception))
                self.assertEqual(repo_bytes(root), before, label)

        # Same transition operation through the authenticated host dispatcher succeeds.
        _move_to_plan_review(self, fx)

        # Refused direct ordinary-publish/update publication, then host success.
        state = json.loads((root / state_ref).read_bytes())
        candidate = copy.deepcopy(state)
        candidate["approval"].update(fx["approval_update"])
        candidate["approval"]["approved_plan_artifacts"] = fx["manifest"]
        candidate_ptr = pointer_file(root, fx["folder"] + "approval-refusal.json", candidate)
        review_revision = digest_bytes((root / state_ref).read_bytes())
        before = repo_bytes(root)
        for label, call in (
            ("transition-update", lambda: transition.publish(
                root, state_ref, review_revision, {"candidate": candidate_ptr}, update=True)),
            ("publish_approval-live", lambda: operations.publish_approval(
                root, state, review_revision, {}, plan=None)),
            ("link_result-live", lambda: operations.link_result(root, state, {"outcome": "fixture"})),
        ):
            with self.subTest(entry=label):
                with self.assertRaises(operations.OperationError) as caught:
                    call()
                self.assertEqual(caught.exception.code, "not_authorized", str(caught.exception))
                self.assertEqual(repo_bytes(root), before, label)
        # The approval publication through the host reaches publish_approval and commits plan bytes.
        _approve_plan(self, fx)

        # Refused direct activation bind, then host bind success.
        bind_request, _, _ = _bind_payload(self, fx)
        before = repo_bytes(root)
        with self.assertRaises(operations.OperationError) as caught:
            activation.publish_update(root, state_ref,
                                      digest_bytes((root / state_ref).read_bytes()),
                                      "bind", bind_request)
        self.assertEqual(caught.exception.code, "not_authorized", str(caught.exception))
        self.assertEqual(repo_bytes(root), before)
        _bind_plan(self, fx)

        # Refused direct tester-stage host handler even with an ordinary bridge object, then host open.
        _move_to_pre(self, fx)
        revision = digest_bytes((root / state_ref).read_bytes())
        args = tester_stage.build_parser().parse_args([
            "open", "--root", str(root), "--workflow-id", workflow,
            "--case-id", "VP-001", "--requirement-id", "REQ-001",
            "--now", "2026-10-24T12:00:00+00:00"])
        # Constructed only as a negative caller; it never performs a mutation.
        bridge = operations._BridgeHost(host_identity(), {"kind": "main"}, root)
        before = repo_bytes(root)
        with self.assertRaises(operations.OperationError) as caught:
            tester_stage.run_host_stage(args, bridge, revision)
        self.assertEqual(caught.exception.code, "not_authorized", str(caught.exception))
        self.assertEqual(repo_bytes(root), before)
        with self.assertRaises(tester_stage.Refusal):
            tester_stage.run_host_stage(args, host, revision)
        self.assertEqual(repo_bytes(root), before)
        _open_pre_stage(self, fx)
        state = json.loads((root / state_ref).read_bytes())
        self.assertIn("dispatch_return", state["execution"])

    def test_cr011_create_bootstrap_capability_identity_reset_and_read_only_projection(self):
        _, root = _simple_delivery_repo(self)
        host = DirectHost(root)

        before = repo_bytes(root)
        with self.assertRaises(operations.OperationError) as caught:
            operations._create_workflow(root, {"workflow_name": "wf_quick_update"})
        self.assertEqual(caught.exception.code, "not_authorized", str(caught.exception))
        self.assertEqual(repo_bytes(root), before)

        created = serve(root, "create-workflow", {"workflow_name": "wf_quick_update"})["result"]
        workflow = created["workflow_id"]
        state_ref = f".agents/orchestration/runtime/{workflow}.json"
        view = serve(root, "inspect", {"workflow_id": workflow})["result"]
        self.assertEqual(view["revision"], digest_bytes((root / state_ref).read_bytes()))

        before = repo_bytes(root)
        for label, call in (
            ("bootstrap-publish", lambda: bootstrap.publish(root, state_ref, view["revision"])),
            ("bootstrap-publish-checked", lambda: bootstrap.publish_checked(root, state_ref, view["revision"])),
        ):
            with self.subTest(entry=label):
                with self.assertRaises(operations.OperationError) as refused:
                    call()
                self.assertEqual(refused.exception.code, "not_authorized", str(refused.exception))
                self.assertEqual(repo_bytes(root), before, label)
        operation_id = f"{workflow}:bootstrap-1"
        bootstrapped = serve(root, "submit", {
            "workflow_id": workflow, "expected_revision": view["revision"],
            "operation_id": operation_id, "action": "bootstrap-publish", "payload": {}})["result"]
        self.assertEqual(bootstrapped["status"], "committed", bootstrapped)
        self.assertIn(bootstrapped["result"]["outcome"], ("ready", "already_initialized"))
        state = json.loads((root / state_ref).read_bytes())
        self.assertIsNotNone(state["execution"]["project_knowledge"].get("policy"))

        # Wrong capability and wrong parent identity are refused without writes.
        after = repo_bytes(root)
        envelope = {"root": str(root), "actor": {"kind": "main"}, "method": "put-evidence",
                    "params": {"workflow_id": workflow, "name_hint": "note.json",
                               "content": {"note": "x"}},
                    "capability": CAPABILITY.decode("ascii")}
        raw = json.dumps(envelope).encode("utf-8")
        for label, passed, supplied in (
            ("capability-bytes", b"b" * 64, CAPABILITY.decode("ascii")),
            ("capability-envelope", CAPABILITY, "b" * 64),
        ):
            payload = dict(envelope, capability=supplied)
            with self.subTest(scenario=label):
                with self.assertRaises(operations.OperationError) as refused:
                    operations._serve_request(root, host_identity(), passed,
                                              json.dumps(payload).encode("utf-8"))
                self.assertEqual(refused.exception.code, "not_authorized", str(refused.exception))
                self.assertEqual(repo_bytes(root), after, label)
                self.assertIsNone(operations._DISPATCH.get())

        good_identity = host_identity()
        for label, identity in (
            ("different-pid", {**good_identity, "pid": os.getpid()}),
            ("different-instance", {**good_identity,
                                    "start_utc_ticks": str(int(good_identity["start_utc_ticks"]) + 1)}),
        ):
            with self.subTest(scenario=label):
                with self.assertRaises(operations.OperationError) as refused:
                    serve(root, "put-evidence",
                          {"workflow_id": workflow, "name_hint": "note.json",
                           "content": {"note": "x"}}, identity=identity)
                self.assertEqual(refused.exception.code, "not_authorized", str(refused.exception))
                self.assertEqual(repo_bytes(root), after, label)

        # A successful request resets the dispatcher context; direct mutations remain refused.
        evidence = serve(root, "put-evidence", {
            "workflow_id": workflow, "name_hint": "note.json",
            "content": {"note": "ok"}})["result"]
        self.assertTrue((root / evidence["ref"]).is_file())
        self.assertIsNone(operations._DISPATCH.get())
        after = repo_bytes(root)
        with self.assertRaises(operations.OperationError) as refused:
            operations._host_evidence(root, {"workflow_id": workflow, "name_hint": "after.json",
                                              "content": {"note": "after"}}, host, decision=False)
        self.assertEqual(refused.exception.code, "not_authorized", str(refused.exception))
        self.assertEqual(repo_bytes(root), after)
        revision = digest_bytes((root / state_ref).read_bytes())
        with self.assertRaises(operations.OperationError) as refused:
            operations.submit(root, workflow, revision, f"{workflow}:after-reset",
                              "bootstrap-publish", {}, host=host)
        self.assertEqual(refused.exception.code, "not_authorized", str(refused.exception))
        self.assertEqual(repo_bytes(root), after)

        # Read-only projections still work without any dispatcher context.
        projection = operations.inspect(root, workflow, host=host)
        self.assertEqual(projection["workflow_id"], workflow)
        stored = operations.operation(root, operation_id, host=host)
        self.assertEqual(stored["operation_id"], operation_id)
        inventory = runtime.inventory(root)
        self.assertIsInstance(inventory, dict)
        self.assertIn("workflows", inventory)
        self.assertEqual(repo_bytes(root), after)
        self.assertIsNone(operations._DISPATCH.get())

    def test_cr011_direct_recover_lock_and_native_callback_refused_without_writes(self):
        fx = _implementer_fixture(self)
        root, workflow, state_ref = fx["root"], fx["workflow"], fx["state_ref"]
        host = DirectHost(root)
        state = json.loads((root / state_ref).read_bytes())
        revision = digest_bytes((root / state_ref).read_bytes())

        before = repo_bytes(root)
        with self.assertRaises(operations.OperationError) as caught:
            recovery_control.recover_lock(root, state_ref, revision,
                                          {"diagnostic": {"ref": "x", "sha256": "0" * 64}})
        self.assertEqual(caught.exception.code, "not_authorized", str(caught.exception))
        self.assertEqual(repo_bytes(root), before)

        admitted = {"tool_call_id": fx["call_id"], "index": 0, "role": "implementer",
                    "status": "admitted"}
        before = repo_bytes(root)
        with self.assertRaises(operations.OperationError) as caught:
            operations._callback(root, workflow, fx["attempt_id"], admitted, host=host,
                                 reservation=fx["reservation"])
        self.assertEqual(caught.exception.code, "not_authorized", str(caught.exception))
        self.assertEqual(repo_bytes(root), before)

        # The same admitted callback through the host dispatcher succeeds.
        response = _native_event(fx, admitted, reservation=fx["reservation"])
        self.assertIn("pointer", response["result"])
        self.assertTrue((root / response["result"]["pointer"]["ref"]).is_file())

    def test_cr011_recover_lock_direct_refused_and_host_dispatched_recovery_succeeds(self):
        _, root = _simple_delivery_repo(self)
        host = DirectHost(root)
        created = serve(root, "create-workflow", {"workflow_name": "wf_quick_update"})["result"]
        workflow = created["workflow_id"]
        state_ref = f".agents/orchestration/runtime/{workflow}.json"
        view = serve(root, "inspect", {"workflow_id": workflow})["result"]
        bootstrapped = serve(root, "submit", {
            "workflow_id": workflow, "expected_revision": view["revision"],
            "operation_id": f"{workflow}:bootstrap-recovery",
            "action": "bootstrap-publish", "payload": {}})["result"]
        self.assertEqual(bootstrapped["status"], "committed", bootstrapped)
        state = json.loads((root / state_ref).read_bytes())
        expected = digest_bytes((root / state_ref).read_bytes())

        target = root / state_ref
        guard = guard_path(target)
        guard.write_text("b" * 32, encoding="ascii")
        lock = lock_path(target)
        lock.write_bytes(canonical_bytes({
            "contract": LOCK_CONTRACT, "state_name": target.name,
            "expected_state_sha256": expected, "operation": "bootstrap-publish",
            "boundary": None, "guard_token": "b" * 32, "token": "c" * 32}))
        diagnostic = recovery_control.retained_lock(root, state, {})["diagnostic"]
        diagnostic_ptr = pointer_file(
            root, f".agents/orchestration/runtime/{workflow}-evidence/lock-recovery.json",
            diagnostic)

        before = repo_bytes(root)
        with self.assertRaises(operations.OperationError) as refused:
            recovery_control.recover_lock(root, state_ref, expected,
                                          {"diagnostic": diagnostic_ptr})
        self.assertEqual(refused.exception.code, "not_authorized", str(refused.exception))
        self.assertEqual(repo_bytes(root), before)
        self.assertTrue(lock.is_file())

        recovered = serve(root, "submit", {
            "workflow_id": workflow, "expected_revision": expected,
            "operation_id": f"{workflow}:recover-lock", "action": "recover-lock",
            "payload": {"diagnostic": diagnostic_ptr}})["result"]
        self.assertEqual(recovered["status"], "committed", recovered)
        self.assertEqual(recovered["result"]["outcome"], "publication_lock_recovered")
        self.assertFalse(lock.exists())
        stored = operations.operation(root, f"{workflow}:recover-lock", host=host)
        self.assertEqual(stored["action"], "recover-lock")


class RecoveryMarkerTests(unittest.TestCase):
    """CR-013: a real start marker survives invalid recovery and retires on exact recovery."""

    def _marker_path(self, fx):
        return fx["root"] / fx["folder"] / "core-parent-live.json"

    def _start_real_attempt(self, fx):
        admitted = {"tool_call_id": fx["call_id"], "index": 0, "role": "implementer",
                    "status": "admitted"}
        started = {"tool_call_id": fx["call_id"], "index": 0, "role": "implementer",
                   "status": "started", "child_id": fx["child_id"],
                   "session_file": str(fx["session"])}
        _native_event(fx, admitted, reservation=fx["reservation"])
        _native_event(fx, started)
        marker = self._marker_path(fx)
        self.assertTrue(marker.is_file(), "real native start must retain the parent marker")
        return marker.read_bytes()

    def _submit_recovery(self, fx, payload, suffix):
        view = serve(fx["root"], "inspect", {"workflow_id": fx["workflow"]})["result"]
        return serve(fx["root"], "submit", {
            "workflow_id": fx["workflow"], "expected_revision": view["revision"],
            "operation_id": f"{fx['workflow']}:{suffix}", "action": "reconcile-snapshot",
            "payload": payload})

    def test_cr013_marker_survives_wrong_snapshot_baseline_drift_and_retires_on_integrate(self):
        fx = _implementer_fixture(self)
        fx["session"] = _child_session(self)
        marker_bytes = self._start_real_attempt(fx)
        root, workflow, workspace = fx["root"], fx["workflow"], fx["workspace"]
        allowed = fx["source"]
        (workspace / allowed).parent.mkdir(parents=True, exist_ok=True)
        (workspace / allowed).write_bytes(b"terminal implementation change\n")

        terminal = {"tool_call_id": fx["call_id"], "index": 0, "role": "implementer",
                    "status": "completed", "child_id": fx["child_id"],
                    "session_file": str(fx["session"])}
        with patch.object(operations, "_commit",
                          side_effect=CrashInjected("before terminal attempt CAS")):
            with self.assertRaises(CrashInjected):
                _native_event(fx, terminal)
        marker = self._marker_path(fx)
        self.assertEqual(marker.read_bytes(), marker_bytes)
        view = serve(root, "inspect", {"workflow_id": workflow})["result"]
        attempt = next(row for row in view["attempts"] if row["attempt_id"] == fx["attempt_id"])
        frozen = attempt["snapshot"]
        self.assertEqual(frozen["base_oid"], fx["workspace_base_oid"])
        base_oid = frozen["base_oid"]
        target_ref = fx["target_ref"]
        baseline_refs = _git_bytes(root, "for-each-ref", "--format=%(refname) %(objectname)")
        baseline_index = _git_bytes(root, "ls-files", "--stage", "-z")

        invalid_cases = (
            ("wrong-snapshot", {"attempt_id": fx["attempt_id"], "oid": "f" * 40,
                                "expected_old_oid": base_oid, "decision": "integrate"},
             "invalid_request"),
            ("wrong-baseline", {"attempt_id": fx["attempt_id"], "oid": frozen["oid"],
                                "expected_old_oid": "f" * 40, "decision": "integrate"},
             "invalid_request"),
        )
        for label, payload, expected_code in invalid_cases:
            with self.subTest(recovery=label):
                marker_before = marker.read_bytes()
                with self.assertRaises(operations.OperationError) as refused:
                    self._submit_recovery(fx, payload, "bad-" + label)
                self.assertEqual(refused.exception.code, expected_code, str(refused.exception))
                self.assertEqual(marker.read_bytes(), marker_before, label)
                self.assertNotEqual(marker.read_bytes(), b"")

        # Direct recovery entry point cannot mutate without the dispatcher context.
        state_now = json.loads((root / fx["state_ref"]).read_bytes())
        valid_payload = {"attempt_id": fx["attempt_id"], "oid": frozen["oid"],
                         "expected_old_oid": base_oid, "decision": "integrate"}
        before_reconcile = repo_bytes(root)
        with self.assertRaises(operations.OperationError) as refused:
            operations._reconcile(root, state_now, valid_payload, lambda *_: None)
        self.assertEqual(refused.exception.code, "not_authorized", str(refused.exception))
        self.assertEqual(marker.read_bytes(), marker_bytes)
        self.assertEqual(repo_bytes(root), before_reconcile)

        # Intervening target drift is refused without retiring the marker.
        drift_tree = _git(root, "rev-parse", base_oid + "^{tree}")
        drift_oid = _git(root, "commit-tree", drift_tree, "-p", base_oid, "-m", "intervening drift")
        _git(root, "update-ref", target_ref, drift_oid, base_oid)
        drifted = self._submit_recovery(fx, valid_payload, "integrate-drift")["result"]
        self.assertEqual(drifted["status"], "committed")
        self.assertEqual(drifted["result"]["disposition"], "drift_requires_recheck")
        self.assertEqual(marker.read_bytes(), marker_bytes)
        self.assertEqual(_git(root, "rev-parse", target_ref), drift_oid)
        self.assertEqual(_git_bytes(root, "ls-files", "--stage", "-z"), baseline_index)
        expected_refs = []
        for line in baseline_refs.decode("utf-8").splitlines():
            expected_refs.append(f"{target_ref} {drift_oid}"
                                 if line.startswith(target_ref + " ") else line)
        self.assertEqual(
            _git_bytes(root, "for-each-ref", "--format=%(refname) %(objectname)").decode(
                "utf-8").splitlines(), expected_refs)

        _git(root, "update-ref", target_ref, base_oid, drift_oid)
        recovered = self._submit_recovery(fx, valid_payload, "integrate-valid")["result"]
        self.assertEqual(recovered["status"], "committed")
        self.assertEqual(recovered["result"]["disposition"], "integrated")
        self.assertFalse(marker.exists(), "valid recovery must retire the real marker")
        self.assertEqual((root / fx["source"]).read_bytes(), b"terminal implementation change\n")

    def test_cr013_no_snapshot_integrate_refused_marker_survives_then_reject_retires(self):
        fx = _implementer_fixture(self)
        fx["session"] = _child_session(self)
        marker_bytes = self._start_real_attempt(fx)
        root, workflow = fx["root"], fx["workflow"]
        terminal = {"tool_call_id": fx["call_id"], "index": 0, "role": "implementer",
                    "status": "completed", "child_id": fx["child_id"],
                    "session_file": str(fx["session"])}
        with patch.object(operations.snapshot, "freeze",
                          side_effect=CrashInjected("after terminal retention before snapshot")):
            with self.assertRaises(CrashInjected):
                _native_event(fx, terminal)
        marker = self._marker_path(fx)
        self.assertEqual(marker.read_bytes(), marker_bytes)

        view = serve(root, "inspect", {"workflow_id": workflow})["result"]
        attempt = next(row for row in view["attempts"] if row["attempt_id"] == fx["attempt_id"])
        self.assertEqual(attempt["settlement"], "snapshot_unavailable")
        recovery = attempt["recovery"]
        target_before = _git(root, "rev-parse", fx["target_ref"])
        index_before = _git_bytes(root, "ls-files", "--stage", "-z")

        wrong_decision = {"attempt_id": fx["attempt_id"], "oid": recovery["oid"],
                          "expected_old_oid": recovery["expected_old_oid"],
                          "decision": "integrate"}
        with self.assertRaises(operations.OperationError) as refused:
            self._submit_recovery(fx, wrong_decision, "no-snapshot-integrate")
        self.assertEqual(refused.exception.code, "invalid_request", str(refused.exception))
        self.assertEqual(marker.read_bytes(), marker_bytes)

        accepted = self._submit_recovery(fx, dict(recovery), "no-snapshot-reject")["result"]
        self.assertEqual(accepted["status"], "committed")
        self.assertEqual(accepted["result"]["disposition"], "rejected")
        self.assertEqual(accepted["result"]["reason"], "snapshot_unavailable")
        self.assertFalse(marker.exists(), "valid rejection must retire the real marker")
        self.assertEqual(_git(root, "rev-parse", fx["target_ref"]), target_before)
        self.assertEqual(_git_bytes(root, "ls-files", "--stage", "-z"), index_before)
        self.assertFalse((root / fx["source"]).exists())


class NestedSupportInventoryTests(unittest.TestCase):
    """CR-012: sibling delegation records govern nested-support inventory."""

    def _root(self):
        temporary = tempfile.TemporaryDirectory(prefix="round2-inventory-")
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name).resolve()
        _git(root, "init", "-q")
        _git(root, "config", "user.name", "fixture")
        _git(root, "config", "user.email", "fixture@example.invalid")
        _git(root, "config", "commit.gpgsign", "false")
        source = REPO / ".agents/orchestration"
        target = root / ".agents/orchestration"
        target.mkdir(parents=True)
        shutil.copytree(source / "wf_feature_development", target / "wf_feature_development")
        shutil.copy2(source / "runtime-state.common.schema.json",
                     target / "runtime-state.common.schema.json")
        (root / ".gitignore").write_text(".agents/orchestration/runtime/\n", encoding="utf-8")
        _git(root, "add", ".gitignore", ".agents/orchestration")
        _git(root, "commit", "-q", "-m", "fixture")
        return root

    def _state(self, workflow, *, phase="COMPLETED"):
        text = (REPO / ".agents/orchestration/wf_feature_development/state-model.md").read_text(
            encoding="utf-8")
        template = json.loads(re.search(
            r"## Runtime state template[\s\S]*?```json\n([\s\S]*?)\n```", text).group(1))
        state = copy.deepcopy(template)
        state["workflow_id"] = workflow
        state["workflow_name"] = "wf_feature_development"
        state["current_state"] = phase
        state["status"] = "completed" if phase == "COMPLETED" else "running"
        state["previous_state"] = "CODE_REVIEW" if phase == "COMPLETED" else None
        state["active_agent"] = "main" if phase == "COMPLETED" else state["active_agent"]
        state["history"] = ([{"state": "CODE_REVIEW", "agent": "code_reviewer",
                              "outcome": "completed", "at": "2026-10-24T12:00:00+00:00"}]
                            if phase == "COMPLETED" else [])
        state.setdefault("metadata", {})["updated_at"] = "2026-10-24T12:00:00+00:00"
        execution = state.setdefault("execution", {})
        if not isinstance(execution.get("project_knowledge"), dict):
            execution["project_knowledge"] = {}
        return state

    def _write_workflow(self, root, workflow):
        folder = root / ".agents/orchestration/runtime"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{workflow}.json").write_bytes(canonical_bytes(self._state(workflow)))
        return workflow

    def _support_dir(self, root):
        directory = root / ".agents/orchestration/runtime/nested-support"
        directory.mkdir(parents=True, exist_ok=True)
        return directory

    def _record(self, root, did, *, parent_kind="request", workflow_id=None, attempt_id=None,
                host=None, status="active", started_at="2026-12-20T00:00:00+00:00",
                finished_at=None, parent_id="parent-1", create_dir=True):
        directory = self._support_dir(root)
        value = {
            "delegation_id": did, "parent_kind": parent_kind, "workflow_id": workflow_id,
            "attempt_id": attempt_id, "parent_id": parent_id,
            "child_id": parent_id + "." + did, "host": host or host_identity(),
            "status": status, "started_at": started_at, "finished_at": finished_at,
        }
        path = directory / f"{did}.delegation.json"
        path.write_bytes(canonical_bytes(value))
        child = directory / did
        if status == "active" and create_dir:
            child.mkdir()
        return path, child

    def _exited_host(self):
        return {"pid": 2_000_000_000, "start_utc_ticks": "1000",
                "domain": host_identity()["domain"]}

    def _unknown_host(self):
        return {"pid": 12345, "start_utc_ticks": "1000",
                "domain": {"provider": "linux", "boot_id": "fixture-boot",
                           "pid_namespace": "fixture-namespace"}}

    def test_cr012_workflow_parent_active_keeps_parent_unsettled(self):
        root = self._root()
        workflow = self._write_workflow(root, "wf-parent")
        baseline = runtime.inventory(root)
        self.assertTrue(baseline["complete"], baseline)
        self.assertFalse(baseline["unsettled"], baseline)
        self._record(root, "delegation-a", parent_kind="workflow", workflow_id=workflow)
        result = runtime.inventory(root)
        self.assertTrue(result["complete"], result)
        self.assertTrue(result["unsettled"], result)
        row = next(row for row in result["workflows"] if row["workflow_id"] == workflow)
        self.assertFalse(row["settled"], row)
        self.assertIn("nested_support_active", row["reasons"], row)
        self.assertEqual(result["controls"], [], result)

    def test_cr012_standalone_active_live_and_unknown_host_are_controls_exited_is_ignored(self):
        live_root = self._root()
        workflow = self._write_workflow(live_root, "wf-base")
        live_path, _ = self._record(live_root, "delegation-live", parent_kind="request")
        live = runtime.inventory(live_root)
        self.assertTrue(live["complete"], live)
        self.assertTrue(live["unsettled"], live)
        self.assertEqual(live["controls"], [{"root": str(live_root),
                                             "delegation_id": "delegation-live",
                                             "reason": "nested_support_active"}], live)
        self.assertTrue(next(row for row in live["workflows"]
                             if row["workflow_id"] == workflow)["settled"])
        self.assertNotIn(str(live_path), live["ignored"])

        exited_root = self._root()
        self._write_workflow(exited_root, "wf-base")
        _, exited_dir = self._record(exited_root, "delegation-exited", parent_kind="request",
                                     host=self._exited_host())
        exited = runtime.inventory(exited_root)
        self.assertTrue(exited["complete"], exited)
        self.assertFalse(exited["unsettled"], exited)
        self.assertEqual(exited["controls"], [], exited)
        self.assertIn(str(exited_dir), exited["ignored"], exited)

        unknown_root = self._root()
        self._write_workflow(unknown_root, "wf-base")
        self._record(unknown_root, "delegation-unknown", parent_kind="review",
                     host=self._unknown_host())
        unknown = runtime.inventory(unknown_root)
        self.assertTrue(unknown["complete"], unknown)
        self.assertTrue(unknown["unsettled"], unknown)
        self.assertEqual(len(unknown["controls"]), 1, unknown)
        self.assertEqual(unknown["controls"][0]["reason"], "nested_support_active")

    def test_cr012_finished_delegation_is_ignored(self):
        root = self._root()
        workflow = self._write_workflow(root, "wf-base")
        standalone, _ = self._record(
            root, "delegation-done", parent_kind="request", status="finished", create_dir=False,
            finished_at="2026-12-20T00:05:00+00:00")
        workflow_done, _ = self._record(
            root, "delegation-wf-done", parent_kind="workflow", workflow_id=workflow,
            status="finished", create_dir=False, finished_at="2026-12-20T00:05:00+00:00")
        result = runtime.inventory(root)
        self.assertTrue(result["complete"], result)
        self.assertFalse(result["unsettled"], result)
        self.assertEqual(result["controls"], [], result)
        self.assertIn(str(standalone), result["ignored"], result)
        self.assertIn(str(workflow_done), result["ignored"], result)
        row = next(row for row in result["workflows"] if row["workflow_id"] == workflow)
        self.assertTrue(row["settled"], row)
        self.assertEqual(row["reasons"], [], row)

    def test_cr012_orphan_malformed_and_stray_entries_are_incomplete(self):
        for label in ("orphan", "malformed", "stray", "unsafe-child"):
            with self.subTest(entry=label):
                root = self._root()
                folder = root / ".agents/orchestration/runtime"
                directory = self._support_dir(root)
                if label == "orphan":
                    (directory / "orphan-delegation").mkdir()
                elif label == "malformed":
                    record, _ = self._record(root, "bad-delegation", create_dir=False)
                    value = json.loads(record.read_text(encoding="utf-8"))
                    value["status"] = "active"
                    value["finished_at"] = "2026-12-20T00:05:00+00:00"
                    record.write_bytes(canonical_bytes(value))
                elif label == "stray":
                    (directory / "stray.txt").write_text("not delegated\n", encoding="utf-8")
                else:
                    record, _ = self._record(root, "bad-child", create_dir=False)
                    value = json.loads(record.read_text(encoding="utf-8"))
                    value["child_id"] = "another-parent.bad-child"
                    record.write_bytes(canonical_bytes(value))
                result = runtime.inventory(root)
                self.assertFalse(result["complete"], result)
                self.assertTrue(result["unsettled"], result)
                self.assertTrue(folder.is_dir())


class InventoryAuditBoundaryTests(unittest.TestCase):
    """CR-015: default inventory reports live controls only; audit adds historical warnings."""

    def _root(self):
        temporary = tempfile.TemporaryDirectory(prefix="round2-audit-")
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name).resolve()
        _git(root, "init", "-q")
        _git(root, "config", "user.name", "fixture")
        _git(root, "config", "user.email", "fixture@example.invalid")
        _git(root, "config", "commit.gpgsign", "false")
        source = REPO / ".agents/orchestration"
        target = root / ".agents/orchestration"
        target.mkdir(parents=True)
        shutil.copytree(source / "wf_feature_development", target / "wf_feature_development")
        shutil.copytree(source / "wf_quick_update", target / "wf_quick_update")
        shutil.copy2(source / "runtime-state.common.schema.json",
                     target / "runtime-state.common.schema.json")
        (root / ".gitignore").write_text(".agents/orchestration/runtime/\n", encoding="utf-8")
        _git(root, "add", ".gitignore", ".agents/orchestration")
        _git(root, "commit", "-q", "-m", "fixture")
        runtime_dir = root / ".agents/orchestration/runtime"
        runtime_dir.mkdir(parents=True, exist_ok=True)
        return root

    def _template(self, phase="COMPLETED", workflow_name="wf_feature_development"):
        text = (REPO / ".agents/orchestration" / workflow_name / "state-model.md").read_text(
            encoding="utf-8")
        template = json.loads(re.search(
            r"## Runtime state template[\s\S]*?```json\n([\s\S]*?)\n```", text).group(1))
        state = copy.deepcopy(template)
        if phase == "COMPLETED":
            state.update(current_state="COMPLETED", status="completed",
                         previous_state="CODE_REVIEW", active_agent="main",
                         history=[{"state": "CODE_REVIEW", "agent": "code_reviewer",
                                   "outcome": "completed", "at": "2026-10-24T12:00:00+00:00"}])
        elif phase == "DEFERRED":
            state.update(current_state="DEFERRED", status="deferred",
                         previous_state="CODE_REVIEW", active_agent="main",
                         history=[])
        state.setdefault("metadata", {})["updated_at"] = "2026-10-24T12:00:00+00:00"
        execution = state.setdefault("execution", {})
        if not isinstance(execution.get("project_knowledge"), dict):
            execution["project_knowledge"] = {}
        return state

    def _write_state(self, root, workflow, state, workflow_name="wf_feature_development"):
        folder = root / ".agents/orchestration/runtime"
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / f"{workflow}.json"
        state["workflow_id"] = workflow
        state["workflow_name"] = workflow_name
        target.write_bytes(canonical_bytes(state))
        return target

    def _pointer(self, root, workflow, name, value):
        ref = f".agents/orchestration/runtime/{workflow}-evidence/{name}"
        target = root / ref
        target.parent.mkdir(parents=True, exist_ok=True)
        raw = canonical_bytes(value)
        target.write_bytes(raw)
        return {"ref": ref, "sha256": digest_bytes(raw)}

    def _build_live_kinds(self):
        root = self._root()
        self._write_state(root, "wf-nonterminal", self._template("REQUIREMENT_ANALYSIS"))
        self._write_state(root, "wf-deferred", self._template("DEFERRED", "wf_quick_update"),
                          workflow_name="wf_quick_update")
        self._write_state(root, "wf-completed", self._template())
        for key in ("outstanding_boundary", "expected_review", "dispatch_claim",
                    "correction_boundary", "correction_claim", "partial_recovery"):
            workflow = "wf-" + key.replace("_", "-")
            state = self._template()
            state["execution"]["project_knowledge"][key] = {
                "ref": f".agents/orchestration/runtime/{workflow}-evidence/control.json",
                "sha256": "a" * 64}
            self._write_state(root, workflow, state)
        # Pending publication control with a valid pending operation receipt.
        workflow = "wf-pending-publication"
        state = self._template()
        request = {"workflow_id": workflow, "expected_revision": "a" * 64,
                   "operation_id": f"{workflow}:pending-1", "action": "transition-publish",
                   "payload": {"event": "approved", "target": "PLAN_REVIEW",
                               "decision": {"ref": "x", "sha256": "a" * 64}}}
        record = self._pointer(root, workflow, "pending-operation.json", {
            "contract": "knowledge-operation/v1", "request": request,
            "request_sha256": operations._request_digest(request),
            "status": "pending", "previous": None})
        state["operation_head"] = record
        self._write_state(root, workflow, state)
        # Unmatched claim and outstanding attempt.
        workflow = "wf-attempt-controls"
        state = self._template()
        aid = "a" * 64
        attempt = self._pointer(root, workflow, "attempt.json", {
            "workflow_id": workflow, "attempt_id": aid, "status": "open"})
        state["execution"]["project_knowledge"]["attempts"] = {aid: attempt}
        self._write_state(root, workflow, state)
        # Interruption cleanup pending with its original claim record.
        workflow = "wf-interruption"
        state = self._template()
        attempt = self._pointer(root, workflow, "attempt.json", {
            "workflow_id": workflow, "attempt_id": aid, "status": "interrupted",
            "outcome": "interrupted"})
        claim_request = {"workflow_id": workflow, "operation_id": f"{workflow}:claim-1",
                         "action": "claim", "expected_revision": "a" * 64, "payload": {}}
        claim = self._pointer(root, workflow, "claim.json", {
            "contract": "knowledge-operation/v1", "request": claim_request,
            "request_sha256": operations._request_digest(claim_request),
            "result": {"attempt_id": aid}, "status": "committed",
            "error": None, "previous": None})
        post_state = copy.deepcopy(state)
        post_state["execution"]["project_knowledge"]["attempts"] = {aid: attempt}
        post = self._pointer(root, workflow, "post-interruption.json", post_state)
        interrupted_request = {"workflow_id": workflow, "operation_id": f"{workflow}:interrupt-1",
                               "action": "interrupted", "expected_revision": "a" * 64,
                               "payload": {"attempt_id": aid, "consent": None}}
        interrupted = self._pointer(root, workflow, "interrupted.json", {
            "contract": "knowledge-operation/v1", "request": interrupted_request,
            "request_sha256": operations._request_digest(interrupted_request),
            "result": {"attempt_id": aid}, "status": "committed", "error": None,
            "postimage": post, "previous": claim})
        state["execution"]["project_knowledge"]["attempts"] = {aid: attempt}
        state["operation_head"] = interrupted
        self._write_state(root, workflow, state)
        # Evidence-directory marker controls.
        for workflow, marker in (
            ("wf-parent-marker", "core-parent-live.json"),
            ("wf-delegated-marker", "core-delegated-writer-live.json"),
            ("wf-stop-fence", "core-stop-fence-a.json"),
            ("wf-evidence-lock", "fixture.lock"),
        ):
            self._write_state(root, workflow, self._template())
            target = root / f".agents/orchestration/runtime/{workflow}-evidence/{marker}"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("{\"marker\":true}\n", encoding="utf-8")
        # Delegated writer reservation without its terminal proof.
        workflow = "wf-unsettled-writer"
        self._write_state(root, workflow, self._template())
        writer = root / f".agents/orchestration/runtime/{workflow}-evidence/core-writer-{'d' * 64}.json"
        writer.parent.mkdir(parents=True, exist_ok=True)
        writer.write_bytes(canonical_bytes({
            "contract": "knowledge-core-delegated-writer/v1", "workflow_id": workflow,
            "attempt_id": "missing-attempt"}))
        # Unresolved finalization journal.
        workflow = "wf-unresolved-finalization"
        self._write_state(root, workflow, self._template())
        journal = root / f".agents/orchestration/runtime/{workflow}-evidence/core-finalization-journal-abc.json"
        journal.parent.mkdir(parents=True, exist_ok=True)
        journal.write_text("{\"journal\":true}\n", encoding="utf-8")
        # Publication lock file and its workflow.
        workflow = "wf-publication-lock"
        self._write_state(root, workflow, self._template())
        (root / ".agents/orchestration/runtime" / f"{workflow}-core-update.lock").write_text(
            "{}\n", encoding="utf-8")
        # Workflow-parent nested support active.
        workflow = "wf-nested-parent"
        self._write_state(root, workflow, self._template())
        support = root / ".agents/orchestration/runtime/nested-support"
        support.mkdir(parents=True, exist_ok=True)
        did = "wf-nested-delegation"
        (support / f"{did}.delegation.json").write_bytes(canonical_bytes({
            "delegation_id": did, "parent_kind": "workflow", "workflow_id": workflow,
            "attempt_id": None, "parent_id": "parent-1", "child_id": "parent-1." + did,
            "host": host_identity(), "status": "active",
            "started_at": "2026-12-20T00:00:00+00:00", "finished_at": None}))
        (support / did).mkdir()
        # Standalone nested support active with a live host is a checkout-level control.
        did = "standalone-delegation"
        (support / f"{did}.delegation.json").write_bytes(canonical_bytes({
            "delegation_id": did, "parent_kind": "request", "workflow_id": None,
            "attempt_id": None, "parent_id": "parent-2", "child_id": "parent-2." + did,
            "host": host_identity(), "status": "active",
            "started_at": "2026-12-20T00:00:00+00:00", "finished_at": None}))
        (support / did).mkdir()
        return root

    @staticmethod
    def _live_projection(result):
        return {
            "complete": result["complete"],
            "roots": result["roots"],
            "unsettled": result["unsettled"],
            "ignored": sorted(result["ignored"]),
            "controls": sorted(result["controls"], key=lambda item: item["delegation_id"]),
            "workflows": {
                row["workflow_id"]: {key: row[key] for key in
                                     ("root", "workflow_id", "revision", "state", "status",
                                      "planner_permitted", "settled", "reasons")}
                for row in result["workflows"]},
        }

    def test_cr015_default_and_audit_agree_on_live_controls_and_default_has_no_warnings(self):
        root = self._build_live_kinds()
        default = runtime.inventory(root)
        audited = runtime.inventory(root, audit=True)
        self.assertTrue(default["complete"], default)
        self.assertEqual(self._live_projection(default), self._live_projection(audited))
        self.assertTrue(all(row["warnings"] == [] for row in default["workflows"]), default)
        self.assertTrue(any(row["warnings"] for row in audited["workflows"]), audited)
        reasons = {row["workflow_id"]: row["reasons"] for row in default["workflows"]}
        expected = {
            "wf-nonterminal": "nonterminal",
            "wf-deferred": "deferred",
            "wf-outstanding-boundary": "outstanding_boundary",
            "wf-expected-review": "expected_review",
            "wf-dispatch-claim": "dispatch_claim",
            "wf-correction-boundary": "correction_boundary",
            "wf-correction-claim": "correction_claim",
            "wf-partial-recovery": "partial_recovery",
            "wf-pending-publication": "pending_publication",
            "wf-attempt-controls": "outstanding_attempt",
            "wf-interruption": "interruption_cleanup_pending",
            "wf-parent-marker": "core-parent-live.json",
            "wf-delegated-marker": "core-delegated-writer-live.json",
            "wf-stop-fence": "core-stop-fence-a.json",
            "wf-evidence-lock": "fixture.lock",
            "wf-unsettled-writer": "unsettled_delegated_writer",
            "wf-unresolved-finalization": "unresolved_finalization",
            "wf-publication-lock": "publication_lock",
            "wf-nested-parent": "nested_support_active",
        }
        for workflow, reason in expected.items():
            with self.subTest(workflow=workflow, reason=reason):
                self.assertIn(reason, reasons[workflow], reasons[workflow])
        self.assertIn("unmatched_claim", reasons["wf-attempt-controls"], reasons["wf-attempt-controls"])
        self.assertEqual(len(default["controls"]), 1, default)
        self.assertEqual(default["controls"][0]["reason"], "nested_support_active")
        self.assertTrue(default["unsettled"])
        self.assertTrue(next(row for row in default["workflows"]
                             if row["workflow_id"] == "wf-completed")["settled"])

    def test_cr015_inventory_cli_default_and_audit(self):
        root = self._root()
        self._write_state(root, "wf-term", self._template())
        script = SCRIPTS / "knowledge_runtime.py"
        default_proc = subprocess.run(
            [sys.executable, str(script), "--inventory", "--root", str(root)],
            capture_output=True, text=True, encoding="utf-8", timeout=120)
        audit_proc = subprocess.run(
            [sys.executable, str(script), "--inventory", "--root", str(root), "--audit"],
            capture_output=True, text=True, encoding="utf-8", timeout=120)
        self.assertEqual(default_proc.returncode, 0, default_proc.stdout + default_proc.stderr)
        self.assertEqual(audit_proc.returncode, 0, audit_proc.stdout + audit_proc.stderr)
        default = json.loads(default_proc.stdout)
        audited = json.loads(audit_proc.stdout)
        self.assertEqual(self._live_projection(default), self._live_projection(audited))
        self.assertTrue(all(row["warnings"] == [] for row in default["workflows"]), default)
        self.assertTrue(any(row["warnings"] for row in audited["workflows"]), audited)


if __name__ == "__main__":
    unittest.main()
