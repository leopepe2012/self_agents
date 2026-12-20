"""Recovery and historical audit regressions; no real runner attestation."""
import sys
import json
import tempfile
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import knowledge_core as core
import knowledge_recovery as recovery
from check_knowledge_targets import CheckError, canonical_digest, digest_bytes
from knowledge_bootstrap import canonical_bytes
import knowledge_lifecycle as lifecycle
import knowledge_result_lineage as lineage

_SHARED_G1_BUILD = None


class IndexedReturnRoutingTests(unittest.TestCase):
    def test_legacy_index_routes_only_to_original_evidence_reconciliation(self):
        dispatch = {"dispatch_id": "d1", "result_contract": "result-contract/v1",
                    "agent": "tester", "variant": "tester.pre"}
        row = {**dispatch, "result_ref": "original.md", "acceptance_ref": "acceptance.json"}
        state = {"workflow_id": "w", "execution": {"project_knowledge": {}},
                 "metadata": {"raw_context": {"agent_outputs": [row]}}}
        boundary = {"dispatch_id": "d1", "dispatch": {"ref": "dispatch.json"}}
        with patch.object(recovery, "pointer", return_value=dispatch):
            status = recovery.indexed_return_status(Path("."), state, {}, boundary)
            self.assertEqual(status["action"], "reconcile_indexed_return")
            self.assertTrue(status["requires_original_evidence"])
            self.assertFalse(status["retry_safe"])
            self.assertNotIn("request", status)
            state["metadata"]["raw_context"]["agent_outputs"].append(dict(row))
            self.assertEqual(recovery.indexed_return_status(Path("."), state, {}, boundary)["action"],
                             "hold_or_quarantine_successor")

    def test_protected_candidate_routes_exact_pins_or_holds(self):
        dispatch = {"dispatch_id": "d1", "result_contract": "result-contract/v1",
                    "agent": "tester", "variant": "tester.pre"}
        active = {"ref": "boundary.json", "sha256": "a"*64}
        ref = {"ref": "candidate.json", "sha256": "b"*64}
        state = {"workflow_id": "w", "execution": {"project_knowledge": {
                    "contract_profile": "knowledge-core/flex-v2"}},
                 "metadata": {"raw_context": {"agent_outputs": [{**dispatch, "candidate": ref}]}}}
        boundary = {"dispatch_id": "d1", "dispatch": {"ref": "dispatch.json"},
                    "role":"tester","state":"PRE_IMPLEMENT_TESTING","contract":core.MUTATION}
        request = {key: {"ref": key + ".json", "sha256": "c"*64}
                   for key in ("return", "ordinary_evidence", "acceptance")}
        with patch.object(recovery, "pointer", return_value=dispatch), \
                patch.object(lineage, "verified_record", return_value={"boundary": active, **request}), \
                patch.object(lineage, "selected_candidate", return_value=ref):
            status = recovery.indexed_return_status(Path("."), state, active, boundary)
            self.assertEqual(status["request"], request)
            self.assertEqual(status["operation"],"finalize-return")
            self.assertEqual(status["boundary"],active)
            self.assertFalse(status["completed_review_requires_original_review_report"])
            self.assertFalse(status["transition_authorized"])
        with patch.object(recovery, "pointer", return_value=dispatch), \
                patch.object(lineage, "verified_record", side_effect=CheckError("evidence_unusable", "changed")):
            status = recovery.indexed_return_status(Path("."), state, active, boundary)
            self.assertEqual(status["action"], "hold_or_quarantine_successor")
            self.assertNotIn("request", status)


class RetainedArtifactSnapshotTests(unittest.TestCase):
    def setup(self, tmp):
        root = Path(tmp)
        subprocess.run(["git", "init", "-q"], cwd=root, check=True)
        (root / ".git/info/exclude").write_text(".agents/orchestration/runtime/\n")
        folder = root / ".agents/orchestration/runtime/w-evidence"
        folder.mkdir(parents=True)
        old = b'{"report":"old"}\n'
        original = {"ref": ".agents/orchestration/runtime/w-evidence/test-report.json", "sha256": digest_bytes(old)}
        snap = {"ref": f".agents/orchestration/runtime/w-evidence/core-artifact-{digest_bytes(old)}.bin",
                "sha256": digest_bytes(old)}
        (root / original["ref"]).write_bytes(b'{"report":"new"}\n')  # canonical slot overwritten
        (root / snap["ref"]).write_bytes(old)
        return root, original, snap, [({}, {"artifact_snapshots": [{"original": original, "snapshot": snap}]})]

    def test_overwritten_canonical_report_resolves_to_retained_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, original, snap, records = self.setup(tmp)
            retained = lineage.committed_evidence_map(root, "w", records, historical=True)
            self.assertEqual(lineage.retained_evidence_pointer(original, retained), snap)
            self.assertEqual(core.pointer(root, "w", lineage.retained_evidence_pointer(original, retained),
                                          json=False, historical=True), b'{"report":"old"}\n')
            # A different digest at the same path is never mapped by pathname.
            other = {"ref": original["ref"], "sha256": "c" * 64}
            self.assertEqual(lineage.retained_evidence_pointer(other, retained), other)

    def test_tampered_or_misnamed_snapshot_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, original, snap, records = self.setup(tmp)
            (root / snap["ref"]).write_bytes(b"tampered\n")
            with self.assertRaises(CheckError):
                lineage.committed_evidence_map(root, "w", records, historical=True)
        with tempfile.TemporaryDirectory() as tmp:
            root, original, snap, records = self.setup(tmp)
            records[0][1]["artifact_snapshots"][0]["snapshot"] = {"ref": original["ref"], "sha256": original["sha256"]}
            with self.assertRaises(CheckError):
                lineage.committed_evidence_map(root, "w", records, historical=True)


class RecoveryTests(unittest.TestCase):
    def test_native_lifecycle_correlates_exact_claim_and_child(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            subprocess.run(["git","init","-q"],cwd=root,check=True)
            (root/".git/info/exclude").write_text(".agents/orchestration/runtime/\n")
            workflow="w"
            folder=root/".agents/orchestration/runtime/w-evidence"
            folder.mkdir(parents=True)
            boundary={"ref":".agents/orchestration/runtime/w-evidence/b.json","sha256":"a"*64}
            claim={"ref":".agents/orchestration/runtime/w-evidence/c.json","sha256":"b"*64}
            b={"workflow_id":"w","attempt_id":"e"*64,"dispatch_id":"d","role":"tester","state":"TESTING"}
            def put(phase,value):
                ref=lifecycle.lifecycle_ref(workflow,boundary,phase)
                raw=(json.dumps(value)+"\n").encode()
                (root/ref).write_bytes(raw)
                return {"ref":ref,"sha256":digest_bytes(raw)}
            def inspect():
                return lifecycle.inspect_lifecycle(root,workflow,boundary,b,claim)
            self.assertEqual(inspect()["status"],"unknown")
            veto=put("vetoed",{"contract":"knowledge-core-native-veto/v1","workflow_id":"w",
                 "boundary":boundary,"claim":claim,"dispatch_id":"d","role":"tester","state":"TESTING",
                 "attempt_id":"e"*64,"tool_call_id":"call","index":0,"reason":"own admission veto"})
            chain=inspect()
            self.assertEqual(chain,{"status":"vetoed","veto":veto})
            lifecycle.verify_retained(root,workflow,boundary,b,claim,chain,historical=True)
            (root/veto["ref"]).unlink()
            admission=put("admitted",{"contract":"knowledge-core-native-admission/v1","workflow_id":"w",
                 "boundary":boundary,"claim":claim,"dispatch_id":"d","role":"tester","state":"TESTING",
                 "attempt_id":"e"*64,"tool_call_id":"call","index":0})
            self.assertEqual(inspect()["status"],"admitted")
            start=put("started",{"contract":"knowledge-core-native-start/v1","admission":admission,
                                  "child_id":"actual","session_sha256":"d"*64})
            self.assertEqual(inspect()["status"],"started")
            terminal={"contract":"knowledge-core-native-terminal/v1","admission":admission,"started":start,
                      "child_id":"foreign","session_sha256":"d"*64,"status":"failed"}
            put("terminal",terminal)
            with self.assertRaises(CheckError):
                inspect()
            terminal["child_id"]="actual"
            put("terminal",terminal)
            chain=inspect()
            self.assertEqual(chain["status"],"failed")
            lifecycle.verify_retained(root,workflow,boundary,b,claim,chain,historical=True)
            terminal["status"]="completed"
            put("terminal",terminal)
            with self.assertRaises(CheckError):
                lifecycle.verify_retained(root,workflow,boundary,b,claim,chain,historical=True)

    def test_historical_pointer_needs_no_git_but_checks_hash(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ref = ".agents/orchestration/runtime/w-evidence/e.json"
            target = root / ref
            target.parent.mkdir(parents=True)
            target.write_bytes(b'{}')
            p = {"ref": ref, "sha256": digest_bytes(b'{}')}
            self.assertEqual(core.pointer(root, "w", p, historical=True), {})
            target.write_bytes(b'{"changed":true}')
            with self.assertRaises(CheckError):
                core.pointer(root, "w", p, historical=True)

    def test_recover_requires_matching_committed_boundary(self):
        active = {"ref": "a", "sha256": "b"}
        with patch.object(recovery, "context", return_value=({}, {}, "w")), \
                patch.object(recovery, "closed", return_value=[]):
            with self.assertRaises(CheckError):
                recovery.committed_owner(Path("."), {}, active)
        with patch.object(recovery, "context", return_value=({}, {}, "w")), \
                patch.object(recovery, "closed", return_value=[({}, {"boundary": {"ref": "other", "sha256": "c"}})]):
            with self.assertRaises(CheckError):
                recovery.committed_owner(Path("."), {}, active)
        with patch.object(recovery, "context", return_value=({}, {}, "w")), \
                patch.object(recovery, "closed", return_value=[({}, {"boundary": active})]):
            self.assertEqual(recovery.committed_owner(Path("."), {}, active)["outcome"], "lease_already_released")

    def test_outstanding_blocks_committed_lease_recovery(self):
        with patch.object(recovery, "context", return_value=({"expected_review": {"ref": "a"}}, {}, "w")):
            with self.assertRaises(CheckError):
                recovery.committed_owner(Path("."), {}, {})

    def test_no_start_requires_outstanding(self):
        with patch.object(recovery, "context", return_value=({}, {}, "w")), \
                patch.object(recovery, "closed", return_value=[]):
            with self.assertRaises(CheckError):
                recovery.no_start(Path("."), {}, {})

    def test_no_start_rejects_unknown_execution(self):
        active = {"ref": "a"}
        k = {"outstanding_boundary": active, "intent": {"sha256": "i"}}
        state = {"current_state": "IMPLEMENTATION", "active_agent": "implementer"}
        boundary = {"contract": core.MUTATION, "workflow_id": "w", "state": "IMPLEMENTATION",
                    "role": "implementer", "intent_digest": "i", "dispatch_id": "d"}
        with patch.object(recovery, "context", return_value=(k, {}, "w")), \
                patch.object(recovery, "closed", return_value=[]), \
                patch.object(recovery, "pointer", side_effect=[boundary, {"outcome": "unknown"}]):
            with self.assertRaises(CheckError):
                recovery.no_start(Path("."), state, {"diagnostic": {}})


def _host_request(root, method, params, *, reservation=None):
    from test_runtime_state_publication import host_request
    return host_request(root, method, params, reservation=reservation)


def host_submit(root, workflow, revision, operation_id, action, payload, *, host=None, **kwargs):
    return _host_request(root, "submit", {
        "workflow_id": workflow, "expected_revision": revision,
        "operation_id": operation_id, "action": action, "payload": payload})["result"]


def host_writer(root, params, *, host=None):
    return _host_request(root, "delegated-writer", params)["result"]


def host_callback(root, workflow, attempt_id, event, *, host=None, reservation=None):
    return _host_request(root, "native-event", {
        "workflow_id": workflow, "attempt_id": attempt_id, "event": event},
        reservation=reservation)["result"]


class SessionlessAttemptLifecycleTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        (self.root / ".git/info/exclude").write_text(".agents/orchestration/runtime/\n", encoding="utf-8")

    def write(self, name, value):
        ref = ".agents/orchestration/runtime/w-evidence/" + name
        raw = canonical_bytes(value)
        target = self.root / ref
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
        return {"ref": ref, "sha256": digest_bytes(raw)}

    def test_p1_v004_unbound_unknown_execution_cannot_certify_a_return(self):
        active = self.write("boundary.json", {
            "contract": "knowledge-core-boundary/v1", "workflow_id": "w",
            "dispatch_id": "d", "role": "tester", "state": "TESTING",
            "attempt_id": canonical_digest({"workflow_id": "w", "dispatch_id": "d"}),
            "intent_digest": "a" * 64, "allowed_paths": ["src/a.py"]
        })
        boundary = json.loads((self.root / active["ref"]).read_text(encoding="utf-8"))
        claim = {"ref": ".agents/orchestration/runtime/w-evidence/claim.json", "sha256": "b" * 64}
        with self.assertRaises(CheckError):
            lifecycle.for_resolution(self.root, "w", active, boundary, claim)

    def test_p1_v004_substituted_child_or_changed_digest_is_rejected(self):
        active = self.write("boundary.json", {
            "contract": "knowledge-core-boundary/v1", "workflow_id": "w",
            "dispatch_id": "d", "role": "tester", "state": "TESTING",
            "attempt_id": canonical_digest({"workflow_id": "w", "dispatch_id": "d"}),
            "intent_digest": "a" * 64, "allowed_paths": ["src/a.py"]
        })
        boundary = lifecycle.strict_json((self.root / active["ref"]).read_bytes(),
                                         active["ref"], "core_lifecycle_invalid")
        claim = {"ref": ".agents/orchestration/runtime/w-evidence/claim.json", "sha256": "b" * 64}

        def put(phase, value):
            ref = lifecycle.lifecycle_ref("w", active, phase)
            raw = canonical_bytes(value)
            target = self.root / ref
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw)
            return {"ref": ref, "sha256": digest_bytes(raw)}

        admission = put("admitted", {
            "contract": "knowledge-core-native-admission/v1", "workflow_id": "w",
            "boundary": active, "claim": claim, "dispatch_id": "d", "role": "tester",
            "state": "TESTING", "attempt_id": boundary["attempt_id"],
            "tool_call_id": "call", "index": 0
        })
        started = put("started", {
            "contract": "knowledge-core-native-start/v1", "admission": admission,
            "child_id": "actual-child", "session_sha256": "c" * 64
        })
        put("terminal", {
            "contract": "knowledge-core-native-terminal/v1", "admission": admission,
            "started": started, "child_id": "substituted-child",
            "session_sha256": "c" * 64, "status": "completed"
        })
        with self.assertRaises(CheckError):
            lifecycle.inspect_lifecycle(self.root, "w", active, boundary, claim)

    def _shared_armed_fixture(self):
        import atexit
        import copy
        import shutil
        from test_knowledge_candidate_integration import remove_git_dir
        global _SHARED_G1_BUILD
        if _SHARED_G1_BUILD is None or not _SHARED_G1_BUILD.is_dir():
            base = Path(tempfile.mkdtemp(prefix="p1-shared-source-"))
            driver = Path(__file__).with_name("test_knowledge_candidate_integration.py")
            completed = subprocess.run(
                [sys.executable, str(driver), "g1-shared-build", str(base)],
                cwd=str(driver.parent), capture_output=True, text=True, encoding="utf-8",
                timeout=360)
            self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
            _SHARED_G1_BUILD = Path(json.loads(
                completed.stdout.strip().splitlines()[-1])["root"])
            atexit.register(remove_git_dir, base)
        root = Path(tempfile.mkdtemp(prefix="p1-shared-copy-"))
        self.addCleanup(remove_git_dir, root)
        shutil.copytree(_SHARED_G1_BUILD, root, dirs_exist_ok=True)
        runtime = root / ".agents/orchestration/runtime"
        states = [item for item in runtime.glob("*.json") if not item.name.startswith(".")]
        self.assertEqual(len(states), 1)
        workflow = states[0].stem
        state_ref = states[0].relative_to(root).as_posix()
        for relative in (".knowledge-core-session-binding.json",
                         f"{workflow}-evidence/core-session-binding.json"):
            (runtime / relative).unlink(missing_ok=True)
        for key, value in (("user.name", "Fixture"), ("user.email", "fixture@example.invalid"),
                           ("commit.gpgsign", "false")):
            subprocess.run(["git", "config", key, value], cwd=root, check=True,
                           capture_output=True)
        return root, workflow, state_ref

    def _open_parent_for_delegation(self, module, root, workflow, state_ref, host, *,
                                    parent_tool="parent-call", child_id="parent-child"):
        from test_runtime_state_publication import claim_open_attempt
        opened = claim_open_attempt(self, module, root, workflow, state_ref, host=host)
        attempt_id, boundary = opened["attempt_id"], opened["boundary"]
        active, claim = opened["payload"]["boundary"], opened["payload"]["claim"]
        parent_workspace = Path(opened["response"]["result"]["workspace"])
        import os
        fd, session_name = tempfile.mkstemp(suffix=".jsonl", dir=root.parent)
        os.close(fd)
        session_file = Path(session_name)
        session_file.write_text("{}\n", encoding="utf-8")
        self.addCleanup(session_file.unlink, missing_ok=True)
        host_callback(root, workflow, attempt_id, {
            "tool_call_id": parent_tool, "index": 0, "role": boundary["role"],
            "status": "admitted"}, reservation=opened["reservation"])
        host_callback(root, workflow, attempt_id, {
            "tool_call_id": parent_tool, "index": 0, "role": boundary["role"],
            "status": "started", "child_id": child_id,
            "session_file": str(session_file.resolve())})
        state_now = json.loads((root / state_ref).read_text(encoding="utf-8"))
        parent_marker_ref = f".agents/orchestration/runtime/{workflow}-evidence/core-parent-live.json"
        attempt_ptr = state_now["execution"]["project_knowledge"]["attempts"][attempt_id]
        attempt_value = json.loads((root / attempt_ptr["ref"]).read_text(encoding="utf-8"))
        workspace_record = attempt_value["workspace_record"]
        return {
            "attempt_id": attempt_id, "boundary": boundary, "active": active, "claim": claim,
            "parent_workspace": parent_workspace, "workspace_record": workspace_record,
            "base_oid": workspace_record["base_oid"], "target_ref": workspace_record["target_ref"],
            "parent_tool": parent_tool, "child_id": child_id, "session_file": session_file,
            "parent_marker_ref": parent_marker_ref,
            "boundary_sha": active["sha256"],
        }

    @staticmethod
    def _path_bytes(path):
        return Path(path).read_bytes() if Path(path).exists() else None

    @staticmethod
    def _restore_path(path, original):
        path = Path(path)
        if original is None:
            path.unlink(missing_ok=True)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(original)

    @staticmethod
    def _git_at(cwd, *arguments):
        completed = subprocess.run(["git", *arguments], cwd=cwd, capture_output=True,
                                   text=True, encoding="utf-8")
        if completed.returncode != 0:
            raise AssertionError(completed.stdout + completed.stderr)
        return completed.stdout.strip()

    def _delegated_production_paths(self, boundary, count=2):
        paths = [path for path in boundary["allowed_paths"] if path.startswith("src/")]
        self.assertGreaterEqual(len(paths), count, boundary["allowed_paths"])
        return paths[:count]

    def _faulted_interrupted_attempt(self, module, *, supersede_delegated=True):
        import uuid
        from knowledge_lifecycle import lifecycle_ref
        from knowledge_worktree import _parent_record
        from test_runtime_state_publication import (
            OperationsHost, armed_operations_fixture, claim_open_attempt, pointer_file)

        root, workflow, state_ref = armed_operations_fixture(self)
        host = OperationsHost(root)
        opened = claim_open_attempt(self, module, root, workflow, state_ref, host=host)
        attempt_id, boundary = opened["attempt_id"], opened["boundary"]
        active, claim = opened["payload"]["boundary"], opened["payload"]["claim"]
        tool_call = "cleanup-call"
        admission = pointer_file(
            root, lifecycle_ref(workflow, active, "admitted"),
            {"contract": "knowledge-core-native-admission/v1", "workflow_id": workflow,
             "boundary": active, "claim": claim, "dispatch_id": boundary["dispatch_id"],
             "role": boundary["role"], "state": boundary["state"],
             "attempt_id": boundary["attempt_id"], "tool_call_id": tool_call, "index": 0})
        started_value = {"contract": "knowledge-core-native-start/v1", "admission": admission,
                         "child_id": "cleanup-child", "session_sha256": "d" * 64}
        started = pointer_file(
            root, lifecycle_ref(workflow, active, "started"), started_value)
        state_now = json.loads((root / state_ref).read_text(encoding="utf-8"))
        prefix = f".agents/orchestration/runtime/{workflow}-evidence/"
        parent_ref = prefix + "core-parent-live.json"
        parent_value = _parent_record(
            state_now, attempt_id, active, claim, started_value, tool_call)
        pointer_file(root, parent_ref, parent_value)
        delegated_ref = prefix + "core-delegated-writer-live.json"
        delegated_value = {
            "contract": "knowledge-core-delegated-writer/v1", "workflow_id": workflow,
            "claim": claim, "parent_id": "cleanup-child", "child_id": "cleanup-child.worker",
            "parent_tool_call_id": "cleanup-nested",
            "allowed_paths": [boundary["allowed_paths"][0]],
        }
        pointer_file(root, delegated_ref, delegated_value)
        view = module.inspect(root, workflow, host=host)
        operation_id = f"{workflow}:interrupt-cleanup-{uuid.uuid4().hex[:8]}"
        payload = {"attempt_id": attempt_id, "consent": None}
        exited = staticmethod(lambda: [{"ProcessId": 77, "ParentProcessId": 1, "CreationDate": "9000"}])
        with patch.object(module, "_release_markers", side_effect=OSError("simulated unlink failure")), \
                patch.object(module._BridgeHost, "rows", exited):
            first = host_submit(
                root, workflow, view["revision"], operation_id, "interrupted", payload,
                host=host)
        self.assertEqual(first["status"], "committed")
        self.assertEqual(first["result"]["outcome"], "interrupted")
        self.assertTrue((root / parent_ref).is_file())
        self.assertTrue((root / delegated_ref).is_file())
        raw_state = json.loads((root / state_ref).read_text(encoding="utf-8"))
        attempt_ptr = raw_state["execution"]["project_knowledge"]["attempts"][attempt_id]
        attempt_value = json.loads((root / attempt_ptr["ref"]).read_text(encoding="utf-8"))
        self.assertEqual([item["ref"] for item in attempt_value["retired_markers"]],
                         [delegated_ref, parent_ref])
        for marker in attempt_value["retired_markers"]:
            self.assertEqual(set(marker), {"ref", "sha256", "value"})
        if supersede_delegated:
            newer_value = {**delegated_value, "child_id": "cleanup-child.other",
                           "parent_tool_call_id": "newer-reservation"}
            pointer_file(root, delegated_ref, newer_value)
        newer_raw = (root / delegated_ref).read_bytes()
        parent_raw = (root / parent_ref).read_bytes()
        pending_view = module.inspect(root, workflow, host=host)
        self.assertIn("interruption_cleanup_pending:" + attempt_id,
                      pending_view["blockers"])
        self.assertEqual((root / state_ref).read_bytes(),
                         canonical_bytes(raw_state))
        self.assertEqual((root / parent_ref).read_bytes(), parent_raw)
        self.assertEqual((root / delegated_ref).read_bytes(), newer_raw)
        return {
            "root": root, "workflow": workflow, "state_ref": state_ref, "host": host,
            "boundary": boundary, "attempt_id": attempt_id, "first": first,
            "operation_id": operation_id, "payload": payload, "original_view": view,
            "parent_ref": parent_ref, "delegated_ref": delegated_ref,
            "parent_raw": parent_raw, "newer_raw": newer_raw,
            "marker_bytes": {parent_ref: parent_raw, delegated_ref: newer_raw},
            "workspace_record": attempt_value["workspace_record"],
            "state_bytes": (root / state_ref).read_bytes(),
            "pending_view": pending_view,
        }

    def test_p1_v007_cleanup_pending_replay_removes_exact_markers_and_inspect_stays_readonly(self):
        from knowledge_snapshot import freeze
        from test_runtime_state_publication import require_operations_module
        module = require_operations_module(self)
        fx = self._faulted_interrupted_attempt(module)
        root, workflow, host = fx["root"], fx["workflow"], fx["host"]
        replay = host_submit(
            root, workflow, fx["original_view"]["revision"], fx["operation_id"],
            "interrupted", fx["payload"], host=host)
        self.assertEqual(replay["status"], "committed")
        self.assertEqual(replay["revision"], fx["first"]["revision"])
        self.assertEqual(replay["result"], fx["first"]["result"])
        self.assertEqual((root / fx["state_ref"]).read_bytes(), fx["state_bytes"])
        self.assertFalse((root / fx["parent_ref"]).exists())
        self.assertEqual((root / fx["delegated_ref"]).read_bytes(), fx["newer_raw"])
        with self.assertRaises(CheckError) as retired:
            freeze(root, fx["workspace_record"])
        self.assertEqual(retired.exception.code, "workspace_retired")
        after = module.inspect(root, workflow, host=host)
        self.assertNotIn("interruption_cleanup_pending:" + fx["attempt_id"], after["blockers"])

    def test_p1_v007_cleanup_pending_replacement_arm_and_claim_clean_before_admission(self):
        import copy
        from knowledge_snapshot import freeze
        from test_runtime_state_publication import pointer_file, require_operations_module
        module = require_operations_module(self)
        fx = self._faulted_interrupted_attempt(module)
        root, workflow, host = fx["root"], fx["workflow"], fx["host"]
        state = json.loads((root / fx["state_ref"]).read_text(encoding="utf-8"))
        evidence_prefix = f".agents/orchestration/runtime/{workflow}-evidence/"
        original_dispatch = json.loads(
            (root / fx["boundary"]["dispatch"]["ref"]).read_text(encoding="utf-8"))
        replacement_dispatch_value = copy.deepcopy(original_dispatch)
        replacement_dispatch_id = "cleanup-replacement-dispatch"
        replacement_dispatch_value["dispatch_id"] = replacement_dispatch_id
        replacement_dispatch = pointer_file(
            root, evidence_prefix + "cleanup-replacement-dispatch.json",
            replacement_dispatch_value)
        allowed_paths = fx["boundary"]["allowed_paths"]
        # Preparation is a pure guard check; suspend live marker files only while
        # preparing, then restore exact bytes before any replacement publication.
        for ref in fx["marker_bytes"]:
            (root / ref).unlink()
        try:
            prepared = core.prepare(root, state, {"dispatch": replacement_dispatch,
                                                 "allowed_paths": allowed_paths})
        finally:
            for ref, raw in fx["marker_bytes"].items():
                (root / ref).parent.mkdir(parents=True, exist_ok=True)
                (root / ref).write_bytes(raw)
        baseline = pointer_file(root, evidence_prefix + "cleanup-replacement-baseline.json",
                                prepared["baseline"])
        preflight = pointer_file(root, evidence_prefix + "cleanup-replacement-preflight.json",
                                 prepared["preflight"])
        replacement_boundary_value = {
            **prepared["boundary"], "baseline": baseline, "preflight": preflight,
        }
        replacement_boundary = pointer_file(
            root, evidence_prefix + "cleanup-replacement-boundary.json",
            replacement_boundary_value)
        arm_view = module.inspect(root, workflow, host=host)
        arm_request = {"dispatch": replacement_dispatch, "allowed_paths": allowed_paths,
                       "boundary": replacement_boundary, "baseline": baseline,
                       "preflight": preflight}
        with self.assertRaises(module.OperationError) as blocked:
            host_submit(
                root, workflow, arm_view["revision"],
                f"{workflow}:cleanup-replacement-arm", "arm", arm_request, host=host)
        self.assertEqual(blocked.exception.code, "core_worktree_lease_invalid")
        self.assertFalse((root / fx["parent_ref"]).exists())
        self.assertEqual((root / fx["delegated_ref"]).read_bytes(), fx["newer_raw"])
        with self.assertRaises(CheckError) as retired:
            freeze(root, fx["workspace_record"])
        self.assertEqual(retired.exception.code, "workspace_retired")
        # The newer marker's own owner removes it; only then may replacement admit.
        (root / fx["delegated_ref"]).unlink()
        retry_view = module.inspect(root, workflow, host=host)
        armed = host_submit(
            root, workflow, retry_view["revision"],
            f"{workflow}:cleanup-replacement-arm-retry", "arm", arm_request, host=host)
        self.assertEqual(armed["status"], "committed")
        replacement_claim = pointer_file(
            root, evidence_prefix + "cleanup-replacement-claim.json",
            {"contract": "knowledge-core-dispatch-claim/v1", "workflow_id": workflow,
             "boundary": replacement_boundary, "dispatch_id": replacement_dispatch_id,
             "intent_digest": replacement_boundary_value["intent_digest"]})
        after_arm = module.inspect(root, workflow, host=host)
        claimed = host_submit(
            root, workflow, after_arm["revision"],
            f"{workflow}:cleanup-replacement-claim", "claim",
            {"boundary": replacement_boundary, "claim": replacement_claim}, host=host)
        self.assertEqual(claimed["status"], "committed")
        self.assertEqual(claimed["result"]["outcome"], "claimed")
        self.assertNotEqual(claimed["result"]["attempt_id"], fx["attempt_id"])
        final = module.inspect(root, workflow, host=host)
        self.assertNotIn("interruption_cleanup_pending:" + fx["attempt_id"], final["blockers"])
        self.assertIn(claimed["result"]["attempt_id"], final["outstanding_attempt_ids"])

    def test_p1_v008_nested_delegated_writer_handback_preserves_parent_workspace_and_branch(self):
        from test_runtime_state_publication import OperationsHost, require_operations_module
        module = require_operations_module(self)
        root, workflow, state_ref = self._shared_armed_fixture()
        host = OperationsHost(root)
        setup = self._open_parent_for_delegation(module, root, workflow, state_ref, host)
        parent_workspace = setup["parent_workspace"]
        parent_path, worker_path = self._delegated_production_paths(setup["boundary"])
        parent_file = parent_workspace / parent_path
        worker_file = parent_workspace / worker_path
        original_worker = self._path_bytes(worker_file)
        params = {
            "workflow_id": workflow, "attempt_id": setup["attempt_id"],
            "parent_id": setup["child_id"], "child_id": setup["child_id"] + ".worker",
            "parent_tool_call_id": "nested-call", "allowed_paths": [worker_path],
        }
        # A dirty path inside the reserved worker scope refuses reserve as parent_path_dirty.
        self._restore_path(worker_file, b"dirty reserved parent\n")
        with self.assertRaises(module.OperationError) as dirty:
            host_writer(root, {**params, "status": "reserve"}, host=host)
        self.assertEqual(dirty.exception.code, "parent_path_dirty")
        self.assertEqual(dirty.exception.details, {"paths": [worker_path]})
        self.assertEqual(worker_file.read_bytes(), b"dirty reserved parent\n")
        self._restore_path(worker_file, original_worker)
        # An unrelated dirty parent path is preserved and does not block reservation.
        self._restore_path(parent_file, b"parent own change\n")
        reserved = host_writer(root, {**params, "status": "reserve"}, host=host)
        nested = Path(reserved["workspace"])
        self.assertTrue(nested.is_absolute())
        self.assertNotEqual(nested.resolve(), parent_workspace.resolve())
        marker_dir = root / f".agents/orchestration/runtime/{workflow}-evidence"
        delegated_marker = marker_dir / "core-delegated-writer-live.json"
        parent_marker = root / setup["parent_marker_ref"]
        self.assertTrue(delegated_marker.is_file())
        self.assertTrue(parent_marker.is_file())
        nested_file = nested / worker_path
        nested_file.parent.mkdir(parents=True, exist_ok=True)
        nested_file.write_bytes(b"worker change\n")
        self.assertEqual(self._path_bytes(worker_file), original_worker)
        self.assertEqual(parent_file.read_bytes(), b"parent own change\n")
        self.assertEqual(self._git_at(parent_workspace, "rev-parse", "HEAD"), setup["base_oid"])
        self.assertEqual(self._git_at(root, "rev-parse", setup["target_ref"]), setup["base_oid"])
        parent_terminal = {
            "tool_call_id": setup["parent_tool"], "index": 0, "role": setup["boundary"]["role"],
            "status": "completed", "child_id": setup["child_id"],
            "session_file": str(setup["session_file"].resolve()),
        }
        terminal_ref = lifecycle.lifecycle_ref(workflow, setup["active"], "terminal")
        with self.assertRaises(CheckError) as busy:
            host_callback(root, workflow, setup["attempt_id"], parent_terminal, host=host)
        self.assertEqual(busy.exception.code, "slot_busy")
        self.assertFalse((root / terminal_ref).exists())
        completed_params = {**params, "status": "completed"}
        handback = host_writer(root, completed_params, host=host)
        self.assertEqual(handback["disposition"], "integrated")
        self.assertEqual(handback["workspace"], str(nested))
        self.assertEqual(handback["reasons"], [])
        self.assertFalse(delegated_marker.exists())
        self.assertTrue(parent_marker.is_file())
        replay = host_writer(root, completed_params, host=host)
        self.assertEqual(replay, handback)
        self.assertEqual(parent_file.read_bytes(), b"parent own change\n")
        self.assertEqual(worker_file.read_bytes(), b"worker change\n")
        self.assertEqual(self._git_at(parent_workspace, "rev-parse", "HEAD"), setup["base_oid"])
        self.assertEqual(self._git_at(root, "rev-parse", setup["target_ref"]), setup["base_oid"])
        frozen = host_callback(root, workflow, setup["attempt_id"], parent_terminal, host=host)
        self.assertEqual(frozen["snapshot"]["base_oid"], setup["base_oid"])
        self.assertFalse(parent_marker.exists())
        view = module.inspect(root, workflow, host=host)
        reconciled = host_submit(
            root, workflow, view["revision"], f"{workflow}:reconcile-parent",
            "reconcile-snapshot",
            {"attempt_id": setup["attempt_id"], "oid": frozen["snapshot"]["oid"],
             "expected_old_oid": setup["base_oid"], "decision": "integrate"}, host=host)
        self.assertEqual(reconciled["status"], "committed")
        self.assertEqual(reconciled["result"]["disposition"], "integrated")
        self.assertEqual((root / parent_path).read_bytes(), b"parent own change\n")
        self.assertEqual((root / worker_path).read_bytes(), b"worker change\n")
        self.assertEqual(self._git_at(root, "rev-parse", setup["target_ref"]),
                         frozen["snapshot"]["oid"])

    def test_p1_v008_delegated_handback_rejects_parent_conflict_and_out_of_scope_delta(self):
        from test_runtime_state_publication import OperationsHost, require_operations_module
        module = require_operations_module(self)
        root, workflow, state_ref = self._shared_armed_fixture()
        host = OperationsHost(root)
        setup = self._open_parent_for_delegation(module, root, workflow, state_ref, host)
        parent_path, worker_path = self._delegated_production_paths(setup["boundary"])
        parent_workspace = setup["parent_workspace"]
        worker_target = parent_workspace / worker_path
        original = self._path_bytes(worker_target)
        params = {
            "workflow_id": workflow, "attempt_id": setup["attempt_id"],
            "parent_id": setup["child_id"], "child_id": setup["child_id"] + ".worker",
            "parent_tool_call_id": "nested-call", "allowed_paths": [worker_path],
        }
        nested = Path(host_writer(
            root, {**params, "status": "reserve"}, host=host)["workspace"])
        nested_file = nested / worker_path
        nested_file.parent.mkdir(parents=True, exist_ok=True)
        nested_file.write_bytes(b"worker change\n")
        self._restore_path(worker_target, b"parent concurrent change\n")
        handback = host_writer(
            root, {**params, "status": "completed"}, host=host)
        self.assertEqual(handback["disposition"], "rejected")
        self.assertIn({"path": worker_path, "code": "parent_changed"}, handback["reasons"])
        self.assertEqual(worker_target.read_bytes(), b"parent concurrent change\n")
        marker = root / f".agents/orchestration/runtime/{workflow}-evidence/core-delegated-writer-live.json"
        self.assertFalse(marker.exists())
        replay = host_writer(root, {**params, "status": "completed"}, host=host)
        self.assertEqual(replay, handback)

        out_root, out_workflow, out_state = self._shared_armed_fixture()
        out_host = OperationsHost(out_root)
        out_setup = self._open_parent_for_delegation(
            module, out_root, out_workflow, out_state, out_host)
        out_parent_path, out_worker_path = self._delegated_production_paths(out_setup["boundary"])
        out_parent = out_setup["parent_workspace"]
        out_params = {
            "workflow_id": out_workflow, "attempt_id": out_setup["attempt_id"],
            "parent_id": out_setup["child_id"], "child_id": out_setup["child_id"] + ".worker",
            "parent_tool_call_id": "nested-call", "allowed_paths": [out_worker_path],
        }
        out_nested = Path(host_writer(
            out_root, {**out_params, "status": "reserve"}, host=out_host)["workspace"])
        out_original = self._path_bytes(out_parent / out_worker_path)
        outside = out_nested / "src/outside.py"
        outside.parent.mkdir(parents=True, exist_ok=True)
        outside.write_bytes(b"out of scope worker delta\n")
        (out_nested / out_worker_path).parent.mkdir(parents=True, exist_ok=True)
        (out_nested / out_worker_path).write_bytes(b"approved worker delta\n")
        rejected = host_writer(
            out_root, {**out_params, "status": "completed"}, host=out_host)
        self.assertEqual(rejected["disposition"], "rejected")
        self.assertIn({"path": "src/outside.py", "code": "outside_scope"}, rejected["reasons"])
        self.assertEqual(self._path_bytes(out_parent / out_worker_path), out_original)
        self.assertFalse((out_root / f".agents/orchestration/runtime/{out_workflow}-evidence/core-delegated-writer-live.json").exists())

    def test_p1_v008_delegated_handback_race_rolls_back_first_path_preserving_concurrent_edit(self):
        from test_runtime_state_publication import OperationsHost, require_operations_module
        module = require_operations_module(self)
        root, workflow, state_ref = self._shared_armed_fixture()
        host = OperationsHost(root)
        setup = self._open_parent_for_delegation(module, root, workflow, state_ref, host)
        paths = self._delegated_production_paths(setup["boundary"], count=2)
        parent_workspace = setup["parent_workspace"]
        originals = {path: self._path_bytes(parent_workspace / path) for path in paths}
        params = {
            "workflow_id": workflow, "attempt_id": setup["attempt_id"],
            "parent_id": setup["child_id"], "child_id": setup["child_id"] + ".worker",
            "parent_tool_call_id": "nested-call", "allowed_paths": paths,
        }
        nested = Path(host_writer(
            root, {**params, "status": "reserve"}, host=host)["workspace"])
        for index, path in enumerate(paths):
            target = nested / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(f"worker {index}\n".encode())
        import knowledge_snapshot as snapshot_module
        from unittest.mock import patch
        touched = sorted(paths)
        real_replace = snapshot_module.os.replace
        injected = []
        race_path = parent_workspace / touched[1]
        first_path = (parent_workspace / touched[0]).resolve()
        def racing_replace(source, destination):
            result = real_replace(source, destination)
            if Path(destination).resolve() == first_path:
                race_path.parent.mkdir(parents=True, exist_ok=True)
                race_path.write_bytes(b"concurrent parent edit\n")
                injected.append(True)
            return result
        with patch.object(snapshot_module.os, "replace", side_effect=racing_replace):
            handback = host_writer(
                root, {**params, "status": "completed"}, host=host)
        self.assertEqual(injected, [True], "first install replacement must be intercepted")
        self.assertEqual(handback["disposition"], "rejected")
        self.assertIn({"path": touched[1], "code": "parent_changed"}, handback["reasons"])
        self.assertEqual(self._path_bytes(parent_workspace / touched[0]), originals[touched[0]],
                         "first installed path must roll back to parent bytes")
        self.assertEqual(race_path.read_bytes(), b"concurrent parent edit\n")
        marker = root / f".agents/orchestration/runtime/{workflow}-evidence/core-delegated-writer-live.json"
        self.assertFalse(marker.exists())

    def test_p1_v008_delegated_handback_rejects_unrepresentable_worker_chmod_and_parent_mode_change(self):
        from test_runtime_state_publication import OperationsHost, require_operations_module
        module = require_operations_module(self)
        root, workflow, state_ref = self._shared_armed_fixture()
        host = OperationsHost(root)
        setup = self._open_parent_for_delegation(module, root, workflow, state_ref, host)
        parent_path, worker_path = self._delegated_production_paths(setup["boundary"])
        params = {
            "workflow_id": workflow, "attempt_id": setup["attempt_id"],
            "parent_id": setup["child_id"], "child_id": setup["child_id"] + ".worker",
            "parent_tool_call_id": "nested-call", "allowed_paths": [worker_path],
        }
        nested = Path(host_writer(
            root, {**params, "status": "reserve"}, host=host)["workspace"])
        original_worker = self._path_bytes(setup["parent_workspace"] / worker_path)
        nested_file = nested / worker_path
        nested_file.parent.mkdir(parents=True, exist_ok=True)
        nested_file.write_bytes(b"worker executable mode\n")
        subprocess.run(["git", "add", "--", worker_path], cwd=nested, check=True,
                       capture_output=True)
        subprocess.run(["git", "update-index", "--chmod=+x", "--", worker_path],
                       cwd=nested, check=True, capture_output=True)
        mode_rejected = host_writer(
            root, {**params, "status": "completed"}, host=host)
        self.assertEqual(mode_rejected["disposition"], "rejected")
        self.assertIn({"path": worker_path, "code": "unrepresentable_mode"},
                      mode_rejected["reasons"])
        self.assertEqual(self._path_bytes(setup["parent_workspace"] / worker_path),
                         original_worker)

        parent_root, parent_workflow, parent_state = self._shared_armed_fixture()
        parent_host = OperationsHost(parent_root)
        parent_setup = self._open_parent_for_delegation(
            module, parent_root, parent_workflow, parent_state, parent_host)
        parent_allowed, parent_reserved = self._delegated_production_paths(parent_setup["boundary"])
        parent_params = {
            "workflow_id": parent_workflow, "attempt_id": parent_setup["attempt_id"],
            "parent_id": parent_setup["child_id"],
            "child_id": parent_setup["child_id"] + ".worker",
            "parent_tool_call_id": "nested-call", "allowed_paths": [parent_reserved],
        }
        parent_nested = Path(host_writer(
            parent_root, {**parent_params, "status": "reserve"}, host=parent_host)["workspace"])
        nested_target = parent_nested / parent_reserved
        nested_target.parent.mkdir(parents=True, exist_ok=True)
        nested_target.write_bytes(b"worker delta\n")
        parent_candidate = parent_setup["parent_workspace"] / parent_reserved
        self.assertTrue(parent_candidate.is_file(), parent_candidate)
        original_parent = parent_candidate.read_bytes()
        before_stage = self._git_at(parent_setup["parent_workspace"], "ls-files", "-s", "--",
                                    parent_reserved)
        subprocess.run(["git", "update-index", "--chmod=+x", "--", parent_reserved],
                       cwd=parent_setup["parent_workspace"], check=True, capture_output=True)
        after_stage = self._git_at(parent_setup["parent_workspace"], "ls-files", "-s", "--",
                                   parent_reserved)
        self.assertTrue(before_stage.startswith("100644 "), before_stage)
        self.assertTrue(after_stage.startswith("100755 "), after_stage)
        self.assertEqual(parent_candidate.read_bytes(), original_parent,
                         "parent mode conflict must not alter tracked bytes")
        self.assertEqual(before_stage.split()[1], after_stage.split()[1],
                         "parent mode conflict must preserve the blob ID")
        parent_rejected = host_writer(
            parent_root, {**parent_params, "status": "completed"}, host=parent_host)
        self.assertEqual(parent_rejected["disposition"], "rejected")
        self.assertIn({"path": parent_reserved, "code": "parent_changed"},
                      parent_rejected["reasons"])
        self.assertEqual(parent_candidate.read_bytes(), original_parent)

    def test_p1_v007_interrupted_retires_only_its_attempt_and_replacement_keeps_late_callback_original(self):
        import copy
        import json
        import tempfile
        import uuid
        from test_runtime_state_publication import (
            OperationsHost, armed_operations_fixture, claim_open_attempt, drive_omp_hook,
            pointer_file, require_operations_module)
        operations = require_operations_module(self)
        root, workflow, state_ref = armed_operations_fixture(self)
        host = OperationsHost(root)
        opened = claim_open_attempt(self, operations, root, workflow, state_ref, host=host)
        original_id = opened["attempt_id"]
        original_boundary = opened["boundary"]
        original_response = opened["response"]

        sessions = tempfile.TemporaryDirectory()
        self.addCleanup(sessions.cleanup)
        session_root = Path(sessions.name)
        main_session = session_root / "main.jsonl"
        original_child_session = session_root / "original-child.jsonl"
        main_session.write_text("{}\n", encoding="utf-8")
        original_child_session.write_text("{}\n", encoding="utf-8")
        pointer_file(
            root, lifecycle.lifecycle_ref(workflow, opened["payload"]["boundary"], "admitted"),
            {"contract": "knowledge-core-native-admission/v1", "workflow_id": workflow,
             "boundary": opened["payload"]["boundary"], "claim": opened["payload"]["claim"],
             "dispatch_id": original_boundary["dispatch_id"], "role": original_boundary["role"],
             "state": original_boundary["state"], "attempt_id": original_boundary["attempt_id"],
             "tool_call_id": "p1-original-call", "index": 0})
        started = drive_omp_hook(root, main_session, lifecycle={
            "parentToolCallId": "p1-original-call", "index": 0,
            "agent": original_boundary["role"], "id": "p1-original-child",
            "sessionFile": str(original_child_session), "status": "started",
        })
        self.assertTrue(started["handled"], started)
        started_view = operations.inspect(root, workflow, host=host)
        original_attempt = next(item for item in started_view["attempts"]
                                if item["attempt_id"] == original_id)
        self.assertEqual(original_attempt["child_id"], "p1-original-child")
        self.assertIsNone(original_attempt["terminal"])

        view = operations.inspect(root, workflow, host=host)
        exited = staticmethod(lambda: [{"ProcessId": 77, "ParentProcessId": 1, "CreationDate": "9000"}])
        with patch.object(operations._BridgeHost, "rows", exited):
            interrupted = host_submit(
                root, workflow, view["revision"], f"{workflow}:interrupt-original",
                "interrupted", {"attempt_id": original_id, "consent": None}, host=host)
        self.assertEqual(interrupted["status"], "committed")
        self.assertEqual(interrupted["action"], "interrupted")
        result = interrupted["result"]
        self.assertEqual(result["outcome"], "interrupted")
        self.assertEqual(result["attempt_id"], original_id)
        self.assertFalse(result["outstanding"])
        self.assertFalse(result["delivered"])
        self.assertIsNone(result["consent"])
        self.assertTrue(result["replacement_allowed"])
        self.assertEqual(result["probe"]["scan"], {"status": "not_detected", "matches": []})
        after_interrupt = operations.inspect(root, workflow, host=host)
        old_view = next(item for item in after_interrupt["attempts"]
                        if item["attempt_id"] == original_id)
        self.assertEqual(old_view["status"], "interrupted")
        self.assertFalse(old_view["outstanding"])
        self.assertIsNone(old_view["terminal"])
        self.assertEqual(old_view["late_events"], [])
        self.assertNotIn(original_id, after_interrupt["outstanding_attempt_ids"])

        state = json.loads((root / state_ref).read_text(encoding="utf-8"))
        original_dispatch = json.loads(
            (root / original_boundary["dispatch"]["ref"]).read_text(encoding="utf-8"))
        replacement_dispatch_value = copy.deepcopy(original_dispatch)
        replacement_dispatch_id = "p1-replacement-dispatch"
        self.assertNotEqual(replacement_dispatch_id, original_dispatch["dispatch_id"])
        replacement_dispatch_value["dispatch_id"] = replacement_dispatch_id
        evidence_prefix = f".agents/orchestration/runtime/{workflow}-evidence/"
        replacement_dispatch = pointer_file(
            root, evidence_prefix + f"p1-dispatch-{uuid.uuid4().hex}.json",
            replacement_dispatch_value)
        allowed_paths = original_boundary["allowed_paths"]
        prepared = core.prepare(root, state, {"dispatch": replacement_dispatch,
                                             "allowed_paths": allowed_paths})
        baseline = pointer_file(root, evidence_prefix + f"p1-baseline-{uuid.uuid4().hex}.json",
                                prepared["baseline"])
        preflight = pointer_file(root, evidence_prefix + f"p1-preflight-{uuid.uuid4().hex}.json",
                                 prepared["preflight"])
        replacement_boundary_value = {
            **prepared["boundary"], "baseline": baseline, "preflight": preflight,
        }
        replacement_boundary = pointer_file(
            root, evidence_prefix + f"p1-boundary-{uuid.uuid4().hex}.json",
            replacement_boundary_value)
        arm_request = {"dispatch": replacement_dispatch, "allowed_paths": allowed_paths,
                       "boundary": replacement_boundary, "baseline": baseline,
                       "preflight": preflight}
        arm_view = operations.inspect(root, workflow, host=host)
        armed = host_submit(root, workflow, arm_view["revision"],
                                  f"{workflow}:arm-replacement", "arm", arm_request, host=host)
        self.assertEqual(armed["status"], "committed")
        after_arm = operations.inspect(root, workflow, host=host)
        replacement_claim = pointer_file(
            root, evidence_prefix + f"p1-claim-replacement-{uuid.uuid4().hex}.json",
            {"contract": "knowledge-core-dispatch-claim/v1", "workflow_id": workflow,
             "boundary": replacement_boundary, "dispatch_id": replacement_dispatch_id,
             "intent_digest": replacement_boundary_value["intent_digest"]})
        replacement_payload = {"boundary": replacement_boundary, "claim": replacement_claim}
        claimed = host_submit(root, workflow, after_arm["revision"],
                                    f"{workflow}:claim-replacement", "claim",
                                    replacement_payload, host=host)
        self.assertEqual(claimed["status"], "committed")
        self.assertEqual(claimed["result"]["outcome"], "claimed")
        replacement_id = claimed["result"]["attempt_id"]
        self.assertNotEqual(replacement_id, original_id)
        self.assertEqual(claimed["result"]["dispatch_id"], replacement_dispatch_id)
        new_workspace = claimed["result"]["workspace"]
        old_workspace = original_response["result"]["workspace"]
        self.assertIsInstance(new_workspace, str)
        if old_workspace is not None:
            self.assertNotEqual(new_workspace, old_workspace)
        after_claim = operations.inspect(root, workflow, host=host)
        self.assertEqual(after_claim["outstanding_attempt_ids"], [replacement_id])
        old_after_claim = next(item for item in after_claim["attempts"]
                               if item["attempt_id"] == original_id)
        self.assertEqual(old_after_claim["status"], "interrupted")

        replacement_child_session = session_root / "replacement-child.jsonl"
        replacement_child_session.write_text("{}\n", encoding="utf-8")
        pointer_file(
            root, lifecycle.lifecycle_ref(workflow, replacement_boundary, "admitted"),
            {"contract": "knowledge-core-native-admission/v1", "workflow_id": workflow,
             "boundary": replacement_boundary, "claim": replacement_claim,
             "dispatch_id": replacement_dispatch_id, "role": replacement_boundary_value["role"],
             "state": replacement_boundary_value["state"],
             "attempt_id": replacement_boundary_value["attempt_id"],
             "tool_call_id": "p1-replacement-call", "index": 0})
        replacement_started = drive_omp_hook(root, main_session, lifecycle={
            "parentToolCallId": "p1-replacement-call", "index": 0,
            "agent": replacement_boundary_value["role"], "id": "p1-replacement-child",
            "sessionFile": str(replacement_child_session), "status": "started",
        })
        self.assertTrue(replacement_started["handled"], replacement_started)
        before_late = operations.inspect(root, workflow, host=host)
        successor_before = next(item for item in before_late["attempts"]
                                if item["attempt_id"] == replacement_id)
        self.assertEqual(successor_before["child_id"], "p1-replacement-child")

        late = drive_omp_hook(root, main_session, lifecycle={
            "parentToolCallId": "p1-original-call", "index": 0,
            "agent": original_boundary["role"], "id": "p1-original-child",
            "sessionFile": str(original_child_session), "status": "completed",
        })
        self.assertTrue(late["handled"], late)
        after_late = operations.inspect(root, workflow, host=host)
        old_late = next(item for item in after_late["attempts"]
                        if item["attempt_id"] == original_id)
        self.assertEqual(old_late["status"], "interrupted")
        self.assertFalse(old_late["outstanding"])
        self.assertIsNone(old_late["terminal"])
        self.assertEqual(len(old_late["late_events"]), 1)
        callback_pointer = old_late["late_events"][0]
        self.assertEqual(set(callback_pointer), {"ref", "sha256"})
        callback_raw = (root / callback_pointer["ref"]).read_bytes()
        self.assertEqual(digest_bytes(callback_raw), callback_pointer["sha256"])
        successor_after = next(item for item in after_late["attempts"]
                               if item["attempt_id"] == replacement_id)
        self.assertEqual({key: value for key, value in successor_after.items() if key != "probe"},
                         {key: value for key, value in successor_before.items() if key != "probe"},
                         "late old callback must not alter successor projection")
        self.assertEqual(successor_after["late_events"], successor_before["late_events"])
        self.assertEqual(after_late["outstanding_attempt_ids"], [replacement_id])

        replay = drive_omp_hook(root, main_session, lifecycle={
            "parentToolCallId": "p1-original-call", "index": 0,
            "agent": original_boundary["role"], "id": "p1-original-child",
            "sessionFile": str(original_child_session), "status": "completed",
        })
        self.assertTrue(replay["handled"], replay)
        after_replay = operations.inspect(root, workflow, host=host)
        old_replay = next(item for item in after_replay["attempts"]
                          if item["attempt_id"] == original_id)
        self.assertEqual(old_replay["late_events"], [callback_pointer])

        # Capture the workspace identity before the terminal callback freezes the
        # writer branch, and write only in the replacement workspace before terminal.
        import subprocess

        def git(path, *args):
            result = subprocess.run(["git", *args], cwd=path, capture_output=True,
                                    text=True, encoding="utf-8", check=True)
            return result.stdout.strip()

        changed_path = allowed_paths[0]
        workspace_path = Path(new_workspace)
        base_oid = git(workspace_path, "rev-parse", "HEAD")
        workspace_record = {
            "attempt_id": replacement_id, "path": str(new_workspace),
            "branch_ref": git(workspace_path, "symbolic-ref", "-q", "HEAD"),
            "target_ref": git(root, "symbolic-ref", "-q", "HEAD"),
            "base_oid": base_oid,
        }
        workspace_change = workspace_path / changed_path
        workspace_change.parent.mkdir(parents=True, exist_ok=True)
        workspace_change.write_bytes(b"replacement implementation\n")

        # Complete the replacement through the candidate lifecycle delivery path.
        finished = drive_omp_hook(root, main_session, lifecycle={
            "parentToolCallId": "p1-replacement-call", "index": 0,
            "agent": replacement_boundary_value["role"], "id": "p1-replacement-child",
            "sessionFile": str(replacement_child_session), "status": "completed",
        })
        self.assertTrue(finished["handled"], finished)
        import knowledge_snapshot
        snapshot = knowledge_snapshot.freeze(root, workspace_record)["snapshot"]
        self.assertEqual(snapshot["attempt_id"], replacement_id)
        reconcile_view = operations.inspect(root, workflow, host=host)
        reconciled = host_submit(
            root, workflow, reconcile_view["revision"], f"{workflow}:reconcile-replacement",
            "reconcile-snapshot",
            {"attempt_id": replacement_id, "oid": snapshot["oid"],
             "expected_old_oid": base_oid, "decision": "integrate"}, host=host)
        self.assertEqual(reconciled["status"], "committed")
        self.assertEqual(reconciled["result"]["disposition"], "integrated")
        self.assertEqual(reconciled["result"]["oid"], snapshot["oid"])
        self.assertEqual((root / changed_path).read_bytes(), b"replacement implementation\n")

        from test_check_result_contract import build_evidence, build_result, GATE
        from check_result_contract import build_report
        import argparse
        self.assertTrue((root / GATE).is_file(), "capture root must contain the reported gate")
        dispatch_value = replacement_dispatch_value
        config = dispatch_value.get("agent_config") or {}
        payload = build_result(
            root, workflow_id=workflow, dispatch_id=replacement_dispatch_id,
            agent="implementer", executor_agent="implementer",
            current_state="IMPLEMENTATION",
            variant=dispatch_value.get("variant", "implementer.change"),
            proposed_event="implementation_ready", changed_paths=[changed_path])
        payload["context_preflight"]["role_instruction"] = ".agents/agent_instructions/implementer.md"
        if config:
            payload["context_preflight"].update(
                runtime=config.get("runtime", payload["context_preflight"]["runtime"]),
                resolved_model=config.get("model", payload["context_preflight"]["resolved_model"]),
                repository_root=config.get("repository_root", payload["context_preflight"]["repository_root"]))
        payload["result"]["compile_validation"]["result"] = "passed"
        payload["result"]["impact_handoff"]["changed_files"] = [changed_path]
        delivery_return = pointer_file(
            root, evidence_prefix + f"p1-delivery-return-{uuid.uuid4().hex}.json", payload)
        ordinary = pointer_file(
            root, evidence_prefix + f"p1-delivery-ordinary-{uuid.uuid4().hex}.json",
            build_evidence(dispatch_id=replacement_dispatch_id, method="baseline_comparison",
                           mutation_observed=False,
                           baseline_ref=replacement_boundary_value["baseline"]["ref"],
                           actual_changed_paths=[changed_path], gate_paths_read=[GATE]))
        code, report, _ = build_report(
            argparse.Namespace(dispatch=replacement_dispatch["ref"],
                               result=delivery_return["ref"], boundary_evidence=ordinary["ref"],
                               context_observation=None), root)
        self.assertEqual(code, 0, report)
        acceptance = pointer_file(
            root, evidence_prefix + f"p1-delivery-acceptance-{uuid.uuid4().hex}.json", report)
        state_now = json.loads((root / state_ref).read_text(encoding="utf-8"))
        candidate = copy.deepcopy(state_now)
        candidate["metadata"]["raw_context"]["agent_outputs"].append({
            "result_contract": "result-contract/v1", "dispatch_id": replacement_dispatch_id,
            "agent": "implementer", "variant": dispatch_value.get("variant", "implementer.change"),
            "result_ref": delivery_return["ref"], "acceptance_ref": acceptance["ref"],
        })
        candidate_ptr = pointer_file(
            root, evidence_prefix + f"p1-indexed-state-{uuid.uuid4().hex}.json", candidate)
        index_view = operations.inspect(root, workflow, host=host)
        indexed = host_submit(
            root, workflow, index_view["revision"], f"{workflow}:index-return",
            "ordinary-publish", {"candidate": candidate_ptr}, host=host)
        self.assertEqual(indexed["status"], "committed")
        state_now = json.loads((root / state_ref).read_text(encoding="utf-8"))
        resolution_request = {"return": delivery_return, "ordinary_evidence": ordinary,
                              "acceptance": acceptance}
        proposal = core.resolve(root, state_now, resolution_request)
        resolution_request["receipt"] = pointer_file(
            root, evidence_prefix + f"p1-delivery-receipt-{uuid.uuid4().hex}.json",
            proposal["receipt"])
        resolution = dict(proposal["resolution"])
        resolution["receipt"] = resolution_request["receipt"]
        resolution_request["resolution"] = pointer_file(
            root, evidence_prefix + f"p1-delivery-resolution-{uuid.uuid4().hex}.json",
            resolution)
        commit_view = operations.inspect(root, workflow, host=host)
        committed = host_submit(
            root, workflow, commit_view["revision"], f"{workflow}:commit-replacement",
            "commit", resolution_request, host=host)
        self.assertEqual(committed["status"], "committed")
        state_now = json.loads((root / state_ref).read_text(encoding="utf-8"))
        self.assertIsNone(state_now["execution"]["project_knowledge"].get("outstanding_boundary"))
        self.assertIsNone(state_now["execution"]["project_knowledge"].get("dispatch_claim"))
        from knowledge_transition import build_decision, transition_edge
        _, guard = transition_edge(root, state_now, "implementation_ready", "TESTING")
        decision_value = build_decision(
            root, state_now, "implementation_ready", "TESTING",
            {"rationale": "fixture replacement delivered", "evidence": [delivery_return]})
        decision_ptr = pointer_file(
            root, evidence_prefix + f"p1-implementation-ready-{uuid.uuid4().hex}.json",
            decision_value)
        transition_view = operations.inspect(root, workflow, host=host)
        transitioned = host_submit(
            root, workflow, transition_view["revision"], f"{workflow}:implementation-ready",
            "transition-publish",
            {"event": "implementation_ready", "target": "TESTING", "decision": decision_ptr},
            host=host)
        self.assertEqual(transitioned["status"], "committed")
        self.assertEqual(transitioned["action"], "transition-publish")
        final_state = json.loads((root / state_ref).read_text(encoding="utf-8"))
        self.assertEqual(final_state["current_state"], "TESTING")


# CR-010 legacy-owner and sessionless inventory policy vectors.
from inventory_cr010_vectors import InventoryPolicyTests, LegacyOwnerHistoricalTests  # noqa: E402


if __name__ == "__main__":
    unittest.main()
