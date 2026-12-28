"""Deterministic crash-recovery and publication-boundary tests.

No production code or installed-host state is shared with these fixtures. Every
scenario runs against an isolated temporary Git checkout and injects the fault
at the exact call boundary named by the scenario.
"""
from __future__ import annotations

import contextlib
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
        artifacts, [plan_paths[0]]))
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
        self.assertEqual(view["allowed_actions"], ["cancel", "ordinary-publish"])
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
        from knowledge_transition import build_decision

        fx = _plan_review_fixture(self)
        root, workflow, host = fx["root"], fx["workflow"], fx["host"]
        candidate, operation_id, _, request = self._crash_after_ref_transaction(fx)
        pending = operations.operation(root, operation_id, host=host)
        intent = pending["result"]["plan_publication"]
        view = operations.inspect(root, workflow, host=host)

        # Unrelated action/payload while the plan publication is pending: a legal,
        # non-cancel plan revision with its own genuine decision.
        review_state = json.loads((root / fx["state_ref"]).read_bytes())
        revise = fx["pointer_file"](
            root, fx["folder"] + "revise-decision.json",
            build_decision(root, review_state, "changes_requested", "QUICK_PLANNING",
                           {"rationale": "fixture user requested quick plan changes",
                            "evidence": [fx["checked"]]}))
        before = repository_snapshot(root, fx["state_ref"])
        with self.assertRaises(operations.OperationError) as unrelated:
            _submit(
                root, workflow, view["revision"], f"{workflow}:unrelated-{uuid.uuid4().hex[:8]}",
                "transition-publish",
                {"event": "changes_requested", "target": "QUICK_PLANNING",
                 "decision": revise})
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
        self.assertEqual(still["allowed_actions"], ["cancel", "ordinary-publish"])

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
        self.assertEqual(current["allowed_actions"], ["cancel", "ordinary-publish"])
        state_now = json.loads(after["state"].decode("utf-8"))
        self.assertNotEqual(state_now["approval"].get("status"), "approved")
        record = json.loads((root / state_now["operation_head"]["ref"]).read_bytes())
        self.assertEqual(record["request"]["operation_id"], operation_id)
        self.assertEqual(record["status"], "pending")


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


class TerminalSettlementCrashTests(unittest.TestCase):
    """CR-005 terminal-to-snapshot publication crash windows."""

    def test_s3_terminal_crash_keeps_return(self):
        with self.subTest(role="implementer"):
            self._implementer_return_survives()
        for window in ("after_cas", "before_cas"):
            with self.subTest(role="code_reviewer", window=window):
                self._reviewer_return_survives(window)

    def _implementer_return_survives(self):
        from test_knowledge_recovery import SessionlessIntegratedDebtTests as Returns
        from test_runtime_state_publication import business_state_fingerprint, pointer_file

        ctx = _terminal_attempt_fixture(self)
        root, workflow, state_ref = ctx["root"], ctx["workflow"], ctx["state_ref"]
        attempt_id = ctx["attempt_id"]
        marker = root / ctx["marker_ref"]
        live = marker.read_bytes()
        _native(root, workflow, attempt_id, ctx["event"])
        self.assertFalse(marker.exists(), "fixture precondition: the terminal released the marker")
        marker.write_bytes(live)  # died after the terminal CAS, before the release

        view, attempt = self._attempt(root, workflow, ctx["host"], attempt_id)
        self.assertIn("reconcile-snapshot", view["allowed_actions"])
        payload = {"attempt_id": attempt_id, "oid": attempt["snapshot"]["oid"],
                   "expected_old_oid": attempt["snapshot"]["base_oid"], "decision": "integrate"}

        def refused(label):
            def observed():
                snap = repository_snapshot(root, state_ref)
                return (business_state_fingerprint(root, state_ref), marker.read_bytes(),
                        {key: snap[key] for key in ("refs", "index", "index_stage", "worktree")})

            before = observed()
            with self.assertRaises(CheckError):
                _submit(root, workflow, _b_revision(ctx), f"{workflow}:s3-{label}",
                        "reconcile-snapshot", payload)
            self.assertEqual(observed(), before, label)

        writer_ref = f".agents/orchestration/runtime/{workflow}-evidence/core-delegated-writer-live.json"
        pointer_file(root, writer_ref, {
            "contract": "knowledge-core-delegated-writer/v1", "workflow_id": workflow,
            "attempt_id": attempt_id, "parent_id": "terminal-child", "child_id": "terminal-child.worker",
            "parent_tool_call_id": "nested-call", "claim": ctx["claim"],
            "allowed_paths": [ctx["allowed_path"]], "workspace": str(ctx["workspace"])})
        refused("live-delegate")
        (root / writer_ref).unlink()
        marker.write_bytes(canonical_bytes({**json.loads(live), "foreign": True}))
        refused("foreign-marker")
        marker.write_bytes(live)

        try:
            response = _submit(root, workflow, _b_revision(ctx), f"{workflow}:s3-reconcile",
                               "reconcile-snapshot", payload)
        except CheckError as error:
            self.fail(f"the retained own marker blocks reconcile: {error.code}: {error}")
        self.assertEqual(response["result"]["disposition"], "integrated")
        self.assertFalse(marker.exists())
        request = Returns.return_request(self, {**ctx, "changed_path": ctx["allowed_path"]})
        self._finalize_exactly_once(ctx, ctx["host"], attempt_id, ctx["boundary"]["dispatch_id"],
                                    f"{workflow}:s3-finalize", request)

    def _business_snapshot(self, root, state_ref):
        """Everything a refusal must keep; only its own operation receipt may move."""
        snap = repository_snapshot(root, state_ref)
        state = json.loads(snap.pop("state"))
        state.pop("operation_head", None)
        return state, snap

    def _finalize_exactly_once(self, ctx, host, attempt_id, dispatch_id, operation_id, request):
        root, state_ref = ctx["root"], ctx["state_ref"]
        workflow = operation_id.partition(":")[0]
        revision = _b_revision(ctx)
        response = _submit(root, workflow, revision, operation_id, "finalize-return", request)
        self.assertEqual(response["status"], "committed")
        self.assertEqual(self._attempt(root, workflow, host, attempt_id)[1]["delivery"], "accepted")

        committed = repository_snapshot(root, state_ref)
        self.assertEqual(
            _submit(root, workflow, revision, operation_id, "finalize-return", request), response)
        self.assertEqual(repository_snapshot(root, state_ref), committed, "replay")

        before = self._business_snapshot(root, state_ref)
        with self.assertRaises(CheckError) as again:
            _submit(root, workflow, _b_revision(ctx), f"{operation_id}-again", "finalize-return", request)
        self.assertEqual(again.exception.code, "core_boundary_invalid", str(again.exception))
        self.assertEqual(self._business_snapshot(root, state_ref), before, "second finalize")

        knowledge = before[0]["execution"]["project_knowledge"]
        self.assertEqual(
            [entry["outcome"] for boundary, entry in operations.core.closed(root, workflow, knowledge)
             if boundary["dispatch_id"] == dispatch_id], ["accepted"])

    def _reviewer_return_survives(self, window):
        from test_check_result_contract import GATE, build_evidence, build_result
        from test_runtime_state_publication import (
            OperationsHost, armed_operations_fixture, claim_open_attempt, pointer_file)

        root, workflow, state_ref = armed_operations_fixture(self, "armed_code_review")
        host = OperationsHost(root)
        opened = claim_open_attempt(self, operations, root, workflow, state_ref, host=host)
        attempt_id, boundary = opened["attempt_id"], opened["boundary"]
        ctx = {"root": root, "state_ref": state_ref}
        sessions = tempfile.TemporaryDirectory()
        self.addCleanup(sessions.cleanup)
        session = Path(sessions.name) / "reviewer.jsonl"
        session.write_text("{}\n", encoding="utf-8")
        event = {"tool_call_id": "review-call", "index": 0, "role": boundary["role"]}
        child = {**event, "child_id": "review-child", "session_file": str(session.resolve())}
        _native(root, workflow, attempt_id, {**event, "status": "admitted"},
                reservation=opened["reservation"])
        _native(root, workflow, attempt_id, {**child, "status": "started"})
        folder = f".agents/orchestration/runtime/{workflow}-evidence/"
        marker = root / (folder + "core-parent-live.json")
        self.assertTrue(marker.is_file(), "fixture precondition: the reviewer holds the parent slot")
        commit = operations._commit

        def die(*args, **kwargs):
            if window == "after_cas":
                commit(*args, **kwargs)
            raise CrashInjected(window)

        def review_cycle():
            return json.loads((root / state_ref).read_text(encoding="utf-8"))["execution"]["review_cycle"]

        cycle_before = review_cycle()
        with patch.object(operations, "_commit", die), self.assertRaises(CrashInjected):
            _native(root, workflow, attempt_id, {**child, "status": "completed"})

        dispatch = json.loads((root / boundary["dispatch"]["ref"]).read_text(encoding="utf-8"))
        payload = build_result(
            root, workflow_id=workflow, dispatch_id=boundary["dispatch_id"], agent="code_reviewer",
            executor_agent="code_reviewer", variant="reviewer.review", current_state="CODE_REVIEW",
            proposed_event="review_accepted", changed_paths=[])
        preflight = payload["context_preflight"]
        preflight["role_instruction"] = ".agents/agent_instructions/code_reviewer.md"
        config = dispatch.get("agent_config") or {}
        if config:
            preflight.update(runtime=config.get("runtime", preflight["runtime"]),
                             resolved_model=config.get("model", preflight["resolved_model"]),
                             repository_root=config.get("repository_root", preflight["repository_root"]))
        payload["result"] = {"review_summary": {"assessment": "no blocking findings"},
                             "review_findings": [], "documentation_comment_findings": []}
        report = pointer_file(root, folder + "s3-review-report.json", payload["result"])
        candidate = json.loads((root / state_ref).read_text(encoding="utf-8"))
        candidate["artifacts"]["review_report"] = report["ref"]
        _submit(root, workflow, _b_revision(ctx), f"{workflow}:s3-review-artifact", "ordinary-publish",
                {"candidate": pointer_file(root, folder + "s3-review-candidate.json", candidate)})
        request = {
            "boundary": opened["payload"]["boundary"], "review_report": report,
            "return": pointer_file(root, folder + "s3-review-return.json", payload),
            "ordinary_evidence": pointer_file(root, folder + "s3-review-ordinary.json", build_evidence(
                dispatch_id=boundary["dispatch_id"], method="tool_history", baseline_ref=None,
                mutation_observed=False, actual_changed_paths=[], gate_paths_read=[GATE]))}
        if window == "before_cas":
            before = self._business_snapshot(root, state_ref)
            with self.assertRaises(CheckError) as refused:
                _submit(root, workflow, _b_revision(ctx), f"{workflow}:s3-review-early",
                        "finalize-return", request)
            self.assertEqual(refused.exception.code, "slot_busy")
            self.assertEqual(self._business_snapshot(root, state_ref), before, "finalize while open")

            from knowledge_lifecycle import lifecycle_ref
            terminal = root / lifecycle_ref(workflow, opened["payload"]["boundary"], "terminal")
            token = "terminal:" + digest_bytes(terminal.read_bytes())
            response = _submit(root, workflow, _b_revision(ctx), f"{workflow}:s3-review-reconcile",
                               "reconcile-snapshot", {"attempt_id": attempt_id, "oid": token,
                                                      "expected_old_oid": token, "decision": "integrate"})
            self.assertEqual(response["result"]["disposition"], "no_delta")
        self.assertFalse(marker.exists(), "the marker does not outlive the reviewer's integrated attempt")
        self._finalize_exactly_once(ctx, host, attempt_id, boundary["dispatch_id"],
                                    f"{workflow}:s3-review-finalize", request)
        self.assertEqual(review_cycle(), cycle_before + 1)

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
        self.assertNotIn("snapshot", json.loads(
            _writer_snapshot_state(root, attempt_id).read_text(encoding="utf-8")))
        with self.assertRaises(CheckError) as retired:
            snapshot.freeze(root, ctx["workspace_record"])
        self.assertEqual(retired.exception.code, "workspace_retired")

    def test_crash_after_snapshot_persistence_before_attempt_cas_reuses_pinned_oid(self):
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
        with self.assertRaises(CheckError) as retired:
            snapshot.freeze(root, ctx["workspace_record"])
        self.assertEqual(retired.exception.code, "workspace_retired")

    def _attempt(self, root, workflow, host, attempt_id):
        view = operations.inspect(root, workflow, host=host)
        attempt = next(item for item in view["attempts"] if item["attempt_id"] == attempt_id)
        return view, attempt


# --- Pinned Phase 2 B surface for VP-010 (design 6.1-6.6). Adjust the action name and payload here only. ---
def _b_decision(root, workflow, text):
    """user_decision_ref: an immutable put-evidence pointer quoting the user's decision."""
    return _host_request(root, "put-evidence", {
        "workflow_id": workflow, "name_hint": "p2-v010-user-decision.md",
        "content_text": f"User decision: {text}\n"})["result"]


def _b_cancel_payload(ctx):
    return {"user_decision_ref": _b_decision(
        ctx["root"], ctx["workflow"], "cancel this workflow, no delivery")}


def _b_revision(ctx):
    return digest_bytes((ctx["root"] / ctx["state_ref"]).read_bytes())


def _b_cancel(case, ctx, name, *, revision=None):
    """Host `cancel(user_decision_ref)`; a host that does not know the action is Phase 2 missing."""
    revision = revision or _b_revision(ctx)
    try:
        return _submit(ctx["root"], ctx["workflow"], revision,
                       f"{ctx['workflow']}:p2-v010-{name}", "cancel", _b_cancel_payload(ctx))
    except (operations.OperationError, CheckError) as error:
        case.fail(f"Phase 2 behavior missing: 'cancel' refused with "
                  f"{getattr(error, 'code', None)}: {error}")


def _b_cancel_refused(case, ctx, name, revision):
    before = repository_snapshot(ctx["root"], ctx["state_ref"])
    with case.assertRaises((operations.OperationError, CheckError)) as caught:
        _submit(ctx["root"], ctx["workflow"], revision, f"{ctx['workflow']}:p2-v010-{name}",
                "cancel", _b_cancel_payload(ctx))
    if "supported action" in str(caught.exception):
        case.fail(f"Phase 2 behavior missing: 'cancel' is not a host action: {caught.exception}")
    case.assertEqual(repository_snapshot(ctx["root"], ctx["state_ref"]), before,
                     f"{name}: a refused cancel must not mutate state, Git or the worktree")


def _b_state(ctx):
    return json.loads((ctx["root"] / ctx["state_ref"]).read_bytes())


def _b_attempt_record(ctx, attempt_id):
    knowledge = _b_state(ctx)["execution"]["project_knowledge"]
    return json.loads((ctx["root"] / knowledge["attempts"][attempt_id]["ref"]).read_text(encoding="utf-8"))


def _b_delivery_refs(root, state_ref):
    """Exact refs, index and worktree bytes; cancel may change none of them."""
    snap = repository_snapshot(root, state_ref)
    return {key: value for key, value in snap.items() if key != "state"}


S3_LISTS = ("open_attempts", "unterminated_children", "pending_publications", "unreadable")


def _s3_outcome(case, response):
    """The S3 cancel result shape (implementation plan, section A)."""
    case.assertEqual(response["status"], "committed")
    outcome = response["result"]
    case.assertEqual((outcome.get("outcome"), outcome.get("delivered")), ("cancelled", False))
    case.assertIn("cancel", outcome)
    for key in S3_LISTS:
        case.assertIsInstance(outcome.get(key), list, f"cancel result must always carry '{key}'")
    return outcome


def _s3_child_rows(outcome):
    return sorted(((row["attempt_id"], row["child_id"], row["tool_call_id"])
                   for row in outcome["unterminated_children"]), key=str)


@contextlib.contextmanager
def _state_replacements(ctx):
    """Every replacement of the state file, the one way a state write lands, byte-identical or not."""
    target = (ctx["root"] / ctx["state_ref"]).resolve()
    seen, replace = [], os.replace

    def spy(source, destination, *args, **kwargs):
        if Path(destination).resolve() == target:
            seen.append(destination)
        return replace(source, destination, *args, **kwargs)

    with patch("os.replace", spy):
        yield seen


def _s3_assert_recorded_once(case, ctx, response, revision, payload, git):
    """Lookup and replay return the recorded result without a second write or any Git change."""
    root, operation_id = ctx["root"], response["operation_id"]
    recorded = (root / ctx["state_ref"]).read_bytes()
    with _state_replacements(ctx) as writes:
        looked = operations.operation(root, operation_id, host=ctx["host"])
        case.assertEqual((looked["status"], looked["result"]), ("committed", response["result"]))
        replay = _submit(root, ctx["workflow"], revision, operation_id, "cancel", payload)
        case.assertEqual(replay, looked)
        view = operations.inspect(root, ctx["workflow"], host=ctx["host"])
        case.assertEqual((view["phase"], view["allowed_actions"]), ("CANCELLED", []))
    case.assertEqual(writes, [], "no second write")
    case.assertEqual((root / ctx["state_ref"]).read_bytes(), recorded, "no second write")
    case.assertEqual(_b_delivery_refs(root, ctx["state_ref"]), git)


def _s3_break_history(ctx):
    state = _b_state(ctx)
    state["history"][0]["event"] = "bogus_event"
    (ctx["root"] / ctx["state_ref"]).write_bytes(canonical_bytes(state))


def _s3_base_checkout(case):
    """One committed checkout holding the live models; copied once per matrix row."""
    temporary = tempfile.TemporaryDirectory(prefix="s3-base-", ignore_cleanup_errors=True)
    case.addCleanup(temporary.cleanup)
    root = Path(temporary.name).resolve()
    shutil.copytree(TESTS.parent / "orchestration", root / ".agents/orchestration",
                    ignore=shutil.ignore_patterns("runtime"))
    (root / ".agents/project-knowledge.json").write_text('{"mode":"disabled"}', encoding="utf-8")
    _git(root, "init", "-q")
    (root / ".git/info/exclude").write_text(".agents/orchestration/runtime/\n", encoding="utf-8")
    for key, value in (("user.name", "Fixture"), ("user.email", "fixture@example.invalid"),
                       ("commit.gpgsign", "false"), ("core.autocrlf", "false")):
        _git(root, "config", key, value)
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "base")
    return root


def _s3_path_to(initial, edges, target):
    """Shortest real transition chain from the template state to `target`."""
    paths = {initial: []}
    queue = [initial]
    for source in queue:
        for edge in edges:
            if edge[0] == source and edge[3] not in paths:
                paths[edge[3]] = paths[source] + [edge]
                queue.append(edge[3])
    return paths[target]


class SessionlessCancelRaceTests(unittest.TestCase):
    """Phase 2 PRE (VP-010, REQ-006): user cancel reaches CANCELLED from every nonterminal control state
    without delivery; cancel and admission/terminal/callback race in one order; late callbacks are evidence
    only; pending Git effects are settled by marker proof and never re-run or auto-approved."""

    def _claimed(self):
        from test_runtime_state_publication import (
            OperationsHost, armed_operations_fixture, claim_open_attempt)
        root, workflow, state_ref = armed_operations_fixture(self)
        host = OperationsHost(root)
        opened = claim_open_attempt(self, operations, root, workflow, state_ref, host=host)
        ctx = {"root": root, "workflow": workflow, "state_ref": state_ref, "host": host,
               "attempt_id": opened["attempt_id"], "boundary": opened["boundary"],
               "reservation": opened["reservation"], "claim": opened["payload"]["claim"]}
        ctx["marker"] = root / (f".agents/orchestration/runtime/{workflow}-evidence/"
                                "core-parent-live.json")
        return ctx

    def _session(self, name):
        sessions = tempfile.TemporaryDirectory()
        self.addCleanup(sessions.cleanup)
        path = Path(sessions.name) / name
        path.write_text("{}\n", encoding="utf-8")
        return str(path.resolve())

    def _assert_cancelled_without_delivery(self, ctx, result, delivery_before):
        outcome = _s3_outcome(self, result)
        self.assertEqual(_b_state(ctx)["current_state"], "CANCELLED")
        self.assertEqual(_b_delivery_refs(ctx["root"], ctx["state_ref"]), delivery_before,
                         "cancel must not integrate, move a ref or touch the index or worktree")
        return outcome

    def test_s3_cancel_every_nonterminal(self):
        from knowledge_projection import configured_slot_attempts, envelope
        from knowledge_transition import model
        from test_runtime_state_publication import OperationsHost
        from validate_runtime_state import parse_state_model

        base = _s3_base_checkout(self)
        models = sorted((base / ".agents/orchestration").glob("wf_*/state-model.md"))
        self.assertEqual(len(models), 4, models)
        row_number = 0
        for path in models:
            name, states, template = parse_state_model(path)
            _, edges = model(base, name)
            for phase in states:
                if phase in ("COMPLETED", "CANCELLED", "DEFERRED"):
                    continue
                row_number += 1
                with self.subTest(workflow=name, state=phase):
                    temporary = tempfile.TemporaryDirectory(prefix="s3-row-", ignore_cleanup_errors=True)
                    self.addCleanup(temporary.cleanup)
                    root = Path(temporary.name).resolve()
                    shutil.copytree(base, root, dirs_exist_ok=True)
                    workflow = f"s3-row-{row_number}"
                    state = json.loads(json.dumps(template))
                    previous = None
                    for sequence, (source, event, guard, target) in enumerate(
                            _s3_path_to(state["current_state"], edges, phase), 1):
                        state["history"].append({"sequence": sequence, "from_state": source, "event": event,
                                                 "guard": guard, "to_state": target,
                                                 "at": "2026-12-26T00:00:00+00:00"})
                        previous = source
                    state.update(workflow_id=workflow, current_state=phase, previous_state=previous,
                                 active_agent=states[phase][0],
                                 status="blocked" if phase == "BLOCKED" else "running")
                    state["approval"]["required"] = states[phase][1]
                    state["metadata"]["updated_at"] = "2026-12-26T00:00:00+00:00"
                    # Delivery rows are pre-bootstrap: the envelope create-workflow pins, no policy.
                    knowledge = state["execution"].get("project_knowledge")
                    if isinstance(knowledge, dict):
                        knowledge.update(envelope(configured_slot_attempts(root)))
                    ctx = {"root": root, "workflow": workflow, "host": OperationsHost(root),
                           "state_ref": f".agents/orchestration/runtime/{workflow}.json"}
                    (root / ctx["state_ref"]).parent.mkdir(parents=True, exist_ok=True)
                    (root / ctx["state_ref"]).write_bytes(canonical_bytes(state))
                    git = _b_delivery_refs(root, ctx["state_ref"])
                    _b_cancel_refused(self, ctx, "stale", "0" * 64)
                    revision = _b_revision(ctx)
                    result = _b_cancel(self, ctx, "every", revision=revision)
                    outcome = self._assert_cancelled_without_delivery(ctx, result, git)
                    self.assertEqual({key: outcome[key] for key in S3_LISTS},
                                     {key: [] for key in S3_LISTS})
                    _s3_assert_recorded_once(self, ctx, result, revision, _b_cancel_payload(ctx), git)

    def test_s3_cancel_reports_partial_state(self):
        with self.subTest(mix="live children, mismatched claims, lost evidence, broken history"):
            self._s3_live_mix()
        with self.subTest(mix="known terminal, pending Git publication, broken history"):
            self._s3_pending_mix()

    def _s3_live_mix(self):
        from test_runtime_state_publication import claim_payload_for_state, pointer_file

        ctx = _terminal_attempt_fixture(self)
        root, workflow, attempt_id = ctx["root"], ctx["workflow"], ctx["attempt_id"]
        folder = f".agents/orchestration/runtime/{workflow}-evidence/"
        delegate = {"workflow_id": workflow, "attempt_id": attempt_id, "parent_id": "terminal-child",
                    "allowed_paths": [ctx["allowed_path"]]}
        done = {**delegate, "child_id": "terminal-child.a", "parent_tool_call_id": "nested-a"}
        # A reservation is refused over parent edits, so the parent writes its bytes afterwards.
        parent_bytes = ctx["workspace_file"].read_bytes()
        ctx["workspace_file"].unlink()
        _delegated(root, {**done, "status": "reserve"})
        _delegated(root, {**done, "status": "completed"})
        _delegated(root, {**delegate, "child_id": "terminal-child.b",
                          "parent_tool_call_id": "nested-b", "status": "reserve"})
        ctx["workspace_file"].write_bytes(parent_bytes)
        state = _b_state(ctx)
        k = state["execution"]["project_knowledge"]
        record = _b_attempt_record(ctx, attempt_id)
        mismatched = {}
        for tag in ("b", "c"):
            other = tag * 64
            boundary = pointer_file(root, folder + f"s3-boundary-{tag}.json",
                                    {**ctx["boundary"], "attempt_id": other, "dispatch_id": "s3-" + tag})
            claim = pointer_file(root, folder + f"s3-claim-{tag}.json", {"dispatch_id": "someone-else"})
            mismatched[other] = (str(root / ("s3-workspace-" + tag)), [f"s3/{tag}.py"])
            k["attempts"][other] = pointer_file(root, folder + f"s3-attempt-{tag}.json", {
                **record, "attempt_id": other, "dispatch_id": "s3-" + tag, "boundary": boundary,
                "claim": claim, "workspace": mismatched[other][0], "allowed_paths": mismatched[other][1]})
        lost = folder + "s3-attempt-lost.json"
        k["attempts"]["d" * 64] = {"ref": lost, "sha256": "0" * 64}
        (root / ctx["state_ref"]).write_bytes(canonical_bytes(state))
        _s3_break_history(ctx)

        git = _b_delivery_refs(root, ctx["state_ref"])
        markers = {path: path.read_bytes() for path in (root / folder).glob("core-*-live.json")}
        self.assertEqual(len(markers), 2, "precondition: parent and delegated markers are live")
        workspace_bytes = ctx["workspace_file"].read_bytes()
        payload = _b_cancel_payload(ctx)
        revision = _b_revision(ctx)
        operation_id = f"{workflow}:s3-partial"
        real_replace = operations.replace_locked

        def lose_acknowledgement(*args):
            real_replace(*args)
            raise CrashInjected("after the cancel CAS")

        with patch.object(operations, "replace_locked", lose_acknowledgement):
            try:
                _submit(root, workflow, revision, operation_id, "cancel", payload)
            except CrashInjected:
                pass
            except (operations.OperationError, CheckError) as error:
                self.fail(f"cancel refused over damaged records: {getattr(error, 'code', None)}: {error}")
            else:
                self.fail("precondition: the acknowledgement must be lost after the CAS")
        response = operations.operation(root, operation_id, host=ctx["host"])
        outcome = self._assert_cancelled_without_delivery(ctx, response, git)
        opened = {row["attempt_id"]: row for row in outcome["open_attempts"]}
        self.assertEqual((opened[attempt_id]["workspace"], opened[attempt_id]["allowed_paths"]),
                         (record["workspace"], record["allowed_paths"]))
        for other, (workspace, paths) in mismatched.items():
            self.assertEqual((opened[other]["workspace"], opened[other]["allowed_paths"]), (workspace, paths))
        children = {row["child_id"]: row for row in outcome["unterminated_children"]}
        self.assertEqual(sorted(children), ["terminal-child", "terminal-child.b"])
        self.assertEqual(len(outcome["unterminated_children"]), 2)
        self.assertEqual((children["terminal-child"]["attempt_id"], children["terminal-child"]["tool_call_id"]),
                         (attempt_id, "terminal-call"))
        self.assertEqual(children["terminal-child.b"]["attempt_id"], attempt_id)
        self.assertEqual(outcome["pending_publications"], [])
        self.assertIn(lost, json.dumps(outcome["unreadable"]))
        _s3_assert_recorded_once(self, ctx, response, revision, payload, git)
        self.assertEqual({path: path.read_bytes() for path in markers}, markers, "cancel cleans nothing")
        self.assertEqual(ctx["workspace_file"].read_bytes(), workspace_bytes)
        # The damaged records left behind authorize nothing else.
        claim_payload, _ = claim_payload_for_state(root, workflow, ctx["state_ref"])
        recorded = (root / ctx["state_ref"]).read_bytes()
        with self.assertRaises((operations.OperationError, CheckError)):
            _submit(root, workflow, _b_revision(ctx), f"{workflow}:s3-reclaim", "claim", claim_payload)
        self.assertEqual((root / ctx["state_ref"]).read_bytes(), recorded)

    def _s3_pending_mix(self):
        ctx = _b11_integrate_crash(self, "after_cas")
        _s3_break_history(ctx)
        frozen = ctx["frozen"]
        git = _b_delivery_refs(ctx["root"], ctx["state_ref"])
        revision = _b_revision(ctx)
        with _state_replacements(ctx) as writes:
            result = _b_cancel(self, ctx, "s3-pending", revision=revision)
        self.assertEqual(len(writes), 1, "control: the spy sees the commit of the cancel")
        outcome = self._assert_cancelled_without_delivery(ctx, result, git)
        self.assertEqual(outcome["pending_publications"], [{
            "operation_id": ctx["operation_id"], "effect": "reconcile-snapshot",
            "target_ref": frozen["target_ref"], "oid": frozen["oid"]}])
        self.assertEqual([row["attempt_id"] for row in outcome["open_attempts"]], [ctx["attempt_id"]])
        self.assertEqual(outcome["unterminated_children"], [], "a known terminal is not reported")
        _s3_assert_recorded_once(self, ctx, result, revision, _b_cancel_payload(ctx), git)

    def test_p2_v010_cancel_before_admission_prevents_launch_and_needs_no_fence(self):
        ctx = self._claimed()
        root, workflow = ctx["root"], ctx["workflow"]
        delivery = _b_delivery_refs(root, ctx["state_ref"])
        lifecycle_before = _lifecycle_files(root, workflow)
        self.assertFalse(ctx["marker"].exists())
        stale = _b_revision(ctx)
        # CAS is against the real control state: a stale revision is refused with no effect.
        _b_cancel_refused(self, ctx, "stale-cas", "0" * 64)
        result = _b_cancel(self, ctx, "before-admission", revision=stale)
        outcome = self._assert_cancelled_without_delivery(ctx, result, delivery)
        self.assertEqual([row["attempt_id"] for row in outcome["open_attempts"]], [ctx["attempt_id"]])
        self.assertEqual(outcome["unterminated_children"], [], "no child was ever admitted")
        # The reservation lost its validity: the late admission must not launch the child.
        try:
            _native(root, workflow, ctx["attempt_id"], {
                "tool_call_id": "late-call", "index": 0, "role": ctx["boundary"]["role"],
                "status": "admitted"}, reservation=ctx["reservation"])
        except (operations.OperationError, CheckError):
            pass
        self.assertFalse(ctx["marker"].exists(), "a cancelled reservation must not admit a launch")
        self.assertEqual(_lifecycle_files(root, workflow), lifecycle_before)
        self.assertEqual(_b_state(ctx)["current_state"], "CANCELLED")
        self.assertEqual(_b_delivery_refs(root, ctx["state_ref"]), delivery)

    def test_p2_v010_admission_before_cancel_reports_the_call_and_late_start_does_not_deliver(self):
        ctx = self._claimed()
        root, workflow, attempt_id = ctx["root"], ctx["workflow"], ctx["attempt_id"]
        role = ctx["boundary"]["role"]
        lifecycle_before = _lifecycle_files(root, workflow)
        _native(root, workflow, attempt_id, {
            "tool_call_id": "race-call", "index": 0, "role": role, "status": "admitted"},
            reservation=ctx["reservation"])
        # Pre-B production writes core-parent-live.json only on the native "started" callback
        # (knowledge_operations.py:1422-1426); admission only records the lifecycle admission.
        self.assertNotEqual(_lifecycle_files(root, workflow), lifecycle_before,
                            "precondition: the admitted callback must record the admission lifecycle evidence")
        self.assertFalse(ctx["marker"].exists(),
                         "precondition: admission alone must not create the parent-live marker (start does)")
        self.assertEqual(_b_attempt_record(ctx, attempt_id)["status"], "open",
                         "precondition: the admitted attempt is still open (no terminal) before cancel")
        delivery = _b_delivery_refs(root, ctx["state_ref"])
        result = _b_cancel(self, ctx, "after-admission")
        outcome = self._assert_cancelled_without_delivery(ctx, result, delivery)
        self.assertEqual(_s3_child_rows(outcome), [(attempt_id, None, "race-call")],
                         "an admission without a known child is reported by call")
        # A matching start callback after cancel never reopens the lifecycle or delivers.
        try:
            _native(root, workflow, attempt_id, {
                "tool_call_id": "race-call", "index": 0, "role": role, "status": "started",
                "child_id": "race-child", "session_file": self._session("race-child.jsonl")})
        except (operations.OperationError, CheckError):
            pass
        self.assertEqual(_b_state(ctx)["current_state"], "CANCELLED")
        self.assertEqual(_b_delivery_refs(root, ctx["state_ref"]), delivery)
        self.assertIsNone(_b_attempt_record(ctx, attempt_id).get("receipt"))

    def test_p2_v010_cancel_with_live_writer_reports_it_replays_and_late_terminal_does_not_deliver(self):
        ctx = _terminal_attempt_fixture(self)
        root, workflow, attempt_id = ctx["root"], ctx["workflow"], ctx["attempt_id"]
        delivery = _b_delivery_refs(root, ctx["state_ref"])
        writer_bytes = ctx["workspace_file"].read_bytes()
        revision = _b_revision(ctx)
        result = _b_cancel(self, ctx, "live-writer", revision=revision)
        outcome = self._assert_cancelled_without_delivery(ctx, result, delivery)
        self.assertEqual(_s3_child_rows(outcome), [(attempt_id, "terminal-child", "terminal-call")])
        self.assertEqual(ctx["workspace_file"].read_bytes(), writer_bytes,
                         "cancel must not overwrite or discard the live writer's bytes")
        self.assertEqual(_path_bytes(ctx["target_path"]), ctx["target_before"])
        # Replay of the same cancel is idempotent: no second effect on state, Git or the worktree.
        before_replay = repository_snapshot(root, ctx["state_ref"])
        replay = _submit(root, workflow, revision, f"{workflow}:p2-v010-live-writer", "cancel",
                         _b_cancel_payload(ctx))
        self.assertEqual(replay["status"], "committed")
        self.assertEqual(repository_snapshot(root, ctx["state_ref"]), before_replay)
        # The matching terminal callback arrives late: no integration, no relaunch.
        _native(root, workflow, attempt_id, ctx["event"])
        self.assertEqual(_b_state(ctx)["current_state"], "CANCELLED")
        self.assertEqual(_b_delivery_refs(root, ctx["state_ref"]), delivery)
        self.assertEqual(_path_bytes(ctx["target_path"]), ctx["target_before"])
        record = _b_attempt_record(ctx, attempt_id)
        self.assertNotIn(record["status"], ("integrated", "completed"))
        self.assertIsNone(record.get("receipt"))

    def test_s3_cancel_keeps_child_with_foreign_terminal(self):
        # Control (the child's own terminal is not reported):
        # test_p2_v010_terminal_before_cancel_is_loaded_first_and_nothing_is_delivered.
        from knowledge_lifecycle import lifecycle_ref

        def cancel_keeps(ctx, record_ref, record, expected):
            (ctx["root"] / record_ref).write_bytes(canonical_bytes(record))
            delivery = _b_delivery_refs(ctx["root"], ctx["state_ref"])
            result = _b_cancel(self, ctx, "foreign-record")
            outcome = self._assert_cancelled_without_delivery(ctx, result, delivery)
            self.assertEqual(_s3_child_rows(outcome), expected, "the running child must be reported once")
            self.assertIn(record_ref, [row["ref"] for row in outcome["unreadable"]])
            return outcome

        def lifecycle(ctx, active, phase):
            return ctx["root"] / lifecycle_ref(ctx["workflow"], active, phase)

        def veto(ctx, active, **changes):
            admission = json.loads(lifecycle(ctx, active, "admitted").read_bytes())
            return {**admission, "contract": "knowledge-core-native-veto/v1", "reason": "refused", **changes}

        # marker_only leaves core-parent-live.json as the sole evidence of the child.
        for marker_only in (False, True):
            with self.subTest("terminal of another child", marker_only=marker_only):
                ctx = _terminal_attempt_fixture(self)
                marker = ctx["root"] / ctx["marker_ref"]
                self.assertTrue(marker.is_file(), "precondition: the started child left a parent-live marker")
                admission, started = (lifecycle(ctx, ctx["active"], phase) for phase in ("admitted", "started"))
                pins = {name: {"ref": path.relative_to(ctx["root"]).as_posix(),
                               "sha256": digest_bytes(path.read_bytes())}
                        for name, path in (("admission", admission), ("started", started))}
                if marker_only:
                    admission.unlink()
                    started.unlink()
                cancel_keeps(ctx, ctx["terminal_ref"], {
                    "contract": "knowledge-core-native-terminal/v1", **pins, "child_id": "other-child",
                    "session_sha256": "0" * 64, "status": "completed"},
                    [(ctx["attempt_id"], "terminal-child", "terminal-call")])

        with self.subTest("empty terminal record"):
            ctx = _terminal_attempt_fixture(self)
            outcome = cancel_keeps(ctx, ctx["terminal_ref"], {},
                                   [(ctx["attempt_id"], "terminal-child", "terminal-call")])
            # The attempt and its parent marker both observe this record; it is still one fault.
            self.assertEqual([row["ref"] for row in outcome["unreadable"]].count(ctx["terminal_ref"]), 1)

        with self.subTest("veto beside the real admission and start"):
            ctx = _terminal_attempt_fixture(self)
            # Without the marker only the lifecycle records can report the child.
            (ctx["root"] / ctx["marker_ref"]).unlink()
            cancel_keeps(ctx, lifecycle_ref(ctx["workflow"], ctx["active"], "vetoed"),
                         veto(ctx, ctx["active"]),
                         [(ctx["attempt_id"], "terminal-child", "terminal-call")])

        with self.subTest("veto of another claim and attempt"):
            ctx = self._claimed()
            _native(ctx["root"], ctx["workflow"], ctx["attempt_id"], {
                "tool_call_id": "race-call", "index": 0, "role": ctx["boundary"]["role"],
                "status": "admitted"}, reservation=ctx["reservation"])
            active = _b_attempt_record(ctx, ctx["attempt_id"])["boundary"]
            cancel_keeps(ctx, lifecycle_ref(ctx["workflow"], active, "vetoed"),
                         veto(ctx, active, attempt_id="f" * 64,
                              claim={"ref": "foreign-claim.json", "sha256": "0" * 64}),
                         [(ctx["attempt_id"], None, "race-call")])

    def _cancel_or_fail(self, ctx, name, payload):
        """Unlike _b_cancel, an untyped crash (TypeError, KeyError) is also an assertion failure."""
        try:
            return _submit(ctx["root"], ctx["workflow"], _b_revision(ctx),
                           f"{ctx['workflow']}:{name}", "cancel", payload)
        except Exception as error:  # noqa: BLE001 - any refusal of a consented cancel is the defect
            self.fail(f"cancel failed: {type(error).__name__}: {error}")

    def test_s3_cancel_malformed_containers(self):
        from knowledge_projection import configured_slot_attempts, envelope
        from validate_runtime_state import parse_state_model

        root = _s3_base_checkout(self)
        _, states, state = parse_state_model(root / ".agents/orchestration/wf_quick_update/state-model.md")
        workflow, phase = "s3-containers", state["current_state"]
        state.update(workflow_id=workflow, active_agent=states[phase][0], status="running")
        state["metadata"]["updated_at"] = "2026-12-26T00:00:00+00:00"
        state["execution"]["project_knowledge"].update(envelope(configured_slot_attempts(root)))
        ctx = {"root": root, "workflow": workflow,
               "state_ref": f".agents/orchestration/runtime/{workflow}.json"}
        (root / ctx["state_ref"]).parent.mkdir(parents=True, exist_ok=True)
        (root / ctx["state_ref"]).write_bytes(canonical_bytes(state))
        payload = _b_cancel_payload(ctx)

        def holds(node, value):
            if node == value:
                return True
            children = node.values() if isinstance(node, dict) else node if isinstance(node, list) else ()
            return any(holds(item, value) for item in children)

        missing = object()
        number = 0
        for field in ("approval", "metadata"):
            text = "s3-damaged-" + field
            for kind, value in (("missing", missing), ("null", None), ("string", text), ("list", [text])):
                number += 1
                with self.subTest(field=field, kind=kind):
                    damaged = json.loads(json.dumps(state))
                    if value is missing:
                        del damaged[field]
                    else:
                        damaged[field] = value
                    (root / ctx["state_ref"]).write_bytes(canonical_bytes(damaged))
                    outcome = _s3_outcome(self, self._cancel_or_fail(ctx, f"containers-{number}", payload))
                    self.assertEqual(_b_state(ctx)["current_state"], "CANCELLED")
                    self.assertTrue(any(field in row["ref"] for row in outcome["unreadable"]),
                                    outcome["unreadable"])
                    if kind in ("string", "list"):
                        record = json.loads((root / outcome["cancel"]["ref"]).read_bytes())
                        self.assertTrue(holds(record, value), "the malformed original is retained")

    def test_s3_inspect_structural_damage_keeps_host_and_cancel(self):
        ctx = self._claimed()
        root = ctx["root"].resolve()
        state_path = root / ctx["state_ref"]
        original = state_path.read_bytes()
        script = str(SCRIPTS / "knowledge_runtime.py")
        capability = "a" * 64
        servers = []

        def stop():
            for server in servers:
                server.stdin.close()
                server.wait(timeout=60)
                server.stdout.close()
                server.stderr.close()

        self.addCleanup(stop)

        def inspect():
            # One server for the whole test: a dead one is a failure, never restarted.
            if not servers:
                servers.append(subprocess.Popen(
                    [sys.executable, script, "--host-server"], cwd=root, stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8"))
                servers[0].stdin.write(capability + "\n")
                servers[0].stdin.flush()
                self.assertIs(json.loads(servers[0].stdout.readline()).get("ready"), True)
            server = servers[0]
            self.assertIsNone(server.poll(), "the host server exited after an earlier request")
            server.stdin.write(json.dumps({
                "capability": capability, "root": str(root), "actor": {"kind": "main"},
                "method": "inspect", "params": {"workflow_id": ctx["workflow"]}}) + "\n")
            server.stdin.flush()
            line = server.stdout.readline()
            if not line:
                server.wait(timeout=60)
                self.fail("the host server died on inspect: " + server.stderr.read().strip()[-400:])
            return json.loads(line)

        for name, damage in (
                ("attempts is an empty list",
                 lambda s: s["execution"]["project_knowledge"].update(attempts=[])),
                ("operation_head is a string", lambda s: s.update(operation_head="damaged")),
                ("operation_head has no digest", lambda s: s.update(operation_head={"ref": "damaged"})),
                ("operation_head is a list", lambda s: s.update(operation_head=["damaged"]))):
            with self.subTest(name):
                state_path.write_bytes(original)
                state = json.loads(original)
                damage(state)
                state_path.write_bytes(canonical_bytes(state))
                response = inspect()
                self.assertIn("result", response, response)
                view = response["result"]
                self.assertIs(view.get("degraded"), True, view)
                self.assertEqual(view["revision"], digest_bytes(state_path.read_bytes()))
                self.assertIn("cancel", view["allowed_actions"])
                self.assertNotIn("successor", view["allowed_actions"])
                state_path.write_bytes(original)
                self.assertIn("result", inspect(), "the same host answers the next request")

        with self.subTest("terminal state with an empty history"):
            state = json.loads(original)
            state.update(current_state="CANCELLED", history=[])
            state_path.write_bytes(canonical_bytes(state))
            response = inspect()
            self.assertIn("result", response, response)
            view = response["result"]
            self.assertEqual(view["revision"], digest_bytes(state_path.read_bytes()))
            self.assertEqual(view["phase"], "CANCELLED")
            self.assertEqual(view["allowed_actions"], [])
            self.assertTrue(view["blockers"], view)
            self.assertNotIn("cancel", view)
            state_path.write_bytes(original)
            self.assertIn("result", inspect(), "the same host answers the next request")

    def test_s3_cancel_damaged_attempt_keeps_admission(self):
        ctx = self._claimed()
        root, attempt_id = ctx["root"], ctx["attempt_id"]
        _native(root, ctx["workflow"], attempt_id, {
            "tool_call_id": "race-call", "index": 0, "role": ctx["boundary"]["role"],
            "status": "admitted"}, reservation=ctx["reservation"])
        pin = _b_state(ctx)["execution"]["project_knowledge"]["attempts"][attempt_id]
        (root / pin["ref"]).write_bytes((root / pin["ref"]).read_bytes() + b"\n#damaged\n")
        delivery = _b_delivery_refs(root, ctx["state_ref"])
        outcome = self._assert_cancelled_without_delivery(
            ctx, _b_cancel(self, ctx, "damaged-attempt"), delivery)
        self.assertIn(pin["ref"], [row["ref"] for row in outcome["unreadable"]])
        with self.subTest("admitted child reported by call"):
            self.assertEqual(_s3_child_rows(outcome), [(attempt_id, None, "race-call")])
        with self.subTest("paths come from the readable boundary"):
            self.assertEqual([(row["attempt_id"], row["allowed_paths"]) for row in outcome["open_attempts"]],
                             [(attempt_id, ctx["boundary"]["allowed_paths"])])

        from knowledge_lifecycle import lifecycle_ref
        from test_runtime_state_publication import pointer_file

        def foreign(ctx):
            """A readable boundary and claim of another attempt B, correctly hashed."""
            root, other = ctx["root"], "b" * 64
            folder = f".agents/orchestration/runtime/{ctx['workflow']}-evidence/"
            record = _b_attempt_record(ctx, ctx["attempt_id"])
            own_claim = json.loads((root / record["claim"]["ref"]).read_bytes())
            boundary = pointer_file(root, folder + "s3-foreign-boundary.json", {
                **ctx["boundary"], "attempt_id": other, "dispatch_id": "s3-foreign",
                "allowed_paths": ["s3/foreign.py"]})
            claim = pointer_file(root, folder + "s3-foreign-claim.json",
                                 {**own_claim, "boundary": boundary, "dispatch_id": "s3-foreign"})
            return folder, {**record, "attempt_id": other, "dispatch_id": "s3-foreign", "boundary": boundary,
                            "claim": claim, "workspace": str(root / "s3-foreign-workspace"),
                            "allowed_paths": ["s3/foreign.py"]}

        with self.subTest("attempt pointer names another readable attempt"):
            ctx = self._claimed()
            root, attempt_id = ctx["root"], ctx["attempt_id"]
            _native(root, ctx["workflow"], attempt_id, {
                "tool_call_id": "race-call", "index": 0, "role": ctx["boundary"]["role"],
                "status": "admitted"}, reservation=ctx["reservation"])
            self.assertFalse(ctx["marker"].exists(), "precondition: admitted, not started")
            folder, other = foreign(ctx)
            state = _b_state(ctx)
            state["execution"]["project_knowledge"]["attempts"][attempt_id] = pointer_file(
                root, folder + "s3-foreign-attempt.json", other)
            (root / ctx["state_ref"]).write_bytes(canonical_bytes(state))
            delivery = _b_delivery_refs(root, ctx["state_ref"])
            outcome = self._assert_cancelled_without_delivery(
                ctx, _b_cancel(self, ctx, "foreign-attempt"), delivery)
            with self.subTest("admitted child of A reported by call"):
                self.assertEqual(_s3_child_rows(outcome), [(attempt_id, None, "race-call")],
                                 outcome["unreadable"])
            with self.subTest("A is open with its own paths"):
                rows = [row for row in outcome["open_attempts"] if row["attempt_id"] == attempt_id]
                self.assertEqual([row["allowed_paths"] for row in rows], [ctx["boundary"]["allowed_paths"]])
                self.assertNotEqual(rows[0]["workspace"], other["workspace"])

        with self.subTest("global claim of another boundary"):
            ctx = self._claimed()
            root, attempt_id = ctx["root"], ctx["attempt_id"]
            record = _b_attempt_record(ctx, attempt_id)
            _, other = foreign(ctx)
            boundary = ctx["boundary"]
            ref = lifecycle_ref(ctx["workflow"], record["boundary"], "vetoed")
            veto = {"contract": "knowledge-core-native-veto/v1", "workflow_id": ctx["workflow"],
                    "boundary": record["boundary"], "dispatch_id": boundary["dispatch_id"],
                    "role": boundary["role"], "state": boundary["state"], "attempt_id": attempt_id,
                    "tool_call_id": "veto-call", "index": 0, "reason": "refused"}
            # Only a damaged attempt leaves the global claim as the claim source.
            pin = _b_state(ctx)["execution"]["project_knowledge"]["attempts"][attempt_id]
            (root / pin["ref"]).write_bytes((root / pin["ref"]).read_bytes() + b"\n#damaged\n")
            state = _b_state(ctx)
            state["execution"]["project_knowledge"]["dispatch_claim"] = other["claim"]
            (root / ctx["state_ref"]).write_bytes(canonical_bytes(state))
            (root / ref).write_bytes(canonical_bytes({**veto, "claim": other["claim"]}))
            outcome = _s3_outcome(self, self._cancel_or_fail(ctx, "foreign-claim", _b_cancel_payload(ctx)))
            self.assertIn(ref, [row["ref"] for row in outcome["unreadable"]], outcome["unreadable"])

    def test_s3_cancel_child_identity(self):
        """One started child; each subtest damages one record, cancels, then restores every byte."""
        from knowledge_lifecycle import lifecycle_ref

        ctx = _terminal_attempt_fixture(self)
        root, attempt_id = ctx["root"], ctx["attempt_id"]
        payload = _b_cancel_payload(ctx)
        admitted, started_path, terminal_path = (
            root / lifecycle_ref(ctx["workflow"], ctx["active"], phase)
            for phase in ("admitted", "started", "terminal"))
        marker = root / ctx["marker_ref"]
        pins = {name: {"ref": path.relative_to(root).as_posix(), "sha256": digest_bytes(path.read_bytes())}
                for name, path in (("admission", admitted), ("started", started_path))}
        started = json.loads(started_path.read_bytes())
        terminal = {"contract": "knowledge-core-native-terminal/v1", **pins, "child_id": started["child_id"],
                    "session_sha256": started["session_sha256"], "status": "completed"}
        live = json.loads(marker.read_bytes())
        files = (root / ctx["state_ref"], admitted, started_path, terminal_path, marker)
        saved = {path: _path_bytes(path) for path in files}

        def cancel(name, *, terminal_record=terminal, live_record=live, unlink=()):
            for path, raw in saved.items():
                if raw is None:
                    path.unlink(missing_ok=True)
                else:
                    path.write_bytes(raw)
            terminal_path.write_bytes(canonical_bytes(terminal_record))
            marker.write_bytes(canonical_bytes(live_record))
            for path in unlink:
                path.unlink()
            return _s3_outcome(self, self._cancel_or_fail(ctx, name, payload))

        with self.subTest("control: the consistent chain reports no child"):
            outcome = cancel("chain")
            self.assertEqual((outcome["unterminated_children"], outcome["unreadable"]), ([], []))
        for name, field, value, child in (
                ("marker-child", "id", "other-child", "other-child"),
                ("marker-session", "session_sha256", "0" * 64, "terminal-child")):
            with self.subTest("only the parent marker differs", field=field):
                outcome = cancel(name, live_record={**live, field: value})
                self.assertEqual(_s3_child_rows(outcome), [(attempt_id, child, "terminal-call")])
                self.assertIn(ctx["terminal_ref"], [row["ref"] for row in outcome["unreadable"]])
        for field, value in (("child_id", "other-child"), ("session_sha256", "0" * 64)):
            with self.subTest("only the terminal differs", field=field):
                outcome = cancel("terminal-" + field, terminal_record={**terminal, field: value})
                self.assertEqual(_s3_child_rows(outcome), [(attempt_id, "terminal-child", "terminal-call")])
                self.assertIn(ctx["terminal_ref"], [row["ref"] for row in outcome["unreadable"]])
        with self.subTest("marker-only child with an unhashable attempt_id"):
            outcome = cancel("marker-attempt-id", live_record={**live, "attempt_id": ["damaged"]},
                             unlink=(admitted, started_path, terminal_path))
            self.assertEqual(_s3_child_rows(outcome), [(None, "terminal-child", "terminal-call")],
                             outcome["unreadable"])
        with self.subTest("unhashable attempt_id on a marker beside another child"):
            outcome = cancel("marker-beside", live_record={
                **live, "attempt_id": ["damaged"], "id": "other-child", "tool_call_id": "other-call"},
                             unlink=(terminal_path,))
            self.assertCountEqual(_s3_child_rows(outcome), [
                (attempt_id, "terminal-child", "terminal-call"), (None, "other-child", "other-call")],
                outcome["unreadable"])

    def test_s3_cancel_veto_claim_without_admission(self):
        from knowledge_lifecycle import lifecycle_ref

        ctx = self._claimed()
        root, attempt_id = ctx["root"], ctx["attempt_id"]
        record = _b_attempt_record(ctx, attempt_id)
        boundary = ctx["boundary"]
        ref = lifecycle_ref(ctx["workflow"], record["boundary"], "vetoed")
        veto = {"contract": "knowledge-core-native-veto/v1", "workflow_id": ctx["workflow"],
                "boundary": record["boundary"], "claim": record["claim"], "dispatch_id": boundary["dispatch_id"],
                "role": boundary["role"], "state": boundary["state"], "attempt_id": attempt_id,
                "tool_call_id": "veto-call", "index": 0, "reason": "refused"}
        payload = _b_cancel_payload(ctx)
        original = (root / ctx["state_ref"]).read_bytes()
        for name, claim, listed in (
                ("own", record["claim"], False),
                ("foreign", {"ref": "foreign-claim.json", "sha256": "0" * 64}, True)):
            with self.subTest(claim=name):
                (root / ctx["state_ref"]).write_bytes(original)
                (root / ref).write_bytes(canonical_bytes({**veto, "claim": claim}))
                outcome = _s3_outcome(self, self._cancel_or_fail(ctx, "veto-" + name, payload))
                self.assertEqual(ref in [row["ref"] for row in outcome["unreadable"]], listed,
                                 outcome["unreadable"])

    def test_s3_cancel_after_recovered_publication(self):
        with self.subTest("plan publication"):
            fx = _plan_review_fixture(self)
            root, workflow = fx["root"], fx["workflow"]
            _, operation_id, _, request = PlanPublicationRecoveryTests._crash_after_ref_transaction(self, fx)
            view = operations.inspect(root, workflow, host=fx["host"])
            recovered = _submit(root, workflow, view["revision"], f"{workflow}:s3-recover",
                                "ordinary-publish", request)
            self.assertEqual(recovered["status"], "committed", "precondition: recovery succeeded")
            outcome = _s3_outcome(self, _b_cancel(self, fx, "s3-recovered-plan"))
            self.assertEqual(outcome["pending_publications"], [], f"{operation_id} was already recovered")
        with self.subTest("snapshot integration"):
            ctx = _b11_integrate_crash(self, "after_cas")
            root, workflow = ctx["root"], ctx["workflow"]
            recovered = _submit(root, workflow, _b_revision(ctx), f"{workflow}:s3-recover",
                                "reconcile-snapshot", ctx["payload"])
            self.assertEqual((recovered["status"], recovered["result"]["disposition"]),
                             ("committed", "already_integrated"), "precondition: recovery succeeded")
            outcome = _s3_outcome(self, _b_cancel(self, ctx, "s3-recovered-integration"))
            self.assertEqual(outcome["pending_publications"], [], f"{ctx['operation_id']} was already recovered")
        with self.subTest("committed drift leaves the integration unresolved"):
            ctx = _b11_integrate_crash(self, "after_sync")
            root, workflow, frozen = ctx["root"], ctx["workflow"], ctx["frozen"]
            tree = _git(root, "rev-parse", frozen["oid"] + "^{tree}")
            moved = _git(root, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                         "commit-tree", tree, "-p", frozen["oid"], "-m", "target advanced after the crash")
            _git(root, "update-ref", frozen["target_ref"], moved, frozen["oid"])
            retried = _submit(root, workflow, _b_revision(ctx), f"{workflow}:s3-drift",
                              "reconcile-snapshot", ctx["payload"])
            self.assertEqual((retried["status"], retried["result"]["disposition"]),
                             ("committed", "drift_requires_recheck"), "precondition: the retry reported drift")
            outcome = _s3_outcome(self, _b_cancel(self, ctx, "s3-drifted-integration"))
            self.assertIn({"operation_id": ctx["operation_id"], "effect": "reconcile-snapshot",
                           "target_ref": frozen["target_ref"], "oid": frozen["oid"]},
                          outcome["pending_publications"])

    def test_s3_cancel_then_accept_as_is(self):
        from knowledge_recovery import historical

        ctx = _b11_failed_integration(self)
        root, workflow = ctx["root"], ctx["workflow"]
        receipt = _b11_view_key(self, ctx, "debt")[0]["receipt_ref"]
        revision = _b_revision(ctx)
        payload = _b_cancel_payload(ctx)
        cancelled = self._cancel_or_fail(ctx, "s3-debt-cancel", payload)
        _s3_outcome(self, cancelled)
        view = operations.inspect(root, workflow, host=ctx["host"])
        self.assertEqual(view.get("cancel"), cancelled["result"], "precondition: inspect shows the cancel")
        historical(root, _b_state(ctx))  # precondition: the cancelled history verifies before maintenance
        after_cancel = (root / ctx["state_ref"]).read_bytes()

        def accept(name, decision):
            return _submit(root, workflow, _b_revision(ctx), f"{workflow}:{name}", "successor", {
                "kind": "accept-as-is", "target": receipt, "reason": "keep the delta",
                "user_decision_ref": decision})

        with self.subTest("cancel consent cannot settle a receipt"):
            try:
                accept("s3-reuse", payload["user_decision_ref"])
            except (operations.OperationError, CheckError) as error:
                self.assertEqual(getattr(error, "code", None), "user_decision_used", str(error))
                self.assertEqual((root / ctx["state_ref"]).read_bytes(), after_cancel)
            else:
                self.fail("accept-as-is accepted the decision already used by cancel")
        (root / ctx["state_ref"]).write_bytes(after_cancel)

        for damage in ("null decision on the final edge", "empty history"):
            with self.subTest("damaged cancel history refuses the cancel consent", damage=damage):
                state = json.loads(after_cancel)
                if damage == "empty history":
                    state["history"] = []
                else:
                    state["history"][-1]["user_decision_ref"] = None
                damaged = canonical_bytes(state)
                (root / ctx["state_ref"]).write_bytes(damaged)
                try:
                    accept("s3-damaged-" + damage.split()[0], payload["user_decision_ref"])
                except (operations.OperationError, CheckError):
                    self.assertEqual((root / ctx["state_ref"]).read_bytes(), damaged)
                except Exception as error:  # noqa: BLE001 - a crash is not a refusal
                    self.fail(f"uncontrolled failure instead of a refusal: {type(error).__name__}: {error}")
                else:
                    self.fail("accept-as-is accepted the cancel decision over damaged history")
                finally:
                    (root / ctx["state_ref"]).write_bytes(after_cancel)

        kept = accept("s3-keep", _b_decision(root, workflow, "keep the integrated receipt as is"))
        self.assertEqual(kept["status"], "committed", "a separate decision is accepted")
        maintained = (root / ctx["state_ref"]).read_bytes()
        with self.subTest("inspect keeps the cancel observations"):
            view = operations.inspect(root, workflow, host=ctx["host"])
            self.assertEqual(view.get("cancel"), cancelled["result"], view["blockers"])
        with self.subTest("cancel replay"):
            replay = _submit(root, workflow, revision, f"{workflow}:s3-debt-cancel", "cancel", payload)
            self.assertEqual(replay["result"], cancelled["result"])
            self.assertEqual((root / ctx["state_ref"]).read_bytes(), maintained, "replay writes nothing")
        with self.subTest("historical verification"):
            try:
                historical(root, _b_state(ctx))
            except CheckError as error:
                self.fail(f"historical verification refused the maintained cancellation: {error}")

    def test_p2_v010_terminal_before_cancel_is_loaded_first_and_nothing_is_delivered(self):
        ctx = _terminal_attempt_fixture(self)
        root, workflow, attempt_id = ctx["root"], ctx["workflow"], ctx["attempt_id"]
        _native(root, workflow, attempt_id, ctx["event"])
        self.assertTrue(_writer_snapshot_state(root, attempt_id).is_file())
        delivery = _b_delivery_refs(root, ctx["state_ref"])
        result = _b_cancel(self, ctx, "after-terminal")
        outcome = self._assert_cancelled_without_delivery(ctx, result, delivery)
        self.assertEqual(outcome["unterminated_children"], [])
        self.assertEqual(_path_bytes(ctx["target_path"]), ctx["target_before"])
        record = _b_attempt_record(ctx, attempt_id)
        self.assertNotEqual(record["status"], "integrated")
        self.assertIsNone(record.get("receipt"))

    def test_p2_v010_cancel_needs_no_policy_intent_or_approval(self):
        fx = _plan_review_fixture(self)
        root, state_ref = fx["root"], fx["state_ref"]
        state = json.loads((root / state_ref).read_bytes())
        state["execution"]["project_knowledge"]["policy"] = None
        (root / state_ref).write_bytes(canonical_bytes(state))
        delivery = _b_delivery_refs(root, state_ref)
        plan_bytes = {path: (root / path).read_bytes() for path in fx["plan_paths"]}
        result = _b_cancel(self, fx, "policy-null")
        self.assertEqual(result["status"], "committed")
        final = _b_state(fx)
        self.assertEqual(final["current_state"], "CANCELLED")
        self.assertNotEqual(final["approval"].get("status"), "approved")
        self.assertEqual(_b_delivery_refs(root, state_ref), delivery)
        self.assertEqual({path: (root / path).read_bytes() for path in fx["plan_paths"]}, plan_bytes)

    def test_p2_v010_pending_plan_effect_not_happened_is_cancelled_without_git_effect(self):
        fx = _plan_review_fixture(self)
        root, workflow, host = fx["root"], fx["workflow"], fx["host"]
        candidate = _approval_candidate(fx, "approval-before-ref.json")
        operation_id = f"{workflow}:approve-before-ref-{uuid.uuid4().hex[:8]}"
        view = operations.inspect(root, workflow, host=host)
        with patch.object(snapshot, "_apply_plan", side_effect=CrashInjected("before plan ref transaction")):
            with self.assertRaises(CrashInjected):
                _submit(root, workflow, view["revision"], operation_id, "ordinary-publish",
                        {"candidate": candidate})
        intent = operations.operation(root, operation_id, host=host)["result"]["plan_publication"]
        self.assertEqual(_git_code(root, "rev-parse", "--verify", "--quiet", intent["marker"]), 1)
        delivery = _b_delivery_refs(root, fx["state_ref"])
        result = _b_cancel(self, fx, "pending-not-happened")
        outcome = self._assert_cancelled_without_delivery(fx, result, delivery)
        self.assertEqual(outcome["pending_publications"], [{
            "operation_id": operation_id, "effect": "plan-publication",
            "target_ref": fx["target_ref"], "oid": intent["oid"]}])
        self.assertEqual(_git(root, "rev-parse", fx["target_ref"]), fx["base_oid"])
        self.assertEqual(_git_code(root, "rev-parse", "--verify", "--quiet", intent["marker"]), 1,
                         "the reservation is never executed")
        self.assertNotEqual(_b_state(fx)["approval"].get("status"), "approved")
        self.assertEqual(operations.inspect(root, workflow, host=host)["allowed_actions"], [])

    def test_p2_v010_pending_plan_effect_happened_is_reported_without_settlement_under_checkout_drift(self):
        fx = _plan_review_fixture(self)
        root, workflow, host = fx["root"], fx["workflow"], fx["host"]
        _, operation_id, _, _ = PlanPublicationRecoveryTests._crash_after_ref_transaction(self, fx)
        intent = operations.operation(root, operation_id, host=host)["result"]["plan_publication"]
        published = _git(root, "rev-parse", fx["target_ref"])
        self.assertEqual(published, intent["oid"])
        drift_path = fx["plan_paths"][1]
        drift_bytes = b"# user edit after the host crash\n"
        (root / drift_path).write_bytes(drift_bytes)
        delivery = _b_delivery_refs(root, fx["state_ref"])
        result = _b_cancel(self, fx, "pending-happened-drift")
        outcome = self._assert_cancelled_without_delivery(fx, result, delivery)
        self.assertEqual(outcome["pending_publications"], [{
            "operation_id": operation_id, "effect": "plan-publication",
            "target_ref": fx["target_ref"], "oid": published}])
        # The effect is reported, not run again and not synced into the checkout.
        self.assertEqual(_git(root, "rev-parse", intent["marker"]), published)
        self.assertEqual((root / drift_path).read_bytes(), drift_bytes, "drifted bytes are never overwritten")
        self.assertNotEqual(_b_state(fx)["approval"].get("status"), "approved",
                            "cancel never approves a plan publication proposal")
        self.assertEqual(operations.inspect(root, workflow, host=host)["allowed_actions"], [])


# --- Pinned Phase 2 B surface for VP-011. Adjust the names and shapes here only. ---
# inspect projection key: "debt" [{receipt_ref, snapshot_oid}]. Host action: "successor".
def _b11_view_key(case, ctx, key):
    view = operations.inspect(ctx["root"], ctx["workflow"], host=ctx["host"])
    if key not in view:
        case.fail(f"Phase 2 behavior missing: inspect exposes no '{key}' projection")
    return view[key]


def _b11_decision(ctx, text):
    return _b_decision(ctx["root"], ctx["workflow"], text)


def _b11_refused(case, ctx, name, action, payload):
    before = repository_snapshot(ctx["root"], ctx["state_ref"])
    with case.assertRaises((operations.OperationError, CheckError)) as caught:
        _submit(ctx["root"], ctx["workflow"], _b_revision(ctx),
                f"{ctx['workflow']}:p2-v011-{name}", action, payload)
    if "supported action" in str(caught.exception):
        case.fail(f"Phase 2 behavior missing: '{action}' is not a host action: {caught.exception}")
    case.assertEqual(repository_snapshot(ctx["root"], ctx["state_ref"]), before,
                     f"{name}: a refused action must not mutate state, Git or the worktree")


def _b11_corrupt_marker(root, marker, parent_oid):
    tree = _git(root, "rev-parse", parent_oid + "^{tree}")
    other = _git(root, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                 "commit-tree", tree, "-p", parent_oid, "-m", "marker no longer matches the reservation")
    _git(root, "update-ref", marker, other)
    return other


def _b11_retained_snapshot(case):
    """Real terminal attempt whose snapshot persisted but whose attempt CAS never ran (as test_crash_after_snapshot)."""
    ctx = _terminal_attempt_fixture(case)
    root, workflow, attempt_id = ctx["root"], ctx["workflow"], ctx["attempt_id"]
    with patch.object(operations, "_commit", side_effect=CrashInjected("before attempt settlement CAS")):
        with case.assertRaises(CrashInjected):
            _native(root, workflow, attempt_id, ctx["event"])
    writer_state = _writer_snapshot_state(root, attempt_id)
    frozen = json.loads(writer_state.read_text(encoding="utf-8"))["snapshot"]
    ctx.update(frozen=frozen, marker="refs/knowledge-integrations/" + writer_state.stem)
    case.assertEqual(_git(root, "rev-parse", frozen["target_ref"]), frozen["base_oid"],
                     "precondition: the target ref has not moved before reconcile")
    case.assertEqual(_git_code(root, "rev-parse", "--verify", "--quiet", ctx["marker"]), 1,
                     "precondition: no integration marker exists before reconcile")
    ctx["payload"] = {"attempt_id": attempt_id, "oid": frozen["oid"],
                      "expected_old_oid": frozen["base_oid"], "decision": "integrate"}
    return ctx


def _b11_failed_integration(case):
    """Integrated implementer attempt whose own return reports a failed compile: one open integration debt."""
    from test_check_result_contract import GATE, build_evidence, build_result
    from test_runtime_state_publication import pointer_file

    ctx = _terminal_attempt_fixture(case)
    root, workflow, attempt_id = ctx["root"], ctx["workflow"], ctx["attempt_id"]
    changed = [ctx["allowed_path"]]
    _native(root, workflow, attempt_id, ctx["event"])
    frozen = json.loads(_writer_snapshot_state(root, attempt_id).read_text(encoding="utf-8"))["snapshot"]
    integrated = _submit(root, workflow, _b_revision(ctx), f"{workflow}:p2-v011-integrate", "reconcile-snapshot",
                         {"attempt_id": attempt_id, "oid": frozen["oid"],
                          "expected_old_oid": frozen["base_oid"], "decision": "integrate"})
    case.assertEqual(integrated["result"]["disposition"], "integrated",
                     "precondition: the receipt exists before the failed return")
    dispatch = json.loads((root / ctx["boundary"]["dispatch"]["ref"]).read_bytes())
    did = dispatch["dispatch_id"]
    payload = build_result(
        root, workflow_id=workflow, dispatch_id=did, agent="implementer", executor_agent="implementer",
        current_state="IMPLEMENTATION", variant=dispatch.get("variant", "implementer.change"),
        proposed_event="compile_failed", changed_paths=changed)
    payload["context_preflight"]["role_instruction"] = ".agents/agent_instructions/implementer.md"
    config = dispatch.get("agent_config") or {}
    for key, source in (("runtime", "runtime"), ("resolved_model", "model"), ("repository_root", "repository_root")):
        payload["context_preflight"][key] = config.get(source, payload["context_preflight"][key])
    payload["result"]["compile_validation"]["result"] = "failed"
    payload["result"]["impact_handoff"]["changed_files"] = changed
    prefix = f".agents/orchestration/runtime/{workflow}-evidence/"
    returned = pointer_file(root, prefix + "p2-failed-return.json", payload)
    ordinary = pointer_file(root, prefix + "p2-failed-ordinary.json", build_evidence(
        dispatch_id=did, method="baseline_comparison", mutation_observed=False,
        baseline_ref=ctx["boundary"]["baseline"]["ref"], actual_changed_paths=changed, gate_paths_read=[GATE]))
    finalized = _submit(root, workflow, _b_revision(ctx), f"{workflow}:p2-v011-finalize", "finalize-return",
                        {"boundary": ctx["active"], "return": returned, "ordinary_evidence": ordinary})
    case.assertEqual(finalized["status"], "committed", "precondition: the failed return is recorded")
    ctx["frozen"] = frozen
    return ctx


def _b11_integrate_crash(case, window):
    """Crash the real integrate publication at before_cas | after_cas | after_sync (checkout synced, state CAS lost)."""
    ctx = _b11_retained_snapshot(case)
    root, workflow, frozen = ctx["root"], ctx["workflow"], ctx["frozen"]
    operation_id = f"{workflow}:p2-v011-integrate-{window}"
    fired = []
    real_git, real_settle = snapshot._git, snapshot._settle

    def crashing_git(git_root, *args, **kwargs):
        if window != "after_sync" and not fired and args[:1] == ("update-ref",) \
                and "--stdin" in args and kwargs.get("data"):
            fired.append(window)
            if window == "before_cas":
                raise CrashInjected("before the Git CAS")
            real_git(git_root, *args, **kwargs)
            raise CrashInjected("after the Git CAS, before checkout sync")
        return real_git(git_root, *args, **kwargs)

    def crashing_settle(*args, **kwargs):
        real_settle(*args, **kwargs)
        if window == "after_sync":
            fired.append(window)
            raise CrashInjected("after checkout sync, before the state CAS")

    view = operations.inspect(root, workflow, host=ctx["host"])
    with patch.object(snapshot, "_git", crashing_git), patch.object(snapshot, "_settle", crashing_settle):
        with case.assertRaises(CrashInjected):
            _submit(root, workflow, view["revision"], operation_id, "reconcile-snapshot", ctx["payload"])
    case.assertEqual(fired, [window], "precondition: the crash fired at the named window")
    target = _git(root, "rev-parse", frozen["target_ref"])
    if window == "before_cas":
        case.assertEqual(target, frozen["base_oid"], "precondition: before the CAS the ref has not moved")
        case.assertEqual(_git_code(root, "rev-parse", "--verify", "--quiet", ctx["marker"]), 1,
                         "precondition: before the CAS there is no marker")
    else:
        case.assertEqual(target, frozen["oid"], "precondition: the CAS moved the target ref")
        case.assertEqual(_git(root, "rev-parse", ctx["marker"]), frozen["oid"],
                         "precondition: the marker transaction recorded the OID")
        expected = b"terminal implementation\n" if window == "after_sync" else ctx["target_before"]
        case.assertEqual(_path_bytes(ctx["target_path"]), expected,
                         "precondition: checkout is synced only in the after_sync window")
    pending = operations.operation(root, operation_id, host=ctx["host"])
    case.assertEqual(pending["status"], "pending", "precondition: the reservation is journaled and pending")
    head = _b_state(ctx)["operation_head"]
    record = json.loads((root / head["ref"]).read_bytes())
    case.assertEqual(record["status"], "pending", "precondition: the state head is the pending reservation")
    case.assertEqual(record["request"]["operation_id"], operation_id)
    ctx.update(operation_id=operation_id, reservation=head)
    return ctx


class SessionlessGitCrashWindowTests(unittest.TestCase):
    """Cancel after a host crash around a Git publication: the pending reservation is reported, not settled.
    Refs, index and worktree stay exactly as the crash left them and the Git effect is never run again."""

    def _cancel_reporting_pending(self, ctx, name, operation_id, effect, target_ref, oid, *, revision=None):
        delivery = _b_delivery_refs(ctx["root"], ctx["state_ref"])
        result = _b_cancel(self, ctx, name, revision=revision)
        outcome = _s3_outcome(self, result)
        self.assertEqual(outcome["pending_publications"], [{
            "operation_id": operation_id, "effect": effect, "target_ref": target_ref, "oid": oid}])
        self.assertEqual(_b_state(ctx)["current_state"], "CANCELLED")
        self.assertEqual(_b_delivery_refs(ctx["root"], ctx["state_ref"]), delivery,
                         "cancel moves no ref, index entry or worktree byte")

    def _assert_replay_stable(self, ctx, name, revision):
        before = repository_snapshot(ctx["root"], ctx["state_ref"])
        replay = _submit(ctx["root"], ctx["workflow"], revision, f"{ctx['workflow']}:p2-v010-{name}",
                         "cancel", _b_cancel_payload(ctx))
        self.assertEqual(replay["status"], "committed")
        self.assertEqual(repository_snapshot(ctx["root"], ctx["state_ref"]), before)

    def _cancel_integrate_window(self, window, name):
        ctx = _b11_integrate_crash(self, window)
        record = _b_attempt_record(ctx, ctx["attempt_id"])
        revision = _b_revision(ctx)
        self._cancel_reporting_pending(ctx, name, ctx["operation_id"], "reconcile-snapshot",
                                       ctx["frozen"]["target_ref"], ctx["frozen"]["oid"], revision=revision)
        self.assertEqual(_b_attempt_record(ctx, ctx["attempt_id"]), record, "no settlement")
        self._assert_replay_stable(ctx, name, revision)

    def test_p2_v011_integrate_crash_before_ref_cas_cancels_reservation_without_git_effect(self):
        self._cancel_integrate_window("before_cas", "integrate-before-cas")

    def test_p2_v011_integrate_crash_after_checkout_sync_reports_pending_without_settlement(self):
        self._cancel_integrate_window("after_sync", "integrate-after-sync")

    def test_p2_v011_integrate_crash_with_changed_checkout_keeps_user_bytes_and_reports_pending(self):
        drift_bytes = b"user edit after the host crash\n"
        for window, kind in (("after_sync", "worktree"), ("after_sync", "index"), ("after_cas", "worktree")):
            with self.subTest(window=window, kind=kind):
                ctx = _b11_integrate_crash(self, window)
                root, frozen, allowed = ctx["root"], ctx["frozen"], ctx["allowed_path"]
                if window == "after_cas":
                    # The checkout is synced only by _settle, so the integrated path is still absent: the user
                    # drift is a user-created file at that path, in a directory that may not exist yet.
                    self.assertIsNone(ctx["target_before"],
                                      "precondition: the integrated path does not exist before the checkout sync")
                    self.assertFalse(ctx["target_path"].exists(),
                                     "precondition: the checkout has not been synced after the crashed CAS")
                    ctx["target_path"].parent.mkdir(parents=True, exist_ok=True)
                ctx["target_path"].write_bytes(drift_bytes)
                if kind == "index":
                    _git(root, "add", "--", allowed)
                self._cancel_reporting_pending(ctx, f"integrate-drift-{window}-{kind}", ctx["operation_id"],
                                               "reconcile-snapshot", frozen["target_ref"], frozen["oid"])
                self.assertEqual(ctx["target_path"].read_bytes(), drift_bytes, "drifted bytes are never overwritten")
                if kind == "index":
                    self.assertEqual(_git_bytes(root, "show", ":" + allowed), drift_bytes)

    def test_p2_v011_plan_crash_after_ref_cas_reports_pending_without_approval_or_second_effect(self):
        fx = _plan_review_fixture(self)
        root, workflow = fx["root"], fx["workflow"]
        candidate, operation_id, _, _ = PlanPublicationRecoveryTests._crash_after_ref_transaction(self, fx)
        intent = operations.operation(root, operation_id, host=fx["host"])["result"]["plan_publication"]
        published = _git(root, "rev-parse", fx["target_ref"])
        self.assertEqual(published, intent["oid"], "precondition: the plan ref transaction ran")
        delivery = _b_delivery_refs(root, fx["state_ref"])
        revision = _b_revision(fx)
        self._cancel_reporting_pending(fx, "plan-after-cas", operation_id, "plan-publication",
                                       fx["target_ref"], published, revision=revision)
        self.assertEqual(_git(root, "rev-parse", intent["marker"]), published)
        self.assertEqual((root / fx["dirty_rel"]).read_bytes(), fx["dirty_bytes"])
        self.assertNotEqual(_b_state(fx)["approval"].get("status"), "approved")
        self.assertEqual(operations.inspect(root, workflow, host=fx["host"])["allowed_actions"], [])
        self._assert_replay_stable(fx, "plan-after-cas", revision)
        # The original recovery path can no longer publish a second time after cancel.
        _b11_refused(self, fx, "late-plan-recovery", "ordinary-publish", {"candidate": candidate})
        self.assertEqual(_b_delivery_refs(root, fx["state_ref"]), delivery)

    def test_p2_v011_unprovable_plan_marker_is_reported_and_left_untouched(self):
        fx = _plan_review_fixture(self)
        root = fx["root"]
        _, operation_id, _, _ = PlanPublicationRecoveryTests._crash_after_ref_transaction(self, fx)
        intent = operations.operation(root, operation_id, host=fx["host"])["result"]["plan_publication"]
        _b11_corrupt_marker(root, intent["marker"], intent["oid"])
        self._cancel_reporting_pending(fx, "plan-uncertain", operation_id, "plan-publication",
                                       fx["target_ref"], intent["oid"])
        self.assertNotEqual(_b_state(fx)["approval"].get("status"), "approved")

    def test_p2_v011_unprovable_integrate_is_reported_and_left_untouched(self):
        ctx = _b11_integrate_crash(self, "after_sync")
        root, frozen = ctx["root"], ctx["frozen"]
        _b11_corrupt_marker(root, ctx["marker"], frozen["oid"])
        self._cancel_reporting_pending(ctx, "integrate-uncertain", ctx["operation_id"], "reconcile-snapshot",
                                       frozen["target_ref"], frozen["oid"])

    def test_p2_v011_revert_crash_windows_report_pending_without_settlement(self):
        for window in ("before_cas", "after_cas"):
            with self.subTest(window=window):
                # Debt (and a closed frontier, which a revert needs) comes from the integrated failed return.
                ctx = _b11_failed_integration(self)
                root, workflow, frozen = ctx["root"], ctx["workflow"], ctx["frozen"]
                self.assertEqual(_git(root, "rev-parse", frozen["target_ref"]), frozen["oid"],
                                 "the failed return must not touch the integrated effect")
                receipt = _b11_view_key(self, ctx, "debt")[0]["receipt_ref"]
                refs_integrated = _b_delivery_refs(root, ctx["state_ref"])["refs"]
                fired = []
                real_git = snapshot._git

                def crashing_git(git_root, *args, **kwargs):
                    if not fired and args[:1] == ("update-ref",) and "--stdin" in args and kwargs.get("data"):
                        fired.append(window)
                        if window == "before_cas":
                            raise CrashInjected("before the revert Git CAS")
                        real_git(git_root, *args, **kwargs)
                        raise CrashInjected("after the revert Git CAS")
                    return real_git(git_root, *args, **kwargs)

                payload = {"kind": "revert", "target": receipt, "reason": "undo the integrated delta",
                           "user_decision_ref": _b11_decision(ctx, "revert the integrated receipt")}
                with patch.object(snapshot, "_git", crashing_git):
                    try:
                        _submit(root, workflow, _b_revision(ctx), f"{workflow}:p2-v011-revert-{window}",
                                "successor", payload)
                    except CrashInjected:
                        pass
                    except (operations.OperationError, CheckError) as error:
                        self.fail(f"Phase 2 behavior missing: 'successor' revert refused with "
                                  f"{getattr(error, 'code', None)}: {error}")
                    else:
                        self.fail("Phase 2 behavior missing: revert did not publish through the shared "
                                  "reserve/Git-transaction path")
                self.assertEqual(fired, [window])
                refs_crash = _b_delivery_refs(root, ctx["state_ref"])["refs"]
                target = _git(root, "rev-parse", frozen["target_ref"])
                if window == "before_cas":
                    self.assertEqual(refs_crash, refs_integrated)
                else:
                    self.assertNotEqual(target, frozen["oid"], "the revert CAS moved the target ref")
                reverting = f"{workflow}:p2-v011-revert-{window}"
                intent = operations.operation(root, reverting, host=ctx["host"])["result"]["revert"]
                self._cancel_reporting_pending(ctx, f"revert-{window}", reverting, "revert",
                                               intent["target_ref"], intent["revert_oid"])
                self.assertEqual(len(_b11_view_key(self, ctx, "debt")), 1,
                                 "no settlement: the receipt debt stays as it was")


if __name__ == "__main__":
    unittest.main()
