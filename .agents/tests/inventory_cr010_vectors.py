"""CR-010 legacy-owner evidence and sessionless inventory policy vectors.

Every fixture is an isolated temporary git root; only the new methods are run.
"""
from __future__ import annotations

import copy
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
SCRIPTS = TESTS.parent / "scripts"
REPO = TESTS.parent.parent
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from check_knowledge_targets import CheckError, digest_bytes  # noqa: E402
from knowledge_bootstrap import canonical_bytes  # noqa: E402
import knowledge_lifecycle as lifecycle  # noqa: E402
import knowledge_recovery as recovery  # noqa: E402
import knowledge_runtime as runtime  # noqa: E402


def _remove_git_dir(path):
    def onerror(function, target, _info):
        os.chmod(target, stat.S_IWRITE)
        function(target)
    shutil.rmtree(path, onerror=onerror)


def _git(root, *args):
    result = subprocess.run(
        ["git", "-C", str(root), *args], capture_output=True, text=True,
        encoding="utf-8", check=True)
    return result.stdout


class _Fixture(unittest.TestCase):
    workflow_name = "wf_feature_development"

    def root(self, *, commit=True):
        root = Path(tempfile.mkdtemp(prefix="inventory-vector-")).resolve()
        self.addCleanup(_remove_git_dir, root)
        _git(root, "init", "-q")
        _git(root, "config", "user.name", "fixture")
        _git(root, "config", "user.email", "fixture@example.invalid")
        source = REPO / ".agents" / "orchestration"
        target = root / ".agents" / "orchestration"
        target.mkdir(parents=True)
        shutil.copytree(source / self.workflow_name, target / self.workflow_name)
        shutil.copy2(source / "runtime-state.common.schema.json",
                     target / "runtime-state.common.schema.json")
        (root / ".gitignore").write_text(".agents/orchestration/runtime/\n", encoding="utf-8")
        if commit:
            _git(root, "add", ".gitignore", ".agents/orchestration")
            _git(root, "commit", "-q", "-m", "fixture")
        return root

    @staticmethod
    def runtime_dir(root, workflow):
        folder = root / ".agents" / "orchestration" / "runtime"
        folder.mkdir(parents=True, exist_ok=True)
        return folder

    @staticmethod
    def evidence_name(workflow, name):
        return f".agents/orchestration/runtime/{workflow}-evidence/{name}"

    def save(self, root, workflow, name, value):
        ref = self.evidence_name(workflow, name)
        target = root / ref
        target.parent.mkdir(parents=True, exist_ok=True)
        raw = canonical_bytes(value)
        target.write_bytes(raw)
        return {"ref": ref, "sha256": digest_bytes(raw)}

    def state(self, workflow):
        model_text = (REPO / ".agents" / "orchestration" / self.workflow_name /
                      "state-model.md").read_text(encoding="utf-8")
        template = json.loads(re.search(
            r"## Runtime state template[\s\S]*?```json\n([\s\S]*?)\n```",
            model_text).group(1))
        state = copy.deepcopy(template)
        state["workflow_id"] = workflow
        state["workflow_name"] = self.workflow_name
        state["current_state"] = "COMPLETED"
        state["status"] = "completed"
        state["previous_state"] = "CODE_REVIEW"
        state["active_agent"] = "main"
        state["history"] = [{"state": "CODE_REVIEW", "agent": "code_reviewer",
                             "outcome": "completed", "at": "2026-10-24T12:00:00+00:00"}]
        state.setdefault("metadata", {})["updated_at"] = "2026-10-24T12:00:00+00:00"
        execution = state.setdefault("execution", {})
        if not isinstance(execution.get("project_knowledge"), dict):
            execution["project_knowledge"] = {}
        return state

    def write_state(self, root, workflow, state):
        target = self.runtime_dir(root, workflow) / f"{workflow}.json"
        target.write_bytes(canonical_bytes(state))
        return target

    def inventory(self, root, *, audit=False):
        return runtime.inventory(root, audit=audit)


class LegacyOwnerHistoricalTests(_Fixture):
    """CR-010: legacy owner evidence is accepted only for historical audit, not live paths."""

    workflow = "wf-legacy"
    owner = "a" * 64
    other_owner = "b" * 64
    session = "c" * 64

    def lifecycle_fixture(self):
        root = self.root(commit=False)
        root.joinpath(".git", "info", "exclude").write_text(
            ".agents/orchestration/runtime/\n", encoding="utf-8")
        folder = ".agents/orchestration/runtime/"
        active = {"ref": folder + "boundary.json", "sha256": "1" * 64}
        claim = {"ref": folder + "claim.json", "sha256": "2" * 64}
        boundary = {"workflow_id": self.workflow, "native_owner": self.owner,
                    "dispatch_id": "d-1", "role": "tester", "state": "TESTING",
                    "owner_epoch": "epoch-1"}
        base = {"workflow_id": self.workflow, "boundary": active, "claim": claim,
                "dispatch_id": "d-1", "role": "tester", "state": "TESTING"}
        admission = {**base, "contract": "knowledge-core-native-admission/v1",
                     "owner": self.owner, "tool_call_id": "call-1", "index": 0}
        admission_pointer = self._write_ref(
            root, lifecycle.lifecycle_ref(self.workflow, active, "admitted"),
            canonical_bytes(admission))
        start = {"contract": "knowledge-core-native-start/v1",
                 "admission": admission_pointer, "child_id": "child-1",
                 "session_sha256": self.session}
        start_pointer = self._write_ref(
            root, lifecycle.lifecycle_ref(self.workflow, active, "started"),
            canonical_bytes(start))
        terminal = {"contract": "knowledge-core-native-terminal/v1",
                    "admission": admission_pointer, "started": start_pointer,
                    "child_id": "child-1", "session_sha256": self.session,
                    "status": "completed"}
        self._write_ref(root, lifecycle.lifecycle_ref(self.workflow, active, "terminal"),
                        canonical_bytes(terminal))
        return root, active, claim, boundary

    @staticmethod
    def _write_ref(root, ref, raw):
        target = root / ref
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
        return {"ref": ref, "sha256": digest_bytes(raw)}

    def test_cr010_legacy_owner_lifecycle_historical_audit_only(self):
        root, active, claim, boundary = self.lifecycle_fixture()
        chain = lifecycle.inspect_lifecycle(root, self.workflow, active, boundary, claim,
                                            historical=True)
        self.assertEqual(chain["status"], "completed", chain)
        self.assertEqual(chain["terminal"]["ref"],
                         lifecycle.lifecycle_ref(self.workflow, active, "terminal"))
        # A live inspection refuses owner-only evidence with no attempt record.
        with self.assertRaisesRegex(CheckError, "Native invocation requires the original workflow and attempt"):
            lifecycle.inspect_lifecycle(root, self.workflow, active, boundary, claim,
                                       historical=False)
        with self.assertRaisesRegex(CheckError, "Native invocation requires the original workflow and attempt"):
            lifecycle.verify_retained(root, self.workflow, active, boundary, claim, chain,
                                      historical=False)
        lifecycle.verify_retained(root, self.workflow, active, boundary, claim, chain,
                                  historical=True)

    def test_cr010_mismatched_owner_rejected(self):
        root, active, claim, boundary = self.lifecycle_fixture()
        target = root / lifecycle.lifecycle_ref(self.workflow, active, "admitted")
        admission = json.loads(target.read_text(encoding="utf-8"))
        admission["owner"] = self.other_owner
        target.write_bytes(canonical_bytes(admission))
        with self.assertRaisesRegex(CheckError, "Native admission differs from exact claim or attempt"):
            lifecycle.inspect_lifecycle(root, self.workflow, active, boundary, claim,
                                        historical=True)
        bad = {**boundary, "native_owner": "not-a-digest"}
        with self.assertRaisesRegex(CheckError, "Invalid historical native owner"):
            lifecycle.inspect_lifecycle(root, self.workflow, active, bad, claim,
                                        historical=True)

    def test_cr010_retained_cancel_owner_epoch_mismatch_rejected(self):
        root = self.root(commit=False)
        workflow = self.workflow
        owner, epoch = self.owner, "epoch-1"
        intent = self.save(root, workflow, "intent.json",
                           {"workflow_id": workflow, "planned_paths": ["src/a.py"]})
        baseline = self.save(root, workflow, "baseline.json",
                             {"contract": "fixture/v1", "head": "d" * 40, "entries": {}})
        boundary = {"workflow_id": workflow, "native_owner": owner,
                    "owner_epoch": epoch, "intent_digest": intent["sha256"],
                    "baseline": baseline}
        boundary_pointer = self.save(root, workflow, "boundary.json", boundary)
        claim = {"ref": ".agents/orchestration/runtime/" + workflow + "-evidence/claim.json",
                 "sha256": "9" * 64}
        resolution = {"boundary": boundary_pointer, "claim": claim,
                      "native_lifecycle": {"status": "completed"}}
        observed_value = {"contract": "fixture/v1", "head": "d" * 40,
                          "entries": {"src/a.py": "e" * 64}}
        partial = self.save(root, workflow, "partial.json", {
            "contract": "knowledge-core-partial-mutation/v1", "workflow_id": workflow,
            "boundary": boundary_pointer, "claim": claim,
            "native_lifecycle": resolution["native_lifecycle"], "baseline": baseline,
            "observed_snapshot": observed_value, "changed_paths": ["src/a.py"]})
        stop = self.save(root, workflow, "stop.json", {
            "contract": "knowledge-core-stop-fence/v1", "workflow_id": workflow,
            "decision": "retain_boundary_and_owner", "native_owner": owner,
            "owner_epoch": epoch, "release_authorized": False,
            "successor_authorized": False, "boundary": boundary_pointer,
            "claim": claim, "intent": intent, "confirmation": {},
            "history_digest": "f" * 64})
        value = recovery.retained_cancel_value(root, workflow, boundary, resolution,
                                               stop, partial, historical=True)
        self.assertIsInstance(value, dict, value)
        self.assertEqual(value["decision"], "retain_for_cancellation", value)
        # Mismatched epoch and mismatched owner are both rejected.
        for replacement in ({"owner_epoch": "epoch-2"}, {"native_owner": self.other_owner}):
            forged = self.save(root, workflow, "stop-forged.json", {
                "contract": "knowledge-core-stop-fence/v1", "workflow_id": workflow,
                "decision": "retain_boundary_and_owner", "native_owner": owner,
                "owner_epoch": epoch, "release_authorized": False,
                "successor_authorized": False, "boundary": boundary_pointer,
                "claim": claim, "intent": intent, "confirmation": {},
                "history_digest": "f" * 64, **replacement})
            with self.assertRaisesRegex(CheckError, "Retained cancellation requires original bound explicit stop authority"):
                recovery.retained_cancel_value(root, workflow, boundary, resolution,
                                               forged, partial, historical=True)


class InventoryPolicyTests(_Fixture):
    """Vectors 2 and 3: settlement warnings and runtime directory policy."""

    def terminal_fixture(self, workflow="wf-inv"):
        root = self.root()
        state = self.state(workflow)
        self.write_state(root, workflow, state)
        return root, workflow, state

    def test_cr010_inventory_historical_audit_failure_warning_alone_is_settled(self):
        root, workflow, _ = self.terminal_fixture()
        result = self.inventory(root, audit=True)
        self.assertTrue(result["complete"], result)
        self.assertFalse(result["unsettled"], result)
        self.assertEqual(len(result["workflows"]), 1, result)
        row = result["workflows"][0]
        self.assertEqual((row["workflow_id"], row["settled"]), (workflow, True), row)
        self.assertEqual(row["reasons"], [], row)
        self.assertTrue(row["warnings"], row)
        self.assertIn("terminal_audit_failed", row["warnings"][0], row)

    def test_cr010_inventory_warning_plus_live_controls_is_unsettled(self):
        cases = (
            ("outstanding_attempt", "open attempt"),
            ("unmatched_claim", "integrated attempt without claim record"),
            ("interruption_cleanup_pending", "pending interruption cleanup"),
            ("unsettled_delegated_writer", "delegated-writer reservation without marker"),
        )
        for reason, label in cases:
            with self.subTest(reason=reason, label=label):
                root, workflow, state = self.terminal_fixture(f"wf-{reason}")
                k = state["execution"]["project_knowledge"]
                if reason == "unsettled_delegated_writer":
                    digest = "d" * 64
                    ref = self.evidence_name(workflow, f"core-writer-{digest}.json")
                    target = root / ref
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(canonical_bytes({
                        "contract": "knowledge-core-delegated-writer/v1",
                        "workflow_id": workflow, "attempt_id": "missing-attempt"}))
                else:
                    from knowledge_operations import _request_digest
                    aid = "a" * 64
                    status = {"outstanding_attempt": "open",
                              "unmatched_claim": "integrated",
                              "interruption_cleanup_pending": "interrupted"}[reason]
                    attempt = {"workflow_id": workflow, "attempt_id": aid,
                               "dispatch_id": "d-1", "role": "implementer",
                               "phase": "IMPLEMENTATION", "host": "e" * 64,
                               "status": status, "claim": {"ref": "unused", "sha256": "0" * 64},
                               "allowed_paths": []}
                    if status == "interrupted":
                        attempt["outcome"] = "interrupted"
                    attempt_pointer = self.save(root, workflow, "attempt.json", attempt)
                    k["attempts"] = {aid: attempt_pointer}
                    if reason != "unmatched_claim":
                        claim_request = {"workflow_id": workflow,
                                         "operation_id": f"{workflow}:claim-1",
                                         "action": "claim", "payload": {}}
                        claim = self.save(root, workflow, "claim.json", {
                            "contract": "knowledge-operation/v1",
                            "request": claim_request,
                            "request_sha256": _request_digest(claim_request),
                            "result": {"attempt_id": aid}, "status": "committed",
                            "error": None, "previous": None})
                        state["operation_head"] = claim
                        if reason == "interruption_cleanup_pending":
                            post_state = copy.deepcopy(state)
                            post_state["execution"]["project_knowledge"]["attempts"] = {
                                aid: attempt_pointer}
                            post_state.pop("operation_head", None)
                            post = self.save(root, workflow, "post-interruption.json", post_state)
                            interrupted_request = {
                                "workflow_id": workflow,
                                "operation_id": f"{workflow}:interrupt-1",
                                "action": "interrupted", "payload": {"attempt_id": aid}}
                            interrupted = self.save(root, workflow, "interrupted.json", {
                                "contract": "knowledge-operation/v1",
                                "request": interrupted_request,
                                "request_sha256": _request_digest(interrupted_request),
                                "result": {"attempt_id": aid}, "status": "committed",
                                "error": None, "postimage": post, "previous": claim})
                            state["operation_head"] = interrupted
                self.write_state(root, workflow, state)
                result = self.inventory(root, audit=True)
                self.assertTrue(result["complete"], result)
                self.assertTrue(result["unsettled"], result)
                row = result["workflows"][0]
                self.assertFalse(row["settled"], row)
                self.assertIn(reason, row["reasons"], row)
                self.assertIn("terminal_audit_failed", " ".join(row["warnings"]), row)

    def test_cr010_inventory_ignores_known_dirs_and_unknown_dir_breaks_completeness(self):
        root = self.root()
        linked = Path(tempfile.mkdtemp(prefix="inventory-linked-")).resolve()
        self.addCleanup(_remove_git_dir, linked)
        _git(root, "worktree", "add", "-q", "--detach", str(linked))
        workflow = "wf-shared"
        main_runtime = self.runtime_dir(root, workflow)
        linked_runtime = self.runtime_dir(linked, workflow)
        for runtime_dir in (main_runtime, self.runtime_dir(root, "wf-other"), linked_runtime):
            runtime_dir.mkdir(parents=True, exist_ok=True)
        # The linked checkout shares workflow_id with the main root.
        for target in (root, linked):
            self.write_state(target, workflow, self.state(workflow))
        self.write_state(root, "wf-other", self.state("wf-other"))
        (main_runtime / ".advisor-sessions").mkdir()
        (linked_runtime / "review-evidence").mkdir()
        result = self.inventory(root)
        self.assertTrue(result["complete"], result)
        self.assertFalse(result["unsettled"], result)
        self.assertEqual(set(result["ignored"]),
                         {str(main_runtime / ".advisor-sessions"),
                          str(linked_runtime / "review-evidence")}, result)
        rows = [row for row in result["workflows"] if row["workflow_id"] == workflow]
        self.assertEqual(len(rows), 2, rows)
        self.assertEqual({row["root"] for row in rows}, {str(root), str(linked)}, rows)
        self.assertTrue(all(row["settled"] for row in rows), rows)
        # An unknown directory is not silently ignored.
        (main_runtime / "foreign-dir").mkdir()
        broken = self.inventory(root)
        self.assertFalse(broken["complete"], broken)
        self.assertTrue(broken["unsettled"], broken)
        self.assertNotIn(str(main_runtime / "foreign-dir"), broken["ignored"])

    def test_cr010_inventory_malformed_state_is_incomplete_and_unsettled(self):
        root, workflow, _ = self.terminal_fixture()
        bad = self.runtime_dir(root, "wf-bad") / "wf-bad.json"
        bad.write_text("{not json", encoding="utf-8")
        result = self.inventory(root)
        self.assertFalse(result["complete"], result)
        self.assertTrue(result["unsettled"], result)
        self.assertNotIn("wf-bad", [row["workflow_id"] for row in result["workflows"]])
        self.assertIn(workflow, [row["workflow_id"] for row in result["workflows"]])


class TesterStageReconcileGateTests(unittest.TestCase):
    """Open tester attempts block all tester-stage mutations until reconciliation."""

    def serve(self, root, method, params):
        import knowledge_operations as operations
        import knowledge_process as process
        root = Path(root).resolve(strict=True)
        capability = "a" * 64
        envelope = {"capability": capability, "root": str(root),
                    "actor": {"kind": "main"}, "method": method, "params": params}
        return operations._serve_request(
            root, process.host_identity(os.getppid()), capability.encode(),
            json.dumps(envelope).encode("utf-8"))

    def test_cr002_unreconciled_attempt_refuses_tester_stage_changes_without_mutation(self):
        from test_runtime_state_publication import (OperationsHost, armed_operations_fixture,
                                                   claim_open_attempt)
        import knowledge_operations as operations
        root, workflow, state_ref = armed_operations_fixture(self)
        host = OperationsHost(root)
        claim_open_attempt(self, operations, root, workflow, state_ref, host=host)
        runtime_dir = root / ".agents" / "orchestration" / "runtime"

        def snapshot_tree():
            return {path.relative_to(root).as_posix(): path.read_bytes()
                    for path in runtime_dir.rglob("*") if path.is_file()}
        before = snapshot_tree()
        cases = (
            ["open", "--workflow-id", workflow],
            ["close", "--workflow-id", workflow],
            ["abandon", "--workflow-id", workflow,
             "--cycle-token", "0" * 64, "--expected-state-sha256", "0" * 64],
        )
        for argv in cases:
            with self.subTest(action=argv[0]):
                with self.assertRaises(operations.OperationError) as caught:
                    self.serve(root, "tester-stage", {"argv": argv})
                self.assertEqual(caught.exception.code, "slot_busy")
                self.assertEqual(snapshot_tree(), before)

    def test_cr002_close_after_reconcile_snapshot_integrate_succeeds(self):
        import io
        from contextlib import redirect_stdout
        import test_knowledge_candidate_integration as integration
        base = Path(tempfile.mkdtemp(prefix="s-native-cr002-")).resolve()
        self.addCleanup(_remove_git_dir, base)
        captured = io.StringIO()
        with redirect_stdout(captured):
            integration.s_native_build(base, "IMPLEMENTATION")
        result = json.loads(captured.getvalue().strip().splitlines()[-1])
        self.assertIn("s_pre_close_testing", result["captures"])
        self.assertIn("s_sealed_testing", result["captures"])


class SealedCloseExceptionTests(unittest.TestCase):
    """CR-013: exercise the exception on genuinely claimed native attempts."""

    @staticmethod
    def repository_state(root):
        runtime = root / ".agents" / "orchestration" / "runtime"
        files = {path.relative_to(root).as_posix(): path.read_bytes()
                 for path in runtime.rglob("*") if path.is_file()}
        refs = subprocess.run(["git", "-C", str(root), "show-ref"],
                              capture_output=True, text=True, check=False).stdout
        return files, refs

    def test_cr013_early_close_refused_and_sealed_integrate_requires_rejection(self):
        import test_knowledge_candidate_integration as integration
        integration.CandidateIntegrationTests.run_s_stages(self, sealed_host_probe=True)

    def test_cr013_close_exception_refuses_foreign_cycle_multiple_and_infrastructure(self):
        import knowledge_operations as operations
        import test_knowledge_candidate_integration as integration

        checked = []

        def check_infrastructure(phase, root, workflow, state_ref, attempt_id,
                                 dispatch_id, role, session):
            self.assertEqual(phase, "started")
            proof_ref = f".agents/orchestration/runtime/{workflow}-evidence/infrastructure-proof.json"
            proof_path = root / proof_ref
            raw = canonical_bytes({"fixture": "signed infrastructure absence"})
            proof_path.write_bytes(raw)
            proof = {"ref": proof_ref, "sha256": digest_bytes(raw)}
            frozen = integration._host_request(root, "native-event", {
                "workflow_id": workflow, "attempt_id": attempt_id,
                "event": {"tool_call_id": dispatch_id, "index": 0, "role": role,
                          "status": "failed", "child_id": dispatch_id,
                          "session_file": str(session), "infrastructure_evidence": proof}})["result"]
            self.assertIsNotNone(frozen["snapshot"])
            state = json.loads((root / state_ref).read_text(encoding="utf-8"))
            rows = list(operations._attempts(root, workflow, state["execution"]["project_knowledge"]))
            self.assertEqual(len(rows), 1)
            self.assertFalse(operations._can_seal_terminal(root, state, *rows[0]))
            before = self.repository_state(root)
            with self.assertRaises(operations.OperationError) as refused:
                integration._host_request(root, "tester-stage", {
                    "argv": ["close", "--workflow-id", workflow]})
            self.assertEqual(refused.exception.code, "slot_busy")
            self.assertEqual(self.repository_state(root), before)
            checked.append(True)
            return True

        integration.CandidateIntegrationTests.run_s_stages(self, sealed_host_probe=True)
        integration.CandidateIntegrationTests.run_s_stages(
            self, sealed_host_probe=True, sealed_hook=check_infrastructure)
        self.assertEqual(checked, [True])


if __name__ == "__main__":
    unittest.main()
