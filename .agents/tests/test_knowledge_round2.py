"""Round-2 remediation vectors: host authority, nested support inventory, marker retention, audit boundary.

Every scenario runs against an isolated temporary Git checkout and uses the
single host-request seam for mutations. Direct calls without dispatcher context
are negative vectors only.
"""
from __future__ import annotations

import argparse
import contextlib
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
from knowledge_projection import envelope as projection_envelope  # noqa: E402
from inventory_cr010_vectors import valid_attempt  # noqa: E402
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


def _plan_workspace(case, workflow="p1-plan-publish"):
    """Real QUICK_PLANNING fixture ready for a host transition to PLAN_REVIEW."""
    from knowledge_transition import build_decision, model

    workflow_name = "wf_quick_update"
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


def _implementer_fixture(case, workflow="p1-plan-publish"):
    """Bound fixture with an armed, claimed implementer attempt and reservation."""
    fx = _plan_workspace(case, workflow)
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
        execution["project_knowledge"].update(projection_envelope(5))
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
                    "partial_recovery"):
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
        aid, attempt = valid_attempt(self._pointer, root, workflow, "open")
        state["execution"]["project_knowledge"]["attempts"] = {aid: attempt}
        self._write_state(root, workflow, state)
        # Interruption cleanup pending with its original claim record.
        workflow = "wf-interruption"
        state = self._template()
        aid, attempt = valid_attempt(self._pointer, root, workflow, "interrupted")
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
            "wf-outstanding-boundary": "outstanding_boundary",
            "wf-expected-review": "expected_review",
            "wf-dispatch-claim": "dispatch_claim",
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
        self.assertEqual(reasons["wf-deferred"], [],
                         "Phase 2 behavior missing: a clean DEFERRED workflow is terminal and is not a control")
        self.assertIn("unmatched_claim", reasons["wf-attempt-controls"], reasons["wf-attempt-controls"])
        self.assertEqual(len(default["controls"]), 1, default)
        self.assertEqual(default["controls"][0]["reason"], "nested_support_active")
        self.assertTrue(default["unsettled"])
        self.assertTrue(next(row for row in default["workflows"]
                             if row["workflow_id"] == "wf-completed")["settled"])
        self.assertTrue(next(row for row in default["workflows"]
                             if row["workflow_id"] == "wf-deferred")["settled"],
                        "Phase 2 behavior missing: a clean DEFERRED workflow must be settled")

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


class SessionlessSuccessorTests(unittest.TestCase):
    """Phase 2 PRE (VP-008/VP-009, REQ-005): `successor` appends one user-decided head correction through the
    host submit path; it is refused while the frontier is open, reverts a linked receipt in one CAS, stales
    later uses through the open cutoff (repeated uses included) and rewinds to the earliest creator/use phase."""

    # --- Pinned Phase 2 B command surface (design 5.1-5.4, plan CHG-009). Adjust names here only. ---
    @staticmethod
    def successor_payload(kind, target, reason, decision):
        return {"kind": kind, "target": target, "reason": reason, "user_decision_ref": decision}

    @staticmethod
    def target(kind, ref):
        return {"kind": kind, "ref": ref}

    @staticmethod
    def non_delivery_payload(attempt_id, reason_ref):
        return {"attempt_id": attempt_id, "reason_ref": reason_ref}

    def stale_seqs(self, result):
        entries = result.get("stale")
        self.assertIsInstance(entries, list, "successor must report stale[]")
        return {entry["publication_seq"] if isinstance(entry, dict) else entry for entry in entries}

    # Fact kinds the cutoff never stales (design 5.4: control, provenance, grant, user decision, budget).
    UNSTALED_KINDS = frozenset({"control", "provenance", "grant", "user_decision", "decision", "budget"})

    def decision(self, fx, text):
        """user_decision_ref: an immutable put-evidence pointer quoting the user's decision."""
        return serve(fx["root"], "put-evidence", {
            "workflow_id": fx["workflow"], "name_hint": "p2-user-decision.md",
            "content_text": f"User decision: {text}\n"})["result"]

    def state(self, fx):
        return json.loads((fx["root"] / fx["state_ref"]).read_bytes())

    def knowledge(self, fx):
        return self.state(fx)["execution"]["project_knowledge"]

    def view(self, fx):
        return serve(fx["root"], "inspect", {"workflow_id": fx["workflow"]})["result"]

    def attempt(self, fx):
        return next(row for row in self.view(fx)["attempts"] if row["attempt_id"] == fx["attempt_id"])

    def receipt(self, fx):
        entry = self.attempt(fx)
        self.assertIsInstance(entry.get("receipt"), dict, "an integrated attempt must expose its receipt")
        self.assertIn("receipt_id", entry["receipt"])
        return entry["receipt"]

    def request(self, fx, name, action, payload, *, revision=None):
        if revision is None:
            revision = self.view(fx)["revision"]
        fx.setdefault("revisions", {})[name] = revision
        return serve(fx["root"], "submit", {
            "workflow_id": fx["workflow"], "expected_revision": revision,
            "operation_id": f"{fx['workflow']}:p2-{name}", "action": action,
            "payload": payload})["result"]

    def submit(self, fx, name, action, payload):
        try:
            return self.request(fx, name, action, payload)
        except operations.OperationError as error:
            self.fail(f"Phase 2 behavior missing: {action!r} refused with "
                      f"{getattr(error, 'code', None)}: {error}")

    def replay(self, fx, name, action, payload):
        return self.request(fx, name, action, payload, revision=fx["revisions"][name])

    def refused(self, fx, name, action, payload, *, revision=None):
        """Host refusal with no state, evidence, ref or index effect; an unsupported action is Phase 2 missing."""
        if revision is None:
            revision = self.view(fx)["revision"]
        before = repo_bytes(fx["root"])
        with self.assertRaises(operations.OperationError) as caught:
            self.request(fx, name, action, payload, revision=revision)
        if "supported action" in str(caught.exception):
            self.fail(f"Phase 2 behavior missing: {action!r} is not a host action: {caught.exception}")
        self.assertEqual(repo_bytes(fx["root"]), before, f"{name}: refusal must not mutate anything")
        return caught.exception

    def integrated(self):
        """Implementer attempt with a real terminal return, frozen snapshot and integrated (pending) receipt."""
        fx = _implementer_fixture(self)
        fx["session"] = _child_session(self)
        root, workspace, call, child = fx["root"], fx["workspace"], fx["call_id"], fx["child_id"]
        event = {"tool_call_id": call, "index": 0, "role": "implementer",
                 "child_id": child, "session_file": str(fx["session"])}
        _native_event(fx, {"tool_call_id": call, "index": 0, "role": "implementer",
                           "status": "admitted"}, reservation=fx["reservation"])
        _native_event(fx, {**event, "status": "started"})
        (workspace / fx["source"]).parent.mkdir(parents=True, exist_ok=True)
        (workspace / fx["source"]).write_bytes(b"p2 integrated implementation bytes\n")
        _native_event(fx, {**event, "status": "completed"})
        frozen = self.attempt(fx).get("snapshot")
        if frozen is None:
            frozen = snapshot.freeze(root, {
                "attempt_id": fx["attempt_id"], "path": str(workspace),
                "branch_ref": _git(workspace, "symbolic-ref", "-q", "HEAD"),
                "target_ref": fx["target_ref"], "base_oid": fx["workspace_base_oid"]})["snapshot"]
        response = self.request(fx, "integrate", "reconcile-snapshot", {
            "attempt_id": fx["attempt_id"], "oid": frozen["oid"],
            "expected_old_oid": frozen["base_oid"], "decision": "integrate"})
        self.assertEqual(response["result"]["disposition"], "integrated", response)
        fx.update(integrated_oid=_git(root, "rev-parse", "HEAD"), base_oid=frozen["base_oid"],
                  base_tree=_git(root, "rev-parse", frozen["base_oid"] + "^{tree}"))
        self.assertEqual(fx["integrated_oid"], frozen["oid"])
        return fx

    def reached_pre(self):
        fx = _plan_workspace(self)
        _move_to_plan_review(self, fx)
        _approve_plan(self, fx)
        _bind_plan(self, fx)
        _move_to_pre(self, fx)
        return fx

    def ledger(self, fx):
        publications = self.knowledge(fx).get("publications")
        self.assertIsInstance(publications, list,
                              "Phase 2 behavior missing: append-only publications[] ledger in project_knowledge")
        self.assertTrue(publications, "Phase 2 behavior missing: every writer state publishes a ledger group")
        return publications

    @staticmethod
    def fact_ref(fact):
        ref = fact["ref"]
        return ref["ref"] if isinstance(ref, dict) else ref

    def uses_of(self, publications, pointer):
        """(first recognizing publication, later publications whose business facts reference the pointer)."""
        wanted = pointer["ref"]
        hits = [item for item in publications
                if any(self.fact_ref(fact) == wanted for fact in item["facts"])]
        self.assertTrue(hits, f"Phase 2 behavior missing: no publication recognizes {wanted}")
        later = [item for item in hits[1:]
                 if any(self.fact_ref(fact) == wanted and fact["kind"] not in self.UNSTALED_KINDS
                        for fact in item["facts"])]
        return hits[0], later

    # ---- VP-008 (B8): frontier, linked revert, head rules ----

    def test_p2_v008_revert_receipt_refused_while_frontier_open_then_reverts_once_when_closed(self):
        fx = self.integrated()
        root, workflow = fx["root"], fx["workflow"]
        receipt = self.receipt(fx)
        decision = self.decision(fx, "revert the integrated receipt")
        payload = self.successor_payload(
            "revert", self.target("receipt", receipt["receipt_id"]), "integrated delta is wrong", decision)

        refusal = self.refused(fx, "revert-open", "successor", payload)
        listed = f"{getattr(refusal, 'code', '')} {refusal} {getattr(refusal, 'details', '')}"
        self.assertIn(fx["attempt_id"], listed,
                      "an open-frontier refusal must list the work that has to close first")
        self.assertEqual(_git(root, "rev-parse", "HEAD"), fx["integrated_oid"])

        reason = serve(root, "put-evidence", {
            "workflow_id": workflow, "name_hint": "p2-non-delivery-reason.md",
            "content_text": "Return is wrong; keep the integrated delta and record non-delivery.\n"})["result"]
        self.submit(fx, "non-delivery", "non-delivery", self.non_delivery_payload(fx["attempt_id"], reason))
        self.assertEqual(_git(root, "rev-parse", "HEAD"), fx["integrated_oid"],
                         "closing the frontier must not touch the integrated effect")

        response = self.submit(fx, "revert", "successor", payload)
        self.assertEqual(response["status"], "committed", response)
        result = response["result"]
        self.assertIsInstance(result.get("publication_seq"), int, "successor must report its publication_seq")
        self.assertIn("stale", result)
        self.assertIsInstance(result.get("git"), dict, "revert must report its Git disposition")
        head = _git(root, "rev-parse", "HEAD")
        self.assertNotEqual(head, fx["integrated_oid"])
        self.assertEqual(_git(root, "rev-parse", head + "^{tree}"), fx["base_tree"],
                         "the revert must restore the pre-integration tree")
        self.assertFalse((root / fx["source"]).exists())
        self.assertEqual((root / fx["dirty_rel"]).read_bytes(), fx["dirty_bytes"],
                         "unrelated local edits must stay byte-identical")
        settlement = self.attempt(fx).get("settlement")
        self.assertIsInstance(settlement, dict, "a reverted receipt needs a recorded settlement")
        self.assertEqual(settlement.get("kind"), "reverted")
        self.assertEqual([item for item in self.view(fx)["blockers"]
                          if str(item).startswith("integrated_debt")], [], "revert must close the debt")

        commits = _git(root, "rev-list", "--count", "HEAD")
        self.assertEqual(self.replay(fx, "revert", "successor", payload), response)
        self.assertEqual(_git(root, "rev-parse", "HEAD"), head, "replay must never revert twice")
        self.assertEqual(_git(root, "rev-list", "--count", "HEAD"), commits)

    def test_p2_v008_successor_accepts_only_current_head_of_allowed_kinds_without_fork_cycle_or_replace(self):
        fx = self.reached_pre()
        root = fx["root"]
        decision = self.decision(fx, "invalidate the sealed plan check")
        head = self.target("evidence", fx["checked"])
        approval_ref = self.state(fx)["approval"]["knowledge_approval_ref"]
        unknown = self.target("evidence", {"ref": fx["folder"] + "never-sealed.json", "sha256": "0" * 64})
        stale_revision = self.view(fx)["revision"]
        refusals = (
            ("replace", self.successor_payload("replace", head, "no replace command", decision)),
            ("approval", self.successor_payload("invalidate", self.target("approval", approval_ref),
                                                "approval is never a direct target", decision)),
            ("unknown", self.successor_payload("invalidate", unknown, "not an effective head", decision)),
            ("accept-evidence", self.successor_payload("accept-as-is", head,
                                                       "accept-as-is is receipt only", decision)),
            ("no-decision", {"kind": "invalidate", "target": head, "reason": "missing user decision"}),
        )
        for label, payload in refusals:
            with self.subTest(refused=label):
                self.refused(fx, "refuse-" + label, "successor", payload)

        payload = self.successor_payload("invalidate", head, "plan check was wrong", decision)
        response = self.submit(fx, "invalidate", "successor", payload)
        self.assertEqual(response["status"], "committed", response)
        self.assertEqual(self.replay(fx, "invalidate", "successor", payload), response)
        # Revision CAS: the revision read before the correction is refused with no effect.
        self.refused(fx, "cas-old-revision", "successor", payload, revision=stale_revision)

        # Fork/cycle/replace of an already invalidated head: it is no longer the effective head.
        again = self.successor_payload("invalidate", head, "second correction of the same head", decision)
        self.refused(fx, "fork-same-head", "successor", again)
        reverted = self.successor_payload("revert", head, "revert of an invalidated evidence head", decision)
        self.refused(fx, "revert-stale-head", "successor", reverted)
        self.assertEqual(self.state(fx)["approval"]["knowledge_approval_ref"], approval_ref,
                         "successor must never edit approval directly")

    # ---- VP-009 (B9): publication order, seal/use cutoff, rewind ----

    def test_p2_v009_ledger_orders_publications_and_recognizes_seal_at_first_use_after_reload(self):
        fx = self.reached_pre()
        workflow = fx["workflow"]
        publications = self.ledger(fx)
        knowledge = self.knowledge(fx)
        self.assertEqual(knowledge.get("projection_version"), 1)
        seqs = [item["publication_seq"] for item in publications]
        self.assertEqual(seqs, list(range(seqs[0], seqs[0] + len(seqs))), "publication_seq must be gapless")
        self.assertEqual(knowledge.get("publication_seq"), seqs[-1])
        operation_ids = [item["operation_id"] for item in publications]
        expected = [f"{workflow}:plan-review", f"{workflow}:approve-complete",
                    f"{workflow}:bind", f"{workflow}:approved"]
        for operation_id in expected:
            self.assertIn(operation_id, operation_ids)
        positions = [operation_ids.index(operation_id) for operation_id in expected]
        self.assertEqual(positions, sorted(positions), "ledger must keep CAS order")
        first, later = self.uses_of(publications, fx["checked"])
        self.assertEqual(first["operation_id"], f"{workflow}:plan-review",
                         "an externally sealed evidence attaches to the first publication that recognizes it")
        self.assertTrue(later, "the same evidence is used again by later publications; each use is recorded")
        self.assertEqual(self.view(fx).get("publication_seq"), seqs[-1],
                         "inspect must read the same projection after reload")

    def test_p2_v009_invalidating_repeatedly_used_evidence_stales_every_use_and_rewinds_to_creator(self):
        fx = self.reached_pre()
        publications = copy.deepcopy(self.ledger(fx))
        first, later = self.uses_of(publications, fx["checked"])
        self.assertTrue(later)
        decision = self.decision(fx, "invalidate the sealed plan check")
        payload = self.successor_payload(
            "invalidate", self.target("evidence", fx["checked"]), "plan check was wrong", decision)
        response = self.submit(fx, "invalidate-used", "successor", payload)
        self.assertEqual(response["status"], "committed", response)
        result = response["result"]
        correction_seq = result.get("publication_seq")
        self.assertEqual(correction_seq, publications[-1]["publication_seq"] + 1)
        stale = self.stale_seqs(result)
        for use in later:
            self.assertIn(use["publication_seq"], stale, "every later use inside the open cutoff is stale")
        self.assertNotIn(correction_seq, stale, "the correction group is never stale")
        self.assertNotIn(first["publication_seq"], stale, "the target's own seq is invalidated, not stale")
        self.assertEqual(result.get("rewind_to"), first["phase"],
                         "rewind goes to the earliest of creator phase and stale-use phases")
        state = self.state(fx)
        self.assertEqual(state["current_state"], result["rewind_to"])
        self.assertEqual(state["history"][-1]["event"], "successor-rewind")
        after = self.ledger(fx)
        self.assertEqual(after[:len(publications)], publications, "provenance and history are append-only")
        correction = after[-1]
        self.assertEqual(correction["publication_seq"], correction_seq)
        self.assertIn(decision["ref"], {self.fact_ref(fact) for fact in correction["facts"]},
                      "the user decision lives in the correction group and is never stale")
        self.assertEqual(self.replay(fx, "invalidate-used", "successor", payload), response)
        self.assertEqual(len(self.ledger(fx)), len(after), "replay must not append another publication")

    def test_p2_v009_invalidating_evidence_without_later_use_still_rewinds_to_creator_phase(self):
        fx = self.reached_pre()
        publications = copy.deepcopy(self.ledger(fx))
        first, later = self.uses_of(publications, fx["baseline"])
        self.assertEqual(later, [], "the bind baseline has no later business use")
        self.assertNotEqual(first["phase"], "PRE_IMPLEMENT_TESTING",
                            "fixture precondition: the creator phase is earlier than the current phase")
        decision = self.decision(fx, "invalidate the bind baseline")
        payload = self.successor_payload(
            "invalidate", self.target("evidence", fx["baseline"]), "baseline was wrong", decision)
        response = self.submit(fx, "invalidate-unused", "successor", payload)
        self.assertEqual(response["status"], "committed", response)
        result = response["result"]
        self.assertEqual(self.stale_seqs(result), set(), "no use means nothing is stale")
        self.assertEqual(result.get("rewind_to"), first["phase"],
                         "the creator phase must be rebuilt even when the target had no use")
        self.assertEqual(self.state(fx)["current_state"], first["phase"])
        self.assertEqual(self.ledger(fx)[:len(publications)], publications)


class CorrectedDeliveryMembershipTests(unittest.TestCase):
    """VP-003: a correction withdraws only deliveries bound to it; later independent uses do not bind."""

    def corrected(self, *, a_accepts_sealed):
        import knowledge_projection as projection
        store, item = {}, {}
        def put(value):
            raw = canonical_bytes(value)
            ref = "fixture/" + hashlib.sha256(raw).hexdigest() + ".json"
            store[ref] = value
            return {"ref": ref, "sha256": hashlib.sha256(raw).hexdigest()}
        log = projection.envelope(5)
        sealer = put({"kind": "result", "body": "co-sealed evidence"})
        decisions = []
        # B seals the evidence first; A's whole delivery is published afterwards.
        for name in ("b", "a"):
            item[name] = put({"dispatch_id": name, "attempt_id": name, "slot_id": name,
                              "state": "IMPLEMENTATION", "outcome": "accepted"})
            accept = [{"kind": "boundary", "ref": item[name]}, {"kind": "return", "ref": put({"dispatch": name})}]
            if name == "b":
                projection.append(None, log, "fixture:arm-b", "0" * 64, "IMPLEMENTATION",
                                  [{"kind": "boundary", "ref": item[name]}])
                projection.append(None, log, "fixture:accept-b", "0" * 64, "IMPLEMENTATION",
                                  accept + [{"kind": "ordinary_evidence", "ref": sealer}])
            else:
                if a_accepts_sealed:
                    accept = accept + [{"kind": "ordinary_evidence", "ref": sealer}]
                projection.append(None, log, "fixture:accept-a", "0" * 64, "IMPLEMENTATION", accept)
            decisions.append({"kind": "decision", "ref": put({"dispatch": name})})
        # A later independent reference to the sealed evidence, outside every delivery.
        projection.append(None, log, "fixture:exit", "0" * 64, "TESTING",
                          [decisions[0], {"kind": "evidence", "ref": sealer}])
        resolution = {"outcome": "accepted"}
        read = lambda ref: store.get(ref["ref"], resolution)
        log["boundary_history"] = [item["a"], item["b"]]
        records = [(store[item[name]["ref"]], {"outcome": "accepted", "boundary": item[name]})
                   for name in ("a", "b")]
        return projection, put, log, records, read

    def correct(self, projection, put, log, records, read, *, stale_seqs):
        sealed = put({"kind": "result", "body": "co-sealed evidence"})
        head = projection.fold(log, read)["heads"][projection.head_key({"kind": "evidence", "ref": sealed})]
        self.assertEqual(head["seq"], 2, "B's accepting publication dates the sealed evidence")
        seq = len(log["publications"]) + 1
        stale, _ = projection.cutoff(log, [sealed], head["seq"], seq)
        self.assertEqual([row["publication_seq"] for row in stale], stale_seqs)
        projection.append(None, log, "fixture:correct", "0" * 64, "IMPLEMENTATION", [{"kind": "successor", "ref": put({
            "contract": projection.SUCCESSOR_CONTRACT, "kind": "invalidate",
            "target": {"kind": "evidence", "ref": sealed},
            "publication_seq": seq, "target_seq": head["seq"], "invalidated": [], "stale": stale})}])
        return projection.corrected_records(log, records, read)

    def test_an_independent_later_publication_does_not_bind_its_delivery(self):
        projection, put, log, records, read = self.corrected(a_accepts_sealed=False)
        self.assertEqual(self.correct(projection, put, log, records, read, stale_seqs=[4]), {1},
                         "B sealed it; A's later delivery and the later reference do not bind A")
        projection.fold(log, read)

    def test_a_delivery_using_the_sealed_evidence_is_withdrawn(self):
        projection, put, log, records, read = self.corrected(a_accepts_sealed=True)
        self.assertEqual(self.correct(projection, put, log, records, read, stale_seqs=[3, 4]), {0, 1},
                         "A's own later publication used the evidence stale, so A is withdrawn too")
        projection.fold(log, read)


class SessionlessResourceConflictTests(unittest.TestCase):
    """Phase 2 PRE (VP-012, REQ-007, AC21-24): terminal workflows block only through their remaining
    resource controls (a clean DEFERRED does not), legacy records are read for envelope and controls only,
    and a CANCELLED writer fence is released per obligation (host exit + scan or consent; consent never
    replaces exit; an unrelated settlement never clears the writer)."""

    # Reuse the CR-015 inventory fixture builders and the B03 host helpers unchanged.
    _root = InventoryAuditBoundaryTests._root
    _template = InventoryAuditBoundaryTests._template
    _write_state = InventoryAuditBoundaryTests._write_state
    decision = SessionlessSuccessorTests.decision
    state = SessionlessSuccessorTests.state
    knowledge = SessionlessSuccessorTests.knowledge
    view = SessionlessSuccessorTests.view
    request = SessionlessSuccessorTests.request
    submit = SessionlessSuccessorTests.submit
    replay = SessionlessSuccessorTests.replay
    refused = SessionlessSuccessorTests.refused
    attempt = SessionlessSuccessorTests.attempt

    UNSUPPORTED = "unsupported_live_control"
    DESCENDANT_PID = 999001
    OTHER_WORKFLOW = "p2-writer-other"

    def row(self, result, workflow):
        rows = [item for item in result["workflows"] if item["workflow_id"] == workflow]
        self.assertEqual(len(rows), 1, f"Phase 2 behavior missing: inventory has no row for {workflow}: {result}")
        return rows[0]

    def evidence_file(self, root, workflow, name):
        target = root / f".agents/orchestration/runtime/{workflow}-evidence/{name}"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("{\"marker\":true}\n", encoding="utf-8")

    def legacy(self, root, workflow, phase):
        """Pre-Phase-2 record: a readable envelope around a payload no validator may be asked to read."""
        status = {"COMPLETED": "completed", "DEFERRED": "deferred"}.get(phase, "in_progress")
        self._write_state(root, workflow, {
            "workflow_definition_version": 5, "current_state": phase, "status": status,
            "execution": "legacy payload that must never be parsed"})

    # ---- clean terminal does not block; remaining controls and nonterminal do ----

    def test_p2_v012_clean_deferred_is_settled_while_controls_and_nonterminal_still_block(self):
        root = self._root()
        self._write_state(root, "wf-deferred-clean", self._template("DEFERRED", "wf_quick_update"),
                          workflow_name="wf_quick_update")
        self._write_state(root, "wf-completed-clean", self._template())
        self._write_state(root, "wf-deferred-locked", self._template("DEFERRED", "wf_quick_update"),
                          workflow_name="wf_quick_update")
        (root / ".agents/orchestration/runtime/wf-deferred-locked-core-update.lock").write_text(
            "{}\n", encoding="utf-8")
        self._write_state(root, "wf-deferred-writer", self._template("DEFERRED", "wf_quick_update"),
                          workflow_name="wf_quick_update")
        self.evidence_file(root, "wf-deferred-writer", "core-delegated-writer-live.json")
        self._write_state(root, "wf-active", self._template("REQUIREMENT_ANALYSIS"))

        result = runtime.inventory(root)
        self.assertTrue(result["complete"], result)
        clean = self.row(result, "wf-deferred-clean")
        self.assertEqual(clean["reasons"], [],
                         "Phase 2 behavior missing: clean DEFERRED must not be reported as a control")
        self.assertTrue(clean["settled"], "Phase 2 behavior missing: clean DEFERRED must be settled")
        self.assertTrue(self.row(result, "wf-completed-clean")["settled"])
        for workflow, reason in (("wf-deferred-locked", "publication_lock"),
                                 ("wf-deferred-writer", "core-delegated-writer-live.json")):
            with self.subTest(workflow=workflow):
                found = self.row(result, workflow)
                self.assertFalse(found["settled"], found)
                self.assertIn(reason, found["reasons"])
                self.assertNotIn("deferred", found["reasons"],
                                 "Phase 2 behavior missing: DEFERRED itself is never a blocking reason")
        active = self.row(result, "wf-active")
        self.assertFalse(active["settled"])
        self.assertIn("nonterminal", active["reasons"])
        self.assertTrue(result["unsettled"], "the remaining controls and the active workflow still block")

        # Only the clean terminal records: nothing blocks the checkout.
        only_clean = self._root()
        self._write_state(only_clean, "wf-deferred-clean", self._template("DEFERRED", "wf_quick_update"),
                          workflow_name="wf_quick_update")
        self._write_state(only_clean, "wf-completed-clean", self._template())
        outcome = runtime.inventory(only_clean)
        self.assertTrue(outcome["complete"], outcome)
        self.assertFalse(outcome["unsettled"],
                         "Phase 2 behavior missing: clean terminal workflows, DEFERRED included, never block")

    # ---- legacy and projected controls ----

    def test_p2_v012_legacy_record_is_read_for_envelope_and_controls_only(self):
        root = self._root()
        self.legacy(root, "wf-legacy-completed", "COMPLETED")
        self.legacy(root, "wf-legacy-deferred", "DEFERRED")
        self.legacy(root, "wf-legacy-active", "IMPLEMENTATION")
        self.legacy(root, "wf-legacy-marker", "COMPLETED")
        self.evidence_file(root, "wf-legacy-marker", "core-parent-live.json")
        self.legacy(root, "wf-legacy-lock", "COMPLETED")
        (root / ".agents/orchestration/runtime/wf-legacy-lock-core-update.lock").write_text(
            "{}\n", encoding="utf-8")

        result = runtime.inventory(root)
        self.assertTrue(result["complete"],
                        f"Phase 2 behavior missing: a legacy record is classified from its envelope: {result}")
        for workflow in ("wf-legacy-completed", "wf-legacy-deferred"):
            with self.subTest(clean=workflow):
                found = self.row(result, workflow)
                self.assertTrue(found["settled"], found)
                self.assertEqual(found["reasons"], [])
        active = self.row(result, "wf-legacy-active")
        self.assertFalse(active["settled"])
        self.assertIn("nonterminal", active["reasons"])
        for workflow in ("wf-legacy-marker", "wf-legacy-lock"):
            with self.subTest(live_control=workflow):
                found = self.row(result, workflow)
                self.assertFalse(found["settled"], found)
                self.assertIn(self.UNSUPPORTED, found["reasons"],
                              "a live legacy control has unknown scope and conflicts with everything")

    # ---- projected writer fence: separate release obligations ----

    def writer_fenced(self, workflow="p1-plan-publish"):
        """Implementer writer started and dirty, host alive, then user cancel: CANCELLED with a writer fence."""
        fx = _implementer_fixture(self, workflow)
        fx["session"] = _child_session(self)
        root, workspace, call, child = fx["root"], fx["workspace"], fx["call_id"], fx["child_id"]
        event = {"tool_call_id": call, "index": 0, "role": "implementer",
                 "child_id": child, "session_file": str(fx["session"])}
        _native_event(fx, {"tool_call_id": call, "index": 0, "role": "implementer",
                           "status": "admitted"}, reservation=fx["reservation"])
        _native_event(fx, {**event, "status": "started"})
        (workspace / fx["source"]).parent.mkdir(parents=True, exist_ok=True)
        (workspace / fx["source"]).write_bytes(b"p2 unsafe writer bytes\n")
        decision = self.decision(fx, "cancel while the implementer writer may still run")
        self.submit(fx, "cancel", "cancel", {"user_decision_ref": decision})
        self.assertEqual(self.state(fx)["current_state"], "CANCELLED")
        fences = [item for item in self.knowledge(fx).get("fences") or []
                  if item.get("reason") == "writer_alive_or_unknown"]
        self.assertEqual(len(fences), 1,
                         "Phase 2 behavior missing: cancel with a live writer records one writer fence")
        self.assertIn(fx["source"], json.dumps(fences[0]), "the fence names the writer's resource")
        fx["fence"] = fences[0]
        return fx

    @staticmethod
    def observe(liveness, scan):
        stack = contextlib.ExitStack()
        stack.enter_context(patch.object(process, "liveness", return_value=liveness))
        if scan is not None:
            stack.enter_context(patch.object(process, "scan_descendants", return_value=scan))
        return stack

    EXITED = {"status": "exited", "pid_reused": False}
    CLEAN_SCAN = {"status": "not_detected", "matches": []}
    UNKNOWN_SCAN = {"status": "unknown", "matches": []}

    def descendant_scan(self):
        return {"status": "matched", "matches": [
            {"ProcessId": self.DESCENDANT_PID, "ParentProcessId": os.getppid(), "CreationDate": "2000"}]}

    def release_payload(self, fx, proof):
        return {"id": fx["fence"]["id"], "proof_ref": proof}

    def fence_row(self, fx):
        return self.row(runtime.inventory(fx["root"]), fx["workflow"])

    def test_p2_v012_writer_fence_blocks_until_host_exit_and_clean_scan_and_other_proofs_do_not_replace_it(self):
        fx = self.writer_fenced()
        blocked = self.fence_row(fx)
        self.assertFalse(blocked["settled"], "a CANCELLED workflow with an unreleased writer fence still conflicts")
        self.assertIn(fx["fence"]["id"], json.dumps(blocked), "the fence is reported with its own id")
        consent = self.decision(fx, f"release the writer fence; accept {self.DESCENDANT_PID}")
        drift = self.decision(
            fx, f"accept the current baseline of {fx['source']} sha256 {'0' * 64} as the baseline")

        with self.observe({"status": "alive", "pid_reused": False}, None):
            self.refused(fx, "release-live-consent", "release-fence", self.release_payload(fx, consent))
            self.refused(fx, "release-live-drift", "release-fence", self.release_payload(fx, drift))
        with self.observe(self.EXITED, self.UNKNOWN_SCAN):
            self.refused(fx, "release-unknown-scan-drift", "release-fence", self.release_payload(fx, drift))
        with self.observe(self.EXITED, self.descendant_scan()):
            self.refused(fx, "release-positive-scan-drift", "release-fence", self.release_payload(fx, drift))
        self.assertFalse(self.fence_row(fx)["settled"], "refused releases must leave the writer fence in force")

        with self.observe(self.EXITED, self.CLEAN_SCAN):
            released = self.submit(fx, "release-clean", "release-fence", self.release_payload(fx, drift))
            self.assertEqual(released["status"], "committed", released)
            self.assertEqual(self.replay(fx, "release-clean", "release-fence",
                                         self.release_payload(fx, drift)), released)
        self.assertTrue(self.fence_row(fx)["settled"],
                        "host exit plus a negative scan releases the writer's resource conflict")

    def test_p2_v012_consent_matching_observed_descendants_releases_only_after_host_exit(self):
        fx = self.writer_fenced()
        scan = self.descendant_scan()
        wrong = self.decision(fx, "release the writer fence; accept descendant 424242")
        right = self.decision(fx, f"release the writer fence; accept descendant {self.DESCENDANT_PID}")
        with self.observe(self.EXITED, scan):
            self.refused(fx, "release-wrong-descendants", "release-fence", self.release_payload(fx, wrong))
            released = self.submit(fx, "release-consent", "release-fence", self.release_payload(fx, right))
            self.assertEqual(released["status"], "committed", released)
        self.assertTrue(self.fence_row(fx)["settled"],
                        "consent on the observed descendant list after host exit releases the writer")

    # ---- checkout_drift fence: released on its own cause only; an overlapping writer fence stays held ----

    def drift_fenced(self):
        """Terminal implementer whose integrate crashed after the ref CAS (marker kept, so the effect is proven),
        the primary checkout path then changed by the user, then user cancel: CANCELLED with a checkout_drift fence.

        The cancel decision itself lists the drifted baseline, so reusing it later is refused only for reuse."""
        fx = SessionlessCorruptionTests.started_writer(self)
        root, workspace, source = fx["root"], fx["workspace"], fx["source"]
        integrated_bytes = b"p2 drift integrated postimage bytes\n"
        (workspace / source).write_bytes(integrated_bytes)
        _native_event(fx, {**fx["event"], "status": "completed"})
        frozen = self.attempt(fx).get("snapshot")
        if frozen is None:
            frozen = snapshot.freeze(root, {
                "attempt_id": fx["attempt_id"], "path": str(workspace),
                "branch_ref": _git(workspace, "symbolic-ref", "-q", "HEAD"),
                "target_ref": fx["target_ref"], "base_oid": fx["workspace_base_oid"]})["snapshot"]
        with patch.object(snapshot, "_settle", side_effect=CrashInjected("after ref CAS before checkout sync")):
            with self.assertRaises(CrashInjected):
                self.request(fx, "integrate", "reconcile-snapshot", {
                    "attempt_id": fx["attempt_id"], "oid": frozen["oid"],
                    "expected_old_oid": frozen["base_oid"], "decision": "integrate"})
        self.assertEqual(_git(root, "rev-parse", fx["target_ref"]), frozen["oid"],
                         "precondition: the ref CAS already happened")
        checkout = root / source
        self.assertFalse(checkout.exists(), "precondition: the crash left the checkout unsynced")
        user_bytes = b"p2 user edit after the host crash\n"
        checkout.parent.mkdir(parents=True, exist_ok=True)
        checkout.write_bytes(user_bytes)
        cancel = self.decision(
            fx, f"cancel the workflow; the current baseline of {source} sha256 {digest_bytes(user_bytes)} is as is")
        self.submit(fx, "cancel", "cancel", {"user_decision_ref": cancel})
        self.assertEqual(self.state(fx)["current_state"], "CANCELLED")
        drifts = [item for item in self.knowledge(fx).get("fences") or [] if item.get("reason") == "checkout_drift"]
        self.assertEqual(len(drifts), 1, "precondition: cancel fences the drifted path as checkout_drift")
        self.assertIn(source, drifts[0]["paths"])
        self.assertEqual(checkout.read_bytes(), user_bytes, "precondition: drifted bytes are never overwritten")
        fx.update(fence=drifts[0], integrated_bytes=integrated_bytes, user_bytes=user_bytes, cancel_decision=cancel)
        return fx

    def carry_foreign_workflow(self, writer, root):
        """Place a real CANCELLED writer-fenced workflow (own id, own evidence) beside `root`'s workflow."""
        runtime_dir = ".agents/orchestration/runtime/"
        workflow = writer["workflow"]
        shutil.copy2(writer["root"] / (runtime_dir + workflow + ".json"), root / (runtime_dir + workflow + ".json"))
        shutil.copytree(writer["root"] / (runtime_dir + workflow + "-evidence"),
                        root / (runtime_dir + workflow + "-evidence"))

    def foreign_bytes(self, root, workflow):
        runtime_dir = root / ".agents/orchestration/runtime"
        files = {path.relative_to(runtime_dir).as_posix(): path.read_bytes()
                 for path in sorted((runtime_dir / (workflow + "-evidence")).rglob("*")) if path.is_file()}
        files[workflow + ".json"] = (runtime_dir / (workflow + ".json")).read_bytes()
        return files

    def claim_blocked(self, root, source):
        """A new workflow claiming `source` is refused by the unreleased fences of the other workflows."""
        with self.assertRaises(CheckError) as caught:
            operations._resources(root, "p2-claimer", {"allowed_paths": [source]})
        self.assertEqual(caught.exception.code, "resource_fenced", str(caught.exception))
        return str(caught.exception)

    def test_p2_v012_drift_fence_release_frees_only_itself_while_overlapping_writer_fence_still_blocks(self):
        for variant in ("postimage-restored", "baseline-consent"):
            with self.subTest(variant=variant):
                fx = self.drift_fenced()
                root, source, drift = fx["root"], fx["source"], fx["fence"]
                writer = self.writer_fenced(self.OTHER_WORKFLOW)
                self.carry_foreign_workflow(writer, root)
                other = self.OTHER_WORKFLOW
                self.assertEqual(
                    [item for item in self.state(writer)["execution"]["project_knowledge"]["fences"]
                     if item["reason"] == "writer_alive_or_unknown"][0]["paths"], [source],
                    "precondition: the writer fence overlaps the drifted path")
                writer_before = self.foreign_bytes(root, other)
                checkout = root / source

                # Both causes hold the path: inventory reports each by its own id; a claim of the path is fenced.
                inventory = runtime.inventory(root)
                self.assertFalse(self.row(inventory, fx["workflow"])["settled"])
                self.assertIn(drift["id"], json.dumps(self.row(inventory, fx["workflow"])))
                self.assertFalse(self.row(inventory, other)["settled"])
                self.assertIn(writer["fence"]["id"], json.dumps(self.row(inventory, other)))
                self.claim_blocked(root, source)

                # Refusals: no proof, a decision that proves nothing, wrong hashes: no receipt, no byte change.
                loose = re.compile(r"(?i)proof|decision|drift|baseline|hash|postimage|request_field|fence")
                for name, payload in (
                        ("no-proof", {"id": drift["id"]}),
                        ("no-evidence", {"id": drift["id"], "proof_ref": self.decision(fx, "release the drift fence")}),
                        ("wrong-hash", {"id": drift["id"], "proof_ref": self.decision(
                            fx, f"accept the current baseline of {source} sha256 {'0' * 64} as the baseline")})):
                    error = self.refused(fx, f"drift-{variant}-{name}", "release-fence", payload)
                    self.assertRegex(f"{getattr(error, 'code', '')} {error}", loose, name)
                if variant == "baseline-consent":
                    # Its text lists the exact current path and hash, but a decision already used cannot be reused.
                    error = self.refused(fx, f"drift-{variant}-reused", "release-fence",
                                         {"id": drift["id"], "proof_ref": fx["cancel_decision"]})
                    self.assertRegex(f"{getattr(error, 'code', '')} {error}", re.compile(r"(?i)used|reus|decision"))
                self.assertEqual(self.foreign_bytes(root, other), writer_before)
                self.assertIsNone(
                    [item for item in self.knowledge(fx)["fences"] if item["id"] == drift["id"]][0]["release"],
                    "refused releases leave the drift fence in force")

                if variant == "postimage-restored":
                    checkout.write_bytes(fx["integrated_bytes"])
                    proof = self.decision(fx, "the fenced path is back at the integrated postimage; release the fence")
                else:
                    proof = self.decision(
                        fx, f"accept the current baseline of {source} sha256 {digest_bytes(fx['user_bytes'])} "
                            "as the baseline")
                payload = {"id": drift["id"], "proof_ref": proof}
                released = self.submit(fx, f"drift-{variant}-release", "release-fence", payload)
                self.assertEqual(released["status"], "committed", released)
                self.assertEqual(self.replay(fx, f"drift-{variant}-release", "release-fence", payload), released)
                if variant == "baseline-consent":
                    self.assertEqual(checkout.read_bytes(), fx["user_bytes"], "consent never rewrites the checkout")

                # Only the drift fence was freed.
                entries = {item["id"]: item for item in self.knowledge(fx)["fences"]}
                self.assertIsNotNone(entries[drift["id"]]["release"])
                self.assertEqual([item["id"] for item in self.view(fx)["fences"]], [])
                self.assertEqual(self.foreign_bytes(root, other), writer_before,
                                 "the overlapping writer fence and its workflow are untouched")
                self.assertIsNone([item for item in self.state(writer)["execution"]["project_knowledge"]["fences"]
                                   if item["reason"] == "writer_alive_or_unknown"][0]["release"])
                self.assertIn(other, self.claim_blocked(root, source),
                              "the writer fence of the other workflow still blocks an overlapping claim")
                inventory = runtime.inventory(root)
                self.assertNotIn(drift["id"], json.dumps(self.row(inventory, fx["workflow"])))
                self.assertFalse(self.row(inventory, other)["settled"],
                                 "the unreleased writer fence still conflicts in inventory")
                self.assertIn(writer["fence"]["id"], json.dumps(self.row(inventory, other)))
                self.assertTrue(inventory["unsettled"])
                # The released fence is no longer a releasable obligation.
                self.refused(fx, f"drift-{variant}-again", "release-fence",
                             {"id": drift["id"], "proof_ref": self.decision(fx, "release it once more")})

    def test_p2_v012_fence_after_claim_blocks_later_integration_and_linked_worktree_fence_blocks_claim(self):
        loose = re.compile(r"(?i)resource_fenced|fence")

        # (a) The fence appears AFTER workflow A claimed and its writer produced a delta: integration is refused.
        fx = SessionlessCorruptionTests.started_writer(self)
        root, workspace, source = fx["root"], fx["workspace"], fx["source"]
        (workspace / source).write_bytes(b"p2 fence-after-claim postimage bytes\n")
        _native_event(fx, {**fx["event"], "status": "completed"})
        frozen = self.attempt(fx).get("snapshot")
        if frozen is None:
            frozen = snapshot.freeze(root, {
                "attempt_id": fx["attempt_id"], "path": str(workspace),
                "branch_ref": _git(workspace, "symbolic-ref", "-q", "HEAD"),
                "target_ref": fx["target_ref"], "base_oid": fx["workspace_base_oid"]})["snapshot"]
        writer = self.writer_fenced(self.OTHER_WORKFLOW)
        self.carry_foreign_workflow(writer, root)
        self.assertEqual(
            [item for item in self.state(writer)["execution"]["project_knowledge"]["fences"]
             if item["reason"] == "writer_alive_or_unknown"][0]["paths"], [source],
            "precondition: the later writer fence overlaps A's integration path")
        target_before = _git(root, "rev-parse", fx["target_ref"])
        refs_before = _git_bytes(root, "for-each-ref", "--format=%(refname) %(objectname)")
        bytes_before = repo_bytes(root)

        error = self.refused(fx, "integrate-fenced", "reconcile-snapshot", {
            "attempt_id": fx["attempt_id"], "oid": frozen["oid"],
            "expected_old_oid": frozen["base_oid"], "decision": "integrate"})
        self.assertRegex(f"{getattr(error, 'code', '')} {error}", loose,
                         "integration under another workflow's unreleased writer fence must be refused")
        self.assertEqual(_git(root, "rev-parse", fx["target_ref"]), target_before,
                         "the target ref must not move while the path is fenced")
        self.assertEqual(_git_bytes(root, "for-each-ref", "--format=%(refname) %(objectname)"), refs_before)
        self.assertEqual(_git(root, "for-each-ref", "--format=%(refname)", "refs/knowledge-integrations"), "",
                         "no integration marker may be created by the refused publication")
        self.assertEqual(repo_bytes(root), bytes_before, "A's runtime and checkout bytes are untouched")

        # (b) A workflow whose runtime state lives only in a linked worktree still fences a claim.
        main = self._root()
        carrier = self.writer_fenced(self.OTHER_WORKFLOW)
        source = carrier["source"]
        self.assertIsNone(operations._resources(main, "p2-claimer", {"allowed_paths": [source]}),
                          "control: with no foreign control anywhere, the claim is admitted")
        linked_dir = tempfile.TemporaryDirectory(prefix="round2-linked-")
        self.addCleanup(linked_dir.cleanup)
        linked = Path(linked_dir.name).resolve() / "linked"
        _git(main, "worktree", "add", "--detach", str(linked))
        (linked / ".agents/orchestration/runtime").mkdir(parents=True, exist_ok=True)
        self.carry_foreign_workflow(carrier, linked)
        self.assertFalse(
            (main / ".agents/orchestration/runtime" / (self.OTHER_WORKFLOW + ".json")).exists(),
            "precondition: the fenced workflow's runtime state is only in the linked worktree")
        main_before = repo_bytes(main)
        message = self.claim_blocked(main, source)
        self.assertRegex(message, loose)
        self.assertEqual(repo_bytes(main), main_before, "a refused claim writes nothing")


class SessionlessCorruptionTests(unittest.TestCase):
    """Phase 2 PRE (VP-013, REQ-008/REQ-004, AC30-31): inspect gathers corrupt refs by role, damaged control
    fails dependent operations closed, damaged business payloads are quarantined by user decision and never
    reused, cancel over a damaged chain runs from a recovery anchor, an uncertain effect is never cancelled or
    guessed and settles only through `settle-uncertain-effect` (then a separate `accept-as-is`)."""

    # Reuse the B03/B05 host helpers unchanged (plain functions bind as methods; static ones stay static).
    decision = SessionlessSuccessorTests.decision
    state = SessionlessSuccessorTests.state
    knowledge = SessionlessSuccessorTests.knowledge
    view = SessionlessSuccessorTests.view
    attempt = SessionlessSuccessorTests.attempt
    receipt = SessionlessSuccessorTests.receipt
    request = SessionlessSuccessorTests.request
    submit = SessionlessSuccessorTests.submit
    replay = SessionlessSuccessorTests.replay
    refused = SessionlessSuccessorTests.refused
    reached_pre = SessionlessSuccessorTests.reached_pre
    successor_payload = staticmethod(SessionlessSuccessorTests.successor_payload)
    target = staticmethod(SessionlessSuccessorTests.target)
    non_delivery_payload = staticmethod(SessionlessSuccessorTests.non_delivery_payload)
    observe = staticmethod(SessionlessResourceConflictTests.observe)

    # --- Pinned Phase 2 B surface (design 6.7, 7; plan CHG-010). Adjust names here only. ---
    # inspect: corrupt_refs[]: {ref|pointer, role: control|business}; quarantined entries carry quarantine|quarantined.
    # project_knowledge.quarantine[]: {pointer, recorded_sha256, observed_sha256 (null when missing), diagnostic,
    #   user_decision_ref}; project_knowledge.recovery_anchor: {preimage_sha256, verified_controls[{ref,sha256}],
    #   corrupt_controls[{ref,observed_sha256}], operation_id, request_digest, user_decision_ref}.
    CORRUPT_CONTROL = "corrupt_control"
    UNSUPPORTED = "unsupported_live_control"
    SETTLED = "settled_uncertain"
    EXITED = SessionlessResourceConflictTests.EXITED
    CLEAN_SCAN = SessionlessResourceConflictTests.CLEAN_SCAN
    ALIVE = {"status": "alive", "pid_reused": False}

    # ---- helpers ----

    @staticmethod
    def ref_of(value):
        return value["ref"] if isinstance(value, dict) else value

    @staticmethod
    def listed(error):
        return f"{getattr(error, 'code', '')} {error} {getattr(error, 'details', '')}"

    def revision(self, fx):
        """State revision read from the bytes, so it works while inspect cannot."""
        return digest_bytes((fx["root"] / fx["state_ref"]).read_bytes())

    def damage(self, fx, pointer):
        """Append garbage to an intact pinned file; returns the observed SHA-256."""
        path = fx["root"] / pointer["ref"]
        original = path.read_bytes()
        self.assertEqual(digest_bytes(original), pointer["sha256"],
                         f"precondition: {pointer['ref']} matches its pin before damage")
        damaged = original + b"\n#p2-damaged\n"
        path.write_bytes(damaged)
        return digest_bytes(damaged)

    def degraded_view(self, fx):
        try:
            return serve(fx["root"], "inspect", {"workflow_id": fx["workflow"]})["result"]
        except Exception as error:  # noqa: BLE001 - any failure here is the missing degraded view
            self.fail("Phase 2 behavior missing: inspect must return a degraded view with corrupt_refs[] "
                      f"instead of stopping at the first damaged ref: {type(error).__name__}: {error}")

    def corrupt_index(self, view):
        entries = view.get("corrupt_refs")
        self.assertIsInstance(entries, list, "Phase 2 behavior missing: inspect must report corrupt_refs[]")
        index = {}
        for entry in entries:
            index[self.ref_of(entry.get("ref") or entry.get("pointer"))] = entry
        return index

    def chain(self, fx):
        refs, head = [], self.state(fx).get("operation_head")
        while head is not None:
            refs.append(head)
            head = json.loads((fx["root"] / head["ref"]).read_bytes())["previous"]
        return refs

    def started_writer(self):
        """Implementer writer started and dirty with its real parent marker; host alive."""
        fx = _implementer_fixture(self)
        fx["session"] = _child_session(self)
        workspace, call, child = fx["workspace"], fx["call_id"], fx["child_id"]
        event = {"tool_call_id": call, "index": 0, "role": "implementer",
                 "child_id": child, "session_file": str(fx["session"])}
        _native_event(fx, {"tool_call_id": call, "index": 0, "role": "implementer",
                           "status": "admitted"}, reservation=fx["reservation"])
        _native_event(fx, {**event, "status": "started"})
        (workspace / fx["source"]).parent.mkdir(parents=True, exist_ok=True)
        (workspace / fx["source"]).write_bytes(b"p2 corruption writer bytes\n")
        marker = fx["root"] / fx["folder"] / "core-parent-live.json"
        self.assertTrue(marker.is_file(), "precondition: a real native start retains the parent marker")
        fx["marker_ptr"] = {"ref": fx["folder"] + "core-parent-live.json",
                            "sha256": digest_bytes(marker.read_bytes())}
        fx["event"] = event
        return fx

    def pending_integration(self):
        """Terminal implementer whose integrate crashed after the ref CAS: a pending reservation whose marker
        is then lost, so Git effect and acknowledgement can no longer be proven."""
        fx = self.started_writer()
        root, workspace = fx["root"], fx["workspace"]
        (workspace / fx["source"]).write_bytes(b"p2 uncertain integration bytes\n")
        _native_event(fx, {**fx["event"], "status": "completed"})
        frozen = self.attempt(fx).get("snapshot")
        if frozen is None:
            frozen = snapshot.freeze(root, {
                "attempt_id": fx["attempt_id"], "path": str(workspace),
                "branch_ref": _git(workspace, "symbolic-ref", "-q", "HEAD"),
                "target_ref": fx["target_ref"], "base_oid": fx["workspace_base_oid"]})["snapshot"]
        with patch.object(snapshot, "_settle", side_effect=CrashInjected("after ref CAS before settle")):
            with self.assertRaises(CrashInjected):
                self.request(fx, "integrate", "reconcile-snapshot", {
                    "attempt_id": fx["attempt_id"], "oid": frozen["oid"],
                    "expected_old_oid": frozen["base_oid"], "decision": "integrate"})
        head = self.state(fx)["operation_head"]
        record = json.loads((root / head["ref"]).read_bytes())
        self.assertEqual(record["status"], "pending", "precondition: the crash left a pending reservation")
        self.assertEqual(record["request"]["operation_id"], f"{fx['workflow']}:p2-integrate")
        fx["reservation_ptr"] = head
        fx["integrated_oid"] = _git(root, "rev-parse", fx["target_ref"])
        self.assertEqual(fx["integrated_oid"], frozen["oid"], "precondition: the ref CAS already happened")
        markers = _git(root, "for-each-ref", "--format=%(refname)", "refs/knowledge-integrations").split()
        self.assertEqual(len(markers), 1, "precondition: the CAS created one integration marker")
        _git(root, "update-ref", "-d", markers[0])
        return fx

    def pending_records(self, fx):
        found = []
        for pointer in self.chain(fx):
            record = json.loads((fx["root"] / pointer["ref"]).read_bytes())
            if record["status"] == "pending":
                found.append(pointer)
        return found

    def fences(self, fx):
        return self.knowledge(fx).get("fences") or []

    def clear_writer_fences(self, fx):
        """Settle the writer obligations (host exit + clean scan) so only the effect uncertainty remains."""
        for fence in [item for item in self.fences(fx) if item.get("reason") == "writer_alive_or_unknown"]:
            proof = self.decision(fx, f"release writer fence {fence['id']} after host exit")
            with self.observe(self.EXITED, self.CLEAN_SCAN):
                released = self.submit(fx, "release-" + str(fence["id"]).replace(":", "-"), "release-fence",
                                       {"id": fence["id"], "proof_ref": proof})
            self.assertEqual(released["status"], "committed", released)

    def baseline_text(self, fx):
        # The crash moved the ref but never settled the checkout, so the primary checkout may lack the file:
        # observe it exactly as the host does (absent -> null hash) instead of assuming it exists.
        checkout = fx["root"] / fx["source"]
        observed = digest_bytes(checkout.read_bytes()) if checkout.is_file() else None
        return (f"confirm current baseline: ref {fx['target_ref']} is {_git(fx['root'], 'rev-parse', fx['target_ref'])}; "
                f"{fx['source']} sha256 {observed}")

    # ---- VP-013: inspect gathers every damaged ref by role and control fails closed ----

    def test_p2_v013_inspect_gathers_independent_corrupt_refs_by_role_and_dependent_operation_fails_closed(self):
        fx = self.started_writer()
        root, workflow = fx["root"], fx["workflow"]
        clean = self.view(fx)
        self.assertFalse(clean.get("corrupt_refs"), "precondition: an intact workflow reports no corrupt refs")
        reason = serve(root, "put-evidence", {
            "workflow_id": workflow, "name_hint": "p2-corrupt-reason.md",
            "content_text": "Attempt is damaged; record non-delivery.\n"})["result"]
        chain = self.chain(fx)
        self.assertGreaterEqual(len(chain), 3, "precondition: the operation chain has older records")
        observed = {
            fx["claim_ptr"]["ref"]: ("control", self.damage(fx, fx["claim_ptr"])),
            fx["boundary_ptr"]["ref"]: ("control", self.damage(fx, fx["boundary_ptr"])),
            fx["marker_ptr"]["ref"]: ("control", self.damage(fx, fx["marker_ptr"])),
            chain[len(chain) // 2]["ref"]: ("control", self.damage(fx, chain[len(chain) // 2])),
            fx["checked"]["ref"]: ("business", self.damage(fx, fx["checked"])),
        }

        index = self.corrupt_index(self.degraded_view(fx))
        for ref, (role, sha) in observed.items():
            with self.subTest(ref=ref):
                self.assertIn(ref, index, "every independently damaged ref is gathered, not only the first")
                self.assertEqual(index[ref].get("role"), role)

        error = self.refused(fx, "non-delivery-corrupt", "non-delivery",
                             self.non_delivery_payload(fx["attempt_id"], reason),
                             revision=self.revision(fx))
        self.assertIn(self.CORRUPT_CONTROL, self.listed(error),
                      "an operation depending on a damaged control ref fails closed as corrupt_control")

    # ---- VP-013: business quarantine (damaged and missing), never reused, next admission possible ----

    def test_p2_v013_damaged_business_payload_is_quarantined_by_user_decision_and_never_reused(self):
        fx = self.reached_pre()
        checked = fx["checked"]
        observed = self.damage(fx, checked)
        damaged_bytes = (fx["root"] / checked["ref"]).read_bytes()
        index = self.corrupt_index(self.degraded_view(fx))
        self.assertIn(checked["ref"], index, "the sealed plan check is damaged business evidence")
        self.assertEqual(index[checked["ref"]].get("role"), "business")

        decision = self.decision(fx, "quarantine the damaged plan check and invalidate it")
        payload = self.successor_payload("invalidate", self.target("evidence", checked),
                                         "payload bytes no longer match the sealed pin", decision)
        response = self.submit(fx, "quarantine", "successor", payload)
        self.assertEqual(response["status"], "committed", response)
        records = self.knowledge(fx).get("quarantine")
        self.assertIsInstance(records, list, "Phase 2 behavior missing: knowledge.quarantine[] record")
        entry = next((item for item in records if self.ref_of(item.get("pointer")) == checked["ref"]), None)
        self.assertIsNotNone(entry, f"Phase 2 behavior missing: no quarantine record for {checked['ref']}")
        self.assertEqual(entry.get("recorded_sha256"), checked["sha256"])
        self.assertEqual(entry.get("observed_sha256"), observed)
        self.assertEqual(entry.get("user_decision_ref"), decision)

        self.assertEqual(self.replay(fx, "quarantine", "successor", payload), response,
                         "replay verifies the quarantine record and provenance without re-reading the payload")
        self.assertEqual((fx["root"] / checked["ref"]).read_bytes(), damaged_bytes,
                         "quarantined bytes are neither repaired nor rewritten nor reused")
        after = self.degraded_view(fx)
        row = self.corrupt_index(after).get(checked["ref"])
        self.assertTrue(row is None or row.get("quarantine") or row.get("quarantined"),
                        "a quarantined ref no longer blocks")
        self.assertFalse([item for item in after["blockers"] if "corrupt" in str(item)],
                         "the next admission is possible after quarantine and invalidate")
        self.assertTrue(after["allowed_actions"])

    def test_p2_v013_missing_business_payload_is_quarantined_with_null_observed_and_a_diagnostic(self):
        fx = self.reached_pre()
        baseline = fx["baseline"]
        path = fx["root"] / baseline["ref"]
        self.assertEqual(digest_bytes(path.read_bytes()), baseline["sha256"],
                         "precondition: the bind baseline is intact before removal")
        path.unlink()
        index = self.corrupt_index(self.degraded_view(fx))
        self.assertIn(baseline["ref"], index, "a missing business ref is reported as corrupt")
        self.assertEqual(index[baseline["ref"]].get("role"), "business")

        decision = self.decision(fx, "quarantine the missing bind baseline and invalidate it")
        response = self.submit(fx, "quarantine-missing", "successor", self.successor_payload(
            "invalidate", self.target("evidence", baseline), "baseline file is gone", decision))
        self.assertEqual(response["status"], "committed", response)
        entry = next((item for item in self.knowledge(fx).get("quarantine") or []
                      if self.ref_of(item.get("pointer")) == baseline["ref"]), None)
        self.assertIsNotNone(entry, "Phase 2 behavior missing: no quarantine record for the missing ref")
        self.assertEqual(entry.get("recorded_sha256"), baseline["sha256"])
        self.assertIsNone(entry.get("observed_sha256"), "a missing ref records a null observed SHA")
        self.assertTrue(entry.get("diagnostic"), "a missing ref records a diagnostic")
        self.assertEqual(entry.get("user_decision_ref"), decision)

    # ---- VP-013: cancel over a damaged operation chain runs from a recovery anchor ----

    def test_p2_v013_cancel_over_damaged_chain_records_recovery_anchor_and_replays_from_it(self):
        fx = self.started_writer()
        root, workflow = fx["root"], fx["workflow"]
        chain = self.chain(fx)
        self.assertGreaterEqual(len(chain), 3, "precondition: the operation chain has older records")
        broken = chain[len(chain) // 2]
        decision = self.decision(fx, "cancel the workflow although part of the control chain is damaged")
        preimage = self.revision(fx)
        broken_sha = self.damage(fx, broken)

        payload = {"user_decision_ref": decision}
        response = self.submit_degraded(fx, "cancel-anchor", "cancel", payload, preimage)
        self.assertEqual(response["status"], "committed", response)
        self.assertEqual(self.state(fx)["current_state"], "CANCELLED")
        anchor = self.knowledge(fx).get("recovery_anchor")
        self.assertIsInstance(anchor, dict, "Phase 2 behavior missing: recovery_anchor record on cancel")
        self.assertEqual(anchor.get("preimage_sha256"), preimage)
        self.assertEqual(anchor.get("operation_id"), f"{workflow}:p2-cancel-anchor")
        self.assertRegex(anchor.get("request_digest") or "", r"^[0-9a-f]{64}$")
        self.assertEqual(anchor.get("user_decision_ref"), decision)
        corrupt = {self.ref_of(item): item.get("observed_sha256") for item in anchor.get("corrupt_controls") or []}
        self.assertEqual(corrupt.get(broken["ref"]), broken_sha, "the anchor binds each damaged ref's observed SHA")
        verified = {self.ref_of(item): item.get("sha256") for item in anchor.get("verified_controls") or []}
        self.assertTrue(verified, "the anchor lists the controls that still verify")
        self.assertNotIn(broken["ref"], verified)
        self.assertEqual(verified.get(fx["claim_ptr"]["ref"]), fx["claim_ptr"]["sha256"])
        fences = [item for item in self.fences(fx) if item.get("reason") == "writer_alive_or_unknown"]
        self.assertTrue(fences and fx["source"] in json.dumps(fences),
                        "the writer that may still run keeps a conservative fence on its allowed path")

        before = repo_bytes(root)
        self.assertEqual(self.replay(fx, "cancel-anchor", "cancel", payload), response,
                         "replay starts from the anchor and survives the broken prefix")
        self.assertEqual(repo_bytes(root), before, "replay of the same operation ID changes nothing")
        other = self.decision(fx, "a different decision for the same operation ID")
        conflict = self.refused(fx, "cancel-anchor", "cancel", {"user_decision_ref": other},
                                revision=fx["revisions"]["cancel-anchor"])
        self.assertIn("operation_conflict", self.listed(conflict),
                      "the same operation ID with a different request digest is a conflict")
        self.assertEqual(self.knowledge(fx).get("recovery_anchor"), anchor, "the anchor is immutable")

    def submit_degraded(self, fx, name, action, payload, revision):
        try:
            return self.request(fx, name, action, payload, revision=revision)
        except Exception as error:  # noqa: BLE001 - refusal or crash here is the missing degraded path
            self.fail(f"Phase 2 behavior missing: {action!r} must run from a recovery anchor over damaged "
                      f"control: {type(error).__name__}: {getattr(error, 'code', None)}: {error}")

    # ---- VP-013: uncertain effect is never cancelled or guessed; settle, then a separate accept-as-is ----

    def test_p2_v013_uncertain_effect_survives_cancel_and_settles_only_after_exit_clearance_and_baseline_consent(self):
        fx = self.pending_integration()
        root, workflow = fx["root"], fx["workflow"]
        reservation = fx["reservation_ptr"]
        refs_before_cancel = _git_bytes(root, "for-each-ref", "--format=%(refname) %(objectname)")

        decision = self.decision(fx, "cancel while the integration effect cannot be proven")
        self.submit(fx, "cancel", "cancel", {"user_decision_ref": decision})
        self.assertEqual(self.state(fx)["current_state"], "CANCELLED")
        self.assertIn(reservation, self.pending_records(fx),
                      "an effect that may have happened is never cancelled: the reservation stays pending")
        self.assertEqual(_git(root, "rev-parse", fx["target_ref"]), fx["integrated_oid"],
                         "cancel must not undo or redo the possibly-happened Git effect")
        self.assertEqual(_git_bytes(root, "for-each-ref", "--format=%(refname) %(objectname)"), refs_before_cancel)
        self.assertIn(fx["source"], json.dumps(self.fences(fx)),
                      "the known path of the uncertain effect is fenced")

        self.clear_writer_fences(fx)
        fences_before = copy.deepcopy(self.fences(fx))
        baseline = self.decision(fx, self.baseline_text(fx))
        payload = {"reservation_ref": reservation, "user_decision_ref": baseline}
        wrong = self.decision(fx, self.baseline_text(fx).replace(fx["integrated_oid"], "0" * 40))
        with self.observe(self.ALIVE, None):
            self.refused(fx, "settle-live", "settle-uncertain-effect", payload)
        with self.observe(self.EXITED, self.CLEAN_SCAN):
            self.refused(fx, "settle-wrong-baseline", "settle-uncertain-effect",
                         {"reservation_ref": reservation, "user_decision_ref": wrong})
            self.refused(fx, "settle-no-consent", "settle-uncertain-effect", {"reservation_ref": reservation})
            settled = self.submit(fx, "settle", "settle-uncertain-effect", payload)
            self.assertEqual(settled["status"], "committed", settled)
            self.assertEqual(self.replay(fx, "settle", "settle-uncertain-effect", payload), settled)
        self.assertIn(self.SETTLED, json.dumps(settled), "the reservation becomes settled_uncertain")
        self.assertEqual(self.fences(fx), fences_before, "settling releases no other fence obligation")
        self.assertEqual(_git_bytes(root, "for-each-ref", "--format=%(refname) %(objectname)"), refs_before_cancel,
                         "settling never runs Git again")
        self.assertEqual(self.state(fx)["current_state"], "CANCELLED")
        self.assertNotEqual(self.state(fx)["history"][-1]["event"], "successor-rewind", "settling never rewinds")
        receipt = self.receipt(fx)
        self.assertIn("uncertain", json.dumps(receipt), "the receipt stays uncertain and keeps its debt")
        self.assertFalse(self.attempt(fx).get("settlement"), "no settlement is guessed for the uncertain receipt")

        for kind in ("revert", "invalidate"):
            with self.subTest(terminal=kind):
                self.refused(fx, "terminal-" + kind, "successor", self.successor_payload(
                    kind, self.target("receipt", receipt["receipt_id"]),
                    "terminal workflows only accept accept-as-is", self.decision(fx, "terminal " + kind)))
        self.refused(fx, "accept-same-decision", "successor", self.successor_payload(
            "accept-as-is", self.target("receipt", receipt["receipt_id"]),
            "reusing the settle decision is not a separate decision", baseline))

        accept = self.decision(fx, "accept as is: " + self.baseline_text(fx))
        accept_payload = self.successor_payload(
            "accept-as-is", self.target("receipt", receipt["receipt_id"]),
            "keep the uncertain effect as it is", accept)
        accepted = self.submit(fx, "accept", "successor", accept_payload)
        self.assertEqual(accepted["status"], "committed", accepted)
        self.assertEqual(self.replay(fx, "accept", "successor", accept_payload), accepted)
        settlement = self.attempt(fx).get("settlement")
        self.assertIsInstance(settlement, dict, "accept-as-is must record a settlement")
        self.assertEqual(settlement.get("kind"), "kept_as_is")
        self.assertEqual(_git_bytes(root, "for-each-ref", "--format=%(refname) %(objectname)"), refs_before_cancel,
                         "accept-as-is runs no Git")
        self.assertEqual(self.fences(fx), fences_before)
        self.assertEqual(self.state(fx)["current_state"], "CANCELLED")

    # ---- VP-013: outside U5 (unknown allowed paths) is unsupported_live_control, never guessed ----

    def test_p2_v013_unknown_allowed_paths_are_unsupported_live_control_and_cancel_does_not_guess(self):
        fx = self.started_writer()
        root, workflow = fx["root"], fx["workflow"]
        decision = self.decision(fx, "cancel although the writer's allowed paths cannot be determined")
        attempt_ptr = self.knowledge(fx)["attempts"][fx["attempt_id"]]
        self.damage(fx, fx["boundary_ptr"])
        self.damage(fx, attempt_ptr)

        error = self.refused(fx, "cancel-unknown-paths", "cancel", {"user_decision_ref": decision},
                             revision=self.revision(fx))
        self.assertIn(self.UNSUPPORTED, self.listed(error),
                      "no determinable allowed paths is outside U5: stop for operator quarantine")
        try:
            result = runtime.inventory(root)
        except Exception as caught:  # noqa: BLE001 - an inventory crash is the missing classification
            self.fail("Phase 2 behavior missing: inventory must classify damaged controls instead of failing: "
                      f"{type(caught).__name__}: {caught}")
        rows = [item for item in result["workflows"] if item["workflow_id"] == workflow]
        self.assertEqual(len(rows), 1, f"Phase 2 behavior missing: inventory has no row for {workflow}: {result}")
        self.assertFalse(rows[0]["settled"], rows[0])
        self.assertIn(self.UNSUPPORTED, rows[0]["reasons"],
                      "a control whose resources cannot be determined conflicts with everything")


if __name__ == "__main__":
    unittest.main()
