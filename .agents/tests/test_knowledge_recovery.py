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

    def test_p1_v007_partial_diagnostic_binds_exact_boundary_claim_lifecycle_and_changed_paths(self):
        """VP-002: a recorded partial mutation authorizes only its own retained delta, never a substitute."""
        boundary_ref = {"ref": "boundary.json", "sha256": "a" * 64}
        claim = {"ref": "claim.json", "sha256": "b" * 64}
        lifecycle_chain = {"status": "failed"}
        baseline_ref = {"ref": "baseline.json", "sha256": "c" * 64}
        diagnostic_ref = {"ref": "partial.json", "sha256": "d" * 64}
        baseline = {"contract": "knowledge-core-baseline/v2", "head": "1" * 40,
                    "entries": {"src/a.py": {"sha256": "2" * 64}, "src/b.py": {"sha256": "3" * 64}}}
        observed = {"contract": baseline["contract"], "head": baseline["head"],
                    "entries": {"src/a.py": {"sha256": "4" * 64}, "src/b.py": baseline["entries"]["src/b.py"],
                                "src/new.py": {"sha256": "5" * 64}}}
        resolution = {"boundary": boundary_ref, "claim": claim, "native_lifecycle": lifecycle_chain}
        boundary = {"baseline": baseline_ref}
        recorded = {"contract": "knowledge-core-partial-mutation/v1", "workflow_id": "w",
                    "boundary": boundary_ref, "claim": claim, "native_lifecycle": lifecycle_chain,
                    "baseline": baseline_ref, "observed_snapshot": observed,
                    "changed_paths": ["src/a.py", "src/new.py"]}

        def validate(candidate):
            stored = {baseline_ref["ref"]: baseline, diagnostic_ref["ref"]: candidate}
            with patch.object(recovery, "pointer", side_effect=lambda root, workflow, ref, **kw: stored[ref["ref"]]):
                return recovery.validate_partial(Path("."), "w", boundary, resolution, diagnostic_ref)

        self.assertEqual(validate(recorded), recorded)
        other = {"ref": "other.json", "sha256": "e" * 64}
        no_delta = {**observed, "entries": dict(baseline["entries"])}
        for name, forged in (
                ("missing changed path", {**recorded, "changed_paths": ["src/a.py"]}),
                ("extra changed path", {**recorded, "changed_paths": ["src/a.py", "src/b.py", "src/new.py"]}),
                ("substituted claim", {**recorded, "claim": other}),
                ("substituted boundary", {**recorded, "boundary": other}),
                ("substituted native terminal", {**recorded, "native_lifecycle": {"status": "completed"}}),
                ("foreign workflow", {**recorded, "workflow_id": "other"}),
                ("different baseline identity", {**recorded, "baseline": other}),
                ("moved head", {**recorded, "observed_snapshot": {**observed, "head": "6" * 40}}),
                ("empty delta", {**recorded, "observed_snapshot": no_delta, "changed_paths": []})):
            with self.subTest(forged=name), self.assertRaises(CheckError):
                validate(forged)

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
        # The refusal exists only where Git ignores executable bits; Linux defaults to true.
        self._git_at(root, "config", "core.filemode", "false")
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
        self._git_at(parent_root, "config", "core.filemode", "false")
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

    @unittest.skipIf(sys.platform == "win32", "needs a filesystem with real executable bits")
    def test_p1_v008_delegated_handback_integrates_worker_executable_bit_when_git_tracks_modes(self):
        from test_runtime_state_publication import OperationsHost, require_operations_module
        module = require_operations_module(self)
        root, workflow, state_ref = self._shared_armed_fixture()
        self._git_at(root, "config", "core.filemode", "true")
        host = OperationsHost(root)
        setup = self._open_parent_for_delegation(module, root, workflow, state_ref, host)
        worker_path = self._delegated_production_paths(setup["boundary"], count=1)[0]
        params = {
            "workflow_id": workflow, "attempt_id": setup["attempt_id"],
            "parent_id": setup["child_id"], "child_id": setup["child_id"] + ".worker",
            "parent_tool_call_id": "nested-call", "allowed_paths": [worker_path],
        }
        nested = Path(host_writer(
            root, {**params, "status": "reserve"}, host=host)["workspace"])
        nested_file = nested / worker_path
        nested_file.parent.mkdir(parents=True, exist_ok=True)
        nested_file.write_bytes(b"worker executable mode\n")
        nested_file.chmod(0o755)

        handback = host_writer(root, {**params, "status": "completed"}, host=host)

        self.assertEqual(handback["disposition"], "integrated", handback)
        installed = setup["parent_workspace"] / worker_path
        self.assertEqual(installed.read_bytes(), b"worker executable mode\n")
        self.assertTrue(installed.stat().st_mode & 0o100, "executable bit must survive the handback")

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

# Generic default-v6 admission-refusal vectors (transferred from the retired Harness admission suite).
import copy  # noqa: E402
import test_knowledge_core as core_admission  # noqa: E402
from runtime_state_publication import state_lock, lock_path  # noqa: E402


class DefaultV6AdmissionRefusalTests(core_admission.DefaultV6AdmissionFixture):
    """Unprofiled default v6: reproducible pre-spawn refusals publish only the original BLOCKED edge and
    any unobserved execution evidence makes the refusal uncertain. Real observation reader, state lock,
    decision verification and CAS publication run; upstream approved intent and history are stubbed."""

    def pending_refusal(self):
        """Final TESTING cannot defer knowledge, so a pending preflight is a reproducible refusal."""
        self.preflight = {"outcome": "ready", "pending": [{"code": "target_doc_pending"}]}
        request = self.request("T3")
        state = self.state()
        proposal = recovery.admission_refusal(self.root, state, request)
        self.assertEqual(proposal["code"], "pending_schedule_missing")
        return request, state, proposal, self.store("admission-refusal", proposal)

    def state_bytes(self):
        return (self.root / core_admission.STATE_REF).read_bytes()

    def test_p1_v007_pending_pre_refusal_publishes_blocked(self):
        self.change_phase("PRE_IMPLEMENT_TESTING", "tester")
        self.intent["staging_schedule"] = None
        self.preflight = {"outcome": "ready", "pending": [{"code": "target_doc_pending"}]}
        self.record_blocker()
        request = self.request("P")
        before = self.state()
        proposal = recovery.admission_refusal(self.root, before, request)
        self.assertEqual(proposal["code"], "pending_schedule_missing")
        ref = self.store("admission-refusal", proposal)
        transition = self.decision("pre_testing_blocked", "BLOCKED", [ref], admission_refusal=ref)
        self.assertEqual(self.stage_publish(transition)["current_state"], "BLOCKED")
        self.assertEqual(self.state()["testing"]["pre_implementation"]["status"], "blocked")
        self.assertEqual(self.knowledge()["boundary_history"], [])

    def test_p1_v007_blocked_refusal_resumes_without_charging_and_refusal_persists(self):
        self.record_blocker()
        request, before, proposal, ref = self.pending_refusal()
        transition = self.decision("testing_blocked", "BLOCKED", [ref], admission_refusal=ref)
        self.assertEqual(self.stage_publish(transition)["current_state"], "BLOCKED")
        self.assertEqual(self.knowledge()["boundary_history"], self.knowledge(before)["boundary_history"])
        self.assertEqual(self.state()["testing"]["cycle"], before["testing"]["cycle"])
        self.assertIsNone(self.knowledge().get("outstanding_boundary"))
        resume = self.decision("resume_testing", "TESTING", [ref])
        self.assertEqual(self.stage_publish(resume)["current_state"], "TESTING")
        self.assertEqual(self.knowledge()["boundary_history"], self.knowledge(before)["boundary_history"])
        self.assert_code("pending_schedule_missing", self.prepare, "T3")

    def test_p1_v007_uncertainty_precedes_refusal_and_own_lock_is_excluded(self):
        request, state, proposal, ref = self.pending_refusal()
        before = self.state_bytes()
        # The exact own transition lock and proposal are excluded from observation.
        with state_lock(self.root / core_admission.STATE_REF, digest_bytes(before),
                        operation="transition-publish") as guard:
            own = lock_path(self.root / core_admission.STATE_REF).read_bytes()
            self.assertEqual(recovery.verify_admission_refusal(self.root, state, ref, {},
                                                               own_lock=own, guard=guard), proposal)
            self.assert_code("core_admission_uncertain", recovery.verify_admission_refusal,
                             self.root, state, ref, {}, own_lock=own, guard="foreign")
        for contract in ("knowledge-core-native-admission/v1", "knowledge-core-claim-rejection/v1",
                         "knowledge-core-admission-refusal/v1"):
            with self.subTest(contract=contract):
                uncertain = self.store("fixture-uncertain", {"contract": contract, "dispatch_id": "T3"})
                try:
                    self.assert_code("core_admission_uncertain", recovery.verify_admission_refusal,
                                     self.root, state, ref, {})
                finally:
                    (self.root / uncertain["ref"]).unlink()
        (self.root / "src.py").write_text("new bytes\n", encoding="utf-8")
        self.assert_code("core_admission_uncertain", recovery.verify_admission_refusal, self.root, state, ref, {})
        self.assertEqual(self.state_bytes(), before)

    def test_p1_v007_state_and_evidence_uncertainty_matrix(self):
        request, state, proposal, ref = self.pending_refusal()
        before = self.state_bytes()
        for field in ("outstanding_boundary", "dispatch_claim", "expected_review"):
            with self.subTest(field=field):
                altered = copy.deepcopy(state)
                self.knowledge(altered)[field] = request["dispatch"]
                self.persist(altered)
                try:
                    self.assert_code("core_admission_uncertain", recovery.verify_admission_refusal,
                                     self.root, altered, ref, {})
                finally:
                    self.persist(state)
        for contract in ("knowledge-core-native-start/v1", "knowledge-core-native-terminal/v1",
                         "knowledge-core-native-veto/v1", "knowledge-core-lifecycle-rejection/v1",
                         "knowledge-core-publication-rejection/v1", None):
            with self.subTest(contract=contract):
                evidence = self.store("fixture-uncertain", {"contract": contract,
                                                            "boundary": request["dispatch"], "dispatch_id": "T3"})
                try:
                    self.assert_code("core_admission_uncertain", recovery.verify_admission_refusal,
                                     self.root, state, ref, {})
                finally:
                    (self.root / evidence["ref"]).unlink()
        for relative, raw in ((core_admission.PREFIX + "orphan-arm.json", b"{}"),
                              (core_admission.PREFIX + "core-parent-live.json", b"{}"),
                              (core_admission.PREFIX + "T3-unparseable.json", b"{bad")):
            with self.subTest(relative=relative):
                path = self.root / relative
                path.write_bytes(raw)
                try:
                    self.assert_code("core_admission_uncertain", recovery.verify_admission_refusal,
                                     self.root, state, ref, {})
                finally:
                    path.unlink()
        for stage in ("CODE_REVIEW", "REMEDIATION"):
            with self.subTest(stage=stage):
                with self.assertRaisesRegex(CheckError, "Admission refusal requires"):
                    recovery.verify_admission_refusal(self.root, {**state, "current_state": stage}, ref, {})
        altered = copy.deepcopy(state)
        altered["status"] = "paused"
        self.assert_code("core_admission_uncertain", recovery.verify_admission_refusal,
                         self.root, altered, ref, {})
        self.preflight = {"outcome": "ready", "pending": []}
        with self.assertRaisesRegex(CheckError, "not reproducible"):
            recovery.verify_admission_refusal(self.root, state, ref, {})
        self.assertEqual(self.state_bytes(), before)

    def test_p1_v007_stale_and_altered_publication_lock_not_excluded(self):
        request, state, proposal, ref = self.pending_refusal()
        before = self.state_bytes()
        target = lock_path(self.root / core_admission.STATE_REF)
        with state_lock(self.root / core_admission.STATE_REF, digest_bytes(before),
                        operation="transition-publish") as guard:
            original = target.read_bytes()
            for key, value in (("expected_state_sha256", "0" * 64),
                               ("state_name", "foreign.json"), ("operation", "arm")):
                with self.subTest(key=key):
                    changed = json.loads(original)
                    changed[key] = value
                    altered = json.dumps(changed).encode()
                    target.write_bytes(altered)
                    try:
                        self.assert_code("core_admission_uncertain", recovery.verify_admission_refusal,
                                         self.root, state, ref, {}, own_lock=altered, guard=guard)
                        self.assert_code("core_admission_uncertain", recovery.verify_admission_refusal,
                                         self.root, state, ref, {}, own_lock=original, guard=guard)
                    finally:
                        target.write_bytes(original)
        self.assertEqual(self.state_bytes(), before)

    def test_p1_v007_refusal_evidence_cannot_publish_tests_passed_or_mix_recovery_resolution(self):
        self.record_blocker()
        request, state, proposal, ref = self.pending_refusal()
        before = self.state_bytes()
        for decision in (self.decision("tests_passed", "CODE_REVIEW", [ref], admission_refusal=ref),
                         self.decision("testing_blocked", "BLOCKED", [ref],
                                       admission_refusal=ref, recovery_resolution=ref)):
            with self.assertRaises(CheckError):
                self.stage_publish(decision)
            self.assertEqual(self.state_bytes(), before)
        exact = self.decision("testing_blocked", "BLOCKED", [ref], admission_refusal=ref)
        self.assertEqual(self.stage_publish(exact)["current_state"], "BLOCKED")

    def test_p1_v007_publication_refuses_changed_evidence_and_retains_state(self):
        # Focused CAS fixture: upstream context/history validation is stubbed, but evidence
        # observation, state lock and transition publish are real.
        import knowledge_transition
        self.record_blocker()
        before = self.state_bytes()
        state = self.state()
        self.preflight = {"outcome": "ready", "pending": [{"code": "target_doc_pending"}]}
        request = self.request("T3")
        proposal = recovery.admission_refusal(self.root, state, request)
        obs = self.store("admission-observation", {"contract": "knowledge-core-admission-observation/v1",
                                                   "observation": proposal["observation"]})
        proposal["observation_pointer"] = obs
        ref = self.store("admission-refusal", proposal)
        decision = self.decision("testing_blocked", "BLOCKED", [ref], admission_refusal=ref)
        evidence_dir = self.root / core_admission.PREFIX
        stable = {p.name for p in evidence_dir.iterdir()}

        def cleanup():
            # Assert runtime bytes first so a failed publication cannot be hidden.
            self.assertEqual(self.state_bytes(), before)
            for p in evidence_dir.iterdir():
                if p.name not in stable:
                    p.unlink()
        for contract in ("knowledge-core-native-admission/v1", "knowledge-core-native-start/v1",
                         "knowledge-core-native-terminal/v1", "knowledge-core-native-veto/v1",
                         "knowledge-core-claim-rejection/v1", "knowledge-core-lifecycle-rejection/v1",
                         "knowledge-core-publication-rejection/v1", "knowledge-core-admission-refusal/v1"):
            with self.subTest(contract=contract):
                self.store("fixture-new-evidence", {"contract": contract, "dispatch_id": "T3"})
                try:
                    self.assert_code("core_admission_uncertain", self.stage_publish, decision)
                finally:
                    cleanup()
        for name in ("orphan-arm.json", "core-parent-live.json", "core-delegated-writer-live.json",
                     "T3-unparseable.json"):
            with self.subTest(marker=name):
                (evidence_dir / name).write_bytes(b"{bad")
                try:
                    # The public transition's parent-idle guard precedes the observation reader.
                    if name in ("core-parent-live.json", "core-delegated-writer-live.json"):
                        with self.assertRaisesRegex(CheckError, "parent/delegated writer lifecycle still live"):
                            self.stage_publish(decision)
                    else:
                        self.assert_code("core_admission_uncertain", self.stage_publish, decision)
                finally:
                    cleanup()
        # Change the held lock after the publisher captured its bytes: the observer must refuse,
        # not exclude it by the operation name alone.
        original = knowledge_transition.proposal

        def alter_lock(root, value, req, *, audit=None):
            lock = lock_path(root / core_admission.STATE_REF)
            raw = lock.read_bytes()
            changed = json.loads(raw)
            changed["guard_token"] = "foreign"
            lock.write_bytes(json.dumps(changed).encode())
            try:
                return original(root, value, req, audit=audit)
            finally:
                lock.write_bytes(raw)
        with patch.object(knowledge_transition, "proposal", side_effect=alter_lock):
            self.assert_code("core_admission_uncertain", self.stage_publish, decision)
        cleanup()
        # An external lock excludes publication altogether.
        with state_lock(self.root / core_admission.STATE_REF, digest_bytes(before), operation="arm"):
            with self.assertRaises(FileExistsError):
                self.stage_publish(decision)
        cleanup()
        # Concurrent publication invalidates the proposal's source-state CAS.
        changed = copy.deepcopy(state)
        self.knowledge(changed)["outstanding_boundary"] = request["dispatch"]
        self.persist(changed)
        changed_bytes = self.state_bytes()
        with self.assertRaises(CheckError):
            core_admission.admission_publish(self.root, core_admission.STATE_REF, digest_bytes(before), decision)
        self.assertEqual(self.state_bytes(), changed_bytes)
        with self.assertRaisesRegex(CheckError, "outstanding core work"):
            self.stage_publish(decision)
        self.assertEqual(self.state_bytes(), changed_bytes)
        self.persist(state)
        cleanup()
        self.assertEqual(self.stage_publish(decision)["current_state"], "BLOCKED")


class SessionlessIntegratedDebtTests(unittest.TestCase):
    """Phase 2 PRE (VP-006/VP-007, REQ-003/REQ-004): non-delivery retires only the exact attempt, an
    integrated effect keeps its Git bytes and becomes integration debt, empty deltas settle without a
    commit, and remediation is user-approved. Drives the real host dispatcher on a PRE tester capture."""

    @staticmethod
    def git_run(path, *args):
        return subprocess.run(["git", *args], cwd=path, capture_output=True, text=True,
                              encoding="utf-8", check=True).stdout.strip()

    def fixture(self, *, change, integrate, capture="armed_pre_implement_testing", **drive_options):
        from test_runtime_state_publication import (
            OperationsHost, armed_operations_fixture, require_operations_module)
        operations = require_operations_module(self)
        root, workflow, state_ref = armed_operations_fixture(self, capture)
        base = {"operations": operations, "root": root, "workflow": workflow, "state_ref": state_ref,
                "host": OperationsHost(root), "git": self.git_run, "revisions": {}, "round": 0}
        return self.drive(base, change=change, integrate=integrate, **drive_options)

    def drive(self, base, *, change, integrate, content=b"p2 integrated pre tester bytes\n"):
        """Run one native attempt of the currently armed boundary to a frozen terminal snapshot."""
        from test_runtime_state_publication import claim_open_attempt, drive_omp_hook, pointer_file
        import knowledge_snapshot
        operations, root, workflow, state_ref, host = (
            base[key] for key in ("operations", "root", "workflow", "state_ref", "host"))
        git = base["git"]
        round_no = base["round"] + 1
        opened = claim_open_attempt(self, operations, root, workflow, state_ref, host=host)
        attempt_id, boundary = opened["attempt_id"], opened["boundary"]
        sessions = tempfile.TemporaryDirectory()
        self.addCleanup(sessions.cleanup)
        main_session = Path(sessions.name) / "main.jsonl"
        child_session = Path(sessions.name) / "child.jsonl"
        for path in (main_session, child_session):
            path.write_text("{}\n", encoding="utf-8")
        call_id = f"p2-call-{round_no}"
        pointer_file(
            root, lifecycle.lifecycle_ref(workflow, opened["payload"]["boundary"], "admitted"),
            {"contract": "knowledge-core-native-admission/v1", "workflow_id": workflow,
             "boundary": opened["payload"]["boundary"], "claim": opened["payload"]["claim"],
             "dispatch_id": boundary["dispatch_id"], "role": boundary["role"],
             "state": boundary["state"], "attempt_id": boundary["attempt_id"],
             "tool_call_id": call_id, "index": 0})
        lifecycle_event = {"parentToolCallId": call_id, "index": 0, "agent": boundary["role"],
                           "id": f"p2-child-{round_no}", "sessionFile": str(child_session)}
        started = drive_omp_hook(root, main_session, lifecycle={**lifecycle_event, "status": "started"})
        self.assertTrue(started["handled"], started)

        workspace = opened["response"]["result"]["workspace"]
        self.assertIsInstance(workspace, str, "PRE tester fixture must open a writer workspace")
        changed_path = boundary["allowed_paths"][0]
        base_oid = git(workspace, "rev-parse", "HEAD")
        record = {"attempt_id": attempt_id, "path": workspace,
                  "branch_ref": git(workspace, "symbolic-ref", "-q", "HEAD"),
                  "target_ref": git(root, "symbolic-ref", "-q", "HEAD"), "base_oid": base_oid}
        if change:
            target = Path(workspace) / changed_path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
        finished = drive_omp_hook(root, main_session, lifecycle={**lifecycle_event, "status": "completed"})
        self.assertTrue(finished["handled"], finished)
        snapshot = knowledge_snapshot.freeze(root, record)["snapshot"]
        ctx = {**base, "round": round_no, "attempt_id": attempt_id, "boundary": boundary,
               "snapshot": snapshot, "base_oid": base_oid, "changed_path": changed_path}
        if integrate:
            response = self.submit(ctx, f"integrate-{round_no}", "reconcile-snapshot", {
                "attempt_id": attempt_id, "oid": snapshot["oid"],
                "expected_old_oid": base_oid, "decision": "integrate"})
            self.assertEqual(response["result"]["disposition"], "integrated")
        return ctx

    # --- Pinned Phase 2 B command surface (design 4.2-5.3, plan CHG-007..010). Adjust names here only. ---
    def decision(self, ctx, text):
        """user_decision_ref: an immutable put-evidence pointer quoting the user's decision."""
        return _host_request(ctx["root"], "put-evidence", {
            "workflow_id": ctx["workflow"], "name_hint": "p2-user-decision.md",
            "content_text": f"User decision: {text}\n"})["result"]

    def work_id(self, ctx):
        entry = self.view(ctx)[1]
        self.assertIn("work_id", entry, "every attempt must carry its approval-issued work_id")
        return entry["work_id"]

    def grant_payload(self, ctx, decision):
        return {"work_id": self.work_id(ctx), "user_decision_ref": decision}

    @staticmethod
    def successor_payload(kind, target, reason, decision):
        return {"kind": kind, "target": target, "reason": reason, "user_decision_ref": decision}

    @staticmethod
    def cancel_payload(decision):
        return {"user_decision_ref": decision}

    def receipt(self, ctx, attempt_id=None):
        view = ctx["operations"].inspect(ctx["root"], ctx["workflow"], host=ctx["host"])
        entry = next(item for item in view["attempts"]
                     if item["attempt_id"] == (attempt_id or ctx["attempt_id"]))
        self.assertIsInstance(entry.get("receipt"), dict, "an integrated attempt must expose its receipt")
        return entry["receipt"]

    def refused(self, ctx, name, action, payload):
        """The host must refuse with no state effect; an unsupported action is Phase 2 missing, not a refusal."""
        operations, root, workflow, state_ref = (ctx[key] for key in
                                                 ("operations", "root", "workflow", "state_ref"))
        before = (root / state_ref).read_bytes()
        view = operations.inspect(root, workflow, host=ctx["host"])
        with self.assertRaises(operations.OperationError) as caught:
            host_submit(root, workflow, view["revision"], f"{workflow}:p2-{name}", action,
                        payload, host=ctx["host"])
        if "supported action" in str(caught.exception):
            self.fail(f"Phase 2 behavior missing: {action!r} is not a host action: {caught.exception}")
        self.assertEqual((root / state_ref).read_bytes(), before, f"{name}: refusal must not mutate state")
        return caught.exception

    def non_deliver(self, ctx, name="non-delivery"):
        return self.submit(ctx, name, "non-delivery",
                           {"attempt_id": ctx["attempt_id"], "reason_ref": self.reason(ctx)})

    def active_boundary(self, ctx):
        active = self.knowledge(ctx).get("outstanding_boundary")
        self.assertIsNotNone(active, "an admitted attempt must leave an outstanding boundary")
        return json.loads((ctx["root"] / active["ref"]).read_text(encoding="utf-8"))

    def arm_request(self, ctx, paths, *, debt_refs=None, consent=None):
        import uuid
        from test_runtime_state_publication import pointer_file
        root, workflow, state_ref = ctx["root"], ctx["workflow"], ctx["state_ref"]
        state = json.loads((root / state_ref).read_text(encoding="utf-8"))
        value = copy.deepcopy(json.loads((root / ctx["boundary"]["dispatch"]["ref"]).read_text(encoding="utf-8")))
        value["dispatch_id"] = f"p2-arm-{uuid.uuid4().hex[:10]}"
        prefix = f".agents/orchestration/runtime/{workflow}-evidence/"
        dispatch = pointer_file(root, prefix + f"p2-dispatch-{uuid.uuid4().hex}.json", value)
        prepared = core.prepare(root, state, {"dispatch": dispatch, "allowed_paths": paths})
        baseline = pointer_file(root, prefix + f"p2-baseline-{uuid.uuid4().hex}.json", prepared["baseline"])
        preflight = pointer_file(root, prefix + f"p2-preflight-{uuid.uuid4().hex}.json", prepared["preflight"])
        boundary = pointer_file(root, prefix + f"p2-boundary-{uuid.uuid4().hex}.json",
                                {**prepared["boundary"], "baseline": baseline, "preflight": preflight})
        request = {"dispatch": dispatch, "allowed_paths": paths, "boundary": boundary,
                   "baseline": baseline, "preflight": preflight}
        if debt_refs is not None:
            request.update({"debt_refs": debt_refs, "consent": consent})
        return request

    def debted(self, *, change=True, **drive_options):
        """Integrated PRE attempt retired as non-delivered: one open integrated_debt."""
        ctx = self.fixture(change=change, integrate=True, **drive_options)
        self.non_deliver(ctx)
        view = ctx["operations"].inspect(ctx["root"], ctx["workflow"], host=ctx["host"])
        self.assertEqual(len(self.debt_blockers(view)), 1, view["blockers"])
        return ctx

    def submit(self, ctx, name, action, payload):
        operations, root, workflow = ctx["operations"], ctx["root"], ctx["workflow"]
        view = operations.inspect(root, workflow, host=ctx["host"])
        ctx["revisions"][name] = view["revision"]
        try:
            return host_submit(root, workflow, view["revision"], f"{workflow}:p2-{name}", action,
                               payload, host=ctx["host"])
        except operations.OperationError as error:
            self.fail(f"Phase 2 behavior missing: {action!r} refused with "
                      f"{getattr(error, 'code', None)}: {error}")

    def replay(self, ctx, name, action, payload):
        return host_submit(ctx["root"], ctx["workflow"], ctx["revisions"][name],
                           f"{ctx['workflow']}:p2-{name}", action, payload, host=ctx["host"])

    def reason(self, ctx):
        return _host_request(ctx["root"], "put-evidence", {
            "workflow_id": ctx["workflow"], "name_hint": "p2-non-delivery-reason.md",
            "content_text": "Return is missing; retain the terminal delta and record non-delivery.\n"})["result"]

    def view(self, ctx):
        view = ctx["operations"].inspect(ctx["root"], ctx["workflow"], host=ctx["host"])
        entry = next(item for item in view["attempts"] if item["attempt_id"] == ctx["attempt_id"])
        return view, entry

    def knowledge(self, ctx):
        state = json.loads((ctx["root"] / ctx["state_ref"]).read_text(encoding="utf-8"))
        return state["execution"]["project_knowledge"]

    def debt_blockers(self, view):
        return [item for item in view["blockers"] if str(item).startswith("integrated_debt")]

    def test_p2_v006_non_delivery_retires_only_the_exact_terminal_attempt_without_integrating(self):
        ctx = self.fixture(change=True, integrate=False)
        operations, root, state_ref = ctx["operations"], ctx["root"], ctx["state_ref"]
        reason = self.reason(ctx)
        before = (root / state_ref).read_bytes()
        view = operations.inspect(root, ctx["workflow"], host=ctx["host"])
        with self.assertRaises(operations.OperationError):
            host_submit(root, ctx["workflow"], view["revision"], f"{ctx['workflow']}:p2-foreign",
                        "non-delivery", {"attempt_id": "0" * 64, "reason_ref": reason}, host=ctx["host"])
        self.assertEqual((root / state_ref).read_bytes(), before, "foreign attempt must not mutate state")
        payload = {"attempt_id": ctx["attempt_id"], "reason_ref": reason}
        response = self.submit(ctx, "non-delivery", "non-delivery", payload)
        self.assertEqual(response["status"], "committed")
        self.assertEqual(response["result"]["outcome"], "not_delivered")
        self.assertFalse(response["result"]["delivered"])
        after_view, entry = self.view(ctx)
        self.assertEqual(entry["git"], "rejected")
        self.assertEqual(entry["delivery"], "not_delivered")
        self.assertEqual(after_view["outstanding_attempt_ids"], [])
        self.assertEqual(ctx["git"](root, "rev-parse", "HEAD"), ctx["base_oid"],
                         "non-delivery must neither integrate nor touch Git")
        knowledge = self.knowledge(ctx)
        for key in ("outstanding_boundary", "dispatch_claim", "expected_review"):
            self.assertIsNone(knowledge.get(key), key)
        self.assertEqual(self.debt_blockers(after_view), [], "an unintegrated snapshot leaves no debt")
        self.assertIn("arm", after_view["allowed_actions"], "a replacement PRE attempt must be admissible")
        self.assertEqual(self.replay(ctx, "non-delivery", "non-delivery", payload), response)
        self.assertEqual(len([item for item in self.view(ctx)[0]["attempts"]
                              if item["attempt_id"] == ctx["attempt_id"]]), 1)

    def test_p2_v006_non_delivery_of_integrated_attempt_keeps_effect_and_blocks_progress_with_debt(self):
        ctx = self.fixture(change=True, integrate=True)
        root = ctx["root"]
        integrated_head = ctx["git"](root, "rev-parse", "HEAD")
        self.assertEqual(integrated_head, ctx["snapshot"]["oid"])
        payload = {"attempt_id": ctx["attempt_id"], "reason_ref": self.reason(ctx)}
        response = self.submit(ctx, "non-delivery", "non-delivery", payload)
        self.assertEqual(response["status"], "committed")
        self.assertEqual(response["result"]["outcome"], "not_delivered")
        self.assertFalse(response["result"]["delivered"])
        self.assertEqual(ctx["git"](root, "rev-parse", "HEAD"), integrated_head,
                         "the orchestrator must never revert the integrated effect")
        self.assertEqual((root / ctx["changed_path"]).read_bytes(), b"p2 integrated pre tester bytes\n")
        view, entry = self.view(ctx)
        self.assertEqual(entry["git"], "integrated")
        self.assertEqual(entry["delivery"], "not_delivered")
        self.assertEqual(view["outstanding_attempt_ids"], [])
        self.assertEqual(len(self.debt_blockers(view)), 1, view["blockers"])
        for blocked in ("transition-publish", "arm", "complete"):
            self.assertNotIn(blocked, view["allowed_actions"],
                             f"open integrated_debt must block {blocked}")
        self.assertEqual(self.replay(ctx, "non-delivery", "non-delivery", payload), response)
        self.assertEqual(len(self.debt_blockers(self.view(ctx)[0])), 1, "replay must not duplicate debt")

    def test_p2_v006_pending_integrated_attempt_is_not_debt_and_stays_finalizable(self):
        ctx = self.fixture(change=True, integrate=True)
        view, entry = self.view(ctx)
        self.assertEqual(entry["status"], "integrated")
        self.assertEqual(self.debt_blockers(view), [], "integrated plus pending is waiting, not debt")
        self.assertIn("commit", view["allowed_actions"])
        self.assertIn("finalize-return", view["allowed_actions"])
        for forward in ("transition-publish", "complete"):
            self.assertNotIn(forward, view["allowed_actions"])

    def test_p2_v006_empty_equal_tree_delta_settles_without_commit_and_replays(self):
        ctx = self.fixture(change=False, integrate=False)
        root = ctx["root"]
        head = ctx["git"](root, "rev-parse", "HEAD")
        snapshot = ctx["snapshot"]
        self.assertEqual(ctx["git"](root, "rev-parse", snapshot["oid"] + "^{tree}"),
                         ctx["git"](root, "rev-parse", ctx["base_oid"] + "^{tree}"))
        payload = {"attempt_id": ctx["attempt_id"], "oid": snapshot["oid"],
                   "expected_old_oid": ctx["base_oid"], "decision": "integrate"}
        response = self.submit(ctx, "empty", "reconcile-snapshot", payload)
        self.assertEqual(response["status"], "committed")
        self.assertEqual(ctx["git"](root, "rev-parse", "HEAD"), head, "an empty delta must create no commit")
        view, entry = self.view(ctx)
        settlement = entry.get("settlement")
        self.assertIsInstance(settlement, dict, "an empty delta needs a recorded settlement")
        self.assertEqual(settlement.get("kind"), "empty")
        self.assertTrue(settlement.get("proof_ref"), "empty settlement must carry replayable tree proof")
        self.assertEqual(self.debt_blockers(view), [])
        self.assertEqual(self.replay(ctx, "empty", "reconcile-snapshot", payload), response)
        self.assertEqual(ctx["git"](root, "rev-parse", "HEAD"), head)

    def test_p2_v007_integration_receipt_keeps_immutable_identity_through_non_delivery(self):
        ctx = self.fixture(change=True, integrate=True)
        _, entry = self.view(ctx)
        receipt = entry.get("receipt")
        self.assertIsInstance(receipt, dict, "an integrated attempt must expose its integration receipt")
        for key in ("receipt_id", "work_id", "attempt_id", "target_ref", "baseline_oid",
                    "snapshot_oid", "tree_before", "tree_after", "paths"):
            self.assertIn(key, receipt)
        self.assertEqual(receipt["attempt_id"], ctx["attempt_id"])
        self.assertEqual(receipt["baseline_oid"], ctx["base_oid"])
        self.assertEqual(receipt["snapshot_oid"], ctx["snapshot"]["oid"])
        self.assertEqual(receipt["paths"], [ctx["changed_path"]])
        self.assertNotEqual(receipt["tree_before"], receipt["tree_after"])
        self.submit(ctx, "non-delivery", "non-delivery",
                    {"attempt_id": ctx["attempt_id"], "reason_ref": self.reason(ctx)})
        self.assertEqual(self.view(ctx)[1]["receipt"], receipt, "settlement facts must not rewrite the receipt")

    def test_p2_v006_non_delivery_then_replacement_pre_is_admitted_with_original_role_phase_and_scope(self):
        ctx = self.fixture(change=True, integrate=False)
        self.non_deliver(ctx)
        paths = list(ctx["boundary"]["allowed_paths"])
        response = self.submit(ctx, "replacement", "arm", self.arm_request(ctx, paths))
        self.assertEqual(response["status"], "committed")
        boundary = self.active_boundary(ctx)
        self.assertEqual(boundary["role"], ctx["boundary"]["role"])
        self.assertEqual(boundary["state"], ctx["boundary"]["state"])
        self.assertEqual(boundary["allowed_paths"], paths)
        view = ctx["operations"].inspect(ctx["root"], ctx["workflow"], host=ctx["host"])
        self.assertEqual(len(view["outstanding_attempt_ids"]), 1, "exactly one replacement is open")
        self.assertNotIn(ctx["attempt_id"], view["outstanding_attempt_ids"])

    def test_p2_v006_exhausted_budget_needs_user_granted_attempt_once_and_replay_adds_nothing(self):
        ctx = self.fixture(change=True, integrate=False)
        paths = list(ctx["boundary"]["allowed_paths"])
        for round_no in range(1, 5):  # slot_attempts is 5; four more attempts follow the first
            self.non_deliver(ctx, f"non-delivery-{round_no}")
            self.submit(ctx, f"replacement-{round_no}", "arm", self.arm_request(ctx, paths))
            ctx = self.drive(ctx, change=True, integrate=False,
                             content=f"p2 attempt {round_no}\n".encode())
        self.non_deliver(ctx, "non-delivery-last")
        exhausted = self.refused(ctx, "arm-exhausted", "arm", self.arm_request(ctx, paths))
        self.assertIn("slot_attempts_exhausted", f"{getattr(exhausted, 'code', '')} {exhausted}")
        no_decision = {"work_id": self.work_id(ctx)}
        self.refused(ctx, "grant-no-decision", "grant-attempt", no_decision)
        decision = self.decision(ctx, "grant one more attempt for the retired PRE work")
        payload = self.grant_payload(ctx, decision)
        granted = self.submit(ctx, "grant", "grant-attempt", payload)
        self.assertEqual(granted["status"], "committed")
        self.assertEqual(self.replay(ctx, "grant", "grant-attempt", payload), granted)
        self.submit(ctx, "replacement-granted", "arm", self.arm_request(ctx, paths))
        ctx = self.drive(ctx, change=True, integrate=False, content=b"p2 granted attempt\n")
        self.non_deliver(ctx, "non-delivery-granted")
        again = self.refused(ctx, "arm-exhausted-again", "arm", self.arm_request(ctx, paths))
        self.assertIn("slot_attempts_exhausted", f"{getattr(again, 'code', '')} {again}",
                      "one grant and its replay must add exactly one attempt")

    def test_p2_v006_cancel_requires_user_decision_and_reaches_cancelled_without_delivery(self):
        ctx = self.fixture(change=True, integrate=False)
        root, state_ref = ctx["root"], ctx["state_ref"]
        head = ctx["git"](root, "rev-parse", "HEAD")
        self.refused(ctx, "cancel-no-decision", "cancel", {})
        decision = self.decision(ctx, "cancel this workflow")
        payload = self.cancel_payload(decision)
        response = self.submit(ctx, "cancel", "cancel", payload)
        self.assertEqual(response["status"], "committed")
        state = json.loads((root / state_ref).read_text(encoding="utf-8"))
        self.assertEqual(state["current_state"], "CANCELLED")
        _, entry = self.view(ctx)
        self.assertNotEqual(entry.get("delivery"), "delivered", "cancel must never deliver")
        for key in ("outstanding_boundary", "dispatch_claim", "expected_review"):
            self.assertIsNone(self.knowledge(ctx).get(key), key)
        self.assertEqual(ctx["git"](root, "rev-parse", "HEAD"), head)
        self.assertEqual(self.replay(ctx, "cancel", "cancel", payload), response)

    def test_p2_v006_budget_successor_and_cancel_refuse_forged_user_decisions(self):
        ctx = self.debted()
        receipt = self.receipt(ctx)
        forged = (True, "approved", {"ref": ".agents/orchestration/runtime/missing.json",
                                     "sha256": "0" * 64})
        for index, decision in enumerate(forged):
            self.refused(ctx, f"forged-grant-{index}", "grant-attempt",
                         self.grant_payload(ctx, decision))
            self.refused(ctx, f"forged-successor-{index}", "successor",
                         self.successor_payload("accept-as-is", receipt["receipt_id"], "forged", decision))
            self.refused(ctx, f"forged-cancel-{index}", "cancel", self.cancel_payload(decision))
        self.assertEqual(len(self.debt_blockers(self.view(ctx)[0])), 1)

    def test_p2_v007_revert_successor_with_consent_reverts_exactly_once_and_settles(self):
        ctx = self.debted()
        root = ctx["root"]
        receipt = self.receipt(ctx)
        integrated_head = ctx["git"](root, "rev-parse", "HEAD")
        self.refused(ctx, "revert-no-decision", "successor", {
            "kind": "revert", "target": receipt["receipt_id"], "reason": "withdraw the bad PRE delta"})
        self.assertEqual(ctx["git"](root, "rev-parse", "HEAD"), integrated_head)
        decision = self.decision(ctx, f"revert integration receipt {receipt['receipt_id']}")
        payload = self.successor_payload("revert", receipt["receipt_id"],
                                         "withdraw the bad PRE delta", decision)
        response = self.submit(ctx, "revert", "successor", payload)
        self.assertEqual(response["status"], "committed")
        self.assertIsInstance(response["result"].get("publication_seq"), int)
        self.assertIsInstance(response["result"].get("stale"), list)
        reverted_head = ctx["git"](root, "rev-parse", "HEAD")
        self.assertEqual(ctx["git"](root, "rev-parse", "HEAD^"), integrated_head,
                         "a revert is one new commit on top of the integrated effect")
        self.assertEqual(ctx["git"](root, "rev-parse", "HEAD^{tree}"),
                         ctx["git"](root, "rev-parse", ctx["base_oid"] + "^{tree}"))
        view, entry = self.view(ctx)
        self.assertEqual(self.debt_blockers(view), [])
        self.assertEqual(entry["settlement"]["kind"], "reverted")
        self.assertEqual(entry["settlement"]["receipt_ref"], receipt["receipt_id"])
        self.assertEqual(entry["receipt"], receipt, "settlement must not rewrite the receipt")
        self.assertEqual(self.replay(ctx, "revert", "successor", payload), response)
        self.assertEqual(ctx["git"](root, "rev-parse", "HEAD"), reverted_head, "replay must not revert twice")
        self.refused(ctx, "revert-again", "successor", payload)
        self.assertEqual(ctx["git"](root, "rev-parse", "HEAD"), reverted_head,
                         "a second operation on a reverted receipt must not revert again")

    def test_p2_v007_conflicting_revert_is_refused_with_no_target_effect(self):
        ctx = self.debted()
        root = ctx["root"]
        receipt = self.receipt(ctx)
        (root / ctx["changed_path"]).write_bytes(b"p2 later conflicting target edit\n")
        ctx["git"](root, "add", "--", ctx["changed_path"])
        ctx["git"](root, "commit", "-m", "p2 conflicting edit after integration")
        head = ctx["git"](root, "rev-parse", "HEAD")
        decision = self.decision(ctx, "revert despite later edits")
        self.refused(ctx, "revert-conflict", "successor", self.successor_payload(
            "revert", receipt["receipt_id"], "conflict probe", decision))
        self.assertEqual(ctx["git"](root, "rev-parse", "HEAD"), head)
        self.assertEqual((root / ctx["changed_path"]).read_bytes(), b"p2 later conflicting target edit\n")
        view, entry = self.view(ctx)
        self.assertEqual(len(self.debt_blockers(view)), 1, "a refused revert leaves the debt open")
        self.assertNotEqual((entry.get("settlement") or {}).get("kind"), "reverted")

    def test_p2_v007_accept_as_is_with_separate_consent_closes_debt_without_delivery_or_git(self):
        ctx = self.debted()
        root = ctx["root"]
        receipt = self.receipt(ctx)
        head = ctx["git"](root, "rev-parse", "HEAD")
        self.refused(ctx, "accept-no-decision", "successor", {
            "kind": "accept-as-is", "target": receipt["receipt_id"], "reason": "keep the delta"})
        decision = self.decision(ctx, f"keep integration receipt {receipt['receipt_id']} as is")
        payload = self.successor_payload("accept-as-is", receipt["receipt_id"], "keep the delta", decision)
        response = self.submit(ctx, "accept", "successor", payload)
        self.assertEqual(response["status"], "committed")
        view, entry = self.view(ctx)
        self.assertEqual(self.debt_blockers(view), [])
        self.assertEqual(entry["settlement"]["kind"], "kept_as_is")
        self.assertEqual(entry["delivery"], "not_delivered", "acceptance is not a delivery")
        self.assertEqual(ctx["git"](root, "rev-parse", "HEAD"), head, "accept-as-is runs no Git")
        self.assertNotIn("complete", view["allowed_actions"], "gates are not bypassed by acceptance")
        self.assertEqual(self.replay(ctx, "accept", "successor", payload), response)
        self.assertEqual(len(self.debt_blockers(self.view(ctx)[0])), 0)

    def test_p2_v007_invalidating_an_accepted_receipt_reopens_the_debt_without_git(self):
        ctx = self.debted()
        root = ctx["root"]
        receipt = self.receipt(ctx)
        head = ctx["git"](root, "rev-parse", "HEAD")
        self.submit(ctx, "accept", "successor", self.successor_payload(
            "accept-as-is", receipt["receipt_id"], "keep the delta",
            self.decision(ctx, "keep the receipt as is")))
        self.assertEqual(self.debt_blockers(self.view(ctx)[0]), [])
        response = self.submit(ctx, "invalidate", "successor", self.successor_payload(
            "invalidate", receipt["receipt_id"], "acceptance withdrawn",
            self.decision(ctx, "withdraw acceptance of the receipt")))
        self.assertEqual(response["status"], "committed")
        view, entry = self.view(ctx)
        self.assertEqual(len(self.debt_blockers(view)), 1, "withdrawal must reopen the debt")
        self.assertEqual(ctx["git"](root, "rev-parse", "HEAD"), head, "invalidate runs no Git")
        self.assertEqual(entry["receipt"], receipt)

    def accept_delivery(self, ctx):
        """Commit the integrated implementer attempt through its ordinary return so its receipt is settled `delivered`."""
        import argparse
        import uuid
        from check_result_contract import build_report
        from test_check_result_contract import GATE, build_evidence, build_result
        from test_runtime_state_publication import pointer_file
        operations, root, workflow, state_ref, host = (
            ctx[key] for key in ("operations", "root", "workflow", "state_ref", "host"))
        dispatch_value = json.loads((root / ctx["boundary"]["dispatch"]["ref"]).read_text(encoding="utf-8"))
        dispatch_id, changed_path = dispatch_value["dispatch_id"], ctx["changed_path"]
        prefix = f".agents/orchestration/runtime/{workflow}-evidence/"
        variant = dispatch_value.get("variant", "implementer.change")
        payload = build_result(
            root, workflow_id=workflow, dispatch_id=dispatch_id, agent="implementer",
            executor_agent="implementer", current_state="IMPLEMENTATION", variant=variant,
            proposed_event="implementation_ready", changed_paths=[changed_path])
        payload["context_preflight"]["role_instruction"] = ".agents/agent_instructions/implementer.md"
        config = dispatch_value.get("agent_config") or {}
        if config:
            payload["context_preflight"].update(
                runtime=config.get("runtime", payload["context_preflight"]["runtime"]),
                resolved_model=config.get("model", payload["context_preflight"]["resolved_model"]),
                repository_root=config.get("repository_root", payload["context_preflight"]["repository_root"]))
        payload["result"]["compile_validation"]["result"] = "passed"
        payload["result"]["impact_handoff"]["changed_files"] = [changed_path]
        delivery_return = pointer_file(root, prefix + f"p2-delivery-return-{uuid.uuid4().hex}.json", payload)
        ordinary = pointer_file(root, prefix + f"p2-delivery-ordinary-{uuid.uuid4().hex}.json", build_evidence(
            dispatch_id=dispatch_id, method="baseline_comparison", mutation_observed=False,
            baseline_ref=ctx["boundary"]["baseline"]["ref"], actual_changed_paths=[changed_path],
            gate_paths_read=[GATE]))
        code, report, _ = build_report(argparse.Namespace(
            dispatch=ctx["boundary"]["dispatch"]["ref"], result=delivery_return["ref"],
            boundary_evidence=ordinary["ref"], context_observation=None), root)
        self.assertEqual(code, 0, report)
        acceptance = pointer_file(root, prefix + f"p2-delivery-acceptance-{uuid.uuid4().hex}.json", report)
        state = json.loads((root / state_ref).read_text(encoding="utf-8"))
        candidate = copy.deepcopy(state)
        candidate["metadata"]["raw_context"]["agent_outputs"].append({
            "result_contract": "result-contract/v1", "dispatch_id": dispatch_id, "agent": "implementer",
            "variant": variant, "result_ref": delivery_return["ref"], "acceptance_ref": acceptance["ref"]})
        candidate_ptr = pointer_file(root, prefix + f"p2-indexed-state-{uuid.uuid4().hex}.json", candidate)
        self.assertEqual(self.submit(ctx, "index-return", "ordinary-publish",
                                     {"candidate": candidate_ptr})["status"], "committed")
        state = json.loads((root / state_ref).read_text(encoding="utf-8"))
        request = {"return": delivery_return, "ordinary_evidence": ordinary, "acceptance": acceptance}
        proposal = core.resolve(root, state, request)
        request["receipt"] = pointer_file(root, prefix + f"p2-delivery-receipt-{uuid.uuid4().hex}.json",
                                          proposal["receipt"])
        resolution = dict(proposal["resolution"])
        resolution["receipt"] = request["receipt"]
        request["resolution"] = pointer_file(root, prefix + f"p2-delivery-resolution-{uuid.uuid4().hex}.json",
                                             resolution)
        self.assertEqual(self.submit(ctx, "commit-delivery", "commit", request)["status"], "committed")

    def test_p2_v007_invalidating_an_ordinarily_accepted_delivery_reopens_debt_and_blocks_progress(self):
        # CR-002: debt must follow the effective receipt settlement, not the retirement stamp that
        # only a non-delivery writes; an ordinarily accepted delivery never carries that stamp.
        ctx = self.fixture(change=True, integrate=True, capture="armed_implementation")
        root = ctx["root"]
        self.accept_delivery(ctx)
        view, entry = self.view(ctx)
        receipt = entry["receipt"]
        self.assertEqual(entry["delivery"], "accepted", "the ordinary commit must accept the delivery")
        self.assertEqual(entry["settlement"]["kind"], "delivered")
        self.assertEqual(entry["settlement"]["receipt_ref"], receipt["receipt_id"])
        self.assertEqual(self.debt_blockers(view), [], "an effective delivered settlement leaves no debt")
        head = ctx["git"](root, "rev-parse", "HEAD")
        response = self.submit(ctx, "invalidate-delivery", "successor", self.successor_payload(
            "invalidate", receipt["receipt_id"], "accepted delivery withdrawn",
            self.decision(ctx, f"withdraw the accepted delivery of receipt {receipt['receipt_id']}")))
        self.assertEqual(response["status"], "committed")
        view, entry = self.view(ctx)
        self.assertEqual(self.debt_blockers(view), [f"integrated_debt:{ctx['attempt_id']}"],
                         "withdrawing the only effective settlement must reopen exactly this receipt's debt")
        self.assertEqual(entry["receipt"], receipt)
        for blocked in ("transition-publish", "arm", "complete"):
            self.assertNotIn(blocked, view["allowed_actions"], f"reopened debt must block {blocked}")
        self.assertEqual(ctx["git"](root, "rev-parse", "HEAD"), head, "invalidate runs no Git")
        self.assertEqual((root / ctx["changed_path"]).read_bytes(), b"p2 integrated pre tester bytes\n")
        marker = self.decision(ctx, "forward-progress probe")
        for name, action, payload in (
                ("progress-complete", "complete", {"completion": marker}),
                ("progress-transition", "transition-publish",
                 {"event": "implementation_ready", "target": "TESTING", "decision": marker})):
            refusal = self.refused(ctx, name, action, payload)
            self.assertIn("integrated_debt", f"{getattr(refusal, 'code', '')} {refusal}", name)

    def test_p2_v007_remediation_without_valid_user_consent_is_refused_and_leaves_debt_open(self):
        ctx = self.debted()
        receipt = self.receipt(ctx)
        paths = [ctx["changed_path"]]
        attempts = len(self.view(ctx)[0]["attempts"])
        for index, consent in enumerate((None, True, "approved",
                                         {"ref": ".agents/orchestration/runtime/missing.json",
                                          "sha256": "0" * 64})):
            self.refused(ctx, f"remediation-consent-{index}", "arm", self.arm_request(
                ctx, paths, debt_refs=[receipt["receipt_id"]], consent=consent))
        self.refused(ctx, "ordinary-arm-over-debt", "arm", self.arm_request(ctx, paths))
        view = self.view(ctx)[0]
        self.assertEqual(len(self.debt_blockers(view)), 1)
        self.assertEqual(len(view["attempts"]), attempts, "refusals must not charge an attempt")
        self.assertEqual(view["outstanding_attempt_ids"], [])

    def test_p2_v007_remediation_admits_only_original_role_phase_and_exact_receipt_path_union(self):
        ctx = self.debted()
        receipt = self.receipt(ctx)
        paths = [ctx["changed_path"]]
        refs = [receipt["receipt_id"]]
        consent = self.decision(ctx, f"approve tester remediation of {receipt['receipt_id']}")
        beyond = next((path for path in ctx["boundary"]["allowed_paths"] if path != ctx["changed_path"]),
                      "p2_outside_receipt_scope/test_extra.py")
        before = (ctx["root"] / ctx["state_ref"]).read_bytes()
        with self.assertRaises(CheckError):
            wide = self.arm_request(ctx, paths + [beyond], debt_refs=refs, consent=consent)
            host_submit(ctx["root"], ctx["workflow"], self.view(ctx)[0]["revision"],
                        f"{ctx['workflow']}:p2-remediation-wide", "arm", wide, host=ctx["host"])
        self.assertEqual((ctx["root"] / ctx["state_ref"]).read_bytes(), before,
                         "scope wider than the receipt paths must not be admitted")
        response = self.submit(ctx, "remediation", "arm",
                               self.arm_request(ctx, paths, debt_refs=refs, consent=consent))
        self.assertEqual(response["status"], "committed")
        boundary = self.active_boundary(ctx)
        self.assertEqual(boundary["role"], ctx["boundary"]["role"], "remediation keeps the receipt role")
        self.assertEqual(boundary["state"], ctx["boundary"]["state"], "remediation keeps the original phase")
        self.assertEqual(sorted(boundary["allowed_paths"]), sorted(paths),
                         "authority scope is exactly the receipt path union, not the whole unit")
        view = self.view(ctx)[0]
        self.assertEqual(len(view["outstanding_attempt_ids"]), 1)
        self.assertEqual(len(self.debt_blockers(view)), 1, "admission alone settles nothing")
        second_consent = self.decision(ctx, "a second concurrent remediation")
        before = (ctx["root"] / ctx["state_ref"]).read_bytes()
        with self.assertRaises(CheckError):
            second = self.arm_request(ctx, paths, debt_refs=refs, consent=second_consent)
            host_submit(ctx["root"], ctx["workflow"], self.view(ctx)[0]["revision"],
                        f"{ctx['workflow']}:p2-second-open-remediation", "arm", second, host=ctx["host"])
        self.assertEqual((ctx["root"] / ctx["state_ref"]).read_bytes(), before,
                         "a second concurrent remediation must be refused with no effect")

    def test_p2_v007_second_failed_remediation_accumulates_debt_and_needs_a_new_decision(self):
        ctx = self.debted()
        first = self.receipt(ctx)
        paths = [ctx["changed_path"]]
        consent = self.decision(ctx, "approve first tester remediation")
        self.submit(ctx, "remediation-1", "arm", self.arm_request(
            ctx, paths, debt_refs=[first["receipt_id"]], consent=consent))
        second_ctx = self.drive(ctx, change=True, integrate=True, content=b"p2 failed remediation bytes\n")
        self.non_deliver(second_ctx, "non-delivery-remediation")
        second = self.receipt(second_ctx)
        self.assertNotEqual(second["receipt_id"], first["receipt_id"])
        view = self.view(second_ctx)[0]
        self.assertEqual(len(self.debt_blockers(view)), 2, "the failed remediation joins the lineage")
        self.assertEqual(self.receipt(ctx)["receipt_id"], first["receipt_id"], "first receipt stays open")
        self.assertNotIn("arm", view["allowed_actions"])
        refs = [first["receipt_id"], second["receipt_id"]]
        self.refused(second_ctx, "reused-consent", "arm", self.arm_request(
            second_ctx, paths, debt_refs=refs, consent=consent))
        fresh = self.decision(second_ctx, "approve second tester remediation of both receipts")
        response = self.submit(second_ctx, "remediation-2", "arm", self.arm_request(
            second_ctx, paths, debt_refs=refs, consent=fresh))
        self.assertEqual(response["status"], "committed")
        self.assertEqual(sorted(self.active_boundary(second_ctx)["allowed_paths"]), sorted(paths))

    def test_p2_v007_receipt_from_another_lineage_is_never_admitted_or_skipped(self):
        ctx = self.debted()
        # A receipt ID digests its content: identical fixtures frozen in the same second share one.
        other = self.debted(content=b"p2 foreign lineage bytes\n")
        own, foreign = self.receipt(ctx), self.receipt(other)
        self.assertNotEqual(own["receipt_id"], foreign["receipt_id"], "the foreign receipt must be foreign")
        paths = [ctx["changed_path"]]
        consent = self.decision(ctx, "approve tester remediation")
        for index, refs in enumerate(([own["receipt_id"], foreign["receipt_id"]], [foreign["receipt_id"]])):
            self.refused(ctx, f"cross-lineage-{index}", "arm", self.arm_request(
                ctx, paths, debt_refs=refs, consent=consent))
        view = self.view(ctx)[0]
        self.assertEqual(len(self.debt_blockers(view)), 1)
        self.assertEqual(view["outstanding_attempt_ids"], [])

    # --- VP-018 / PRE-O-020 (REQ-002, REQ-011; design 12.34): launch and accepted-delivery counters. ---
    def p2_counters(self, ctx):
        view = ctx["operations"].inspect(ctx["root"], ctx["workflow"], host=ctx["host"])
        knowledge = self.knowledge(ctx)
        return {"attempts": sorted(item["attempt_id"] for item in view["attempts"]),
                "outstanding": sorted(view["outstanding_attempt_ids"]),
                "delivered": sorted(item["attempt_id"] for item in view["attempts"]
                                    if item.get("delivery") == "delivered"),
                "claim": knowledge.get("dispatch_claim"),
                "boundary": knowledge.get("outstanding_boundary")}

    def p2_assert_no_launch_or_accept(self, ctx, before, label):
        """No action of the five may start an attempt, leave a claim/boundary, or accept a delivery."""
        after = self.p2_counters(ctx)
        self.assertEqual(after["attempts"], before["attempts"], f"{label}: no attempt may be launched")
        self.assertEqual(after["outstanding"], before["outstanding"], f"{label}: no auto-launch")
        self.assertEqual(after["delivered"], [], f"{label}: no accepted delivery may be created")
        self.assertEqual(after["claim"], before["claim"], f"{label}: no claim may be created")
        self.assertEqual(after["boundary"], before["boundary"], f"{label}: no boundary may be armed")

    def p2_exhausted(self):
        """A PRE work whose five attempts all failed and were retired as non-delivered."""
        ctx = self.fixture(change=True, integrate=False)
        paths = list(ctx["boundary"]["allowed_paths"])
        for round_no in range(1, 5):
            self.non_deliver(ctx, f"p018-non-delivery-{round_no}")
            self.submit(ctx, f"p018-replacement-{round_no}", "arm", self.arm_request(ctx, paths))
            ctx = self.drive(ctx, change=True, integrate=False,
                             content=f"p2 v018 attempt {round_no}\n".encode())
        self.non_deliver(ctx, "p018-non-delivery-last")
        return ctx, paths

    def test_p2_v018_grant_successor_and_cancel_reject_missing_consent_with_unchanged_counters(self):
        ctx = self.debted()
        receipt = self.receipt(ctx)
        before = self.p2_counters(ctx)
        self.assertEqual(before["outstanding"], [])
        self.assertEqual(before["delivered"], [])
        missing = (("grant-attempt", {"work_id": self.work_id(ctx)}),
                   ("successor", {"kind": "accept-as-is", "target": receipt["receipt_id"],
                                  "reason": "keep the delta"}),
                   ("cancel", {}))
        for action, payload in missing:
            with self.subTest(action=action):
                self.refused(ctx, f"p018-missing-{action}", action, payload)
                self.p2_assert_no_launch_or_accept(ctx, before, f"{action} without consent")
        self.assertEqual(len(self.debt_blockers(self.view(ctx)[0])), 1, "refusals must leave the debt open")
        # With consent the two settling actions still launch nothing and accept no delivery.
        decision = self.decision(ctx, f"keep integration receipt {receipt['receipt_id']} as is")
        self.submit(ctx, "p018-accept", "successor",
                    self.successor_payload("accept-as-is", receipt["receipt_id"], "keep the delta", decision))
        self.p2_assert_no_launch_or_accept(ctx, before, "consented accept-as-is")
        cancel = self.submit(ctx, "p018-cancel", "cancel",
                             self.cancel_payload(self.decision(ctx, "cancel this workflow")))
        self.assertEqual(cancel["status"], "committed")
        self.p2_assert_no_launch_or_accept(ctx, before, "consented cancel")
        state = json.loads((ctx["root"] / ctx["state_ref"]).read_text(encoding="utf-8"))
        self.assertEqual(state["current_state"], "CANCELLED")

    def test_p2_v018_exhausted_work_needs_consented_grant_that_adds_one_attempt_and_launches_nothing(self):
        ctx, paths = self.p2_exhausted()
        before = self.p2_counters(ctx)
        self.assertEqual(before["outstanding"], [])
        exhausted = self.refused(ctx, "p018-arm-exhausted", "arm", self.arm_request(ctx, paths))
        self.assertIn("slot_attempts_exhausted", f"{getattr(exhausted, 'code', '')} {exhausted}")
        self.refused(ctx, "p018-grant-no-decision", "grant-attempt", {"work_id": self.work_id(ctx)})
        self.p2_assert_no_launch_or_accept(ctx, before, "grant without consent")
        payload = self.grant_payload(ctx, self.decision(ctx, "grant one more attempt for the retired work"))
        granted = self.submit(ctx, "p018-grant", "grant-attempt", payload)
        self.assertEqual(granted["status"], "committed")
        self.p2_assert_no_launch_or_accept(ctx, before, "consented grant")
        self.assertEqual(self.replay(ctx, "p018-grant", "grant-attempt", payload), granted)
        self.p2_assert_no_launch_or_accept(ctx, before, "grant replay")
        self.assertNotIn("complete", self.view(ctx)[0]["allowed_actions"],
                         "a grant must not bypass PRE, TESTING, review or checkpoint")
        self.submit(ctx, "p018-arm-granted", "arm", self.arm_request(ctx, paths))
        ctx = self.drive(ctx, change=True, integrate=False, content=b"p2 v018 granted attempt\n")
        self.non_deliver(ctx, "p018-non-delivery-granted")
        again = self.refused(ctx, "p018-arm-after-grant", "arm", self.arm_request(ctx, paths))
        self.assertIn("slot_attempts_exhausted", f"{getattr(again, 'code', '')} {again}",
                      "one consented grant adds exactly one attempt")
        self.assertEqual(self.p2_counters(ctx)["delivered"], [])

    def test_p2_v018_grant_is_refused_while_an_attempt_of_the_work_is_not_retired(self):
        ctx = self.fixture(change=True, integrate=False)
        before = self.p2_counters(ctx)
        self.assertEqual(before["outstanding"], [ctx["attempt_id"]], "the terminal attempt is not yet retired")
        payload = self.grant_payload(ctx, self.decision(ctx, "grant while the attempt is still unretired"))
        self.refused(ctx, "p018-grant-unretired", "grant-attempt", payload)
        self.p2_assert_no_launch_or_accept(ctx, before, "grant with an unretired attempt")

    def test_p2_v018_non_delivery_and_interrupted_need_no_consent_but_launch_and_accept_nothing(self):
        ctx = self.fixture(change=True, integrate=False)
        before = self.p2_counters(ctx)
        response = self.non_deliver(ctx, "p018-non-delivery")
        self.assertFalse(response["result"]["delivered"])
        after = self.p2_counters(ctx)
        self.assertEqual(after["attempts"], before["attempts"], "non-delivery must not launch a replacement")
        self.assertEqual(after["outstanding"], [])
        self.assertEqual(after["delivered"], [])
        self.assertIsNone(after["claim"])
        self.assertIsNone(after["boundary"])
        # Interrupted: a started native attempt with no terminal is retired by the orchestrator alone.
        from test_runtime_state_publication import claim_open_attempt, drive_omp_hook, pointer_file
        operations, root, workflow, state_ref, host = (
            ctx[key] for key in ("operations", "root", "workflow", "state_ref", "host"))
        paths = list(ctx["boundary"]["allowed_paths"])
        self.submit(ctx, "p018-replacement", "arm", self.arm_request(ctx, paths))
        opened = claim_open_attempt(self, operations, root, workflow, state_ref, host=host)
        sessions = tempfile.TemporaryDirectory()
        self.addCleanup(sessions.cleanup)
        main_session, child_session = Path(sessions.name) / "main.jsonl", Path(sessions.name) / "child.jsonl"
        for path in (main_session, child_session):
            path.write_text("{}\n", encoding="utf-8")
        boundary = opened["boundary"]
        pointer_file(
            root, lifecycle.lifecycle_ref(workflow, opened["payload"]["boundary"], "admitted"),
            {"contract": "knowledge-core-native-admission/v1", "workflow_id": workflow,
             "boundary": opened["payload"]["boundary"], "claim": opened["payload"]["claim"],
             "dispatch_id": boundary["dispatch_id"], "role": boundary["role"], "state": boundary["state"],
             "attempt_id": boundary["attempt_id"], "tool_call_id": "p018-call", "index": 0})
        started = drive_omp_hook(root, main_session, lifecycle={
            "parentToolCallId": "p018-call", "index": 0, "agent": boundary["role"],
            "id": "p018-child", "sessionFile": str(child_session), "status": "started"})
        self.assertTrue(started["handled"], started)
        live = {**ctx, "attempt_id": opened["attempt_id"]}
        running = self.p2_counters(live)
        self.assertEqual(running["outstanding"], [opened["attempt_id"]])
        view = operations.inspect(root, workflow, host=host)
        exited = staticmethod(lambda: [{"ProcessId": 77, "ParentProcessId": 1, "CreationDate": "9000"}])
        with patch.object(operations._BridgeHost, "rows", exited):
            interrupted = host_submit(root, workflow, view["revision"], f"{workflow}:p2-p018-interrupted",
                                      "interrupted", {"attempt_id": opened["attempt_id"], "consent": None},
                                      host=host)
        self.assertEqual(interrupted["status"], "committed")
        self.assertFalse(interrupted["result"]["delivered"])
        settled = self.p2_counters(live)
        self.assertEqual(settled["attempts"], running["attempts"], "interruption must not launch a replacement")
        self.assertEqual(settled["outstanding"], [])
        self.assertEqual(settled["delivered"], [])
        self.assertIsNone(settled["claim"])
        self.assertIsNone(settled["boundary"])


if __name__ == "__main__":
    unittest.main()
