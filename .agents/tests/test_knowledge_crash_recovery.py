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
        from runtime_state_publication import lock_path

        fx = _plan_review_fixture(self)
        root, workflow, host = fx["root"], fx["workflow"], fx["host"]
        decision = _b_decision(root, workflow, "cancel after terminal CAS")
        view = operations.inspect(root, workflow, host=host)
        operation_id = f"{workflow}:cancel-{uuid.uuid4().hex[:8]}"
        payload = {"user_decision_ref": decision}
        script = r"""
import json, os, sys
from pathlib import Path
scripts, root, workflow, revision, op_id, payload = sys.argv[1:7]
sys.path.insert(0, scripts)
import knowledge_operations as operations
import knowledge_process as process
original = operations.replace_locked
def crash(staged, target, expected):
    original(staged, target, expected)
    os._exit(17)
operations.replace_locked = crash
capability = "a" * 64
root = Path(root).resolve()
envelope = {"capability": capability, "root": str(root), "actor": {"kind": "main"},
            "method": "submit", "params": {
                "workflow_id": workflow, "expected_revision": revision,
                "operation_id": op_id, "action": "cancel",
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
        self.assertEqual(json.loads(lock.read_bytes())["operation"], "cancel")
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


def _b_has_fence(ctx):
    view = operations.inspect(ctx["root"], ctx["workflow"], host=ctx["host"])
    return any("fence" in str(item) for item in view["blockers"]), view


def _b_delivery_refs(root, state_ref):
    snap = repository_snapshot(root, state_ref)
    return {key: snap[key] for key in ("refs", "head", "index", "index_stage")}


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
        self.assertEqual(result["status"], "committed")
        state = _b_state(ctx)
        self.assertEqual(state["current_state"], "CANCELLED")
        self.assertIsNone(state["execution"]["project_knowledge"].get("dispatch_claim"))
        self.assertEqual(_b_delivery_refs(ctx["root"], ctx["state_ref"]), delivery_before,
                         "cancel must not integrate, move a ref or touch the index")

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
        self._assert_cancelled_without_delivery(ctx, result, delivery)
        fenced, _ = _b_has_fence(ctx)
        self.assertFalse(fenced, "no writer ever started, so nothing may be fenced")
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

    def test_p2_v010_admission_before_cancel_retires_claim_fences_writer_and_late_start_is_evidence(self):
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
        self._assert_cancelled_without_delivery(ctx, result, delivery)
        fenced, _ = _b_has_fence(ctx)
        self.assertTrue(fenced, "an admitted writer that never reported terminal is unsafe and must be fenced")
        # A matching start callback after retirement never reopens the lifecycle or delivers.
        try:
            _native(root, workflow, attempt_id, {
                "tool_call_id": "race-call", "index": 0, "role": role, "status": "started",
                "child_id": "race-child", "session_file": self._session("race-child.jsonl")})
        except (operations.OperationError, CheckError):
            pass
        self.assertEqual(_b_state(ctx)["current_state"], "CANCELLED")
        self.assertIsNone(_b_state(ctx)["execution"]["project_knowledge"].get("dispatch_claim"))
        self.assertEqual(_b_delivery_refs(root, ctx["state_ref"]), delivery)
        self.assertIsNone(_b_attempt_record(ctx, attempt_id).get("receipt"))

    def test_p2_v010_cancel_with_live_writer_fences_replays_and_late_terminal_is_evidence_only(self):
        ctx = _terminal_attempt_fixture(self)
        root, workflow, attempt_id = ctx["root"], ctx["workflow"], ctx["attempt_id"]
        delivery = _b_delivery_refs(root, ctx["state_ref"])
        writer_bytes = ctx["workspace_file"].read_bytes()
        revision = _b_revision(ctx)
        result = _b_cancel(self, ctx, "live-writer", revision=revision)
        self._assert_cancelled_without_delivery(ctx, result, delivery)
        fenced, view = _b_has_fence(ctx)
        self.assertTrue(fenced, view["blockers"])
        self.assertEqual(ctx["workspace_file"].read_bytes(), writer_bytes,
                         "cancel must not overwrite or discard the live writer's bytes")
        self.assertEqual(_path_bytes(ctx["target_path"]), ctx["target_before"])
        # Replay of the same cancel is idempotent: no second effect on state, Git or the worktree.
        before_replay = repository_snapshot(root, ctx["state_ref"])
        replay = _submit(root, workflow, revision, f"{workflow}:p2-v010-live-writer", "cancel",
                         _b_cancel_payload(ctx))
        self.assertEqual(replay["status"], "committed")
        self.assertEqual(repository_snapshot(root, ctx["state_ref"]), before_replay)
        # The matching terminal callback arrives late: evidence only, no integration, no relaunch.
        _native(root, workflow, attempt_id, ctx["event"])
        self.assertEqual(_b_state(ctx)["current_state"], "CANCELLED")
        self.assertEqual(_b_delivery_refs(root, ctx["state_ref"]), delivery)
        self.assertEqual(_path_bytes(ctx["target_path"]), ctx["target_before"])
        record = _b_attempt_record(ctx, attempt_id)
        self.assertNotIn(record["status"], ("integrated", "completed"))
        self.assertEqual(len(record["late_events"]), 1)
        self.assertIsNone(record.get("receipt"))

    def test_p2_v010_terminal_before_cancel_is_loaded_first_and_nothing_is_delivered(self):
        ctx = _terminal_attempt_fixture(self)
        root, workflow, attempt_id = ctx["root"], ctx["workflow"], ctx["attempt_id"]
        _native(root, workflow, attempt_id, ctx["event"])
        self.assertTrue(_writer_snapshot_state(root, attempt_id).is_file())
        delivery = _b_delivery_refs(root, ctx["state_ref"])
        result = _b_cancel(self, ctx, "after-terminal")
        self._assert_cancelled_without_delivery(ctx, result, delivery)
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

    def test_p2_v010_attributable_bootstrap_lock_recovers_then_cancels_and_cleans_controls(self):
        ctx = DelegatedWriterLockRecoveryTests._setup_parent(self)
        crashed = DelegatedWriterLockRecoveryTests._writer_child(
            self, ctx, "reserve", crash_at="reserve")
        self.assertEqual(crashed.returncode, 17, crashed.stdout + crashed.stderr)
        DelegatedWriterLockRecoveryTests._assert_lock_recovers(
            self, ctx, someone_live_marker_expected=False)
        delivery = _b_delivery_refs(ctx["root"], ctx["state_ref"])
        result = _b_cancel(self, ctx, "after-lock-recovery")
        self._assert_cancelled_without_delivery(ctx, result, delivery)
        view = operations.inspect(ctx["root"], ctx["workflow"], host=ctx["host"])
        self.assertNotIn("publication_lock", view["blockers"])
        self.assertFalse(ctx["live_marker"].exists())
        self.assertFalse(ctx["parent_marker"].exists(),
                         "cancel retires the parent control; only fences may remain")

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
        self.assertEqual(result["status"], "committed")
        self.assertEqual(_b_state(fx)["current_state"], "CANCELLED")
        self.assertEqual(_git(root, "rev-parse", fx["target_ref"]), fx["base_oid"])
        self.assertEqual(_git_code(root, "rev-parse", "--verify", "--quiet", intent["marker"]), 1,
                         "the proven-not-happened reservation is cancelled, never executed")
        self.assertEqual(_b_delivery_refs(root, fx["state_ref"]), delivery)
        self.assertNotEqual(_b_state(fx)["approval"].get("status"), "approved")
        after = operations.inspect(root, workflow, host=host)
        self.assertNotIn("pending:" + operation_id, after["blockers"])

    def test_p2_v010_pending_plan_effect_happened_is_recorded_once_under_checkout_drift(self):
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
        self.assertEqual(result["status"], "committed")
        self.assertEqual(_b_state(fx)["current_state"], "CANCELLED")
        # The actual effect is recorded by marker OID without a second Git run or checkout sync.
        self.assertEqual(_git(root, "rev-parse", fx["target_ref"]), published)
        self.assertEqual(_git(root, "rev-parse", intent["marker"]), published)
        self.assertEqual(_b_delivery_refs(root, fx["state_ref"]), delivery)
        self.assertEqual((root / drift_path).read_bytes(), drift_bytes, "drifted bytes are never overwritten")
        self.assertNotEqual(_b_state(fx)["approval"].get("status"), "approved",
                            "cancel never approves a plan publication proposal")
        view = operations.inspect(root, workflow, host=host)
        rendered = json.dumps(view, sort_keys=True)
        self.assertIn(published, rendered)
        self.assertIn("checkout_drift", rendered)
        self.assertIn(drift_path, rendered)
        self.assertNotIn("pending:" + operation_id, view["blockers"])


# --- Pinned Phase 2 B surface for VP-011 (design 5.3, 6.2b, 6.6, 7). Adjust the names and shapes here only. ---
# inspect projection keys: "debt" [{receipt_ref, snapshot_oid}], "fences" [{id, resource, reason}],
# "checkout_drift" [{path, expected_hash, observed_hash}]. Host actions: "successor", "settle-uncertain-effect".
def _b11_refs(root):
    """Publication-relevant refs: targets and markers; attempt branches may be retired by cancel."""
    listing = _git(root, "for-each-ref", "--format=%(refname) %(objectname)")
    return "\n".join(line for line in listing.splitlines() if "knowledge-attempt/" not in line)


def _b11_view_key(case, ctx, key):
    view = operations.inspect(ctx["root"], ctx["workflow"], host=ctx["host"])
    if key not in view:
        case.fail(f"Phase 2 behavior missing: inspect exposes no '{key}' projection")
    return view[key]


def _b11_rendered(ctx):
    return json.dumps(operations.inspect(ctx["root"], ctx["workflow"], host=ctx["host"]),
                      sort_keys=True, default=str)


def _b11_decision(ctx, text):
    return _b_decision(ctx["root"], ctx["workflow"], text)


def _b11_accepted(case, ctx, name, action, payload, *, revision=None):
    try:
        return _submit(ctx["root"], ctx["workflow"], revision or _b_revision(ctx),
                       f"{ctx['workflow']}:p2-v011-{name}", action, payload)
    except (operations.OperationError, CheckError) as error:
        case.fail(f"Phase 2 behavior missing: '{action}' refused with "
                  f"{getattr(error, 'code', None)}: {error}")


def _b11_refused(case, ctx, name, action, payload):
    before = repository_snapshot(ctx["root"], ctx["state_ref"])
    with case.assertRaises((operations.OperationError, CheckError)) as caught:
        _submit(ctx["root"], ctx["workflow"], _b_revision(ctx),
                f"{ctx['workflow']}:p2-v011-{name}", action, payload)
    if "supported action" in str(caught.exception):
        case.fail(f"Phase 2 behavior missing: '{action}' is not a host action: {caught.exception}")
    case.assertEqual(repository_snapshot(ctx["root"], ctx["state_ref"]), before,
                     f"{name}: a refused action must not mutate state, Git or the worktree")


def _b11_replay_stable(case, ctx, name, action, payload, revision):
    before = repository_snapshot(ctx["root"], ctx["state_ref"])
    replay = _submit(ctx["root"], ctx["workflow"], revision,
                     f"{ctx['workflow']}:p2-v011-{name}", action, payload)
    case.assertEqual(replay["status"], "committed", f"{name}: replay returns the recorded receipt")
    case.assertEqual(repository_snapshot(ctx["root"], ctx["state_ref"]), before,
                     f"{name}: replay must not add a second effect")


def _b11_publisher_exited():
    """The recorded publisher host is gone (exact PID and start time) and nothing descends from it."""
    import contextlib
    import knowledge_process as process
    stack = contextlib.ExitStack()
    stack.enter_context(patch.object(process, "liveness", return_value={"status": "exited", "pid_reused": False}))
    stack.enter_context(patch.object(process, "scan_descendants",
                                     return_value={"status": "not_detected", "matches": []}))
    return stack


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
    """Phase 2 PRE (VP-011, REQ-006/007): a host crash around a Git publication is settled from marker and ref
    proof by cancel. Proven absent cancels the reservation; proven effect is recorded once with its actual OID
    (integrate debt, revert settlement, plan committed without approval); changed checkout bytes survive with
    checkout_drift and a fence; an unprovable effect is never cancelled and needs settle-uncertain-effect. The
    Git effect is never run a second time."""

    def test_p2_v011_integrate_crash_before_ref_cas_cancels_reservation_without_git_effect(self):
        ctx = _b11_integrate_crash(self, "before_cas")
        root, workflow = ctx["root"], ctx["workflow"]
        refs, delivery = _b11_refs(root), _b_delivery_refs(root, ctx["state_ref"])
        revision = _b_revision(ctx)
        result = _b_cancel(self, ctx, "integrate-before-cas", revision=revision)
        self.assertEqual(result["status"], "committed")
        self.assertEqual(_b_state(ctx)["current_state"], "CANCELLED")
        self.assertEqual(_b11_refs(root), refs, "a proven-absent reservation is cancelled, Git never runs")
        self.assertEqual(_b_delivery_refs(root, ctx["state_ref"]), delivery)
        self.assertEqual(_git(root, "rev-parse", ctx["frozen"]["target_ref"]), ctx["frozen"]["base_oid"])
        self.assertEqual(_git_code(root, "rev-parse", "--verify", "--quiet", ctx["marker"]), 1)
        self.assertNotIn("pending:" + ctx["operation_id"],
                         operations.inspect(root, workflow, host=ctx["host"])["blockers"])
        self.assertNotEqual(_b_attempt_record(ctx, ctx["attempt_id"])["status"], "integrated")
        before = repository_snapshot(root, ctx["state_ref"])
        replay = _submit(root, workflow, revision, f"{workflow}:p2-v010-integrate-before-cas", "cancel",
                         _b_cancel_payload(ctx))
        self.assertEqual(replay["status"], "committed")
        self.assertEqual(repository_snapshot(root, ctx["state_ref"]), before)

    def test_p2_v011_integrate_crash_after_checkout_sync_records_actual_oid_once_as_debt(self):
        ctx = _b11_integrate_crash(self, "after_sync")
        root, workflow, frozen = ctx["root"], ctx["workflow"], ctx["frozen"]
        refs, delivery = _b11_refs(root), _b_delivery_refs(root, ctx["state_ref"])
        revision = _b_revision(ctx)
        result = _b_cancel(self, ctx, "integrate-after-sync", revision=revision)
        self.assertEqual(result["status"], "committed")
        self.assertEqual(_b_state(ctx)["current_state"], "CANCELLED")
        self.assertEqual(_b11_refs(root), refs, "the actual effect is recorded; no second Git effect")
        self.assertEqual(_git(root, "rev-parse", frozen["target_ref"]), frozen["oid"])
        self.assertEqual(_git(root, "rev-parse", ctx["marker"]), frozen["oid"])
        self.assertEqual(_b_delivery_refs(root, ctx["state_ref"]), delivery)
        self.assertEqual(_path_bytes(ctx["target_path"]), b"terminal implementation\n")
        debt = _b11_view_key(self, ctx, "debt")
        self.assertEqual([entry["snapshot_oid"] for entry in debt], [frozen["oid"]],
                         "the integrate effect is recorded exactly once as debt of an undelivered receipt")
        self.assertNotIn("pending:" + ctx["operation_id"],
                         operations.inspect(root, workflow, host=ctx["host"])["blockers"])
        before = repository_snapshot(root, ctx["state_ref"])
        replay = _submit(root, workflow, revision, f"{workflow}:p2-v010-integrate-after-sync", "cancel",
                         _b_cancel_payload(ctx))
        self.assertEqual(replay["status"], "committed")
        self.assertEqual(repository_snapshot(root, ctx["state_ref"]), before)
        self.assertEqual(len(_b11_view_key(self, ctx, "debt")), 1)

    def test_p2_v011_integrate_crash_with_changed_checkout_keeps_user_bytes_and_fences_drift(self):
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
                refs, delivery = _b11_refs(root), _b_delivery_refs(root, ctx["state_ref"])
                result = _b_cancel(self, ctx, f"integrate-drift-{window}-{kind}")
                self.assertEqual(result["status"], "committed")
                self.assertEqual(_b_state(ctx)["current_state"], "CANCELLED")
                self.assertEqual(_b11_refs(root), refs, "drift never causes a second Git effect")
                self.assertEqual(_b_delivery_refs(root, ctx["state_ref"]), delivery)
                self.assertEqual(ctx["target_path"].read_bytes(), drift_bytes, "drifted bytes are never overwritten")
                if kind == "index":
                    self.assertEqual(_git_bytes(root, "show", ":" + allowed), drift_bytes)
                self.assertIn(allowed, [item["path"] for item in _b11_view_key(self, ctx, "checkout_drift")])
                self.assertTrue(
                    any(item.get("reason") == "checkout_drift" and item.get("resource") == allowed
                        for item in _b11_view_key(self, ctx, "fences")),
                    "the drifted path must be fenced with cause checkout_drift")
                self.assertEqual([entry["snapshot_oid"] for entry in _b11_view_key(self, ctx, "debt")],
                                 [frozen["oid"]], "the actual effect is recorded once")

    def test_p2_v011_plan_crash_after_ref_cas_records_effect_once_without_approval_or_second_effect(self):
        fx = _plan_review_fixture(self)
        root, workflow = fx["root"], fx["workflow"]
        candidate, operation_id, _, _ = PlanPublicationRecoveryTests._crash_after_ref_transaction(self, fx)
        intent = operations.operation(root, operation_id, host=fx["host"])["result"]["plan_publication"]
        published = _git(root, "rev-parse", fx["target_ref"])
        self.assertEqual(published, intent["oid"], "precondition: the plan ref transaction ran")
        refs, delivery = _b11_refs(root), _b_delivery_refs(root, fx["state_ref"])
        revision = _b_revision(fx)
        result = _b_cancel(self, fx, "plan-after-cas", revision=revision)
        self.assertEqual(result["status"], "committed")
        self.assertEqual(_b_state(fx)["current_state"], "CANCELLED")
        self.assertEqual(_b11_refs(root), refs, "the plan effect is recorded from the marker, never re-run")
        self.assertEqual(_git(root, "rev-parse", intent["marker"]), published)
        self.assertEqual(_b_delivery_refs(root, fx["state_ref"]), delivery)
        self.assertEqual((root / fx["dirty_rel"]).read_bytes(), fx["dirty_bytes"])
        self.assertNotEqual(_b_state(fx)["approval"].get("status"), "approved")
        rendered = _b11_rendered(fx)
        self.assertIn(published, rendered)
        self.assertNotIn("pending:" + operation_id,
                         operations.inspect(root, workflow, host=fx["host"])["blockers"])
        before = repository_snapshot(root, fx["state_ref"])
        replay = _submit(root, workflow, revision, f"{workflow}:p2-v010-plan-after-cas", "cancel",
                         _b_cancel_payload(fx))
        self.assertEqual(replay["status"], "committed")
        self.assertEqual(repository_snapshot(root, fx["state_ref"]), before)
        # The original recovery path can no longer publish a second time after cancel.
        _b11_refused(self, fx, "late-plan-recovery", "ordinary-publish", {"candidate": candidate})
        self.assertEqual(_b11_refs(root), refs)

    def test_p2_v011_unprovable_plan_marker_is_fenced_not_cancelled_and_settles_only_after_publisher_exit(self):
        fx = _plan_review_fixture(self)
        root = fx["root"]
        _, operation_id, _, _ = PlanPublicationRecoveryTests._crash_after_ref_transaction(self, fx)
        intent = operations.operation(root, operation_id, host=fx["host"])["result"]["plan_publication"]
        reservation = _b_state(fx)["operation_head"]
        self.assertEqual(json.loads((root / reservation["ref"]).read_bytes())["status"], "pending",
                         "precondition: the reservation is the pending state head")
        _b11_corrupt_marker(root, intent["marker"], intent["oid"])
        refs, delivery = _b11_refs(root), _b_delivery_refs(root, fx["state_ref"])
        result = _b_cancel(self, fx, "plan-uncertain")
        self.assertEqual(result["status"], "committed")
        self.assertEqual(_b_state(fx)["current_state"], "CANCELLED")
        self.assertEqual(_b11_refs(root), refs, "an unprovable effect is never re-run, nor treated as absent")
        self.assertEqual(_b_delivery_refs(root, fx["state_ref"]), delivery)
        self.assertNotEqual(_b_state(fx)["approval"].get("status"), "approved")
        fences = _b11_view_key(self, fx, "fences")
        self.assertTrue(set(fx["plan_paths"]) <= {item.get("resource") for item in fences},
                        "every known plan path is fenced")
        self.assertIn(operation_id, _b11_rendered(fx), "the unprovable reservation stays open")
        decision = _b11_decision(fx, "accept the current ref and plan bytes as the baseline")
        payload = {"reservation_ref": reservation, "user_decision_ref": decision}
        _b11_refused(self, fx, "settle-no-decision", "settle-uncertain-effect", {"reservation_ref": reservation})
        _b11_refused(self, fx, "settle-live-publisher", "settle-uncertain-effect", payload)
        revision = _b_revision(fx)
        with _b11_publisher_exited():
            settled = _b11_accepted(self, fx, "settle-uncertain", "settle-uncertain-effect", payload,
                                    revision=revision)
        self.assertEqual(settled["status"], "committed")
        self.assertIn("settled_uncertain", _b11_rendered(fx))
        self.assertEqual(_b11_refs(root), refs, "settling never runs Git")
        self.assertEqual(_b_delivery_refs(root, fx["state_ref"]), delivery)
        self.assertNotEqual(_b_state(fx)["approval"].get("status"), "approved")
        self.assertTrue({item["id"] for item in fences}
                        <= {item["id"] for item in _b11_view_key(self, fx, "fences")},
                        "settling does not release any other fence obligation")
        with _b11_publisher_exited():
            _b11_replay_stable(self, fx, "settle-uncertain", "settle-uncertain-effect", payload, revision)

    def test_p2_v011_unprovable_integrate_settles_uncertain_then_accept_as_is_closes_debt_without_git(self):
        ctx = _b11_integrate_crash(self, "after_sync")
        root, frozen = ctx["root"], ctx["frozen"]
        _b11_corrupt_marker(root, ctx["marker"], frozen["oid"])
        refs, delivery = _b11_refs(root), _b_delivery_refs(root, ctx["state_ref"])
        result = _b_cancel(self, ctx, "integrate-uncertain")
        self.assertEqual(result["status"], "committed")
        self.assertEqual(_b_state(ctx)["current_state"], "CANCELLED")
        self.assertEqual(_b11_refs(root), refs)
        self.assertEqual(_git(root, "rev-parse", frozen["target_ref"]), frozen["oid"])
        self.assertEqual(_b_delivery_refs(root, ctx["state_ref"]), delivery)
        fenced, _ = _b_has_fence(ctx)
        self.assertTrue(fenced, "known paths of an unprovable effect are fenced")
        self.assertIn(ctx["operation_id"], _b11_rendered(ctx), "the unprovable reservation stays open")
        decision = _b11_decision(ctx, "accept the current ref and path bytes as the baseline")
        payload = {"reservation_ref": ctx["reservation"], "user_decision_ref": decision}
        _b11_refused(self, ctx, "settle-no-decision", "settle-uncertain-effect",
                     {"reservation_ref": ctx["reservation"]})
        _b11_refused(self, ctx, "settle-live-publisher", "settle-uncertain-effect", payload)
        with _b11_publisher_exited():
            settled = _b11_accepted(self, ctx, "settle-uncertain", "settle-uncertain-effect", payload)
        self.assertEqual(settled["status"], "committed")
        rendered = _b11_rendered(ctx)
        self.assertIn("settled_uncertain", rendered)
        self.assertIn("uncertain", rendered)
        self.assertEqual(_b11_refs(root), refs, "settling never runs Git")
        self.assertEqual(_b_delivery_refs(root, ctx["state_ref"]), delivery, "settling creates no delivery")
        debt = _b11_view_key(self, ctx, "debt")
        self.assertEqual(len(debt), 1, "the uncertain receipt still owes its debt")
        receipt = debt[0]["receipt_ref"]
        for kind in ("revert", "invalidate"):
            _b11_refused(self, ctx, f"terminal-{kind}", "successor", {
                "kind": kind, "target": receipt, "reason": "terminal workflows cannot rewrite delivery",
                "user_decision_ref": _b11_decision(ctx, f"{kind} the uncertain receipt")})
        accept = {"kind": "accept-as-is", "target": receipt, "reason": "keep the verified baseline",
                  "user_decision_ref": _b11_decision(ctx, "keep this receipt as is")}
        revision = _b_revision(ctx)
        accepted = _b11_accepted(self, ctx, "accept-as-is", "successor", accept, revision=revision)
        self.assertEqual(accepted["status"], "committed")
        self.assertEqual(_b11_view_key(self, ctx, "debt"), [], "accept-as-is settles the debt")
        self.assertIn("kept_as_is", _b11_rendered(ctx))
        self.assertEqual(_b_state(ctx)["current_state"], "CANCELLED")
        self.assertEqual(_b11_refs(root), refs)
        self.assertEqual(_b_delivery_refs(root, ctx["state_ref"]), delivery)
        _b11_replay_stable(self, ctx, "accept-as-is", "successor", accept, revision)

    def test_p2_v011_revert_crash_windows_cancel_when_absent_and_record_reverted_once_when_done(self):
        for window in ("before_cas", "after_cas"):
            with self.subTest(window=window):
                ctx = _b11_retained_snapshot(self)
                root, workflow, frozen = ctx["root"], ctx["workflow"], ctx["frozen"]
                view = operations.inspect(root, workflow, host=ctx["host"])
                integrated = _submit(root, workflow, view["revision"], f"{workflow}:p2-v011-integrate",
                                     "reconcile-snapshot", ctx["payload"])
                self.assertEqual(integrated["result"]["disposition"], "integrated",
                                 "precondition: the receipt exists before the revert")
                self.assertEqual(_git(root, "rev-parse", frozen["target_ref"]), frozen["oid"])
                # An integrated attempt still waiting for delivery is a waiting return, not debt; debt (and a
                # closed frontier, which a revert needs) exists only after non-delivery.
                reason = _host_request(root, "put-evidence", {
                    "workflow_id": workflow, "name_hint": "p2-v011-non-delivery-reason.md",
                    "content_text": "Return is missing; keep the integrated delta and record non-delivery.\n"})["result"]
                non_delivered = _b11_accepted(self, ctx, "non-delivery", "non-delivery",
                                              {"attempt_id": ctx["attempt_id"], "reason_ref": reason})
                self.assertEqual(non_delivered["status"], "committed")
                self.assertEqual(_git(root, "rev-parse", frozen["target_ref"]), frozen["oid"],
                                 "non-delivery must not touch the integrated effect")
                receipt = _b11_view_key(self, ctx, "debt")[0]["receipt_ref"]
                refs_integrated = _b11_refs(root)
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
                refs_crash = _b11_refs(root)
                target = _git(root, "rev-parse", frozen["target_ref"])
                if window == "before_cas":
                    self.assertEqual(refs_crash, refs_integrated)
                else:
                    self.assertNotEqual(target, frozen["oid"], "the revert CAS moved the target ref")
                delivery = _b_delivery_refs(root, ctx["state_ref"])
                result = _b_cancel(self, ctx, f"revert-{window}")
                self.assertEqual(result["status"], "committed")
                self.assertEqual(_b_state(ctx)["current_state"], "CANCELLED")
                self.assertEqual(_b11_refs(root), refs_crash, "cancel never runs the revert a second time")
                self.assertEqual(_b_delivery_refs(root, ctx["state_ref"]), delivery)
                debt = _b11_view_key(self, ctx, "debt")
                if window == "before_cas":
                    self.assertEqual(len(debt), 1, "a cancelled revert reservation leaves the receipt debt open")
                    self.assertEqual(_git(root, "rev-parse", frozen["target_ref"]), frozen["oid"])
                else:
                    self.assertEqual(debt, [], "the actual revert is recorded once as the reverted settlement")
                    self.assertIn("reverted", _b11_rendered(ctx))
                    self.assertEqual(_git(root, "rev-parse", frozen["target_ref"]), target)


if __name__ == "__main__":
    unittest.main()
