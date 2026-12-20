"""Deterministic crash-recovery and publication-boundary tests.

No production code or installed-host state is shared with these fixtures. Every
scenario runs against an isolated temporary Git checkout and injects the fault
at the exact call boundary named by the scenario.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

TESTS = Path(__file__).resolve().parent
SCRIPTS = TESTS.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(TESTS))
sys.dont_write_bytecode = True

from check_knowledge_targets import CheckError, digest_bytes  # noqa: E402
from knowledge_bootstrap import canonical_bytes  # noqa: E402
import knowledge_operations as operations  # noqa: E402
import knowledge_snapshot as snapshot  # noqa: E402


def _host_request(root, method, params, *, actor=None, reservation=None, capability=None):
    import knowledge_process as process
    root = Path(root).resolve(strict=True)
    capability = capability or ("a" * 64)
    envelope = {"capability": capability, "root": str(root),
                "actor": actor or {"kind": "main"}, "method": method, "params": params}
    if reservation is not None:
        envelope["reservation"] = reservation
    return operations._serve_request(
        root, process.host_identity(os.getppid()), capability.encode(),
        json.dumps(envelope).encode("utf-8"))


def _submit(root, workflow, revision, operation_id, action, payload):
    return _host_request(root, "submit", {
        "workflow_id": workflow, "expected_revision": revision,
        "operation_id": operation_id, "action": action, "payload": payload})["result"]


def _native(root, workflow, attempt_id, event, *, reservation=None):
    return _host_request(root, "native-event", {
        "workflow_id": workflow, "attempt_id": attempt_id, "event": event},
        reservation=reservation)["result"]


def _delegated(root, params):
    return _host_request(root, "delegated-writer", params)["result"]


def _git(root, *arguments, check=True):
    completed = subprocess.run(
        ["git", *arguments], cwd=root, capture_output=True, text=True, encoding="utf-8")
    if check and completed.returncode:
        raise AssertionError(completed.stdout + completed.stderr)
    return completed.stdout.strip()


def _git_bytes(root, *arguments):
    completed = subprocess.run(
        ["git", *arguments], cwd=root, capture_output=True)
    if completed.returncode:
        raise AssertionError(completed.stderr.decode("utf-8", "replace"))
    return completed.stdout


def _sha256(data):
    return hashlib.sha256(data).hexdigest()


def _git_code(root, *arguments):
    return subprocess.run(
        ["git", *arguments], cwd=root, capture_output=True, text=True,
        encoding="utf-8").returncode


def repository_snapshot(root, state_ref=None):
    """State bytes plus exact Git refs, raw index bytes and worktree bytes."""
    root = Path(root)
    index_path = Path(_git(
        root, "rev-parse", "--path-format=absolute", "--git-path", "index"))
    worktree = {}
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        relative = path.relative_to(root).as_posix()
        if relative == ".git" or relative.startswith(".git/"):
            continue
        if state_ref and relative == state_ref:
            continue
        if relative.startswith(".agents/orchestration/runtime/"):
            continue
        worktree[relative] = path.read_bytes()
    return {
        "state": (root / state_ref).read_bytes()
        if state_ref and (root / state_ref).is_file() else None,
        "refs": _git_bytes(root, "for-each-ref", "--format=%(refname) %(objectname)"),
        "head": _git_bytes(root, "rev-parse", "HEAD"),
        "index": index_path.read_bytes() if index_path.is_file() else None,
        "index_stage": _git_bytes(root, "ls-files", "--stage", "-z"),
        "worktree": worktree,
    }


class PlanPublicationNegativeTests(unittest.TestCase):
    """CR-003 negatives at canonical planning-path and publication boundaries."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        _git(self.root, "init", "-q")
        (self.root / ".git" / "info" / "exclude").write_text(
            ".agents/orchestration/runtime/\n", encoding="utf-8")
        for key, value in (("user.name", "Fixture"), ("user.email", "fixture@example.invalid"),
                           ("commit.gpgsign", "false")):
            _git(self.root, "config", key, value)
        (self.root / ".omp").mkdir(parents=True)
        (self.root / ".omp" / "config.yml").write_bytes(b"model: fixture\n")
        (self.root / ".agents" / "orchestration" / "runtime").mkdir(parents=True)
        self.state_ref = ".agents/orchestration/runtime/w.json"
        (self.root / self.state_ref).write_bytes(
            canonical_bytes({"workflow_id": "w", "fixture": True}))
        self.package = ".agents/plans/pkg"
        self.other = ".agents/plans/other"
        self.payloads = {
            f"{self.package}/implementation.md": b"# implementation\nREQ-001\n",
            f"{self.package}/spec.md": b"# spec\n",
            f"{self.package}/tasks.md": b"# tasks\n",
            f"{self.package}/verification_plan.md": b"# verification\n",
            f"{self.other}/implementation.md": b"# other package\n",
        }
        for relative, payload in self.payloads.items():
            target = self.root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(payload)
        _git(self.root, "add", ".omp/config.yml")
        _git(self.root, "commit", "-qm", "base")
        self.target_ref = _git(self.root, "symbolic-ref", "-q", "HEAD")
        self.base_oid = _git(self.root, "rev-parse", "HEAD")
        (self.root / ".omp" / "config.yml").write_bytes(b"model: fixture\n# dirty local\n")

    def manifest(self, *paths, digests=None):
        def digest_for(path):
            if digests and path in digests:
                return digests[path]
            payload = self.payloads.get(path)
            if payload is None:
                payload = (self.root / path).read_bytes()
            return _sha256(payload)
        return [{"path": path, "sha256": digest_for(path)} for path in paths]

    def assert_refused_without_git_effect(self, code, *paths, digests=None, extra_paths=()):
        before = repository_snapshot(self.root, self.state_ref)
        with self.assertRaises(CheckError) as caught:
            snapshot.publish_plan(self.root, self.target_ref, self.base_oid,
                                  self.manifest(*paths, digests=digests))
        self.assertEqual(caught.exception.code, code, str(caught.exception))
        self.assertEqual(repository_snapshot(self.root, self.state_ref), before)
        for path in extra_paths:
            self.assertFalse(_git(
                self.root, "for-each-ref", "--format=%(refname)", "refs/knowledge-plans").strip())
        return caught.exception

    def test_wrong_package_is_refused_before_git_effect(self):
        implementation = f"{self.package}/implementation.md"
        wrong_package = f"{self.other}/spec.md"
        target = self.root / wrong_package
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"# other spec\n")
        self.payloads[wrong_package] = target.read_bytes()
        self.assert_refused_without_git_effect(
            "invalid_plan_artifacts", implementation, wrong_package)

    def test_unassigned_slot_is_refused_before_git_effect(self):
        implementation = f"{self.package}/implementation.md"
        unassigned = f"{self.package}/notes.md"
        (self.root / unassigned).write_bytes(b"# notes\n")
        self.assert_refused_without_git_effect(
            "invalid_plan_artifacts", implementation, unassigned)
        # A publication without the reviewed implementation-plan slot is refused too.
        spec = f"{self.package}/spec.md"
        self.assert_refused_without_git_effect("invalid_plan_artifacts", spec)

    def test_non_plan_kind_is_refused_before_git_effect(self):
        implementation = f"{self.package}/implementation.md"
        for bad in (f"{self.package}/implementation.txt", "docs/plan.md"):
            with self.subTest(path=bad):
                target = self.root / bad
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(b"# not a planning package\n")
                self.payloads[bad] = target.read_bytes()
                self.assert_refused_without_git_effect(
                    "invalid_plan_artifacts", implementation, bad)

    def test_protected_path_is_refused_before_git_effect(self):
        implementation = f"{self.package}/implementation.md"
        for bad in (".github/plans/pkg/spec.md",
                    ".agents/plans/pkg/AGENTS.md"):
            with self.subTest(path=bad):
                target = self.root / bad
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(b"# protected\n")
                self.payloads[bad] = target.read_bytes()
                self.assert_refused_without_git_effect(
                    "invalid_plan_artifacts", implementation, bad)

    def test_case_alias_is_refused_before_git_effect(self):
        implementation = f"{self.package}/implementation.md"
        alias = ".agents/plans/PKG/implementation.md"
        self.payloads[alias] = self.payloads[implementation]
        self.assert_refused_without_git_effect("plan_controls_invalid", alias)

    def test_changed_reviewed_bytes_are_refused_before_git_effect(self):
        implementation = f"{self.package}/implementation.md"
        spec = f"{self.package}/spec.md"
        manifest = self.manifest(implementation, spec)
        # Approved bytes changed after review/approval pinning.
        (self.root / implementation).write_bytes(b"# implementation changed after review\n")
        before = repository_snapshot(self.root, self.state_ref)
        with self.assertRaises(CheckError) as caught:
            snapshot.publish_plan(self.root, self.target_ref, self.base_oid, manifest)
        self.assertEqual(caught.exception.code, "plan_artifact_changed")
        self.assertEqual(repository_snapshot(self.root, self.state_ref), before)

    def test_approved_artifacts_binds_declared_slots_to_reviewed_package(self):
        implementation = f"{self.package}/implementation.md"
        spec = f"{self.package}/spec.md"
        manifest = self.manifest(implementation, spec)
        declared = {"implementation_plan": implementation, "spec": spec}
        pins = {item["path"]: item["sha256"] for item in manifest}
        plan = {
            "workflow_id": "w", "findings": [], "outcome": "passed",
            "plan_ref": implementation, "plan_digest": pins[implementation],
            "planning_slots": {
                slot: {"path": path, "sha256": pins[path]}
                for slot, path in declared.items()
            },
        }
        state = {
            "workflow_id": "w", "artifacts": declared,
            "approval": {"status": "approved", "approved_plan_artifacts": manifest},
        }
        before = repository_snapshot(self.root, self.state_ref)
        self.assertEqual(operations.approved_artifacts(state, plan), manifest)
        self.assertEqual(repository_snapshot(self.root, self.state_ref), before)

        def refused(state_value, plan_value, code):
            snapshot_before = repository_snapshot(self.root, self.state_ref)
            with self.assertRaises(CheckError) as caught:
                operations.approved_artifacts(state_value, plan_value)
            self.assertEqual(caught.exception.code, code, str(caught.exception))
            self.assertEqual(repository_snapshot(self.root, self.state_ref), snapshot_before)

        # Wrong slot: spec points at the implementation-plan filename.
        refused({**state, "artifacts": {"implementation_plan": implementation, "spec": implementation}},
                plan, "invalid_plan_artifacts")
        refused({**state, "artifacts": {"implementation_plan": spec}}, plan,
                "invalid_plan_artifacts")
        # Non-plan kind and protected path.
        refused({**state, "artifacts": {"implementation_plan": ".agents/plans/pkg/plan.txt"}},
                plan, "invalid_plan_artifacts")
        refused({**state, "artifacts": {"implementation_plan": ".github/plans/pkg/implementation.md"}},
                plan, "invalid_plan_artifacts")
        # Another package's declared path still carries the reviewed package identities.
        other_manifest = self.manifest(f"{self.other}/implementation.md")
        other_state = {
            "workflow_id": "w",
            "artifacts": {"implementation_plan": f"{self.other}/implementation.md"},
            "approval": {"status": "approved", "approved_plan_artifacts": other_manifest},
        }
        refused(other_state, plan, "plan_artifact_changed")
        # Alias casing of a canonical directory.
        alias = ".agents/plans/PKG/implementation.md"
        alias_manifest = [{"path": alias, "sha256": pins[implementation]}]
        alias_state = {
            "workflow_id": "w", "artifacts": {"implementation_plan": alias},
            "approval": {"status": "approved", "approved_plan_artifacts": alias_manifest},
        }
        snapshot_before = repository_snapshot(self.root, self.state_ref)
        with self.assertRaises(CheckError) as caught:
            snapshot.publish_plan(self.root, self.target_ref, self.base_oid, alias_manifest)
        self.assertEqual(caught.exception.code, "plan_controls_invalid")
        self.assertEqual(repository_snapshot(self.root, self.state_ref), snapshot_before)


class CrashInjected(RuntimeError):
    """A deterministic process-crash stand-in; not a handled publication error."""


def _plan_review_fixture(case):
    """Build the real quick-update PLAN_REVIEW fixture at its armed preimage."""
    import argparse
    import re
    from check_knowledge_targets import make_scope_check, status_preview
    from knowledge_activation import plan_check
    from knowledge_bootstrap import fragment
    from knowledge_transition import build_decision, model
    from test_check_knowledge_targets import REPO_ROOT, Workspace
    from test_check_result_contract import DATA_REL, GATE
    from test_runtime_state_publication import OperationsHost, pointer_file

    workflow_name = "wf_quick_update"
    workflow = "p1-plan-publish"
    workflow_states, edges = model(REPO_ROOT, workflow_name)
    ws = Workspace(case, index=False)
    root = ws.root
    for key, value in (("user.name", "Fixture"), ("user.email", "fixture@example.invalid"),
                       ("commit.gpgsign", "false")):
        _git(root, "config", key, value)
    with (root / ".git" / "info" / "exclude").open("a", encoding="utf-8") as handle:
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

    base_oid = _git(root, "rev-parse", "HEAD")
    target_ref = _git(root, "symbolic-ref", "-q", "HEAD")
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
    assert semantic["outcome"] == "not_enabled" and semantic["findings"] == [], semantic
    checked = pointer_file(root, folder + "plan-check.json", semantic)
    event = next(edge[1] for edge in edges
                 if edge[0] == planning and edge[3] == "PLAN_REVIEW")
    decision = pointer_file(root, folder + "plan-review-decision.json", build_decision(
        root, state, event, "PLAN_REVIEW",
        {"rationale": "fixture reviewed planner-written plan files",
         "evidence": [checked], "plan_check": checked}))
    host = OperationsHost(root)
    view = operations.inspect(root, workflow, host=host)
    moved = _submit(
        root, workflow, view["revision"], f"{workflow}:plan-review", "transition-publish",
        {"event": event, "target": "PLAN_REVIEW", "decision": decision})
    assert moved["status"] == "committed", moved
    manifest = [{"path": path, "sha256": _sha256(plan_payloads[path])}
                for path in plan_paths]
    approval_update = {**approval_base, "status": "approved", "required": True,
                       "knowledge_approval_ref": "user-approval:e2e-plan"}
    return {
        "root": root, "workflow": workflow, "state_ref": state_ref, "host": host,
        "folder": folder, "plan_paths": plan_paths, "plan_payloads": plan_payloads,
        "base_oid": base_oid, "target_ref": target_ref, "checked": checked,
        "manifest": manifest, "approval_base": approval_base,
        "approval_update": approval_update, "dirty_rel": dirty_rel, "dirty_bytes": dirty_bytes,
        "pointer_file": pointer_file,
    }


def _approval_candidate(fx, name):
    state_now = json.loads((fx["root"] / fx["state_ref"]).read_text(encoding="utf-8"))
    candidate = json.loads(json.dumps(state_now))
    candidate["approval"].update(fx["approval_update"])
    candidate["approval"]["approved_plan_artifacts"] = fx["manifest"]
    return fx["pointer_file"](fx["root"], fx["folder"] + name, candidate)


class PlanPublicationRecoveryTests(unittest.TestCase):
    """CR-007 journaled plan publication crash windows."""

    def _crash_after_ref_transaction(self, fx):
        candidate = _approval_candidate(fx, "approval-candidate.json")
        operation_id = f"{fx['workflow']}:approve-{uuid.uuid4().hex[:8]}"
        before = operations.inspect(fx["root"], fx["workflow"], host=fx["host"])
        request = {"candidate": candidate}
        with patch.object(snapshot, "_settle_plan", side_effect=CrashInjected("after plan ref transaction")):
            with self.assertRaises(CrashInjected):
                _submit(
                    fx["root"], fx["workflow"], before["revision"], operation_id,
                    "ordinary-publish", request)
        return candidate, operation_id, before["revision"], request

    def test_plan_ref_crash_is_recoverable_and_reconciles_exact_marker_ref_index(self):
        fx = _plan_review_fixture(self)
        root, workflow, host = fx["root"], fx["workflow"], fx["host"]
        candidate, operation_id, original_revision, request = self._crash_after_ref_transaction(fx)
        state_before_lookup = (root / fx["state_ref"]).read_bytes()
        pending = operations.operation(root, operation_id, host=host)
        self.assertEqual(pending["status"], "pending")
        self.assertEqual(pending["action"], "ordinary-publish")
        self.assertEqual(pending["revision"], digest_bytes(state_before_lookup))
        self.assertEqual((root / fx["state_ref"]).read_bytes(), state_before_lookup)
        self.assertEqual(pending["result"]["effect"], "plan-publication")
        intent = pending["result"]["plan_publication"]
        self.assertEqual(intent["operation_id"], operation_id)
        self.assertEqual(intent["base_oid"], fx["base_oid"])
        self.assertEqual(intent["target_ref"], fx["target_ref"])
        self.assertEqual(intent["manifest"], fx["manifest"])
        published_oid = _git(root, "rev-parse", fx["target_ref"])
        self.assertNotEqual(published_oid, fx["base_oid"])
        self.assertEqual(intent["oid"], published_oid)
        self.assertEqual(_git(root, "rev-parse", intent["marker"]), published_oid)
        # The plan ref transaction ran, but the index and runtime approval did not.
        self.assertNotEqual(_git(root, "rev-parse", "HEAD"), fx["base_oid"])
        self.assertNotEqual(_git_code(root, "diff", "--cached", "--quiet", published_oid,
                                      "--", *fx["plan_paths"]), 0)
        view = operations.inspect(root, workflow, host=host)
        self.assertIn("pending:" + operation_id, view["blockers"])
        self.assertEqual(view["allowed_actions"], ["ordinary-publish"])
        self.assertEqual(view["pending_request"]["operation_id"], operation_id)
        state_now = json.loads((root / fx["state_ref"]).read_text(encoding="utf-8"))
        self.assertNotEqual(state_now["approval"].get("status"), "approved")
        self.assertEqual((root / fx["state_ref"]).read_bytes(), state_before_lookup)

        # Replay of the original ID reports the recorded pending receipt, no side effect.
        replay = _submit(
            root, workflow, original_revision, operation_id, "ordinary-publish",
            request)
        self.assertEqual(replay["status"], "pending")
        self.assertEqual(replay["result"]["plan_publication"], intent)
        self.assertEqual((root / fx["state_ref"]).read_bytes(), state_before_lookup)

        # Recovery uses the same action/payload with a fresh ID at the current revision.
        recovery_id = f"{workflow}:approve-recover-{uuid.uuid4().hex[:8]}"
        recovered = _submit(
            root, workflow, view["revision"], recovery_id, "ordinary-publish", request)
        self.assertEqual(recovered["status"], "committed")
        self.assertEqual(recovered["action"], "ordinary-publish")
        self.assertEqual(recovered["result"]["plan_publication"]["oid"], published_oid)
        self.assertEqual(recovered["result"]["plan_publication"]["operation_id"], operation_id)
        self.assertEqual(recovered["result"]["plan_publication"]["disposition"], "published")
        self.assertEqual(recovered["result"]["plan_publication"]["marker"], intent["marker"])
        # Ref and marker did not advance again; index exactly matches the published tree.
        self.assertEqual(_git(root, "rev-parse", fx["target_ref"]), published_oid)
        self.assertEqual(_git(root, "rev-parse", intent["marker"]), published_oid)
        self.assertEqual(_git_code(root, "diff", "--cached", "--quiet", published_oid, "--",
                                   *fx["plan_paths"]), 0)
        self.assertEqual(_git(root, "status", "--porcelain", "--untracked-files=all"),
                         f"M {fx['dirty_rel']}")
        published_state = json.loads((root / fx["state_ref"]).read_text(encoding="utf-8"))
        self.assertEqual(published_state["approval"]["status"], "approved")
        self.assertEqual(published_state["approval"]["approved_plan_artifacts"], fx["manifest"])
        self.assertEqual((root / fx["dirty_rel"]).read_bytes(), fx["dirty_bytes"])
        after = operations.inspect(root, workflow, host=host)
        self.assertNotIn("pending:" + operation_id, after["blockers"])
        self.assertNotEqual(after["revision"], view["revision"])
        self.assertEqual(operations.operation(root, recovery_id, host=host)["status"], "committed")
        original = operations.operation(root, operation_id, host=host)
        self.assertEqual(original["status"], "pending")
        self.assertEqual(original["result"]["plan_publication"], intent)

    def test_intervening_target_drift_and_unrelated_request_are_refused(self):
        fx = _plan_review_fixture(self)
        root, workflow, host = fx["root"], fx["workflow"], fx["host"]
        candidate, operation_id, _, request = self._crash_after_ref_transaction(fx)
        pending = operations.operation(root, operation_id, host=host)
        intent = pending["result"]["plan_publication"]
        view = operations.inspect(root, workflow, host=host)

        # Unrelated action/payload while the plan publication is pending.
        before = repository_snapshot(root, fx["state_ref"])
        with self.assertRaises(operations.OperationError) as unrelated:
            _submit(
                root, workflow, view["revision"], f"{workflow}:unrelated-{uuid.uuid4().hex[:8]}",
                "transition-publish",
                {"event": "rejected", "target": "CANCELLED",
                 "decision": fx["checked"]})
        self.assertEqual(unrelated.exception.code, "plan_publication_pending")
        self.assertEqual(repository_snapshot(root, fx["state_ref"]), before)
        other_candidate = _approval_candidate(fx, "other-candidate.json")
        before = repository_snapshot(root, fx["state_ref"])
        with self.assertRaises(operations.OperationError) as changed_payload:
            _submit(
                root, workflow, view["revision"], f"{workflow}:other-payload-{uuid.uuid4().hex[:8]}",
                "ordinary-publish", {"candidate": other_candidate})
        self.assertEqual(changed_payload.exception.code, "plan_publication_pending")
        self.assertEqual(repository_snapshot(root, fx["state_ref"]), before)

        # Intervening target reflog/ref movement away from the recorded OID.
        drift_tree = _git(root, "rev-parse", intent["oid"] + "^{tree}")
        drift_oid = _git(root, "commit-tree", drift_tree, "-p", intent["oid"],
                         "-m", "intervening target drift")
        _git(root, "update-ref", fx["target_ref"], drift_oid, intent["oid"])
        before = repository_snapshot(root, fx["state_ref"])
        with self.assertRaises(operations.OperationError) as drift:
            _submit(
                root, workflow, view["revision"], f"{workflow}:recover-drift-{uuid.uuid4().hex[:8]}",
                "ordinary-publish", request)
        self.assertEqual(drift.exception.code, "plan_publication_pending")
        self.assertEqual(repository_snapshot(root, fx["state_ref"]), before)
        self.assertEqual(_git(root, "rev-parse", fx["target_ref"]), drift_oid)
        still = operations.inspect(root, workflow, host=host)
        self.assertIn("pending:" + operation_id, still["blockers"])
        self.assertEqual(still["allowed_actions"], ["ordinary-publish"])

    def test_crash_before_plan_ref_transaction_leaves_no_git_effect(self):
        fx = _plan_review_fixture(self)
        root, workflow, host = fx["root"], fx["workflow"], fx["host"]
        candidate = _approval_candidate(fx, "approval-before-ref.json")
        operation_id = f"{workflow}:approve-before-ref-{uuid.uuid4().hex[:8]}"
        view = operations.inspect(root, workflow, host=host)
        before = repository_snapshot(root, fx["state_ref"])
        with patch.object(snapshot, "_apply_plan", side_effect=CrashInjected("before plan ref transaction")):
            with self.assertRaises(CrashInjected):
                _submit(
                    root, workflow, view["revision"], operation_id, "ordinary-publish",
                    {"candidate": candidate})
        after = repository_snapshot(root, fx["state_ref"])
        self.assertEqual({key: value for key, value in after.items() if key != "state"},
                         {key: value for key, value in before.items() if key != "state"})
        self.assertNotEqual(after["state"], before["state"])  # only the journaled intent was added
        pending = operations.operation(root, operation_id, host=host)
        self.assertEqual(pending["status"], "pending")
        self.assertEqual(pending["result"]["effect"], "plan-publication")
        intent = pending["result"]["plan_publication"]
        self.assertEqual(intent["base_oid"], fx["base_oid"])
        self.assertNotEqual(intent["oid"], fx["base_oid"])  # journaled OID, no ref effect
        self.assertEqual(_git(root, "rev-parse", fx["target_ref"]), fx["base_oid"])
        self.assertEqual(_git_code(root, "rev-parse", "--verify", "--quiet",
                                   intent["marker"]), 1)
        current = operations.inspect(root, workflow, host=host)
        self.assertIn("pending:" + operation_id, current["blockers"])
        self.assertEqual(current["allowed_actions"], ["ordinary-publish"])
        state_now = json.loads(after["state"].decode("utf-8"))
        self.assertNotEqual(state_now["approval"].get("status"), "approved")
        record = json.loads((root / state_now["operation_head"]["ref"]).read_bytes())
        self.assertEqual(record["request"]["operation_id"], operation_id)
        self.assertEqual(record["status"], "pending")


class LockRecoveryTests(unittest.TestCase):
    """CR-006 public lock-recovery verifier and terminal-state diagnostic."""

    def _evidence_files(self, root, workflow):
        folder = Path(root) / f".agents/orchestration/runtime/{workflow}-evidence"
        if not folder.is_dir():
            return {}
        return {path.relative_to(root).as_posix(): path.read_bytes()
                for path in folder.rglob("*") if path.is_file()}

    def _serve(self, root, method, params, *, actor=None):
        return _host_request(Path(root).resolve(strict=True), method, params, actor=actor)

    def test_terminal_lock_accepts_only_server_derived_diagnostic_and_recovers(self):
        from knowledge_recovery_control import retained_lock
        from knowledge_transition import build_decision
        from runtime_state_publication import lock_path

        fx = _plan_review_fixture(self)
        root, workflow, host = fx["root"], fx["workflow"], fx["host"]
        state = json.loads((root / fx["state_ref"]).read_bytes())
        decision = fx["pointer_file"](
            root, fx["folder"] + "cancel-decision.json",
            build_decision(root, state, "rejected", "CANCELLED",
                           {"rationale": "fixture cancel after terminal CAS",
                            "evidence": [fx["checked"]]}))
        view = operations.inspect(root, workflow, host=host)
        operation_id = f"{workflow}:cancel-{uuid.uuid4().hex[:8]}"
        payload = {"event": "rejected", "target": "CANCELLED", "decision": decision}
        script = r"""
import json, os, sys
from pathlib import Path
scripts, root, workflow, revision, op_id, payload = sys.argv[1:7]
sys.path.insert(0, scripts)
import knowledge_operations as operations
import knowledge_process as process
import knowledge_transition as transition
original = transition.replace_locked
def crash(staged, target, expected):
    original(staged, target, expected)
    os._exit(17)
transition.replace_locked = crash
capability = "a" * 64
root = Path(root).resolve()
envelope = {"capability": capability, "root": str(root), "actor": {"kind": "main"},
            "method": "submit", "params": {
                "workflow_id": workflow, "expected_revision": revision,
                "operation_id": op_id, "action": "transition-publish",
                "payload": json.loads(payload)}}
operations._serve_request(root, process.host_identity(os.getppid()),
                          capability.encode(), json.dumps(envelope).encode("utf-8"))
"""
        crashed = subprocess.run(
            [sys.executable, "-c", script, str(SCRIPTS), str(root), workflow,
             view["revision"], operation_id, json.dumps(payload)],
            capture_output=True, text=True, encoding="utf-8", timeout=120)
        self.assertEqual(crashed.returncode, 17, crashed.stdout + crashed.stderr)

        terminal_bytes = (root / fx["state_ref"]).read_bytes()
        terminal_state = json.loads(terminal_bytes)
        self.assertEqual(terminal_state["current_state"], "CANCELLED")
        lock = lock_path(root / fx["state_ref"])
        self.assertTrue(lock.is_file())
        self.assertEqual(json.loads(lock.read_bytes())["operation"], "transition-publish")
        crashed_view = operations.inspect(root, workflow, host=host)
        self.assertEqual(crashed_view["allowed_actions"], ["recover-lock"])
        self.assertIn("publication_lock", crashed_view["blockers"])
        self.assertEqual(crashed_view["revision"], digest_bytes(terminal_bytes))

        # Arbitrary terminal evidence and tampered lock diagnostics are refused.
        diagnostic = retained_lock(root, terminal_state, {})["diagnostic"]
        refused_params = [
            ("ordinary", "put-evidence",
             {"workflow_id": workflow, "name_hint": "note.json", "content": {"note": "arbitrary"}}),
            ("decision", "record-decision",
             {"workflow_id": workflow, "kind": "interrupted",
              "subject": {"attempt_id": "a" * 64},
              "value": {"decision": "proceed", "matches": [{"ProcessId": 1}]}}),
            ("tampered-state", "put-evidence",
             {"workflow_id": workflow, "name_hint": "lock.json",
              "content": {**diagnostic, "state_sha256": "0" * 64}}),
            ("tampered-lock", "put-evidence",
             {"workflow_id": workflow, "name_hint": "lock.json",
              "content": {**diagnostic, "lock": {**diagnostic["lock"], "sha256": "0" * 64}}}),
        ]
        for label, method, params in refused_params:
            with self.subTest(scenario=label):
                before_repo = repository_snapshot(root, fx["state_ref"])
                before_evidence = self._evidence_files(root, workflow)
                with self.assertRaises(operations.OperationError) as refused:
                    self._serve(root, method, params)
                self.assertEqual(refused.exception.code, "not_authorized", str(refused.exception))
                self.assertEqual(repository_snapshot(root, fx["state_ref"]), before_repo)
                self.assertEqual(self._evidence_files(root, workflow), before_evidence)

        # Host put_evidence accepts only the exact server-derived current diagnostic.
        retrieved = self._serve(root, "put-evidence", {
            "workflow_id": workflow, "name_hint": "lock-recovery.json",
            "content": diagnostic})["result"]
        self.assertEqual((root / retrieved["ref"]).read_bytes(), canonical_bytes(diagnostic))
        after_evidence = self._evidence_files(root, workflow)
        self.assertIn(retrieved["ref"], after_evidence)
        self.assertEqual((root / retrieved["ref"]).read_bytes(), canonical_bytes(diagnostic))
        # Recovery succeeds in the terminal state with the exact diagnostic pointer.
        before_repo_refs = repository_snapshot(root, fx["state_ref"])
        recovered = _submit(
            root, workflow, crashed_view["revision"], f"{workflow}:recover-terminal-lock",
            "recover-lock", {"diagnostic": retrieved})
        self.assertEqual(recovered["status"], "committed")
        self.assertEqual(recovered["result"]["outcome"], "publication_lock_recovered")
        self.assertFalse(lock.exists())
        after_repo = repository_snapshot(root, fx["state_ref"])
        self.assertEqual(after_repo["refs"], before_repo_refs["refs"])
        self.assertEqual(after_repo["index"], before_repo_refs["index"])
        self.assertEqual(after_repo["index_stage"], before_repo_refs["index_stage"])
        self.assertEqual(after_repo["worktree"], before_repo_refs["worktree"])
        final = operations.inspect(root, workflow, host=host)
        self.assertNotIn("publication_lock", final["blockers"])
        self.assertEqual(final["allowed_actions"], [])
        final_state = json.loads((root / fx["state_ref"]).read_bytes())
        self.assertEqual(final_state["current_state"], "CANCELLED")
        self.assertEqual(final_state["approval"], terminal_state["approval"])
        self.assertEqual(final_state["history"], terminal_state["history"])


class DelegatedWriterLockRecoveryTests(unittest.TestCase):
    """CR-006 actual delegated-writer lock producer crash recovery."""

    def _setup_parent(self):
        from test_runtime_state_publication import (
            OperationsHost, armed_operations_fixture, claim_open_attempt, pointer_file)

        # The writer callback runs as a child of this test process; align the
        # in-process host identity with that child's real parent.
        parent_patch = patch.object(os, "getppid", return_value=os.getpid())
        parent_patch.start()
        self.addCleanup(parent_patch.stop)
        root, workflow, state_ref = armed_operations_fixture(self)
        host = OperationsHost(root)
        opened = claim_open_attempt(self, operations, root, workflow, state_ref, host=host)
        attempt_id = opened["attempt_id"]
        boundary = opened["boundary"]
        active = opened["payload"]["boundary"]
        claim = opened["payload"]["claim"]
        prefix = f".agents/orchestration/runtime/{workflow}-evidence/"
        sessions = tempfile.TemporaryDirectory()
        self.addCleanup(sessions.cleanup)
        session = Path(sessions.name) / "parent-child.jsonl"
        session.write_text("{}\n", encoding="utf-8")
        call_id, child_id = "parent-call", "parent-child"
        _native(root, workflow, attempt_id, {
            "tool_call_id": call_id, "index": 0, "role": boundary["role"],
            "status": "admitted"}, reservation=opened["reservation"])
        _native(root, workflow, attempt_id, {
            "tool_call_id": call_id, "index": 0, "role": boundary["role"],
            "status": "started", "child_id": child_id,
            "session_file": str(session.resolve())})
        params = {
            "workflow_id": workflow, "attempt_id": attempt_id, "parent_id": child_id,
            "child_id": child_id + ".worker", "parent_tool_call_id": "nested-call",
            "allowed_paths": [boundary["allowed_paths"][0]],
        }
        return {
            "root": root, "workflow": workflow, "state_ref": state_ref, "host": host,
            "attempt_id": attempt_id, "boundary": boundary, "active": active,
            "claim": claim, "prefix": prefix, "params": params,
            "parent_marker": root / (prefix + "core-parent-live.json"),
            "live_marker": root / (prefix + "core-delegated-writer-live.json"),
            "pointer_file": pointer_file,
        }

    def _writer_child(self, ctx, status, *, crash_at):
        root, workflow = ctx["root"], ctx["workflow"]
        params = {**ctx["params"], "status": status}
        script = r"""
import json, os, sys
from pathlib import Path
scripts, root, params, crash_at = sys.argv[1:5]
sys.path.insert(0, scripts)
import knowledge_operations as operations
import knowledge_process as process
if crash_at == "reserve":
    def crash(*args, **kwargs):
        os._exit(17)
    operations.snapshot.provision_worker = crash
else:
    original = operations.snapshot.handback_worker
    def crash(*args, **kwargs):
        original(*args, **kwargs)
        os._exit(17)
    operations.snapshot.handback_worker = crash
capability = "a" * 64
root_path = Path(root).resolve()
payload = json.loads(params)
envelope = {"capability": capability, "root": str(root_path), "actor": {"kind": "main"},
            "method": "delegated-writer", "params": payload}
operations._serve_request(root_path, process.host_identity(os.getppid()),
                          capability.encode(), json.dumps(envelope).encode("utf-8"))
"""
        return subprocess.run(
            [sys.executable, "-c", script, str(SCRIPTS), str(root),
             json.dumps(params), crash_at],
            capture_output=True, text=True, encoding="utf-8", timeout=120)

    def _assert_lock_recovers(self, ctx, *, someone_live_marker_expected):
        from knowledge_recovery_control import retained_lock
        from runtime_state_publication import lock_path

        root, workflow, host = ctx["root"], ctx["workflow"], ctx["host"]
        state_bytes = (root / ctx["state_ref"]).read_bytes()
        state = json.loads(state_bytes)
        lock = lock_path(root / ctx["state_ref"])
        self.assertTrue(lock.is_file())
        record = json.loads(lock.read_bytes())
        self.assertEqual(record["operation"], "delegated-writer")
        self.assertEqual(record["expected_state_sha256"], digest_bytes(state_bytes))
        view = operations.inspect(root, workflow, host=host)
        self.assertEqual(view["allowed_actions"], ["recover-lock"])
        self.assertIn("publication_lock", view["blockers"])
        diagnostic = retained_lock(root, state, {})["diagnostic"]
        self.assertEqual(diagnostic["record"]["operation"], "delegated-writer")
        pointer = ctx["pointer_file"](
            root, ctx["prefix"] + f"delegated-lock-{uuid.uuid4().hex[:8]}.json", diagnostic)
        before = repository_snapshot(root, ctx["state_ref"])
        recovered = _submit(
            root, workflow, view["revision"],
            f"{workflow}:recover-delegated-lock-{uuid.uuid4().hex[:8]}",
            "recover-lock", {"diagnostic": pointer})
        self.assertEqual(recovered["status"], "committed")
        self.assertEqual(recovered["result"]["outcome"], "publication_lock_recovered")
        self.assertFalse(lock.exists())
        after = repository_snapshot(root, ctx["state_ref"])
        self.assertEqual({key: value for key, value in after.items() if key != "state"},
                         {key: value for key, value in before.items() if key != "state"})
        final_state = json.loads((root / ctx["state_ref"]).read_bytes())
        self.assertEqual(final_state["execution"], state["execution"])
        self.assertEqual(final_state["current_state"], state["current_state"])
        self.assertEqual(ctx["live_marker"].is_file(), someone_live_marker_expected)
        self.assertTrue(ctx["parent_marker"].is_file())
        final = operations.inspect(root, workflow, host=host)
        self.assertNotIn("publication_lock", final["blockers"])
        return recovered

    def test_delegated_writer_reserve_crash_lock_is_registered_and_recovers(self):
        ctx = self._setup_parent()
        root = ctx["root"]
        before_refs = repository_snapshot(root, ctx["state_ref"])
        crashed = self._writer_child(ctx, "reserve", crash_at="reserve")
        self.assertEqual(crashed.returncode, 17, crashed.stdout + crashed.stderr)
        # The lock producer ran before provisioning mutated the checkout.
        after = repository_snapshot(root, ctx["state_ref"])
        self.assertEqual({key: value for key, value in after.items() if key != "state"},
                         {key: value for key, value in before_refs.items() if key != "state"})
        self._assert_lock_recovers(ctx, someone_live_marker_expected=False)

    def test_delegated_writer_handback_crash_lock_is_registered_and_recovers(self):
        ctx = self._setup_parent()
        root, host = ctx["root"], ctx["host"]
        reserved = _delegated(root, {**ctx["params"], "status": "reserve"})
        nested = Path(reserved["workspace"])
        allowed = ctx["params"]["allowed_paths"][0]
        nested_file = nested / allowed
        nested_file.parent.mkdir(parents=True, exist_ok=True)
        nested_file.write_bytes(b"delegated worker change\n")
        state_now = json.loads((root / ctx["state_ref"]).read_text(encoding="utf-8"))
        attempt_ref = state_now["execution"]["project_knowledge"]["attempts"][ctx["attempt_id"]]["ref"]
        attempt_value = json.loads((root / attempt_ref).read_text(encoding="utf-8"))
        parent_workspace = Path(attempt_value["workspace_record"]["path"])
        before_state = (root / ctx["state_ref"]).read_bytes()
        crashed = self._writer_child(ctx, "completed", crash_at="handback")
        self.assertEqual(crashed.returncode, 17, crashed.stdout + crashed.stderr)
        # Handback installed the checked delta in the parent workspace, but the
        # host crashed under its delegated-writer lock before closing the receipt.
        self.assertEqual((parent_workspace / allowed).read_bytes(),
                         b"delegated worker change\n")
        self.assertEqual((root / ctx["state_ref"]).read_bytes(), before_state)
        self._assert_lock_recovers(ctx, someone_live_marker_expected=True)
        # Replay after lock recovery returns the recorded handback once and
        # releases the exact live marker without touching runtime state.
        state_after_recovery = (root / ctx["state_ref"]).read_bytes()
        replay = _delegated(root, {**ctx["params"], "status": "completed"})
        self.assertEqual(replay["disposition"], "integrated")
        self.assertEqual(replay["workspace"], str(nested))
        self.assertEqual(replay["reasons"], [])
        self.assertFalse(ctx["live_marker"].exists())
        self.assertEqual((parent_workspace / allowed).read_bytes(),
                         b"delegated worker change\n")
        self.assertEqual((root / ctx["state_ref"]).read_bytes(), state_after_recovery)


def _writer_snapshot_state(root, attempt_id):
    git_dir = Path(_git(root, "rev-parse", "--absolute-git-dir"))
    return git_dir / "knowledge-snapshots" / (
        hashlib.sha256(attempt_id.encode()).hexdigest() + ".json")


def _lifecycle_files(root, workflow):
    folder = Path(root) / f".agents/orchestration/runtime/{workflow}-evidence"
    return {path.name: path.read_bytes()
            for path in sorted(folder.glob("core-lifecycle-*.json"))}


def _path_bytes(path):
    path = Path(path)
    return path.read_bytes() if path.exists() else None


def _terminal_attempt_fixture(case, initial_edit=b"terminal implementation\n"):
    from knowledge_lifecycle import lifecycle_ref
    from test_runtime_state_publication import (
        OperationsHost, armed_operations_fixture, claim_open_attempt)

    root, workflow, state_ref = armed_operations_fixture(case)
    host = OperationsHost(root)
    opened = claim_open_attempt(case, operations, root, workflow, state_ref, host=host)
    attempt_id = opened["attempt_id"]
    boundary = opened["boundary"]
    active = opened["payload"]["boundary"]
    claim = opened["payload"]["claim"]
    workspace = Path(opened["response"]["result"]["workspace"])
    state_now = json.loads((root / state_ref).read_text(encoding="utf-8"))
    attempt_ref = state_now["execution"]["project_knowledge"]["attempts"][attempt_id]["ref"]
    attempt_value = json.loads((root / attempt_ref).read_text(encoding="utf-8"))
    workspace_record = attempt_value["workspace_record"]
    allowed_path = boundary["allowed_paths"][0]
    workspace_file = workspace / allowed_path
    sessions = tempfile.TemporaryDirectory()
    case.addCleanup(sessions.cleanup)
    session = Path(sessions.name) / "terminal-child.jsonl"
    session.write_text("{}\n", encoding="utf-8")
    call_id, child_id = "terminal-call", "terminal-child"
    _native(root, workflow, attempt_id, {
        "tool_call_id": call_id, "index": 0, "role": boundary["role"],
        "status": "admitted"}, reservation=opened["reservation"])
    _native(root, workflow, attempt_id, {
        "tool_call_id": call_id, "index": 0, "role": boundary["role"],
        "status": "started", "child_id": child_id,
        "session_file": str(session.resolve())})
    # Workspace edits happen only after admission and start.
    workspace_file.parent.mkdir(parents=True, exist_ok=True)
    workspace_file.write_bytes(initial_edit)
    event = {"tool_call_id": call_id, "index": 0, "role": boundary["role"],
             "status": "completed", "child_id": child_id,
             "session_file": str(session.resolve())}
    marker_ref = f".agents/orchestration/runtime/{workflow}-evidence/core-parent-live.json"
    return {
        "root": root, "workflow": workflow, "state_ref": state_ref, "host": host,
        "attempt_id": attempt_id, "attempt_ref": attempt_ref,
        "boundary": boundary, "active": active, "claim": claim,
        "workspace": workspace, "workspace_record": workspace_record,
        "workspace_file": workspace_file, "allowed_path": allowed_path,
        "target_path": root / allowed_path, "target_before": _path_bytes(root / allowed_path),
        "event": event, "marker_ref": marker_ref,
        "terminal_ref": lifecycle_ref(workflow, active, "terminal"),
    }


class RetainedMarkerRepairTests(unittest.TestCase):
    def test_cr020_host_repairs_writer_and_parent_without_consuming_claim(self):
        from check_knowledge_targets import canonical_digest
        from knowledge_recovery import retained_parent, retained_writer
        from test_runtime_state_publication import pointer_file

        ctx = _terminal_attempt_fixture(self)
        root, workflow, state_ref = ctx["root"], ctx["workflow"], ctx["state_ref"]
        parent = root / ctx["marker_ref"]
        self.assertTrue(parent.is_file())
        parent_bytes = parent.read_bytes()
        with patch.object(operations, "_release_markers", side_effect=OSError("retain marker")):
            with self.assertRaises(OSError):
                _native(root, workflow, ctx["attempt_id"], ctx["event"])
        self.assertEqual(parent.read_bytes(), parent_bytes)
        state = json.loads((root / state_ref).read_bytes())
        self.assertEqual(state["execution"]["project_knowledge"]["dispatch_claim"], ctx["claim"])

        folder = f".agents/orchestration/runtime/{workflow}-evidence/"
        writer_ref = folder + "core-delegated-writer-live.json"
        writer = {"contract": "knowledge-core-delegated-writer/v1", "workflow_id": workflow,
                  "attempt_id": ctx["attempt_id"], "parent_id": "terminal-child",
                  "child_id": "terminal-child.worker", "parent_tool_call_id": "nested-call",
                  "claim": ctx["claim"], "allowed_paths": [ctx["allowed_path"]],
                  "workspace": str(ctx["workspace"])}
        marker = pointer_file(root, writer_ref, writer)
        identity = canonical_digest({"attempt_id": ctx["attempt_id"], "child_id": writer["child_id"]})
        saved = pointer_file(root, folder + "core-writer-" + identity + ".json", writer)
        terminal_ref = folder + "core-writer-terminal-" + marker["sha256"] + ".json"
        terminal = {"contract": "knowledge-core-writer-terminal/v1", "workflow_id": workflow,
                    "marker": saved, "reservation": writer, "status": "aborted",
                    "handback": {"workspace": writer["workspace"], "reasons": [{"path": ctx["allowed_path"],
                                  "code": "aborted"}], "disposition": "rejected"}}
        terminal_ptr = pointer_file(root, terminal_ref, terminal)

        def submit(action, diagnostic, label):
            revision = digest_bytes((root / state_ref).read_bytes())
            return _submit(root, workflow, revision, f"{workflow}:cr020-{label}",
                           action, {"diagnostic": diagnostic})

        bad = pointer_file(root, folder + "cr020-mismatched.json", {"wrong": True})
        for action in ("recover-writer", "recover-parent"):
            before = json.loads((root / state_ref).read_bytes())
            before.pop("operation_head", None)
            with self.assertRaises(operations.OperationError):
                submit(action, bad, action + "-mismatch")
            after = json.loads((root / state_ref).read_bytes())
            after.pop("operation_head", None)
            self.assertEqual(after, before)
            self.assertEqual(parent.read_bytes(), parent_bytes)
            self.assertEqual((root / writer_ref).read_bytes(), canonical_bytes(writer))

        (root / terminal_ref).unlink()
        with self.assertRaises(operations.OperationError):
            submit("recover-writer", bad, "writer-missing-terminal")
        self.assertEqual((root / writer_ref).read_bytes(), canonical_bytes(writer))
        (root / terminal_ref).write_bytes(canonical_bytes(terminal))
        self.assertEqual(digest_bytes((root / terminal_ref).read_bytes()), terminal_ptr["sha256"])

        state = json.loads((root / state_ref).read_bytes())
        writer_diag = pointer_file(root, folder + "cr020-writer-diagnostic.json",
                                   retained_writer(root, state, {})["diagnostic"])
        recovered = submit("recover-writer", writer_diag, "writer")
        self.assertEqual(recovered["status"], "committed")
        self.assertEqual(recovered["result"]["outcome"], "writer_marker_recovered")
        self.assertFalse((root / writer_ref).exists())
        self.assertEqual(parent.read_bytes(), parent_bytes)
        state = json.loads((root / state_ref).read_bytes())
        self.assertEqual(state["execution"]["project_knowledge"]["dispatch_claim"], ctx["claim"])
        with self.assertRaises(operations.OperationError):
            submit("recover-parent", bad, "parent-mismatched-after-writer")
        self.assertEqual(parent.read_bytes(), parent_bytes)
        parent.unlink()
        with self.assertRaises(operations.OperationError):
            submit("recover-parent", bad, "parent-missing-marker")
        parent.write_bytes(parent_bytes)
        state = json.loads((root / state_ref).read_bytes())
        parent_diag = pointer_file(root, folder + "cr020-parent-diagnostic.json",
                                   retained_parent(root, state, {})["diagnostic"])
        recovered = submit("recover-parent", parent_diag, "parent")
        self.assertEqual(recovered["status"], "committed")
        self.assertEqual(recovered["result"]["outcome"], "parent_marker_recovered")
        self.assertFalse(parent.exists())
        state = json.loads((root / state_ref).read_bytes())
        self.assertEqual(state["execution"]["project_knowledge"]["dispatch_claim"], ctx["claim"])
        self.assertEqual(state["execution"]["project_knowledge"]["outstanding_boundary"], ctx["active"])


class TerminalSettlementCrashTests(unittest.TestCase):
    """CR-005 terminal-to-snapshot publication crash windows."""

    def test_crash_after_terminal_retention_before_freeze_rejects_only(self):
        from knowledge_lifecycle import inspect_lifecycle

        ctx = _terminal_attempt_fixture(self)
        root, workflow, host = ctx["root"], ctx["workflow"], ctx["host"]
        attempt_id, state_ref = ctx["attempt_id"], ctx["state_ref"]
        before = repository_snapshot(root, state_ref)
        with patch.object(operations.snapshot, "freeze",
                          side_effect=CrashInjected("after native terminal retention")):
            with self.assertRaises(CrashInjected):
                _native(root, workflow, attempt_id, ctx["event"])
        # The callback retained only immutable evidence; no state or Git ref changed.
        self.assertEqual(repository_snapshot(root, state_ref), before)
        terminal_raw = (root / ctx["terminal_ref"]).read_bytes()
        terminal_pin = {"ref": ctx["terminal_ref"], "sha256": digest_bytes(terminal_raw)}
        writer_state = json.loads(_writer_snapshot_state(root, attempt_id).read_text(encoding="utf-8"))
        self.assertEqual(writer_state["settlement"]["terminal"], terminal_pin)
        self.assertNotIn("snapshot", writer_state)
        chain = inspect_lifecycle(root, workflow, ctx["active"], ctx["boundary"], ctx["claim"])
        self.assertEqual(chain["terminal"], terminal_pin)

        lifecycle_before = _lifecycle_files(root, workflow)
        view, attempt = self._attempt(root, workflow, host, attempt_id)
        self.assertTrue(attempt["outstanding"])
        self.assertEqual(attempt["terminal"], terminal_pin)
        self.assertIsNone(attempt.get("snapshot"))
        self.assertEqual(attempt["settlement"], "snapshot_unavailable")
        expected_recovery = {
            "attempt_id": attempt_id,
            "oid": "terminal:" + terminal_pin["sha256"],
            "expected_old_oid": ctx["workspace_record"]["base_oid"],
            "decision": "reject",
        }
        self.assertEqual(attempt["recovery"], expected_recovery)
        self.assertIsNone(attempt.get("native_lifecycle"))
        self.assertIn("reconcile-snapshot", view["allowed_actions"])
        self.assertNotIn("interrupted", view["allowed_actions"])

        # Later writer edits must never become terminal work or create a snapshot.
        ctx["workspace_file"].write_bytes(b"later writer edit after terminal retention\n")
        view_after_edit, attempt_after_edit = self._attempt(root, workflow, host, attempt_id)
        self.assertEqual(attempt_after_edit["recovery"], expected_recovery)
        self.assertIsNone(attempt_after_edit.get("snapshot"))
        writer_state_after = json.loads(
            _writer_snapshot_state(root, attempt_id).read_text(encoding="utf-8"))
        self.assertNotIn("snapshot", writer_state_after)
        self.assertEqual(view_after_edit["revision"], view["revision"])

        from test_runtime_state_publication import business_state_fingerprint
        # Without an immutable snapshot only explicit rejection is allowed.
        before_refusal = repository_snapshot(root, state_ref)
        business_before_refusal = business_state_fingerprint(root, state_ref)
        snapshot_state_before = _writer_snapshot_state(root, attempt_id).read_bytes()
        marker_before = (root / ctx["marker_ref"]).read_bytes()
        with self.assertRaises(CheckError) as integrate_refused:
            _submit(
                root, workflow, view_after_edit["revision"],
                f"{workflow}:integrate-terminal-{uuid.uuid4().hex[:8]}", "reconcile-snapshot",
                {"attempt_id": attempt_id, "oid": expected_recovery["oid"],
                 "expected_old_oid": expected_recovery["expected_old_oid"],
                 "decision": "integrate"})
        self.assertEqual(integrate_refused.exception.code, "invalid_request")
        after_refusal = repository_snapshot(root, state_ref)
        self.assertEqual(business_state_fingerprint(root, state_ref), business_before_refusal)
        for key in ("refs", "index", "index_stage", "worktree"):
            self.assertEqual(after_refusal[key], before_refusal[key], key)
        self.assertEqual((root / ctx["marker_ref"]).read_bytes(), marker_before)
        self.assertEqual(_writer_snapshot_state(root, attempt_id).read_bytes(),
                         snapshot_state_before)
        self.assertEqual(_lifecycle_files(root, workflow), lifecycle_before)

        before_recovery = repository_snapshot(root, state_ref)
        reject_view, _ = self._attempt(root, workflow, host, attempt_id)
        response = _submit(
            root, workflow, reject_view["revision"],
            f"{workflow}:reject-terminal-{uuid.uuid4().hex[:8]}",
            "reconcile-snapshot", dict(expected_recovery))
        self.assertEqual(response["status"], "committed")
        result = response["result"]
        self.assertEqual(result["disposition"], "rejected")
        self.assertEqual(result["attempt_id"], attempt_id)
        self.assertIsNone(result["oid"])
        self.assertEqual(result["reason"], "snapshot_unavailable")
        self.assertEqual(result["terminal"], terminal_pin)
        self.assertFalse(result["delivered"])
        # Non-delivery rejection never advances target refs, index or worktree.
        after_recovery = repository_snapshot(root, state_ref)
        for key in ("refs", "index", "index_stage", "worktree"):
            self.assertEqual(after_recovery[key], before_recovery[key], key)
        self.assertEqual(_path_bytes(ctx["target_path"]), ctx["target_before"])
        self.assertEqual(ctx["workspace_file"].read_bytes(),
                         b"later writer edit after terminal retention\n")
        # Recovery did not invent a callback or touch the retained lifecycle.
        self.assertEqual(_lifecycle_files(root, workflow), lifecycle_before)
        self.assertEqual((root / ctx["terminal_ref"]).read_bytes(), terminal_raw)
        saved = json.loads((root / state_ref).read_text(encoding="utf-8"))
        saved_attempt = json.loads(
            (root / saved["execution"]["project_knowledge"]["attempts"][attempt_id]["ref"]
             ).read_text(encoding="utf-8"))
        self.assertEqual(saved_attempt["status"], "rejected")
        self.assertIsNone(saved_attempt.get("snapshot"))
        self.assertEqual(saved_attempt["native_lifecycle"]["terminal"], terminal_pin)
        self.assertEqual(saved_attempt["late_events"], [])
        self.assertNotIn("snapshot", json.loads(
            _writer_snapshot_state(root, attempt_id).read_text(encoding="utf-8")))
        with self.assertRaises(CheckError) as retired:
            snapshot.freeze(root, ctx["workspace_record"])
        self.assertEqual(retired.exception.code, "workspace_retired")

    def test_crash_after_snapshot_persistence_before_attempt_cas_reuses_pinned_oid(self):
        from test_runtime_state_publication import business_state_fingerprint

        ctx = _terminal_attempt_fixture(self)
        root, workflow, host = ctx["root"], ctx["workflow"], ctx["host"]
        attempt_id, state_ref = ctx["attempt_id"], ctx["state_ref"]
        before = repository_snapshot(root, state_ref)
        with patch.object(operations, "_commit",
                          side_effect=CrashInjected("before attempt settlement CAS")):
            with self.assertRaises(CrashInjected):
                _native(root, workflow, attempt_id, ctx["event"])
        after_crash = repository_snapshot(root, state_ref)
        # The snapshot persisted and pinned its own attempt branch, but the
        # runtime attempt and target branch did not advance.
        self.assertEqual(after_crash["state"], before["state"])
        self.assertEqual(after_crash["index"], before["index"])
        self.assertEqual(after_crash["index_stage"], before["index_stage"])
        self.assertEqual(after_crash["worktree"], before["worktree"])
        writer_state = json.loads(_writer_snapshot_state(root, attempt_id).read_text(encoding="utf-8"))
        frozen = writer_state["snapshot"]
        self.assertTrue(writer_state.get("pinned"))
        self.assertEqual(frozen["base_oid"], ctx["workspace_record"]["base_oid"])
        self.assertEqual(frozen["attempt_id"], attempt_id)
        self.assertEqual(_git(root, "rev-parse", frozen["branch_ref"]), frozen["oid"])
        self.assertEqual(_git(root, "rev-parse", frozen["target_ref"]), frozen["base_oid"])
        terminal_raw = (root / ctx["terminal_ref"]).read_bytes()
        terminal_pin = {"ref": ctx["terminal_ref"], "sha256": digest_bytes(terminal_raw)}
        self.assertEqual(writer_state["settlement"]["terminal"], terminal_pin)
        lifecycle_before = _lifecycle_files(root, workflow)

        view, attempt = self._attempt(root, workflow, host, attempt_id)
        self.assertTrue(attempt["outstanding"])
        self.assertEqual(attempt["terminal"], terminal_pin)
        self.assertEqual(attempt["snapshot"], frozen)
        self.assertEqual(attempt["settlement"], "snapshot_retained")
        self.assertNotIn("recovery", attempt)
        self.assertIn("reconcile-snapshot", view["allowed_actions"])
        self.assertNotIn("interrupted", view["allowed_actions"])

        # Interruption is not a substitute for a terminal execution settlement.
        before_interrupt = repository_snapshot(root, state_ref)
        business_before = business_state_fingerprint(root, state_ref)
        with self.assertRaises(operations.OperationError) as not_interruptible:
            _submit(
                root, workflow, view["revision"],
                f"{workflow}:interrupt-terminal-{uuid.uuid4().hex[:8]}",
                "interrupted", {"attempt_id": attempt_id, "consent": None})
        self.assertEqual(not_interruptible.exception.code, "attempt_not_interruptible")
        after_refusal = repository_snapshot(root, state_ref)
        for key in ("refs", "index", "index_stage", "worktree"):
            self.assertEqual(after_refusal[key], before_interrupt[key], key)
        self.assertEqual(_lifecycle_files(root, workflow), lifecycle_before)
        self.assertEqual(business_state_fingerprint(root, state_ref), business_before)
        refused_view = operations.inspect(root, workflow, host=host)
        with self.assertRaises(operations.OperationError) as refused_submit:
            _submit(
                root, workflow, refused_view["revision"],
                f"{workflow}:interrupt-terminal-retry-{uuid.uuid4().hex[:8]}",
                "interrupted", {"attempt_id": attempt_id, "consent": None})
        self.assertEqual(refused_submit.exception.code, "attempt_not_interruptible")
        self.assertEqual(business_state_fingerprint(root, state_ref), business_before)
        after_refusal = repository_snapshot(root, state_ref)
        for key in ("refs", "index", "index_stage", "worktree"):
            self.assertEqual(after_refusal[key], before_interrupt[key], key)

        # Later workspace edits (even a new writer commit) cannot replace the pinned OID.
        ctx["workspace_file"].write_bytes(b"later edit after snapshot persistence\n")
        _git(ctx["workspace"], "add", ctx["allowed_path"])
        _git(ctx["workspace"], "commit", "-qm", "later writer edit")
        self.assertNotEqual(_git(ctx["workspace"], "rev-parse", "HEAD"), frozen["oid"])
        view_now, attempt_now = self._attempt(root, workflow, host, attempt_id)
        self.assertEqual(attempt_now["snapshot"], frozen)
        payload = {"attempt_id": attempt_id, "oid": frozen["oid"],
                   "expected_old_oid": frozen["base_oid"], "decision": "integrate"}
        response = _submit(
            root, workflow, view_now["revision"],
            f"{workflow}:recover-pinned-{uuid.uuid4().hex[:8]}",
            "reconcile-snapshot", payload)
        self.assertEqual(response["status"], "committed")
        result = response["result"]
        self.assertEqual(result["disposition"], "integrated")
        self.assertEqual(result["oid"], frozen["oid"])
        self.assertEqual(result["base_oid"], frozen["base_oid"])
        self.assertEqual(_git(root, "rev-parse", frozen["target_ref"]), frozen["oid"])
        self.assertEqual(ctx["target_path"].read_bytes(), b"terminal implementation\n")
        self.assertEqual(_git_code(root, "diff", "--cached", "--quiet", frozen["oid"],
                                   "--", ctx["allowed_path"]), 0)
        # No callback was invented during recovery; original terminal evidence is intact.
        self.assertEqual(_lifecycle_files(root, workflow), lifecycle_before)
        self.assertEqual((root / ctx["terminal_ref"]).read_bytes(), terminal_raw)
        saved = json.loads((root / state_ref).read_text(encoding="utf-8"))
        saved_attempt = json.loads(
            (root / saved["execution"]["project_knowledge"]["attempts"][attempt_id]["ref"]
             ).read_text(encoding="utf-8"))
        self.assertEqual(saved_attempt["status"], "integrated")
        self.assertEqual(saved_attempt["snapshot"], frozen)
        self.assertEqual(saved_attempt["native_lifecycle"]["terminal"], terminal_pin)
        self.assertEqual(saved_attempt["late_events"], [])
        with self.assertRaises(CheckError) as retired:
            snapshot.freeze(root, ctx["workspace_record"])
        self.assertEqual(retired.exception.code, "workspace_retired")

    def _attempt(self, root, workflow, host, attempt_id):
        view = operations.inspect(root, workflow, host=host)
        attempt = next(item for item in view["attempts"] if item["attempt_id"] == attempt_id)
        return view, attempt


if __name__ == "__main__":
    unittest.main()
